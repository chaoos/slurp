"""The app's side of M5's stage 4 in a browser (ui/webcore_overview.py, webcore_storage.py, webcore_h5.py,
webcore_docs.py), against the real app: the overview's ONE load per tab, shared by the terminal and two browsers (and
Health's Reload joining it), published on the tab's "overview" without secrets; Quota in a worker bound to the tab's
connection, a newer ask aborting the one before; the tab's ONE search of old files in scratch, joined by a second
view, kept while one view shows it, aborted for all (the stand-in find killed), and Touch logged with who did it and
said to every view; an HDF5 file opened, read in pages and closed (also when its page is gone); the facts for the
guides; About's facts; Check for updates and Skip this version from a browser."""
import asyncio
import logging
import os
import threading
import time

import pytest

from slurp import clusterinfo, overviewview as OV, update
from slurp.cluster import remote, storage
from slurp.config import load_config
from slurp.ui.app import Slurp

from test_web_core_tabs import heard, until, web_runs


def topic(pushed, name):
  return [data for _uid, t, data in pushed if t == name]

def info(nodes=20):
  import collections
  from datetime import datetime
  return {"facts": None, "errors": [], "time": datetime.now(), "failed": False, "slurm": "23.11.4", "nodes": nodes,
          "states": collections.Counter({"idle": nodes}), "flags": collections.Counter(), "partitions": [], "reasons": [],
          "jobs": collections.Counter(), "job_nodes": collections.Counter(), "pending_reasons": collections.Counter(), "reservations": []}


