"""The wizard that sets up a transfer as data, for both frontends (the TUI: TransferWizard and PickPathsScreen in
ui/screens/transfers.py; the web UI: web/transferwizard.py and web/pathpick.py): what its steps offer, ask and refuse,
as functions of plain values (each frontend reads its own controls). What it shares with the list and a transfer's view
is in transferview.py. No Textual, no Rich."""

import re
import unicodedata

from . import transferview as TV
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


# ---- what the wizard's steps offer, ask and refuse (the wizard's part of this module). Functions of plain values: a
# frontend reads its own controls and hands them over. An end, where a function takes one: end(...) below.
STEPS = ["Source", "Destination", "Options", "Route", "Summary"]
ROUTE_ORDER = ("same-fs", "direct-push", "direct-pull", "relay", "globus", "rclone-here", "rclone-cluster")
RCLONE_KINDS = ("s3", "smb", "webdav")
DEFINED_KINDS = ("globus", *RCLONE_KINDS) # (the endpoints that are no tab: connected once their test passed)
DIRECT = ("direct-push", "direct-pull")
GENERAL_STEPS = ("facts", "paths", "remaining", "globus", "rclone") # (the check's steps above the routes; a route's: on its choice)
KINDS = {"local": "slurp's machine", "tab": "ssh (cluster tab)", "s3": "S3", "globus": "Globus", "smb": "SMB", "webdav": "WebDAV"}

SOURCE_NOTE = ("What to copy: an endpoint (the machine slurp runs on, a cluster tab, …), and one or more files or folders there, or "
               "patterns (/path/to/dir/*.h5: each match). Each is copied into the destination folder under its own name.")
DEST_NOTE = "Where to: an endpoint, and the folder there the sources are copied into (created if it is not there)."
ROUTE_NOTE = ("slurp checks both sides (it changes nothing): what remains to copy, the room on the destination, "
              "and each route, how fast it is. Choose one that passed.")
OPTIONS_NOTE = "How rsync copies: the same at every run."
CHECKSUM_LABEL = ("checksums: compare the contents (every file is read on both sides, at every run, also when "
                  "nothing changed: much slower)")
VERIFY_LABEL = "verify checksums after copying (Globus: each file's checksum compared at both ends)"
COMPRESS_LABEL = "compress (helps on the relay over slow links)"
COMPRESS_NOTE = "(used only on the relay through slurp; on the other routes it would slow rsync down: there it is left out)"
NO_SOURCES = "  nothing yet: Browse… or type a path"
ADD_TIP = "add it to the transfers; it runs when you click Run now"
SAVE_TIP = "keep the changes (nothing starts now)"
NO_ROUTE = "choose a route (also one that did not pass: Run now checks first)"
LOGIN_NOW_TIP = "in a terminal on the cluster that runs rsync: answer what the other cluster asks"
RESUBMIT_LABEL = "submit the next job when the time limit ends"
RUNS_LINE = "when you click Run now (Copy as a command gives the command for scrontab or cron)"
NOTHING_DELETED = "Nothing is deleted on the destination; running it again copies only what is missing or changed."

def end(name, kind, cluster=None, remote=False):
  """An end as the texts and the choices of the route ask it: its endpoint's name and kind; cluster: its tab's name
  (None: its tab is not open, or it is no tab); remote: that tab is a cluster (not this machine)"""
  return {"name": name, "kind": kind, "is_tab": kind in ("tab", "local"), "cluster": cluster, "remote": bool(remote)}

def endpoint_options(rows):
  """The endpoints to pick, rows: (id, name, kind, connected, words) -> [(label, id)]: connected first, this machine
  before the others (what each is, its state)"""
  order = sorted(rows, key=lambda r: (not r[3], r[2] != "local", r[1].lower()))
  return [(f"{name}  ({KINDS.get(kind, kind)}{'' if connected else ': ' + words})", eid) for eid, name, kind, connected, words in order]

def variant(src, dst):
  """What the two ends make of the wizard, each (id, kind, linked: a Globus collection is linked to its tab):
  {"globus_only": an end is a Globus endpoint (only Globus moves it), "globus_possible": both have a collection,
  "rclone_pair": an end is S3, SMB or WebDAV, "rclone_routes": the rclone routes of the pair ([]: none)}, as
  transfer/endpoints.py says of a store"""
  def collection(e):
    return e[1] == "globus" or bool(e[2])
  rclone = [e[1] in RCLONE_KINDS for e in (src, dst)]
  routes = []
  if any(rclone):
    routes = ["rclone-cluster", "rclone-here"] if any(e[0].startswith("tab:") for e in (src, dst)) and not all(rclone) else ["rclone-here"]
  return {"globus_only": "globus" in (src[1], dst[1]), "globus_possible": collection(src) and collection(dst),
          "rclone_pair": any(rclone), "rclone_routes": routes}

def expand(kind, value, home):
  """A path typed for an end (a tab: ~ and relative paths are in its home; Globus: ~ is /~/; S3, SMB, WebDAV: / is
  its root)"""
  from .files import expand_path
  value = value.strip()
  if kind == "globus":
    return "/~/" + value[2:] if value.startswith("~/") else "/~/" if value == "~" else value
  if kind in RCLONE_KINDS:
    return "/" + value.lstrip("/")
  return expand_path(value, home or "/")

