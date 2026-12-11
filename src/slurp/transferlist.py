"""The list of transfers and the Transfers tab as data, for both frontends (the TUI: ui/screens/transfers.py and
ui/transfers_tab.py; the web UI: web/transfers.py and web/transferlist.py): the list's columns, its sort, its rows, its
summary, the note of the transfer chosen, the tab's label and whether the tab is there, and what the actions on a
transfer ask and refuse (Pause of a transfer job, Continue, Run now, Edit…, Delete). Texts as parts [(text, style)]
with style names and icon names (transferview.py). No Textual, no Rich: what both show is decided here once.

Where a text names a key of the TUI, the frontend passes its own words (HINTS: the TUI's; the web UI names its
controls)."""

from . import transferview as TV
from .transfer import model as M, plan as P
from .transfer.manager import CHECKED, CHECKED_DELETE, RUNNING, VERIFIED, VERIFIED_SAVE

COLUMNS = [("name", "Name"), ("from", "From"), ("to", "To"), ("how", "Route"), ("state", "State"), ("progress", "Progress"),
           ("rate", "Rate"), ("left", "Left"), ("when", "Last run")]
# (sorting the list by a column: a click on its header; again: the other way. Under way first, then waiting, …)
STATE_ORDER = ["running", "starting", "pausing", "queued", "checking", "waiting", "paused", "failed", "done-errors", "done", "new"]
SORT_FIRST_DOWN = ("progress", "rate", "when") # (these first from the most: the fastest, the latest)

# what the TUI's texts say about its keys and buttons; the web UI gives its own
HINTS = {"summary": " · Enter: its details · p pause, c continue, s run now, e edit, Del delete", "tabs": " (+)"}

NO_TRANSFERS = "No transfers. New transfer sets one up: from one tab to another, checked first, with an estimate."


# ---- the sort
def sort_key(column):
  """The key of a transfer for sorting the list by a column (none: as they were made)"""
  def percent(t):
    p = TV.shown_percent(t)
    return -1 if p is None else p
  keys = {
    "name": lambda t: t.name.lower(),
    "from": lambda t: (t.source_name.lower(), (t.source.get("paths") or [""])[0]),
    "to": lambda t: (t.dest_name.lower(), t.dest.get("path", "")),
    "how": lambda t: TV.route_text(t).lower(),
    "state": lambda t: STATE_ORDER.index(t.state) if t.state in STATE_ORDER else len(STATE_ORDER),
    "progress": percent,
    "rate": lambda t: (t.progress.get("rate") or 0) if t.state == "running" else 0,
    "left": lambda t: t.progress.get("eta") if t.state == "running" and t.progress.get("eta") else float("inf"),
    "when": lambda t: t.runs[-1]["ended"] if t.runs else 0,
  }
  key = keys.get(column, lambda t: t.created)
  return lambda t: (key(t), t.created) # (equal: in the order they were made)

def next_sort(column, order):
  """The order after a click on a column's header: sorted by it; the column it is sorted by: the other way.
  order: (column, reverse) as it is"""
  current, reverse = order
  return (column, not reverse) if column == current else (column, column in SORT_FIRST_DOWN)

def header_label(key, label, column, reverse):
  """A column's header: ▲ (ascending) or ▼ (descending) after the label of the one the list is sorted by"""
  return label + ((" ▼" if reverse else " ▲") if key == column else "")

def kept_sort():
  """(column, reverse) the list was sorted by last, kept in the config (no column: in the order the transfers were
  made)"""
  from .config import load_config
  saved = load_config().get("transfer_sort") or {}
  return saved.get("column") or "", bool(saved.get("reverse"))

def ordered(transfers, order=("", False)):
  """The transfers in the order (column, reverse) of the list"""
  column, reverse = order
  return sorted(transfers, key=sort_key(column), reverse=reverse) if column else list(transfers)


# ---- the rows
def list_rows(transfers, ends, order=("", False)):
  """The rows of the list, in its order: each {"id", and by column: "name", "from", "to", "state": parts; "how",
  "rate", "left", "when": texts; "progress": the percent to draw as a bar (None: no bar); "comparing": its run
  compares the files (a spinner and the word instead of the bar)}. ends(t) -> (source, destination): its ends as plain
  data (transferview.end_data)"""
  rows = []
  for t in ordered(transfers, order):
    src, dst = ends(t)
    p = t.progress
    running = t.state == "running"
    last = t.runs[-1] if t.runs else None
    rows.append({
      "id": t.id, "name": [(t.name, "bold")],
      "from": TV.end_parts(src, t.source_name, t.source.get("paths", [])),
      "to": TV.end_parts(dst, t.dest_name, [t.dest.get("path", "")]),
      "how": TV.route_text(t), "state": TV.state_parts(t),
      "comparing": running and p.get("phase") == "comparing", "progress": TV.shown_percent(t),
      "rate": TV.rate_text(p.get("rate")) if running else "",
      "left": P.duration(p.get("eta")) if running and p.get("eta") else "",
      "when": f"{TV.when_text(last['ended'])} {M.STATES.get(last['result'], last['result'])}" if last else ""})
  return rows

