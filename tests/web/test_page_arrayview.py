"""An array in the web UI (NiceGUI's simulated browser): opened from the job list as a subtab of this browser's, the TUI's
array window (slurp/arrayview.py): what it is, its tasks by state (their ids, each opens its task) and as a table
(sorted by a click on a header), Reload, copying ids, cancelling its pending tasks or all of it (the app's side: the
fake core here), why it was cancelled shown at once, a task opened in a subtab of its own. A stand-in for the lab's
array 9600: tasks 1-30 running, 31-130 completed, 131-140 failed, 141-150 pending."""
import asyncio
import re
import threading
from datetime import datetime, timedelta

import pytest

from nicekit import back as came_back, disconnect, emit

pytest.importorskip("nicegui")

from slurp.cluster import categories  # noqa: E402
from slurp.cluster.jobs import Job, JobProgress  # noqa: E402
from slurp.state import ClusterState  # noqa: E402


def task(t, now):
  state = "RUNNING" if t <= 30 else "COMPLETED" if t <= 130 else "FAILED" if t <= 140 else "PENDING"
  start = now - timedelta(hours=1, minutes=t)
  return {"state": state, "exit": ("1:0" if t % 2 else "2:0") if state == "FAILED" else "0:0", "reason": "Priority" if state == "PENDING" else "",
          "submit": (start - timedelta(minutes=5)).isoformat(), "start": start.isoformat(),
          "end": "Unknown" if state in ("RUNNING", "PENDING") else (start + timedelta(minutes=20)).isoformat(),
          "elapsed": "00:20:00", "nodes": "1", "node": "nid000001" if state != "PENDING" else ""}


def task_job(t, tasks):
  """A task as the job list has it"""
  s = tasks[t]
  rec = {"JobID": f"9600_{t}", "JobIDRaw": str(9600000 + t), "JobName": "9600-arr", "User": "me", "Account": "acct1", "Partition": "normal",
         "State": s["state"], "ExitCode": s["exit"], "NNodes": "1", "NTasks": "1", "NodeList": s["node"] or "None assigned",
         "Submit": s["submit"], "Start": s["start"], "End": s["end"], "Elapsed": "00:20:00", "Timelimit": "01:00:00", "WorkDir": "/lab/jobs/9600",
         "SubmitLine": "sbatch --array=1-150 arr.sh", "MaxRSS": "", "AveRSS": "", "TRESUsageInMax": ""}
  return Job(rec=rec, queued=s["state"] in ("RUNNING", "PENDING"), reason=s["reason"], command="srun ./arr", err=("file", 0))


def lab_tab(tasks):
  cluster = ClusterState("Local") # (this machine: its work runs here, no connection)
  jobs = [task_job(t, tasks) for t in tasks if t != 120] # (task 120 is not in the job list: loaded from Slurm)
  jobs[16].progress = JobProgress(37, 100, "37/100") # (9600_17: its n/N, as the job list read it)
  for jid, name in (("9001", "run01"), ("9002", "run02")): # (two other jobs, to name with a reason)
    job = task_job(1, tasks)
    job.rec.update(JobID=jid, JobIDRaw=jid, JobName=name, WorkDir=f"/lab/jobs/{jid}")
    job.command = f"srun ./app --input in{jid}.dat"
    jobs.append(job)
  cluster.jobs = {j.jid: j for j in jobs}
  cluster.loaded, cluster.updated = True, datetime.now()
  cluster.categories = categories.Store("lab")
  return cluster


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def texts(element):
  from nicegui import ui
  return "".join(e.text for e in element.descendants() if isinstance(e, ui.label))


def subtab_labels(user):
  from nicegui import ui
  for tabs in user.find(ui.tabs).elements:
    labels = [t.label for t in tabs.default_slot.children if t.label != "Overview"] # (the overview: always there, M5's stage 4)
    if "Jobs" in labels:
      return labels
  return []


