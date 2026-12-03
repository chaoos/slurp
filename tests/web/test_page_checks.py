"""The Checks of a job in the web UI (NiceGUI's simulated browser): the TUI's checks bar and findings (the summary, an
entry per finding, open ones staying open when the second part comes), the checked script with the lines of the
findings, Mute, Copy, Fixed copy, Placement, What changed, the rule catalogue, and a check shared by the job's views.
The findings are the engine's, of the lab's bad script (9005's), without a cluster (stand-ins for the remote work);
against the lab: the TUI's tests (tests/e2e/test_ui_scripts.py)."""
import asyncio
import json
import threading
from datetime import datetime

import pytest

from nicekit import emit

pytest.importorskip("nicegui")

from slurp import findings  # noqa: E402
from slurp.checks import engine as checks  # noqa: E402
from slurp.cluster.jobs import Job  # noqa: E402
from slurp.state import ClusterState  # noqa: E402

SCRIPT = ("#!/bin/bash\n#SBATCH -N 2\n#SBATCH --mem=64\n#SBATCH --time=2:00\n#SBATCH --output=nologs/out.txt\nmodule load gcc\n"
          "srun ./app --input in9005.dat\n#SBATCH --account=acct1\n") # (the lab's 9005: tests/e2e/lab/fakeslurm.py)

PLACEMENT = (["HOST=nid1"] + [f"CPU={i},{i},{i // 4}" for i in range(16)] + ["GPU=0,00000009:01:00.0,0", "GPU=1,00000019:01:00.0,1",
             "GPUPROC=100,00000019:01:00.0", "PROC=0|0|100|app|0-3|4|0:1 1:1 2:1 3:1 |0", "PROC=0|1|101|app|2-5|4|2:1 3:1 4:1 5:1 |0",
             "PROC=0|2|102|app|8-15|20|8:20 |0-1"]) # (placement.sh of a node, as tests/unit/test_checks.py has it)

STATES = {"9001": "RUNNING", "9005": "PENDING", "9008": "COMPLETED", "9009": "FAILED"}


@pytest.fixture(autouse=True)
def no_checks_kept():
  """The checks kept for the views of a job: none from another test (the tabs of the fake core have the same ids)"""
  findings._kept.clear()
  yield
  findings._kept.clear()


def a_job(jid, workdir):
  state = STATES[jid]
  rec = {"JobID": jid, "JobIDRaw": jid, "JobName": f"run{jid[-2:]}", "User": "me", "Account": "acct1", "Partition": "normal",
         "State": state, "NNodes": "2", "NodeList": "nid000001" if state == "RUNNING" else "None assigned", "NTasks": "8",
         "Elapsed": "00:30:00", "Timelimit": "01:00:00", "Start": "2026-11-16T10:00:00", "End": "Unknown",
         "Submit": "2026-11-16T09:59:00", "WorkDir": str(workdir), "SubmitLine": f"sbatch job{jid[-1]}.sh",
         "ExitCode": "1:0" if state == "FAILED" else "0:0"}
  return Job(rec=rec, queued=state in ("RUNNING", "PENDING"), reason="Priority" if state == "PENDING" else "",
             command="srun ./app --input in9005.dat", err=("file", 0))


