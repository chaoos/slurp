"""The progress of a job as its window shows it, for both frontends (the TUI: ui/screens/job.py; the web UI:
web/job_progress.py): which progress, its bar and its line with the estimates of when it is done, how old it is, the
help of its ?, what choosing its file says (a task of an array: the files of its other tasks guessed). Reading it is
cluster/jobs.py's."""

import os

from .cluster.jobs import eta_text, progress_for_job, progress_scan, rate_text

PROGRESS_EVERY = 10 # seconds between reads of the progress of a running job (in its window)


def progress_view(job, chosen):
  """What the Progress section shows (chosen: the file chosen for the job, None: its output): None when it is hidden,
  else {"bar": (total, current), or None without a progress (the bar runs on), "line": its text, "file": Progress
  file… shown, "stdout": Use stdout shown}"""
  # (a job that ended: where its progress file got to, else the bar of its end state)
  progress = job.progress if job.running or job.progress is not None else progress_for_job(job)
  if progress is None and not job.running and not chosen:
    return None
  view = {"file": not job.state.startswith("PENDING"), "stdout": bool(chosen)} # (Progress file…: running or ended)
  if progress is None:
    output = job.stdout_path() if job.rec.get("StdOut") else None # (a record without it: none)
    return {**view, "bar": None, "line": f"no n/N or M% line in the end of {chosen or output or 'the output file'}"
                                          + (" (yet)" if job.running else "")}
  return {**view, "bar": (max(progress.total, 1), progress.current), "line": progress_text(job, progress, chosen)}

def progress_text(job, progress, chosen):
  """The progress line: n/N (or M%) and its line, the estimates of when it is done while the job runs, where a job
  that ended got to, the file it is read from"""
  share = "" if progress.percent else f" ({progress.current / max(progress.total, 1):.0%})"
  lines = [f"{progress.text}{share}: {progress.line}"]
  est = progress.estimate
  if job.running and progress.current < progress.total:
    # (the current pace when it can be told, from the last updates; else the average since the start)
    if "recent" in est:
      rate, eta, count = est["recent"]
      lines.append(f"on current pace (last {count} updates): {rate_text(rate)}, done in {eta_text(eta)}")
    elif "overall" in est:
      rate, eta = est["overall"]
      lines.append(f"on same pace (since the start; too few updates for the current pace): {rate_text(rate)}, "
                   f"done in {eta_text(eta)}")
    if not ("overall" in est or "recent" in est):
      lines.append("no estimate yet")
    else:
      lines.append(f"(times: {est['source']})")
  if progress.path and not job.running and not job.state.startswith("PENDING"): # (where it got to: and how it ended)
    state = job.state.split()[0].rstrip("+") if job.state else "?"
    exit_code = job.rec.get("ExitCode") or ""
    lines.append(f"the job ended {state}" + (f" (exit code {exit_code})" if exit_code and exit_code != "0:0" else "")
                 + (" here" if progress.current < progress.total else ""))
  if progress.path:
    lines.append(f"from {progress.path}" + (" (chosen for this job)" if chosen else ""))
  return "\n".join(lines)

def progress_age_text(every, ago, reading):
  """When the progress of a running job was read (ago: seconds, None: not yet), how often, whether it is read now"""
  return f"updated every {every} s" + ("" if ago is None else f", last {ago:.0f} s ago") + (" · reading …" if reading else "")


# ---- its file chosen (Progress file…): for a task of an array, the files of the other tasks are guessed from its name
def preview_parts(path, tail):
  """What the progress of a file would be (the file chooser's preview of the file under the cursor; tail: its end) as
  [(text, style)]"""
  from .cluster.jobs import output_progress
  progress = output_progress(path, tail=tail)
  if progress is None:
    return [("no n/N or M% in its end: no progress from this file", "yellow")]
  return [("progress found: ", "green"), (f"{progress.current}/{progress.total}" if not progress.percent else f"{progress.current}%", "bold green"),
          (f"  ({len(progress.points)} lines with progress in its end" + (", with timestamps" if any(t for t, _, _ in progress.points) else "")
           + ")", "dim")]

def other_tasks(job, jobs):
  """The other tasks of a task's array among jobs (a job list): (all of them, those that run)"""
  array_id = job.jid.partition("_")[0]
  tasks = [j for j in jobs if j.jid.partition("_")[0] == array_id and j.jid != job.jid]
  return tasks, [j for j in tasks if j.running]

def no_pattern_text(path, task):
  """Why the files of the other tasks cannot be guessed from the file chosen for a task"""
  return (f"the name of {os.path.basename(path)} has neither the array index {task} nor the job id: the progress "
          "files of the other tasks cannot be guessed")

