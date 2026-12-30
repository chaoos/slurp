"""The job list as data, for both frontends (the TUI: ui/app.py and ui/screens/main.py; the web UI: web/joblist.py):
its columns and their order, the sort, which jobs are listed (the filter, hidden categories, only problems), the
texts of its cells and of its status line, the countdown to the next refresh and why a refresh waits. Texts come
with style names (Rich's: "green", "bold red", "dim", …), which each frontend draws its own way. No Textual, no
Rich: what both show is decided here once.

Where a text names a key of the TUI, the frontend passes its own words (HINTS: the TUI's; the web UI names its
controls)."""

import math
import time
from datetime import datetime

from .checks.engine import ERROR, SEVERITY_ICON, SEVERITY_STYLE, WARNING, counts as checks_counts
from .cluster.jobs import array_task_id, compress_array_ids, duration_text, fmt_time, is_time, job_id_key, pace_eta, progress_for_job, script_id

COLUMNS = [("jobid", "Job ID"), ("name", "Name"), ("category", "Category"), ("user", "User"), ("state", "State"), ("progress", "Progress"),
           ("eta_now", "Done: current pace"),
           ("nodes", "Nodes"), ("time", "Elapsed / Limit"),
           ("start", "Start"), ("end", "End"), ("checks", "Checks"), ("err", "Err"), ("cmd", "Command")]

SINCE_CHOICES = [("only queued", "off"), ("1 hour", "1h"), ("6 hours", "6h"), ("12 hours", "12h"), ("1 day", "1d"),
                 ("2 days", "2d"), ("1 week", "1w"), ("2 weeks", "2w"), ("1 month", "1mo"), ("custom …", "custom")]

SORT_KEYS = {
  "arrayid": lambda j: (int(t) if (t := array_task_id(j)) is not None else -1, job_id_key(j.jid)), # array index first
  "jobid": lambda j: job_id_key(j.jid),
  "name":  lambda j: j.rec["JobName"],
  "category": lambda j: (not j.category, j.category.casefold()), # (those in none last)
  "user":  lambda j: j.rec["User"].casefold(),
  "state": lambda j: j.state,
  "progress": lambda j: (p.current / p.total if (p := progress_for_job(j)) and p.total else 0),
  "eta_now": lambda j: pace_eta(j.progress, "current") or float("inf"),
  "nodes": lambda j: int(j.rec["NNodes"] or 0),
  "checks": lambda j: tuple(-v for v in checks_counts(j.checks).values()),
  "time":  lambda j: j.node_hours() / max(int(j.rec["NNodes"] or 1), 1),
  "start": lambda j: j.rec["Start"] if is_time(j.rec["Start"]) else "",
  "end":   lambda j: j.rec["End"] if is_time(j.rec["End"]) else "",
  "err":   lambda j: (j.err[0] == "file", j.err[1]),
  "cmd":   lambda j: j.command,
}

# Job ID cycles through four orders: job ID descending, ascending, array index ascending, descending
JOBID_ORDERS = [("jobid", True), ("jobid", False), ("arrayid", False), ("arrayid", True)]
DESCENDING_FIRST = ("jobid", "start", "end", "err") # (the other columns sort ascending at the first click)

STATE_STYLES = {"RUNNING": "green", "COMPLETED": "green", "COMPLETING": "green", "CONFIGURING": "green",
                "PENDING": "blue", "REQUEUED": "blue", "SUSPENDED": "yellow"}

STATE_CODES = {"RUNNING": "R", "PENDING": "PD", "COMPLETED": "CD", "COMPLETING": "CG", "CONFIGURING": "CF",
               "FAILED": "F", "CANCELLED": "CA", "TIMEOUT": "TO", "OUT_OF_MEMORY": "OOM", "NODE_FAIL": "NF",
               "BOOT_FAIL": "BF", "DEADLINE": "DL", "PREEMPTED": "PR", "SUSPENDED": "S", "REQUEUED": "RQ"}

MARK = ("● ", "bold magenta") # (in front of a marked row's id)

# what the TUI's texts say about its keys; the web UI gives its own (web/joblist.py)
HINTS = {"problems": "!: all", "marked": "c: categorize, M: none", "hidden": ": K, Show in the job list", "reload": " (r: reload)",
         "abort": " · a: abort"}


