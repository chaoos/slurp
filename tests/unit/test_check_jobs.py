"""The light checks of the job list (checks/engine.py's check_jobs): the rules that compare a job with the others find
what going through the whole list for each job finds, in time linear in the list; the tasks of an array share theirs"""
import random
import re
import threading
import time

import pytest

from slurp.checks import engine
from slurp.checks.rules import fixed_outputs, JobIndex
from slurp.cluster import remote
from slurp.cluster.jobs import Job, SACCT_FIELDS


@pytest.fixture(autouse=True)
def no_cluster(monkeypatch):
  monkeypatch.setattr(engine, "gather_facts", lambda *a, **k: None)
  monkeypatch.setattr(engine, "run_probe", lambda requests: {})


def job(jid, state="PENDING", queued=None, script=None, reason="", **rec):
  r = dict.fromkeys(SACCT_FIELDS, "")
  r.update(JobID=jid, JobIDRaw=jid, JobName="run", State=state, NNodes="1", NTasks="1", WorkDir="/w", SubmitLine="sbatch run.sh",
           Timelimit="01:00:00", Elapsed="00:00:00", **{})
  r.update(rec)
  return Job(r, queued=state in ("PENDING", "RUNNING") if queued is None else queued, script=script, reason=reason)


def said(job, rule):
  return [f.evidence for f in job.checks if f.rule.id == rule]


def slowly(jobs):
  """What B11 and G05 say, each job compared with every other (as the rules were written first)"""
  out = {}
  for j in jobs:
    key = lambda o: (o.rec["JobName"], o.rec["SubmitLine"], o.rec["WorkDir"])
    twins = [o for o in jobs if o is not j and j.queued and o.queued and "_" not in o.jid + j.jid and key(o) == key(j)]
    mine = fixed_outputs(j) if j.queued else set()
    same = [o for o in jobs if o is not j and o.queued and o.rec["WorkDir"] == j.rec["WorkDir"] and mine & fixed_outputs(o)]
    out[j.jid] = (twins[0].jid if twins and key(j)[1] else None, same[0].jid if same else None)
  return out


def test_the_same_findings_as_comparing_all(check):
  rnd = random.Random(7)
  jobs = []
  for n in range(400):
    array = rnd.random() < 0.5
    jid = f"{100 + n // 8}_{n % 8}" if array else str(1000 + n)
    jobs.append(job(jid, rnd.choice(["PENDING", "PENDING", "RUNNING", "COMPLETED"]), JobName=rnd.choice("ab"), WorkDir=rnd.choice(["/w", "/v", ""]),
                    SubmitLine=rnd.choice(["sbatch a.sh", "sbatch b.sh", ""]), StdOut=rnd.choice(["log.txt", "/x/log.txt", "s-%j.out", ""]),
                    reason=rnd.choice(["", "Priority"]), script=rnd.choice([None, "#!/bin/bash\n./a > r.txt\n", "#!/bin/bash\n./a > /x/log.txt\n"])))
  engine.check_jobs(jobs)
  expected = slowly(jobs)
  found = {j.jid: tuple(m.group(1) if (m := re.match(r"job (\S+) ", " ".join(said(j, rule)))) else None for rule in ("B11", "G05")) for j in jobs}
  wrong = {jid: (found[jid], expected[jid]) for jid in found if found[jid] != expected[jid]}
  check("the same job twice (B11), the same files (G05): as comparing each job with all", not wrong, list(wrong.items())[:5])
  check("(both were found at all)", all(sum(v[i] is not None for v in found.values()) > 20 for i in (0, 1)))


def test_a_run_from_another_directory_that_worked(check):
  script = "#!/bin/bash\n./sim input.dat\n"
  failed = job("5", "FAILED", script=script, WorkDir="/here")
  engine.check_jobs([job("1", "COMPLETED", WorkDir="/here"), job("2", "FAILED", WorkDir="/there"), job("3", "COMPLETED", WorkDir="/there"),
                     job("4", "COMPLETED", WorkDir="/other"), failed])
  check("G18: names the first that completed elsewhere", len(said(failed, "G18")) == 1 and "job 3 of the same script from /there" in said(failed, "G18")[0],
        said(failed, "G18"))


