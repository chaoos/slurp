"""Cancelling as data (slurp/cancel.py), for both frontends: what the dialog says of a reason and of the job chosen,
what it keeps, what is cancelled (a job, an array, its pending tasks) and what scancel's answer says, the job a kept
reason names"""
import types
from datetime import datetime

from slurp import cancel as c


def job(jid, raw=None, name="run", state="RUNNING", submit="2026-11-17T10:00:00"):
  return types.SimpleNamespace(jid=jid, rec={"JobName": name, "WorkDir": "/w", "Submit": submit, "JobIDRaw": raw or jid}, command="",
                               state=state, queued=state == "PENDING", running=state == "RUNNING")


WEB = {"choose": "a click chooses one", "quota": ""}


def test_what_the_dialog_says(check):
  check("a dependency: how Slurm does it", "--dependency=afterok" in c.reason_hint("dependency"))
  check("a reason without a hint: none", c.reason_hint("bug") == "" and c.reason_hint(None) == "")
  check("the quota: the TUI names its key, a frontend its own words (none)", c.reason_hint("resources").endswith(
        "and the quota (Q in the job list) show how close it is.") and c.reason_hint("resources", WEB).endswith(
        "and the quota show how close it is."), c.reason_hint("resources", WEB))
  check("what a reason asks for", c.wants("duplicate") == "job" and c.wants("other") == "text" and c.wants("hung") == "" and c.wants(None) == "")
  check("the details: in your words for another reason", c.details_placeholder("other") == "the reason, in your words"
        and c.details_placeholder("hung").startswith("details (optional)"))
  check("another reason must be said", c.missing_reason("other", "  ") == "say the reason below (or choose one of the list)"
        and c.missing_reason("other", "smoke") == "" and c.missing_reason(None, "") == "")
  choices = [(job("9002", name="twin"), True), (job("9005", name="run05"), False), (job("9500_1", name="9500-arr"), False)]
  check("the search: every word", [j.jid for j, _ in c.matching(choices, "RUN05")] == ["9005"] and len(c.matching(choices, "")) == 3)
  none = c.chosen_parts(choices, "", 3)
  check("none chosen: how one is (the TUI's key, or a frontend's words)", none == [("none chosen (Enter or a click chooses one; none: leave it)", "dim")]
        and c.chosen_parts(choices, "", None, WEB) == [("none chosen (a click chooses one; none: leave it)", "dim")], none)
  chosen = c.chosen_parts(choices, "9500")
  check("one chosen (an array by its id)", chosen[0] == ("chosen: ", "bold") and chosen[1][0].startswith("9500  9500-arr  RUNNING  submitted"), chosen)
  check("more than are listed; none that matches", c.chosen_parts(choices, "", 60)[-1] == ("  · 60 match, the first 50 listed: type more", "dim")
        and c.chosen_parts(choices, "", 0)[-1] == ("  · no job of the job list matches", "yellow"))


def test_what_is_kept(check):
  at = datetime(2026, 11, 25, 10, 0)
  check("nothing said: no reason (it is cancelled all the same)", c.reason_entry(None, "  ", "", True) is None)
  check("only details: another reason", c.reason_entry(None, "smoke", "", True, at) == {"reason": "other", "label": "", "text": "smoke",
        "related": "", "at": "2026-11-25 10:00"})
  check("submitted twice: the job chosen", c.reason_entry("duplicate", " pressed twice ", "9002", True, at) == {"reason": "duplicate",
        "label": "Submitted twice by mistake", "text": "pressed twice", "related": "9002", "at": "2026-11-25 10:00"})
  check("a job chosen, then a reason that names none: not kept", c.reason_entry("hung", "", "9002", True, at)["related"] == "")
  check("no jobs to choose from: none kept", c.reason_entry("duplicate", "", "9002", False, at)["related"] == "")


