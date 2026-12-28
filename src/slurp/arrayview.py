"""The array window as data, for both frontends (the TUI: ui/screens/array.py; the web UI: web/arrayview.py): what an
array is (the rows of its information: its tasks, node hours, queue waits and run times, why it was cancelled), its
tasks by state, and the rows of its tasks with their order. Texts with style names (Rich's: "green", "bold", "dim",
…), which each frontend draws its own way; the tasks as array_overview (cluster/jobs.py) loads them."""

from datetime import datetime

from .cancel import reason_parts
from .cluster import slurm as sl
from .cluster.jobs import Job, compress_array_ids, duration_text, fmt_time, is_time, progress_for_job, task_group

RUNNING = ("RUNNING", "COMPLETING", "CONFIGURING")
GROUP_ORDER = ("RUNNING", "COMPLETING", "CONFIGURING", "PENDING", "SUSPENDED", "REQUEUED", "COMPLETED")

def epoch(value):
  try:
    return datetime.fromisoformat(value).timestamp() if is_time(value) else None
  except ValueError:
    return None

def stats_text(values):
  """min · avg · max (and median) of durations in seconds"""
  values = sorted(values)
  avg = sum(values) / len(values)
  return (f"min {duration_text(values[0])} · avg {duration_text(avg)} · median {duration_text(values[len(values) // 2])} · "
          f"max {duration_text(values[-1])}  ({len(values)} task{'s' if len(values) != 1 else ''})")

def seconds(elapsed):
  """Slurm elapsed time ([d-]hh:mm:ss) in seconds, None if it is not one"""
  try:
    return sl.hours(elapsed) * 3600 if elapsed else None
  except ValueError:
    return None

def group_rank(group):
  state = group.split()[0]
  return (GROUP_ORDER.index(state) if state in GROUP_ORDER else len(GROUP_ORDER), group)

def node_hours(tasks):
  """The node hours all tasks of an array used together (nodes × elapsed time of each): (total, those of the running
  tasks so far, the tasks counted)"""
  total, running, counted = 0.0, 0.0, 0
  for t in tasks.values():
    s = seconds(t.get("elapsed"))
    try:
      nodes = int(t.get("nodes") or 0)
    except ValueError:
      nodes = 0
    if not s or not nodes or t["state"] == "PENDING": # (a requeued task may still show its last run)
      continue
    counted += 1
    total += nodes * s / 3600
    if t["state"] in RUNNING:
      running += nodes * s / 3600
  return total, running, counted

def node_hours_parts(tasks):
  """The node hours, bold, with the part of the running tasks (so far) and the tasks counted"""
  total, running, counted = node_hours(tasks)
  parts = [(f"{total:.2f}", "bold"), (f"   over {counted} task{'s' if counted != 1 else ''} that ran", "dim")]
  if running:
    parts.append((f", {running:.2f} of them by running tasks (so far)", "yellow"))
  return parts

def array_info(array_id, rec, overview, cancelled=None, asking=None, failed=False, now=None):
  """The rows of the array's information: [(label, value)], the value a text or parts; the label of an error of
  Slurm's is ("error", "red"). rec: the record of a task of the array from the job list ({}: none); cancelled: the
  reason kept for the array; the last row says whether Slurm is being asked (asking: for so many seconds), the load
  failed, or as of when it is drawn (now)."""
  now = now or datetime.now()
  rows = [("Array", [(f"{array_id}  {rec.get('JobName', '')}", "bold")])]
  if cancelled:
    rows.append(("Cancelled because", reason_parts(cancelled)))
  if rec:
    rows.append(("User / account", f"{rec.get('User', '')} / {rec.get('Account', '')}   partition {rec.get('Partition', '')}"))
    rows.append(("Submitted with", rec.get("SubmitLine", "")))
  tasks = (overview or {}).get("tasks", {})
  if tasks:
    count = lambda states: sum(t["state"] in states for t in tasks.values())
    rows.append(("Tasks", f"{len(tasks)}: {compress_array_ids(tasks)}"))
    rows.append(("", [(f"{count(('COMPLETED',))} completed", "green"), (", ", ""), (f"{count(RUNNING)} running", "green"), (", ", ""),
                      (f"{count(('PENDING',))} pending", "blue"), (", ", ""),
                      (f"{len(tasks) - count(('COMPLETED', *RUNNING, 'PENDING'))} failed, cancelled or else", "red")]))
    rows.append(("Node hours (total)", node_hours_parts(tasks)))
    starts = [t["start"] for t in tasks.values() if is_time(t["start"])]
    ends = [t["end"] for t in tasks.values() if is_time(t["end"])]
    if starts:
      rows.append(("First start / last end", f"{fmt_time(min(starts))} / {fmt_time(max(ends)) if ends else '-'}"))
    stamp = now.timestamp()
    waits = [s - q for t in tasks.values() if t["state"] != "PENDING" and (s := epoch(t.get("start")))
             and (q := epoch(t.get("submit"))) and s <= stamp] # (the start of a pending task is only an estimate)
    if waits:
      rows.append(("Queue wait (started)", stats_text(waits)))
    pending = [stamp - q for t in tasks.values() if t["state"] == "PENDING" and (q := epoch(t.get("submit")))]
    if pending:
      rows.append(("Waiting so far (pending)", stats_text(pending)))
    ended = [s for t in tasks.values() if is_time(t.get("end")) and (s := seconds(t.get("elapsed"))) is not None]
    if ended:
      rows.append(("Run time (ended)", stats_text(ended)))
    done = sorted(s for t in tasks.values() if t["state"] == "COMPLETED" and (s := seconds(t.get("elapsed"))) is not None)
    if done:
      rows.append(("Run time (completed)", stats_text(done)))
    running_for = [stamp - s for t in tasks.values() if t["state"] == "RUNNING" and (s := epoch(t.get("start")))]
    if running_for:
      rows.append(("Running for (running)", stats_text(running_for)))
      left, running = count(("PENDING", *RUNNING)), count(RUNNING)
      if left and running and done:
        rows.append(("Rest, roughly", f"{left} tasks × median / {running} at a time ≈ "
                     f"{duration_text(left * done[len(done) // 2] / running)}"))
      elif left and running:
        rows.append(("Rest, roughly", [("no estimate until a task has completed", "dim")]))
    nodes = {t["node"] for t in tasks.values() if t["state"] == "RUNNING" and t.get("node")}
    if nodes:
      rows.append(("Running on", f"{len(nodes)} node{'s' if len(nodes) != 1 else ''}: " + ", ".join(sorted(nodes)[:8])
                   + (" …" if len(nodes) > 8 else "")))
  for err in (overview or {}).get("errors", []):
    rows.append((("error", "red"), err))
  if asking is not None:
    rows.append(("", [(f"asking Slurm … {asking:.0f} s", "yellow")]))
  elif failed:
    rows.append(("", [("loading failed (see the message); reload this view to try again", "red")]))
  elif overview:
    rows.append(("", [(f"as of {now:%H:%M:%S}", "dim")]))
  return rows

