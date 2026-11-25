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
  modules = ["slurp.web", "slurp.web.server", "slurp.web.pages", "slurp.web.hub", "slurp.web.workers", "slurp.web.view",
             "slurp.web.login", "slurp.web.joblist", "slurp.joblist", "slurp.web.cancel", "slurp.cancel", "slurp.web.arrayview",
             "slurp.arrayview"]
  modules += ["slurp.web.job_checks", "slurp.findings"] # (the Checks of a job)
  modules += ["slurp.web.job_diagnostics", "slurp.diagnostics", "slurp.web.job_progress", "slurp.jobprogress", "slurp.web.job_nodes",
              "slurp.jobnodes"] # (a job's diagnostics, progress, Run on the nodes)
  modules += ["slurp.web.job_actions", "slurp.jobactions"] # (a job's actions)
  modules += ["slurp.web.shells", "slurp.shells"] # (a browser's shells)
  code = BLOCKER + "".join(f"import {m}\n" for m in modules) + """
import asyncio, importlib.util
if importlib.util.find_spec("nicegui"): # (the code where the web UI imports things: its start, a page built and served)
  from slurp.web.server import WebServer
  class Core:
    def tabs(self):
      return [{"id": 0, "name": "Local", "where": "this machine", "connection": "● local", "level": "good"}]
    def cluster(self, uid):
      from slurp.state import ClusterState
      return ClusterState("Local")
  server = WebServer(Core())
  path = server.start()
  async def page():
    reader, writer = await asyncio.open_unix_connection(path)
    writer.write(b"GET / HTTP/1.1\\r\\nHost: localhost\\r\\nConnection: close\\r\\n\\r\\n")
    await writer.drain()
    data = await reader.read()
    writer.close()
    return data
  assert asyncio.run(page()).startswith(b"HTTP/1.1 200"), "no page"
  server.stop()
print("ok", sorted(m for m in sys.modules if m == "textual" or m.startswith(("textual.", "slurp.ui"))))
"""
  r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
  check("slurp.web runs without Textual and without slurp.ui: imported, started, a page built and served",
        r.returncode == 0 and r.stdout.strip() == "ok []",
        (r.stdout[-300:], r.stderr[-1200:]))