class Lab:
  """The remote work of the checks as the test lets it go: a check (the engine on the bad script, as submitted; 9008:
  no script known), its environment (none here), Placement, What changed"""

  def __init__(self, monkeypatch):
    from slurp.checks import placement
    from slurp.cluster import details, remote
    self.first, self.environment = threading.Event(), threading.Event()
    self.first.set()
    self.checks = [] # (job id, live, the tab's name in its worker) of each check
    def check_job(job, full=True, replay=None, live=None):
      self.checks.append((job.jid, live, remote.tab_name()))
      self.first.wait(10)
      script = None if job.jid == "9008" else SCRIPT
      return checks.check_script_text(script, job=job, submitted=script, live=live)
    def replay_environment(ctx):
      self.environment.wait(10)
      return {}
    monkeypatch.setattr(checks, "check_job", check_job)
    monkeypatch.setattr("slurp.checks.environment.replay_environment", replay_environment)
    monkeypatch.setattr(details, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": [], "progress": None})
    self.probes = []
    def probe(job):
      self.probes.append((job.jid, remote.tab_name()))
      return placement.analyse({0: PLACEMENT})
    monkeypatch.setattr(placement, "probe", probe)
    self.changed = []
    def what_changed(job):
      self.changed.append((job.jid, remote.tab_name()))
      return (f"What changed: job {job.jid} ({job.rec['JobName']}, {job.state}) against the last run that worked\n\n"
              f"No completed job named {job.rec['JobName']} in the 30 days before this one.\n")
    monkeypatch.setattr(checks, "what_changed", what_changed)


class Connection:
  """A tab's connection, ready (the work bound to it: tab_name() is its destination)"""
  destination, ready, state = "daint", True, "ready"


def a_tab(core, tmp_path, *jids, remote=False):
  cluster = ClusterState("daint", "daint") if remote else ClusterState("Local") # (Local: its work runs on this machine)
  if remote:
    cluster.connection = Connection()
  cluster.jobs = {jid: a_job(jid, tmp_path) for jid in jids}
  cluster.loaded, cluster.updated = True, datetime(2026, 11, 16, 10, 30)
  uid = 11 if remote else 10
  core.rows = [dict(r, in_tui=r["id"] == uid) for r in core.rows]
  core.clusters[uid] = cluster
  return cluster


def sections(monkeypatch):
  """The ChecksSections made (one per job view), in their order"""
  from slurp.web.job_checks import ChecksSection
  made = []
  init = ChecksSection.__init__
  def record(self, view):
    init(self, view)
    made.append(self)
  monkeypatch.setattr(ChecksSection, "__init__", record)
  return made


def open_job(user, jid):
  from nicegui import ui
  table = [t for t in user.client.elements.values() if isinstance(t, ui.table) and any(c["name"] == "jobid" for c in t.columns)][0]
  emit(table, "rowClick", [{}, {"key": jid, "kind": "job"}, 0]) # (a click on the job's row; also while a job is shown)


def summary(section):
  return "".join(label.text for label in section.summary.default_slot.children)


def titles(section):
  return [entry.text for _, entry in section.entries]


def kept_calls(core):
  return [c for c in core.calls if c[0] == "keep_checks"]


def button_in(element, text):
  from nicegui import ui
  return next(b for b in element.descendants() if isinstance(b, ui.button) and b.text == text)


async def until(cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


class Answer:
  """The browser's answer to a script: awaited (true) or not (fire and forget)"""
  def __await__(self):
    return self.true().__await__() # (a coroutine made only when awaited)
  async def true(self):
    return True


def test_findings_and_the_script(check, core, monkeypatch, tmp_path):
  from nicegui import ui
  lab = Lab(monkeypatch)
  cluster = a_tab(core, tmp_path, "9005")
  made = sections(monkeypatch)
  revealed, copied, scripts = [], [], []
  monkeypatch.setattr(ui.codemirror, "reveal_line", lambda self, line: revealed.append(line))
  def run_javascript(code, **kw): # (the browser: a copy to its clipboard works, other scripts just run)
    scripts.append(code)
    if "navigator.clipboard.writeText(" in code:
      copied.append(json.loads(code.partition("writeText(")[2].partition(").then")[0]))
    return Answer()
  monkeypatch.setattr(ui, "run_javascript", run_javascript)
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("1 queued")
    open_job(user, "9005")
    ok = await until(lambda: made and "✖" in summary(made[0]))
    s = made[0] if made else None
    check("the job opens and its checks run: the summary of the first part (the environment follows)",
          ok and summary(s) == "✖ 2 errors · ⚠ 2 warnings · ℹ 5 hints  (open an entry for the details; rule catalogue)  "
          "(the script as submitted) (checking the environment on the login node …)", summary(s) if s else made)
    check("…once, on this machine (the tab's)", [c[0] for c in lab.checks] == ["9005"] and lab.checks[0][2] == "Local", lab.checks)
    check("an entry per finding, the most severe first, titled as in the TUI (the colour of its severity)",
          titles(s)[:4] == ["✖ R01 · line 3 · --mem=64 means 64 MB (no unit: megabytes)",
                            "✖ S03 · line 8 · after the first command (line 6): Slurm ignores it",
                            "⚠ R02 · line 4 · --time=2:00 means 2 minutes 0 seconds (minutes:seconds)",
                            "⚠ B05 · line 5 · --output=nologs/out.txt: every run overwrites it"]
          and len(titles(s)) == 9 and s.entries[0][1].props.get("header-class") == "text-red-8"
          and s.entries[2][1].props.get("header-class") == "text-amber-9", titles(s))
    ok = await until(lambda: kept_calls(core))
    kept = kept_calls(core)
    check("…shared with the job's other views (the app keeps it): the first part, the job's findings",
          ok and kept[0][1:3] == (10, "9005") and kept[0][3].environment_follows
          and [f.rule.id for f in cluster.jobs["9005"].checks][:2] == ["R01", "S03"], kept)
    # the script: the text checked, the lines with findings marked
    check("the checked script below the findings: the text as submitted, read only",
          s.script is not None and s.script.value == SCRIPT and s.script_box.visible and not s.script.enabled)
    marks = {d["line"]: d.get("class") for d in s.script.decorations} if s.script else {}
    check("…the lines of the findings marked by the most severe (3, 8 errors; 4, 5 warnings; 6, 7 hints)",
          marks == {3: "bg-red-1", 4: "bg-amber-1", 5: "bg-amber-1", 6: "bg-cyan-1", 7: "bg-cyan-1", 8: "bg-red-1"}, marks)
    check("…a marked line's findings as its tooltip", s.script.line_tooltips.get(3) == "✖ R01 · --mem=64 means 64 MB (no unit: megabytes)",
          s.script.line_tooltips)
    # an entry opened meanwhile stays open when the environment comes
    first = s.entries[0][1]
    first.value = True
    lab.environment.set()
    ok = await until(lambda: summary(s).endswith("(the script as submitted)"))
    check("the second part (the environment): the summary without it, the entries as they were (the open one open)",
          ok and s.entries[0][1] is first and first.value, summary(s))
    ok = await until(lambda: len(kept_calls(core)) == 2)
    check("…shared too", ok and not kept_calls(core)[1][3].environment_follows)
    for text in ("Why it matters:", "How to fix:", "R01 in the rule catalogue →", "Go to line 3", "Mute R01 everywhere"):
      await user.should_see(text)
    check("an entry: why it matters, how to fix, the rule in the catalogue, Go to line, Mute", True)
    user.find("Go to line 3").click()
    outlined = [d for d in s.script.decorations if d.get("attributes")]
    check("Go to line: the script scrolled to the line, the line outlined", revealed == [3] and len(outlined) == 1
          and outlined[0]["line"] == 3 and 3 in [d["line"] for d in s.script.decorations if d.get("class")], (revealed, s.script.decorations))
    snippet = next(f for f in s.shown.findings if f.snippet)
    entry = next(e for k, e in s.entries if k == findings.finding_key(snippet))
    copy = button_in(entry, "") # (the copy icon beside the snippet)
    emit(copy, "click", {})
    await until(lambda: copied)
    await until(lambda: copy.icon == "sym_o_check")
    check("…its icon a check mark for a few seconds", copy.icon == "sym_o_check" and "slurp-copied" in copy.classes, copy.icon)
    check("Copy: the fix to this browser's clipboard, said so", copied == [snippet.snippet]
          and f"copied the fix for {snippet.rule.id} (the browser's clipboard)" in user.notify.messages, (copied, user.notify.messages))
    # Mute: in the config (the app's), then checked again
    lab.environment.clear()
    user.find("Mute R01 everywhere").click()
    ok = await until(lambda: ("mute_rule", "R01") in core.calls and len(lab.checks) == 2)
    check("Mute R01 everywhere: the app mutes it, this browser says so, the job is checked again", ok
          and 'R01 is muted (to report it again: remove it from "checks_muted" in the config)' in user.notify.messages,
          (core.calls[-3:], user.notify.messages))
    ok = await until(lambda: summary(s).endswith("(checking the environment on the login node …)"))
    check("…its first part: the open entry still open", ok and s.entries[0][1] is first and first.value, summary(s))
    lab.environment.set()
    await until(lambda: summary(s).endswith("(the script as submitted)"))
    # Check: the summary says it checks, the entries stay meanwhile
    lab.first.clear()
    emit(button_in(s.list.parent_slot.parent, "Check"), "click", {})
    ok = await until(lambda: summary(s) == "checking the script and the job …")
    check("Check: the summary says so at once, the entries stay meanwhile", ok and len(s.entries) == 9, summary(s))
    lab.first.set()
    ok = await until(lambda: summary(s).endswith("(the script as submitted)"))
    check("…then its results (both parts)", ok and len(lab.checks) == 3, summary(s))
    # Fixed copy
    user.find("Fixed copy…").click()
    await user.should_see(f"Fixed copy of {tmp_path}/job5.sh")
    await user.should_see("• S03: 1 #SBATCH lines moved before the first command")
    await user.should_see("The original stays as it is. Fixes that need your decision (memory units, time limits, paths) are not made")
    diff = [c.content for c in user.find(ui.code).elements if "job5.fixed.sh" in c.content]
    check("Fixed copy…: the fixes that are safe, as a diff of the script and its copy next to it",
          diff and f"+++ {tmp_path}/job5.fixed.sh" in diff[0] and "+#SBATCH --output=nologs/out_%j.txt" in diff[0], diff)
    (tmp_path / "job5.fixed.sh").write_text("taken\n")
    user.find("Write job5.fixed.sh").click()
    ok = await until(lambda: (tmp_path / "job5.fixed2.sh").exists())
    check("Write: the copy written (job5.fixed.sh is taken: job5.fixed2.sh), said so",
          ok and "module purge" in (tmp_path / "job5.fixed2.sh").read_text() and f"wrote {tmp_path}/job5.fixed2.sh" in user.notify.messages,
          user.notify.messages[-2:])
    panel = s.view.panel
    ok = await until(lambda: f"path {tmp_path}/job5.fixed2.sh" in panel.views)
    check("…and opened in the script view, in a subtab (the TUI's job window opens it too)", ok
          and panel.subtabs.value == f"path {tmp_path}/job5.fixed2.sh", list(panel.views))
    panel.subtabs.set_value("job 9005") # (back to the job)
    panel.show_subtab("job 9005")
    # the rule catalogue: the tab's subtab (web/catalogue.py; M5), at a rule
    user.find(kind=ui.button, content="Rule catalogue").click() # (the checks' button: the ☰ menu has one too)
    ok = await until(lambda: "rules" in panel.views and panel.views["rules"][2].parts)
    rules = panel.views["rules"][2]
    top = rules.parts[""].props.get("innerHTML", "")
    check("Rule catalogue: the catalogue of the job's tab in its subtab, without the TUI's keys", ok and panel.subtabs.value == "rules"
          and "The guides explain the background" in top and "(F1)" not in top, top[:600])
    panel.subtabs.set_value("job 9005") # (back to the job)
    panel.show_subtab("job 9005")
    link = next(label for label in user.find(ui.label).elements if label.text == "R01 in the rule catalogue →")
    emit(link, "click", {})
    ok = await until(lambda: rules.title.text == "Rule catalogue › R01" and panel.subtabs.value == "rules")
    check("a finding's rule: the same catalogue, shown at the rule's part", ok and scripts
          and f'getElementById("{rules.parts["R01"].html_id}")' in scripts[-1], (scripts[-1:], rules.title.text))
  from test_pages import simulate
  simulate(core, scenario)


def test_placement_what_changed_and_no_script(check, core, monkeypatch, tmp_path):
  """A running job (Placement), one that failed (What changed), one whose script is not known; on a remote tab: every
  piece of remote work with its connection (not the TUI's tab)"""
  from nicegui import ui
  lab = Lab(monkeypatch)
  a_tab(core, tmp_path, "9001", "9008", "9009", remote=True)
  made = sections(monkeypatch)
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("1 queued")
    open_job(user, "9001")
    ok = await until(lambda: made and summary(made[0]).endswith("(checking the environment on the login node …)"))
    s = made[0]
    check("a running job: its checks run with its tab's connection", ok and lab.checks and lab.checks[0][2] == "daint", lab.checks)
    lab.environment.set()
    await until(lambda: summary(s).endswith("(the script as submitted)"))
    check("…Placement shown, What changed not (it runs)", s.placement_button.visible and not s.changed_button.visible)
    user.find("Placement").click()
    await user.should_see("Placement of job 9001: where its tasks and threads run")
    await user.should_see("⚠ nid1: tasks 0.0 and 0.1 share 2 CPUs (2-3)")
    await user.should_see("bound: the CPUs a task may run on · now: where its threads are at the moment · # several tasks · · none")
    shown = " ".join(label.text for label in user.find(ui.label).elements)
    check("Placement: its problems, the map of each node (NUMA domains, cores, GPUs), the NUMA guide, with the tab's connection",
          "nid1" in shown and "NUMA 0  bound " in shown and "task 0.2 app: 20 threads, CPUs 8-15, NUMA 2,3" in shown
          and "NUMA guide" in shown and lab.probes == [("9001", "daint")], lab.probes)
    user.find("Close").click()
    ok = await until(lambda: len(lab.checks) == 2)
    check("Close: the job checked again with where its tasks run (N05)", ok and lab.checks[-1][1] is not None
          and lab.checks[-1][1]["problems"], lab.checks[-1][:2] if lab.checks else None)
    lab.environment.set()
    # a job that failed
    open_job(user, "9009")
    ok = await until(lambda: len(made) == 2 and "✖" in summary(made[1]))
    s9 = made[1] if len(made) == 2 else None
    check("a job that failed: What changed shown, Placement not", ok and s9.changed_button.visible and not s9.placement_button.visible)
    emit(s9.changed_button, "click", {})
    ok = await until(lambda: lab.changed)
    changes = lambda: s9.view.panel.views.get("text 9009 what changed")
    ok = await until(lambda: changes() is not None) and ok
    check("What changed: its text in the pager (a subtab), with the tab's connection", ok and lab.changed == [("9009", "daint")]
          and changes()[2].lines[0] == "What changed: job 9009 (run09, FAILED) against the last run that worked"
          and changes()[0].label == "9009 · what changed", lab.changed)
    # no script known
    open_job(user, "9008")
    ok = await until(lambda: len(made) == 3 and "only the job record" in summary(made[2]))
    s8 = made[2] if len(made) == 3 else None
    check("no script known: the note says so, no script section", ok
          and summary(s8).endswith("(no batch script known: only the job record is checked)") and not s8.script_box.visible,
          summary(s8) if s8 else made)
    emit(button_in(s8.list.parent_slot.parent, "Fixed copy…"), "click", {})
    await until(lambda: "no batch script known for this job" in user.notify.messages)
    check("…Fixed copy… says that no script is known", "no batch script known for this job" in user.notify.messages, user.notify.messages)
    # a tab that is not connected: nothing runs on this machine instead
    core.clusters[11].connection = None
    n = len(lab.checks)
    emit(button_in(s8.list.parent_slot.parent, "Check"), "click", {})
    await until(lambda: "not connected to daint" in user.notify.messages)
    check("Check on a tab that is not connected: it says so, nothing runs", "not connected to daint" in user.notify.messages
          and len(lab.checks) == n, user.notify.messages)
  from test_pages import simulate
  simulate(core, scenario)


def test_a_check_shared_by_the_views_of_the_job(check, core, monkeypatch, tmp_path):
  """Two browsers on the same job: a view that opens later shows the job's latest check at once (its own follows); a
  check made by another view (the other browser, the TUI's job window) is shown when it comes"""
  import httpx2
  from nicegui import core as ngcore
  from nicegui.testing import User
  lab = Lab(monkeypatch)
  lab.environment.set()
  a_tab(core, tmp_path, "9005")
  made = sections(monkeypatch)
  async def scenario(user, server):
    core.server = server # (the fake app tells the views what it keeps, as the app does)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await user.open("/")
      await user.should_see("1 queued")
      open_job(user, "9005")
      ok = await until(lambda: made and summary(made[0]).endswith("(the script as submitted)"))
      a = made[0]
      check("a browser: the job checked", ok and len(a.entries) == 9, summary(a))
      lab.first.clear() # (the other browser's own check waits)
      await other.open("/")
      open_job(other, "9005")
      ok = await until(lambda: len(made) == 2 and made[1].entries)
      b = made[1] if len(made) == 2 else None
      check("another browser on the job: the latest check shown at once, its own running", ok and titles(b) == titles(a)
            and summary(b) == "checking the script and the job …", summary(b) if b else made)
      lab.first.set()
      ok = await until(lambda: a.shown is not None and a.shown.by == id(b))
      check("…its check, when it comes, shown by the first browser too (the app pushes it)", ok and a.shown.findings == b.shown.findings)
      tui = findings.Checked(a.shown.findings[:1], a.shown.ctx, False, by=1) # (the TUI's job window checked: one finding)
      server.push(10, "checks", ("9005", tui))
      ok = await until(lambda: a.shown is tui and b.shown is tui)
      check("a check of the job by the TUI: shown by both browsers", ok and len(a.entries) == 1 and len(b.entries) == 1,
            (titles(a), titles(b)))
      server.push(10, "checks", ("9001", findings.Checked([], a.shown.ctx, False, by=1)))
      await asyncio.sleep(0.2)
      check("…a check of another job: not", a.shown is tui)
    finally:
      await other.http_client.aclose()
  from test_pages import simulate
  simulate(core, scenario)
