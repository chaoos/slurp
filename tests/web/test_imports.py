"""The web UI is a second frontend beside the Textual app: slurp.web imports neither Textual nor slurp.ui (it reaches
the app only through what the app hands it). Checked in a fresh interpreter that refuses those imports."""
import subprocess
import sys

BLOCKER = """
import sys
class Block:
  def find_spec(self, name, path=None, target=None):
    if name == "textual" or name.startswith("textual.") or name == "slurp.ui" or name.startswith("slurp.ui."):
      raise ImportError(f"{name} is not for the web UI")
    return None
sys.meta_path.insert(0, Block())
"""


def test_web_imports_no_textual(check):
  modules = ["slurp.web", "slurp.web.server", "slurp.web.pages"]
  code = BLOCKER + "".join(f"import {m}\n" for m in modules) + """
import importlib.util
if importlib.util.find_spec("nicegui"):
  import slurp.web.server as s
  s.import_nicegui()
  from slurp.web.server import WebServer
  from slurp.web import pages
  import nicegui
print("ok", sorted(m for m in sys.modules if m == "textual" or m.startswith(("textual.", "slurp.ui"))))
"""
  r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
  check("slurp.web (and NiceGUI with it) imports without Textual and without slurp.ui", r.returncode == 0 and r.stdout.strip() == "ok []",
        (r.stdout[-300:], r.stderr[-1200:]))
