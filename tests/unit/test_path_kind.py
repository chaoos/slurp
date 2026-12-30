"""Which view a path opens in (slurp/files.py, both frontends): a directory, Markdown, an ELF core dump, a job script,
text; a binary file and one that is not there are said so"""
import os
import shutil
import subprocess

import pytest

from slurp import files, transferview
from slurp.cluster import remote


def test_path_kind(check, tmp_path):
  (tmp_path / "notes.md").write_text("# notes\n")
  (tmp_path / "job.sh").write_text("#!/bin/bash\n#SBATCH --nodes=2\nsrun ./app\n")
  (tmp_path / "out.log").write_text("step 1/10\n")
  (tmp_path / "data.bin").write_bytes(b"\x00\x01\x02 binary")
  core = bytearray(64)
  core[:4], core[5], core[16:18] = b"\x7fELF", 1, (4).to_bytes(2, "little") # (ELF, little endian, ET_CORE)
  (tmp_path / "core.123").write_bytes(bytes(core))
  kinds = {name: files.path_kind(str(tmp_path / name)) for name in ("notes.md", "job.sh", "out.log", "data.bin", "core.123", "gone")}
  kinds["."] = files.path_kind(str(tmp_path))
  check("each path's view", kinds == {"notes.md": "markdown", "job.sh": "script", "out.log": "text", "data.bin": "binary",
                                      "core.123": "core", "gone": "missing", ".": "dir"}, kinds)


class Daint(remote.RemoteSSH):
  """A cluster whose commands run here"""
  destination = "daint"

  def __init__(self, path=""):
    self.path = path # (where its commands are looked for first)

  def run(self, command, *args, text=True, **how):
    return subprocess.run(command, capture_output=True, text=text, env=dict(os.environ, PATH=self.path + os.environ["PATH"], LC_ALL="de_CH.UTF-8"))


def test_a_link_that_leads_nowhere(check, tmp_path):
  """…to a folder that is not there any more (a scratch that was cleaned up), or round to itself: the cluster has answered, nothing is there
  (yet). It is the same on this computer"""
  (tmp_path / "out.log").write_text("step 1\n")
  for name, to in (("scratch", tmp_path / "gone" / "user"), ("latest.log", tmp_path / "gone" / "user" / "out.log"), ("round", "round"),
                   ("next.log", tmp_path / "next.out"), ("here", tmp_path), ("log", tmp_path / "out.log")):
    (tmp_path / name).symlink_to(to)
  def looks():
    return ({name: files.path_kind(str(tmp_path / name)) for name in ("scratch", "latest.log", "round", "next.log", "here", "log")},
            transferview.path_place(str(tmp_path / "scratch" / "run7" / "results"), lambda path: True))
  there, here = remote.run_with(Daint(), looks), remote.run_with(None, looks)
  check("nothing is there, and the nearest folder is shown", there == (
    {"scratch": "missing", "latest.log": "missing", "round": "missing", "next.log": "missing", "here": "dir", "log": "text"}, ("dir", str(tmp_path), "")), there)
  check("as on this computer", here == there, here)
  try:
    said = remote.run_with(Daint(), lambda: remote.fs_stat(str(tmp_path / "latest.log")))
  except OSError as e:
    said = e
  check("(a script behind such a link cannot be saved: that is not \"not there yet\")", isinstance(said, OSError) and not isinstance(said, FileNotFoundError), said)


def why_not(connection, paths):
  """What is said of each path, opened and as a transfer's, where it cannot be looked at"""
  said = []
  for path in paths:
    for look in (files.path_kind, lambda path: transferview.path_place(path, lambda path: True)):
      try:
        said.append(remote.run_with(connection, lambda: look(str(path))))
      except OSError as e:
        said.append(str(e))
  return said

@pytest.mark.skipif(os.geteuid() == 0, reason="root enters every folder")
def test_a_folder_one_may_not_enter(check, tmp_path):
  """What is in it (a colleague's) may well be there: nobody is told that it does not exist (yet), or shown the folder above it. The folder
  itself is there"""
  folder = tmp_path / "colleague"
  folder.mkdir()
  (folder / "out.log").write_text("step 1\n")
  (tmp_path / "latest.log").symlink_to(folder / "out.log")
  (tmp_path / "their").symlink_to(folder)
  folder.chmod(0)
  try:
    paths = [folder / "out.log", folder / "gone.log", tmp_path / "latest.log", tmp_path / "their" / "out.log"]
    there, here = why_not(Daint(), paths), why_not(None, paths)
    kinds = [remote.run_with(connection, lambda: files.path_kind(str(folder))) for connection in (Daint(), None)]
  finally:
    folder.chmod(0o700)
  check("on a cluster: why", all(isinstance(s, str) and s.startswith("cannot look at ") and s.endswith("Permission denied") for s in there), there)
  check("on this computer: why", all(isinstance(s, str) and "Permission denied" in s for s in here), here)
  check("the folder is one", kinds == ["dir", "dir"], kinds)


