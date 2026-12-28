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
  modules = ["slurp.web", "slurp.web.server", "slurp.web.away", "slurp.web.pages", "slurp.web.hub", "slurp.web.workers", "slurp.web.view",
             "slurp.web.login", "slurp.web.joblist", "slurp.joblist", "slurp.web.cancel", "slurp.cancel", "slurp.web.arrayview",
             "slurp.arrayview"]
  modules += ["slurp.web.job_checks", "slurp.findings"] # (the Checks of a job)
  modules += ["slurp.web.job_diagnostics", "slurp.diagnostics", "slurp.web.job_progress", "slurp.jobprogress", "slurp.web.job_nodes",
              "slurp.jobnodes"] # (a job's diagnostics, progress, Run on the nodes)
  modules += ["slurp.web.job_actions", "slurp.jobactions"] # (a job's actions)
  modules += ["slurp.web.shells", "slurp.shells"] # (a browser's shells)
  modules += ["slurp.web.files", "slurp.files", "slurp.web.pager", "slurp.web.markdownview"] # (files: the pager, Markdown)
  modules += ["slurp.web.findings_list", "slurp.web.scriptview", "slurp.scriptview"] # (a job script)
  modules += ["slurp.web.coreview", "slurp.coreview"] # (a core dump)
  modules += ["slurp.web.dirview", "slurp.web.filepick", "slurp.web.download"] # (directories, the file picker, downloads)
  modules += ["slurp.transferview", "slurp.transferlist", "slurp.transferwizard", "slurp.endpointview"] # (transfers: what both frontends show of them)
  modules += ["slurp.web.transfers", "slurp.web.transferlist", "slurp.web.chosenrow", "slurp.web.flow", "slurp.web.transferview", "slurp.web.transfer_login",
              "slurp.web.transfer_runs", "slurp.web.transferwizard", "slurp.web.pathpick", "slurp.web.endpoints", "slurp.web.endpoint_forms"] # (the Transfers tab)
  modules += ["slurp.web.jobview", "slurp.web.clipboard"] # (a job's view, the browser's clipboard)
  modules += ["slurp.linkview", "slurp.web.links", "slurp.web.linksetup", "slurp.web.linkwindow", "slurp.web.linklist", "slurp.web.drive"] # (links, drives)
  modules += ["slurp.phoneview", "slurp.web.phones"] # (Open on a phone)
  modules += ["slurp.sshform", "slurp.connview", "slurp.web.tabs", "slurp.web.sshform", "slurp.web.tabsbar", "slurp.web.tabmove", "slurp.web.connwindow"] # (the tabs themselves)
  modules += ["slurp.web.sitepick", "slurp.web.sshbrowse", "slurp.web.sshcheck"] # (the SSH form's chooser of a site's cluster, Browse…, the check)
  modules += ["slurp.web.menu", "slurp.categoryview", "slurp.web.categories", "slurp.web.category_rules", "slurp.optionsview",
              "slurp.web.options"] # (the ☰ menu, the categories window and its rules, Options)
  modules += ["slurp.newscript", "slurp.web.newscript", "slurp.web.interactive"] # (the job wizard: New job script, Interactive job)
  modules += ["slurp.clusterinfo", "slurp.overviewview", "slurp.storageview", "slurp.h5view", "slurp.helptexts", "slurp.helptexts_web",
              "slurp.about", "slurp.update", "slurp.web.help", "slurp.web.update", "slurp.web.overview", "slurp.web.clusterinfo",
              "slurp.web.quota", "slurp.web.scratch", "slurp.web.h5view", "slurp.web.guides", "slurp.web.catalogue",
              "slurp.web.about", "slurp.web.theme", "slurp.web.narrow", "slurp.web.toast", "slurp.web.busy", "slurp.web.grid",
              "slurp.web.viewbox", "slurp.web.panes", "slurp.web.termkeys", "slurp.web.fields", "slurp.web.pull"] # (M5's stage 4: the overview, Health, Quota, scratch, HDF5, the documents, the help, updates; the look, toasts, busy controls, the views' boxes, a list beside what it leads to, a terminal's keys, a phone's fields, what a finger pulls down)
  import pathlib
  import slurp.web
  there = {f"slurp.web.{f.stem}" for f in pathlib.Path(slurp.web.__file__).parent.glob("*.py") if f.stem != "__init__"}
  later = {"slurp.web.pagertext", "slurp.web.h5tree"} # (imported below: they need nicegui)
  check("every module of slurp.web is among them (pagertext, h5tree: imported below, they need nicegui)", there - set(modules) == later,
        sorted(there - set(modules)))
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
    def transfers(self):
      from slurp import transferlist
      return transferlist.no_snapshot()
    def links(self):
      from slurp import linkview
      return linkview.no_links()
    def start_page(self):
      return "overview"
    async def update_info(self):
      return {"version": None, "current": "0", "how": "pip", "command": "pip install -U slurp-ui"}
  server = WebServer(Core())
  path = server.start()
  import slurp.web.pagertext # (the pager's text in the page: with nicegui)
  import slurp.web.h5tree # (an HDF5 file's tree in the page: with nicegui)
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


def test_nicegui_too_old(check, monkeypatch):
  """W on an older nicegui (installed before, without the web extra): no web UI, and why, as without nicegui"""
  import importlib.metadata
  from slurp import web
  check("versions", [web.too_old(v) for v in ("3.11.1", "4.0.2", "4.1.0", "4.1.0rc1", "4.10", "5.0")]
        == [True, True, False, False, False, False])
  monkeypatch.setattr(importlib.metadata, "version", lambda name: "4.0.2")
  why = web.missing()
  check("…said, with how to update", why == 'the web UI needs nicegui 4.1 or newer, here is 4.0.2 (pip install -U "slurp-ui[web]")', why)