def unchanged(editing, side, eid, paths, dest_path):
  """Editing: is the end ("src", "dst") as the transfer has it (its endpoint, its paths)?"""
  from .transfer import endpoints as E
  if editing is None:
    return False
  if side == "src":
    return eid == E.ref_id(editing.source) and list(paths) == list(editing.source.get("paths", []))
  return eid == E.ref_id(editing.dest) and dest_path == editing.dest.get("path", "")

def side_ready(name, kind, state, words, globus_only=False, linked=False, tab_open=True, ready=True):
  """(ok, why not) of an end chosen: an endpoint that is no tab: connected (its test passed); a tab while only Globus
  moves the data: linked to a collection (it need not be connected); a tab: open and connected. name None: none chosen"""
  if name is None:
    return False, "choose an endpoint"
  if kind in DEFINED_KINDS:
    return (True, "") if state == "connected" else (False, f"{name}: {words or state}" + (" (Connect)" if state == "not connected" else ""))
  if globus_only:
    if not linked:
      return False, (f"{name} is not linked to a Globus collection (Endpoints → Globus link…): only Globus moves the data of "
                     "a Globus collection")
    return True, "" # (Globus moves it: the tab need not be connected)
  if not tab_open:
    return False, f"open the tab of {name}"
  if not ready:
    return False, f"connect {name} first"
  return True, ""

def side_state_parts(kind, state, words, is_tab=True, globus_only=False, linked=False):
  """The state line of an end: its mark, what it is, its state (and why); a tab while only Globus moves the data:
  whether it is linked to a collection"""
  mark, style = TV.STATE_MARKS.get(state, ("○", "dim"))
  parts = [(mark, style), (f" {KINDS.get(kind, kind)}: ", ""), (state if state == words or not words else f"{state} ({words})", style)]
  if is_tab and globus_only:
    parts.append(("  · Globus moves the data: " + ("its linked collection" if linked else "it is not linked to a collection (Endpoints → Globus link…)"),
                  "cyan" if linked else "yellow"))
  return parts

def connect_label(kind, state, tab_open=True):
  """The button beside an end that is not connected: "Connect", "Log in", "Edit…" (None: none)"""
  if kind in DEFINED_KINDS:
    if state in ("connected", "connecting"):
      return None
    return ("Edit…" if kind in RCLONE_KINDS and state == "not set up" else
            "Log in" if state in ("not set up", "expired", "needs consent") else "Connect")
  return "Connect" if state == "not connected" and tab_open else None

def offline_note(side):
  """Editing, an end that is not connected: what can be changed meanwhile"""
  return f"  the {'sources' if side == 'src' else 'destination'} can be changed once it is connected; the other steps can be changed now"

# ---- 1: the sources
def typed_source(path):
  """A source typed (expanded already): (None, why it is not taken) for braces that make too many paths, else (how
  many paths it stands for, a note to say or "")"""
  from .transfer import rsync as R
  try:
    many = len(R.braces(path))
  except R.TooMany as e:
    return None, f"{e}: at most {R.MAX_EXPANDED:,}"
  return many, f"{path}: {many:,} paths (its braces expanded)" if many > 1 else ""

def count_paths(wanted):
  """The sources to count -> (expanded: {source: its paths (braces)}, flat: every path once, to count together)"""
  from .transfer import rsync as R
  expanded = {p: R.braces(p) for p in wanted}
  return expanded, list(dict.fromkeys(x for p in wanted for x in expanded[p]))

def merge_counts(wanted, expanded, found):
  """What a count found ({path: count or None}; None: it failed) for each source: its count, None (not there),
  "failed"; a source with braces: the sum of its paths that are there, with how many of them ("paths", "of")"""
  out = {}
  for p in wanted:
    if found is None:
      out[p] = "failed"
      continue
    parts = [found.get(x) for x in expanded[p]]
    if len(parts) == 1:
      out[p] = parts[0]
      continue
    there = [c for c in parts if c]
    total = {k: sum(c[k] for c in there) for k in ("bytes", "files", "dirs", "links")} if there else None
    if total is not None:
      total["paths"], total["of"] = len(there), len(parts)
    out[p] = total
  return out

def count_words(c):
  """What a source holds: its size, files, folders, links (a pattern: its matches; braces: how many paths are there)"""
  words = (f"{c['paths']:,} of {c['of']:,} paths there · " if "of" in c else "") + (
    f"{c['matches']:,} match{'es' if c['matches'] != 1 else ''} · " if "matches" in c else "") + (
    f"{TV.human(c['bytes'])} · {c['files']:,} file{'s' if c['files'] != 1 else ''}")
  if c["dirs"] > 1 or (c["dirs"] == 1 and c["files"] != 1):
    words += f" · {c['dirs']:,} folder{'s' if c['dirs'] != 1 else ''}"
  if c["links"]:
    words += f" · {c['links']:,} link{'s' if c['links'] != 1 else ''}"
  return words