# ---- cells
def state_style(state):
  """The colour of a Slurm state (by its first word): green running or done, blue waiting, yellow suspended, red the rest"""
  return STATE_STYLES.get(state.split(" ")[0], "red")

def state_label(job):
  """The State cell: the state while queued (PENDING with its reason), else the state with the exit code"""
  rec = job.rec
  return (job.state if job.queued and job.state != "PENDING" else
          f"{job.state} ({job.reason})" if job.queued else f"{job.state} ({rec['ExitCode']})")

def job_has_problems(job):
  c = checks_counts(job.checks)
  return bool(c[ERROR] or c[WARNING])

def category_parts(path):
  """A job's category: the categories it is in dimmed, its own name plain ([] without one)"""
  if not path:
    return []
  up, _, leaf = path.rpartition("/")
  return [(up + "/", "dim"), (leaf, "")] if up else [(leaf, "")]

def checks_parts(findings):
  """✖1 ⚠2 in the colours of the severities ([] without errors and warnings)"""
  c = checks_counts(findings)
  parts = []
  for sev in (ERROR, WARNING):
    if c[sev]:
      if parts:
        parts.append((" ", ""))
      parts.append((f"{SEVERITY_ICON[sev]}{c[sev]}", SEVERITY_STYLE[sev]))
  return parts

def err_parts(err):
  """The Err cell: the size of an error file with output, (stdout) when merged into the output, ? when missing"""
  import humanize
  kind, size = err
  if kind == "file":
    return (f"! {humanize.naturalsize(size)}", "bold red") if size else ("", "")
  if kind == "merged":
    return ("(stdout)", "dim")
  if kind == "missing":
    return ("?", "yellow")
  return ("", "")

def mixed_state_parts(tasks):
  """How many tasks are in which state, with Slurm's short codes in the colours of the states: 30R 10PD 100CD 5F
  (running, pending, completed first, then the others)"""
  counts = {}
  for j in tasks:
    state = j.state.split()[0].rstrip("+") if j.state else "?"
    counts[state] = counts.get(state, 0) + 1
  order = ["RUNNING", "PENDING", "COMPLETED"]
  parts = []
  for state in sorted(counts, key=lambda s: (order.index(s) if s in order else len(order), s)):
    if parts:
      parts.append((" ", ""))
    style = {"RUNNING": "bold green", "COMPLETED": "green", "PENDING": "blue", "CANCELLED": "yellow"}.get(state)
    parts.append((f"{counts[state]}{STATE_CODES.get(state, state[:3])}", style or STATE_STYLES.get(state, "red")))
  return parts

def eta_parts(job, now=None):
  """Done: current pace: when a running job with progress gets to its end at the recent rate ("overdue" yellow when
  past, "-" without an estimate yet; "" when it is not going)"""
  now = time.time() if now is None else now
  going = job.running and job.progress and job.progress.current < job.progress.total
  eta = pace_eta(job.progress, "current") if going else None
  return (duration_text(eta - now) if eta and eta > now else "overdue" if eta else "-" if going else "",
          "" if not eta or eta > now else "yellow")

def array_ids(key, tasks):
  """The task ids of an array row: 1-150, 9,17,25,33 (cut to first…last when longer than 15 characters)"""
  indices = sorted(int(t) for j in tasks if (t := array_task_id(j)) is not None)
  ids = compress_array_ids(indices)
  if len(ids) > 15: # interleaved states give long lists (1,3,5,...): they would make the column very wide
    ids = f"{indices[0]}…{indices[-1]}"
  return ids

def array_progress(tasks):
  """An array row's progress: (done, total) summed over the tasks that have one, None if none has"""
  progress = [p for j in tasks if (p := progress_for_job(j))]
  return (sum(p.current for p in progress), sum(p.total for p in progress)) if progress else None

def array_cells(tasks):
  """The cells of an array row that are not texts of the job list's own (data): category, users, starts, ends, errors"""
  starts = [j.rec["Start"] for j in tasks if is_time(j.rec["Start"])]
  ends = [j.rec["End"] for j in tasks if is_time(j.rec["End"])]
  cats = {j.category for j in tasks}
  users = {j.rec["User"] for j in tasks}
  return {"category": category_parts(next(iter(cats))) if len(cats) == 1 else [(f"{len(cats)} categories", "dim")],
          "user": tasks[0].rec["User"] if len(users) == 1 else f"{len(users)} users",
          "nodes": str(sum(int(j.rec["NNodes"] or 0) for j in tasks)),
          "start": fmt_time(min(starts)) if starts else "", "end": fmt_time(max(ends)) if ends else "",
          "errors": sum(j.err[0] == "file" and j.err[1] > 0 for j in tasks)}

