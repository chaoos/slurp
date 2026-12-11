"""A job's actions as data, for both frontends (the TUI: ui/screens/job.py, its dialogs in ui/screens/dialogs.py and
ui/screens/categories.py, ui/app.py's categorize_jobs; the web UI: web/job_actions.py, web/joblist.py): restarting a
job (as it was submitted, with the environment and the script Slurm kept; the array ids that did not run or complete;
an edited command), running its array with another range, putting jobs in a category, an interactive job (a job that
only holds its nodes), and what they say. No Textual, no Rich: texts come with style names (Rich's: "red", "bold
yellow", "dim", …), which each frontend draws its own way. What runs on the cluster runs in a worker bound to the job's
tab (never on a UI's loop)."""

import os
import re
import shlex
import subprocess

from .cluster.categories import leaf
from .cluster.jobs import (array_ids_not_running_or_completed, array_task_id, array_task_states, compress_array_ids, env_summary,
                           expand_array_spec, original_array_spec, original_submission, with_array_spec)


# ---- a command typed in an editor
def command_args(text):
  """argv of a command typed in an editor: lines may end with a backslash, the lines are joined"""
  return shlex.split(text.replace("\\\n", " ").replace("\n", " "))


# ---- sbatch --array ranges (Run array; the script view's Submit)
def array_range(start, stop, step):
  """sbatch --array expression of a range"""
  return f"{start}-{stop}" + (f":{step}" if step != 1 else "") if stop != start else str(start)

ARRAY_SPEC = re.compile(r"(\d+(-\d+(:\d+)?)?)(,\d+(-\d+(:\d+)?)?)*(%\d+)?")