def test_one_task_for_an_array(check, monkeypatch):
  asked = []
  monkeypatch.setattr(engine, "run_rules", lambda ctx, only=None, real=engine.run_rules: (asked.append(ctx.job.jid), real(ctx, only))[1])
  script = "#!/bin/bash\n#SBATCH --time=99:99:99:99\n./a in.txt\n"
  tasks = [job(f"7_{i}", script=script, StdOut="s-%A_%a.out", reason="Priority", Start=f"2026-12-2{i}T10:00:00") for i in range(1, 6)]
  held = job("7_9", script=script, StdOut="s-%A_%a.out", reason="JobHeldUser")
  running = [job(f"7_{i}", "RUNNING", script=script, StdOut="s-%A_%a.out") for i in (10, 11)]
  engine.check_jobs([*tasks, held, *running])
  check("one of the pending tasks that differ only in their id, one with another reason, each running one", asked == ["7_1", "7_9", "7_10", "7_11"], asked)
  check("its findings are those of the others", tasks[0].checks and all([f.evidence for f in t.checks] == [f.evidence for f in tasks[0].checks] for t in tasks))
  asked.clear()
  tasks = [job(f"8_{i}", StdOut="log.txt") for i in range(1, 4)]
  engine.check_jobs(tasks)
  check("tasks that write one file: each names another one", [said(t, "G05")[0].split()[1] for t in tasks] == ["8_2", "8_1", "8_1"], [said(t, "G05") for t in tasks])


def test_what_is_at_a_path_of_one_task(check, monkeypatch):
  """run_$SLURM_ARRAY_TASK_ID is looked up for the task that is checked only: what is found there is not said of the others"""
  asked = []
  def probe(requests):
    asked.extend(requests)
    return {r: engine.PathInfo(False) for r in requests}
  monkeypatch.setattr(engine, "run_probe", probe)
  script = "#!/bin/bash\ncd /w/{} || exit 1\nsource /w/setup.sh\n./a\n"
  own = [job(f"7_{i}", script=script.format("run_$SLURM_ARRAY_TASK_ID")) for i in (1, 2, 3)]
  same = [job(f"8_{i}", script=script.format("run")) for i in (1, 2)]
  engine.check_jobs(own + same)
  text = {j.jid: " · ".join(f.evidence for f in j.checks) for j in own + same}
  check("the task checked: its directory", "/w/run_1" in text["7_1"], text["7_1"])
  check("the others: not that one", not any("run_1" in text[jid] for jid in ("7_2", "7_3")), text)
  check("…but what holds for all of them", all("/w/setup.sh" in t for t in text.values()), text)
  check("a directory of all: said of all", "/w/run " in text["8_1"] and text["8_1"] == text["8_2"], text)
  check("looked up once", not any("run_2" in r for r in asked), asked)


def test_many_arrays_with_paths_of_their_tasks(check, monkeypatch):
  """(each array copied what was found at the paths of all of them)"""
  monkeypatch.setattr(engine, "run_probe", lambda requests: {r: engine.PathInfo(True, True, True, True) for r in requests})
  def spent(arrays):
    jobs = [job(f"{a}_{t}", WorkDir=f"/w/{a}", script="#!/bin/bash\n#SBATCH -o %a.out\n./a\n") for a in range(arrays) for t in (1, 2)]
    t = time.process_time()
    engine.check_jobs(jobs)
    return time.process_time() - t
  spent(100)
  few, many = spent(500), spent(4000)
  check("eight times the arrays: about eight times the time", many < 14 * few, (few, many))


