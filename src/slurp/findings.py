"""The findings of the checks as data, for both frontends (the TUI: ui/screens/checks.py and its job window; the web
UI: web/job_checks.py): an entry's title and body, the summary line, what was checked; texts with style names (Rich's),
a link as (text, "link", target): "rules" (the rule catalogue), "rule:<id>" (the catalogue at a rule)."""

from .checks import engine as checks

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

