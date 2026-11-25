"""A path opens in its view (web/files.py), in a subtab of this browser's on the tab, decided in a worker: a directory,
a text file; a binary file and a missing one are said so, without a subtab; one opened again shows its subtab"""
import asyncio
import gc

import pytest

pytest.importorskip("nicegui")

from slurp.state import ClusterState  # noqa: E402


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def test_a_path_opens_in_its_view(check, core, monkeypatch, tmp_path):
  from slurp.web import files
  from slurp.web.view import TabPanel
  made = []
  class Fake:
    def __init__(self, panel, box, path, **how):
      made.append((self.kind, path, how))
  def view_class(kind):
    return type(kind, (Fake,), {"kind": kind})
  monkeypatch.setattr(files, "view_class", view_class)
  (tmp_path / "run").mkdir()
  (tmp_path / "out.log").write_text("step 1/10\n")
  (tmp_path / "a.bin").write_bytes(b"\0\1binary")
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = ClusterState("Local")
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("Jobs")
    panel = next(o for o in gc.get_objects() if isinstance(o, TabPanel))
    panel.open_path(str(tmp_path / "run"))
    panel.open_path(str(tmp_path / "out.log"), at_end=True, follow=True)
    ok = await until(lambda: len(made) == 2)
    check("a directory, a text file: each in its view (how it opens passed on)", ok and sorted(made, key=lambda m: m[0]) == [
      ("dir", str(tmp_path / "run"), {}), ("text", str(tmp_path / "out.log"), {"at_end": True, "follow": True})], made)
    check("…in subtabs of their own, named by the file", {f"path {tmp_path}/run", f"path {tmp_path}/out.log"} <= set(panel.views)
          and panel.views[f"path {tmp_path}/out.log"][0].label == "out.log", list(panel.views))
    panel.open_path(str(tmp_path / "out.log"))
    await asyncio.sleep(0.3)
    check("opened again: its subtab shown, no second view", len(made) == 2 and panel.subtabs.value == f"path {tmp_path}/out.log")
    panel.open_path(str(tmp_path / "a.bin"))
    panel.open_path(str(tmp_path / "gone"))
    await user.should_see(f"{tmp_path}/a.bin is a binary file")
    await user.should_see(f"{tmp_path}/gone does not exist (yet)")
    check("binary, missing: said so, no subtab", len(made) == 2)
  from test_pages import simulate
  simulate(core, scenario)


def test_a_tab_gone_or_not_connected_reads_nothing_here(check, core, tmp_path):
  """The connection a view's work gets: the tab's; a tab closed meanwhile, or not connected, is none that reads this
  machine's files instead (None meant this machine: a path of the cluster read here)"""
  from types import SimpleNamespace as NS
  from slurp.cluster import remote
  from slurp.web import files
  (tmp_path / "here").write_text("this machine's")
  lab = ClusterState("lab", "lab")
  core.clusters[21] = lab
  panel = NS(view=NS(core=core), uid=21, row={"destination": "lab"})
  results = []
  for gone in (False, True):
    if gone:
      del core.clusters[21]
    c = files.connection(panel)
    remote._thread.conn = c
    try:
      try:
        results.append(remote.fs_read(str(tmp_path / "here")))
      except OSError as e:
        results.append(str(e))
    finally:
      del remote._thread.conn
  check("not connected: said, not read here; closed: the same", results == ["not connected to lab", "its tab is closed"], results)
  core.clusters[22] = ClusterState("Local")
  check("a local tab: this machine", files.connection(NS(view=NS(core=core), uid=22)) is None)
