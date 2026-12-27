"""A job in the web UI (NiceGUI's simulated browser): opened from the job list as a subtab of this browser's, its
details as the TUI's job window shows them (slurp/jobview.py), its files and steps as they load (load_details, here a
stand-in: the lab's are tests/e2e), a log in the pager (at its end, followed while the job runs), sacct's fields and a
step's in the pager, the subtab closed."""
import asyncio
from datetime import datetime

import pytest

from nicekit import back, disconnect, emit, of_page

pytest.importorskip("nicegui")

from slurp.cluster.details import Entry  # noqa: E402
from slurp.cluster.jobs import Job  # noqa: E402
from slurp.state import ClusterState  # noqa: E402


def a_job():
  rec = {"JobID": "9001", "JobIDRaw": "9001", "JobName": "sim", "User": "me", "Account": "acct1", "Partition": "normal",
         "State": "RUNNING", "NNodes": "2", "NodeList": "nid000001", "NTasks": "8", "Elapsed": "00:30:00", "Timelimit": "01:00:00",
         "Start": "2026-11-16T10:00:00", "End": "Unknown", "Submit": "2026-11-16T09:59:00", "WorkDir": "/w",
         "SubmitLine": "sbatch job1.sh", "ExitCode": "0:0"}
  return Job(rec=rec, queued=True, command="srun ./app --input in9001.dat", err=("file", 0))


