"""The four smoke scenarios of the preliminaries in the web UI: a job appears; an array collapses; a finished job moves
to the finished jobs; a reconnect restores the list from the cache. The web UI's pages in NiceGUI's simulated browser
(no JavaScript), over slurp's core without a frontend (slurp/headless.py) against the lab: the same jobs and the same
expected results as the TUI's scenarios (ui_scenarios.py: t_close, t_collapse, t_since) and test_headless.py."""
import asyncio
import os
import time

import pytest

pytest.importorskip("nicegui")

DEST = "lab-relay" # (the lab's sshd, its key without a passphrase: a login that asks nothing)


@pytest.fixture
def env(lab, tmp_path, monkeypatch):
  """The lab's ssh first on PATH; slurp's settings, state and cache (the kept job lists) in tmp_path"""
  monkeypatch.setenv("PATH", os.path.join(lab.dir, "bin") + os.pathsep + os.environ["PATH"])
  for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
    monkeypatch.setenv(var, str(tmp_path / var.lower()))
  yield lab
  for name in ("arrays", "states"):
    if os.path.exists(os.path.join(lab.dir, name)):
      os.unlink(os.path.join(lab.dir, name))


class LabCore:
  """The web UI's core (as the app's WebCore, ui/webui.py) over the headless core: its tabs, a load in a thread"""
  def __init__(self, hub):
    self.hub = hub
    self.server = None # (the WebServer: what changed is pushed through it, as the app does)

  def tabs(self):
    rows = []
    for c in self.hub.clusters:
      ready = bool(not c.destination or c.connection is not None and c.connection.ready)
      rows.append({"id": c.uid, "name": c.name, "where": c.destination or "this machine", "connection": "● healthy" if ready else "○ not connected",
                   "level": "good" if ready else "warn", "destination": c.destination, "state": "ready" if ready else "broken",
                   "wanted": ready, "ready": ready, "needs_login": False, "login": None, "in_tui": c is self.hub.clusters[0]})
    return rows

  def cluster(self, uid):
    return next((c for c in self.hub.clusters if c.uid == uid), None)

  def transfers(self):
    from slurp import transferlist
    return transferlist.no_snapshot() # (no transfers here: the Transfers tab is there, empty)

  def links(self):
    from slurp import linkview
    return linkview.no_links() # (no links here: the header's control is there, empty)

  def start_page(self):
    return "jobs" # (the smoke scenarios are about the job list; a tab's overview has its own)

  async def update_info(self):
    from slurp import update
    return {"version": None, "current": update.current(), "how": "pip", "command": ""} # (no newer slurp: no ⬆)

  async def reload(self, uid):
    from slurp import headless
    cluster = self.cluster(uid)
    await asyncio.to_thread(headless.load_jobs, cluster, None, None, False, self.hub)
    self.server.push(uid, "jobs")

  async def refresh_due(self, uid):
    pass


def simulate(core, scenario):
  async def run():
    from nicegui.testing.user_simulation import user_simulation
    from slurp.web import pages
    from slurp.web.server import WebServer
    async with user_simulation() as user:
      server = WebServer(core)
      core.server = server
      pages.build(server)
      await scenario(user, server)
  asyncio.run(run())


def the_table(user):
  from nicegui import ui
  return [t for t in user.find(ui.table).elements if t.visible and any(c["name"] == "jobid" for c in t.columns)][0]


def status(user):
  from nicegui import ui
  return next((e.text for e in user.find(ui.label).elements if e.props.get("data-testid") == "status" and e.visible), "")


def emit(element, kind, args):
  """What the browser sends for an element, as NiceGUI dispatches it (tests/web/nicekit.py's)"""
  from nicegui.events import GenericEventArguments, handle_event
  for listener in list(element._event_listeners.values()):
    if listener.type == kind:
      handle_event(listener.handler, GenericEventArguments(sender=element, client=element.client, args=args))


def texts(cells):
  return "".join(p["t"] for p in cells)


async def until(cond, t=20):
  end = time.monotonic() + t
  while time.monotonic() < end and not cond():
    await asyncio.sleep(0.1)
  return cond()


@pytest.fixture
def session(env):
  from slurp import headless
  hub = headless.Hub()
  cluster = headless.open_session(DEST, hub=hub)
  headless.load_jobs(cluster, checks=False, hub=hub)
  yield hub, cluster, env
  for c in hub.clusters:
    if c.connection is not None:
      c.connection.wanted = False
      c.connection.close()


