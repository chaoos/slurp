"""The app's side of Old files in scratch for a browser (ui/webcore_storage.py, ui/scratchsearch.py), against the real
app, beside the foundation's test (test_web_core_stage4.py): the terminal's window and a browser show the ONE search
of the tab: what the browser aborts the terminal says with who did it, what the terminal aborts the browser hears as
the terminal's; Touch all my files there from a browser, with an exclude regex, on the real files (the files it matches
left alone; logged with the exclude and who did it); a page that is gone leaves the search (the last one: it stops)."""
import asyncio
import logging
import os
import time

import pytest

from slurp.ui.app import Slurp
from slurp.ui.screens.storage import ScratchScreen

from test_web_core_tabs import heard, until, web_runs

DAY = 86400


@pytest.fixture
def scratch(tmp_path, monkeypatch):
  d = tmp_path / "scratch"
  (d / "keep").mkdir(parents=True)
  now = time.time()
  for name, days in (("old.dat", 90), ("near.dat", 27), ("new.dat", 2), ("keep/kept.dat", 80)):
    p = d / name
    p.write_text("x" * 100)
    os.utime(p, (now - days * DAY, now - days * DAY))
  monkeypatch.setenv("SCRATCH", str(d))
  return d

def topic(pushed, name):
  return [data for _uid, t, data in pushed if t == name]

def status_of(screen):
  return str(screen.query_one("#scratch-status").render())


def test_the_terminal_and_a_browser_share_the_search(check, monkeypatch, tmp_path, scratch, caplog):
  stand_in = tmp_path / "bin"
  stand_in.mkdir()
  pids = tmp_path / "find.pids"
  (stand_in / "find").write_text(f"#!/bin/sh\necho $$ >> {pids}\nexec sleep 60\n")
  (stand_in / "find").chmod(0o755)
  path = os.environ["PATH"]
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, pushed, server = web_runs(app)
      local = app.clusters[0]
      caplog.set_level(logging.INFO, logger="slurp")
      # ---- the browser first, then the terminal's window: one search
      monkeypatch.setenv("PATH", f"{stand_in}:{path}")
      await core.scratch_view(local.uid, ("p1", "scratch"))
      ok = await until(pilot, lambda: pids.exists())
      app.action_scratch()
      ok = ok and await until(pilot, lambda: isinstance(app.screen, ScratchScreen) and app.screen.search is not None)
      screen = app.screen
      await pilot.pause(0.3)
      check("a browser's search, then the terminal's window: it shows the same one, ONE find", ok and screen.search is app.scratch_searches[local.uid]
            and len(pids.read_text().split()) == 1, pids.read_text() if pids.exists() else "")
      pid = int(pids.read_text().split()[0])
      check("Abort from the browser", await core.scratch_abort(local.uid, by="w1", page="p1"))
      ok = await until(pilot, lambda: "search aborted from a browser (through web link w1)" in status_of(screen))
      check("…the terminal's window says who did it", ok and str(screen.query_one("#scratch-search").label) == "Search", status_of(screen))
      check("…logged with who", any("aborted from a browser (through web link w1)" in r.message for r in caplog.records))
      check("…the find is stopped", await until(pilot, lambda: not os.path.exists(f"/proc/{pid}") or open(f"/proc/{pid}/stat").read().split()[2] == "Z"))
      pids.unlink()
      check("Search again from the browser: the terminal follows", await core.scratch_search(local.uid, str(scratch), "atime")
            and await until(pilot, lambda: pids.exists() and str(screen.query_one("#scratch-search").label) == "Abort"))
      await pilot.click("#scratch-search")
      ok = await until(pilot, lambda: topic(pushed, "scratch") and topic(pushed, "scratch")[-1]["state"] == "aborted")
      snap = topic(pushed, "scratch")[-1]
      check("Abort in the terminal: the browser hears it as the terminal's", ok and snap["status"] == ("search aborted in slurp's terminal", "yellow")
            and snap["aborted"] == {"by": None, "page": None}, snap)
      check("…the terminal says its own words", status_of(screen) == "search aborted", status_of(screen))
      # ---- the real find; Touch all my files there with an exclude, from the browser
      monkeypatch.setenv("PATH", path)
      check("the real find, from the browser", await core.scratch_search(local.uid, str(scratch), "atime"))
      ok = await until(pilot, lambda: app.scratch_searches[local.uid].result is not None and not app.scratch_searches[local.uid].worker, 20)
      result = app.scratch_searches[local.uid].result
      check("…its result in the terminal's table too", ok and screen.query_one("#scratch-files").row_count == 4, result)
      now = time.time()
      from slurp import storageview as SV
      check("Touch all my files there asked about another directory (another view searched elsewhere meanwhile): refused, nothing touched",
            await core.scratch_touch(local.uid, "touch-all", by="w1", page="p1", directory=str(scratch / "keep")) == SV.CHANGED
            and not app.scratch_searches[local.uid].touching and os.stat(scratch / "old.dat").st_atime < now - 80 * DAY)
      check("Touch all my files there except /keep/", await core.scratch_touch(local.uid, "touch-all", exclude="/keep/", by="w1", page="p1",
                                                                             directory=str(scratch)) is None)
      ok = await until(pilot, lambda: os.stat(scratch / "old.dat").st_atime > now - 60, 15)
      check("…every file of the user there touched (its access time), but the one the regex matches", ok
            and os.stat(scratch / "near.dat").st_atime > now - 60 and os.stat(scratch / "keep" / "kept.dat").st_atime < now - 70 * DAY
            and os.stat(scratch / "old.dat").st_mtime < now - 80 * DAY)
      check("…the terminal is told who did it", await heard(pilot, app, "touched all files from a browser (through web link w1)"))
      check("…every page too", topic(pushed, "tab-notice")[-1][1] == "touched all files from a browser (through web link w1)", topic(pushed, "tab-notice"))
      check("…logged with the exclude and who", any("touched all files" in r.message and "web link w1" in r.message
            and "except those matching /keep/" in r.message for r in caplog.records), [r.message for r in caplog.records][-3:])
      check("…then the search runs again", await until(pilot, lambda: app.scratch_searches[local.uid].result is not result, 20))
      # ---- the page gone: it leaves; the terminal's window keeps the search
      del server.pages["p1"]
      app.webui.tick()
      await pilot.pause(0.1)
      check("the browser's page gone: it left the search, the terminal's window keeps it", ("p1", "scratch") not in core.scratch_viewers
            and local.uid in app.scratch_searches and list(app.scratch_searches[local.uid].viewers) == [screen])
      app.action_close_view()
      # (its windows go after the next refresh: on a slow runner later than 0.3 s)
      check("…the terminal's window closed too: the search is forgotten", await until(pilot, lambda: local.uid not in (app.scratch_searches or {})))
  asyncio.run(main())


