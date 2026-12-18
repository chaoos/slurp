"""Cancelling a job or an array, as data for both frontends (the TUI: ui/screens/cancel.py; the web UI: web/cancel.py):
the usual reasons the dialog offers (kept with the job: cluster/categories.py, on the cluster), the jobs that look
like one (the one it duplicates, depends on, …), what the dialog says and keeps, what is cancelled (scancel: a job, one
of its steps, an array or its pending tasks) and what its answer says, and how a kept reason reads. Texts with style names; a link
as (text, "link", target): "job:<id>" (that job's window), "guides:<heading>" (the guides there).

Where a text names a key of the TUI, the frontend passes its own words (HINTS: the TUI's; the web UI names its
controls)."""

import shlex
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


# ---- the dialog (cancel? and why)
SHOWN = 50 # jobs listed at most (the search narrows them down)
WHY = "Why? (kept with the job: its window and its category show it; you may also not say)"
SEARCH = "which job? type to search: id, name, state, directory …"
DETAILS = "details (optional): what happened, what to do next time"
IN_YOUR_WORDS = "the reason, in your words"
GUIDE = "Dependencies in the guides"
BACK = "Do not cancel"
SAY_IT = "say the reason below (or choose one of the list)"
KEEPING = "keeping why the job was cancelled" # (the work that keeps it: its error says so)

QUOTA = " (Q in the job list)" # (the hint of "resources" names the TUI's key of the quota)
# what the TUI's texts say about its keys; the web UI gives its own (web/cancel.py)
HINTS = {"choose": "Enter or a click chooses one", "quota": QUOTA}

def _reason(key):
  return next((r for r in REASONS if r[0] == key), None)

def reason_hint(key, hints=HINTS):
  """What the dialog says of a reason when it is chosen ("" for none)"""
  entry = _reason(key)
  return entry[2].replace(QUOTA, hints["quota"]).replace("job window", hints.get("window", "job window")) if entry else ""

def wants(key):
  """What a reason asks for besides: "job" (a related job), "text" (your own words), "" """
  entry = _reason(key)
  return entry[3] if entry else ""

def details_placeholder(key):
  return IN_YOUR_WORDS if key == "other" else DETAILS

def missing_reason(key, details):
  """The dialog's error when it is answered: another reason must be said ("" when it may be answered)"""
  return SAY_IT if key == "other" and not details.strip() else ""

def matching(choices, text):
  """The jobs to choose from that match what was typed (every word): [(job, alike)]"""
  words = text.lower().split()
  return [(j, alike) for j, alike in choices if not words or choice_matches(j, words)]

def chosen_parts(choices, related_jid, found=None, hints=HINTS):
  """The line under the jobs: the one chosen (or none), and how many match what was typed (found: after typing)"""
  chosen = next((j for j, _ in choices if choice_id(j) == related_jid), None)
  parts = ([("chosen: ", "bold"), (job_label(chosen), "")] if chosen is not None else
           [(f"none chosen ({hints['choose']}; none: leave it)", "dim")])
  if found is not None and found > SHOWN:
    parts.append((f"  · {found} match, the first {SHOWN} listed: type more", "dim"))
  elif found == 0:
    parts.append(("  · no job of the job list matches", "yellow"))
  return parts

def reason_entry(key, details, related_jid, has_choices, now=None):
  """The reason as kept (cluster/categories.py's cancel_entry), None if none was said: details without a reason are
  another reason; the related job only for a reason that names one"""
  text = details.strip()
  if key is None and not text:
    return None
  reason = key or "other"
  return {"reason": reason, "label": "" if reason == "other" else LABELS[reason], "text": text,
          "related": related_jid if wants(key) == "job" and has_choices else "",
          "at": (now or datetime.now()).strftime("%Y-%m-%d %H:%M")}


# ---- what is cancelled, and what the answer says
NOT_ENDED = ("PENDING", "RUNNING", "CONFIGURING", "COMPLETING", "SUSPENDED", "REQUEUED") # (the tasks scancel of an array hits)

