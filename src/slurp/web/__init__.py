"""The web UI: slurp in a browser as a web page (NiceGUI), beside the Textual app (ui/). It runs in the app process, on
the same tabs and connections; browsers reach it through the session holder, which checks them (a web link's token, a
ticket per browser) and passes their requests on (server.py, links/holder.py, docs/remote/web-access.md).

It imports neither Textual nor slurp.ui (tests/web/test_imports.py): the app hands it what it shows (a core)."""

import re

INSTALL = 'pip install "slurp-ui[web]"'
NEEDS = (4, 1) # (nicegui: pyproject's web extra; 4.0 changed props, ids and defaults the pages rely on)

def missing():
  """None if the web UI can run here, else why not (with how to install what it needs)"""
  import importlib.metadata
  import importlib.util
  if importlib.util.find_spec("nicegui") is None:
    return f"the web UI needs the Python package nicegui ({INSTALL})"
  try:
    version = importlib.metadata.version("nicegui")
  except importlib.metadata.PackageNotFoundError:
    return None # (no metadata, e.g. from a checkout: taken as it is)
  if too_old(version):
    return f"the web UI needs nicegui {NEEDS[0]}.{NEEDS[1]} or newer, here is {version} ({INSTALL.replace('pip install', 'pip install -U')})"
  return None

def too_old(version):
  """Whether a version of nicegui ("4.0.2", "3.11.1", "4.1.0rc1") is older than the web UI needs"""
  m = re.match(r"(\d+)\.(\d+)", version or "")
  return m is not None and (int(m[1]), int(m[2])) < NEEDS