@pytest.fixture
def lab(core, monkeypatch):
  """The lab's array 9600 on the local tab (the TUI shows it): its tasks as array_overview loads them (counted; held
  while slow is cleared), a task loaded from Slurm, the array and job views made"""
  from slurp.cluster import details
  from slurp.web import arrayview, cancel, jobview
  now = datetime.now()
  tasks = {t: task(t, now) for t in range(1, 151)}
  made = {"arrays": [], "views": [], "dialogs": [], "loads": [], "slow": threading.Event(), "fail": []}
  made["slow"].set()
  def overview(array_id):
    made["loads"].append(array_id)
    made["slow"].wait(10)
    if made["fail"]:
      raise RuntimeError(made["fail"][-1])
    return {"tasks": {t: dict(v) for t, v in tasks.items()}, "errors": []}
  monkeypatch.setattr(arrayview, "array_overview", overview)
  monkeypatch.setattr(arrayview, "load_jobs", lambda since, jids=(): [task_job(int(j.split("_")[1]), tasks) for j in jids if j.startswith("9600_")])
  monkeypatch.setattr(arrayview, "annotate", lambda jobs: jobs)
  monkeypatch.setattr(details, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": [], "progress": None})
  for module, name, kind in ((arrayview, "ArrayView", "arrays"), (jobview, "JobView", "views"), (cancel, "CancelDialog", "dialogs")):
    real = getattr(module, name)
    class Recorded(real):
      def __init__(self, *args, kind=kind, **kw):
        super().__init__(*args, **kw)
        made[kind].append(self)
    monkeypatch.setattr(module, name, Recorded)
  cluster = lab_tab(tasks)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  return cluster, made


async def open_array(user, made):
  from nicegui import ui
  await user.open("/")
  await user.should_see("42 queued")
  table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
  emit(table, "rowClick", [{}, {"key": "group|9600", "kind": "array", "array": "9600"}, 0]) # (a click on the array's row)
  view = made["arrays"][-1]
  await until(lambda: view.overview is not None)
  return view


def test_the_array(check, core, lab):
  cluster, made = lab
  async def scenario(user, server):
    view = await open_array(user, made)
    check("the array opens in a subtab of this browser's, beside the job list", subtab_labels(user) == ["Jobs", "array 9600"], subtab_labels(user))
    groups = {g: len(ids) for g, ids in view.groups.items()}
    check("every task by state and exit code", groups == {"RUNNING": 30, "COMPLETED (exit 0:0)": 100, "FAILED (exit 1:0)": 5,
                                                          "FAILED (exit 2:0)": 5, "PENDING (Priority)": 10} and made["loads"] == ["9600"], groups)
    for text in ("9600  9600-arr", "me / acct1   partition normal", "150: 1-150", "100 completed", "Running on", "Queue wait (started)",
                 "Run time (ended)", "Run time (completed)", "Running for (running)", "Waiting so far (pending)", "as of"):
      await user.should_see(text)
    info = texts(view.info)
    check("what it is: as the TUI's array window (tasks, counts, node hours, queue waits and run times, where it runs)",
          re.search(r"Node hours \(total\)([0-9.]+)   over 140 tasks that ran, ([0-9.]+) of them by running", info)
          and re.search(r"Queue wait \(started\)min 5 min · avg 5 min .*\(140 tasks\)", info), info[:600])
    from nicegui import ui
    heads = [texts(head) for head in view.groups_box.descendants() if isinstance(head, ui.row)]
    ids = [e for e in view.groups_box.descendants() if isinstance(e, ui.html)]
    check("by state: running first, each state with its badge and how many", heads[0].startswith("RUNNING  30 tasks")
          and heads[1].startswith("PENDING (Priority)  10 tasks") and heads[-1].startswith("FAILED (exit 2:0)  5 tasks"), heads)
    check("…their ids, each one to click (one element for all of them), and as ranges", ids[0].content.startswith("<u>1</u>, <u>2</u>, <u>3</u>")
          and "= 1-30" in texts(view.groups_box), ids[0].content[:60])
    rows = {r["key"]: r for r in view.table.rows}
    cells = lambda key: [rows[key][k] for k in ("task", "state", "exit", "wait")]
    check("the tasks: every one in a table, its state, exit code, queue wait", len(rows) == 150 and cells("17") == ["9600_17", "RUNNING", "0:0", "5 min"]
          and cells("132")[1:3] == ["FAILED", "2:0"] and rows["145"]["state"] == "PENDING (Priority)" and rows["145"]["state_c"] == "slurp-badge b-info" and rows["145"]["start"].startswith("~"),
          (cells("17"), cells("132"), rows["145"]))
    check("…their progress as in the job list (completed full, failed empty, pending none, a running one's n/N)",
          rows["100"]["progress"] == 1 and rows["132"]["progress"] == 0 and rows["145"]["progress"] is None and rows["17"]["progress"] == 0.37,
          [rows[k]["progress"] for k in ("100", "132", "145", "17")])
    order = lambda: [r["key"] for r in view.table.rows]
    labels = lambda: [c["label"] for c in view.table.columns]
    check("sorted by task at first (▲)", order()[:3] == ["1", "2", "3"] and labels()[0] == "Task ▲", labels())
    emit(view.table, "sort", "task")
    check("a click on Task: the other way round (▼)", order()[:3] == ["150", "149", "148"] and labels()[0] == "Task ▼", (order()[:3], labels()[0]))
    emit(view.table, "sort", "start")
    starts = [view.overview["tasks"][int(k)]["start"] for k in order()]
    check("a click on Start: latest first (▼), by value; Task unmarked", starts == sorted(starts, reverse=True) and "Start ▼" in labels()
          and labels()[0] == "Task", labels())
    emit(view.table, "sort", "start")
    check("…again: earliest first (▲)", "Start ▲" in labels())
    emit(view.table, "sort", "state")
    states = [view.overview["tasks"][int(k)]["state"] for k in order()]
    check("a click on State: by state", states == sorted(states), states[:3])
    emit(view.table, "sort", "task")

    emit(view.table, "rowClick", [{}, {"key": "17"}, 0])
    ok = await until(lambda: "job 9600_17" in subtab_labels(user))
    check("a task opens its job view, in a subtab of its own", ok and made["views"][-1].job.jid == "9600_17", subtab_labels(user))
    emit(view.table, "rowClick", [{}, {"key": "120"}, 0])
    await user.should_see("loading job 9600_120 …")
    ok = await until(lambda: "job 9600_120" in subtab_labels(user))
    check("a task not in the job list: loaded from Slurm, then its view (it shows the job loaded)", ok
          and made["views"][-1].job is not None and made["views"][-1].job.jid == "9600_120", subtab_labels(user))
    failed = next(e for e in ids if e.content.startswith("<u>132</u>"))
    emit(failed, "click", "134") # (the browser says which id was clicked)
    ok = await until(lambda: "job 9600_134" in subtab_labels(user))
    check("by state: a click on an id opens that task's job view", ok, subtab_labels(user))

    user.javascript_rules[re.compile(r"if \(window\.isSecureContext.*writeText\(\"(.*)\"\)", re.S)] = lambda m: m.group(1) == "132,134,136,138,140"
    copy = next(b for b in view.groups_box.descendants() if isinstance(b, ui.button) and texts(b.parent_slot.parent).startswith("FAILED (exit 2:0)"))
    emit(copy, "click", {})
    await user.should_see("copied 5 ids of array 9600 (FAILED (exit 2:0)) (the browser's clipboard)")
    check("Copy ids: the ids of the state, to the browser's clipboard", True)
    all_ids = next(b for b in view.box.descendants() if isinstance(b, ui.button) and b.text == "Copy all ids")
    emit(all_ids, "click", {})
    by_hand = lambda: [e for e in list(user.client.elements.values()) if isinstance(e, ui.textarea) and e.value.startswith("1,2,3,")]
    ok = await until(by_hand)
    check("…where the browser gives the page no clipboard: the ids to copy by hand (all of them, sorted)", ok
          and by_hand()[0].value.count(",") == 149 and by_hand()[0].props.get("readonly"))
    by_hand()[0].parent_slot.parent.parent_slot.parent.close() # (its dialog)
    await until(lambda: not by_hand())
    other = [b for b in view.groups_box.descendants() if isinstance(b, ui.button)
             and not texts(b.parent_slot.parent).startswith("FAILED (exit 2:0)")][0] # (a state's ids, not to the clipboard)
    emit(other, "click", {})
    dialogs = lambda: [d for d in user.client.elements.values() if isinstance(d, ui.dialog) and d.value]
    ok = await until(dialogs)
    view.show_groups() # (as a reload draws the groups again)
    await asyncio.sleep(0.1)
    check("…a state's ids by hand: the dialog stays while the view reloads", ok and dialogs())
    for d in dialogs():
      d.close()
    help_button = next(b for b in view.box.descendants() if b.props.get("data-testid") == "help-ArrayScreen") # (the ? of every view: web/help.py)
    emit(help_button, "click", {})
    await user.should_see("One job array as a whole.")
    check("? : what the view shows and can do (its keys named by their controls)", True)
  from test_pages import simulate
  simulate(core, scenario)


def test_cancel_and_reload(check, core, lab):
  cluster, made = lab
  async def scenario(user, server):
    from nicegui import ui
    view = await open_array(user, made)
    button = lambda text: next(b for b in view.box.descendants() if isinstance(b, ui.button) and b.text == text)
    emit(button("Cancel pending tasks"), "click", {})
    await user.should_see("Cancel the pending tasks?")
    d = made["dialogs"][-1]
    await user.should_see("Cancel the pending tasks of job 9600: 10 tasks (141-150).\n\nscancel --state=PENDING 9600")
    check("Cancel pending tasks asks first: what and the command; the jobs to name (the array's own tasks not among them)",
          sorted(j.jid for j, _ in d.choices) == ["9001", "9002"], [j.jid for j, _ in d.choices])
    d.reasons.set_value("allocation")
    d.details.set_value("array too small")
    emit(d.ok_button, "click", {})
    ok = await until(lambda: any(c[0] == "cancel" for c in core.calls))
    call = next((c for c in core.calls if c[0] == "cancel"), None)
    check("…then the app cancels them: scancel --state=PENDING of the array, with why", ok and call[1:3] == (10, ["scancel", "--state=PENDING", "9600"])
          and call[3]["reason"] == "allocation" and call[3]["text"] == "array too small", call)
    await user.should_see("cancelled the pending tasks of job 9600")
    await user.should_see("Cancelled because")
    ok = await until(lambda: "Wrong resources asked for" in texts(view.info) and "(the pending tasks)" in texts(view.info))
    check("why, in its information at once (the pending tasks); the view loads again", ok and made["loads"].count("9600") >= 2, made["loads"])
    emit(button("Cancel the whole array"), "click", {})
    await user.should_see("Cancel the whole array?")
    d = made["dialogs"][-1]
    await user.should_see("running tasks included")
    check("Cancel the whole array asks first, with its command", "scancel 9600" in texts(d.dialog))
    back = next(b for b in d.dialog.descendants() if isinstance(b, ui.button) and b.text == "Do not cancel")
    emit(back, "click", {})
    check("Do not cancel: nothing cancelled", await until(lambda: d.dialog.is_deleted) and sum(c[0] == "cancel" for c in core.calls) == 1)

    loads = len(made["loads"])
    made["slow"].clear() # (a slow Slurm: the seconds are counted, the tasks of before stay)
    emit(button("Reload"), "click", {})
    await user.should_see("asking Slurm …")
    emit(button("Reload"), "click", {}) # (pressed again while it loads: not loaded twice)
    view.tick()
    check("while Slurm is asked: the seconds so far, the tasks of before stay; loaded once", "asking Slurm … 0 s" in texts(view.info)
          and len(view.groups) == 5 and len(made["loads"]) == loads + 1, texts(view.info)[-40:])
    made["slow"].set()
    ok = await until(lambda: not view.fetching and "as of" in texts(view.info))
    check("then the new content", ok)
    made["fail"].append("sacct timed out")
    emit(button("Reload"), "click", {})
    await user.should_see("loading array 9600 failed: sacct timed out")
    ok = await until(lambda: "loading failed (see the message); reload this view to try again" in texts(view.info))
    check("a failed load says so (and why), the tasks of before stay", ok and len(view.groups) == 5)
    made["fail"].clear()
    loads = len(made["loads"])
    view.last_refresh -= 1_000_000 # (its automatic reload is due)
    was = disconnect(user.client)
    view.tick()
    await asyncio.sleep(0.1)
    check("…not while its page is away", len(made["loads"]) == loads)
    await came_back(user.client, was)
    view.tick()
    check("the automatic reload when it is due (counted from this view's last one)", await until(lambda: len(made["loads"]) == loads + 1)
          and ":" in view.countdown.text and view.countdown.props.get("icon") == "sym_o_refresh", view.countdown.text)
    cluster.categories.cancel_reason("9600", {"reason": "other", "text": "kept by another view"})
    server.push(10, "jobs") # (as the app publishes a change of the tab's categories)
    ok = await until(lambda: "kept by another view" in texts(view.info))
    check("why it was cancelled, kept by another view: pushed at once", ok)
    cluster.categories.cancel_reason("9600", {"reason": "dependency", "related": "9500"})
    server.push(10, "jobs")
    ok = await until(lambda: "dependencies in the guides →" in texts(view.info))
    from slurp.web import guides
    real, opened = guides.open_guides, []
    guides.open_guides = lambda panel, anchor="": opened.append((panel, anchor))
    try:
      emit(next(e for e in view.info.descendants() if getattr(e, "text", "") == "dependencies in the guides →"), "click", {})
    finally:
      guides.open_guides = real
    from slurp.cancel import DEPENDENCY_GUIDE
    check("a kept dependency's guides: a link, the guides at arrays and dependencies in the tab", ok and opened == [(view.panel, DEPENDENCY_GUIDE)], opened)
    from slurp import arrayview
    real = arrayview.array_info
    arrayview.array_info = lambda *a, **kw: 1 / 0
    try:
      view.show_info()
    finally:
      arrayview.array_info = real
    check("a mistake in the information is shown there", "showing the information failed: ZeroDivisionError" in texts(view.info), texts(view.info))
    view.panel.close_view("array 9600")
    ok = await until(lambda: view.box.is_deleted)
    server.push(10, "jobs")
    await asyncio.sleep(0.1)
    check("closed: gone (its timers, its subscription)", ok and subtab_labels(user) == ["Jobs"])
  from test_pages import simulate
  simulate(core, scenario)
