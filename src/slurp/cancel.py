"""Cancelling a job or an array, as data for both frontends (the TUI: ui/screens/cancel.py; the web UI: web/cancel.py):
the usual reasons the dialog offers (kept with the job: cluster/categories.py, on the cluster), the jobs that look
like one (the one it duplicates, depends on, …), and how a kept reason reads. Texts with style names; a link as
(text, "link", target): "job:<id>" (that job's window), "guides:<heading>" (the guides there)."""

from datetime import datetime

DEPENDENCY_GUIDE = "arrays-and-dependencies" # (the heading of the guides on dependencies)

# (key, label, hint shown when it is chosen, wants: "job" a related job, "text" your own words)
REASONS = [
  ("duplicate", "Submitted twice by mistake", "Which job is the one that stays? slurp proposes those that look the same "
   "(name, directory, command).", "job"),
  ("hung", "The program hangs (no progress, no output)", "Next time: srun --time or a timeout in the script stops a hung "
   "step; the job window's runtime diagnostics show whether it still computes.", ""),
  ("allocation", "Wrong resources asked for (nodes, tasks, memory, time, GPUs, array range)", "Before submitting: "
   "Check in the script view finds many of these, sbatch --test-only says what Slurm would give.", ""),
  ("account", "Wrong account or partition", "The job list's Accounts shows yours; #SBATCH --account and --partition "
   "in the script (or the submit line) choose them.", ""),
  ("dependency", "A job it depends on failed or did not finish", "Slurm can do this for you: sbatch "
   "--dependency=afterok:<job id> starts it only when the other one succeeded, --kill-on-invalid-dep=yes cancels it "
   "when that one failed.", "job"),
  ("input", "Wrong input, parameters or configuration", "", ""),
  ("bug", "A bug in the script or the program", "", ""),
  ("superseded", "Replaced by a newer job (or version of the code)", "Which job replaces it?", "job"),
  ("slow", "Runs much slower than expected", "The job window's Placement and runtime diagnostics show where the time "
   "goes (idle CPUs, GPUs, waiting for I/O).", ""),
  ("resources", "Will run out of memory, disk or quota", "The job window's memory and the quota (Q in the job list) "
   "show how close it is.", ""),
  ("queue", "Waits too long in the queue", "A shorter time limit, fewer nodes or another partition often start sooner "
   "(backfill); sbatch --test-only shows the expected start.", ""),
  ("cluster", "A problem of the cluster (maintenance, file system, nodes)", "", ""),
  ("done", "Not needed any more (got the results, converged early)", "", ""),
  ("test", "Only a test", "", ""),
  ("other", "Another reason (say it below)", "", "text"),
]
LABELS = {key: label for key, label, _, _ in REASONS}

def related_jobs(job, jobs, limit=12):
  """Jobs of the job list that look like this one (a duplicate, the one it depends on, …): the same name, directory
  or command; the likeliest first ([job])"""
  rec = job.rec
  mine = job.jid.partition("_")[0]
  def score(other):
    r = other.rec
    same = [r.get("JobName") and r.get("JobName") == rec.get("JobName"),
            r.get("WorkDir") and r.get("WorkDir") == rec.get("WorkDir"),
            other.command and other.command == job.command]
    return sum(bool(x) for x in same)
  seen, out = set(), []
  for other in jobs:
    top = other.jid.partition("_")[0]
    if top == mine or top in seen:
      continue
    s = score(other)
    if s:
      seen.add(top)
      busy = 0 if (other.queued or other.running) else 1
      out.append(((-s, busy, abs(submit_seconds(other) - submit_seconds(job))), other))
  return [o for _, o in sorted(out, key=lambda x: x[0])][:limit]

def job_choices(job, jobs):
  """The jobs to name with a reason (the one it duplicates, depends on, …): those that look like it first, then all
  other jobs of the job list, newest first (an array once); [(job, alike)]"""
  alike = related_jobs(job, jobs, limit=None)
  mine = job.jid.partition("_")[0]
  seen = {mine} | {j.jid.partition("_")[0] for j in alike}
  rest = []
  for other in sorted(jobs, key=submit_seconds, reverse=True):
    top = other.jid.partition("_")[0]
    if top not in seen:
      seen.add(top)
      rest.append(other)
  return [(j, True) for j in alike] + [(j, False) for j in rest]

def choice_id(job):
  return job.jid.partition("_")[0] if "_" in job.jid else job.jid

def submit_seconds(job):
  try:
    return datetime.fromisoformat(job.rec.get("Submit") or "").timestamp()
  except ValueError:
    return 0

def job_label(job):
  r = job.rec
  state = job.state.split()[0] if job.state else ""
  return f"{choice_id(job)}  {r.get('JobName') or ''}  {state}  submitted {(r.get('Submit') or '').replace('T', ' ')}"

def choice_matches(job, words):
  """Does a job match what was typed (every word in its id, name, state, account, directory or command)?"""
  r = job.rec
  hay = " ".join(str(x) for x in (job.jid, r.get("JobName"), job.state, r.get("Account"), r.get("Partition"),
                                  r.get("WorkDir"), job.command) if x).lower()
  return all(w in hay for w in words)

def reason_parts(entry, link=True):
  """Why it was cancelled, for the job window: the reason, the details, the related job (a link), the guide (a link)
  -> [(text, style) or (text, "link", target)]"""
  if not entry:
    return []
  if entry.get("reason") == "other": # (in your own words)
    out = [(entry.get("text") or "another reason", "")]
  else:
    out = [(entry.get("label") or LABELS.get(entry.get("reason"), entry.get("reason", "")), "")]
    if entry.get("text"):
      out.append((f": {entry['text']}", ""))
  if entry.get("what"):
    out.append((f" ({entry['what']})", "dim"))
  rel = entry.get("related")
  if rel:
    word = {"duplicate": "the same as", "superseded": "replaced by", "dependency": "depends on"}.get(entry.get("reason"), "see")
    out.append((f"  · {word} ", ""))
    out.append((f"job {rel}", "link", f"job:{rel}") if link else (f"job {rel}", ""))
  if entry.get("reason") == "dependency" and link:
    out.append(("  · ", ""))
    out.append(("dependencies in the guides →", "link", f"guides:{DEPENDENCY_GUIDE}"))
  if entry.get("at"):
    out.append((f"  ({entry['at']})", "dim"))
  return out

def short_reason(entry):
  """One line of it, for a table"""
  if not entry:
    return ""
  text = entry.get("label") or LABELS.get(entry.get("reason"), "")
  if entry.get("reason") == "other" and entry.get("text"):
    text = entry["text"]
  elif entry.get("text"):
    text += f": {entry['text']}"
  if entry.get("related"):
    text += f" ({entry['related']})"
  return text if len(text) <= 60 else text[:59] + "…"
