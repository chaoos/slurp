"""The array window as data (slurp/arrayview.py), for both frontends: what an array is, its tasks by state, the rows of
its tasks and their order. A stand-in for the lab's array 9600 (tasks 1-30 running, 31-130 completed, 131-140 failed,
141-150 pending), as array_overview loads it."""
import re
from datetime import datetime, timedelta

from slurp import arrayview as av
from slurp.cluster.jobs import Job, JobProgress


def overview(now, n=150):
  tasks = {}
  for t in range(1, n + 1):
    state = "RUNNING" if t <= 30 else "COMPLETED" if t <= 130 else "FAILED" if t <= 140 else "PENDING"
    start = now - timedelta(hours=1, minutes=t)
    tasks[t] = {"state": state, "exit": ("1:0" if t % 2 else "2:0") if state == "FAILED" else "0:0",
                "reason": "Priority" if state == "PENDING" else "", "submit": (start - timedelta(minutes=5)).isoformat(),
                "start": start.isoformat(), "end": "Unknown" if state in ("RUNNING", "PENDING") else (start + timedelta(minutes=20)).isoformat(),
                "elapsed": "00:20:00", "nodes": "1", "node": "nid000001" if state != "PENDING" else ""}
  return {"tasks": tasks, "errors": []}


def text(value):
  return value if isinstance(value, str) else "".join(p[0] for p in value)


def test_by_state(check):
  groups = av.array_groups(overview(datetime.now())["tasks"])
  check("every state (ended ones by exit code, pending ones by reason), running first, the others after the TUI's order",
        [(g, len(ids)) for g, ids in groups] == [("RUNNING", 30), ("PENDING (Priority)", 10), ("COMPLETED (exit 0:0)", 100),
                                                ("FAILED (exit 1:0)", 5), ("FAILED (exit 2:0)", 5)], [(g, len(i)) for g, i in groups])
  check("…their ids in order", dict(groups)["FAILED (exit 2:0)"] == [132, 134, 136, 138, 140], dict(groups)["FAILED (exit 2:0)"])
  check("no tasks: no groups", av.array_groups({}) == [])


def test_information(check):
  now = datetime.now()
  rec = {"JobName": "9600-arr", "User": "me", "Account": "acct1", "Partition": "normal", "SubmitLine": "sbatch --array=1-150 arr.sh"}
  reason = {"reason": "allocation", "label": "Wrong resources asked for", "text": "array too small", "what": "the pending tasks"}
  rows = av.array_info("9600", rec, overview(now), reason, now=now)
  info = {text(label) if not isinstance(label, tuple) else label[0]: text(value) for label, value in rows}
  check("what it is: its name, why it was cancelled, whose, how it was submitted", info["Array"] == "9600  9600-arr"
        and info["Cancelled because"].startswith("Wrong resources asked for: array too small (the pending tasks)")
        and info["User / account"] == "me / acct1   partition normal" and info["Submitted with"] == "sbatch --array=1-150 arr.sh", info)
  counts = rows[[label for label, _ in rows].index("Tasks") + 1][1]
  check("its tasks, how many in which state (in their colours)", info["Tasks"] == "150: 1-150"
        and text(counts) == "100 completed, 30 running, 10 pending, 10 failed, cancelled or else"
        and [style for _, style in counts if style] == ["green", "green", "blue", "red"], counts)
  m = re.fullmatch(r"([0-9.]+)   over (\d+) tasks that ran, ([0-9.]+) of them by running tasks \(so far\)", info["Node hours (total)"])
  check("its node hours, with the running tasks' part", m and float(m[1]) > float(m[3]) > 0 and m[2] == "140", info["Node hours (total)"])
  check("queue waits and run times: min, avg, median, max", info["Queue wait (started)"].startswith("min 5 min · avg 5 min")
        and info["Queue wait (started)"].endswith("(140 tasks)") and "Run time (ended)" in info and "Run time (completed)" in info
        and "Running for (running)" in info and "Waiting so far (pending)" in info, info)
  check("the rest, roughly: by the median of the completed ones", info["Rest, roughly"] == "40 tasks × median / 30 at a time ≈ 26 min",
        info["Rest, roughly"])
  check("where it runs", info["Running on"] == "1 node: nid000001", info["Running on"])
  check("as of when it is drawn (the last row)", text(rows[-1][1]) == f"as of {now:%H:%M:%S}" and rows[-1][1][0][1] == "dim", rows[-1])
  first = [label for label, _ in av.array_info("9600", {}, None, asking=2.4)]
  check("before the first load: only what it is, and that Slurm is asked (for so many seconds)", first == ["Array", ""]
        and text(av.array_info("9600", {}, None, asking=2.4)[-1][1]) == "asking Slurm … 2 s", first)
  failed = av.array_info("9600", {}, {"tasks": {}, "errors": ["sacct -X -j: timed out"]}, failed=True)
  check("Slurm's errors (labelled red), a failed load", failed[1] == (("error", "red"), "sacct -X -j: timed out")
        and text(failed[-1][1]) == "loading failed (see the message); reload this view to try again", failed)
  started = (now - timedelta(minutes=10)).isoformat(timespec="seconds")
  early = {"errors": [], "tasks": {
    1: {"state": "RUNNING", "exit": "0:0", "reason": "", "submit": started, "start": started, "end": "Unknown", "elapsed": "00:10:00", "nodes": "1", "node": "nid1"},
    2: {"state": "PENDING", "exit": "", "reason": "Priority", "submit": started, "start": "", "end": "", "elapsed": "", "nodes": "1", "node": ""}}}
  rest = dict((label, value) for label, value in av.array_info("9700", {}, early) if not isinstance(label, tuple))["Rest, roughly"]
  check("none completed yet: no estimate (dim)", rest == [("no estimate until a task has completed", "dim")], rest)


