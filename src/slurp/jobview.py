"""The job window as data, for both frontends (the TUI: ui/screens/job.py; the web UI: web/jobview.py): the rows of
its details, the node hours, the memory texts. Texts with style names (Rich's); a link as (text, "link", target):
"array" (the array's window), "category" (the categories at the job's), "job:<id>", "guides:<heading>"."""

import humanize

from .cancel import reason_parts
from .cluster import slurm as sl
from .cluster.details import peak_job_memory
from .cluster.jobs import FAILED_JOB_STATES, array_task_id, is_time
from .joblist import state_style


def node_hours_parts(job):
  """The node hours a job used (nodes × elapsed time): bold, with how they come about; for a running job so far and
  at most at the time limit, for a pending one what it may take"""
  rec = job.rec
  try:
    nodes = int(rec["NNodes"] or 0)
  except ValueError:
    nodes = 0
  try:
    limit = sl.hours(rec["Timelimit"]) if rec["Timelimit"] and rec["Timelimit"][0].isdigit() else None
  except ValueError:
    limit = None
  if job.state == "PENDING":
    parts = [("none yet", "bold")]
    if nodes and limit:
      parts.append((f"   at most {nodes * limit:.2f} ({nodes} node{'s' if nodes != 1 else ''} × {limit:.2f} h limit)", "dim"))
    return parts
  used = job.node_hours()
  parts = [(f"{used:.2f}", "bold"), (f"   {nodes} node{'s' if nodes != 1 else ''} × {used / nodes if nodes else 0:.2f} h", "dim")]
  if job.running:
    parts.append(("   so far", "yellow"))
    if nodes and limit:
      parts.append((f", at most {nodes * limit:.2f} at the time limit", "dim"))
  return parts

def memory_text(value, fmt="%.1f"):
  """Bytes in binary units (KiB, MiB, GiB), as free -h and nvidia-smi show them (not the decimal kB, MB, GB)"""
  return humanize.naturalsize(value, binary=True, format=fmt)

CPU_SOURCES = {"cgroup": "the job's cgroup: what Slurm counts against --mem",
               "PSS": "the job's processes, PSS: shared memory counted once",
               "RSS": "the job's processes, RSS: shared memory counted in every process",
               "sstat estimate": "sstat's estimate"}

def cpu_memory_text(result):
  """The CPU memory of a query: the job's (and what it is), its processes, the nodes as free shows them"""
  cpu = result["cpu_bytes"]
  if cpu is None:
    return "unavailable"
  lines = [f"{memory_text(cpu)} ({CPU_SOURCES.get(result['cpu_source'], result['cpu_source'])}"
           + (f"; {memory_text(result['cpu_cache'])} of it page cache" if result.get("cpu_cache") else "")
           + (", partial" if result["cpu_partial"] else "") + ")"]
  procs = [f"{memory_text(result[k])} {name}" for k, name in (("cpu_pss", "PSS"), ("cpu_rss", "RSS"))
           if result.get(k) is not None and result["cpu_source"] != name]
  if procs:
    lines.append("the processes: " + ", ".join(procs))
  for node, total, available, free, cache in (result.get("nodes") or [])[:8]:
    lines.append(f"{node} (as free): used {memory_text(total - available)} of {memory_text(total)}, "
                 f"available {memory_text(available)}, buff/cache {memory_text(cache)}")
  return "\n".join(lines)

def gpu_memory_text(result):
  """The GPU memory of a query: all GPUs of the job's nodes (used of total, the numbers of nvidia-smi's table), the
  job's processes' where known, every GPU's"""
  gpu, gpus = result["gpu_bytes"], result.get("gpus") or []
  lines = []
  if gpus:
    used, total = sum(g[3] for g in gpus), sum(g[4] for g in gpus)
    lines.append(f"{memory_text(used)} of {memory_text(total)} used ({used / max(total, 1):.0%}, all GPUs of the nodes, as nvidia-smi)")
  elif gpu is None:
    errors = result["gpu_errors"]
    lines.append(f"unavailable ({errors[0]})" if errors else "unavailable")
  if gpu:
    how = ("the GPUs of the job: the driver does not report its processes" if result.get("gpu_how") == "its GPUs"
           else "processes of the job")
    lines.append(f"{memory_text(gpu)} ({how}" + (", partial" if result["gpu_partial"] else "") + ")")
  if gpus:
    lines += [f"  {node} GPU {idx} {name}: {memory_text(u)} / {memory_text(t)}" for node, idx, name, u, t in gpus[:16]]
  return "\n".join(lines) or "none"

def state_parts(job):
  """The State of the details: the state in its colour, then the pending reason (dim) or the exit code"""
  rec = job.rec
  parts = [(job.state, state_style(job.state))]
  if job.reason and job.reason not in ("None", ""):
    parts.append((f"  ({job.reason})", "dim"))
  elif not job.queued and rec["ExitCode"]:
    parts.append((f"  exit code {rec['ExitCode']}", ""))
  return parts

