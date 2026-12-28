"""A job's actions in the web UI (NiceGUI's simulated browser): the action bar by the job's state (the TUI's show_job);
Restart job and Run array, their dialogs and what they submit (the work on the cluster here a stand-in of
slurp/jobactions.py's: the lab's is tests/e2e); Notes… and Categorize… through the app (the tab's categories: every view
of the tab shows the change at once); Categorize… of the job list (this browser's marks); Array, Shell… and Cancel job
(where they lead)."""
import asyncio
from datetime import datetime

import pytest

from nicekit import emit

pytest.importorskip("nicegui")

from slurp.cluster.categories import Store  # noqa: E402
from slurp.cluster.jobs import Job  # noqa: E402
from slurp.state import ClusterState  # noqa: E402


def job(jid, state="RUNNING", name="sim", submit="sbatch job1.sh", reason=""):
  rec = {"JobID": jid, "JobIDRaw": jid.replace("_", "00"), "JobName": name, "User": "me", "Account": "acct1", "Partition": "normal",
         "State": state, "NNodes": "1", "NodeList": "nid000001", "NTasks": "1", "Elapsed": "00:30:00", "Timelimit": "01:00:00",
         "Start": "2026-11-16T10:00:00", "End": "Unknown", "Submit": "2026-11-16T09:59:00", "WorkDir": "/w",
         "SubmitLine": submit, "ExitCode": "0:0"}
  return Job(rec=rec, queued=state in ("RUNNING", "PENDING"), reason=reason, command="srun ./app", err=("file", 0))


def local_tab(core, *jobs, categories=True):
  """This machine's tab (its work runs here, no connection), shown first, with the jobs"""
  cluster = ClusterState("Local")
  cluster.jobs = {j.jid: j for j in jobs}
  cluster.loaded, cluster.updated = True, datetime(2026, 11, 16, 10, 30)
  cluster.categories = Store("lab") if categories else None
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  return cluster