def source_rows(paths, counts, counted=True, globus_only=False, rclone_pair=False):
  """The sources with what each holds -> (rows: [{"path", "text", "style", "counting"}], total: (text, style) of all
  of them, or None: one source, counted). counts: {path: a count, "counting", "failed", None: not there}; counted: its
  tab is there to count them (not: a Globus collection, a bucket, a tab that is not connected)"""
  from .transfer import rsync as R
  rows, total, known = [], {"bytes": 0, "files": 0, "dirs": 0, "links": 0}, True
  for p in paths:
    c = counts.get(p)
    row = {"path": p, "counting": False}
    if not counted:
      row.update(text="not counted here (Globus looks at it when it runs)" if globus_only else
                 "counted at the check (Route)" if rclone_pair else "not counted", style="dim")
      known = False
    elif c == "counting":
      row.update(text="counting …", style="yellow", counting=True)
      known = False
    elif c is None:
      row.update(text="none of its paths is there" if R.has_braces(p) else "nothing matches" if R.is_pattern(p) else "not there", style="red")
    elif c == "failed":
      row.update(text="not counted", style="dim")
      known = False
    else:
      row.update(text=count_words(c), style="cyan")
      for k in total:
        total[k] += c[k]
    rows.append(row)
  if len(paths) > 1 or not known:
    return rows, (count_words(total) + ("" if known else " so far"), "bold cyan" if known else "dim")
  return rows, None

# ---- 2: the destination
def preview_lines(paths, dest_path, name):
  """What goes where ([]: not known yet): a line for each of the first six sources"""
  import os
  from .transfer import rsync as R
  if not paths or not dest_path or name is None:
    return []
  lines = [(f"  {os.path.basename(p)} (each of its {len(R.braces(p)):,} paths)  →  {name}:{dest_path.rstrip('/')}/" if R.has_braces(p) else
            f"  {os.path.basename(p)} (each match)  →  {name}:{dest_path.rstrip('/')}/" if R.is_pattern(p) else
            f"  {os.path.basename(p.rstrip('/'))}  →  {name}:{os.path.join(dest_path, os.path.basename(p.rstrip('/')))}")
           for p in paths[:6]]
  return ["What goes where:", *lines, *(["  …"] if len(paths) > 6 else [])]

# ---- 3: the options
def options_ok(transfers, bwlimit):
  """(ok, why not) of the options typed: files at a time, the speed limit"""
  n = transfers.strip()
  if n and (not n.isdigit() or not 1 <= int(n) <= 64):
    return False, "files at a time: a number from 1 to 64 (or empty)"
  bw = bwlimit.strip()
  if bw:
    try:
      if not 0 < float(bw) < float("inf"): # (nan, inf: no speed)
        raise ValueError
    except ValueError:
      return False, "the speed limit: a number of MB/s (or empty)"
  return True, ""

def options_shown(globus_only, globus_possible, rclone_pair):
  """Which options the ends have: verify (Globus), compress (rsync), transfers (rclone: files at a time), bwlimit"""
  return {"verify": globus_possible and not rclone_pair, "compress": not globus_only and not rclone_pair,
          "transfers": rclone_pair, "bwlimit": not globus_only}

def options_of(route, runs_on, login, checksum=False, compress=False, bwlimit="", verify=True, transfers="",
               partition="", time="", account="", resubmit=True):
  """The options a transfer keeps, of what the wizard's controls say (only those that are set)"""
  o = {"checksum": bool(checksum), "compress": bool(compress) and route == "relay", "bwlimit": bwlimit.strip(),
       "login": login if route in DIRECT and login != "own" else "", "no_verify": route == "globus" and not verify}
  if route == "globus":
    o["bwlimit"] = ""
  if route in ("rclone-here", "rclone-cluster") and transfers.strip().isdigit():
    o["transfers"] = int(transfers.strip())
  if runs_on == "job":
    o.update(partition=partition.strip(), time=time.strip(), account=account.strip(), resubmit=bool(resubmit))
  return {k: v for k, v in o.items() if v not in ("", None, False)}

def estimate_words(plan, route, checksum=False, runs_on=None):
  """The estimate of a route in words (with checksums: their time too), "" while it is not known"""
  from .transfer import plan as P
  info = plan.get("routes", {}).get(route or "", {})
  est = P.estimate(route, plan.get("remaining_bytes"), plan.get("remaining_files"), info.get("rate"),
                   plan.get("total_bytes"), checksum=checksum) if info.get("rate") else info.get("estimate")
  if not est:
    return ""
  size, files = plan.get("remaining_bytes"), plan.get("remaining_files")
  what = f" for {TV.human(size)} in {files} file{'s' if files != 1 else ''}" if size is not None else ""
  return (f"about {P.duration(est[0])} – {P.duration(est[1])}{what}" + (" (with checksums: all of it read on both sides)" if checksum else "")
          + (", plus the time in the queue" if runs_on == "job" else ""))

def checksum_note(plan, route, checksum):
  """With checksums: what each run reads, and about how long ("": without them)"""
  from .transfer import plan as P
  if not checksum:
    return ""
  total = plan.get("total_bytes")
  seconds = P.checksum_seconds(total, plan.get("routes", {}).get(route or "", {}).get("rate"))
  return (f"Each run reads all {TV.human(total)} on both sides to compare them" + (f" (about {P.duration(seconds)})" if seconds else "")
          + ", even when nothing changed; rsync shows no progress meanwhile. Size and time find almost every change.")