def test_the_terminals_window_joins_a_running_search(check, monkeypatch, tmp_path, scratch):
  stand_in = tmp_path / "bin"
  stand_in.mkdir()
  pids = tmp_path / "find.pids"
  (stand_in / "find").write_text(f"#!/bin/sh\necho $$ >> {pids}\nexec sleep 60\n")
  (stand_in / "find").chmod(0o755)
  monkeypatch.setenv("PATH", f"{stand_in}:{os.environ['PATH']}")
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, _server = web_runs(app)
      local = app.clusters[0]
      await core.scratch_view(local.uid, ("p1", "scratch"))
      await until(pilot, lambda: pids.exists())
      app.action_scratch()
      await until(pilot, lambda: isinstance(app.screen, ScratchScreen) and app.screen.search is not None)
      await pilot.pause(0.3)
      screen = app.screen
      shown = (str(screen.query_one("#scratch-search").label), screen.query_one("#scratch-dir").value)
      await core.scratch_unview(("p1", "scratch"))
      app.action_close_view()
      await pilot.pause(0.3)
      assert shown == ("Abort", str(scratch)), shown
  asyncio.run(main())


def test_the_terminals_window_after_a_touch_that_failed(check, monkeypatch, scratch):
  """A touch that failed (no new search follows): the terminal's window says its result again, not "touching …" """
  from slurp import storageview as SV
  from slurp.ui import scratchsearch
  def fails(*a, **kw):
    raise OSError("no touch")
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      local = app.clusters[0]
      app.action_scratch()
      await until(pilot, lambda: isinstance(app.screen, ScratchScreen) and app.screen.search is not None)
      screen = app.screen
      search = app.scratch_searches[local.uid]
      ok = await until(pilot, lambda: search.result is not None and search.worker is None, 20)
      before = status_of(screen)
      check("the window joined the tab's search: its result", ok and screen.query_one("#scratch-files").row_count == 4, before)
      monkeypatch.setattr(scratchsearch, "touch_files", fails)
      screen.touch([str(scratch / "old.dat")], "atime", None)
      check("a touch: said while it runs", status_of(screen) == SV.TOUCHING, status_of(screen))
      ok = await until(pilot, lambda: not search.touching)
      await pilot.pause(0.1)
      check("…it failed: the result is said again, no new search", ok and status_of(screen) == before and search.worker is None, status_of(screen))
  asyncio.run(main())


