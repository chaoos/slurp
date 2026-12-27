"""slurp's state directory ($XDG_STATE_HOME/slurp) and its logs there are only for the user: the directory 0700 (also one
an earlier run made with the umask), the folders above it 0700 when slurp makes them (others as they are), holder.log,
holder.err and links.log 0600 (new ones, and ones of an earlier run); they were made with the umask (usually 0755,
0644: every user of a shared login node could read the hostnames, commands and links in them)"""
import logging
import os
import stat
import sys

import pytest

from slurp.links import holder, share
from slurp.private import make_dirs, state_dir
from slurp.transfer.model import Store


@pytest.fixture(autouse=True)
def usual_umask():
  umask = os.umask(0o022) # (the usual one: new files readable by all)
  yield
  os.umask(umask)

def mode(path):
  return stat.S_IMODE(os.stat(path).st_mode)

def test_slurp_makes_its_state_directory(check):
  home = os.environ["XDG_STATE_HOME"]
  check("(none yet)", not os.path.exists(home))
  share.audit("link lab: opened")
  check("the state directory only for the user", mode(state_dir()) == 0o700, oct(mode(state_dir())))
  check("…the folder above it, made by slurp, too", mode(home) == 0o700, oct(mode(home)))
  log = os.path.join(state_dir(), "links.log")
  check("the log of links only for the user", mode(log) == 0o600, oct(mode(log)))
  check("…written", "link lab: opened" in open(log).read())

def test_an_earlier_state_directory_and_log(check):
  home = os.environ["XDG_STATE_HOME"]
  os.makedirs(state_dir(), mode=0o755)
  os.chmod(home, 0o755)
  os.chmod(state_dir(), 0o755)
  log = os.path.join(state_dir(), "links.log")
  with open(log, "w") as f:
    f.write("an earlier run\n")
  os.chmod(log, 0o644)
  share.audit("this run")
  check("slurp's state directory set to 0700", mode(state_dir()) == 0o700, oct(mode(state_dir())))
  check("the folder above it, not slurp's, as it was", mode(home) == 0o755, oct(mode(home)))
  check("the log of links set to 0600", mode(log) == 0o600, oct(mode(log)))
  check("…appended", open(log).read().startswith("an earlier run\n") and "this run" in open(log).read())

def test_other_folders_that_exist_stay(check, tmp_path):
  folder = tmp_path / "mine"
  folder.mkdir(mode=0o755)
  os.chmod(folder, 0o755)
  make_dirs(str(folder / "a" / "b"))
  check("an existing folder as it was", mode(folder) == 0o755, oct(mode(folder)))
  check("the ones made only for the user", mode(folder / "a") == 0o700 and mode(folder / "a" / "b") == 0o700,
        (oct(mode(folder / "a")), oct(mode(folder / "a" / "b"))))
  (tmp_path / "file").write_text("")
  with pytest.raises(FileExistsError): # (as os.makedirs)
    make_dirs(str(tmp_path / "file"))

def test_the_transfers_store(check):
  Store().save()
  check("the state directory only for the user", mode(state_dir()) == 0o700, oct(mode(state_dir())))
  path = os.path.join(state_dir(), "transfers.json")
  check("transfers.json only for the user", mode(path) == 0o600, oct(mode(path)))

def test_the_holders_log(check, monkeypatch):
  os.makedirs(state_dir(), mode=0o755)
  os.chmod(state_dir(), 0o755)
  path = os.path.join(state_dir(), "holder.log")
  with open(path, "w") as f:
    f.write("an earlier run\n")
  os.chmod(path, 0o644)
  class Holder:
    def __init__(self, *args):
      pass
    async def run(self):
      return 0
  monkeypatch.setattr(holder, "Holder", Holder)
  monkeypatch.setattr(holder, "LOG_MAX", 14) # (the earlier run's is longer: it is put aside, see below)
  root = logging.getLogger()
  kept = root.handlers[:], root.level
  root.handlers[:] = [] # (basicConfig sets up only a logger without handlers)
  try:
    holder.run_holder("/nonexistent/socket", [])
  finally:
    for h in root.handlers:
      h.close()
    root.handlers[:], root.level = kept
  check("the state directory set to 0700", mode(state_dir()) == 0o700, oct(mode(state_dir())))
  check("holder.log set to 0600", mode(path) == 0o600, oct(mode(path)))
  check("…logged to", "holder started" in open(path).read(), open(path).read())
  check("…it has an end: a long one is put aside", open(path + ".1").read() == "an earlier run\n" and "earlier" not in open(path).read(), open(path).read())
  check("…only for the user too", mode(path + ".1") == 0o600, oct(mode(path + ".1")))

