"""The findings of the checks as data, for both frontends (the TUI: ui/screens/checks.py and its job window; the web
UI: web/job_checks.py): an entry's title and body, the summary line, what was checked; texts with style names (Rich's),
a link as (text, "link", target): "rules" (the rule catalogue), "rule:<id>" (the catalogue at a rule).

And each job's latest check, shared by the views of the job (the TUI's job window, the browsers'): kept for those that
open it later, handed to those open now. It changes on the app's loop only (the TUI's; the web UI asks the app)."""

import time

from .checks import engine as checks
from .state import log

CHECKING = "checking the script and the job …" # (the summary while a job's check runs)
MUTE_TIP = 'never report this rule again ("checks_muted" in the config)'
MUTED = '{} is muted (to report it again: remove it from "checks_muted" in the config)'


def finding_title(f, with_line=True):
  where = f"line {f.line} · " if with_line and f.line else ""
  return f"{f.icon} {f.rule.id} · {where}{f.evidence}"

def finding_key(f):
  """What makes a finding the same in a check's second part (the entries stay, opened ones open)"""
  return (f.rule.id, f.line, f.evidence, f.severity)

def finding_parts(f):
  """The details of a finding, as lines of parts: the rule's title, why it matters, how to fix, the rule in the
  catalogue"""
  r = f.rule
  return [[(r.title, "bold")],
          [("Why it matters:", "bold"), (f" {r.implies}", "")],
          [("How to fix:", "bold"), (f" {f.fix or r.fix}", "")],
          [(f"{r.id} in the rule catalogue →", "link", f"rule:{r.id}")]]

def summary_parts(findings, note=""):
  """The summary line of findings: how many of each severity (or none), and what was checked (note)"""
  c = checks.counts(findings)
  parts = []
  if not findings:
    parts.append(("✓ no problems found", "green"))
  else:
    for sev, word in ((checks.ERROR, "errors"), (checks.WARNING, "warnings"), (checks.INFO, "hints")):
      if c[sev]:
        if parts:
          parts.append((" · ", ""))
        parts.append((f"{checks.SEVERITY_ICON[sev]} {c[sev]} {word if c[sev] != 1 else word[:-1]}", checks.SEVERITY_STYLE[sev]))
    parts += [("  (open an entry for the details; ", "dim"), ("rule catalogue", "link", "rules"), (")", "dim")]
  if note:
    parts.append((f"  {note}", "dim"))
  return parts

def checks_note(ctx, environment_follows=False):
  """What a job's check checked (after its summary): the script as submitted, the file as it is now, or the job
  record only; in its first part also that the environment follows"""
  note = ""
  if ctx.script is None:
    note = "(no batch script known: only the job record is checked)"
  elif ctx.submitted:
    note = "(the script as submitted)"
  elif ctx.on_disk:
    note = "(the script file as it is now)"
  if environment_follows:
    note += " (checking the environment on the login node …)"
  return note.strip()

def mute_rule(rule_id):
  """Never report the rule again: into "checks_muted" in the config (on the app's loop)"""
  from .config import load_config, update_config
  update_config(checks_muted=sorted(set(load_config().get("checks_muted") or []) | {rule_id}))


# ---- each job's latest check, shared by its views

class Checked:
  """A check of a job: its findings (the most severe first), what was checked (the engine's Context: the script, the
  job), whether its environment follows (its first part), the view that made it (by: an id)"""

  def __init__(self, findings, ctx, environment_follows=False, by=None):
    self.findings, self.ctx, self.environment_follows, self.by = list(findings), ctx, environment_follows, by
    self.at = time.time()

  @property
  def note(self):
    return checks_note(self.ctx, self.environment_follows)

  @property
  def script(self):
    """The text the findings' lines refer to (None: no script was known)"""
    return self.ctx.script.text if self.ctx is not None and self.ctx.script is not None else None


KEEP = 200 # checks kept (the latest ones)
_kept = {}      # (tab uid, job id) -> Checked
_listeners = {} # (tab uid, job id) -> [fn(checked)]

def keep(uid, jid, checked):
  """(on the app's loop) The latest check of a job of a tab: kept, and handed to the views that listen (the TUI's job
  windows of the job; the browsers get it from the app, ui/webcore_checks.py)"""
  _kept[(uid, jid)] = checked
  while len(_kept) > KEEP:
    del _kept[min(_kept, key=lambda k: _kept[k].at)]
  for fn in list(_listeners.get((uid, jid), ())):
    try:
      fn(checked)
    except Exception: # (one view that fails does not keep it from the others)
      log.exception(f"showing the check of job {jid} failed")

def kept(uid, jid):
  """The latest check of a job of a tab, None if none was made"""
  return _kept.get((uid, jid))

def listen(uid, jid, fn):
  """(on the app's loop) fn(checked) for each check of the job kept from now on -> the function that ends it"""
  key = (uid, jid)
  _listeners.setdefault(key, []).append(fn)
  def end():
    fns = _listeners.get(key, [])
    if fn in fns:
      fns.remove(fn)
    if not fns:
      _listeners.pop(key, None)
  return end