def test_a_disk_that_gives_no_answer(check, tmp_path):
  """(a scratch that is down: what is asked of it fails) What is on it is not said to be gone"""
  (tmp_path / "bin").mkdir()
  (tmp_path / "bin" / "stat").write_text("#!/bin/sh\nfor path; do :; done\necho \"stat: cannot statx '$path': Stale file handle\" >&2; exit 1\n")
  (tmp_path / "bin" / "stat").chmod(0o755)
  (tmp_path / "scratch").symlink_to(tmp_path / "gone" / "user")
  said = why_not(Daint(f"{tmp_path / 'bin'}:"), [tmp_path / "scratch", tmp_path / "scratch" / "run7" / "out.log", tmp_path / "gone" / "out.log"])
  check("why", all(isinstance(s, str) and s.startswith("cannot look at ") and s.endswith("Stale file handle") for s in said), said)


def test_the_tools_of_ubuntu_26_04(check, tmp_path):
  """(uutils 0.8.0, in Rust) Their stat says the number of the error after the words. Each path that is not there was one that cannot be looked at
  then: a first category, the new folder of a transfer, a script that was deleted meanwhile were refused"""
  (tmp_path / "bin").mkdir()
  (tmp_path / "bin" / "stat").write_text(f"""#!/bin/sh
PATH={os.path.dirname(shutil.which('stat'))} stat "$@" 2>"$0.said"; code=$?
sed 's/No such file or directory$/& (os error 2)/; s/Not a directory$/& (os error 20)/; s/Too many levels of symbolic links$/& (os error 40)/; s/Permission denied$/& (os error 13)/' "$0.said" >&2
exit $code
""")
  (tmp_path / "bin" / "stat").chmod(0o755)
  (tmp_path / "out.log").write_text("step 1\n")
  (tmp_path / "shut (os error 2)").mkdir()
  for name, to in (("scratch", tmp_path / "gone" / "user"), ("round", "round"), ("next.log", tmp_path / "next.out")):
    (tmp_path / name).symlink_to(to)
  daint = Daint(f"{tmp_path / 'bin'}:")
  kinds = {name: remote.run_with(daint, lambda: files.path_kind(str(tmp_path / name)))
           for name in ("gone.log", "gone/out.log", "out.log/x", "scratch", "scratch/out.log", "round", "next.log", "out.log", "bin")}
  check("nothing is there, and what is there is", kinds == dict.fromkeys(kinds, "missing") | {"out.log": "text", "bin": "dir"}, kinds)
  if os.geteuid(): # (root enters every folder)
    (tmp_path / "shut (os error 2)").chmod(0)
    try:
      said = why_not(daint, [tmp_path / "shut (os error 2)" / "out.log"])
    finally:
      (tmp_path / "shut (os error 2)").chmod(0o700)
    check("one that may be there: why", all(isinstance(s, str) and s.startswith("cannot look at ") and s.endswith(": Permission denied") for s in said), said)


def test_whether_a_file_is_there(check, tmp_path):
  """The job list asks that at each load (its categories.json). One that is not there costs no process more on the login node, whose disk may
  be slow; why nothing is seen is looked up where it is said"""
  looks = tmp_path / "looks"
  looks.write_text("")
  (tmp_path / "bin").mkdir()
  (tmp_path / "bin" / "stat").write_text(f"#!/bin/sh\necho one >> {looks}\nexec {shutil.which('stat')} \"$@\"\n")
  (tmp_path / "bin" / "stat").chmod(0o755)
  daint, path = Daint(f"{tmp_path / 'bin'}:"), str(tmp_path / "gone.json")
  said = [daint.exists(path), daint.isfile(path), daint.isdir(path)]
  check("it is not, and stat was not run", said == [False] * 3 and looks.read_text() == "", (said, looks.read_text()))
  check("what is it? Nothing, which stat has said, once", daint.kind(path) == "" and looks.read_text() == "one\n", looks.read_text())
  looks.write_text("")
  (tmp_path / "gone.json").write_text("{}")
  check("(it is there now)", [daint.exists(path), daint.kind(path)] == [True, "file"] and looks.read_text() == "one\none\n", looks.read_text())


@pytest.mark.parametrize("what", ["a file that is opened", "a path of a transfer"])
def test_a_cluster_that_gives_no_answer(check, what):
  """isdir and isfile are False then as well: nobody is told that a file does not exist (yet), or shown a folder above it"""
  look = files.path_kind if what == "a file that is opened" else lambda path: transferview.path_place(path, lambda p: True)
  class Daint(remote.RemoteSSH):
    destination = "daint"
    def __init__(self, *answer):
      self.answer = answer
    def run(self, command, *args, **how):
      runs.append(command)
      return subprocess.CompletedProcess(command, *self.answer)
  runs = []
  ask = lambda *answer: remote.run_with(Daint(*answer), lambda: look("/run.out"))
  check("it says that nothing is there: that, or the folder that is", ask(0, "", "") in ("missing", ("dir", "/", "")))
  try:
    said = ask(255, "", "sh -c 'p=$1 …' ... failed: no answer from daint within 60 s")
  except OSError as e:
    said = str(e)
  check("no answer: that", said == "cannot look at /run.out on daint: no answer from daint within 60 s", said)
  check("asked once each (one waits a minute for no answer)", len(runs) == 2, len(runs))