def start_text(job):
  start = fmt_time(job.rec["Start"])
  return ("~" + start) if start and job.state == "PENDING" else start


# ---- columns and order
def visible_columns(jobs, store, scope):
  """The columns shown: User only for others' jobs, Progress and Done only when some job has progress (or is still
  being read), Category only when the tab has categories -> [(key, header)]"""
  show_progress = any(progress_for_job(job) is not None or job.running and not job.annotated for job in jobs)
  with_categories = bool(store and (store.paths or store.jobs))
  return [(key, label) for key, label in COLUMNS
          if (key != "user" or scope != "me") and (key not in ("progress", "eta_now") or show_progress)
          and (key != "category" or with_categories)]

def sort_for(keys, sort_column, sort_reverse):
  """The sort, back to Job ID descending when its column is not shown (any more)"""
  base = "jobid" if sort_column == "arrayid" else sort_column
  return (sort_column, sort_reverse) if base in keys else ("jobid", True)

def next_sort(column, sort_column, sort_reverse):
  """A click on a column's header: the other direction, or that column (Job ID: its four orders)"""
  if column == "jobid":
    current = (sort_column, sort_reverse)
    return JOBID_ORDERS[(JOBID_ORDERS.index(current) + 1) % 4] if current in JOBID_ORDERS else JOBID_ORDERS[0]
  if column == sort_column:
    return column, not sort_reverse
  return column, column in DESCENDING_FIRST

def header_label(key, label, sort_column, sort_reverse):
  """A column's header with the marks of the sort: ▼ descending, ▲ ascending; △ ▽ array: by the array index"""
  if key == sort_column:
    return label + (" ▼" if sort_reverse else " ▲")
  if key == "jobid" and sort_column == "arrayid":
    return label + (" ▽ array" if sort_reverse else " △ array")
  return label


# ---- which jobs are listed
def script_id_of(key):
  """The job or array whose batch script a row shows (its key: a job id, "group|<array>")"""
  return script_id(key.removeprefix("group|"))

def assign_categories(cluster):
  """Each job's category, from the tab's store (where it is read: one loop)"""
  store = cluster.categories
  for job in list(cluster.jobs.values()):
    job.category = store.category_of(job.jid) if store else ""

def select_jobs(all_jobs, store, text, problems_only):
  """The jobs listed: those that match the filter (any text; cat:a/b a category, cat:- in none), without those of
  hidden categories (unless cat: asks for one), only those with problems -> (listed, hidden)"""
  from .cluster.categories import within
  pattern = text.casefold()
  only = text.strip()[4:].strip().strip("/") if pattern.startswith("cat:") else None # (cat:a/b: that category)
  hidden = [job for job in all_jobs if store and job.category and store.hidden_by(job.category)] if only is None else []
  hidden_ids = {job.jid for job in hidden}
  listed = [job for job in all_jobs if job.jid not in hidden_ids and (not problems_only or job_has_problems(job)) and (
    (not job.category if only == "-" else within(job.category, only) and (job.category or not only)) if only is not None else
    not pattern or pattern in " ".join(str(value or "") for value in (
    job.jid, job.rec.get("JobName"), job.state, job.rec.get("User"), job.rec.get("Account"),
    job.rec.get("Partition"), job.rec.get("NodeList"), job.rec.get("WorkDir"), job.command,
    job.rec.get("SubmitLine"), job.rec.get("ExitCode"), job.category,
  )).casefold())]
  return listed, hidden

def known_marks(marked, all_jobs):
  """The marks of jobs still listed (job ids, "group|<array>"): those of jobs gone are dropped"""
  return marked & ({job.jid for job in all_jobs} | {"group|" + job.jid.partition("_")[0] for job in all_jobs})