def summary(transfers, hint=HINTS["summary"]):
  """Above the list: how many transfers, how many of them run; hint: what the frontend says about its controls"""
  running = sum(t.state == "running" for t in transfers)
  return f"{len(transfers)} transfer{'s' if len(transfers) != 1 else ''}" + (f", {running} running" if running else "") + hint

def note_parts(t):
  """Under the list, about the transfer chosen (None: there is none): its name, its state and why (it waits, it
  failed), then its paths in full"""
  if t is None:
    return [(NO_TRANSFERS, "dim")]
  return [(t.name, "bold"), (": ", ""), *TV.state_parts(t), *([(f" · {t.message}", "")] if t.message else []),
          (f"\n{t.source_name}:{', '.join(t.source.get('paths', []))}  →  {t.dest_name}:{t.dest.get('path', '')}", "dim")]


# ---- the tab
def tab_label(transfers):
  """The label of the Transfers tab: how many run (and how far the one that runs is), else how many wait"""
  running = sum(t.state in ("running", "starting", "pausing") for t in transfers)
  waiting = sum(t.state in ("queued", "waiting") for t in transfers)
  parts = [TV.icon_part("transfer"), ("Transfers", "")]
  if running:
    pcts = [t.progress.get("percent") for t in transfers if t.state == "running" and t.progress.get("percent") is not None]
    parts.append((f" · {running} running" + (f" · {pcts[0]:.0f} %" if len(pcts) == 1 else ""), "bold"))
  elif waiting:
    parts.append((f" · {waiting} waiting", ""))
  return parts

def no_snapshot():
  """What a frontend beside the app reads of the transfers (the web UI's pages: one snapshot, ui/webcore_transfers.py
  says what is in it), before the first one is built: no transfers"""
  return {"wanted": False, "label": tab_label([]), "footer": "", "order": (), "reloaded": 0.0, "in_tui": False,
          "transfers": {}, "endpoints": None, "kinds": None}

def tab_wanted(transfers, definitions):
  """The Transfers tab is there while transfers or defined endpoints exist (a view that shows its endpoints keeps it)"""
  return bool(transfers or definitions)

def no_tabs(hint=HINTS["tabs"]):
  """What New transfer says without a cluster tab; hint: how the frontend opens one"""
  return "open the tabs of the clusters first" + hint


# ---- the actions on a transfer: what they ask, what they refuse
def pause_question(t, client_name):
  """Pause cancels a transfer job: asked first -> (title, message, the button's label); None: paused at once.
  client_name: the cluster that runs it (manager.client_cluster)"""
  if not (t.runs_on == "job" and t.run.get("job") and t.active):
    return None
  return ("Pause the transfer job?",
          f"Pausing cancels Slurm job {t.run['job']} on {client_name or '?'}. It loses its place in the queue "
          "and the time it used. Files already copied stay.\n\nContinue submits a new job, which waits in the queue again.",
          "Pause")

def can_pause(t):
  """Pause: a run under way, or one that waits for its tabs (it no longer waits)"""
  return t.active or t.state == "waiting"

def can_continue(t):
  """Only a paused transfer continues (the run goes on where it stopped); one that ended runs anew with Run now"""
  return t.state == "paused"

def can_run_now(t, verifying=False):
  """Run now: not while a run is under way, or waits for its tabs, nor (verifying: the manager's, a snapshot's entry
  says it) while a Verify of it goes on"""
  return not (t.active or t.state == "waiting" or verifying)

def run_refusal(t, verifying=False):
  """Why a run cannot start now though none is under way (Run now, Continue): "" (it can), or a Verify of it goes on
  (any view's): it compares the two sides as they are"""
  return VERIFIED if verifying and not (t.active or t.state == "waiting") else ""

def needs_login(t):
  """A direct route with your login now: Run now opens it first, if it is not open (not a transfer job: it runs
  without you)"""
  return t.route in TV.DIRECT and M.login_of(t) == "you" and t.runs_on != "job"

def edit_refusal(t, checking=False, verifying=False):
  """Why Edit… cannot be now ("": it can). checking, verifying: a check, a Verify of it is under way (the manager's
  checking and verifying; a snapshot's entry says them): its result is for the settings as they are"""
  return RUNNING if t.active else CHECKED if checking else VERIFIED_SAVE if verifying else ""

def delete_refusal(t, checking=False, verifying=False):
  """Why Delete cannot be now ("": it can, after its question). checking, verifying: as edit_refusal's (Run now's
  check ends with a run, a Verify says its result)"""
  return "pause it first" if t.active else CHECKED_DELETE if checking else VERIFIED if verifying else ""

def delete_question(t):
  """(title, message, the button's label) of Delete"""
  return ("Delete the transfer?", f"{t.name}: its settings and its history go away. The files on both sides stay as they are.",
          "Delete")
