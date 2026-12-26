"""The job list from Slurm (cluster/jobs.py's load_jobs): the pending tasks of an array in one row of squeue, the
accounting asked only for the jobs that need it; against a small model of what squeue and sacct answer"""
import re
import subprocess
from datetime import datetime

import pytest

from slurp.cluster import jobs as J

SINCE = datetime(2026, 11, 10)


def ranges(tasks):
  return J.compress_array_ids(sorted(tasks))


class Slurm:
  """jobs: {id: {field: value}}; as the manual pages and the source of squeue and sacct say:
  squeue: with -r every task a row, else the pending ones of an array in one, their reasons joined
  sacct: with -S the jobs that ended after it or have not ended, without the pending ones not eligible yet; with -j all
  asked for; pending tasks in one row, which the id of one of them does not find"""
  destination, user = "lab", "me"

  def __init__(self):
    self.jobs, self.before, self.sent, self.cut, self.down = {}, {}, [], False, {} # before: runs of requeued jobs

  def add(self, jid, state="PENDING", reason="Priority", start="", end="Unknown", eligible=True, **rec):
    r = dict.fromkeys(J.SACCT_FIELDS, "")
    r.update(JobID=jid, JobIDRaw=jid, JobName="run", User="me", Account="acc", Partition="normal", State=state, NNodes="1", Elapsed="00:00:00",
             Timelimit="01:00:00", Submit="2026-11-01T09:00:00", Start=start or "2026-12-24T10:00:00", End=end, WorkDir="/w",
             SubmitLine=f"sbatch {jid.partition('_')[0]}.sh", StdOut="s-%j.out", StdErr="s-%j.out", ReqMem="4G")
    self.jobs[jid] = r | rec | {"Reason": reason if state == "PENDING" else "None", "eligible": eligible}

  def run_many(self, requests, **kw):
    self.sent.append([argv for argv, _, _ in requests])
    return [subprocess.CompletedProcess(argv, *((self.down[argv[0]], "", "no answer") if argv[0] in self.down else (0, self.answer(argv), ""))) for argv, _, _ in requests]

  def run(self, argv, **kw):
    return self.run_many([(argv, None, None)])[0]

  def rows(self, jobs, one_by_one=False):
    out, arrays = [], {}
    for jid, r in jobs:
      array, _, task = jid.partition("_")
      if one_by_one or not task or r["State"] != "PENDING":
        out.append(r)
      else:
        arrays.setdefault(array, []).append((int(task), r))
    for array, tasks in arrays.items():
      spec = ranges(t for t, _ in tasks)
      name = f"{array}_[{spec[:3]}..." if self.cut else f"{array}_[{spec}%5]"
      out.append(dict(tasks[0][1], JobID=name, JobIDRaw=array, Reason=",".join(dict.fromkeys(r["Reason"] for _, r in tasks))))
    return out

  def answer(self, argv):
    ids = argv[argv.index("-j") + 1].split(",") if "-j" in argv else None
    jobs = [(jid, r) for jid, r in self.jobs.items() if ids is None or jid in ids or jid.partition("_")[0] in ids]
    if argv[0] == "squeue":
      queued = [(jid, r) for jid, r in jobs if r["State"] in ("PENDING", "RUNNING", "SPECIAL_EXIT")]
      return "".join("|".join(str(r[k]) for k in J.SQUEUE_FIELDS) + "\n" for r in self.rows(queued, "-r" in argv))
    if ids is not None:
      jobs = [(jid, r) for jid, r in jobs if r["State"] != "PENDING" or jid.partition("_")[0] in ids]
    since = argv[argv.index("-S") + 1] if "-S" in argv else ""
    if since.startswith("now-"):
      since = "2026-12-01T00:00:00"
    kept = [(jid, r) for jid, r in jobs if (ids is not None or r["eligible"]) and (r["End"] == "Unknown" or r["End"] >= since)]
    listed = {jid for jid, _ in kept} # (of a job's runs the last one that the options let through)
    kept += [(jid, r) for jid, r in self.before.items() if jid not in listed and (ids is None or jid in ids) and r["End"] >= since]
    out = []
    for r in self.rows(kept):
      out.append(r)
      if "-X" not in argv and r["State"] not in ("PENDING", "SPECIAL_EXIT"):
        steps = [("batch", ""), ("0", "srun ./first")] + ([("1", "srun ./second")] if r["Start"] < "2026-11-05" else [])
        out += [dict(r, JobID=f"{r['JobID']}.{n}", SubmitLine=line, JobName=f"step{n}") for n, line in steps
                if n != "0" or ids is not None or r["Start"] >= since] # (a step that ended before -S: left out)
    return "".join("|".join(str(r[k]) for k in J.SACCT_FIELDS) + "\n" for r in out)

  def commands(self):
    """What was sent, short: the command, its options, how many ids"""
    return [[re.sub(r" --format=\S+| -[Pnh]\b| \S*T\S+:\S+:\S+", "", " ".join(f"<{a.count(',') + 1} ids>" if b == "-j" else a for b, a in zip([""] + argv, argv)))
             for argv in cmds] for cmds in self.sent]


