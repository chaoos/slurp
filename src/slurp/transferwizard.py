"""The wizard that sets up a transfer as data, for both frontends (the TUI: TransferWizard and PickPathsScreen in
ui/screens/transfers.py; the web UI: web/transferwizard.py and web/pathpick.py): what its steps offer, ask and refuse,
as functions of plain values (each frontend reads its own controls). What it shares with the list and a transfer's view
is in transferview.py. No Textual, no Rich."""

import re
import unicodedata

from .transfer import model as M


# ---- a draft, before the app takes it (the foundation's part of this module: the app's side checks with it every
# draft a page hands over, ui/webcore_transfers.py; what the wizard's steps offer and ask follows below)
ID = re.compile(r"[0-9A-Za-z_-]{1,64}") # (a transfer's id: in the name of its folder on the cluster and of its job)
# what Slurm takes on a line "#SBATCH --partition=…", "--account=…", "--time=…" of the transfer job's script: one word
PARTITION = re.compile(r"[A-Za-z0-9_.+-]{1,64}(,[A-Za-z0-9_.+-]{1,64})*") # (several: with commas)
ACCOUNT = re.compile(r"[A-Za-z0-9_.+@-]{1,64}")
TIME = re.compile(r"\d{1,6}(-\d{1,2})?(:\d{1,2}){0,2}|[Uu][Nn][Ll][Ii][Mm][Ii][Tt][Ee][Dd]|[Ii][Nn][Ff][Ii][Nn][Ii][Tt][Ee]")
PARTITION_WHY = "the partition of the job: a name as Slurm takes it (letters, digits, _ . + -; several: with commas)"
ACCOUNT_WHY = "the account of the job: a name as Slurm takes it (letters, digits, _ . + - @)"
TIME_WHY = ("the time limit of the job: as Slurm takes it (minutes, hours:minutes:seconds, days-hours, "
            "days-hours:minutes:seconds)")

def has_control(text):
  """Is a character in it that is no text: a line break, a tab, an escape, … (a name, a path, a value that goes on a
  line of a script)"""
  return any(unicodedata.category(ch) in ("Cc", "Cs", "Zl", "Zp") for ch in text)

def place_refusal(partition="", account="", time=""):
  """Why a transfer job cannot be asked for with these ("": it can; each "": not given): they are written on the
  #SBATCH lines of its script, and given to srun"""
  for value, pattern, why in ((partition, PARTITION, PARTITION_WHY), (account, ACCOUNT, ACCOUNT_WHY), (time, TIME, TIME_WHY)):
    if value not in ("", None) and not (isinstance(value, str) and pattern.fullmatch(value)):
      return why
  return ""

def validate_route(route):
  """Why a route is not taken ("": it is one of slurp's): a draft's, or the one a job test or a node check is for"""
  return "" if isinstance(route, str) and route in M.ROUTES else f"the route {str(route)[:40]!r} is not one of slurp's"

def validate(draft):
  """Why a draft is not taken ("": it is). A draft: a Transfer made of what a wizard says so far, not in the store.
  Its id, its route and where it runs are slurp's own values; its name, its endpoints and its paths are text without
  control characters; a transfer job's partition, account and time limit are single words as Slurm takes them
  (place_refusal)"""
  if not isinstance(draft, M.Transfer):
    return "not a transfer"
  if not isinstance(draft.id, str) or not ID.fullmatch(draft.id):
    return "the id of the transfer is not one of slurp's"
  if not isinstance(draft.name, str) or len(draft.name) > 200 or has_control(draft.name):
    return "the name of the transfer: a line of text (no line breaks or control characters, 200 characters)"
  if validate_route(draft.route):
    return validate_route(draft.route)
  if not isinstance(draft.runs_on, str) or draft.runs_on not in M.RUNS_ON:
    return f"{str(draft.runs_on)[:40]!r} is not a place slurp runs a transfer in"
  for ref, what in ((draft.source, "source"), (draft.dest, "destination")):
    if not isinstance(ref, dict):
      return f"the {what} is not an endpoint"
    eid = ref.get("endpoint", "")
    paths = ref.get("paths", []) if ref is draft.source else [ref.get("path", "")]
    if not isinstance(eid, str) or has_control(eid) or not isinstance(paths, list):
      return f"the {what} is not an endpoint"
    if any(not isinstance(p, str) or has_control(p) for p in paths):
      return f"a path of the {what} has a line break or a control character in it"
  if not all(isinstance(d, dict) for d in (draft.options, draft.plan, draft.secrets_to or {})):
    return "the options of the transfer are not options"
  o = draft.options
  if not isinstance(o.get("login", ""), str) or o.get("login", "") not in ("", *M.LOGINS):
    return f"{str(o.get('login'))[:40]!r} is not a way a direct route logs in"
  return place_refusal(o.get("partition", ""), o.get("account", ""), o.get("time", ""))