# ---- 4: the check and the route
def check_key(src_id, paths, dst_id, dest_path):
  """What a plan is made for: the ends and their paths (not the options, the route or the login)"""
  return src_id, tuple(paths), dst_id, dest_path

def same_check(a, b):
  """Is a check of the transfer a one of b too: the same ends with the same paths (check_key)?"""
  from .transfer import endpoints as E
  def key(t):
    return check_key(E.ref_id(t.source), t.source.get("paths", []), E.ref_id(t.dest), t.dest.get("path", ""))
  return key(a) == key(b)

def check_parts(plan, checking=False, offline=(), spinner=""):
  """The check's general steps as they came (the routes' are on their choices), its error and warnings; then: an end
  that is not connected (editing: not checked again), nothing to copy"""
  general = dict(plan, steps={k: v for k, v in plan.get("steps", {}).items() if k in GENERAL_STEPS})
  parts = TV.plan_parts(general, spinner)
  if checking and not plan.get("steps"):
    parts = [(f" {spinner} starting the check …", "yellow")]
  if offline and not checking:
    parts.append((f" ⓘ Not checked again: {' and '.join(offline)} {'is' if len(offline) == 1 else 'are'} not connected. "
                  "This is what the last check found; Run now checks first.\n", "yellow"))
  if plan.get("done") and plan.get("remaining_bytes") == 0:
    parts.append((" Nothing to copy: the destination has all of it already (a run would only compare).\n", "green"))
  return parts

def shown_routes(globus_only, globus_possible, rclone_routes):
  """The routes the two ends have, in the wizard's order"""
  if rclone_routes:
    return [r for r in ROUTE_ORDER if r in rclone_routes]
  return [r for r in ROUTE_ORDER if (r == "globus" and globus_possible) or (r not in ("globus", "rclone-here", "rclone-cluster") and not globus_only)]

def route_label(route, plan, checking=False, spinner=""):
  """A route's choice as the check found it -> (its label, its state: "checking", "unchecked", "ok" (its speed, its
  estimate), "warn" (only with the temporary key or your login), "bad" (why))"""
  from .transfer import plan as P
  info, name = plan.get("routes", {}).get(route), M.ROUTES[route]
  if info is None:
    return (f"{spinner} {name}: checking …", "checking") if checking else (f"· {name}: not checked", "unchecked")
  if info.get("ok"):
    est = info.get("estimate")
    return (f"✓ {name}" + (f"  {TV.rate_text(info.get('rate'))}" if info.get("rate") else "") + (
      f"  {P.duration(est[0])} – {P.duration(est[1])}" if est else "") + ("  (recommended)" if route == plan.get("recommended") else "")), "ok"
  if info.get("keyable") or info.get("askable"):
    could = " or ".join(w for w, k in (("the temporary key", "keyable"), ("your login", "askable")) if info.get(k))
    return f"! {name}: logs in only with {could} (below) · {info.get('why', '')[:50]}", "warn"
  return f"✗ {name}: {info.get('why', '')[:80]}", "bad"

def route_wanted(plan, editing_route, usable):
  """The route to choose while none is: before the check is done the edited transfer's; then that one if it is among
  those that can be chosen (usable), else the recommended one (None: none)"""
  wanted = editing_route if not plan.get("done") or editing_route in usable else plan.get("recommended")
  return wanted if wanted in usable else None

def job_side(route, src):
  """Which end's cluster runs it (its job, its accounts, its partition): rclone on the cluster: the end that is a tab;
  a pull: the destination; else the source. src: end()"""
  if route == "rclone-cluster":
    return "src" if src["cluster"] is not None and src["is_tab"] else "dst"
  return "dst" if route == "direct-pull" else "src"

def login_names(route, src, dst):
  """(the cluster that runs rsync, the one it logs in to) of a direct route, by name (? where its tab is not open)"""
  client, server = (src, dst) if route == "direct-push" else (dst, src)
  return client["cluster"] or "?", server["cluster"] or "?"

def login_choices(route, info, cn, sn, editing_login=None, strict=False):
  """How a direct route logs in: {"labels": {login: label}, "can": {login: bool}, "default": the one to choose while
  none is (or the one chosen cannot be)}. info: what the check found of the route ({}: not checked); editing_login: the
  edited transfer's, if this is its route; strict: only what the check found possible"""
  checked = bool(info) and "ok" in info
  through = info.get("login") or "own" # (the login the check succeeded with)
  own = bool(info.get("ok")) and through == "own"
  why = (info.get("why") or "")[:70]
  can = {"own": own or not checked or not strict,
         "key": bool(info.get("keyable") or info.get("ok")) or not checked or not strict,
         "you": bool(info.get("askable")) or not checked or not strict}
  labels = {"own": f"{cn} logs in to {sn} by itself (its own keys or settings)" + ("" if own or not checked else f"  ✗ {why}"),
            "key": f"with a temporary key: slurp makes it on {cn}; {sn} allows it for rsync only, for a while",
            "you": f"with your login now: you answer what {sn} asks (a password, a one-time code); not as a transfer job"}
  wanted = editing_login
  if wanted is None or not can[wanted]:
    wanted = ("own" if own else through if info.get("ok") else "key" if info.get("keyable") else
              "you" if info.get("askable") else "own")
  return {"labels": labels, "can": can, "default": wanted}

