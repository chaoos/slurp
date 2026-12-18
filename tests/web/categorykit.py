"""Helpers of the web tests of M5's stage 2 (the ☰ menu, the categories window and its rules, Options): the fake
core's tabs with categories and jobs (daint 11: connected, with a store of categories, a rule, notes, a hidden
category; the jobs of its job list; older jobs Slurm knows: core.sacct), a job as Slurm reports it, the page's view,
the menu's entries, waiting while the fake app goes on (core.pump()), what the app published of Options."""
from datetime import datetime

from tabskit import opened, until, view_of, with_tabs  # noqa: F401 (the same tabs: Local 10, daint 11 connected, jureca 12 not)


def job(jid, name="run", state="COMPLETED", submit="2026-11-30T10:00:00", end="2026-11-30T11:00:00", nodes="1", elapsed="01:00:00",
        partition="normal", account="proj", user="me", queued=False):
  """A job as Slurm reports it (the fields the job list, the job view and the categories read)"""
  from slurp.cluster.jobs import Job
  seconds = sum(int(x) * f for x, f in zip(elapsed.split(":"), (3600, 60, 1)))
  return Job({"JobID": jid, "JobName": name, "State": state, "Submit": submit, "Start": submit if state != "PENDING" else "Unknown",
              "End": end if state not in ("RUNNING", "PENDING") else "Unknown", "NNodes": nodes, "NodeList": "nid001", "NTasks": "1",
              "Elapsed": elapsed, "ElapsedRaw": str(seconds), "Timelimit": "02:00:00", "AllocCPUS": "4", "AllocTRES": "cpu=4,node=1",
              "ReqTRES": "cpu=4", "Partition": partition, "Account": account, "User": user, "ExitCode": "0:0", "WorkDir": "/scratch/me/run",
              "SubmitLine": "sbatch job.sh", "StdOut": "/scratch/me/run/slurm-%j.out", "StdErr": "", "Reason": "None"}, queued=queued)

def with_categories(core):
  """The fake core's tabs (with_tabs), daint with categories and a job list -> (local, daint, jureca). daint's store:
  proj X/production (9001, 9002; notes), proj X/tests (9003; hidden), CI with a rule (ci-[0-9]+, jobs in no category);
  its job list: 9001, 9002 (running), 9003, 9004 (ci-17, in no category), the array 9010 (tasks 1, 2: in no category);
  Slurm knows the old 8000 too (core.sacct)"""
  from slurp import joblist
  from slurp.cluster import categories as cat
  local, daint, jureca = with_tabs(core)
  daint.slurm_cluster = "daint"
  store = cat.Store("daint")
  store.assign(["9001", "9002", "8000"], "proj X/production", {"9001": "prod-1", "9002": "prod-2", "8000": "old"})
  store.assign(["9003"], "proj X/tests", {"9003": "test-1"})
  store.add("CI")
  store.note("proj X/production", "## Production\n\nthe **baseline** runs, see https://wiki.example.org/prod\n")
  store.hide("proj X/tests")
  store.set_rule(cat.rule_entry({"id": "r1", "pattern": "ci-[0-9]+", "category": "CI", "scope": "uncategorized", "after": 0}))
  daint.categories = store
  jobs = [job("9001", "prod-1"), job("9002", "prod-2", "RUNNING"), job("9003", "test-1", "FAILED"), job("9004", "ci-17"),
          job("9010_1", "arr"), job("9010_2", "arr", "CANCELLED")]
  daint.jobs = {j.jid: j for j in jobs}
  daint.loaded, daint.updated = True, datetime(2026, 12, 1, 10, 30)
  joblist.assign_categories(daint)
  core.sacct = {j.jid: [j] for j in jobs if "_" not in j.jid}
  core.sacct["9010"] = [j for j in jobs if j.jid.startswith("9010_")]
  core.sacct["8000"] = [job("8000", "old", submit="2026-10-01T10:00:00", end="2026-10-01T12:00:00", elapsed="02:00:00")]
  return local, daint, jureca

def menu_entries(user):
  """The ☰ menu's entries of the user's page, in their order (a line: None)"""
  from nicegui import ui
  view = view_of(user)
  out = []
  for e in view.menu.default_slot.children:
    out.append(item_text(e) if isinstance(e, ui.menu_item) else None if isinstance(e, ui.separator) else type(e).__name__)
  return out

def item_text(item):
  """The text of a menu's entry (in its section)"""
  return "".join(getattr(e, "text", "") for e in item.descendants())

def choose(user, action):
  """The user chooses an entry of the ☰ menu (the menu's own handler, as a click calls it)"""
  from nicekit import emit
  emit(view_of(user).menu_items[action], "click", {})

def options_published(core):
  """What the app published of Options (the topic "options"): its data"""
  return [data for topic, data in core.xfer.published if topic == "options"]
