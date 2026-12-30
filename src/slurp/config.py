"""The settings slurp keeps between runs, in ~/.config/slurp/config.json ($XDG_CONFIG_HOME): the theme, the tabs,
and the files chosen for the progress of jobs"""

import copy
import json
import os
import tempfile
import threading

from .state import log

_lock = threading.Lock()

def config_path():
  return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "slurp", "config.json")

_cache = {} # path: ((inode, mtime, size), the settings read): the file is read again only when it changed

def read_config():
  """The stored settings ({}: there are none); a copy of their own for the caller. OSError, ValueError: the file cannot be
  read. It is read again only when it changed (the views ask for settings every second: on NFS a read is slow)"""
  path = config_path()
  try:
    st = os.stat(path)
    key = (st.st_ino, st.st_mtime_ns, st.st_size)
    cached = _cache.get(path)
    if cached is not None and cached[0] == key:
      return copy.deepcopy(cached[1])
    with open(path) as f:
      data = json.load(f)
  except FileNotFoundError:
    _cache.pop(path, None)
    return {}
  if not isinstance(data, dict):
    raise ValueError("no settings in it")
  _cache[path] = (key, data)
  return copy.deepcopy(data)

def load_config():
  """The stored settings ({} if there are none or the file cannot be read: logged)"""
  try:
    return read_config()
  except (OSError, ValueError) as e:
    log.warning(f"cannot read {config_path()}: {e}")
    return {}

def set_aside(path):
  """The file gets another name, in its folder (returned)"""
  aside, n = f"{path}.unreadable", 1
  while os.path.lexists(aside):
    n += 1
    aside = f"{path}.unreadable-{n}"
  os.rename(path, aside)
  return os.path.basename(aside)

def update_config(**changes):
  """Store settings (the others stay); written atomically, errors only logged"""
  modify_config(lambda data: data.update(changes))

def modify_config(change):
  """change(data) on the stored settings as they are now, written at once (another writer of this process waits
  meanwhile: what it wrote stays); written atomically, errors only logged. A file that cannot be read (edited by hand, with
  a comma too many) is kept beside the new one, which would take its place with nothing but this change; said, and once
  more at the next start (ui/restore.py), as nobody sees it when slurp is just ending"""
  with _lock:
    path = config_path()
    try:
      try:
        data = read_config()
      except (ValueError, PermissionError) as e:
        data = {"unreadable": f"cannot read {path}: {e}; it is kept beside it as {set_aside(path)}, slurp goes on with new settings"}
        log.warning(data["unreadable"])
      change(data)
      os.makedirs(os.path.dirname(path), exist_ok=True)
      fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".config.")
      with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2, sort_keys=True)
      os.replace(tmp, path)
    except OSError as e:
      log.warning(f"cannot write {path}: {e}")

# How long a shell of a browser (the web UI) keeps running after its page lost its connection (a reload, a closed browser
# tab, a locked phone), so that the same browser tab gets it back: "web_shell_minutes" (default, smallest, largest; 0: a
# short drop's time, web/away.py's RECONNECT)
WEB_SHELL_MINUTES = (5, 0, 1440)

def web_shell_seconds():
  """How long a browser's shell is kept after its page lost its connection, in seconds ("web_shell_minutes" of the config;
  SLURP_WEB_SHELL_SECONDS overrides it: the tests wait seconds, not minutes)"""
  default, low, high = WEB_SHELL_MINUTES
  try:
    return max(float(os.environ["SLURP_WEB_SHELL_SECONDS"]), 0.0)
  except (KeyError, ValueError):
    pass
  try:
    minutes = int(load_config().get("web_shell_minutes", default))
  except (TypeError, ValueError):
    minutes = default
  return min(max(minutes, low), high) * 60.0