def login_warning(route, login, info, cn, sn, scope=None):
  """What the login chosen means: the temporary key (scope: the folder rrsync keeps it to), your login ("": by itself)"""
  from .transfer import runner as RN
  if login == "key":
    push = route == "direct-push"
    kept = (f"With rrsync on {sn}, the key may only {'write to' if push else 'read in'} {scope}: nothing else of yours there."
            if info.get("rrsync") and scope else
            f"⚠ {sn} has no rrsync (rsync's script that keeps a key to one folder): the key may run rsync on all your "
            f"files there, reading and writing." if "rrsync" in info else "")
    return (f"⚠ slurp makes a key pair on {cn} (in the run's folder, readable only by you; it never leaves {cn}) "
            f"and adds its public half to {sn}:~/.ssh/authorized_keys: rsync only, no shell, no forwarding, "
            f"expiring after some hours; slurp removes it when the run ends. {kept} Anyone who can read your "
            f"files on {cn} could use it until then. Some sites forbid this, or ignore the file (certificates only). "
            "slurp never copies your own keys or passwords to a cluster.")
  if login == "you":
    return (f"You answer what {sn} asks in a terminal on {cn} (slurp keeps no password or code). The connection "
            f"then stays open on that login node of {cn} until {RN.PERSIST} unused (Disconnect closes it at once); "
            f"rsync runs on that node and goes through it. Meanwhile root on {cn}, and your own programs on that "
            "node, could use it too. A transfer job cannot (it runs without you); a repeated run needs your login "
            "again once it has closed.")
  return ""

def login_open_parts(info):
  """Your login: is it open, as the check found -> (text, style)"""
  if info.get("ok") and info.get("login") == "you":
    return "✓ open (the check logged in through it)", "green"
  return "not open yet: Log in now (or later: Establish connection, Run now does it first)", "yellow"

def runs_choices(route, info, login, has_partition, editing_route=None, editing_runs_on=None, current=None):
  """Where a route can run -> ([kinds], the one to choose). info: the check's of the route (its "runs_on", where it
  found some, replaces the usual); has_partition: the site of the cluster that runs it has a transfer partition;
  login "you": not as a job; editing_route, editing_runs_on: the edited transfer's (its own stays a choice where its
  tab is not there to say); current: the one chosen now"""
  runs = (["slurp"] if route in ("relay", "rclone-here") else ["globus"] if route == "globus" else
          ["detached"] + (["job"] if has_partition else []))
  runs = list(info.get("runs_on") or runs)
  if login == "you": # (a transfer job runs without you: it cannot use your login)
    runs = [r for r in runs if r != "job"] or ["detached"]
  found = route == "rclone-cluster" and info.get("runs_on") # (where the check found rclone: only there, e.g. only as a job)
  if not found and editing_route is not None and route == editing_route and editing_runs_on not in runs:
    runs = [*runs, editing_runs_on] # (not checked: its tab is not there to say whether its site has a transfer partition)
  current = current or (editing_runs_on if editing_route is not None else None)
  if current not in runs:
    current = "job" if "job" in runs else runs[0]
  return runs, current

def runs_label(kind, route):
  """A choice of where it runs"""
  if kind == "slurp" and route == "rclone-here":
    return "on slurp's machine (stops when slurp quits; Continue goes on, a half-copied file starts over)"
  return {"slurp": "in slurp (stops when slurp quits; Continue goes on)",
          "detached": "detached on the cluster's login node (goes on without slurp)",
          "job": "as a transfer job (Slurm; goes on without slurp)",
          "globus": "at Globus (goes on without slurp; Pause cancels the task, Continue submits a new one)"}[kind]

def route_note(route, login, src, dst):
  """A sentence about the route chosen ("": none). src, dst: end()"""
  if route == "relay":
    return ("The bytes pass through the machine slurp runs on: its connections to both clusters set the speed."
            if src["cluster"] is not None and src["remote"] and dst["cluster"] is not None and dst["remote"] else
            "One end is the machine slurp runs on: this is a direct copy over slurp's SSH session.")
  if route in DIRECT:
    return f"rsync runs on {login_names(route, src, dst)[0]} and logs in to the other cluster ({M.LOGINS[login].split(' (')[0]})."
  if route == "same-fs":
    return f"Both see the same filesystem: rsync runs on {src['cluster'] or '?'}, no network."
  if route == "globus":
    return (f"Globus moves the data from {src['name']} to {dst['name']} itself: not through the machine slurp "
            "runs on. What is there already is skipped (by time and size; with checksums: by content).")
  if route == "rclone-here":
    tab = next((e for e in (src, dst) if e["is_tab"] and e["cluster"] is not None and e["remote"]), None)
    if tab is not None:
      return (f"rclone copies on the machine slurp runs on and reaches {tab['name']} over slurp's SSH session (sftp, no new login): "
              f"for a cluster without rclone. The data passes that machine (its connections set the speed). What is "
              "there already is skipped (size and time); nothing is deleted on the destination.")
    return ("rclone copies on the machine slurp runs on: the data passes it (its connection sets the speed). What is there already "
            "is skipped (size and time; with checksums: the hash); nothing is deleted on the destination.")
  if route == "rclone-cluster":
    return f"rclone copies on {(src if job_side(route, src) == 'src' else dst)['name']}, between its files and the bucket: not through the machine slurp runs on."
  return ""