def test_tasks(check):
  now = datetime.now()
  tasks = overview(now)["tasks"]
  cells = av.task_cells("9600", 17, tasks[17])
  check("a task's row: its id, state, exit code, submit, queue wait, start, run time, node", [cells[k] for k, _ in av.TASK_COLUMNS if k != "progress"]
        == ["9600_17", "RUNNING", "0:0", tasks[17]["submit"][5:16].replace("T", " "), "5 min", tasks[17]["start"][5:16].replace("T", " "), "",
            "00:20:00", "nid000001"], cells)
  pending = av.task_cells("9600", 145, tasks[145])
  check("a pending one: with its reason, its start an estimate (~), no queue wait or run time", pending["state"] == "PENDING (Priority)"
        and pending["start"].startswith("~") and pending["wait"] == "" and pending["elapsed"] == "", pending)
  job = Job(rec={"JobID": "9600_17", "State": "RUNNING"}, progress=JobProgress(37, 100, "37/100"))
  progress = {i: av.task_progress("9600", i, tasks[i], {"9600_17": job}) for i in (17, 18, 100, 132, 145)}
  check("its progress as the job list has it (a running task's n/N), else by its state", progress[17].current == 37
        and progress[18] is None and progress[100].current == progress[100].total and progress[132].current == 0 and progress[145] is None,
        progress)
  progress_of = lambda i, t: av.task_progress("9600", i, t, {"9600_17": job})
  order = lambda column, reverse: [i for i, _ in sorted(tasks.items(), key=av.task_sort_key(column, progress_of), reverse=reverse)]
  check("sorted by task, the other way round", order("task", False)[:3] == [1, 2, 3] and order("task", True)[:3] == [150, 149, 148])
  starts = [av.epoch(tasks[i]["start"]) for i in order("start", True)]
  check("by start time (by its value)", starts == sorted(starts, reverse=True))
  by_progress = order("progress", True)
  check("by progress: the completed ones first when descending (equal ones by task), then 37/100, the failed ones, those "
        "without one", by_progress[:2] == [130, 129] and by_progress[100] == 17 and by_progress[101:111] == list(range(140, 130, -1))
        and by_progress[-1] == 1, by_progress[95:115])
  check("a click on another header: times descending first, the rest ascending; on the same one: the other way",
        av.next_sort("start", "task", False) == ("start", True) and av.next_sort("state", "start", True) == ("state", False)
        and av.next_sort("task", "task", False) == ("task", True))
  check("the column sorted by marked in its header", av.header_label("start", "Start", "start", True) == "Start ▼"
        and av.header_label("task", "Task", "task", False) == "Task ▲" and av.header_label("task", "Task", "start", True) == "Task")
