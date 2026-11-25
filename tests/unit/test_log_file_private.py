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