@pytest.fixture
def slurm(monkeypatch):
  s = Slurm()
  monkeypatch.setattr(J, "conn", lambda: s)
  monkeypatch.setattr("slurp.cluster.remote.conn", lambda: s)
  return s


def by_id(jobs):
  return {j.jid: j for j in jobs}


def test_a_list_of_every_kind(check, slurm):
  slurm.add("1", "RUNNING", start="2026-11-12T10:00:00")
  slurm.add("2", "RUNNING", start="2026-11-02T10:00:00") # (began before since)
  slurm.add("3")
  slurm.add("4", reason="Dependency", eligible=False)
  slurm.add("5", "COMPLETED", start="2026-11-11T10:00:00", end="2026-11-11T11:00:00")
  slurm.add("6", "COMPLETED", start="2026-11-01T10:00:00", end="2026-11-01T11:00:00") # (ended before)
  for t in (1, 2):
    slurm.add(f"7_{t}", "RUNNING", start="2026-11-12T10:00:00")
  slurm.add("7_3", "FAILED", start="2026-11-12T10:00:00", end="2026-11-12T11:00:00")
  for t in (*range(4, 9), 12):
    slurm.add(f"7_{t}")
  for t in range(3):
    slurm.add(f"8_{t}", reason="JobHeldUser", eligible=False)
  slurm.add("8_9", "FAILED", start="2026-11-01T10:00:00", end="2026-11-01T11:00:00") # (ended before since)
  jobs = by_id(J.load_jobs(SINCE))
  check("every job and task, and nothing that ended before", sorted(jobs) == sorted(["1", "2", "3", "4", "5", *(f"7_{t}" for t in (1, 2, 3, 4, 5, 6, 7, 8, 12)), "8_0", "8_1", "8_2"]), sorted(jobs))
  check("queued: what squeue lists", {jid for jid, j in jobs.items() if not j.queued} == {"5", "7_3"})
  check("states and reasons", (jobs["7_12"].state, jobs["7_12"].reason, jobs["8_1"].reason, jobs["4"].reason, jobs["1"].state) == ("PENDING", "Priority", "JobHeldUser", "Dependency", "RUNNING"))
  check("the accounting of all: also of pending tasks and of those not eligible", all(j.rec["SubmitLine"] == f"sbatch {jid.partition('_')[0]}.sh" and j.rec["ReqMem"] == "4G"
        for jid, j in jobs.items()), {jid: j.rec["SubmitLine"] for jid, j in jobs.items()})
  check("each pending task under its own id", all(jobs[f"7_{t}"].rec["JobIDRaw"] == f"7_{t}" and jobs[f"7_{t}"].stdout_path() == "/w/s-%j.out" for t in (4, 12)))
  check("all the steps of the one that began before since", [s["JobID"] for s in jobs["2"].steps] == ["2.batch", "2.0", "2.1"], [s["JobID"] for s in jobs["2"].steps])
  check("asked for: the list and what ended in one round trip; then the one that began before, and one id for each job or array that is not eligible",
        slurm.commands() == [["squeue --me", "sacct -u me -S -E now"], ["sacct -j <1 ids>"], ["sacct -X -S now-5minutes -j <2 ids>"]], slurm.commands())


def test_only_queued(check, slurm):
  slurm.add("1", "RUNNING", start="2026-11-12T10:00:00")
  slurm.add("3_1", "COMPLETED", start="2026-12-20T10:00:00", end="2026-12-20T11:00:00")
  for t in range(2, 3000):
    slurm.add(f"3_{t}")
  jobs = by_id(J.load_jobs(None))
  check("no job that ended, also of an array that goes on", len(jobs) == 2999 and all(j.queued for j in jobs.values()), len(jobs))
  check("their accounting: one id for the array", jobs["3_2999"].rec["SubmitLine"] == "sbatch 3.sh" and slurm.commands() ==
        [["squeue --me"], ["sacct -j <1 ids>"], ["sacct -X -S now-5minutes -j <1 ids>"]], slurm.commands())


def test_reasons_that_differ(check, slurm):
  """squeue joins the reasons of an array's pending tasks: that array is asked for task by task"""
  for t in range(4):
    slurm.add(f"5_{t}", reason="JobHeldUser" if t == 2 else "Priority")
  slurm.add("6_1", reason="ReqNodeNotAvail, UnavailableNodes:nid001,nid002")
  slurm.add("6_2", reason="ReqNodeNotAvail, UnavailableNodes:nid001,nid002")
  jobs = by_id(J.load_jobs(SINCE))
  check("each task its own", [jobs[f"5_{t}"].reason for t in range(4)] == ["Priority", "Priority", "JobHeldUser", "Priority"], [jobs[f"5_{t}"].reason for t in range(4)])
  check("a reason with commas of its own: not asked again", jobs["6_2"].reason == "ReqNodeNotAvail, UnavailableNodes:nid001,nid002"
        and [c[c.index("-j") + 1] for cmds in slurm.sent for c in cmds if "-r" in c] == ["5"], slurm.commands())


