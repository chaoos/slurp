"""An ELF core dump in the web UI (NiceGUI's simulated browser): the TUI's core view. It opens in its subtab: what the
core is from (gdb --batch's info proc, a stand-in here, with the tab's connection), its size and date; Open with GDB:
the command, editable (with the program when it is there), then GDB in a shell of this browser's"""
import asyncio
import gc
from types import SimpleNamespace

import pytest

pytest.importorskip("nicegui")

from slurp import coreview  # noqa: E402
from slurp.cluster import remote  # noqa: E402
from slurp.state import ClusterState  # noqa: E402

SEE = 30


async def until(cond, t=8):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def a_core(path):
  core = bytearray(4096)
  core[:4], core[5], core[16:18] = b"\x7fELF", 1, (4).to_bytes(2, "little") # (ELF, little endian, ET_CORE)
  path.write_bytes(bytes(core))


def test_a_core_dump(check, core, monkeypatch, tmp_path):
  from nicegui import ui
  from slurp.web import shells
  from slurp.web.view import TabPanel
  from nicekit import emit
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.rows[1] = dict(core.rows[1], in_tui=False)
  core.clusters[10] = ClusterState("Local")
  dump, app = tmp_path / "core.4242", tmp_path / "app"
  a_core(dump)
  app.write_text("")
  asked = []
  monkeypatch.setattr(coreview.shutil, "which", lambda name: "/usr/bin/gdb")
  def run_cmd(args, timeout=60, **kw):
    asked.append((args, remote.tab_name()))
    return SimpleNamespace(returncode=0, stdout=f"process 4242\ncmdline = '{app} --input in.dat'\ncwd = '{tmp_path}'\nexe = '{app}'\n",
                           stderr="")
  monkeypatch.setattr(coreview, "run_cmd", run_cmd)
  opened = []
  async def open_in(panel, args, title):
    opened.append((args, title))
  monkeypatch.setattr(shells, "open_in", open_in)
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("Jobs")
    panel = next(o for o in gc.get_objects() if isinstance(o, TabPanel))
    panel.open_path(str(dump))
    await user.should_see("ELF core dump", retries=SEE)
    await user.should_see(str(app), retries=SEE)
    view = panel.views[f"path {dump}"][2]
    shown = [label.text for label in view.info.default_slot.children]
    check("a core dump opens in its view: type, file, size, date, what it is from (gdb --batch info proc, on the tab's machine)",
          shown[:6] == ["Type", "ELF core dump", "File", str(dump), "Size", "4.1 kB"] and "Executable" in shown
          and f"{app} --input in.dat" in shown and str(tmp_path) in shown and "Process details" not in shown
          and asked == [(["/usr/bin/gdb", "--batch", "--nx", f"--core={dump}", "-ex", "info proc"], "Local")], (shown, asked))
    emit(next(b for b in user.find(kind=ui.button).elements if b.text == "Open with GDB"), "click", {})
    await user.should_see("Open core dump with GDB", retries=SEE)
    await user.should_see("Arguments are parsed as a command line; shell operators and expansion are not evaluated.")
    command = next(i for i in user.find(ui.input).elements if i.label == "Command (editable)")
    check("GDB: the command, with the program (it is there)", command.value == f"gdb {app} {dump}", command.value)
    command.value = ""
    emit(next(b for b in user.find(kind=ui.button).elements if b.text == "Run in a shell"), "click", {})
    await user.should_see("Enter a command to run", retries=SEE)
    command.value = f"gdb -q {app} {dump}"
    emit(next(b for b in user.find(kind=ui.button).elements if b.text == "Run in a shell"), "click", {})
    ok = await until(lambda: opened)
    check("Run: GDB as edited, in a shell of this browser's", ok and opened == [(["gdb", "-q", str(app), str(dump)], "GDB · core.4242")],
          opened)
  from test_pages import simulate
  simulate(core, scenario)


def test_no_gdb_and_a_tab_not_connected(check, core, monkeypatch):
  """No gdb: said in place of the process details; the GDB command then names the core alone. A tab not connected:
  said so, nothing read"""
  from slurp.web import files
  from slurp.web.view import TabPanel
  cluster = ClusterState("daint", "daint")
  core.clusters[11] = cluster
  monkeypatch.setattr(coreview, "inspect", lambda path: ({}, "gdb was not found on PATH", (2048, 0.0), False))
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("Jobs")
    panel = next(o for o in gc.get_objects() if isinstance(o, TabPanel))
    with user.client:
      files.show(panel, "core", "/scratch/core.1")
    await user.should_see("not connected to daint", retries=SEE)
    view = panel.views["path /scratch/core.1"][2]
    shown = [label.text for label in view.info.default_slot.children]
    check("not connected: said so, the process details not read", "Reading process details with GDB …" in shown, shown)
    class Connection:
      destination, ready, state = "daint", True, "ready"
    cluster.connection = Connection()
    with view.box:
      view.inspect()
    await user.should_see("gdb was not found on PATH", retries=SEE)
    check("no gdb: said so; GDB would open the core alone", coreview.gdb_args(view.path, view.process_info, view.exe_exists)
          == ["gdb", "--core=/scratch/core.1"])
  from test_pages import simulate
  simulate(core, scenario)