# ---- the status line
def summary(cluster, all_jobs, listed, hidden, text, problems_only, marked, hints=HINTS):
  """The status line of the job list"""
  if cluster.no_slurm:
    return f"no Slurm on {cluster.destination or 'the machine slurp runs on'}"
  if not cluster.loaded:
    return ("no jobs loaded yet" if not cluster.destination or (cluster.connection and cluster.connection.ready)
            else hints.get("connect", "press Connect to load the jobs"))
  queued = [j for j in all_jobs if j.queued]
  running = sum(j.running for j in queued)
  finished = [j for j in all_jobs if not j.queued]
  errors = sum(j.err[0] == "file" and j.err[1] > 0 for j in all_jobs)
  status = f"{len(queued)} queued ({running} running, {len(queued)-running} pending)"
  if cluster.since:
    status += f" · {len(finished)} finished since {cluster.since:%m-%d %H:%M}, {sum(j.node_hours() for j in finished):.1f} node hours"
  if text.casefold():
    status += f" · {len(listed)} of {len(all_jobs)} jobs match '{text}'"
  if hidden:
    store = cluster.categories
    tops = sorted({store.hidden_by(job.category) for job in hidden})
    status += (f" · {len(hidden)} hidden job{'s' if len(hidden) != 1 else ''} (in {', '.join(tops[:3])}{' …' if len(tops) > 3 else ''}"
               f"{hints['hidden']})")
  if problems_only:
    status += f" · only the {len(listed)} jobs with problems ({hints['problems']})"
  if errors:
    status += f" · {errors} with output in their error file"
  if marked:
    status += f" · {len(marked)} marked ({hints['marked']})"
  return status + f" · updated {cluster.updated:%H:%M:%S}"

def offline(cluster):
  """An SSH tab whose cluster cannot be reached now (not logged in, lost, closed)"""
  return bool(cluster.destination) and (cluster.connection is None or not cluster.connection.ready)

def stale_text(cluster, hints=HINTS):
  """The list may be outdated: kept from an earlier load, or the cluster cannot be reached (None: it is current)"""
  if not cluster.loaded or cluster.updated is None:
    return None
  when = f"{cluster.updated:%m-%d %H:%M}" if cluster.updated.date() != datetime.now().date() else f"{cluster.updated:%H:%M}"
  c = cluster.connection
  if offline(cluster):
    why = ("the cluster has not answered yet" if c is not None and c.state in ("new", "connecting") else
           "not logged in" if c is None or c.state in ("new", "closed") else "the cluster cannot be reached")
    return f"⚠ the list from {when} ({why}): it may be outdated · "
  if cluster.from_cache:
    return f"⚠ the list kept from {when}" + (": loading the current one · " if cluster.loader is not None else
                                             f": it may be outdated, the current one did not load{hints['reload']} · ")
  return None

def load_text(cluster, spinner="", hints=HINTS):
  """While the list loads: what, for how long, whether it waits for the connection ("" when no load runs)"""
  if cluster.loader is None:
    return ""
  waiting = " (waiting for the connection)" if cluster.connection and not cluster.connection.ready else ""
  what = "reading the files of the jobs" if cluster.listed else "loading jobs"
  return f"{spinner + ' ' if spinner else ''}{what} {time.monotonic() - cluster.load_started:.0f} s{waiting}{hints['abort']}"


# ---- the automatic refresh (one setting for every view: the config's)
def refresh_seconds():
  """Seconds between the automatic refreshes: "refresh_seconds" of the config (60; at least 10);
  SLURP_REFRESH_SECONDS overrides it (the tests: nothing refreshes in the middle of a scenario)"""
  import os
  from .config import load_config
  try:
    return max(10, int(os.environ.get("SLURP_REFRESH_SECONDS") or load_config().get("refresh_seconds") or 60))
  except (TypeError, ValueError):
    return 60

def auto_refresh():
  from .config import load_config
  return load_config().get("auto_refresh", True) is not False

def refresh_waits(cluster):
  """Why the refresh that is due does not start (the countdown says it instead of 0:00): "loading" (a load runs),
  "connecting" (the tab is not connected yet), "not loaded" (the first load has not ended); None: it can start"""
  if cluster is None:
    return "no tab"
  if cluster.loader is not None:
    return "loading"
  if cluster.destination and not (cluster.connection and cluster.connection.ready):
    return "connecting"
  if not cluster.loaded:
    return "not loaded"
  return None

def countdown(on, every, last, now, waits):
  """The label of the countdown to the next refresh: ⟳ off, ⟳ <why it waits>, ⟳ 0:42"""
  left = math.ceil(last + every - now) if last else every
  return "⟳ off" if not on else f"⟳ {waits}" if waits else f"⟳ {max(left, 0) // 60}:{max(left, 0) % 60:02d}"