def array_parts(spec):
  """The ranges of an sbatch --array expression (1-100:2,200%10): [(start, stop, step, last)], last the last id the
  range gets (with a step not always its stop: 1-10:4 is 1, 5, 9); None if it is not one"""
  if not ARRAY_SPEC.fullmatch(spec or ""):
    return None
  parts = []
  for part in spec.split("%")[0].split(","):
    m = re.fullmatch(r"(\d+)(?:-(\d+)(?::(\d+))?)?", part)
    start = int(m[1]); stop = int(m[2]) if m[2] else start; step = int(m[3]) if m[3] else 1
    if stop < start or step < 1:
      return None
    parts.append((start, stop, step, start + (stop - start) // step * step))
  return parts

def array_task_count(spec):
  """The number of tasks of an sbatch --array expression (1-100:2,200%10), None if it is not one"""
  parts = array_parts(spec)
  if parts is None:
    return None
  if len(parts) == 1 or sum((stop - start) // step + 1 for start, stop, step, _ in parts) > 2_000_000: # (one range: no
    # overlaps; no set of millions: as if apart)
    return sum((stop - start) // step + 1 for start, stop, step, _ in parts)
  ids = set()
  for start, stop, step, _ in parts:
    ids.update(range(start, stop + 1, step))
  return len(ids)

def array_ids_text(spec):
  """Which ids an --array expression gives: (the first and the last id, with the first few; a warning for each range
  whose last id is not its end, or "")"""
  parts = array_parts(spec)
  if not parts:
    return "", ""
  first, last = min(p[0] for p in parts), max(p[3] for p in parts)
  few = []
  for start, stop, step, _ in sorted(parts):
    for i in range(start, min(stop, start + 4 * step) + 1, step):
      if i not in few:
        few.append(i)
  few = sorted(few)
  count = array_task_count(spec)
  if count == 1:
    ids = f"id {first}"
  elif count <= 4:
    ids = "ids " + ", ".join(map(str, sorted(set(few) | {last})[:count]))
  else:
    ids = f"ids {', '.join(map(str, few[:3]))}, …, {last}"
  ids += f" (first {first}, last {last})" if count > 1 else ""
  off = [f"{start}-{stop}:{step}: the last id is {end}, not {stop} (steps of {step} from {start} do not reach {stop})"
         for start, stop, step, end in parts if end != stop]
  return ids, "; ".join(off)

def without_array(args):
  """An sbatch argv without its --array options"""
  return [args[0], *with_array_spec(args, "x")[2:]] if args else args


# ---- Restart job
RESTART_CURRENT, RESTART_CUSTOM = "Use the current restart command", "Custom command" # (Restart's first and last choice;
                                                                                       # between them: the array ids to retry)
RESTART_COMMAND = "Command to submit (editable in Custom mode)"

def restart_options(job, default_args):
  """(in a worker bound to the job's tab) What Restart offers besides the command as it was submitted (default_args):
  the array ids to submit again (of an array task: those not running or completed) and what Slurm kept of the
  submission -> (retry_args or None, its label, original: {env, script, script_arg})"""
  task_id = array_task_id(job)
  retry_args, retry_label = None, "Retry array IDs not running/completed (not an array task)"
  if task_id is not None:
    parent_id = job.jid.partition("_")[0]
    try:
      spec = original_array_spec(job)
      if not spec:
        raise ValueError("the original array range is unavailable")
      all_ids = expand_array_spec(spec)
      states = array_task_states(parent_id)
      retry_ids = array_ids_not_running_or_completed(all_ids, states)
      if retry_ids:
        retry_spec = compress_array_ids(retry_ids)
        retry_args = with_array_spec(default_args, retry_spec)
        retry_label = f"Retry IDs not running/completed (--array={retry_spec})"
      else:
        retry_label = "Retry IDs not running/completed (none found)"
    except Exception as e:
      retry_label = f"Retry IDs not running/completed (unavailable: {str(e)[:80]})"
  return retry_args, retry_label, original_submission(job, default_args)

def restart_env_label(env):
  """Restart's choice of the job's environment as Slurm kept it (None: it kept none)"""
  return "Same environment as the original job" + (f" ({env_summary(env)})" if env else
         " (not available: this cluster does not store job environments, sacct --env-vars is empty; the environment of "
         "the login is used)")

def restart_script_label(original):
  """Restart's choice of the batch script as submitted -> (its label, whether it can be chosen: Slurm kept the script
  and it is an argument of the command)"""
  script = original["script"]
  usable = bool(script) and original["script_arg"] is not None
  return ("Same batch script as submitted" + (" (from Slurm; the file on disk may have changed)" if usable else
          " (not available: Slurm has not kept it, or the script is not an argument of the command)" if not script else
          " (kept by Slurm, but the script argument of the command is not clear)"), usable)

def restart_choice(index, default_args, retry_args, text, same_env, same_script):
  """Restart's answer for the command chosen (0: as submitted, 1: the array ids to retry, 2: the command typed, text)
  -> ({"args", "same_env", "same_script"}, None), or (None, why not: (message, severity)). A command typed never takes
  the kept script (its argument may be another one)."""
  if index == 0:
    args = default_args
  elif index == 1 and retry_args is not None:
    args = retry_args
  elif index == 2:
    try:
      args = command_args(text)
    except ValueError as e:
      return None, (f"Invalid command: {e}", "error")
    if not args or os.path.basename(args[0]) != "sbatch":
      return None, ("The restart command must start with sbatch", "error")
  else:
    return None, ("Select a restart command", "warning")
  return {"args": list(args), "same_env": same_env, "same_script": same_script and index != 2}, None

def restart_plan(choice, original):
  """What a restart submits (Restart's answer, what Slurm kept): (argv, the kept script or None, the kept environment
  or None); without either it is the command as it is (job_command), else resubmit"""
  script = original["script"] if choice["same_script"] and original["script_arg"] is not None else None
  env = original["env"] if choice["same_env"] else None
  return list(choice["args"]), script, env

def resubmit(jid, args, script, script_arg, env, cwd):
  """(in a worker bound to the job's tab) Submit again with the batch script Slurm kept (written next to the job as
  .slurp-restart-<jid>.sh, in place of the command's script) and/or with the environment it kept (env -i NAME=value …
  sbatch) -> (returncode, stdout, stderr)"""
  from .cluster.remote import SLURM_ENV, run, run_cmd
  args = list(args)
  cwd = cwd if cwd and cwd not in ("(null)", "None") else None
  if script is not None:
    path = os.path.join(cwd or ".", f".slurp-restart-{jid}.sh")
    res = run_cmd(["sh", "-c", 'printf "%s" "$1" > "$2"', "sh", script, path], cwd=cwd, retry=False)
    if res.returncode:
      return res.returncode, "", f"cannot save the original script: {res.stderr}"
    args[script_arg] = path
  if env is not None:
    sbatch = run(["sh", "-c", 'command -v "$1"', "sh", args[0]], quiet=True).strip() # PATH of the job may not have it
    args = ["env", "-i", *(f"{k}={v}" for k, v in env.items()), sbatch or args[0], *args[1:]]
  result = run_cmd(args, cwd=cwd, timeout=60, env=SLURM_ENV if env is None else None, retry=False)
  return result.returncode, result.stdout, result.stderr

def job_command(args, cwd=None):
  """(in a worker bound to the job's tab) A Slurm command for a job, run once (sbatch again: never twice after a
  reconnect) -> (returncode, stdout, stderr); one that cannot run or does not end in time: (-1, "", why)"""
  from .cluster.remote import SLURM_ENV, run_cmd
  cwd = cwd if cwd and cwd not in ("(null)", "None") else None
  try:
    result = run_cmd(args, cwd=cwd, timeout=60, env=SLURM_ENV, retry=False)
  except (OSError, subprocess.TimeoutExpired) as e:
    return -1, "", str(e)
  return result.returncode, result.stdout, result.stderr

def restarted_text(jid, returncode, stdout, stderr):
  """What a restart (Restart job, Run array) says: sbatch's answer (the new job), or why it failed -> (message,
  severity)"""
  output = (stdout or stderr).strip()
  if returncode == 0:
    return f"Restarted {jid}: {output or 'new job submitted'}", "information"
  return f"Could not restart job {jid}: {output or 'Slurm command failed'}", "error"


# ---- Run array
RUN_ARRAY_BUSY = ("RUNNING", "COMPLETED", "PENDING", "COMPLETING", "CONFIGURING") # (tasks a range would run again)

def run_array_options(job):
  """(in a worker bound to the job's tab) What Run array starts from: the states of the array's tasks ({index:
  state}; unknown: {} and why), the ids of its range as submitted (else those of the states) -> (states, ids, a warning
  or None)"""
  warning = None
  try:
    states = array_task_states(job.jid.partition("_")[0])
  except Exception as e:
    states, warning = {}, f"the states of the array tasks are unknown: {e}"
  try:
    ids = expand_array_spec(original_array_spec(job) or "")
  except ValueError:
    ids = sorted(int(i) for i in states if i.isdigit())
  return states, ids, warning

def run_array_range(start, stop, step):
  """Run array's fields (texts) -> (start, stop, step), None if they are not a range (0 ≤ start ≤ stop, step ≥ 1)"""
  try:
    start, stop, step = int(start), int(stop), int(step)
  except (TypeError, ValueError):
    return None
  if start < 0 or stop < start or step < 1:
    return None
  return start, stop, step

def run_array_check(states, start, stop, step):
  """What Run array says of a range (its fields, texts): the tasks of the array it would run again (running, queued
  or completed), which ids it gives -> (the parts [(text, style)], its --array expression or None if it is not a
  range)"""
  r = run_array_range(start, stop, step)
  if r is None:
    return [("start, stop and step must be numbers with 0 ≤ start ≤ stop and step ≥ 1", "red")], None
  start, stop, step = r
  ids = range(start, stop + 1, step)
  busy = {} # (the array's known tasks in the range, not every id of it: a range may be huge, typed in a field)
  for i, state in sorted((int(k), v) for k, v in states.items() if k.isdigit() and int(k) in ids):
    state = state.split()
    state = state[0].rstrip("+") if state else ""
    if state in RUN_ARRAY_BUSY:
      busy.setdefault(state.lower(), []).append(i)
  spec = array_range(start, stop, step)
  shown, off = array_ids_text(spec)
  if busy:
    text, style = ("Warning: the range overlaps tasks of this array that are " + "; ".join(
      f"{state} ({compress_array_ids(tasks)})" for state, tasks in busy.items()) + ". They would run again.", "bold yellow")
  else:
    text, style = f"{len(ids)} task{'s' if len(ids) != 1 else ''}, none of them running, queued or completed", "green"
  parts = [(text, style), (f"\n{shown}", style)] # (the ids in the colour of what it says of them)
  if off:
    parts.append((f" · {off}", "bold yellow"))
  return parts, spec

def array_command(text):
  """Run array's command (its editor's text) -> (argv, None), or (None, why not)"""
  try:
    args = command_args(text)
  except ValueError as e:
    return None, f"invalid command: {e}"
  if not args or os.path.basename(args[0]) != "sbatch":
    return None, "the command must start with sbatch"
  return args, None


# ---- categories (Categorize: the job list's marked rows, a job's)
CATEGORIZE_PLACEHOLDER = "a category: pick one above, or type a new one (project X/production runs)"
CATEGORIZE_NOTE = "A new name makes the category (a/b: b in a). An array goes in as a whole, with all its tasks."

def category_targets(marked, cursor=None):
  """The jobs Categorize works on: the marked rows of the job list (an array's row "group|<id>": the array), else the
  row of the cursor -> job ids"""
  keys = sorted(marked) or ([cursor] if cursor else [])
  jids = [k.partition("|")[2] if k.startswith("group|") else k for k in keys]
  return list(dict.fromkeys(jids))

def marked_arrays(marked):
  """The arrays among the marked rows (their rows "group|<id>"): put in as a whole"""
  return {k.partition("|")[2] for k in marked if k.startswith("group|")}

def categorize_request(jobs, jids, arrays=()):
  """What Categorize keeps with the jobs and says of them (jobs: the tab's {jid: Job}; arrays: the ids that are whole
  arrays) -> ({jid: its name (an array: its first task's)}, "job: 9001" or "2 jobs: 9000 (array), 9001")"""
  names = {}
  for jid in jids:
    job = jobs.get(jid) or next((j for j in jobs.values() if j.jid.partition("_")[0] == jid), None)
    if job is not None:
      names[jid] = job.rec.get("JobName") or ""
  shown = ", ".join(f"{j} (array)" if j in arrays else j for j in jids[:6]) + (" …" if len(jids) > 6 else "")
  return names, f"{'job' if len(jids) == 1 else f'{len(jids)} jobs'}: {shown}"

def categorize_now(store, jids):
  """Where the jobs are now -> (Categorize's line "now in: …" (with the count of each when they differ), their
  categories)"""
  now = {}
  for jid in jids:
    c = store.category_of(jid)
    now[c] = now.get(c, 0) + 1
  line = "now in: " + ", ".join(f"{c or 'no category'}" + (f" ({n})" if len(now) > 1 else "") for c, n in sorted(now.items()))
  return line, [c for c in now if c]

def category_nodes(store, counts=True, path=""):
  """The categories in path (""; all of them) as a tree: [{"path", "parts": its label [(text, style)] (its name, dim
  when it is hidden; with counts: the jobs in it and in those in it, and hidden), "children"}]"""
  nodes = []
  for child in store.children(path):
    n = store.count(child)
    hidden = child in store.hidden
    parts = [(leaf(child), "dim" if hidden else "")]
    if counts and n:
      parts.append((f"  {n}", "dim"))
    if hidden and counts:
      parts.append(("  hidden", "dim italic"))
    nodes.append({"path": child, "parts": parts, "children": category_nodes(store, counts, child)})
  return nodes

def categorized_text(n, what, path):
  """What Categorize says once the n jobs are in the category (what "assign"), or out of theirs"""
  jobs = f"{n} job{'s' if n != 1 else ''}"
  return f"{jobs} put in {path}" if what == "assign" else f"{jobs} taken out of their category"


# ---- an interactive job (the TUI's InteractiveJobScreen and ui/app.py's action_interactive_job, submit_job; the web
# UI's web/interactive.py)
TIME_LIMITS = ["00:30:00", "01:00:00", "02:00:00", "04:00:00", "08:00:00", "12:00:00", "1-00:00:00"]
INTERACTIVE_EXPLANATION = ("The job runs 'sleep infinity' and so holds its nodes until its time limit or until it is cancelled. "
                           "Once it runs, open it in the job list: Shell gives a shell on its node. Change the options as needed "
                           "(partition, account, nodes, time, GPUs).")

def interactive_title(name, local=False, web=False):
  """The dialog's title (name: the tab's); a browser's on a local tab says where it runs (decision L3.2 of M5)"""
  return "Interactive job on the machine slurp runs on" if web and local else f"Interactive job on {name}"

def interactive_job_command(name="interactive", nodes="1", time_limit="01:00:00", partition="", account="", gpus=""):
  """sbatch command of a job that only holds its nodes (sleep infinity), one option per line"""
  lines = [f"sbatch --job-name={shlex.quote(name or 'interactive')}", f"--nodes={nodes or 1} --ntasks-per-node=1",
           f"--time={time_limit or '01:00:00'}"]
  lines += [f"--partition={shlex.quote(partition)}"] if partition else []
  lines += [f"--account={shlex.quote(account)}"] if account else []
  lines += [f"--gpus-per-node={gpus}"] if gpus else []
  lines += ["--output=/dev/null", "--wrap='sleep infinity'"]
  return " \\\n  ".join(lines)

def interactive_partitions():
  """(in a worker bound to the tab) The cluster's partitions, as sinfo names them (its default without the *)"""
  from .cluster.remote import run
  return [p.rstrip("*") for p in run(["sinfo", "-h", "-o", "%P"], quiet=True).split()]

def submit_interactive(args, home):
  """(in a worker bound to the tab) The interactive job's sbatch in the login directory (home), run once: never sent
  again after a reconnect -> sbatch's answer"""
  from .cluster.remote import SLURM_ENV, run_cmd
  return run_cmd(args, timeout=60, env=SLURM_ENV, cwd=home or None, retry=False)

def submitted_text(res):
  """What the interactive job's sbatch answered -> (what it says, its severity: "information" when the job was
  submitted, else "error")"""
  if res.returncode:
    return f"sbatch failed: {(res.stderr or res.stdout).strip()[:300]}", "error"
  jid = (re.findall(r"\d+", res.stdout) or ["?"])[-1]
  return f"submitted interactive job {jid}", "information"