def job_cancel_plan(job):
  """Cancel job (the job window): scancel of its raw id (a running array task's own number), what the dialog says,
  how the work is named (its error says so), the id the reason is kept with"""
  from .cluster.remote import SLURM_ENV
  args = ["scancel", str(job.rec["JobIDRaw"])]
  return {"kind": "job", "id": job.jid, "args": args, "env": SLURM_ENV, "what": "", "keep_what": "",
          "title": f"Cancel job {job.jid}?", "message": f"This cannot be undone.  {shlex.join(args)}", "ok": "Cancel job",
          "group": "job-action", "name": "run_job_action"}

def step_cancellable(job, step):
  """Whether a step of the job (its record of sacct) can be cancelled on its own: an srun that runs. Not the batch script
  nor Slurm's own (batch, extern, interactive): that is the job, which Cancel job ends"""
  return bool(job.running and step["JobID"].partition(".")[2].isdigit() and step["State"].startswith("RUNNING"))

def step_cancel_plan(job, step):
  """Cancel one step (the job window's steps): scancel of the job's raw id and the step's number, what the dialog says:
  which step it is, what becomes of the job. No why is asked (it is kept with jobs, not with steps)"""
  from .cluster.remote import SLURM_ENV
  from .state import OLD_STEP_NAMES
  number = step["JobID"].partition(".")[2]
  args = ["scancel", f"{job.rec['JobIDRaw']}.{number}"]
  name, command = step.get("JobName") or "", (step.get("SubmitLine") or "").strip()
  if name in OLD_STEP_NAMES:
    then = "It is one of slurp's own (a shell or a command on the job's nodes): the job goes on."
  elif (job.rec.get("SubmitLine") or "").startswith("srun"):
    then = "The job is this srun: it ends with it."
  else:
    then = "The job goes on: its script continues after this srun, which fails (a script with set -e ends there)."
  what = ": ".join(x for x in (name, command[:300] + ("…" if len(command) > 300 else "")) if x)
  return {"kind": "step", "id": f"{job.jid}.{number}", "args": args, "env": SLURM_ENV, "what": "", "keep_what": "",
          "title": f"Cancel step {job.jid}.{number}?", "ok": "Cancel step",
          "message": "\n\n".join(x for x in (what, then, f"This cannot be undone.  {shlex.join(args)}") if x),
          "group": f"cancel-step-{job.jid}.{number}", "name": ""}

def array_cancel_plan(array_id, tasks, pending):
  """Cancel pending tasks (scancel --state=PENDING) or the whole array (the array window), with the tasks it hits as
  last loaded (tasks: array_overview's)"""
  from .cluster.jobs import compress_array_ids
  hit = sorted(i for i, t in tasks.items() if t["state"] in (("PENDING",) if pending else NOT_ENDED))
  what = "the pending tasks" if pending else "the whole array"
  args = ["scancel", *(["--state=PENDING"] if pending else []), str(array_id)]
  message = (f"Cancel {what} of job {array_id}"
             + (f": {len(hit)} task{'s' if len(hit) != 1 else ''} ({compress_array_ids(hit)[:200]})" if hit else "")
             + ("." if pending else ", running tasks included. Ended tasks are not affected."))
  return {"kind": "array", "id": str(array_id), "args": args, "env": None, "what": what,
          "keep_what": "the pending tasks" if pending else "", "title": f"Cancel {what}?",
          "message": f"{message}\n\n{shlex.join(args)}", "ok": "Cancel " + ("pending" if pending else "array"),
          "group": "array-cancel", "name": ""}

def answer_note(plan, returncode, stdout, stderr):
  """What scancel's answer says: (message, severity, seconds or None: the usual)"""
  if plan["kind"] in ("job", "step"):
    if returncode == 0:
      return f"Cancellation requested for {plan['kind']} {plan['id']}", "information", None
    return f"Could not cancel {plan['kind']} {plan['id']}: {(stdout or stderr).strip() or 'Slurm command failed'}", "error", None
  if returncode:
    return f"scancel failed: {(stderr or stdout).strip()[:300]}", "error", 10
  return f"cancelled {plan['what']} of job {plan['id']}", "information", 5

def find_job(jobs, jid):
  """The job a link names (a kept reason's "job 123"), in the tab's job list: ("job", job), ("array", a task of it)
  for the id of an array, None if it is not listed"""
  jid = str(jid)
  job = jobs.get(jid) or next((j for j in jobs.values() if j.jid.partition("_")[0] == jid), None)
  if job is None:
    return None
  return ("array", job) if "_" in job.jid and "_" not in jid else ("job", job)
