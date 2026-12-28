"""The script view as data, for both frontends (the TUI: ui/screens/script.py and its Submit dialog in
ui/screens/dialogs.py; the web UI: web/scriptview.py): a batch script checked in steps (its text, the findings of the
script and its paths, then the quota and its environment), checked as typed, read, written, a rule muted in it, Test
(sbatch --test-only) and Submit (the command, its array range, what sbatch answers). No Textual, no Rich: texts come
with style names (Rich's). What runs on the cluster runs in a worker bound to the script's tab (never on a UI's loop).

Where a text names a key of the TUI, each frontend has its own words."""

import contextlib
import os
import re
import threading

from .checks import engine as checks
from .cluster.jobs import with_array_spec
from .cluster.paths import NOT_ALL_UTF8, read_shown
from .cluster.remote import check_cancelled, conn, fs_read, fs_stat, fs_write, run_cmd
from .findings import summary_parts
from .jobactions import array_ids_text, array_task_count, command_args, without_array

LIVE_DELAY = 0.6 # seconds after the last change until the script is checked as typed
POLL = 3         # seconds between the looks whether the file changed (then it is checked again)
SAVE_TIME = 5    # seconds that Done, and the ✕ of its subtab, wait for a Save that is under way; then they ask (a connection that is gone: minutes)


def time_before_save(path):
  """(in a worker) The file's time, None if there is none. Raises OSError if it cannot be asked"""
  try:
    return fs_stat(path).st_mtime
  except FileNotFoundError:
    return None

def changed_since(path, stamp, text):
  """(in a worker) Whether something else has written the file since it had this text, at this time (None: that could not be asked, the
  connection ended right after a Save: by its text then). Raises OSError if that cannot be asked: Save does not write then"""
  now = time_before_save(path)
  if now is None: # (it is gone: written again)
    return False
  return now != stamp if stamp is not None else read_shown(path) != (text, "")

def mtime(path):
  """(in a worker) The file's time, None if it cannot be asked"""
  try:
    return time_before_save(path)
  except OSError:
    return None

def check_steps(path, text=None, known_mtime=None, progress=None):
  """(a generator, in a worker bound to the script's tab) All checks of a script, each result as it comes: ("text",
  the file's text: shown at once, its time, why that is not all of the file or "": then it is not changed from what is
  shown), ("checked", findings, ctx, mtime, environment_follows) (the script, its paths and
  programs), ("environment", findings, ctx) (the quota where it writes and its environment replayed on the login node:
  seconds). text: the edited version (checked as it is, the file is not read; its time stays known_mtime).
  progress(what): the step that runs now. A consumer that stops (the check was replaced) stops the work"""
  say = progress or (lambda what: None)
  stamp = mtime(path) if text is None else known_mtime
  if text is None:
    say("reading it")
    try:
      text, lacks = read_shown(path)
    except OSError as e:
      text, lacks = "", f"reading it failed ({e.strerror or e})"
    yield "text", text, stamp, lacks
  findings, ctx = checks.check_file(path, text=text, quota=False, progress=progress)
  yield "checked", findings, ctx, stamp, ctx.script is not None
  if ctx.script is None:
    return
  if ctx.probes is not None:
    say("the quota where it writes")
    ctx.quota = checks.cached_quota()
  from .checks.environment import replay_environment
  say("its environment, replayed on the login node")
  ctx.replay = replay_environment(ctx)
  yield "environment", checks.run_rules(ctx), ctx

def typed_checks(text, path, ctx):
  """The checks of the script as typed: the text itself, with the facts and the quota of the last check (no remote
  work) -> (findings, its context: probe_typed adds the paths on the cluster)"""
  typed = checks.make_context(text, path, facts=ctx.facts)
  typed.script_dir = os.path.dirname(path)
  typed.quota = ctx.quota # (the quota as last asked)
  return checks.run_rules(typed), typed

def probe_typed(ctx):
  """(in a worker) The paths, directories and programs of the script as typed, on the cluster (one round trip) ->
  the findings with them"""
  ctx.probes = checks.run_probe([f"{k}:{p}" for k, p in checks.interesting_paths(ctx)])
  return checks.run_rules(ctx)