def test_a_job_appears(check, session):
  hub, cluster, lab = session
  core = LabCore(hub)
  async def scenario(user, server):
    await user.open("/")
    ok = await until(lambda: len(the_table(user).rows) == 40)
    rows = {r["key"]: r for r in the_table(user).rows}
    check("the web UI lists the lab's 40 jobs (as the TUI: t_close's 40 rows)", ok and {"9000", "9005", "9010"} <= set(rows), len(rows))
    check("…9001 RUNNING, 9005 PENDING (Priority), 9009 FAILED (1:0)", texts(rows["9001"]["state"]) == "▶ RUNNING"
          and texts(rows["9005"]["state"]) == "◷ PENDING (Priority)" and texts(rows["9009"]["state"]) == "✗ FAILED (1:0)",
          [texts(rows[k]["state"]) for k in ("9001", "9005", "9009")])
    check("…its status line, the TUI's: 8 queued (5 running, 3 pending)", status(user).startswith("8 queued (5 running, 3 pending)"), status(user))
  simulate(core, scenario)


def test_an_array_collapses(check, session):
  hub, cluster, lab = session
  core = LabCore(hub)
  async def scenario(user, server):
    await user.open("/")
    await until(lambda: len(the_table(user).rows) == 40)
    open(os.path.join(lab.dir, "arrays"), "w").close() # (the lab: its arrays)
    user.find("↻ Reload").click()
    ok = await until(lambda: any(r["key"] == "group|9600" for r in the_table(user).rows))
    rows = {r["key"]: r for r in the_table(user).rows}
    groups = sorted(k for k in rows if k.startswith("group|"))
    check("each array is one row (as the TUI's t_collapse: 9500, 9600, 9700), none of its tasks", ok and groups == ["group|9500", "group|9600", "group|9700"]
          and not any(k.startswith(("9500_", "9600_")) for k in rows), groups)
    check("…which tasks, how many, and the mix of their states (30R 10PD 100CD 10F)",
          texts(rows["group|9600"]["jobid"]) == "⊞ 9600_[1-150] 150 tasks" and texts(rows["group|9600"]["state"]) == "30R 10PD 100CD 10F",
          (texts(rows["group|9600"]["jobid"]), texts(rows["group|9600"]["state"])))
    before = len(the_table(user).rows)
    emit(the_table(user), "toggle", "9600")
    keys = [r["key"] for r in the_table(user).rows]
    check("opened (in this browser): its 150 tasks under it", len(keys) == before + 150 and "9600_17" in keys, len(keys))
  simulate(core, scenario)


def test_a_finished_job_moves(check, session):
  hub, cluster, lab = session
  core = LabCore(hub)
  async def scenario(user, server):
    await user.open("/")
    await until(lambda: len(the_table(user).rows) == 40)
    with open(os.path.join(lab.dir, "states"), "w") as f: # (the lab: 9001 ended)
      f.write("9001 COMPLETED 0:0\n")
    user.find("↻ Reload").click()
    ok = await until(lambda: any(r["key"] == "9001" and texts(r["state"]) == "✓ COMPLETED (0:0)" for r in the_table(user).rows))
    check("a job that ended moves to the finished ones: COMPLETED (0:0), no longer queued",
          ok and status(user).startswith("7 queued (4 running, 3 pending)"), status(user))
  simulate(core, scenario)


def test_a_reconnect_restores_the_list_from_the_cache(check, session):
  from slurp import headless
  hub, cluster, lab = session
  headless.disconnect(cluster)
  kept = headless.ClusterState(DEST, DEST) # (slurp again, before the cluster answers: the list kept by the last load)
  hub.clusters[:] = [kept]
  headless.load_cached(kept, hub=hub)
  core = LabCore(hub)
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    ok = await until(lambda: len(the_table(user).rows) == 40)
    stale = next((e.text for e in user.find(ui.label).elements if e.text.startswith("⚠ the list from")), "")
    check("before the cluster answers: the list kept by the last load, saying it may be outdated",
          ok and "(not logged in): it may be outdated" in stale, stale)
    kept.connection = None
    headless.connect(kept) # (the cluster answers again)
    server.push(None, "tabs", core.tabs())
    user.find("↻ Reload").click()
    ok = await until(lambda: not kept.from_cache and kept.loaded)
    await asyncio.sleep(1.5) # (the stale line is redrawn each second)
    stale = next((e.text for e in user.find(ui.label).elements if e.text.startswith("⚠ the list")), "")
    check("connected again, loaded: the current list, no longer marked", ok and not stale, stale)
  simulate(core, scenario)
