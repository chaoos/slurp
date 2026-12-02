"""The settings slurp keeps between runs, in ~/.config/slurp/config.json ($XDG_CONFIG_HOME): the theme, the tabs,
and the files chosen for the progress of jobs"""

import json
import os
import tempfile
import threading

from .state import log

_lock = threading.Lock()

def config_path():
  return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "slurp", "config.json")

def load_config():
  """The stored settings ({} if there are none or the file cannot be read)"""
  try:
    with open(config_path()) as f:
      data = json.load(f)
    return data if isinstance(data, dict) else {}
  except FileNotFoundError:
    return {}
  except (OSError, ValueError) as e:
    log.warning(f"cannot read {config_path()}: {e}")
    return {}

def update_config(**changes):
  """Store settings (the others stay); written atomically, errors only logged"""
  modify_config(lambda data: data.update(changes))

def modify_config(change):
  """change(data) on the stored settings as they are now, written at once (another writer of this process waits
  meanwhile: what it wrote stays); written atomically, errors only logged"""
  with _lock:
    data = load_config()
    change(data)
    path = config_path()
    try:
      os.makedirs(os.path.dirname(path), exist_ok=True)
      fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".config.")
      with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2, sort_keys=True)
      os.replace(tmp, path)
    except OSError as e:
      log.warning(f"cannot write {path}: {e}")

# How long a shell of a browser (the web UI) keeps running after its page went, so that the same browser tab gets it
# back: "web_shell_minutes" (default, smallest, largest; 0: it ends with its page)
WEB_SHELL_MINUTES = (5, 0, 1440)

def web_shell_seconds():
  """How long a browser's shell is kept after its page went, in seconds ("web_shell_minutes" of the config;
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