def status_summary(findings):
  """The status line's word on the findings ("✖1 ⚠2", or no problems)"""
  return checks.summary(findings) or "no problems"

def findings_note(note, lacks):
  """What the summary of the findings says of the checks (note), and why they have not seen all of the file (lacks)"""
  return " ".join(part for part in (note, lacks and f"({lacks})") if part)

def findings_summary(found, note, text, lacks):
  """The summary of the findings, as parts; of a script that could not be read: why (it has no problems, nor none)"""
  return summary_parts(found, findings_note(note, lacks)) if text or not lacks else [(lacks, "bold yellow")]


# ---- the file
def read_script(path):
  """(in a worker) The file as it is shown -> (its text, its time, why that is not all of it, or ""). Raises OSError"""
  stamp = mtime(path) # (before it is read: a change meanwhile is seen as one)
  text, lacks = read_shown(path)
  return text, stamp, lacks

_changing = {} # a script (its machine and path) -> its lock

@contextlib.contextmanager
def changing(path):
  """(with it) One change of a script at a time: another one (a second tap on Mute) would read what is half written, or
  write the file without the change before it"""
  lock = _changing.setdefault((getattr(conn(), "destination", None), path), threading.Lock())
  while not lock.acquire(timeout=0.2): # (an aborted worker stops waiting)
    check_cancelled()
  try:
    yield
  finally:
    lock.release()

def write_script(path, text):
  """(in a worker) The text into the file -> its time now"""
  with changing(path):
    fs_write(path, text)
    return mtime(path)

def cannot_change(path, lacks):
  """Why a script is not edited here: what is shown is not all that is in the file, and Save would write just that"""
  return f"{os.path.basename(path)} cannot be edited here: {lacks}. Edit outside opens the file itself"

def cannot_copy(path, lacks):
  """Why there is no fixed copy of a script: it would have only what is shown"""
  return f"no copy of {os.path.basename(path)}: {lacks}"

def mute_in_file(path, rule_id):
  """(in a worker) # slurp: ignore <id> into the file (muted_text): into what is there now, whole and byte by byte,
  not into what the view shows of it (the file may be longer, changed since, not all UTF-8)"""
  with changing(path):
    text = fs_read(path).decode("utf-8", errors="surrogateescape")
    if (muted := muted_text(text, rule_id)) != text:
      fs_write(path, muted)

def muted_text(text, rule_id):
  """The script with # slurp: ignore <id> after the #! line, or in the ignore comment that is there: once, and behind its last
  rule (what one wrote after the rules is not read for more of them)"""
  lines = text.split("\n")
  for i, line in enumerate(lines):
    if line.lstrip().startswith("#") and (m := checks.IGNORE.search(line)):
      if rule_id not in m[1]:
        lines[i] = f"{line[:m.end()]} {rule_id}{line[m.end():]}"
      break
  else:
    lines.insert(1 if lines and lines[0].startswith("#!") else 0, f"# slurp: ignore {rule_id}")
  return "\n".join(lines)

def editor_args(path):
  """The command of Edit outside: $VISUAL, else $EDITOR, else vi, on the script"""
  return ["sh", "-c", 'exec ${VISUAL:-${EDITOR:-vi}} "$1"', "sh", path]


# ---- Test
TEST_TITLE = "sbatch --test-only"

def test_script(path):
  """(in a worker bound to the script's tab) sbatch --test-only in the script's directory -> (accepted, what it says)"""
  res = run_cmd(["sbatch", "--test-only", path], timeout=60, cwd=os.path.dirname(path), retry=False)
  return test_answer(res.returncode, res.stdout, res.stderr)

def test_answer(code, stdout, stderr):
  """What sbatch --test-only answered -> (accepted, what it says: when the job would start, or why not)"""
  text = ((stderr or "") + (stdout or "")).strip()
  ok = code == 0
  m = re.search(r"to start at (\S+)", text)
  return ok, (f"Slurm accepts it; it would start at {m.group(1).replace('T', ' ')}" if ok and m else
              "Slurm accepts it" if ok else f"Slurm rejects it: {text[:300]}")