def test_the_holders_log_has_an_end(check, monkeypatch, capsys):
  """It grew for good: whoever reached the web view's port could fill the disk by it (8 MB a second)"""
  import shutil
  monkeypatch.setattr(holder, "LOG_MAX", 2000)
  path = os.path.join(state_dir(), "holder.log")
  os.makedirs(state_dir(), mode=0o700)
  with open(path, "w") as f:
    f.write("x" * 9000) # (an older slurp's)
  one, two = holder.holder_log(path), holder.holder_log(path) # (two session holders of the user)
  def say(handler, text):
    handler.handle(logging.LogRecord("slurp.holder", logging.INFO, __file__, 1, text, None, None))
  try:
    say(one, "first")
    check("one that is far too long already goes", open(path).read() == "first\n" and not os.path.exists(path + ".1"), os.path.getsize(path))
    for i in range(100):
      say((one, two)[i % 2], f"{'one two'.split()[i % 2]} {i:03} {'x' * 90}")
    text, before = open(path).read(), open(path + ".1").read()
    check("it is as long as it may be, so is the one before it", 0 < len(text) <= 2100 and 2000 < len(before) <= 2100, (len(text), len(before)))
    check("no other is left", sorted(os.listdir(state_dir())) == ["holder.log", "holder.log.1"], os.listdir(state_dir()))
    lines = [line[:7] for line in (before + text).splitlines()]
    check("both holders go on in the new one: nothing is lost or in the wrong place", lines == [f"{'one two'.split()[i % 2]} {i:03}" for i in range(100 - len(lines), 100)], lines)
    check("both only for the user", mode(path) == mode(path + ".1") == 0o600, (oct(mode(path)), oct(mode(path + ".1"))))
    shutil.rmtree(state_dir())
    say(one, "nowhere to go") # (it raises nothing: the holder goes on)
    os.makedirs(state_dir(), mode=0o700)
    say(one, "here again")
    check("its folder was gone for a moment", open(path).read() == "here again\n", open(path).read())
  finally:
    one.close()
    two.close()
  capsys.readouterr() # (what logging says of the line that went nowhere)

def test_the_holders_errors(check, monkeypatch, tmp_path):
  started = []
  class Popen:
    def __init__(self, command, stdout=None, **kwargs):
      started.append(stdout.name)
  monkeypatch.setattr(holder.subprocess, "Popen", Popen)
  monkeypatch.setattr(holder, "alive", lambda path, clean=True: True)
  sock = tmp_path / "sock"
  sock.write_text("")
  check("started", holder.start_holder(str(sock), []))
  path = os.path.join(state_dir(), "holder.err")
  check("its output to holder.err", started == [path], started)
  check("the state directory only for the user", mode(state_dir()) == 0o700, oct(mode(state_dir())))
  check("holder.err only for the user", mode(path) == 0o600, oct(mode(path)))
  os.chmod(path, 0o644) # (an earlier one)
  holder.start_holder(str(sock), [])
  check("…also one of an earlier run", mode(path) == 0o600, oct(mode(path)))

@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_a_log_of_another_user_is_said(check, monkeypatch, caplog):
  share.audit("first")
  uid = os.getuid()
  monkeypatch.setattr(os, "getuid", lambda: uid + 1) # (as if the files were another user's)
  monkeypatch.setattr(logging.getLogger("slurp"), "propagate", True) # (to caplog)
  os.chmod(os.path.join(state_dir(), "links.log"), 0o644)
  with caplog.at_level(logging.WARNING, logger="slurp"):
    share.audit("second")
    share.audit("third")
  said = [r.getMessage() for r in caplog.records if "not only for you" in r.getMessage() and "links.log" in r.getMessage()]
  check("said once", len(said) == 1, said)

def test_the_endpoints_store_and_the_web_ui(check, monkeypatch):
  """What else makes slurp's state directory makes it only for the user: the transfers' endpoints, the web UI (NiceGUI
  keeps its folder there)"""
  from slurp.transfer.endpoints import EndpointStore
  EndpointStore(os.path.join(state_dir(), "endpoints.json")).save()
  check("the endpoints: the state directory 0700", mode(state_dir()) == 0o700, oct(mode(state_dir())))

@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_a_state_directory_not_only_for_the_user_is_said_once(check, monkeypatch, caplog):
  os.makedirs(state_dir(), mode=0o755)
  monkeypatch.setattr(os, "chmod", lambda *a, **kw: (_ for _ in ()).throw(PermissionError(1, "Operation not permitted")))
  monkeypatch.setattr(logging.getLogger("slurp"), "propagate", True)
  with caplog.at_level(logging.WARNING, logger="slurp"):
    for _ in range(3):
      make_dirs(state_dir())
  said = [r.getMessage() for r in caplog.records if "not only for you" in r.getMessage()]
  check("said once, not at every save", len(said) == 1 and state_dir() in said[0], said)
