"""M2's views together, through the real dispatch (web/files.py): on a local tab, a directory, a log, a Markdown file,
a job script and a core dump each open in their own view, in subtabs of the browser's; a file clicked in the directory
view opens in its view too"""
import asyncio

import pytest

pytest.importorskip("nicegui")

from slurp.state import ClusterState  # noqa: E402
from nicekit import of_page


async def until(cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def test_each_file_in_its_view(check, core, tmp_path, monkeypatch):
  from slurp.web.coreview import CoreView
  from slurp.web.dirview import DirView
  from slurp.web.markdownview import MarkdownView
  from slurp.web.pager import Pager
  from slurp.web.scriptview import ScriptView
  from slurp.web.view import TabPanel
  import slurp.coreview as cv
  monkeypatch.setattr(cv, "inspect_core_file", lambda path: ({"exe": "/w/app"}, "")) # (no gdb needed)
  (tmp_path / "run").mkdir()
  (tmp_path / "run" / "slurm-1.out").write_text("".join(f"line {i}\n" for i in range(50)))
  (tmp_path / "README.md").write_text("# Runs\n\nsee [the log](run/slurm-1.out)\n")
  (tmp_path / "job.sh").write_text("#!/bin/bash\n#SBATCH --nodes=1\n#SBATCH --time=00:10:00\nsrun ./app\n")
  core_file = bytearray(64)
  core_file[:4], core_file[5], core_file[16:18] = b"\x7fELF", 1, (4).to_bytes(2, "little")
  (tmp_path / "core.42").write_bytes(bytes(core_file))
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = ClusterState("Local")
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("Jobs")
    panel = of_page(TabPanel)
    wanted = {"run": DirView, "run/slurm-1.out": Pager, "README.md": MarkdownView, "job.sh": ScriptView, "core.42": CoreView}
    for name in wanted:
      panel.open_path(str(tmp_path / name))
    def made():
      return {name: type(panel.views[f"path {tmp_path / name}"][2]) for name in wanted if panel.views.get(f"path {tmp_path / name}", (0, 0, None))[2] is not None}
    ok = await until(lambda: made() == wanted)
    check("each in its view: a directory, a log, Markdown, a job script, a core dump", ok, made())
    labels = {name: panel.views[f"path {tmp_path / name}"][0].label for name in ("run", "job.sh")}
    check("…labelled as the TUI's: a directory by its path with a slash, a file by its name",
          labels == {"run": (str(tmp_path / "run") + "/")[:40], "job.sh": "job.sh"}, labels)
    for name in ("run", "README.md"):
      panel.close_view(f"path {tmp_path / name}")
    panel.close_view(f"path {tmp_path / 'run/slurm-1.out'}")
    panel.open_path(str(tmp_path / "run"))
    ok = await until(lambda: panel.views.get(f"path {tmp_path / 'run'}", (0, 0, None))[2] is not None)
    dirview = panel.views[f"path {tmp_path / 'run'}"][2]
    ok = ok and await until(lambda: any(r.get("name") == "slurm-1.out" or "slurm-1.out" in str(r) for r in dirview_rows(dirview)))
    check("the directory lists its file", ok, dirview_rows(dirview))
    from nicekit import emit
    table = next(e for e in dirview.box.descendants() if e.__class__.__name__ == "Table")
    emit(table, "rowClick", [{}, {"key": "slurm-1.out"}, 0]) # (a click on the file's row)
    ok = await until(lambda: isinstance(panel.views.get(f"path {tmp_path / 'run/slurm-1.out'}", (None, None, None))[2], Pager))
    check("…a click on it: its view, the pager, in a subtab of its own", ok, list(panel.views))
  from test_pages import simulate
  simulate(core, scenario)


def dirview_rows(view):
  from nicegui import ui
  tables = [e for e in view.box.descendants() if isinstance(e, ui.table)] if hasattr(view, "box") else []
  return tables[0].rows if tables else []