def secrets_texts(route, src, dst):
  """rclone on a cluster needs the secrets of the endpoint there -> (the checkbox's label, the warning), None: this
  route needs none"""
  if route != "rclone-cluster":
    return None
  tab, s3 = ((src, dst) if job_side(route, src) == "src" else (dst, src))
  tab, s3 = tab["name"], s3["name"]
  return (f"Send the secrets of {s3} to {tab} for each run",
          f"⚠ rclone on {tab} needs the secrets of {s3} (its keys, password or token). For each run they are written to the run's folder there "
          "(~/.cache/slurp/transfers/…, readable only by you), read when the run starts and deleted at once "
          f"(and when it ends, in any case). Root and the administrators of {tab} could read them meanwhile. "
          "Without it: choose a route through the machine slurp runs on, where one is possible.")

def job_test_key(route, runs_on, partition, time, account):
  """What an sbatch --test-only is for (None: no transfer job)"""
  if runs_on != "job" or route is None:
    return None
  return route, partition.strip(), time.strip(), account.strip()

JOB_TESTING = "testing the job script (sbatch --test-only) …"

def job_test_parts(state, words, spinner=""):
  """The result of sbatch --test-only: state "running", True, False (None: none) -> (text, style), text "": nothing"""
  mark, style = {"running": (spinner, "yellow"), True: ("✓ sbatch --test-only:", "green"),
                 False: ("✗ sbatch --test-only:", "red"), None: ("", "")}[state]
  return (f"{mark} {words}", style) if words else ("", "")

def node_check_key(route, runs_on, info, partition, account):
  """What a node check is for: a direct route or rclone on the cluster, as a transfer job, that passed the check
  (None: none)"""
  if route not in ("direct-push", "direct-pull", "rclone-cluster") or runs_on != "job" or not info.get("ok"):
    return None
  return route, partition.strip(), account.strip()

def node_checking(route, partition):
  return f"checking {'rclone on' if route == 'rclone-cluster' else 'the login from'} a node of {partition} (srun) …"

def node_check_parts(key, state, words, spinner=""):
  """The result of the node check: state "running", True, False, None (no node free: not checked) -> (text, style)"""
  if key is not None and not key[1]:
    state, words = None, f"no partition: {'rclone' if key[0] == 'rclone-cluster' else 'the login'} is not checked on a node of it"
  mark, style = {"running": (spinner, "yellow"), True: ("✓", "green"), False: ("✗", "red"), None: ("ⓘ", "dim")}[state]
  return (f"{mark} {words}", style) if words else ("", "")

def how_ok(route, info, login, runs_on, secrets, time, account, client_name=None, client_accounts=None,
           job_test=None, node_check=None, strict=False):
  """(ok, why not) of the route step once a route is chosen. login: of a direct route (else "own"); secrets: agreed
  to send them (rclone on the cluster); time, account: the job's; client_name, client_accounts: the cluster that runs
  the job (None: its tab is not open) and your accounts there; strict: the route, the job test ((state, words)) and the
  node check ((partition, state, words)) must have passed too (not asked: Run now checks first)"""
  if route is None:
    return False, "choose a route"
  if strict and not info.get("ok") and not (info.get("keyable") and login == "key") and not (info.get("askable") and login == "you"):
    could = [w for w, k in (("the temporary key", "keyable"), ("your login now", "askable")) if info.get(k)]
    return False, ("choose how it logs in: " + " or ".join(could)) if could else "this route did not pass the check"
  if login == "you" and runs_on == "job":
    return False, "a transfer job cannot use your login (it runs without you)"
  if route == "rclone-cluster" and not secrets:
    return False, "agree to send the secrets of the endpoint to the cluster (or choose another route)"
  if runs_on is None:
    return False, "where it runs"
  if runs_on == "job" and not time.strip():
    return False, "the time limit of the job"
  if runs_on == "job" and not account.strip() and client_name is not None and client_accounts:
    return False, f"the account of the job (one of yours on {client_name})" # (the job is charged to one of them)
  if runs_on == "job" and strict and job_test is not None:
    state, words = job_test
    if state == "running":
      return False, "testing the job script (sbatch --test-only)"
    if state is False:
      return False, f"sbatch --test-only: {words}"
  if strict and node_check is not None:
    partition, state, words = node_check
    if state == "running":
      return False, f"checking {'rclone on' if route == 'rclone-cluster' else 'the login from'} a node of {partition}"
    if state is False:
      return False, words
  return True, ""

# ---- the steps
def source_ok(side, paths):
  """(ok, why not) of step 1: side: its end's (ok, why)"""
  if not side[0]:
    return side
  return bool(paths), "" if paths else "add what to copy"

def dest_ok(side, dest_path):
  if not side[0]:
    return side
  return bool(dest_path.strip()), "" if dest_path.strip() else "the destination folder"

def reachable(step, shown, editing, oks):
  """A step can be gone to when every step before it is complete; editing: every step. oks: (ok, why) of the steps"""
  return editing or step == shown or all(ok for ok, _ in oks[:step])