def guessed_text(array_id, found, running, tasks):
  """What was found of the files of the other tasks: found of the running ones, of so many tasks"""
  return (f"array {array_id}: progress files found for {found} of {running} other running tasks"
          + (f" ({tasks - running} not running)" if tasks > running else "") + "; the others are looked for again at every reload")


# ---- the help of its ?
# (how the file is chosen, where the settings are: the TUI's words; a frontend says its own)
CHOOSER = (" in a window with the\n  directory listing, which shows the end of the file under the cursor and whether it has "
           "progress in it")
OPTIONS = "**Options** (F3,\n*Progress*)"

def progress_help_markdown(every, chooser=CHOOSER, options=OPTIONS):
  """What the progress of a job is, why it helps, how to get it, and how its estimates are made (the ? next to
  Progress file… in the job window; every: the seconds between its reads there)"""
  scan = progress_scan()
  kib, lines, pace = scan["bytes"] // 1024, scan["lines"], scan["pace"]
  return f"""# Progress of a job

**What it is.** slurp reads how far a running job is from a file it writes: the latest line with a count like
`step 450/1000` (*n/N*), or, in a line without one, a percentage like `training 45.5% done` (*M%*, 0 to 100). The bar,
the line and the estimates of when it is done come from there; the job list has the same bar and **Done: current pace**.

**Why it is useful.** You see at a glance how far each job is and when it will be done, without opening its log: whether
it will finish within its time limit (or needs more), whether it is stuck (the count does not move), whether a restart
made it faster or slower. For a job that ended, the progress shows where it got to (a failed job at `873/1000`).

## What it needs

A file in which the job writes its progress as it goes, in one of these forms, a line per step:

```
step 450/1000            epoch 3/20, loss 0.41        [2026-11-17 14:03:12] 450/1000 done
45%|████▌     | 450/1000 [00:10<00:12]        training 45.5% done
```

- **Which file:** by default the job's output (its stdout, `--output`), the easiest place: print the progress there.
  **Progress file…** chooses another one for this job (a log of the program, a file per task){chooser}; **Use
  stdout** goes back.
  For a task of an array, slurp guesses the files of the other tasks from the name of the one chosen.
- **The latest line counts**, n/N before M% in the same line (tqdm writes both: its n/N is exact). A count above its
  total, or a percentage over 100, is no progress.
- **Only lines like the progress, with the same N.** The progress lines of a file look alike (`step 450/1000 loss
  0.41`, the numbers aside) and count to the same N; a line of another structure (`checkpoint 1/1 saved`, `copying
  3/7 files`) or another N (`step 1/50` among `step k/1000`) is not progress, even if it is the latest. slurp keeps the
  kind of a job's progress (structure and N) from read to read; a new kind counts only when it repeats after it (the
  program went on to another phase: then its pace starts anew). The current pace compares values of the same N only.
- **Write it when it happens.** Programs often buffer what they print into a file: the progress then comes in chunks,
  late. In Python `print(..., flush=True)` or `PYTHONUNBUFFERED=1`; in C `fflush(stdout)`; `srun --unbuffered`.
- **A time in the line helps** (`2026-11-17 14:03:12`, `2026-11-17T14:03:12`, or `14:03:12` for today): the pace
  is then measured from when the steps really happened, not from when slurp saw them.

## How much of the file is read

Only its end: the last {kib} KiB, and of these the last {lines} lines (a carriage return counts as a line end, as
progress bars write). A file is never read as a whole: a large log costs nothing more. The job window reads it every
{every} s while the job runs (the line below the bar says when). The job list reads the files of all running jobs at
each reload, in one command, which sends back only their lines with n/N or M%.

How much (the KiB, the lines, and the progress values of the current pace) is set in the {options}. More finds progress further back in a file that writes much else, and smooths the current pace over
more steps; but every running job's file is read that far at each reload and every {every} s in the job window: much
more makes the job list and the job window slow, over SSH most of all.

## The estimates of when it is done

- **On current pace** (shown when it can be told): the rate of the last {pace} different progress values, from the first
  of them to the latest: (latest n − first n) / (the time between them); done in (N − n) / that rate. The times are the
  timestamps in the lines when at least two of them have one (with the same N); else the times slurp saw a new n (at
  its reads, to the millisecond: every {every} s in the job window, at each reload in the job list; so a little late). It needs two values: right after the start, or with progress that rarely moves, it is
  not there yet.
- **On same pace** (only while the current pace cannot be told): the average rate since the job started:
  n / (the time of the latest value − the job's start); done in (N − n) / that rate. It counts the start-up (loading,
  compiling) as if it were steps, so it is often too pessimistic early and too optimistic when the job slows down.

Both assume the steps take the same time from now on. A job whose steps get slower (or faster) is done later (or
sooner) than they say.
"""
