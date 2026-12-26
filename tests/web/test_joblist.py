"""A tab's job list in the web UI (NiceGUI's simulated browser): the TUI's columns, rows and texts (slurp/joblist.py),
this browser's own sort, filter, opened arrays and marks, the tab's list followed as the app pushes its changes, and
the controls that act on the tab's one list (Reload)."""
import asyncio
from datetime import datetime

import pytest

from nicekit import emit

pytest.importorskip("nicegui")

from slurp.cluster.jobs import Job  # noqa: E402
from slurp.state import ClusterState  # noqa: E402


def job(jid, state, name="run", queued=None, reason="", exit_code="0:0", command="srun ./app", nodes="1"):
  rec = {"JobID": jid, "JobIDRaw": jid.replace("_", "0"), "JobName": name, "User": "me", "Account": "acc", "State": state,
         "NNodes": nodes, "Elapsed": "00:10:00", "Timelimit": "01:00:00", "Start": "2026-11-16T10:00:00", "End": "Unknown",
         "Submit": "2026-11-16T09:59:00", "WorkDir": "/w", "ExitCode": exit_code}
  queued = state in ("RUNNING", "PENDING") if queued is None else queued
  return Job(rec=rec, queued=queued, reason=reason, command=command, err=("file", 0) if not queued else (None, 0))


def lab_tab():
  cluster = ClusterState("daint", "daint")
  jobs = [job("9001", "RUNNING", "sim"), job("9002", "PENDING", "post", reason="Priority"),
          job("8000", "COMPLETED", "old", queued=False), job("100_1", "RUNNING", "sweep"), job("100_2", "PENDING", "sweep", reason="Priority")]
  cluster.jobs = {j.jid: j for j in jobs}
  cluster.loaded, cluster.updated, cluster.since = True, datetime(2026, 11, 16, 10, 30, 5), datetime(2026, 11, 15, 10, 30)
  return cluster


def simulate(core, scenario):
  async def run():
    from nicegui.testing.user_simulation import user_simulation
    from slurp.web import pages
    from slurp.web.server import WebServer
    async with user_simulation() as user:
      server = WebServer(core)
      pages.build(server)
      await scenario(user, server)
  asyncio.run(run())


def the_table(user):
  from nicegui import ui
  return [t for t in user.find(ui.table).elements if t.visible and any(c["name"] == "jobid" for c in t.columns)][0]


def texts(cells):
  return "".join(p["t"] for p in cells)


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def test_the_list_and_this_browsers_view(check, core):
  cluster = lab_tab()
  core.rows[1] = dict(core.rows[1], in_tui=True)
  core.clusters[11] = cluster
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("4 queued")
    table = the_table(user)
    rows = {r["key"]: r for r in table.rows}
    check("the rows: jobs newest first, the array's tasks as one row (the TUI's order: by Job ID descending)",
          [r["key"] for r in table.rows] == ["9002", "9001", "8000", "group|100"], [r["key"] for r in table.rows])
    check("…the states as the TUI says them, with its symbols (a pending one with its reason, an ended one with its exit code)",
          texts(rows["9001"]["state"]) == "RUNNING" and texts(rows["9002"]["state"]) == "PENDING (Priority)"
          and texts(rows["8000"]["state"]) == "COMPLETED (0:0)", [texts(r["state"]) for r in table.rows])
    check("…the array: its ids and tasks, the mix of their states", texts(rows["group|100"]["jobid"]) == "100_[1-2] 2 tasks"
          and rows["group|100"]["jobid"][0]["i"] == "sym_o_grid_view"
          and [(p["t"], p["c"]) for p in rows["group|100"]["state"]] == [("1R", "slurp-badge b-ok"), ("1PD", "slurp-badge b-info")],
          (rows["group|100"]["jobid"], rows["group|100"]["state"]))
    check("…a job's state: a badge of its colour with its icon", rows["9001"]["state"] == [{"t": "RUNNING", "c": "slurp-badge b-ok", "i": "sym_o_play_circle"}],
          rows["9001"]["state"])
    headers = [c["label"] for c in table.columns]
    check("the TUI's columns (no User: only my jobs), the sort marked in its header", headers[:3] == ["Job ID ▼", "Name", "State"]
          and "User" not in headers and headers[-1] == "Command", headers)
    status = [e.text for e in user.find(marker=None).elements if getattr(e, "_props", {}).get("data-testid") == "status"]
    check("the status line: the TUI's", status and status[0].startswith("4 queued (2 running, 2 pending) · 1 finished since 11-15 10:30")
          and status[0].endswith("updated 10:30:05"), status)
    emit(table, "sort", "name")
    check("a click on a header: sorted by it, marked", [r["key"] for r in table.rows][0] == "8000" and table.columns[1]["label"] == "Name ▲",
          ([r["key"] for r in table.rows], table.columns[1]["label"]))
    emit(table, "sort", "jobid")
    emit(table, "toggle", "100")
    keys = [r["key"] for r in table.rows]
    check("an array opened: its tasks under it (in this browser)", keys[keys.index("group|100") + 1:] == ["100_2", "100_1"]
          and table.rows[-1]["under"], keys)
    from nicegui import ui
    inputs = [e for e in user.find(ui.input).elements if (e.props.get("placeholder") or "").startswith("filter jobs")]
    inputs[0].set_value("sweep")
    keys = [r["key"] for r in table.rows]
    check("the filter: only the jobs that match (also the array's tasks)", keys == ["100_2", "100_1"] or keys[0] == "group|100", keys)
    status = [e.text for e in user.find(marker=None).elements if getattr(e, "_props", {}).get("data-testid") == "status"]
    check("…the status line says so", status and "2 of 5 jobs match 'sweep'" in status[0], status)
    inputs[0].set_value("")
    cluster.jobs = {**cluster.jobs, "9003": job("9003", "RUNNING", "new")}
    server.push(11, "jobs") # (as the app publishes a load)
    ok = await until(lambda: "9003" in [r["key"] for r in table.rows])
    check("the tab's list as the app pushes it: a new job shows", ok, [r["key"] for r in table.rows])
    picked = [r for r in table.rows if r["key"] in ("9001", "group|100")]
    emit(table, "selection", {"added": True, "rows": picked, "keys": [r["key"] for r in picked]}) # (two checkboxes ticked)
    status = [e.text for e in user.find(marker=None).elements if getattr(e, "_props", {}).get("data-testid") == "status"]
    check("marks (this browser's): counted in the status line, which names the control", status and "2 marked (Categorize…; the header's checkbox: none)" in status[0], status)
    user.find("Reload").click()
    ok = await until(lambda: ("reload", 11) in core.calls)
    check("Reload: the tab's one list loads again", ok, core.calls)
  simulate(core, scenario)