def incomplete(oks):
  """The first step that is not complete: "3 Route: why" ("" when all are)"""
  for i, (ok, why) in enumerate(oks[:len(STEPS) - 1]):
    if not ok:
      return f"{i + 1} {STEPS[i]}: {why}"
  return ""

def step_tip(step, shown, can, oks):
  """The tooltip of a step's button (None: the one shown)"""
  if step == shown:
    return None
  return "go to this step" if can else f"first: {next((why for ok, why in oks[:step] if not ok), '') or 'the steps before'}"

# ---- the transfer of what the wizard says
def end_ref(eid, name, kind, tab=None, **more):
  """A transfer's end for an endpoint as data (endpoints.ref_of: a tab with its tab reference, to find it again;
  tab: model.tab_ref of its tab, None: not open)"""
  ref = {"endpoint": eid, "name": name, **more}
  if kind == "tab" and tab is not None:
    ref["tab"] = tab
  elif kind == "local":
    ref["tab"] = {"destination": None, "name": name}
  return ref

def draft(tid, source, dest, editing=None, route=None, login="own"):
  """A transfer of what the wizard says so far (its id stays). source, dest: its ends' references; editing: the
  transfer it changes (its runs and its state stay its); route, login: those chosen, if any"""
  paths = source.get("paths", [])
  t = M.Transfer(tid, editing.name if editing else M.default_name(paths, source.get("tab") or {"name": source.get("name")},
                                                                  dest.get("tab") or {"name": dest.get("name")}), source, dest)
  if editing:
    for key in ("runs", "log", "created", "progress", "state", "message", "errors", "secrets_to"):
      setattr(t, key, getattr(editing, key))
  if route:
    t.route = route
    if route in DIRECT and login != "own":
      t.options = {"login": login}
  return t

def secrets_to(route, agreed, source, dest):
  """Where the secrets of an endpoint go for each run: {the tab's destination: [the endpoint's id]} for rclone on the
  cluster, once agreed; else {}"""
  from .transfer import endpoints as E
  if route != "rclone-cluster" or not agreed:
    return {}
  tab, s3 = (source, dest) if E.is_tab(E.ref_id(source)) else (dest, source)
  return {(tab.get("tab") or {}).get("destination") or "": [E.ref_id(s3)]}

def build(t, name, route, runs_on, options, plan, agreed):
  """The draft t as the transfer to add or save: its name (empty: the draft's), the route, where it runs, the
  options, the plan of the check, the secrets agreed to"""
  t.name = name.strip() or t.name
  t.route, t.runs_on = route, runs_on
  t.options, t.plan = options, dict(plan)
  t.secrets_to = secrets_to(route, agreed, t.source, t.dest)
  return t

def route_passed(info, login):
  """Did the route pass its check, with the login chosen (the key where only the key can, your login where only it)"""
  return bool(info.get("ok") or (info.get("keyable") and login == "key") or (info.get("askable") and login == "you"))

def summary(t, plan, src_name, dst_name, client_name="", rsync_client="?", pack=None):
  """The summary of the transfer built -> (rows: [(label, value, style)], tail: parts: what happens if slurp closes,
  the check's warnings, a route that did not pass, what a run never does, the Globus hint). client_name: the cluster
  that runs it ("": its tab is not open), pack: its site pack; rsync_client: the one that runs rsync (a direct route)"""
  from .transfer import plan as P
  info = plan.get("routes", {}).get(t.route, {})
  est = info.get("estimate")
  rows = [("From", f"{src_name}  " + ", ".join(t.source.get("paths", [])), ""), ("To", f"{dst_name}  {t.dest.get('path', '')}", "")]
  if plan.get("remaining_bytes") is not None:
    rows.append(("Moves", f"{TV.human(plan['remaining_bytes'])} in {plan.get('remaining_files', '?')} files"
                 + (f" (of {TV.human(plan.get('total_bytes'))})" if plan.get("total_bytes") else ""), ""))
  runs = M.RUNS_ON.get(t.runs_on, "?")
  if t.runs_on == "job":
    runs += (f" ({t.options.get('partition') or 'the default partition'}, {t.options.get('time')}"
             + (", then the next one" if t.options.get("resubmit") else "") + ")")
  rows.append(("Route", f"{M.ROUTES[t.route]}, {runs}", ""))
  if t.options.get("checksum"):
    est = P.estimate(t.route, plan.get("remaining_bytes"), plan.get("remaining_files"), info.get("rate"),
                     plan.get("total_bytes"), checksum=True)
  rows.append(("Estimate", (f"{P.duration(est[0])} – {P.duration(est[1])}" if est else "Globus says how far it is as it runs" if t.route == "globus" else "?")
               + (" (plus the time it waits in the queue)" if t.runs_on == "job" else "")
               + (" (with checksums: all of it is read on both sides)" if t.options.get("checksum") else ""), ""))
  rows.append(("Runs", RUNS_LINE, ""))
  if t.secrets_to:
    rows.append(("Secrets", f"the secrets of the endpoint go to {next(iter(t.secrets_to))} for each run (deleted when it starts)", "yellow"))
  login = M.login_of(t)
  if t.route in DIRECT:
    rows.append(("Login", f"{rsync_client} logs in " + M.LOGINS[login].split(" (")[0], "yellow" if login != "own" else ""))
  opts = [w for k, w in (("checksum", "checksums"), ("compress", "compressed"), ("no_verify", "no checksum verification")) if t.options.get(k)]
  if t.options.get("transfers"):
    opts.append(f"{t.options['transfers']} files at a time")
  if t.options.get("bwlimit"):
    opts.append(f"at most {t.options['bwlimit']} MB/s")
  rows.append(("Options", ", ".join(opts) or "—", ""))
  tail = [("\nIf slurp closes: ", "bold"), (TV.if_slurp_closes(t, client_name, "", pack) + "\n", "")]
  tail += [(f"⚠ {w}\n", "yellow") for w in plan.get("warnings", [])]
  if not route_passed(info, login):
    why = info.get("why") or ("its check is not done" if info == {} else "")
    tail.append((f"⚠ {M.ROUTES.get(t.route, t.route)} did not pass the check" + (f" ({why})" if why else "")
                 + ": Run now checks again first, and runs only if it passes.\n", "bold yellow"))
  tail.append((f"\n{NOTHING_DELETED}\n", "dim"))
  g = TV.globus_parts(plan)
  if g:
    tail += [("\n", ""), *g]
  return rows, tail


