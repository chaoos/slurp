"""Which view a path opens in (slurp/files.py, both frontends): a directory, Markdown, an ELF core dump, a job script,
text; a binary file and one that is not there are said so"""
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


def test_a_link_that_leads_nowhere(check, tmp_path):
  """…to a folder that is not there any more (a scratch that was cleaned up), or round to itself: the cluster has answered, nothing is there
  (yet). It is the same on this computer"""
  class Daint(remote.RemoteSSH):
    destination = "daint"
    def __init__(self): pass
    def run(self, command, *args, text=True, **how):
      return subprocess.run(command, capture_output=True, text=text)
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