def test_what_is_cancelled(check):
  plan = c.job_cancel_plan(job("9600_17", raw="9600017"))
  check("a job: scancel of its raw id (a running array task's own number), the dialog's texts", plan["args"] == ["scancel", "9600017"]
        and plan["title"] == "Cancel job 9600_17?" and plan["message"] == "This cannot be undone.  scancel 9600017" and plan["ok"] == "Cancel job"
        and plan["id"] == "9600_17" and plan["env"] == {"SLURM_TIME_FORMAT": "standard"}, plan)
  tasks = {i: {"state": "RUNNING" if i <= 30 else "COMPLETED" if i <= 140 else "PENDING"} for i in range(1, 151)}
  pending = c.array_cancel_plan("9600", tasks, True)
  check("an array's pending tasks", pending["args"] == ["scancel", "--state=PENDING", "9600"] and pending["title"] == "Cancel the pending tasks?"
        and pending["message"] == "Cancel the pending tasks of job 9600: 10 tasks (141-150).\n\nscancel --state=PENDING 9600"
        and pending["ok"] == "Cancel pending" and pending["keep_what"] == "the pending tasks", pending)
  whole = c.array_cancel_plan("9600", tasks, False)
  check("the whole array", whole["args"] == ["scancel", "9600"] and whole["message"] == "Cancel the whole array of job 9600: 40 tasks "
        "(1-30,141-150), running tasks included. Ended tasks are not affected.\n\nscancel 9600" and whole["ok"] == "Cancel array"
        and whole["keep_what"] == "", whole["message"])
  check("none that it hits (not loaded yet): it says so less, it runs all the same", c.array_cancel_plan("9600", {}, True)["message"]
        == "Cancel the pending tasks of job 9600.\n\nscancel --state=PENDING 9600")
  check("the answers", c.answer_note(plan, 0, "", "") == ("Cancellation requested for job 9600_17", "information", None)
        and c.answer_note(plan, 1, "", "scancel: error: Invalid job id\n") == ("Could not cancel job 9600_17: scancel: error: Invalid job id", "error", None)
        and c.answer_note(plan, 1, "", "") == ("Could not cancel job 9600_17: Slurm command failed", "error", None)
        and c.answer_note(pending, 0, "", "") == ("cancelled the pending tasks of job 9600", "information", 5)
        and c.answer_note(whole, 1, "", "x" * 400) == ("scancel failed: " + "x" * 300, "error", 10))


def test_a_step_is_cancelled(check):
  j = job("9600_17", raw="9600017")
  j.rec["SubmitLine"] = "sbatch job.sh"
  step = lambda n, state="RUNNING", name="app", line="srun ./app --x 1": {"JobID": f"9600_17.{n}", "JobName": name, "State": state, "SubmitLine": line}
  check("which can be: an srun that runs; not the batch script, Slurm's own, one that ended",
        [c.step_cancellable(j, s) for s in (step("0"), step("batch"), step("extern"), step("interactive"), step("1", "COMPLETED"), step("2", "CANCELLED by 1"))]
        == [True, False, False, False, False, False])
  plan = c.step_cancel_plan(j, step("3"))
  check("scancel of the job's raw id and the step's number", plan["args"] == ["scancel", "9600017.3"] and plan["title"] == "Cancel step 9600_17.3?", plan)
  check("the dialog: which step, what becomes of the job, the command", plan["message"].startswith("app: srun ./app --x 1\n\nThe job goes on:")
        and plan["message"].endswith("This cannot be undone.  scancel 9600017.3"), plan["message"])
  check("slurp's own step: said", "slurp's own" in c.step_cancel_plan(j, step("4", name="slurp"))["message"])
  check("the answers name the step", c.answer_note(plan, 0, "", "") == ("Cancellation requested for step 9600_17.3", "information", None)
        and c.answer_note(plan, 1, "", "scancel: error: no\n") == ("Could not cancel step 9600_17.3: scancel: error: no", "error", None))
  j.rec["SubmitLine"] = "srun -n 4 ./app"
  check("a job that is an srun: it ends with it", "The job is this srun" in c.step_cancel_plan(j, step("0"))["message"])
  j.running = False
  check("a job that ended: none", not c.step_cancellable(j, step("0")))


def test_the_job_a_reason_names(check):
  jobs = {j.jid: j for j in (job("9001"), job("9600_1"), job("9600_2"))}
  check("a job, an array (by its id: a task of it), none", c.find_job(jobs, "9001") == ("job", jobs["9001"])
        and c.find_job(jobs, "9600") == ("array", jobs["9600_1"]) and c.find_job(jobs, "9600_2") == ("job", jobs["9600_2"])
        and c.find_job(jobs, "4711") is None)