def test_custom_since_and_marks_the_filter_hides(check, core):
  """'custom …' chosen stays chosen while the list refreshes (its field filled with the value now) until a value is
  typed; marks of rows the filter hides stay marked when other marks change"""
  from nicegui import ui
  cluster = lab_tab()
  core.rows[1] = dict(core.rows[1], in_tui=True)
  core.clusters[11] = cluster
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("4 queued")
    since = [e for e in user.find(ui.select).elements if e.value == "1d"][0]
    field = [e for e in user.client.elements.values() if isinstance(e, ui.input) and e.props.get("placeholder") == "e.g. 3d12h"]
    field = field[0] if field else None
    since.set_value("custom")
    await until(lambda: field.visible)
    check("custom …: the field, with the value now", field.visible and field.value == "1d", (field.visible, field.value))
    server.push(11, "jobs")
    await asyncio.sleep(0.3)
    check("…kept while the list refreshes, before anything is typed", since.value == "custom" and field.visible,
          (since.value, field.visible))
    field.set_value("3d12h")
    emit(field, "keydown.enter", {})
    ok = await until(lambda: ("set_since", 11, "3d12h") in core.calls)
    check("…typed: the tab's value, still shown as custom", ok and since.value == "custom" and field.value == "3d12h",
          (core.calls, since.value, field.value))
    since.set_value("1w")
    ok = await until(lambda: ("set_since", 11, "1w") in core.calls)
    check("a preset: loaded, the field hidden", ok and not field.visible, (core.calls, field.visible))
    table = the_table(user)
    picked = [r for r in table.rows if r["key"] in ("9001", "8000")]
    emit(table, "selection", {"added": True, "rows": picked, "keys": [r["key"] for r in picked]})
    inputs = [e for e in user.find(ui.input).elements if (e.props.get("placeholder") or "").startswith("filter jobs")]
    inputs[0].set_value("sim")
    shown = [r for r in table.rows if r["key"] == "9001"]
    emit(table, "selection", {"added": False, "rows": shown, "keys": ["9001"]}) # (9001 unmarked; 8000 is hidden)
    inputs[0].set_value("")
    marked = sorted(r["key"] for r in table.selected)
    check("a mark the filter hid stays marked", marked == ["8000"], marked)
  simulate(core, scenario)


def test_the_scripts_of_the_rows_in_sight(check, core):
  """The batch scripts that are not here yet: asked for the rows this page shows, not for the others; for all when what
  is listed depends on them (only problems); none while the list loads"""
  cluster = lab_tab()
  cluster.jobs |= {j.jid: j for j in [job(str(n), "PENDING") for n in range(3000, 3300)]}
  cluster.scriptless = {"9002": "9002", "100": "100_2", "3000": "3000", "3299": "3299"}
  cluster.loader = object()
  core.rows[1] = dict(core.rows[1], in_tui=True)
  core.clusters[11] = cluster
  asked = lambda: [set(c[2]) for c in core.calls if c[0] == "fetch_scripts"]
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("304 queued")
    await asyncio.sleep(1.5)
    check("while the list loads: none", asked() == [], asked())
    cluster.loader = None
    check("the rows at the top", await until(lambda: asked()) and asked()[0] == {"9002", "3299"}, asked())
    emit(the_table(user), "virtualScroll", {"from": 250, "to": 304})
    core.calls.clear()
    check("scrolled down: those there (an array's row: the array)", await until(lambda: asked()) and asked()[-1] == {"3000", "100"}, asked())
    cluster.scriptless.clear()
    await asyncio.sleep(0.3); core.calls.clear(); await asyncio.sleep(1.5)
    check("all here: nothing asked", asked() == [], asked())
  simulate(core, scenario)
