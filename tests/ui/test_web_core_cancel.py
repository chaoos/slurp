"""The app's side of cancelling in a browser (ui/webcore_cancel.py): the browser's command takes the TUI's path (scancel
in a worker of the app, with the tab's connection, then why is kept with the job, offline too); what it says goes to
that browser (titled with its tab), not to the TUI; a remote tab without a connection is refused (it would run here)"""
import asyncio
import json
import os
import shutil
import subprocess
import types

import pytest

from slurp.cancel import LABELS, array_cancel_plan, job_cancel_plan, step_cancel_plan
from slurp.cluster import categories
from slurp.cluster.jobs import Job
from slurp.state import ClusterSession
from slurp.ui.app import Slurp
from slurp.ui.webui import WebCore


@pytest.fixture
def home(monkeypatch, tmp_path):
  home = tmp_path / "home"
  home.mkdir()
  monkeypatch.setenv("HOME", str(home))
  monkeypatch.setenv("PATH", "/usr/bin:/bin")
  if shutil.which("squeue") or shutil.which("scontrol"):
    pytest.skip("Slurm is on PATH")
  return home


async def until(pilot, cond, t=10):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


class Core(WebCore):
  """The app's WebCore, with tabs of the test's own besides the app's (not shown in the TUI)"""
  def __init__(self, app):
    super().__init__(app)
    self.extra = {}

  def cluster(self, uid):
    return self.extra.get(uid) or super().cluster(uid)


def test_cancel_from_a_browser(check, home, monkeypatch):
  import slurp.ui.screens.cancel as cancel_screen
  calls, answers = [], [(0, "")]
  def scancel(args, **kw):
    calls.append((args, kw.get("env")))
    code, err = answers[-1]
    if isinstance(code, Exception):
      raise code
    return subprocess.CompletedProcess(args, code, "", err)
  monkeypatch.setattr(cancel_screen, "run_cmd", scancel)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      core = Core(app)
      core.loop = asyncio.get_running_loop()
      told, kept = [], []
      tell, done = lambda *a: told.append(a), lambda: kept.append(1)
      job = Job(rec={"JobID": "9600_17", "JobIDRaw": "9600017", "State": "RUNNING"})
      entry = {"reason": "hung", "label": LABELS["hung"], "text": "no output since noon", "at": "2026-11-25 12:00"}
      got = await core.cancel(app.cluster.uid, job_cancel_plan(job), entry, tell, done)
      check("a job: scancel of its raw id, on the tab (here: this machine)", got is True
            and calls == [(["scancel", "9600017"], {"SLURM_TIME_FORMAT": "standard"})], (got, calls))
      check("…its answer goes to the browser, titled with the tab", told[:1] == [("Cancellation requested for job 9600_17", "information", "Local", None)], told)
      ok = await until(pilot, lambda: kept)
      path = os.path.join(os.environ["XDG_CONFIG_HOME"], "slurp", "categories.json")
      kept_there = json.load(open(path))["clusters"]["default"]["cancelled"] if os.path.exists(path) else {}
      check("…why is kept with the job (on the tab's cluster: this machine's file), then the browser hears it", ok
            and kept_there.get("9600_17", {}).get("text") == "no output since noon"
            and app.cluster.categories.cancel_reason_of("9600_17")["reason"] == "hung", kept_there)
      check("…nothing of it in the TUI", not any("9600_17" in str(n.message) for n in app._notifications),
            [str(n.message) for n in app._notifications])

      lab = ClusterSession("lab", "lab")
      core.extra[lab.uid] = lab
      told.clear()
      got = await core.cancel(lab.uid, array_cancel_plan("9600", {}, True), entry, tell, done)
      check("a remote tab without a connection: refused (its scancel would run here)", got is None and len(calls) == 1
            and told == [("not connected to lab", "warning", "lab", None)], (got, told))
      lab.connection = types.SimpleNamespace(destination="lab", ready=False, state="broken") # (it cannot be reached now)
      lab.categories = categories.Store("lab")
      told.clear()
      kept.clear()
      got = await core.cancel(lab.uid, array_cancel_plan("9600", {}, True), entry, tell, done)
      check("the pending tasks of an array, on that tab", got is True and calls[-1] == (["scancel", "--state=PENDING", "9600"], None), calls[-1])
      check("…the cluster cannot be reached: why is kept here, written to it with the next load; the browser is told so",
            told == [("cancelled the pending tasks of job 9600", "information", "lab", 5),
                     ("the cluster cannot be reached: the change is kept on the machine slurp runs on and written to the cluster with the next load", "warning", "lab", 8)]
            and lab.categories.cancel_reason_of("9600")["what"] == "the pending tasks" and lab.pending_categories[-1][:2] == ["cancel_reason", "9600"]
            and kept, (told, lab.pending_categories))

      told.clear()
      answers.append((1, "scancel: error: Invalid job id specified\n"))
      got = await core.cancel(app.cluster.uid, job_cancel_plan(job), None, tell, done)
      check("Slurm refuses: told as the TUI says it", got is False
            and told == [("Could not cancel job 9600_17: scancel: error: Invalid job id specified", "error", "Local", None)], told)
      told.clear()
      answers.append((0, ""))
      got = await core.cancel(app.cluster.uid, step_cancel_plan(job, {"JobID": "9600_17.2", "JobName": "app"}), None, tell, done)
      check("one step of a job", got is True and calls[-1][0] == ["scancel", "9600017.2"]
            and told == [("Cancellation requested for step 9600_17.2", "information", "Local", None)], (calls[-1], told))
      told.clear()
      answers.append((RuntimeError("the session ended"), ""))
      got = await core.cancel(app.cluster.uid, job_cancel_plan(job), entry, tell, done)
      ok = await until(pilot, lambda: told)
      check("the command fails: its error goes to the browser (titled with the tab of its connection)", got is None and ok
            and told == [("run_job_action failed: the session ended", "error", "Local", 10)], told)
      await pilot.press("q")
  asyncio.run(main())
