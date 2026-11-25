"""slurp's own files only for the user (its logs have hostnames, commands, paths, job ids): a log 0600"""
import os
import stat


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