# ---- Submit
ARRAY_LABEL = "Array (task ids)"
ARRAY_PLACEHOLDER = "e.g. 1-100, 0-9:2, 1,5,7, 1-1000%50"
ARRAY_TIP = "an array job: its task ids (sbatch --array); empty: not an array (or as the script says)"

def not_reloaded(path):
  """What one typed while Reload read the file is not lost (the next one asks before that)"""
  return f"{os.path.basename(path)} is not reloaded: it was edited meanwhile"

def submit_question(findings, ctx, text, lacks="", partly=False):
  """What Submit's dialog starts with: (what the checks found, the script's own --array (None: not known), whether the script
  uses the task id (also where that is not known), whether errors were found). findings, ctx: the checks of this text, None
  while they are not done; partly: that is not all of them yet. lacks: why text is not all of the script"""
  c = checks.counts(findings or [])
  if findings is None:
    problems = "The checks are not done yet. "
  else:
    problems = f"The checks found {c[checks.ERROR]} errors and {c[checks.WARNING]} warnings" if c[checks.ERROR] or c[checks.WARNING] \
               else "The checks found no errors or warnings"
    problems += (" so far" if partly else "") + (f", but {lacks}. " if lacks else ". ")
  script_array = (ctx or checks.make_context(text)).opt("array") or ("" if text else None)
  whole = text and lacks in ("", NOT_ALL_UTF8)
  return problems, script_array, bool(not whole or re.search(r"SLURM_ARRAY_TASK_ID|%a", text)), bool(c[checks.ERROR])

def submit_intro(path, problems):
  return problems + f" It is submitted in {os.path.dirname(path)}."

def submit_array(args, path, spec, script_array, uses_task_id):
  """The range typed in Submit's dialog writes the command's --array option (the rest of the command, edited or not,
  stays) -> (the command, None: not a range, the command stays as it is; the note's parts)"""
  spec = spec.strip()
  count = array_task_count(spec) if spec else None
  if spec and count is None:
    return None, [("not an array range: ids like 1-100, 0-9:2 (every 2nd), 1,5,7, and %50 for at most 50 at a time", "red")]
  args = without_array(args or ["sbatch", path])
  if spec and spec != script_array: # (the script's own --array needs no option)
    args = with_array_spec(args, spec)
  if not spec:
    return args, [("one job, or the array the script asks for itself" if script_array is None else "not an array: one job" if not script_array else
                   f"the script asks for --array={script_array} itself (sbatch cannot take it back)", "dim")]
  limit = spec.split("%")[1] if "%" in spec else ""
  ids, off = array_ids_text(spec)
  parts = [(f"an array of {count} task{'s' if count != 1 else ''}, {ids}" + (f", at most {limit} at a time" if limit else ""), "green")]
  if off:
    parts.append((f" · {off}", "bold yellow"))
  if not uses_task_id:
    parts.append((" · the script never uses $SLURM_ARRAY_TASK_ID: every task would do the same (B03)", "bold yellow"))
  return args, parts

def command_of(text):
  """The command typed in Submit's dialog -> its argv (None: not one)"""
  try:
    return command_args(text)
  except ValueError:
    return None

def submit_command(text):
  """The command Submit runs -> (its argv, None) or (None, why not)"""
  try:
    args = command_args(text)
  except ValueError as e:
    return None, f"invalid command: {e}"
  if not args or os.path.basename(args[0]) != "sbatch":
    return None, "the command must start with sbatch"
  return args, None

def submit(path, args=None):
  """(in a worker bound to the script's tab) The sbatch command (the dialog's, edited or not) in the script's
  directory -> sbatch's answer"""
  return run_cmd(args or ["sbatch", path], timeout=60, cwd=os.path.dirname(path), retry=False)

def submitted_text(res, args):
  """What sbatch answered -> (what it says, its severity: "information" when the job was submitted, else "error")"""
  if res.returncode:
    return f"sbatch failed: {(res.stderr or res.stdout).strip()[:300]}", "error"
  jid = (re.findall(r"\d+", res.stdout) or ["?"])[-1]
  array = next((a.split("=", 1)[1] for a in args if a.startswith("--array=")), None)
  return f"submitted job {jid}" + (f" (array {array})" if array else ""), "information"