# ---- picking paths (the TUI's PickPathsScreen, the web's web/pathpick.py)
# New folder… on a tab: made, and shown to be writable (a marker written and deleted in it)
MAKE_FOLDER = 'mkdir -p -- "$1" || exit 1\nf="$1/.slurp-test-$$"\n{ : > "$f"; } 2>/dev/null || { echo "$1 cannot be written" >&2; exit 1; }\nrm -f -- "$f"\n'
PATTERN_PLACEHOLDER = "or a pattern in this folder: *.h5, run_??.out, step_[0-9]*.log (the list shows its matches)"
PATTERN_TIP = "its matches are copied, each into the destination folder (as cp does)"
NEW_FOLDER_PLACEHOLDER = "the name of the new folder (in the folder shown)"
NEW_FOLDER_TIP = "a new folder in the one shown, then into it"
PATH_TIP = "a folder: Enter goes there (~: your home)"
BAD_FOLDER_NAME = "a folder's name: no / in it, not . or .."
NO_MAKER = "this place cannot make folders here: type the path (the run makes it)"
TOPS = ("/", "/~/", "/~") # (no folder above: the root, a Globus home)

def pick_title(name, multi):
  return f"Choose what to copy from {name}" if multi else f"Choose the destination folder on {name}"

def pick_start(start, home, lister=False):
  """Where a picker starts: where it is told, else the tab's home (a collection's: /~/), else the root"""
  return start or ("/~/" if lister else home) or "/"

def pick_pattern(text):
  """The pattern typed ("" when none, or one with a / in it)"""
  text = (text or "").strip()
  return text if text and "/" not in text else ""

def pick_full(path, name):
  import os
  return os.path.join(path, name) if path != "/" else "/" + name

def pick_parent(path):
  """The folder above (None: there is none)"""
  import os
  return None if path in TOPS else os.path.dirname(path.rstrip("/")) or "/"

def pick_where(path, lister=False):
  """The folder as it is named once listed (a Globus home: as Globus names it, with its slash)"""
  return path.rstrip("/") + "/" if lister and path.startswith("/~") else path

def pick_typed(value, home, lister=False):
  """A path typed in the picker's field (a tab: ~ and relative paths in its home; a collection: as typed, empty: its home)"""
  from .files import expand_path
  return (value.strip() or "/~/") if lister else expand_path(value, home or "/")

def pick_entries(entries, made, where, now=0.0):
  """The entries listed, with the folders made here that the listing does not have (S3 keeps no empty folders)"""
  import os
  names = {e["name"] for e in entries}
  for path in sorted(made):
    parent, name = os.path.split(path.rstrip("/"))
    if (parent or "/") == (where.rstrip("/") or "/") and name not in names:
      entries = [*entries, {"name": name, "dir": True, "size": 0, "mtime": now}]
      names.add(name)
  return entries

def pick_shown(entries, pattern=""):
  """The entries shown: those the pattern matches (all without one), folders first, by name"""
  import fnmatch
  shown = [e for e in entries if not pattern or fnmatch.fnmatchcase(e["name"], pattern)]
  return sorted(shown, key=lambda e: (not e["dir"], e["name"].lower()))

def pick_up_row(path, pattern=""):
  """Is the row ".." shown (not at the root, not while a pattern filters)"""
  return path != "/" and not pattern

def pick_mtime(entry):
  from datetime import datetime
  return datetime.fromtimestamp(entry["mtime"]).strftime("%Y-%m-%d %H:%M")

def pick_status(path, marked, pattern, shown, multi, hint_multi, hint_single):
  """The picker's status line: the folder, how many are marked, how to go on (a frontend's hints); a pattern: its
  matches"""
  if pattern:
    return f"{path}/{pattern}: {shown} match{'es' if shown != 1 else ''} (shown)"
  return f"{path} · {marked} marked · {hint_multi}" if multi else f"{path} · {hint_single}"

def folder_name_ok(name):
  return bool(name) and "/" not in name and name not in (".", "..")

def made_note(path, note=""):
  """What is said once a folder is made -> (message, seconds)"""
  return f"{path} created, and can be written" + (f" ({note})" if note else ""), 8 if note else 4
