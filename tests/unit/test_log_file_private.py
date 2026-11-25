"""slurp's log file (--log FILE) is only for the user (0600): a new one, and one of an earlier run that others could read"""
import logging
import os
import stat

import pytest

from slurp.state import setup_logging


@pytest.fixture(autouse=True)
def loggers_kept():
  """(setup_logging changes slurp's loggers: they are as before after the test, its file closed)"""
  kept = {name: (lg.handlers[:], lg.level, lg.propagate) for name in ("slurp", "asyncssh") for lg in [logging.getLogger(name)]}
  umask = os.umask(0o022) # (the usual one: new files readable by all)
  yield
  os.umask(umask)
  for name, (handlers, level, propagate) in kept.items():
    lg = logging.getLogger(name)
    for h in lg.handlers:
      if h not in handlers:
        h.close()
    lg.handlers[:], lg.level, lg.propagate = handlers, level, propagate

def mode(path):
  return stat.S_IMODE(os.stat(path).st_mode)

def test_a_new_log_file(check, tmp_path):
  path = tmp_path / "slurp.log"
  setup_logging(str(path))
  logging.getLogger("slurp").info("ssh lab squeue")
  check("only for the user", mode(path) == 0o600, oct(mode(path)))
  check("logged to", "ssh lab squeue" in path.read_text(), path.read_text())

def test_an_existing_log_file(check, tmp_path):
  path = tmp_path / "slurp.log"
  path.write_text("an earlier run\n")
  path.chmod(0o644)
  setup_logging(str(path))
  logging.getLogger("slurp").info("this run")
  check("only for the user", mode(path) == 0o600, oct(mode(path)))
  check("appended", path.read_text().startswith("an earlier run\n") and "this run" in path.read_text(), path.read_text())

def test_a_device(check):
  setup_logging(os.devnull) # (not changed, and no error)
  check("/dev/null as it was", mode(os.devnull) == 0o666, oct(mode(os.devnull)))

def not_private(check, capsys, path):
  """setup_logging(path) twice: it says once, on stderr and in the log (which the app shows), that the file is not
  only for the user"""
  from slurp import state
  state.collector.drain()
  setup_logging(str(path))
  setup_logging(str(path))
  err = capsys.readouterr().err
  warnings = [m for _, m in state.collector.drain()]
  said = [line for line in err.splitlines() if "not only for you" in line]
  check("said on stderr, once", len(said) == 1 and str(path) in said[0], err)
  check("…and in the log, once", len(warnings) == 1 and "not only for you" in warnings[0], warnings)
  check("in the file too", "not only for you" in path.read_text(), path.read_text())
  return said[0] if said else ""

def test_a_log_file_of_another_user(check, tmp_path, monkeypatch, capsys):
  path = tmp_path / "slurp.log"
  path.write_text("")
  path.chmod(0o644)
  uid = os.getuid()
  monkeypatch.setattr(os, "getuid", lambda: uid + 1) # (as if the file were another user's)
  said = not_private(check, capsys, path)
  check("why", "another user" in said, said)
  check("not changed", mode(path) == 0o644, oct(mode(path)))

def test_a_log_file_whose_permissions_cannot_change(check, tmp_path, monkeypatch, capsys):
  path = tmp_path / "slurp.log"
  path.write_text("")
  path.chmod(0o644)
  def fchmod(fd, mode):
    raise PermissionError(1, "Operation not permitted")
  monkeypatch.setattr(os, "fchmod", fchmod)
  said = not_private(check, capsys, path)
  check("why", "cannot be changed" in said, said)

def test_a_private_one_said_nothing(check, tmp_path, capsys):
  from slurp import state
  state.collector.drain()
  setup_logging(str(tmp_path / "slurp.log"))
  setup_logging(os.devnull) # (a device: not the user's, nothing to say)
  check("nothing said", capsys.readouterr().err == "" and state.collector.drain() == [])