def test_compared_again(check, monkeypatch):
  """A script came that writes a file the script of another job writes: that one is told too, and only it is looked at"""
  script = "#!/bin/bash\n./a > {}\n"
  jobs = [job(str(n), script=script.format("done.txt"), SubmitLine=f"sbatch {n}.sh") for n in range(300)] + [job("400", script=script.format("x.txt")), job("401"), job("402")]
  engine.check_jobs(jobs)
  kept = [f.rule.id for f in jobs[300].checks]
  jobs[301].script, jobs[302].script = script.format("x.txt"), script.format("done.txt")
  engine.check_jobs(new := jobs[301:], others=(index := JobIndex(jobs)))
  asked = []
  monkeypatch.setattr(engine, "run_rules", lambda ctx, only=None, real=engine.run_rules: (asked.append(ctx.job.jid), real(ctx, only))[1])
  told = engine.compare_again(new, index)
  check("of 301 that write one of the files: the one that did not know", [j.jid for j in told] == asked == ["400"], asked)
  check("told, beside what was found before", said(jobs[300], "G05") == ["job 401 writes the same file: x.txt (in /w)"]
        and [f.rule.id for f in jobs[300].checks if f.rule.id != "G05"] == kept, [f.rule.id for f in jobs[300].checks])
  monkeypatch.setattr(engine, "muted_rules", lambda: {"G05"})
  check("a muted rule: nothing to do", engine.compare_again(new, index) == [])


def test_a_long_list(check):
  """(B11 and G18 compared each of the jobs with all: 20,000 jobs took minutes)"""
  jobs = [job(f"{n // 2000}_{n % 2000}", StdOut="s-%j.out") for n in range(20_000)] + [job(str(50_000 + n), JobName=str(n)) for n in range(3000)]
  t = time.process_time()
  engine.check_jobs(jobs)
  spent = time.process_time() - t
  check("23,000 jobs: seconds", spent < 15 and all(j.checks is not None for j in jobs), spent)


def test_the_abort_stops_it(check, monkeypatch):
  stop = threading.Event()
  jobs = [job(str(n)) for n in range(1000)]
  monkeypatch.setattr(engine, "run_rules", lambda ctx, only=None: (stop.set() if ctx.job.jid == "150" else None, [])[1])
  with pytest.raises(remote.Cancelled):
    remote.run_with(None, lambda: engine.check_jobs(jobs), stop)
  done = sum(j.checks is not None for j in jobs)
  check("stopped soon after the abort", 150 < done <= 200, done)


def test_a_script_that_came_meanwhile(check, monkeypatch):
  """The check began without the job's script, which came (and was checked) meanwhile: the newer findings stay"""
  j = job("1")
  def rules(ctx, only=None):
    j.script, j.checks = "#!/bin/bash\n", ["newer"]
    return []
  monkeypatch.setattr(engine, "run_rules", rules)
  engine.check_jobs([j])
  check("not overwritten", j.checks == ["newer"], j.checks)


def test_a_name_with_a_variable_is_no_fixed_one(check):
  def files(line):
    return sorted(fixed_outputs(job("1", script=f"#!/bin/bash\n{line}\n")))
  check("fixed names", files("./a > r.txt 2>>/x/e.log; ./b >c") == ["/w/c", "/w/r.txt", "/x/e.log"], files("./a > r.txt 2>>/x/e.log; ./b >c"))
  check("one before a } or the end of `…`", files("awk '{print $1 > \"res.txt\"}' in; x=`./a > l1`; y=`./b > l2`") == ['/w/"res.txt"', "/w/l1", "/w/l2"],
        files("awk '{print $1 > \"res.txt\"}' in; x=`./a > l1`; y=`./b > l2`"))
  check("no format of Python", files('python -c \'print(f"{name:>10} {v + 1:>8.3f} {w:_>9}")\'; { :>x; }') == ["/w/x"], files('python -c \'print(f"{name:>10} {v + 1:>8.3f} {w:_>9}")\'; { :>x; }'))
  check("one that goes on with a variable: another file for each job", not files("./a > out_$SLURM_ARRAY_TASK_ID.txt; ./b > run_${SLURM_JOB_ID}/x > t`date`"),
        files("./a > out_$SLURM_ARRAY_TASK_ID.txt; ./b > run_${SLURM_JOB_ID}/x > t`date`"))