@pytest.fixture
def no_loads(monkeypatch):
  """A job view's load: its details at once, nothing asked of this machine"""
  from slurp.cluster import details
  monkeypatch.setattr(details, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": [], "progress": None})


def simulate(core, scenario):
  async def run():
    from nicegui.testing.user_simulation import user_simulation
    from slurp.web import pages
    from slurp.web.server import WebServer
    async with user_simulation() as user:
      server = WebServer(core)
      pages.build(server)
      core.server = server # (the fake app's changes of the categories are pushed as the app's are)
      await scenario(user, server)
  asyncio.run(run())


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def the_list(user):
  """This page's job list (its table), also while a job's subtab is shown"""
  import gc
  from slurp.web.joblist import JobList
  return [o for o in gc.get_objects() if isinstance(o, JobList) and o.client is user.client][-1].table


async def open_job(user, jid):
  """The job's view, opened from the job list (a click on its row) -> the page's JobView of it"""
  import gc
  from slurp.web.jobview import JobView
  emit(the_list(user), "rowClick", [{}, {"key": jid, "kind": "job"}, 0])
  await user.should_see(f"{jid}  ")
  # (a stand-in that an earlier test has made, test_options_page.py's, has no client)
  views = [o for o in gc.get_objects() if isinstance(o, JobView) and getattr(o, "client", None) is user.client and o.jid == jid]
  return views[-1] if views else None


def texts(element):
  """The texts of the element and of those in it"""
  from nicegui import ui
  return " ".join(e.text for e in element.descendants(include_self=True) if isinstance(e, ui.label))


def the_list_status(user):
  return " ".join(e.text for e in user.find(marker=None).elements if getattr(e, "_props", {}).get("data-testid") == "status")


def changes(core):
  """The changes of the categories the page asked the app for"""
  return [c for c in core.calls if c[0] == "change_categories"]


def dialog_text(user):
  """The texts of the dialog that is open"""
  from nicegui import ui
  dialogs = [d for d in user.find(ui.dialog).elements if d.value]
  return texts(dialogs[-1]) if dialogs else ""


def button(user, text):
  """The button whose label has the text (the first one made: the bar's, not a dialog's title)"""
  from nicegui import ui
  found = [b for b in user.find(ui.button).elements if text in (b.text or "")]
  return min(found, key=lambda b: b.id) if found else None


def test_the_bar_by_the_jobs_state(check, core, no_loads):
  from nicegui import ui
  local_tab(core, job("9001"), job("9002", "PENDING", reason="Priority"), job("100_3", submit="sbatch --array=1-6 arr.sh"),
            job("8000", "COMPLETED", submit="./run.sh"))
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("3 queued")
    bars = {}
    for jid in ("9001", "9002", "100_3", "8000"):
      view = await open_job(user, jid)
      bars[jid] = view.actions
    def state(bar):
      return {"cancel": bar.cancel.enabled, "restart": bar.restart.enabled, "run array": bar.run_array.visible,
              "array": bar.array.visible, "shell": bar.shell.visible, "notes": bar.notes.visible, "categorize": bar.categorize.visible}
    check("a running job: Cancel job, Restart job, Shell…, Notes…, Categorize…; no Run array, no Array",
          state(bars["9001"]) == {"cancel": True, "restart": True, "run array": False, "array": False, "shell": True, "notes": True,
                                  "categorize": True}, state(bars["9001"]))
    check("a pending one: no Shell…", state(bars["9002"])["cancel"] and not state(bars["9002"])["shell"], state(bars["9002"]))
    check("an array task: Run array and Array too", state(bars["100_3"])["run array"] and state(bars["100_3"])["array"], state(bars["100_3"]))
    check("an ended job submitted without sbatch: Cancel job and Restart job disabled, no Shell…",
          not state(bars["8000"])["cancel"] and not state(bars["8000"])["restart"] and not state(bars["8000"])["shell"], state(bars["8000"]))
    labels = [b.text for b in bars["9001"].row.default_slot.children if isinstance(b, ui.button)]
    check("in the TUI's order, with its symbols; Categorize… after Notes…",
          labels == ["Cancel job", "Restart job", "Run array", "Array", "Shell…", "Notes…", "Categorize…"], labels)
  simulate(core, scenario)


def test_restart(check, core, no_loads, monkeypatch):
  from nicegui import ui
  from slurp import jobactions
  local_tab(core, job("9001"))
  submitted, resubmitted, prepared = [], [], []
  original = {"env": {"PATH": "/bin", "UENV_VIEW": "prgenv"}, "script": "#!/bin/bash\necho kept\n", "script_arg": 1}
  def options(job, args):
    prepared.append((job.jid, args))
    return None, "Retry array IDs not running/completed (not an array task)", original
  monkeypatch.setattr(jobactions, "restart_options", options)
  monkeypatch.setattr(jobactions, "job_command", lambda args, cwd=None: submitted.append((args, cwd)) or (0, "Submitted batch job 9100\n", ""))
  monkeypatch.setattr(jobactions, "resubmit", lambda jid, args, script, script_arg, env, cwd:
                      resubmitted.append((jid, args, script, script_arg, env, cwd)) or (1, "", "sbatch: error: no luck\n"))
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("1 queued")
    await open_job(user, "9001")
    emit(button(user, "Restart job"), "click", {})
    await user.should_see("Restart job 9001")
    check("Restart job: what Slurm kept is asked first, for the command as submitted", prepared == [("9001", ["sbatch", "job1.sh"])], prepared)
    editor = user.find(ui.codemirror).elements.pop()
    check("the command in a bash editor, read only", editor.value == "sbatch job1.sh" and not editor.enabled
          and editor.props.get("language") == "Shell", (editor.value, editor.enabled))
    radio = user.find(ui.radio).elements.pop()
    options_shown = [(o["label"], bool(o.get("disable"))) for o in radio.props["options"]]
    check("its choices, as the TUI's: the retry of array ids disabled for a job that is not an array task",
          options_shown == [("Use the current restart command", False), ("Retry array IDs not running/completed (not an array task)", True),
                            ("Custom command", False)], options_shown)
    await user.should_see("Same environment as the original job (2 variables: uenv prgenv)")
    await user.should_see("Same batch script as submitted (from Slurm; the file on disk may have changed)")
    user.find("Custom command").click()
    check("Custom: the command can be edited", editor.enabled, editor.enabled)
    editor.value = "sbatch \\\n  --time=1:00:00 \\\n  job.sh"
    user.find("Use the current restart command").click()
    check("the command as submitted again: shown, read only", editor.value == "sbatch job1.sh" and not editor.enabled, editor.value)
    user.find("Custom command").click()
    check("Custom again: what was typed is back", editor.value == "sbatch \\\n  --time=1:00:00 \\\n  job.sh" and editor.enabled, editor.value)
    user.find("Submit job").click()
    ok = await until(lambda: resubmitted)
    check("a command typed: submitted as one (with the kept environment, never the kept script: its argument may be "
          "another one)", ok and resubmitted[0] == ("9001", ["sbatch", "--time=1:00:00", "job.sh"], None, 1, original["env"], "/w"),
          resubmitted)
    ok = await until(lambda: user.notify.contains("Could not restart job 9001: sbatch: error: no luck"))
    check("…what sbatch said", ok, user.notify.messages)
    await user.should_not_see("Restart job 9001")
    emit(button(user, "Restart job"), "click", {})
    await user.should_see("Restart job 9001")
    for box in user.find(ui.checkbox).elements:
      if box.text.startswith("Same "):
        box.value = False # (neither the environment nor the script)
    user.find("Submit job").click()
    ok = await until(lambda: submitted)
    check("as submitted, without what Slurm kept: the command as it is, in the job's directory",
          ok and submitted == [(["sbatch", "job1.sh"], "/w")], submitted)
    ok = await until(lambda: user.notify.contains("Restarted 9001: Submitted batch job 9100"))
    check("…and what sbatch said", ok, user.notify.messages)
  simulate(core, scenario)


def test_run_array(check, core, no_loads, monkeypatch):
  from nicegui import ui
  from slurp import jobactions
  local_tab(core, job("700_3", submit="sbatch job.sh"))
  submitted = []
  states = {"1": "COMPLETED", "2": "RUNNING", "3": "PENDING", "5": "FAILED"}
  monkeypatch.setattr(jobactions, "run_array_options", lambda job: (states, list(range(0, 10)), "the states of the array tasks are unknown: sacct: x"))
  monkeypatch.setattr(jobactions, "job_command", lambda args, cwd=None: submitted.append((args, cwd)) or (0, "Submitted batch job 9100\n", ""))
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("1 queued")
    await open_job(user, "700_3")
    emit(button(user, "Run array"), "click", {})
    await user.should_see("Run the array of job 700 with another range")
    check("what is not known of the array is said", user.notify.contains("the states of the array tasks are unknown: sacct: x"), user.notify.messages)
    editor = user.find(ui.codemirror).elements.pop()
    text = dialog_text(user)
    check("the range as submitted, what it would run again (the TUI's words), the command", "completed (1)" in text and "running (2)" in text
          and "pending (3)" in text and editor.value == "sbatch --array=0-9 job.sh", (text, editor.value))
    fields = {f.label: f for f in user.find(ui.input).elements if f.label in ("start", "stop", "step")}
    fields["start"].value = "4"
    fields["step"].value = "2"
    text = dialog_text(user)
    check("4-9 step 2: none of them, which ids (the last 8, not 9), the command follows", "none of them" in text
          and "ids 4, 6, 8 (first 4, last 8)" in text and "the last id is 8, not 9" in text and editor.value == "sbatch --array=4-9:2 job.sh",
          (text, editor.value))
    fields["stop"].value = "2"
    check("stop < start: the TUI's error", "must be numbers" in dialog_text(user), dialog_text(user))
    fields["stop"].value = "9"
    user.find("Submit array").click()
    ok = await until(lambda: submitted)
    check("Submit array: that command, in the job's directory", ok and submitted == [(["sbatch", "--array=4-9:2", "job.sh"], "/w")], submitted)
    ok = await until(lambda: user.notify.contains("Restarted 700_3: Submitted batch job 9100"))
    check("…what sbatch said, of the task", ok, user.notify.messages)
  simulate(core, scenario)


def test_notes_shown_in_every_view(check, core, no_loads):
  import httpx2
  from nicegui import core as ngcore, ui
  from nicegui.testing import User
  cluster = local_tab(core, job("9001"))
  async def scenario(user, server):
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      await other.should_see("1 queued")
      theirs = await open_job(other, "9001")
      await user.open("/")
      await user.should_see("1 queued")
      mine = await open_job(user, "9001")
      check("no notes: no box", not mine.notes.visible and not theirs.notes.visible)
      emit(mine.actions.notes, "click", {})
      await user.should_see("Notes of job 9001")
      await user.should_see("Shown in the job view. Empty: no notes.")
      editor = [t for t in user.find(ui.textarea).elements][-1]
      editor.value = "## Run 1\n\nthe **baseline**\n"
      user.find("Save").click()
      ok = await until(lambda: changes(core) == [("change_categories", 10, ["job_note", "9001", "## Run 1\n\nthe **baseline**\n"], "writing notes")])
      check("Save: the notes kept with the tab's categories (through the app, as the TUI writes them)", ok, core.calls)
      ok = await until(lambda: mine.notes.visible and mine.notes.content.startswith("## Run 1"))
      check("…shown in the view, rendered", ok, mine.notes.content)
      ok = await until(lambda: theirs.notes.visible and theirs.notes.content.startswith("## Run 1"))
      check("…and at once in the other browser's view of the job", ok, theirs.notes.content)
      emit(mine.actions.notes, "click", {})
      await user.should_see("Notes of job 9001")
      user.find("Save").click()
      await asyncio.sleep(0.3)
      check("unchanged: nothing written", len(changes(core)) == 1, changes(core))
      cluster.categories = None
      emit(mine.actions.notes, "click", {})
      ok = await until(lambda: user.notify.contains("the notes are read with the job list: load it first (reload the job list)"))
      check("the categories not read yet: says so, with the control (the TUI: the key r)", ok, user.notify.messages)
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)