def test_a_browsers_abort_after_the_terminals(check, monkeypatch, tmp_path, scratch):
  """The terminal aborted a search before: a later one a browser starts and aborts is said with who did it (the
  terminal's window took every later Abort for its own)"""
  stand_in = tmp_path / "bin"
  stand_in.mkdir()
  pids = tmp_path / "find.pids"
  (stand_in / "find").write_text(f"#!/bin/sh\necho $$ >> {pids}\nexec sleep 60\n")
  (stand_in / "find").chmod(0o755)
  monkeypatch.setenv("PATH", f"{stand_in}:{os.environ['PATH']}")
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, _server = web_runs(app)
      local = app.clusters[0]
      app.action_scratch()
      ok = await until(pilot, lambda: isinstance(app.screen, ScratchScreen) and app.screen.search is not None and pids.exists())
      screen = app.screen
      await core.scratch_view(local.uid, ("p1", "scratch 1"))
      await until(pilot, lambda: str(screen.query_one("#scratch-search").label) == "Abort")
      await pilot.click("#scratch-search")
      ok = ok and await until(pilot, lambda: status_of(screen) == "search aborted")
      check("the terminal's Abort: its own words", ok, status_of(screen))
      check("a browser's Search", await core.scratch_search(local.uid, str(scratch), "atime")
            and await until(pilot, lambda: str(screen.query_one("#scratch-search").label) == "Abort"))
      check("…and its Abort", await core.scratch_abort(local.uid, by="w1", page="p1"))
      ok = await until(pilot, lambda: "search aborted from a browser (through web link w1)" in status_of(screen))
      check("…the terminal's window says who did it", ok, status_of(screen))
      await core.scratch_unview(("p1", "scratch 1"))
      app.action_close_view()
      await pilot.pause(0.3)
  asyncio.run(main())


def test_a_touch_is_logged_with_the_directory_touched(check, monkeypatch, tmp_path, scratch, caplog):
  """Touch selected while another view's search elsewhere runs: logged with the directory of the result it touched
  (the search's directory is the new one by then)"""
  stand_in = tmp_path / "bin"
  stand_in.mkdir()
  (stand_in / "find").write_text("#!/bin/sh\nexec sleep 60\n")
  (stand_in / "find").chmod(0o755)
  path = os.environ["PATH"]
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, _server = web_runs(app)
      local = app.clusters[0]
      caplog.set_level(logging.INFO, logger="slurp")
      await core.scratch_view(local.uid, ("p1", "scratch 1"))
      s = app.scratch_searches[local.uid]
      ok = await until(pilot, lambda: s.result is not None and s.worker is None, 20)
      old = next(f["path"] for f in s.result["files"] if f["path"].endswith("/old.dat"))
      monkeypatch.setenv("PATH", f"{stand_in}:{path}")
      check("the result of the scratch directory; another view searches in keep/", ok
            and await core.scratch_search(local.uid, str(scratch / "keep"), "atime") and s.directory == str(scratch / "keep"))
      check("…Touch selected on the result's file meanwhile", await core.scratch_touch(local.uid, "touch-selected", paths=[old], by="w1", page="p1") is None)
      ok = await until(pilot, lambda: any("touched" in r.message for r in caplog.records), 10)
      line = next((r.message for r in caplog.records if "touched" in r.message), "")
      check("…logged with the directory touched, not the new search's", ok and f" in {scratch} from a browser (through web link w1)" in line, line)
      await core.scratch_abort(local.uid, by="w1", page="p1")
      await core.scratch_unview(("p1", "scratch 1"))
      await pilot.pause(0.2)
  asyncio.run(main())