def subtab_labels(user):
  """The labels of this browser's subtabs of the tab shown (the tabs that have Jobs)"""
  from nicegui import ui
  for tabs in user.find(ui.tabs).elements:
    labels = [t.label for t in tabs.default_slot.children if t.label != "Overview"] # (the overview: always there, M5's stage 4)
    if "Jobs" in labels:
      return labels
  return []


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def test_a_job(check, core, monkeypatch, tmp_path):
  from slurp.cluster import details
  out = tmp_path / "slurm-9001.out"
  out.write_text("".join(f"line {i}\n" for i in range(5)) + "step 3/10\n")
  loads = []
  def load_details(job):
    loads.append(job.jid)
    return {"files": [Entry("stdout", str(out), path=str(out), exists=True, note="61 Bytes"),
                      Entry("stderr", "goes to the stdout file"), Entry("sacct", "all accounting fields of the job and its steps",
                      note="sacct -o ALL")], "sstat": {}, "nodes": [], "progress": None}
  monkeypatch.setattr(details, "load_details", load_details)
  cluster = ClusterState("Local") # (this machine: its work runs here, no connection)
  job = a_job()
  cluster.jobs = {job.jid: job}
  cluster.loaded, cluster.updated = True, datetime(2026, 11, 16, 10, 30)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await user.should_see("1 queued")
    table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
    emit(table, "rowClick", [{}, {"key": "9001", "kind": "job"}, 0]) # (a click on the job's row)
    await user.should_see("9001  sim")
    check("the job opens in a subtab of this browser's, beside the job list", subtab_labels(user) == ["Jobs", "job 9001"],
          subtab_labels(user))
    for text in ("RUNNING", "acct1", "partition normal", "2  nid000001", "1.00", "so far", "srun ./app --input in9001.dat"):
      await user.should_see(text)
    check("its details, as the TUI's job window (state, account and partition, nodes, node hours so far, the command)", True)
    ok = await until(lambda: loads == ["9001"])
    await user.should_see("goes to the stdout file")
    steps = [t for t in user.find(ui.table).elements if any(c["name"] == "maxrss" for c in t.columns)][0]
    check("its files and steps, as they load (the stderr that goes to stdout cannot be opened)",
          ok and [r["name"] for r in steps.rows] == ["no steps"], (loads, steps.rows))
    label = list(user.find(str(out)).elements)[0]
    emit(label.parent_slot.parent, "click", {}) # (a click on the entry: its row has it, the label's click goes to it)
    from slurp.web.jobview import JobView
    from slurp.web.pager import Pager
    view = of_page(JobView)
    def pager(key):
      entry = view.panel.views.get(key)
      return entry[2] if entry and isinstance(entry[2], Pager) else None
    key = f"path {out}"
    ok = await until(lambda: pager(key) is not None and any("step 3/10" in line for line in pager(key).lines))
    p = pager(key)
    check("stdout: in the pager, in a subtab of its own named by the file", ok and subtab_labels(user) == ["Jobs", "job 9001", "slurm-9001.out"],
          subtab_labels(user))
    check("…at its end, followed (the job runs)", p is not None and p.where == "end" and p.following, p and (p.where, p.following))
    view.show_job() # (as its automatic reload draws it again)
    check("…the job view drawn again (its reload): the file's subtab stays", pager(key) is p and subtab_labels(user)[-1] == "slurm-9001.out")
    from slurp.cluster import details as d
    monkeypatch.setattr(d, "sacct_all", lambda job: f"JobID|State\n{job.jid}|RUNNING\n")
    view.panel.subtabs.set_value("job 9001")
    view.panel.show_subtab("job 9001")
    emit(list(user.find("all accounting fields of the job and its steps").elements)[0].parent_slot.parent, "click", {})
    key = "text 9001 sacct all accounting fields of the job and its steps"
    ok = await until(lambda: pager(key) is not None)
    check("sacct's fields: in the pager, Run again and Watch (its refresher)", ok and pager(key).lines[:2] == ["JobID|State", "9001|RUNNING"]
          and pager(key).refresher is not None and "9001 · all accounting fields of the job and its steps" in subtab_labels(user),
          subtab_labels(user))
    view.job.steps = [{"JobID": "9001.0", "JobName": "app", "State": "COMPLETED", "MaxRSS": ""}]
    view.step_opened({"key": "9001.0"}) # (a click on its row)
    p = pager("text 9001 step 9001.0")
    check("a step: all its fields in the pager", p is not None and p.lines[:3] == ["JobID    9001.0", "JobName  app", "State    COMPLETED"]
          and p.refresher is None and "9001 · step 9001.0" in subtab_labels(user), p and p.lines)
    for b in user.find(ui.button).elements:
      if b.props.get("size") == "xs" and b.props.get("data-testid") != "tab-close" and b.parent_slot.parent.label != "job 9001": # (the texts' ✕: the job's stays)
        emit(b, "click.stop", {})
    ok = await until(lambda: subtab_labels(user) == ["Jobs", "job 9001"])
    check("✕ closes a file's subtab", ok, subtab_labels(user))
    for b in user.find(ui.button).elements:
      if b.props.get("size") == "xs" and b.props.get("data-testid") != "tab-close": # (the subtab's ✕, not a tab's in the header)
        emit(b, "click.stop", {})
    ok = await until(lambda: subtab_labels(user) == ["Jobs"])
    check("✕ closes its subtab: the job list again", ok)
  from test_pages import simulate
  simulate(core, scenario)