def test_categorize_a_job(check, core, no_loads):
  from nicegui import ui
  cluster = local_tab(core, job("9001"), job("9000"))
  cluster.categories.assign(["9000"], "proj X/tests", {"9000": "sim"})
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("2 queued")
    table = the_list(user)
    emit(table, "selection", {"added": True, "rows": [r for r in table.rows if r["key"] == "9000"], "keys": ["9000"]})
    view = await open_job(user, "9001")
    emit(view.actions.categorize, "click", {})
    await user.should_see("Categorize job: 9001")
    await user.should_see("now in: no category")
    tree = user.find(ui.tree).elements.pop()
    check("the categories as a tree (with the jobs in them)", [n["label"] for n in tree.props["nodes"]] == ["proj X  1"]
          and [n["label"] for n in tree.props["nodes"][0]["children"]] == ["tests  1"], tree.props["nodes"])
    path = [i for i in user.find(ui.input).elements if i.props.get("placeholder", "").startswith("a category")][0]
    emit(tree, "update:selected", "proj X/tests")
    check("a click on one picks it", path.value == "proj X/tests", path.value)
    path.value = "  "
    user.find("Put in the category").click()
    await user.should_see("give the category a name (a/b: b in the category a)")
    path.value = " proj X / production "
    user.find("Put in the category").click()
    ok = await until(lambda: changes(core))
    check("Put in the category: the job (named) in it, through the app",
          ok and changes(core)[-1] == ("change_categories", 10, ["assign", ["9001"], "proj X/production", {"9001": "sim"}], "categorizing jobs"),
          changes(core))
    ok = await until(lambda: user.notify.contains("1 job put in proj X/production"))
    check("…said so", ok, user.notify.messages)
    ok = await until(lambda: "proj X/production" in texts(view.info))
    check("…the view shows its category", ok, texts(view.info))
    check("…this browser's marks in the job list are gone (as the TUI's)", not the_list(user).selected)
    emit(view.actions.categorize, "click", {})
    await user.should_see("now in: proj X/production")
    path = [i for i in user.find(ui.input).elements if i.props.get("placeholder", "").startswith("a category")][-1]
    check("again: its category in the field", path.value == "proj X/production", path.value)
    user.find("Take out of its category").click()
    ok = await until(lambda: changes(core)[-1] == ("change_categories", 10, ["unassign", ["9001"]], "categorizing jobs"))
    check("Take out of its category", ok, changes(core)[-1:])
    ok = await until(lambda: user.notify.contains("1 job taken out of their category"))
    check("…said so", ok, user.notify.messages)
  simulate(core, scenario)


