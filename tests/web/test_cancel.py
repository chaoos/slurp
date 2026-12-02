"""Cancelling a job in the web UI (NiceGUI's simulated browser): the TUI's dialog as a NiceGUI dialog (its command, the
15 reasons, a hint, the jobs that look alike first, the search, the error when another reason is not said), then the
app cancels it and keeps why (here the fake core: tests/web/fake_cancel.py; the app's side: tests/ui/test_web_core_cancel.py),
the view loads again and shows why. A stand-in for the lab's jobs 9000-9039 (9002 made a twin of 9001, as the TUI's
scenario does)."""
import asyncio
from datetime import datetime, timedelta

import pytest

from nicekit import emit

pytest.importorskip("nicegui")

from slurp.cluster import categories  # noqa: E402
from slurp.cluster.jobs import Job  # noqa: E402
from slurp.state import ClusterState  # noqa: E402


def lab_job(i, now=datetime(2026, 11, 25, 12, 0)):
  jid = str(9000 + i)
  state = "RUNNING" if i < 5 else "PENDING" if i < 8 else ("COMPLETED" if i % 3 else "FAILED")
  start = now - timedelta(hours=1 + i)
  rec = {"JobID": jid, "JobIDRaw": jid, "JobName": f"run{i:02d}", "User": "me", "Account": "acct1", "Partition": "normal",
         "State": state, "ExitCode": "1:0" if state == "FAILED" else "0:0", "NNodes": "2", "NTasks": "8",
         "NodeList": "None assigned" if state == "PENDING" else f"nid00{i:04d}", "Submit": (start - timedelta(minutes=5)).isoformat(),
         "Start": start.isoformat(), "End": "Unknown" if state in ("RUNNING", "PENDING") else (start + timedelta(minutes=30)).isoformat(),
         "Elapsed": "00:30:00", "Timelimit": "01:00:00", "WorkDir": f"/lab/jobs/{jid}", "SubmitLine": f"sbatch job{i}.sh",
         "MaxRSS": "", "AveRSS": "", "TRESUsageInMax": ""}
  return Job(rec=rec, queued=state in ("RUNNING", "PENDING"), reason="Priority" if state == "PENDING" else "",
             command=f"srun ./app --input in{jid}.dat", err=("file", 0))


def lab_tab():
  cluster = ClusterState("Local") # (this machine: its work runs here, no connection)
  jobs = [lab_job(i) for i in range(40)]
  jobs[2].rec.update(JobName=jobs[1].rec["JobName"], WorkDir=jobs[1].rec["WorkDir"]) # (9002: a twin of 9001)
  cluster.jobs = {j.jid: j for j in jobs}
  cluster.loaded, cluster.updated = True, datetime(2026, 11, 25, 12, 0)
  cluster.categories = categories.Store("lab")
  return cluster


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def texts(element):
  """The texts of an element's labels, in order"""
  from nicegui import ui
  return "".join(e.text for e in element.descendants() if isinstance(e, ui.label))


@pytest.fixture
def lab(core, monkeypatch):
  """The lab's jobs on the local tab (the TUI shows it), the job views and cancel dialogs made, the loads of a job's
  details"""
  from slurp.cluster import details
  from slurp.web import cancel, jobview
  made = {"views": [], "dialogs": [], "loads": []}
  def load_details(job):
    made["loads"].append(job.jid)
    return {"files": [], "sstat": {}, "nodes": [], "progress": None}
  monkeypatch.setattr(details, "load_details", load_details)
  for module, name, kind in ((jobview, "JobView", "views"), (cancel, "CancelDialog", "dialogs")):
    real = getattr(module, name)
    class Recorded(real):
      def __init__(self, *args, kind=kind, **kw):
        super().__init__(*args, **kw)
        made[kind].append(self)
    monkeypatch.setattr(module, name, Recorded)
  cluster = lab_tab()
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  return cluster, made


async def open_job(user, made, jid):
  """The job's view (from the job list), with a Cancel job button as the job view's bar has it"""
  from nicegui import ui
  from slurp.web.cancel import cancel_job
  table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
  emit(table, "rowClick", [{}, {"key": jid, "kind": "job"}, 0])
  await user.should_see(f"{jid}  ")
  view = made["views"][-1]
  with view.box:
    button = ui.button("⊘ Cancel job", on_click=lambda: cancel_job(view))
  return view, button


