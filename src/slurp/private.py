"""slurp's own files only for the user (its logs have hostnames, commands, paths, job ids): a log 0600, its state
directory ($XDG_STATE_HOME/slurp: holder.log, holder.err, links.log, transfers.json) 0700"""
import logging
import os
import stat

log = logging.getLogger("slurp")


def private_file(path):
  """Make the file at path (a log, appended to) only for the user: a new one 0600, one of an earlier run (made with the
  umask, usually 0644) set to 0600; a device (/dev/null, a terminal) is left as it is. -> None, or why the file is not
  only for the user (the caller says so). OSError: it cannot be opened (the caller's open says so too)."""
  fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
  try:
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or os.name != "posix": # (Windows: the user's profile is the user's)
      return None
    if st.st_uid != os.getuid():
      return "it belongs to another user"
    if stat.S_IMODE(st.st_mode) & 0o077:
      try:
        os.fchmod(fd, 0o600)
      except OSError as e:
        return f"its permissions cannot be changed: {e.strerror or e}"
    return None
  finally:
    os.close(fd)

_said = set() # the logs said to be readable by others (once each)

def private_log(path):
  """private_file(path); if it cannot be made only for the user: a warning in slurp's log, once. OSError: as there."""
  why = private_file(path)
  if why and path not in _said:
    _said.add(path)
    log.warning(f"{path} is not only for you ({why})")

def state_dir():
  return os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "slurp")

def make_dirs(path):
  """os.makedirs(path, exist_ok=True), but each folder it makes only for the user (0700, as XDG asks for what is made in
  its directories); one that exists is left as it is, except slurp's state directory: slurp's, set to 0700 (an earlier
  run made it with the umask, usually 0755) -> path. OSError: as makedirs."""
  if not os.path.isdir(path):
    parent = os.path.dirname(os.path.abspath(path))
    if parent != os.path.abspath(path):
      make_dirs(parent)
    try:
      os.mkdir(path, 0o700)
    except FileExistsError:
      if not os.path.isdir(path):
        raise
  if os.name == "posix" and os.path.abspath(path) == os.path.abspath(state_dir()):
    why = None
    try:
      st = os.stat(path)
      if st.st_uid != os.getuid():
        why = "it belongs to another user"
      elif stat.S_IMODE(st.st_mode) & 0o077:
        os.chmod(path, 0o700)
    except OSError as e:
      why = e.strerror or str(e)
    if why and path not in _said: # (once: it is made at every save of the links' log, the transfers)
      _said.add(path)
      log.warning(f"{path} is not only for you ({why})")
  return path

def make_state_dir():
  return make_dirs(state_dir())