def test_tasks_not_named_in_full(check, slurm):
  slurm.cut = True
  for t in range(1, 100, 7):
    slurm.add(f"5_{t}")
  jobs = by_id(J.load_jobs(SINCE))
  check("asked for one by one: all there", sorted(jobs) == sorted(f"5_{t}" for t in range(1, 100, 7)), sorted(jobs))


def test_no_accounting(check, slurm, monkeypatch):
  slurm.add("1", "RUNNING", start="2026-11-12T10:00:00")
  slurm.add("7_1"); slurm.add("7_2")
  slurm.down = {"sacct": 1}
  jobs = by_id(J.load_jobs(SINCE))
  check("sacct fails: the queue all the same", sorted(jobs) == ["1", "7_1", "7_2"] and jobs["7_2"].rec["JobName"] == "run", sorted(jobs))
  slurm.down = {"sacct": 255}
  with pytest.raises(RuntimeError, match="sacct failed: no answer"): # (else the jobs that finished would leave the list)
    J.load_jobs(SINCE)
  monkeypatch.setattr(J, "conn", lambda: None) # (slurp on the login node)
  for why, stays in (("Command '['sacct', …]' timed out after 300 seconds", True), ("[Errno 2] No such file or directory: 'sacct'", False)):
    monkeypatch.setattr(J, "run_many", lambda cmds, timeout=60: [subprocess.CompletedProcess(c, 255 * (c[0] == "sacct"), "" if c[0] == "sacct" else
                                                                                            slurm.answer(c), why) for c in cmds])
    try:
      listed = len(J.load_jobs(SINCE))
    except RuntimeError:
      listed = None
    check(f"here: {why[:12]}…", listed == (None if stays else 3), listed)
  monkeypatch.undo()
  monkeypatch.setattr(J, "conn", lambda: slurm); monkeypatch.setattr("slurp.cluster.remote.conn", lambda: slurm)
  check("only queued jobs asked for: the queue", len(J.load_jobs(None)) == 3)
  slurm.down = {"squeue": 1}
  with pytest.raises(RuntimeError, match="squeue failed"):
    J.load_jobs(SINCE)


def test_requeued(check, slurm):
  """A job that ran, was requeued and waits again, its new record not eligible yet: not with the times and steps of that run"""
  for jid in ("5", "6_1", "7"):
    slurm.add(jid, "NODE_FAIL", start="2026-11-12T10:00:00", end="2026-11-12T11:00:00", Elapsed="01:00:00")
    slurm.before[jid] = slurm.jobs[jid]
    slurm.add(jid, reason="BeginTime", eligible=False)
  slurm.jobs["7"]["eligible"] = True
  slurm.add("6_2")
  slurm.add("8", "SPECIAL_EXIT", start="N/A", eligible=False)
  slurm.before["8"] = dict(slurm.jobs["5"], JobID="8", State="FAILED", End="2026-11-12T11:00:00")
  held = by_id(J.load_jobs(SINCE)).get("8")
  check("one held after a requeue: no steps of the run before", held is not None and held.queued and not held.steps, held)
  del slurm.jobs["8"], slurm.before["8"]
  jobs = by_id(J.load_jobs(SINCE))
  check("all wait", {j.state for j in jobs.values()} == {"PENDING"} and sorted(jobs) == ["5", "6_1", "6_2", "7"], sorted(jobs))
  check("nothing of the run before", all(j.rec["Elapsed"] == "00:00:00" and j.rec["End"] == "Unknown" and not j.steps for j in jobs.values()),
        {jid: (j.rec["Elapsed"], j.rec["End"], len(j.steps)) for jid, j in jobs.items()})
  check("their accounting", all(j.rec["SubmitLine"] == f"sbatch {jid[0]}.sh" for jid, j in jobs.items()), {jid: j.rec["SubmitLine"] for jid, j in jobs.items()})
  check("its script is still to be asked for", J.needs_script(jobs["5"]))


def test_some_jobs(check, slurm):
  """jids (a job's window, a category): these from squeue and sacct, whatever their state; in parts"""
  for t in range(3):
    slurm.add(f"7_{t}")
  slurm.add("9", "COMPLETED", start="2026-01-01T10:00:00", end="2026-01-01T11:00:00")
  check("a task that waits: with what the row of its array says", [(j.jid, j.state, j.rec["SubmitLine"]) for j in J.load_jobs(None, jids=["7_1"])] == [("7_1", "PENDING", "sbatch 7.sh")])
  check("an old job, an array", sorted(by_id(J.load_jobs(None, jids=["9", "7"]))) == ["7_0", "7_1", "7_2", "9"])
  slurm.sent.clear()
  J.load_jobs(None, jids=[str(n) for n in range(1, 2501)])
  check("many ids: in parts", slurm.commands()[1] == ["sacct -j <1000 ids>", "sacct -j <1000 ids>", "sacct -j <500 ids>"], slurm.commands())