def test_cancel_a_job(check, core, lab):
  cluster, made = lab
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("8 queued")
    view, button = await open_job(user, made, "9001")
    emit(button, "click", {})
    await user.should_see("Cancel job 9001?")
    d = made["dialogs"][-1]
    await user.should_see("This cannot be undone.  scancel 9001")
    check("Cancel job: asks why, with the command; the 15 reasons, none chosen", d.dialog.value and len(d.reasons.options) == 15
          and d.reasons.value is None and not d.hint.visible and not d.related.visible, (d.dialog.value, d.reasons.options))
    d.reasons.set_value("dependency")
    check("a dependency: how Slurm does it; the guides, a link", "--dependency=afterok" in d.hint.text
          and d.hint.visible and d.guide.visible and d.guide.text == "Dependencies in the guides", d.hint.text)
    from slurp.web import guides
    reached = []
    real = guides.open_guides
    guides.open_guides = lambda panel, anchor="": reached.append((panel.uid, anchor))
    try:
      emit(d.guide, "click", {})
    finally:
      guides.open_guides = real
    check("…a click: the guides of the job's tab at arrays and dependencies (the dialog stays, as the terminal's)",
          reached == [(view.panel.uid, "arrays-and-dependencies")] and d.dialog.value, reached)
    d.reasons.set_value("other")
    check("another reason: the details ask for it", d.details.props["placeholder"] == "the reason, in your words")
    emit(d.ok_button, "click", {})
    await user.should_see("say the reason below (or choose one of the list)")
    check("…it must be said: the dialog stays", d.dialog.value and not any(c[0] == "cancel" for c in core.calls), core.calls)
    d.reasons.set_value("duplicate")
    items = [texts(item) for item in d.jobs.default_slot.children]
    check("submitted twice: the job that looks the same first (★), then the other jobs of the job list, not itself",
          d.related.visible and items[0].startswith("★ 9002  run01  RUNNING  submitted") and len(items) > 3
          and not any(i[2:].startswith("9001 ") for i in items) and d.error.text == "", items[:4])
    check("…none chosen yet: a click chooses one (the TUI: Enter or a click)", texts(d.chosen) == "none chosen (a click chooses one; none: leave it)",
          texts(d.chosen))
    d.search.set_value("run05")
    items = [texts(item) for item in d.jobs.default_slot.children]
    check("searchable: by name", [i[2:6] for i in items] == ["9005"], items)
    d.search.set_value("acct1 fail")
    failed = sorted(j.jid for j in cluster.jobs.values() if j.state == "FAILED")
    check("…by every word typed (account, state)", sorted(texts(item)[2:6] for item in d.jobs.default_slot.children) == failed)
    d.search.set_value("zzz")
    check("…none matches: it says so", texts(d.chosen).endswith("  · no job of the job list matches"), texts(d.chosen))
    d.search.set_value("9002")
    emit(d.jobs.default_slot.children[0], "click", {})
    check("a click chooses a job", d.related_jid == "9002" and texts(d.chosen).startswith("chosen: 9002  run01"), texts(d.chosen))
    d.details.set_value("pressed submit twice")
    emit(d.ok_button, "click", {})
    ok = await until(lambda: any(c[0] == "cancel" for c in core.calls))
    call = next((c for c in core.calls if c[0] == "cancel"), None)
    check("Cancel job: the app cancels it on the tab (scancel of its raw id), with why",
          ok and call[1:3] == (10, ["scancel", "9001"]) and call[3]["reason"] == "duplicate" and call[3]["related"] == "9002"
          and call[3]["text"] == "pressed submit twice", call)
    check("…the dialog is gone", await until(lambda: d.dialog.is_deleted))
    await user.should_see("Cancellation requested for job 9001")
    await user.should_see("Cancelled because")
    await user.should_see("Submitted twice by mistake")
    check("its view shows why (once it is kept), and loads the job again", await until(lambda: made["loads"].count("9001") == 2), made["loads"])
  from test_pages import simulate
  simulate(core, scenario)


def test_not_cancelled(check, core, lab):
  cluster, made = lab
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("8 queued")
    view, button = await open_job(user, made, "9003")
    emit(button, "click", {})
    await user.should_see("Cancel job 9003?")
    d = made["dialogs"][-1]
    from nicegui import ui
    back = [b for b in d.dialog.descendants() if isinstance(b, ui.button) and b.text == "Do not cancel"][0]
    emit(back, "click", {})
    check("Do not cancel: nothing is cancelled", await until(lambda: d.dialog.is_deleted) and not any(c[0] == "cancel" for c in core.calls))
    core.cancel_code = 1
    emit(button, "click", {})
    await user.should_see("Cancel job 9003?")
    d = made["dialogs"][-1]
    emit(d.ok_button, "click", {}) # (no reason said: it is cancelled all the same, nothing kept)
    ok = await until(lambda: any(c[0] == "cancel" for c in core.calls))
    check("no reason said: cancelled, none kept", ok and core.calls[-1] == ("cancel", 10, ["scancel", "9003"], None), core.calls[-1:])
    await user.should_see("Could not cancel job 9003: scancel: error: Invalid job id specified")
    await asyncio.sleep(0.2)
    check("…Slurm refused: the view does not load again", made["loads"].count("9003") == 1, made["loads"])
    emit(button, "click", {})
    await user.should_see("Cancel job 9003?")
    d = made["dialogs"][-1]
    view.panel.close_view("job 9003")
    check("its view closed meanwhile: the dialog goes with it (nothing cancelled)", await until(lambda: d.dialog.is_deleted)
          and sum(c[0] == "cancel" for c in core.calls) == 1, core.calls)
  from test_pages import simulate
  simulate(core, scenario)