def array_groups(tasks):
  """The tasks by state, ended ones also by exit code, pending ones by reason (task_group): [(group, ids)], running
  first, the ids in their order"""
  groups = {}
  for index, task in sorted(tasks.items()):
    groups.setdefault(task_group(task), []).append(index)
  return [(group, groups[group]) for group in sorted(groups, key=group_rank)]


# ---- the tasks as a table
TASK_COLUMNS = [("task", "Task"), ("state", "State"), ("progress", "Progress"), ("exit", "Exit"), ("submit", "Submit"), ("wait", "Queue wait"),
                ("start", "Start"), ("end", "End"), ("elapsed", "Run time"), ("node", "Node")]
DESCENDING_FIRST = ("submit", "wait", "start", "end", "elapsed") # (the other columns sort ascending at the first click)

def task_state(task):
  """The state of a task, a pending one with its reason"""
  return task["state"] + (f" ({task['reason']})" if task.get("reason") and task["reason"] != "None" else "")

def task_cells(array_id, index, task):
  """The texts of a task's row (its progress: task_progress)"""
  start, submit = epoch(task.get("start")), epoch(task.get("submit"))
  ran = is_time(task.get("start", "")) and task["state"] != "PENDING"
  return {"task": f"{array_id}_{index}", "state": task_state(task), "exit": task.get("exit", ""), "submit": fmt_time(task.get("submit", "")),
          "wait": duration_text(start - submit) if start and submit and task["state"] != "PENDING" else "",
          "start": ("~" if task["state"] == "PENDING" else "") + fmt_time(task.get("start", "")), # (a pending one's: an estimate)
          "end": fmt_time(task.get("end", "")), "elapsed": task.get("elapsed", "") if ran else "", "node": task.get("node", "")}

def task_progress(array_id, index, task, jobs):
  """The progress of a task, as in the job list: from its job there if it is listed (a running task: its n/N line),
  else from its state (completed: full, failed: empty); None: none"""
  job = jobs.get(f"{array_id}_{index}")
  return progress_for_job(job if job is not None else Job(dict(State=task["state"])))

def task_sort_key(column, progress_of):
  """(index, task) -> what the tasks are sorted by: times and durations by their value, not their text; equal values
  by task. progress_of(index, task): its progress (task_progress), None if none."""
  def wait(t):
    start, submit = epoch(t.get("start")), epoch(t.get("submit"))
    return start - submit if start and submit and t["state"] != "PENDING" else -1
  def progress(i, t):
    p = progress_of(i, t)
    return p.current / max(p.total, 1) if p else -1
  keys = {
    "task": lambda i, t: i,
    "state": lambda i, t: (t["state"], t.get("reason") or ""),
    "progress": progress,
    "exit": lambda i, t: t.get("exit") or "",
    "submit": lambda i, t: epoch(t.get("submit")) or 0,
    "wait": lambda i, t: wait(t),
    "start": lambda i, t: epoch(t.get("start")) or 0,
    "end": lambda i, t: epoch(t.get("end")) or 0,
    "elapsed": lambda i, t: seconds(t.get("elapsed")) or -1 if is_time(t.get("start", "")) and t["state"] != "PENDING" else -1,
    "node": lambda i, t: t.get("node") or "",
  }
  key = keys.get(column, keys["task"])
  return lambda item: (key(*item), item[0])

def next_sort(column, sort_column, sort_reverse):
  """A click on a column's header: the other direction, or that column (times descending first)"""
  if column == sort_column:
    return column, not sort_reverse
  return column, column in DESCENDING_FIRST

def header_label(key, label, sort_column, sort_reverse):
  """A column's header, the one sorted by marked: ▲ ascending, ▼ descending"""
  return label + ((" ▼" if sort_reverse else " ▲") if key == sort_column else "")