def test_one_overview_load_per_tab(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      core, pushed, _server = web_runs(app)
      local = app.clusters[0]
      local.no_slurm = False # (the test's machine has none: the overview would not ask)
      gate, calls = threading.Event(), []
      sentinel = object()
      monkeypatch.setattr(remote, "ssh_connection", sentinel) # (the terminal's active tab's: never this one)
      def stand_in(slurm=True):
        calls.append(remote.conn())
        gate.wait(5)
        return info()
      monkeypatch.setattr(clusterinfo, "cluster_info", stand_in)
      first = await core.overview(local.uid)
      check("a browser shows the overview: the tab's load starts, said so", first["loading"] and first["health"] == [("asking the cluster …", "yellow")]
            and first["about"] == "the machine slurp runs on" and topic(pushed, "overview")[-1]["loading"], first)
      second = await core.overview(local.uid)
      app.load_overview(local) # (the terminal's overview, shown meanwhile)
      health = await core.health(local.uid, reload=True)
      check("…a second browser, the terminal and Health's Reload join it: ONE load", await until(pilot, lambda: len(calls) == 1)
            and second["loading"] and health["fetching"] and len(calls) == 1, calls)
      check("…in a worker bound to the tab's connection (a local tab: none), not the terminal's", calls == [None], calls)
      gate.set()
      await until(pilot, lambda: not OV.data(local).get("loading"))
      done = topic(pushed, "overview")[-1]
      check("its answer to every page: health, Slurm, nodes", not done["loading"] and done["level"] == "good" and done["slurm"] == "23.11.4"
            and done["nodes"] == 20 and done["health"] == [("● healthy: all 20 nodes usable", "bold green")], done)
      check("…nothing of the login but ssh's last two lines (a local tab: none)", done["said"] == [] and "password" not in repr(done).lower())
      again = await core.overview(local.uid)
      check("asked again while fresh: no new load", not again["loading"] and len(calls) == 1)
      monkeypatch.setattr(OV, "STALE", -1)
      await core.overview(local.uid)
      check("…older than STALE: asked again, as the terminal's overview", await until(pilot, lambda: len(calls) == 2), calls)
      await until(pilot, lambda: not OV.data(local).get("loading"))
      h = await core.health(local.uid)
      check("Health: the overview's answer, its sections (the web's words)", h["level"] == "good" and [s["title"] for s in h["sections"]][:2] == ["Health", "Occupancy"]
            and h["not_connected"] is None and h["time"], h)
      check("…a tab closed: None", await core.overview(99999) is None and await core.health(99999) is None)
      check("start_page: the terminal's setting, in the page's words", core.start_page() == "jobs")
  asyncio.run(main())


def test_quota_in_the_tabs_worker(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, _server = web_runs(app)
      local = app.clusters[0]
      sentinel = object()
      monkeypatch.setattr(remote, "ssh_connection", sentinel)
      seen, gate = [], threading.Event()
      from datetime import datetime
      def quota_info():
        seen.append(remote.conn())
        if len(seen) == 1:
          gate.wait(5)
        return {"time": datetime.now(), "user": "me", "dirs": {"SCRATCH": "/s"}, "site": "", "errors": [],
                "entries": [{"filesystem": "/s", "kind": "user", "name": "me", "kb": 10, "kb_soft": 0, "kb_hard": 100, "files": 1,
                             "files_soft": 0, "files_hard": 0, "over": False}]}
      monkeypatch.setattr(storage, "quota_info", quota_info)
      slow = asyncio.ensure_future(core.quota(local.uid, ("p1", "quota")))
      await until(pilot, lambda: len(seen) == 1)
      newer = await core.quota(local.uid, ("p1", "quota"))
      gate.set()
      older = await slow
      check("Quota: in a worker bound to the tab's connection (none: local), not the terminal's", seen == [None, None], seen)
      check("…its rows and notes", newer["rows"][0]["space"] == (0.1, "green") and newer["title"].startswith(f"Quota on {local.name} · as of"), newer)
      check("…a newer ask of the same page aborts the one before", older == {"aborted": True}, older)
      await core.quota_stop(("p1", "quota"))
  asyncio.run(main())


@pytest.fixture
def scratch(tmp_path, monkeypatch):
  d = tmp_path / "scratch"
  d.mkdir()
  now = time.time()
  for name, days in (("old1.dat", 90), ("old2.dat", 45), ("new.dat", 2)):
    p = d / name
    p.write_text("x" * 100)
    os.utime(p, (now - days * 86400, now - days * 86400))
  monkeypatch.setenv("SCRATCH", str(d))
  return d


def test_one_scratch_search_per_tab(check, monkeypatch, tmp_path, scratch, caplog):
  stand_in = tmp_path / "bin"
  stand_in.mkdir()
  pids = tmp_path / "find.pids"
  (stand_in / "find").write_text(f"#!/bin/sh\necho $$ >> {pids}\nexec sleep 60\n")
  (stand_in / "find").chmod(0o755)
  def alive(pid):
    try:
      return open(f"/proc/{pid}/stat").read().split()[2] != "Z"
    except OSError:
      return False
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, pushed, _server = web_runs(app)
      local = app.clusters[0]
      path = os.environ["PATH"]
      monkeypatch.setenv("PATH", f"{stand_in}:{path}") # (a find that runs until it is stopped)
      first = await core.scratch_view(local.uid, ("p1", "scratch"))
      check("a page shows old files in scratch: $SCRATCH looked up", first["state"] == "dir")
      ok = await until(pilot, lambda: pids.exists())
      second = await core.scratch_view(local.uid, ("p2", "scratch"))
      app.scratch_join(local, "the terminal")
      await pilot.pause(0.3)
      check("…the search runs in $SCRATCH; a second page and the terminal join it: ONE find", ok and second["running"] and second["directory"] == str(scratch)
            and len(pids.read_text().split()) == 1, pids.read_text() if pids.exists() else "")
      check("…published on the tab's topic", topic(pushed, "scratch")[-1]["state"] == "searching")
      await core.scratch_unview(("p1", "scratch"))
      app.scratch_leave(local.uid, "the terminal")
      pid = int(pids.read_text().split()[0])
      check("a view gone does not stop the search the others show", alive(pid) and (await core.scratch(local.uid))["running"])
      check("…no second search while one runs", not await core.scratch_search(local.uid, str(scratch), "mtime"))
      check("Abort from the second page: it stops for all", await core.scratch_abort(local.uid, by="w1", page="p2"))
      snap = topic(pushed, "scratch")[-1]
      check("…said to the others with who did it, to the page itself in its words", snap["status"] == ("search aborted from a browser (through web link w1)", "yellow")
            and snap["own_status"] == ("search aborted", "yellow") and snap["aborted"] == {"by": "w1", "page": "p2"} and not snap["running"], snap)
      check("…the stand-in find is killed", await until(pilot, lambda: not alive(pid)), pid)
      # ---- the last view gone: stopped
      monkeypatch.setenv("PATH", path)
      pids.unlink()
      monkeypatch.setenv("PATH", f"{stand_in}:{path}")
      check("Search again from the page", await core.scratch_search(local.uid, str(scratch), "atime") and await until(pilot, lambda: pids.exists()))
      pid = int(pids.read_text().split()[0])
      await core.scratch_unview(("p2", "scratch"))
      check("the last view gone: the search stops, the find with it, it is forgotten", await until(pilot, lambda: not alive(pid))
            and await core.scratch(local.uid) is None, pid)
      # ---- the real find, a touch
      monkeypatch.setenv("PATH", path)
      await core.scratch_view(local.uid, ("p1", "scratch"))
      ok = await until(pilot, lambda: ((app.scratch_searches or {}).get(local.uid) or object).__dict__.get("result") is not None, 20)
      result = app.scratch_searches[local.uid].result
      check("the real find: the user's files, the oldest first", ok and [os.path.basename(f["path"]) for f in result["files"]] == ["old1.dat", "old2.dat", "new.dat"], result)
      check("a touch of a path the search did not find: refused", (await core.scratch_touch(local.uid, "touch-selected", ["/etc/passwd"], by="w1"))
            == "the search changed meanwhile (elsewhere): nothing touched; search again")
      old1 = str(scratch / "old1.dat")
      caplog.set_level(logging.INFO, logger="slurp")
      check("Touch selected from a browser", await core.scratch_touch(local.uid, "touch-selected", [old1], by="w1", page="p1") is None)
      check("…the file's access time is now, its modification time stays", await until(pilot, lambda: os.stat(old1).st_atime > time.time() - 60, 10)
            and os.stat(old1).st_mtime < time.time() - 80 * 86400)
      check("…the terminal is told who did it", await heard(pilot, app, "touched 1 file from a browser (through web link w1)"))
      check("…every page too", ("old files in scratch · " + local.name, "touched 1 file from a browser (through web link w1)", "information", 8)
            in topic(pushed, "tab-notice"), topic(pushed, "tab-notice"))
      check("…logged with who", any("touched 1 file" in r.message and "web link w1" in r.message for r in caplog.records), [r.message for r in caplog.records])
      check("…then the search runs again", await until(pilot, lambda: app.scratch_searches[local.uid].result is not result, 20))
      check("touch-all with an exclude that is no regex: refused", (await core.scratch_touch(local.uid, "touch-all", exclude="(")).startswith("invalid exclude regex"))
      await core.scratch_unview(("p1", "scratch"))
  asyncio.run(main())


def test_an_hdf5_file_in_a_page(check, monkeypatch, tmp_path):
  h5py = pytest.importorskip("h5py")
  import numpy as np
  path = str(tmp_path / "t.h5")
  with h5py.File(path, "w") as f:
    f["data/big"] = np.arange(300 * 60).reshape(300, 60)
    f["one"] = 7
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, server = web_runs(app)
      local = app.clusters[0]
      opened = await core.h5_open(local.uid, path, ("p1", "h5"), start="/data/big")
      check("opened: a handle, the groups on the way to the start listed", opened.get("handle") and set(opened["listings"]) == {"/", "/data"}
            and "reload it (e.g. while a job writes it)" in opened["status"], opened)
      handle = opened["handle"]
      shown = await core.h5_show(handle, "/data/big", "dataset")
      check("an item: its description, a page in the terminal's limits, the web's words for paging", shown["info"][0] == ("/data/big", "bold")
            and len(shown["page"]["rows"]) == 200 and len(shown["page"]["columns"]) == 50 and "Rows ↑ ↓: page" in shown["page"]["status"][0][0], shown["page"]["status"])
      page = await core.h5_page(handle, "/data/big", "", 200, 50)
      check("the next page", len(page["rows"]) == 100 and page["columns"][0] == "50")
      overlap, busy = [], [0]
      from slurp import h5view
      real = h5view.describe_item
      def describe(file, p, kind):
        busy[0] += 1
        overlap.append(busy[0])
        time.sleep(0.1)
        busy[0] -= 1
        return real(file, p, kind)
      monkeypatch.setattr(h5view, "describe_item", describe)
      await asyncio.gather(*(core.h5_show(handle, "/one", "dataset") for _ in range(3)))
      check("h5py calls one at a time per file", overlap == [1, 1, 1], overlap)
      check("reload: the file opened again", "listings" in await core.h5_reload(handle, ["/data"], "/one"))
      await core.h5_close(handle)
      check("closed by its view: not open any more", (await core.h5_show(handle, "/one", "dataset")) == {"error": "the file is not open"})
      again = (await core.h5_open(local.uid, path, ("p9", "h5")))["handle"]
      server.pages.pop("p9", None)
      await until(pilot, lambda: again not in core.h5_files, 3)
      check("its page gone: closed (each second)", again not in core.h5_files)
      check("an external link to a file that is not there", await core.h5_link(local.uid, path, "other.h5") is None)
  asyncio.run(main())


def test_facts_about_and_updates(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, pushed, _server = web_runs(app)
      local = app.clusters[0]
      from slurp.checks import engine as checks
      seen = []
      monkeypatch.setattr(remote, "ssh_connection", object())
      monkeypatch.setattr(checks, "gather_facts", lambda force=False: seen.append(remote.conn()) or checks.Facts())
      monkeypatch.setattr(checks, "_facts", {}) # (none kept by an earlier test)
      facts = await core.tab_facts(local.uid)
      check("the facts for the guides: asked in a worker bound to the tab's connection", seen == [None] and facts["where"] == "Local"
            and isinstance(facts["facts"], checks.Facts), (seen, facts))
      from slurp.links import holder # (not imported yet when no test before it started the holder's side)
      monkeypatch.setattr(holder, "under_holder", lambda: False)
      about = await core.about(local.uid)
      check("About's facts: the web UI as the view, the page's tab", about["view"] == "the web UI, in a browser" and about["tab"].startswith(local.name)
            and about["version"] and about["host"], about)
      from slurp import about as A
      known = {key for _, rows in A.FACTS for _, key in rows} | {"number"}
      check("…nothing but the facts About shows", set(about) <= known, set(about) - known)
      # ---- updates
      import io
      import json
      monkeypatch.delenv("SLURP_NO_UPDATE_CHECK", raising=False)
      monkeypatch.setattr(update.urllib.request, "urlopen", lambda request, timeout=None:
                          io.BytesIO(json.dumps({"info": {"version": "99.0.0"}, "releases": {"99.0.0": [{}]}}).encode()))
      answer = await core.update_check()
      check("Check for updates from a browser: PyPI's newest, known to the app", answer["newer"] and answer["version"] == "99.0.0" and app.new_version == "99.0.0", answer)
      check("…every page told (⬆)", topic(pushed, "update")[-1]["version"] == "99.0.0", topic(pushed, "update"))
      snap = await core.update_info()
      check("the dialog's facts: the command, how it was installed", snap["command"] and snap["how"] and snap["current"] == update.current())
      await core.update_skip("99.0.0", by="w1")
      check("Skip this version from a browser: kept, the app forgets it", load_config().get("update_skip") == "99.0.0" and app.new_version is None)
      check("…the terminal told who did it", await heard(pilot, app, "no reminder of slurp 99.0.0 (a newer one is said again): skipped from a browser (through web link w1)"))
      check("…every page", topic(pushed, "update")[-1] == {**snap, "version": None, "by": "w1", "skipped": "99.0.0", "page": None}, topic(pushed, "update")[-1])
      monkeypatch.setattr(update.urllib.request, "urlopen", lambda request, timeout=None: io.BytesIO(json.dumps({"releases": {update.current(): [{}]}}).encode()))
      answer = await core.update_check()
      check("…the newest: said", not answer["newer"] and answer["said"].endswith("is the newest"), answer)
  asyncio.run(main())
