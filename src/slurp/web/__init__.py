"""The web UI: slurp in a browser as a web page (NiceGUI), beside the Textual app (ui/). It runs in the app process, on
the same tabs and connections; browsers reach it through the session holder, which checks them (a web link's token, a
ticket per browser) and passes their requests on (server.py, links/holder.py, docs/remote/web-access.md).

It imports neither Textual nor slurp.ui (tests/web/test_imports.py): the app hands it what it shows (a core)."""

INSTALL = 'pip install "slurp-ui[web]"'

def missing():
  """None if the web UI can run here, else why not (with how to install what it needs)"""
  import importlib.util
  if importlib.util.find_spec("nicegui") is None:
    return f"the web UI needs the Python package nicegui ({INSTALL})"
  return None
