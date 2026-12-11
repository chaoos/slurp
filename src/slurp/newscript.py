"""New job script as data, for both frontends (the TUI: ui/screens/wizard.py's NewScriptScreen; the web UI:
web/newscript.py): a kind of job, the cluster's facts (accounts, partitions with their numbers), the fields a kind and a
partition fill in, the file named after the job, the script (checks/templates.py), and Create: the file written (never
over one that exists) with a logs/ directory next to it. No Textual, no Rich: texts come with style names (Rich's).
What runs on the cluster runs in a worker bound to the tab (never on a UI's loop)."""

import os

from .checks import engine as checks, templates
from .cluster.remote import fs_exists, fs_write, run_cmd
from .files import expand_path

TITLE = "New job script"
INTRO = ("Pick what kind of job; the numbers come from the cluster (change them as you need). The script is commented line "
         "by line and checked when it opens.")
ASKING = "asking the cluster for its partitions …"
KIND, NAME, TIME = "hybrid", "myjob", "01:00:00" # (what the form starts with)
FIELDS = ("nodes", "ntasks_per_node", "cpus_per_task", "gpus_per_node") # (the numbers a kind and a partition fill in)
LOG_IN_FIRST = "log in first"


def title(local=False, web=False):
  """The form's title; a browser's on a local tab says where it writes (decision L3.2 of M5)"""
  return f"{TITLE} on the machine slurp runs on" if web and local else TITLE

def kinds():
  """The kinds of job, as choices [(label, kind)]"""
  return [(text, key) for key, text in templates.KINDS]

def first_path(directory):
  """The file the form starts with (directory: the tab's home)"""
  return os.path.join(directory, f"{NAME}.sh")

def named_path(path, name, directory):
  """The file once the job's name changed: that name, in the file's directory (none typed: directory)"""
  return os.path.join(os.path.dirname(path) or directory, f"{name or 'job'}.sh")

def full_path(path, directory):
  """The file as Create writes it (directory: the tab's home): one typed relative, or with ~, is in the home, where
  the script's --chdir and logs/ are (a local tab's was in slurp's working directory); "" if none was typed"""
  return expand_path(path, directory) if (path or "").strip() else ""


# ---- the cluster's facts
def load_facts():
  """(in a worker bound to the tab) What the cluster says of itself (cached a while: checks.gather_facts)"""
  return checks.gather_facts()

def account_choices(facts):
  """The accounts, as choices [(label, account)] (the first: chosen)"""
  return [(a, a) for a in facts.accounts]

def partition_label(p):
  return f"{p.name} ({p.cpus} CPUs{f', {p.gpus} GPUs' if p.gpus else ''}, max {checks.time_text(p.max_minutes)})"

def partition_choices(facts):
  """The partitions, the default first, as choices [(label with its numbers, name)] (the first: chosen)"""
  parts = sorted(facts.partitions.values(), key=lambda p: (not p.default, p.name))
  return [(partition_label(p), p.name) for p in parts]

def partition(facts, name):
  """The partition chosen (name None: the default), None before the facts came"""
  if facts is None:
    return None
  return facts.partition(name if isinstance(name, str) else None)

def defaults(kind, facts, name):
  """The fields a kind fills in on the partition chosen -> ({nodes, ntasks_per_node, cpus_per_task, gpus_per_node,
  time} as texts, the note's parts: the partition's numbers)"""
  p = partition(facts, name)
  d = templates.defaults(kind, p, (facts.site.get("numa_domains") if facts else 0) or 0)
  values = {key: str(d[key]) for key in FIELDS} | {"time": d["time"]}
  note = []
  if p:
    note.append((f"{p.name}: {p.cpus} CPUs ({p.sockets or '?'} sockets × {p.cores or '?'} cores × {p.threads} threads), "
                 f"{p.gpus} GPUs, {checks.mem_text(p.mem_mb)} per node, at most {checks.time_text(p.max_minutes)}", "dim"))
  return values, note


# ---- the script
def number(text, default):
  try:
    return int(text)
  except (TypeError, ValueError):
    return default

def script(facts, kind, name, account, partition_name, nodes, ntasks_per_node, cpus_per_task, gpus_per_node, time, path, directory):
  """The script of the form's fields (as typed: a number that is none takes its default; account, partition None or
  "": the cluster's default)"""
  return templates.make_script(
    kind, name or NAME, account if isinstance(account, str) else "", partition_name if isinstance(partition_name, str) else "",
    number(nodes, 1), number(ntasks_per_node, 1), number(cpus_per_task, 1), number(gpus_per_node, 0), time or TIME,
    site=facts.site if facts else {}, directory=os.path.dirname(full_path(path, directory)) or directory)


# ---- Create
def create(path, text):
  """(in a worker bound to the tab) The script into its file (full_path's), never over one that exists, and a logs/
  directory next to it (its output goes there). Raises OSError (the file exists, it or logs/ cannot be written: then
  nothing is left, the tab's session ended meanwhile)"""
  try:
    if fs_exists(path):
      raise OSError(f"{path} exists already: pick another name")
    fs_write(path, text, exclusive=True)
    logs = os.path.join(os.path.dirname(path), "logs")
    made = run_cmd(["mkdir", "-p", "--", logs], retry=False)
    if made.returncode != 0:
      run_cmd(["rm", "-f", "--", path], retry=False) # (a script whose output cannot be written: not left behind)
      raise OSError(f"{logs}: {(made.stderr or '').strip()[:300] or f'mkdir ended with {made.returncode}'}")
  except EOFError as e: # (a write that failed, as the others: said where they are, not as slurp's error)
    raise OSError(f"{path}: {e}") from e