def test_cancel_a_step(check, core, monkeypatch):
  """Cancel in the row of a step that runs: asks, then scancel of that step alone; the job is loaded again"""
  from slurp.cluster import details, jobs
  loads, job = [], a_job()
  step = lambda n, state: {"JobID": f"9001.{n}", "JobName": "app", "State": state, "ExitCode": "0:0", "Elapsed": "00:01:00", "NTasks": "1",
                           "NNodes": "1", "MaxRSS": "", "AveRSS": "", "SubmitLine": f"srun ./app{n}"}
  job.steps = [step("batch", "RUNNING"), step("0", "COMPLETED"), step("1", "RUNNING")]
  monkeypatch.setattr(details, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": [], "progress": None})
  monkeypatch.setattr(jobs, "load_jobs", lambda *a, **kw: loads.append(kw) or [job])
  monkeypatch.setattr(jobs, "annotate", lambda found: found)
  cluster = ClusterState("Local")
  cluster.jobs = {job.jid: job}
  cluster.loaded, cluster.updated = True, datetime(2026, 11, 16, 10, 30)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await user.should_see("1 queued")
    table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
    emit(table, "rowClick", [{}, {"key": "9001", "kind": "job"}, 0])
    await user.should_see("9001  sim")
    steps = [t for t in user.find(ui.table).elements if any(c["name"] == "maxrss" for c in t.columns)][0]
    check("only the srun that runs has a Cancel", {r["step"]: r["cancel"] for r in steps.rows} == {"batch": False, "0": False, "1": True}, steps.rows)
    cancels = lambda: [c for c in core.calls if c[0] == "cancel"]
    emit(steps, "cancel", "9001.1")
    await user.should_see("Cancel step 9001.1?")
    await user.should_see("scancel 9001.1")
    user.find("No").click()
    await asyncio.sleep(0.2)
    check("No: nothing is cancelled", cancels() == [], cancels())
    before = len(loads)
    emit(steps, "cancel", "9001.1")
    await user.should_see("Cancel step 9001.1?")
    user.find(kind=ui.button, content="Cancel step").click()
    ok = await until(lambda: cancels())
    check("yes: scancel of the step alone, no why kept", ok and cancels() == [("cancel", 10, ["scancel", "9001.1"], None)], cancels())
    await user.should_see("Cancellation requested for step 9001.1")
    check("…the job is loaded again", await until(lambda: len(loads) > before), loads)
  from test_pages import simulate
  simulate(core, scenario)


@pytest.mark.parametrize("related, opens", [("77", "array 77"), ("78", None), ("79", "job 79")])
def test_the_link_of_a_kept_reason(check, core, monkeypatch, related, opens):
  """The "job N" of a kept reason opens that job, the array when N is one (not an empty job), says so when not listed"""
  from slurp.cluster import details
  monkeypatch.setattr(details, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": [], "progress": None})
  cluster = ClusterState("Local")
  job = a_job()
  task, other = a_job(), a_job()
  task.rec = dict(task.rec, JobID="77_1", JobIDRaw="77_1")
  other.rec = dict(other.rec, JobID="79", JobIDRaw="79")
  cluster.jobs = {j.jid: j for j in (job, task, other)}
  from slurp.cluster.categories import Store
  cluster.categories = Store(data={"cancelled": {"9001": {"reason": "duplicate", "related": related}}})
  cluster.loaded, cluster.updated = True, datetime(2026, 11, 16, 10, 30)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await user.should_see("3 queued")
    table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
    emit(table, "rowClick", [{}, {"key": "9001", "kind": "job"}, 0])
    await user.should_see(f"job {related}")
    emit(list(user.find(f"job {related}").elements)[0], "click", {})
    if opens:
      ok = await until(lambda: subtab_labels(user) == ["Jobs", "job 9001", opens])
      check(f"job {related}: {opens}", ok, subtab_labels(user))
    else:
      await user.should_see("job 78 is not in the job list")
      check("a job not listed: said, no subtab", subtab_labels(user) == ["Jobs", "job 9001"], subtab_labels(user))
  from test_pages import simulate
  simulate(core, scenario)


def test_a_directory_and_a_binary_file(check, core, monkeypatch, tmp_path):
  """A directory (the job's workdir) opens in its view (the directory window); a binary file is said to be one, not read
  as text"""
  from slurp.cluster import details
  from slurp.web import files
  (tmp_path / "out").mkdir()
  core_file = tmp_path / "core.123"
  core_file.write_bytes(b"\x7fELF\0\0\0binary")
  monkeypatch.setattr(details, "load_details", lambda job: {
    "files": [Entry("workdir", str(tmp_path), path=str(tmp_path), exists=True),
              Entry("core", str(core_file), path=str(core_file), exists=True)], "sstat": {}, "nodes": [], "progress": None})
  made = []
  real = files.view_class
  def view_class(kind): # (the directory window: another module's, a stand-in here)
    if kind != "dir":
      return real(kind)
    class Dir:
      def __init__(self, panel, box, path, **how):
        made.append((path, how))
    return Dir
  monkeypatch.setattr(files, "view_class", view_class)
  cluster = ClusterState("Local")
  job = a_job()
  cluster.jobs = {job.jid: job}
  cluster.loaded, cluster.updated = True, datetime(2026, 11, 16, 10, 30)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await user.should_see("1 queued")
    table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
    emit(table, "rowClick", [{}, {"key": "9001", "kind": "job"}, 0])
    await user.should_see(str(core_file))
    workdir = [e for e in user.find(str(tmp_path)).elements if getattr(e, "text", None) == str(tmp_path)][0]
    emit(workdir.parent_slot.parent, "click", {}) # (its label exactly: the core file's has its path in it)
    ok = await until(lambda: made)
    check("the workdir: in the directory window, with the job's directory and variables for the paths in it",
          ok and made[0][0] == str(tmp_path) and made[0][1]["bases"] == ["/w"] and made[0][1]["env"].get("SLURM_JOB_ID") == "9001",
          made)
    check("…in a subtab of its own (its path, as the TUI labels a directory)", subtab_labels(user) == ["Jobs", "job 9001", (str(tmp_path) + "/")[:40]], subtab_labels(user))
    for tabs in user.find(ui.tabs).elements:
      if any(t.label == "Jobs" for t in tabs.default_slot.children):
        tabs.set_value("job 9001")
    await user.should_see(str(core_file))
    emit(list(user.find(str(core_file)).elements)[0].parent_slot.parent, "click", {})
    await user.should_see(f"{core_file} is a binary file")
    check("a binary file: said so, no subtab", subtab_labels(user) == ["Jobs", "job 9001", (str(tmp_path) + "/")[:40]], subtab_labels(user))
  from test_pages import simulate
  simulate(core, scenario)


def test_no_reload_while_hidden(check, core, monkeypatch):
  """A job view reloads by itself only while it is shown: not while the browser shows the job list"""
  from slurp import joblist
  from slurp.cluster import details
  loads = []
  def load_details(job):
    loads.append(job.jid)
    return {"files": [], "sstat": {}, "nodes": [], "progress": None}
  monkeypatch.setattr(details, "load_details", load_details)
  monkeypatch.setattr(joblist, "refresh_seconds", lambda: 1)
  monkeypatch.setattr(joblist, "auto_refresh", lambda: True)
  from slurp.cluster import jobs
  monkeypatch.setattr(jobs, "load_jobs", lambda *a, **kw: [])
  cluster = ClusterState("Local")
  job = a_job()
  cluster.jobs = {job.jid: job}
  cluster.loaded, cluster.updated = True, datetime(2026, 11, 16, 10, 30)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await user.should_see("1 queued")
    table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
    emit(table, "rowClick", [{}, {"key": "9001", "kind": "job"}, 0])
    ok = await until(lambda: len(loads) >= 2, t=4)
    check("shown: it reloads each refresh_seconds", ok, loads)
    was = disconnect(user.client)
    await asyncio.sleep(0.3)
    before = len(loads)
    await asyncio.sleep(2)
    check("its page away: no reload", len(loads) == before, (before, loads))
    await back(user.client, was)
    check("…it is back: at once", await until(lambda: len(loads) > before, t=2), (before, loads))
    for tabs in user.find(ui.tabs).elements:
      if any(t.label == "Jobs" for t in tabs.default_slot.children):
        tabs.set_value("jobs")
    await asyncio.sleep(0.5)
    before = len(loads)
    await asyncio.sleep(2.5)
    check("hidden (the job list shown): no reload", len(loads) == before, (before, loads))
  from test_pages import simulate
  simulate(core, scenario)


def test_a_reload_replaces_the_one_that_runs(check, core, monkeypatch):
  """A load asked while one runs (after a cancel, a progress file chosen) replaces it: the view shows the newer one"""
  import threading
  from slurp.cluster import details
  from slurp.web.jobview import JobView
  first, loads = threading.Event(), []
  def load_details(job):
    loads.append(job.jid)
    if len(loads) == 1:
      first.wait(5) # (the first load hangs on)
      return {"files": [Entry("stdout", "the first load's")], "sstat": {}, "nodes": [], "progress": None}
    return {"files": [Entry("stdout", "the second load's")], "sstat": {}, "nodes": [], "progress": None}
  monkeypatch.setattr(details, "load_details", load_details)
  cluster = ClusterState("Local")
  job = a_job()
  cluster.jobs = {job.jid: job}
  cluster.loaded, cluster.updated = True, datetime(2026, 11, 16, 10, 30)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await user.should_see("1 queued")
    table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
    emit(table, "rowClick", [{}, {"key": "9001", "kind": "job"}, 0])
    await until(lambda: len(loads) == 1)
    view = of_page(JobView)
    view.load() # (as a cancel does, while the first load runs)
    def seen(text):
      from nicegui import ui
      return any(text in getattr(e, "text", "") for e in user.client.elements.values() if isinstance(e, ui.label))
    ok = await until(lambda: seen("the second load's"))
    first.set()
    await asyncio.sleep(0.5)
    check("the second load asked: it runs, its result shown, the first one's not", ok and len(loads) == 2
          and not seen("the first load's") and not view.loading, (loads, view.loading))
  from test_pages import simulate
  simulate(core, scenario)


def test_notes_and_links(check, core, monkeypatch, tmp_path):
  """The notes: their web addresses as links, which open in a new browser tab (slurp's page stays); the paths in them
  that exist (looked up in the background, against the job's directory and variables) as links, which open in slurp; the
  job's category as a link with its tip: a click opens the categories window there (web/categories.py)"""
  from slurp.cluster import details
  from slurp.cluster.categories import Store
  from slurp.web.jobview import NEW_TAB
  monkeypatch.setattr(details, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": [], "progress": None})
  cluster = ClusterState("Local")
  job = a_job()
  cluster.jobs = {job.jid: job}
  cluster.categories = Store(data={"jobs": {"9001": {"category": "proj/prod"}},
                                   "job_notes": {"9001": "see https://wiki.example.org/run_1 and [the docs](https://d.example.org)"
                                                         f", results in {tmp_path}/run1/out.txt, not in {tmp_path}/gone.txt"}})
  (tmp_path / "run1").mkdir()
  (tmp_path / "run1" / "out.txt").write_text("42\n")
  cluster.loaded, cluster.updated = True, datetime(2026, 11, 16, 10, 30)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await user.should_see("1 queued")
    table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
    emit(table, "rowClick", [{}, {"key": "9001", "kind": "job"}, 0])
    await user.should_see("9001  sim")
    notes = [e for e in user.client.elements.values() if isinstance(e, ui.markdown) and "wiki.example.org" in e.content]
    check("the notes: a bare web address as a link, a Markdown link as it is", notes and
          "[https://wiki.example.org/run\\_1](<https://wiki.example.org/run_1>)" in notes[0].content
          and "[the docs](https://d.example.org)" in notes[0].content, notes and notes[0].content)
    check("…a click on one: a new browser tab", notes and any(l.type == "click" and l.js_handler == NEW_TAB
                                                              for l in notes[0]._event_listeners.values()))
    out = f"{tmp_path}/run1/out.txt"
    ok = await until(lambda: f"(<{out}>)" in notes[0].content)
    check("…a path that exists: a link (once looked up), one that does not: plain", ok and f"(<{tmp_path}/gone.txt>)" not in notes[0].content,
          notes[0].content)
    from slurp.web.jobview import JobView
    view = of_page(JobView)
    emit(notes[0], "click", out) # (the browser sends a link that is not a web address)
    ok = await until(lambda: f"path {out}" in view.panel.views and view.panel.views[f"path {out}"][2] is not None)
    check("…a click on it: opened in slurp, in a subtab", ok, list(view.panel.views))
    view.panel.subtabs.set_value("job 9001")
    view.panel.show_subtab("job 9001")
    category = [e for e in user.client.elements.values() if isinstance(e, ui.label) and e.text == "proj/prod"]
    tips = [e for e in user.client.elements.values() if isinstance(e, ui.label) and "a click: the category" in e.text]
    check("the category: a link, with its tip", category and "cursor-pointer" in category[0].classes and len(tips) == 1,
          (category and category[0].classes, [t.text for t in tips]))
    from slurp.web import categories
    opened = []
    monkeypatch.setattr(categories, "open_categories", lambda panel, path="": opened.append((panel, path)))
    emit(category[0], "click", {})
    check("…a click: the categories window at the job's category, in this tab's panel", opened == [(view.panel, "proj/prod")], opened)
  from test_pages import simulate
  simulate(core, scenario)