def details_rows(job, category="", cancelled=None):
  """The rows of the job's details: [(key, value)], the value a text or parts (its category and cancel reason: from
  the tab's categories, which the caller reads)"""
  rec = job.rec
  def link(text, target, tip):
    return [(text, "link", target), (f"  {tip}", "dim")]
  rows = [
    ("Job", f"{job.jid}  {rec['JobName']}"),
    *([("Array", link(f"{job.jid.partition('_')[0]}  (task {array_task_id(job)})", "array", "→ a click: the array"))]
      if array_task_id(job) is not None else []),
    *([("Category", link(category, "category", "→ a click: the category"))] if category else []),
    *([("Cancelled because", reason_parts(cancelled))] if cancelled else []),
    ("State", state_parts(job)),
    ("User / account", f"{rec['User']} / {rec['Account']}   partition {rec['Partition']}"),
    ("Nodes", f"{rec['NNodes']}  {rec['NodeList'] if rec['NodeList'] not in ('None assigned', '') else ''}"),
    ("Tasks", str(rec["NTasks"] or max((int(s["NTasks"] or 0) for s in job.steps), default=0) or "-")),
    ("Submit", rec["Submit"].replace("T", " ")),
    ("Start", ("~ " if job.state == "PENDING" else "") + rec["Start"].replace("T", " ") if is_time(rec["Start"]) else "-"),
    ("End", rec["End"].replace("T", " ") if is_time(rec["End"]) else "-"),
    ("Elapsed / limit", f"{rec['Elapsed']} / {rec['Timelimit']}"),
    ("Node hours (total)", node_hours_parts(job)),
    ("WorkDir", rec["WorkDir"]),
    ("Submitted with", rec["SubmitLine"]),
    ("Command", job.command),
  ]
  state_name = job.state.split()[0].rstrip("+") if job.state else ""
  if not job.queued and state_name in (FAILED_JOB_STATES | {"COMPLETED"}):
    peak_cpu, peak_gpu = peak_job_memory(job)
    rows.append(("Peak CPU memory (Slurm DB)", memory_text(peak_cpu) if peak_cpu else "not reported"))
    if peak_gpu:
      rows.append(("Peak GPU memory (Slurm DB)", memory_text(peak_gpu)))
  return rows


# ---- Steps
STEP_COLUMNS = [("step", "Step"), ("name", "Name"), ("state", "State"), ("exit", "Exit"), ("elapsed", "Elapsed"),
                ("tasks", "Tasks"), ("nodes", "Nodes"), ("maxrss", "MaxRSS"), ("total", "~Total RSS"), ("cmd", "Command")]

def step_rows(job, sstat):
  """The job's steps (sacct's, with sstat's live values while it runs): one dict per step, its cells by STEP_COLUMNS,
  cancel: whether it can be cancelled on its own; without steps one row saying so"""
  from .cancel import step_cancellable
  rows = []
  for s in job.steps:
    step = s["JobID"].partition(".")[2]
    live = sstat.get(step, {})
    maxrss = sl.sacct_bytes(live.get("MaxRSS") or s["MaxRSS"])
    ntasks = int(s["NTasks"] or 0)
    total = sl.sacct_bytes(live.get("AveRSS") or s["AveRSS"]) * ntasks
    rows.append({"key": s["JobID"], "step": step, "name": s["JobName"], "state": s["State"], "exit": s["ExitCode"],
                 "elapsed": s["Elapsed"], "tasks": s["NTasks"], "nodes": s["NNodes"],
                 "maxrss": memory_text(maxrss) if maxrss else "", "total": memory_text(total) if total else "", "cmd": s["SubmitLine"],
                 "cancel": step_cancellable(job, s)})
  if not job.steps:
    rows.append({"key": "", "step": "", "name": "no steps", "cancel": False, **{k: "" for k, _ in STEP_COLUMNS[2:]}})
  return rows

def step_text(step):
  """A step's fields, one per line (those with a value)"""
  width = max(map(len, step))
  return "\n".join(f"{k:<{width}}  {v}" for k, v in step.items() if v) + "\n"


# ---- Files
def file_entry(e, job):
  """An entry of the job's files (cluster/details.py's Entry), as both windows list it: its kind of icon, the kind,
  the label (dim when it cannot be opened), the note, the ! of an error file with output; whether it can be opened"""
  import os
  from .resources import icons
  icon = ("folder" if e.kind in ("workdir", "output dir") else "script" if e.kind == "script" else "core" if e.kind == "core"
          else icons.file_kind(os.path.basename(e.path)) if e.path else "file")
  openable = bool((e.path and e.exists) or e.text is not None or e.kind == "sacct")
  return {"icon": icon, "kind": e.kind, "label": e.label, "note": e.note, "openable": openable,
          "error": bool(e.kind == "stderr" and e.path and job.err[0] == "file" and job.err[1])}