def test_categorize_from_the_list(check, core, no_loads):
  from nicegui import ui
  local_tab(core, job("9001"), job("100_1", name="sweep"), job("100_2", "PENDING", name="sweep", reason="Priority"))
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("3 queued")
    table = the_list(user)
    picked = [r for r in table.rows if r["key"] in ("9001", "group|100")]
    emit(table, "selection", {"added": True, "rows": picked, "keys": [r["key"] for r in picked]})
    emit(button(user, "Categorize…"), "click", {})
    await user.should_see("Categorize 2 jobs: 9001, 100 (array)")
    check("Categorize…: the marked rows (an array's row: the whole array)", True)
    path = [i for i in user.find(ui.input).elements if i.props.get("placeholder", "").startswith("a category")][0]
    path.value = "runs"
    emit(path, "keydown.enter", {})
    ok = await until(lambda: changes(core))
    check("Enter in the field (as the TUI's): the jobs and the array in it, with their names",
          ok and changes(core)[-1][2] == ["assign", ["9001", "100"], "runs", {"9001": "sim", "100": "sweep"}], changes(core))
    ok = await until(lambda: user.notify.contains("2 jobs put in runs"))
    check("…said so", ok, user.notify.messages)
    ok = await until(lambda: not the_list(user).selected and "marked" not in the_list_status(user))
    check("…the marks are gone; the list shows the category", ok and any(c["name"] == "category" for c in the_list(user).columns),
          [c["name"] for c in the_list(user).columns])
    core.category_answer = {"done": True, "result": None, "notices": [
      ("the cluster cannot be reached: the change is kept on the machine slurp runs on and written to the cluster with the next load", "warning", "lab", 8)]}
    emit(table, "selection", {"added": True, "rows": [r for r in the_list(user).rows if r["key"] == "9001"], "keys": ["9001"]})
    emit(button(user, "Categorize…"), "click", {})
    await user.should_see("Categorize job: 9001")
    path = [i for i in user.find(ui.input).elements if i.props.get("placeholder", "").startswith("a category")][-1]
    path.value = "offline/test"
    user.find("Put in the category").click()
    ok = await until(lambda: user.notify.contains("the change is kept on the machine slurp runs on and written to the cluster with the next load"))
    check("what the app says of the change (here: kept while the cluster cannot be reached), in this browser", ok, user.notify.messages)
  simulate(core, scenario)


def test_array_shell_cancel(check, core, no_loads, monkeypatch):
  from slurp.web import cancel, view as views
  local_tab(core, job("100_3", submit="sbatch --array=1-6 arr.sh"))
  shells, cancels = [], []
  monkeypatch.setattr(views.TabPanel, "open_node_shell", lambda panel, job: shells.append(job.jid))
  async def cancelled(view):
    cancels.append(view.jid)
  monkeypatch.setattr(cancel, "cancel_job", cancelled)
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("1 queued")
    view = await open_job(user, "100_3")
    emit(view.actions.shell, "click", {})
    check("Shell…: this browser's shell on a node of the job", shells == ["100_3"], shells)
    emit(view.actions.cancel, "click", {})
    ok = await until(lambda: cancels)
    check("Cancel job: the job view's cancel", ok and cancels == ["100_3"], cancels)
    emit(view.actions.array, "click", {})
    ok = await until(lambda: "array 100" in view.panel.views)
    check("Array: the array's view, in a subtab of this browser's", ok and view.panel.subtabs.value == "array 100", list(view.panel.views))
  simulate(core, scenario)
