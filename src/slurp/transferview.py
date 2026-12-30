"""A transfer as data, for both frontends (the TUI: ui/screens/transfers.py; the web UI: web/transfer*.py): the words
and styles of its state, its route and where it runs, how far it is, its ends, the picture of how its data flows, the
steps of its check, what happens if slurp closes, an endpoint's state. What the list, a transfer's view, the wizard and
the endpoints share; the list's own is in transferlist.py, the wizard's in transferwizard.py, the endpoints' in
endpointview.py. Then a transfer's own view: its state in big, in sync?, the cards of its endpoints and where a click
on a path leads, what Run now waits for, your login of a direct route, its buttons (when each shows, its tooltip), its
progress, its check's routes, its runs and one run, the login terminal's texts. No Textual, no Rich: what both show is
decided here once.

Texts come as parts [(text, style)] with style names (Rich's: "bold green", "dim", …), which each frontend draws its
own way. An icon is a part (its name, "icon" or "icon <style>"): the frontend puts its own glyph there (with_icons:
the TUI's icon set, the web UI's plain symbols).

The functions take a Transfer (the manager's, or a copy of it) and plain values. An end of a transfer, where its tab
matters, is plain data too (end_data: made once from the tab, where the tab may be read), never a cluster."""

import textwrap
from datetime import datetime, timedelta

import humanize

from .cluster.remote import HEALTH_STYLES, connection_health
from .transfer import endpoints as E, model as M, plan as P, rsync as R, runner as RN

STATE_STYLES = {"running": "bold green", "starting": "green", "queued": "cyan", "waiting": "yellow", "pausing": "yellow",
                "paused": "yellow", "done": "green", "done-errors": "bold yellow", "failed": "bold red",
                "checking": "cyan", "new": "dim", "interrupted": "yellow"}
STATE_ICONS = {"running": "running", "starting": "running", "queued": "pending", "waiting": "pending", "pausing": "suspended",
               "paused": "suspended", "done": "completed", "done-errors": "completed",
               "failed": "failed", "new": "pending", "checking": "pending"}
ROUTE_SHORT = {"local": "on slurp's machine", "same-fs": "same filesystem", "direct-push": "direct", "direct-pull": "direct (pull)",
               "relay": "relay", "globus": "", "rclone-here": "on slurp's machine", "rclone-cluster": "on the cluster"}
TOOLS = {"globus": "Globus", "rclone-here": "rclone", "rclone-cluster": "rclone"} # (what moves the data; the others: rsync)
RUNS_SHORT = {"slurp": "in slurp", "detached": "login node", "job": "transfer job", "globus": "at Globus"}
RUNS_WHERE = {"slurp": "", "detached": "on the login node", "job": "as a transfer job"}
STORE_KINDS = {"s3": "S3", "smb": "SMB share", "webdav": "WebDAV"}
DIRECT = ("direct-push", "direct-pull")


# ---- parts
def icon_part(name, style=""):
  """The icon of a concept (resources/icons.py: its name) as a part, drawn in a style"""
  return name, f"icon {style}".strip()

def with_icons(parts, icon):
  """The parts with each icon drawn: icon(name) -> its glyph ("": none, the part goes), a space after it"""
  out = []
  for text, style in parts:
    if style == "icon" or style.startswith("icon "):
      glyph = icon(text)
      if glyph:
        out.append((f"{glyph} ", style[5:]))
    else:
      out.append((text, style))
  return out

def plain(parts):
  """The text of parts (its icons: left out)"""
  return "".join(text for text, style in parts if style != "icon" and not style.startswith("icon "))

def cells(text):
  """The columns a text takes (a wide character: two), as the terminal counts them"""
  try:
    from rich.cells import cell_len
  except ImportError:
    return len(text)
  return cell_len(text)


# ---- a transfer: its state, how far it is, its route
def when_text(epoch):
  """A moment, short: 14:05 today, yesterday 02:00, else the date"""
  if not epoch:
    return "—"
  moment, today = datetime.fromtimestamp(epoch), datetime.now().date()
  if moment.date() == today:
    return moment.strftime("%H:%M")
  if moment.date() == today - timedelta(days=1):
    return moment.strftime("yesterday %H:%M")
  return moment.strftime("%Y-%m-%d %H:%M")

def state_parts(t):
  """A transfer's state: its icon and its words, in its style"""
  style, name = STATE_STYLES.get(t.state, ""), STATE_ICONS.get(t.state, "")
  return ([icon_part(name, style)] if name else []) + [(M.STATES.get(t.state, t.state), style)]

def shown_percent(t):
  """How far a transfer is, as shown (None: no bar): done is 100 % (also when its run did not know its total, e.g.
  nothing was left to copy)"""
  if t.state == "done":
    return 100.0
  p = t.progress.get("percent")
  return p if p is not None and t.state in ("running", "pausing", "paused", "done-errors", "failed", "waiting") else None

def human(n):
  return humanize.naturalsize(n or 0, binary=True)

def rate_text(rate):
  return f"{human(rate)}/s" if rate else ""

def route_text(t):
  return how_text(t.route, t.runs_on, relayed(t))

def relayed(t):
  """rclone here with a cluster tab as an end: it reaches the cluster over slurp's SSH, the data passes this machine"""
  return t.route == "rclone-here" and any(E.ref_id(ref).startswith("tab:") for ref in (t.source, t.dest))

def how_text(route, runs_on, relay=False):
  """The tool, the route and where it runs, short: rsync · relay · in slurp, rclone · on the cluster · transfer job;
  relay: rclone here reaching a cluster over slurp's SSH: rclone · relay · in slurp"""
  return " · ".join(w for w in (TOOLS.get(route, "rsync"), "relay" if relay else ROUTE_SHORT.get(route, route),
                                RUNS_SHORT.get(runs_on, runs_on)) if w)


# ---- its ends
def end_data(cluster):
  """An end of a transfer as plain data, from its tab (manager.ends; None: its tab is not open, or the end is no tab:
  None): its name, its dot (mark, style) as its connection is now, remote (a cluster; not: this machine)"""
  if cluster is None:
    return None
  name = getattr(cluster, "name", "")
  if not cluster.destination:
    return {"name": name, "mark": "⌂", "style": "green", "remote": False}
  c = cluster.connection
  if c is not None and c.ready:
    return {"name": name, "mark": "●", "style": HEALTH_STYLES[connection_health(c)[0]], "remote": True}
  return {"name": name, "mark": "◌" if c is not None and c.state == "connecting" else "○", "style": "dim", "remote": True}

def dot_parts(end):
  """(mark, style) of an end: ● connected (in the colour of its connection's health), ◌ connecting, ○ not connected
  (this machine: ⌂; None, its tab is not open: ✕)"""
  return ("✕", "red") if end is None else (end["mark"], end["style"])

def short_path(path, width=34):
  """A long path shortened in its middle, at its slashes: /very/long/…/in/its/path (its start and its end stay)"""
  if cells(path) <= width:
    return path
  parts = path.split("/")
  tail, head = [], []
  room = width - 2 # (the "/…" between)
  for part in reversed(parts[1:]): # (the end first: the name says most; then as much of the start as fits)
    if cells("/".join([part, *tail])) > room * 0.6 and tail:
      break
    tail.insert(0, part)
  rest = room - cells("/".join(tail))
  for part in parts[:len(parts) - len(tail)]:
    if cells("/".join([*head, part])) > rest:
      break
    head.append(part)
  out = "/".join(head) + "/…/" + "/".join(tail) if head and head != [""] else "…/" + "/".join(tail)
  if cells(out) > width: # (one long name: its end)
    out = "…" + path[-(width - 1):]
  return out

def end_parts(end, name, paths, width=34):
  """An end with its path (the first of several: +n), for the list: its dot, its name, the path shortened"""
  first = paths[0] if paths else ""
  more = f" +{len(paths) - 1}" if len(paths) > 1 else ""
  return [dot_parts(end), (f" {name}:", ""), (short_path(first, width - len(more)), "cyan"), (more, "dim")]


# ---- how the data flows: boxes and arrows
MOVERS = {"slurp": "⇄", "Globus": "☁", "rclone": "⇄"} # (the box between the ends, where there is one: what passes the data)

def login_parts(route, login, src_name, dst_name, scope=None):
  """Under the flow of a direct route: how the one that runs rsync logs in to the other (the key, your login); []: by
  itself"""
  client, server = (src_name, dst_name) if route == "direct-push" else (dst_name, src_name)
  if login == "key":
    return [icon_part("key", "bold"), ("slurp ", "bold"), ("── temporary key ──▶ ", "bold yellow"), (server, "bold"),
            (f": its public half, for rsync only{' in ' + scope if scope else ''}, until the run ends; "
             f"its private half is made on {client} and stays there", "")]
  if login == "you":
    return [icon_part("key", "bold"), ("you ", "bold"), ("── password, code ──▶ ", "bold yellow"), (server, "bold"),
            (f", typed in a terminal on {client}; its connection stays open there (slurp keeps nothing)", "")]
  return []

def flow(route, runs_on, src, dst, src_name, dst_name, job="", src_kind="", dst_kind="", login="", scope=None):
  """How the data flows, as data: {"boxes": the source, what passes the data between two ends (slurp's relay between
  two clusters, Globus, rclone here), the destination: each {"kind": "tab" | "collection" | "mover", "mark", "style"
  (of the mark), "name", "caption": what runs there}; "arrows": between them, what each says (push, pull, relay, the
  same filesystem); "login": the parts of how a direct route logs in ([]: by itself)}. src, dst: the ends (end_data;
  None: a tab that is not open, or an end that is no tab); src_kind, dst_kind: the kinds of ends that are no tab
  (s3, smb, webdav). flow_lines draws it in characters"""
  src_store, dst_store = STORE_KINDS.get(src_kind, "storage"), STORE_KINDS.get(dst_kind, "storage")
  where = f"transfer job {job}" if job and runs_on == "job" else RUNS_WHERE.get(runs_on, "")
  def rsync(extra=""):
    return "rsync" + (f" {extra}" if extra else "") + (f" ({where})" if where else "")
  def tab(end, name, caption):
    mark, style = dot_parts(end)
    return {"kind": "tab", "mark": mark, "style": style, "name": name, "caption": caption}
  def collection(name, caption):
    return {"kind": "collection", "mark": "◆", "style": "cyan", "name": name, "caption": caption}
  def mover(name, caption):
    return {"kind": "mover", "mark": MOVERS[name], "style": "bold cyan", "name": name, "caption": caption}
  def end(e, name, caption): # (of an rclone route: an end that is no tab is a store)
    return tab(e, name, caption) if e is not None else collection(name, caption)
  two_clusters = src is not None and dst is not None and src["remote"] and dst["remote"]
  if route == "globus":
    boxes = [collection(src_name, "a Globus collection"), mover("Globus", "moves the data (not through the machine slurp runs on)"),
             collection(dst_name, "a Globus collection")]
    arrows = ["Globus", "Globus"]
  elif route == "rclone-here": # (an end that is no tab: S3, an SMB share, WebDAV; a cluster: over slurp's SSH)
    def here(e, store):
      return store if e is None else "sftp over slurp's SSH" if e["remote"] else "slurp's machine"
    boxes = [end(src, src_name, here(src, src_store)), mover("rclone", "on slurp's machine: the data passes it"),
             end(dst, dst_name, here(dst, dst_store))]
    arrows = ["rclone", "rclone"]
  elif route == "rclone-cluster":
    there = f"rclone{' (' + where + ')' if where else ''}"
    boxes = [end(src, src_name, there if src is not None else src_store), end(dst, dst_name, dst_store if dst is None else there)]
    arrows = ["push" if src is not None else "pull"]
  elif route == "relay" and two_clusters:
    boxes = [tab(src, src_name, "rsync (sends)"), mover("slurp", "passes the bytes"), tab(dst, dst_name, "rsync server (receives)")]
    arrows = ["relay", "relay"]
  elif route == "relay":
    boxes = [tab(src, src_name, "rsync (sends)"), tab(dst, dst_name, "rsync server (receives)")]
    arrows = ["over slurp's SSH"]
  elif route == "direct-push":
    how = {"key": " with the temporary key", "you": " with your login"}.get(login, "")
    boxes = [tab(src, src_name, rsync(f"logs in to {dst_name}{how}")), tab(dst, dst_name, "rsync server (receives)")]
    arrows = ["push" + {"key": " · key", "you": " · your login"}.get(login, "")]
  elif route == "direct-pull":
    how = {"key": " with the temporary key", "you": " with your login"}.get(login, "")
    boxes = [tab(src, src_name, "rsync server (sends)"), tab(dst, dst_name, rsync(f"logs in to {src_name}{how}"))]
    arrows = ["pull" + {"key": " · key", "you": " · your login"}.get(login, "")]
  else: # (same-fs)
    boxes = [tab(src, src_name, rsync("folder to folder")), tab(dst, dst_name, "the same filesystem: no network")]
    arrows = ["same filesystem"]
  return {"boxes": boxes, "arrows": arrows,
          "login": login_parts(route, login, src_name, dst_name, scope) if route in DIRECT and login in ("key", "you") else []}

def box_label(box):
  """What a box of the flow says, as parts: its mark and its name"""
  if box["kind"] == "mover":
    return [(f"{box['mark']} {box['name']}", box["style"])]
  return [(box["mark"], box["style"]), (" ", ""), (box["name"], "bold")]

def flow_lines(flow, moving=None, rate=None, measuring=False, estimate=None):
  """A flow drawn in characters (a fixed-width font): lines of parts. The boxes side by side, on each arrow what it
  says, under it the bandwidth measured (rate; measuring: not yet), under each box what runs there, then how a direct
  route logs in, then the estimate (a line of words). moving: a frame number while it runs (a dot moves along the
  arrows)"""
  drawn = []
  for box in flow["boxes"]:
    label = box_label(box)
    inner = cells(plain(label)) + 2
    caption = textwrap.wrap(box["caption"], max(22, inner + 2)) # (a few short lines: the boxes stay close)
    drawn.append((label, inner, max([inner + 2, *map(cells, caption)]), caption, box["kind"] == "mover"))
  rows = max(len(c[3]) for c in drawn)
  arrows = flow["arrows"]
  speed = rate_text(rate) if rate else "measuring …" if measuring else ""
  arrow_widths = [max(cells(a) + 4, cells(speed) + 4, 10) for a in arrows]
  lines = [[] for _ in range(3 + rows)]
  for i, (label, inner, wide, caption, between) in enumerate(drawn):
    pad = wide - inner - 2
    left, right = pad // 2, pad - pad // 2
    style = "cyan" if between else ""
    lines[0].append((" " * left + "┌" + "─" * inner + "┐" + " " * right, style))
    lines[1].append((" " * left + "│ ", style))
    lines[1].extend(label)
    lines[1].append((" │" + " " * right, style))
    lines[2].append((" " * left + "└" + "─" * inner + "┘" + " " * right, style))
    for r in range(rows):
      words = caption[r] if r < len(caption) else ""
      cpad = wide - cells(words)
      lines[3 + r].append((" " * (cpad // 2) + words + " " * (cpad - cpad // 2), "dim"))
    if i < len(arrows):
      w, name = arrow_widths[i], arrows[i]
      npad = w - cells(name)
      lines[0].append((" " * (npad // 2) + name + " " * (npad - npad // 2), "italic"))
      shaft = ["─"] * (w - 3)
      if moving is not None and shaft:
        shaft[moving % len(shaft)] = "●"
      lines[1].append((" " + "".join(shaft) + "▶ ", "bold green" if moving is not None else ""))
      spad = w - cells(speed)
      lines[2].append((" " * (spad // 2) + speed + " " * (spad - spad // 2), "bold cyan" if rate else "dim"))
      for line in lines[3:]:
        line.append((" " * w, ""))
  lines = [_rstrip(line) for line in lines]
  if flow["login"]:
    lines.append(list(flow["login"]))
  if estimate:
    lines.append([("⏱ ", "bold"), (estimate, "bold")])
  return lines

def _rstrip(parts):
  """A line of parts without the blanks at its end"""
  out = list(parts)
  while out and not out[-1][0].rstrip():
    out.pop()
  if out:
    out[-1] = (out[-1][0].rstrip(), out[-1][1])
  return out


# ---- if slurp closes
def if_slurp_closes(t, client_name="", host="", pack=None):
  """What happens to a transfer when slurp ends (the details and the wizard say it). client_name: the cluster that runs
  it (manager.client_cluster), host: its login node; pack: that cluster's site pack"""
  pack = pack or {}
  if t.runs_on == "globus":
    return ("Globus runs it: it goes on when slurp ends, and slurp shows it again at the next start. Pause cancels the "
            "task (Globus has no pause); Continue submits a new one, which skips what is there already.")
  if t.runs_on == "slurp":
    from .links import holder
    terminal = " A closed terminal does not matter: slurp keeps running in its session holder." if holder.under_holder() else ""
    return ("It runs through slurp: when slurp quits, the run stops and shows paused (slurp ended); Continue at the "
            "next start picks it up where it stopped." + terminal)
  if t.runs_on == "detached":
    limits = f" Note: {pack['login_node_limits']}" if pack.get("login_node_limits") else (
      " Some sites end long processes on login nodes; a transfer job is safer there.")
    return (f"It runs on {client_name}{' (' + host + ')' if host else ''}, detached from slurp: it goes on when slurp "
            "ends, and slurp shows its progress again at the next start." + limits)
  resubmit = (" When its time limit ends, slurp submits the next job once it sees that (slurp must run then; "
              "else at its next start)." if t.options.get("resubmit") else
              " When its time limit ends, the transfer stops (Continue submits a new job).")
  return f"It runs as a Slurm job on {client_name}: it goes on when slurp ends, and slurp shows it again at the next start." + resubmit


# ---- its check
STEP_STATE = {"running": ("…", "yellow"), "ok": ("✓", "green"), "bad": ("✗", "red"), "warn": ("!", "yellow"), "info": ("ⓘ", "dim")}
STEP_ORDER = ["facts", "paths", "same-fs", "remaining", "relay", "direct-push", "direct-pull", "globus", "rclone"]

def plan_parts(plan, spinner=""):
  """The steps of a check, as they came: a line each, its mark first (spinner: the mark of one that runs), then the
  check's error and its warnings"""
  parts = []
  for name in [n for n in STEP_ORDER if n in plan.get("steps", {})]:
    step = plan["steps"][name]
    mark, style = STEP_STATE.get(step["state"], ("·", ""))
    if step["state"] == "running" and spinner:
      mark = spinner
    parts += [(f" {mark} ", style), (step["text"] + "\n", "")]
  if plan.get("error"):
    parts.append((f" ✗ {plan['error']}\n", "red"))
  for w in plan.get("warnings", []):
    parts.append((f" ⚠ {w}\n", "yellow"))
  return parts

def globus_parts(plan):
  """What the check says about Globus for these ends ([]: nothing)"""
  g = plan.get("globus")
  return [("ⓘ " + g["text"], "bold cyan" if g.get("strong") else "cyan")] if g else []


# ---- an endpoint's state
STATE_MARKS = {"connected": ("●", "green"), "connecting": ("◌", "yellow"), "needs you": ("◌", "bold yellow"),
               "not connected": ("○", "dim"), "not set up": ("○", "yellow"), "failed": ("✗", "red"), "expired": ("◌", "yellow"), "needs consent": ("◌", "yellow"),
               "tab not open": ("✕", "red")}

def endpoint_state_parts(state, words=""):
  """An endpoint's state with its mark, and its words (why it failed, its round trip, …)"""
  mark, style = STATE_MARKS.get(state, ("○", "dim"))
  said = state if not words or words == state else f"{state} · {words}"
  return [(mark, style), (" ", ""), (said, style if state != "connected" else "")]


# ---- a transfer's view (the TUI's TransferScreen, the web UI's web/transferview.py): its state in big, its head
DELETED = "This transfer was deleted."
STATUS_BORDER = {"running": "green", "starting": "green", "queued": "cyan", "checking": "cyan",
                 "waiting": "yellow", "pausing": "yellow", "paused": "yellow", "done": "green", "done-errors": "orange",
                 "failed": "red", "new": "grey"} # (the colour of the status box's border; none of them: grey)

def status_parts(t, spinner=""):
  """The state of a transfer in big, with what it means now: its icon (a frontend without one for it: its own mark),
  its word, then what goes on"""
  p = t.progress or {}
  style = STATE_STYLES.get(t.state, "bold")
  last = t.runs[-1] if t.runs else None
  if t.state == "running":
    if p.get("phase") == "comparing":
      more = f"{spinner} comparing the files of both sides"
    else:
      more = (f"{p['percent']:.0f} %" if p.get("percent") is not None else "") + (f" · {rate_text(p.get('rate'))}" if p.get("rate") else "") + (
        f" · {P.duration(p['eta'])} left" if p.get("eta") else "")
  elif t.state in ("starting", "pausing", "checking"):
    more = f"{spinner} {t.message}" if t.message else spinner
  elif t.state == "paused":
    more = "Continue goes on where it stopped" + (f" ({t.message})" if t.message and t.message != "paused" else "")
  elif t.state in ("done", "done-errors", "failed"):
    more = (f"{when_text(last['ended'])}" if last else "") + (f": {t.message}" if t.message else "")
  elif t.state == "new":
    more = t.message or "Run now starts it"
  else: # (queued, waiting)
    more = t.message
  return [icon_part(STATE_ICONS.get(t.state, ""), style), (M.STATES.get(t.state, t.state).upper(), style), ("  " + more if more else "", "")]

def head_parts(t):
  """Under it: its name, its state, why"""
  return [(t.name, "bold"), ("  ", ""), *state_parts(t), *([(f" · {t.message}", "")] if t.message else [])]


# ---- in sync?
def sync_state(t):
  """In sync? From the newer of the last check and the last run that ended well: ("yes" | "no" | "unknown", words)"""
  plan = t.plan or {}
  checked = plan.get("done") and plan.get("remaining_bytes") is not None and not plan.get("error")
  checked_at = plan.get("ended") or plan.get("started") or 0
  last = next((r for r in reversed(t.runs) if r["result"] in ("done", "done-errors")), None)
  if last is not None and (not checked or last["ended"] >= checked_at):
    if last["result"] == "done":
      return "yes", f"as of the last run ({when_text(last['ended'])}): it copied all there was"
    return "no", (f"the last run ({when_text(last['ended'])}) could not copy {last.get('error_count') or 'some'} "
                  "files (its errors)")
  if checked:
    files, size = plan.get("remaining_files") or 0, plan.get("remaining_bytes") or 0
    if not files and not size:
      return "yes", f"as of the check ({when_text(checked_at)}): nothing to copy"
    return "no", f"as of the check ({when_text(checked_at)}): {human(size)} in {files} file{'s' if files != 1 else ''} to copy"
  return "unknown", "not checked yet, and no run ended well: Check again (below) finds out"

SYNC_LOOK = {"yes": ("● in sync", "bold green"), "no": ("● not in sync", "bold yellow"), "unknown": ("○ in sync?", "bold dim")}

def sync_parts(t, checking=False, spinner=""):
  """The box In sync?; checking: a check of it is under way (the manager's checking)"""
  if checking:
    return [(f"{spinner} checking …", "bold cyan"), ("  what remains, both sides, the routes", "")]
  state, words = sync_state(t)
  mark, style = SYNC_LOOK[state]
  return [(mark, style), (f"  {words}" + ("; the source may have changed since" if state == "yes" else ""), "")]


# ---- its endpoints: the cards, what Run now waits for
CARD_BUTTONS = {"not connected": "Connect", "needs you": "Log in in its tab", "tab not open": "Open its tab", "failed": "Connect",
                "expired": "Log in", "needs consent": "Log in"} # (not set up: Log in (Globus), Edit… (the others))

def card_parts(t, side, e):
  """The card of an endpoint (side: "src", "dst"; e: the endpoint as it is now: {"name", "kind", "where", "state",
  "words", "is_tab"}): what it is, its state, each a line (its paths follow: card_paths)"""
  parts = [("Source" if side == "src" else "Destination", "bold"), ("  ", ""), *endpoint_state_parts(e["state"], e["words"]), ("\n", ""),
           (e["name"], "bold"), (f" ({E.KINDS.get(e['kind'], e['kind'])})", ""),
           (f" · {e['where']}" if e["where"] and e["kind"] != "local" else "", "dim"), ("\n", "")]
  if t.route == "globus" and e["is_tab"]:
    parts.append(("Globus moves it (the tab need not be connected)\n", "cyan"))
  return parts

def card_paths(t, side):
  """[(path, index)] of a card: a source's paths (their index), the destination (-1): each a link (path_target)"""
  return [(p, i) for i, p in enumerate(t.source.get("paths", []))] if side == "src" else [(t.dest.get("path", ""), -1)]

def card_button(t, e):
  """The label of the button that fits the endpoint's state (Connect, Log in in its tab, Open its tab, Log in,
  Edit…); None: no button (connected, connecting, this machine, a tab of a Globus transfer)"""
  label = "Log in" if e["state"] == "not set up" and e["kind"] == "globus" else "Edit…" if e["state"] == "not set up" else CARD_BUTTONS.get(e["state"])
  return label if label is not None and e["kind"] != "local" and not (t.route == "globus" and e["is_tab"]) else None

def waits_for(t, ends, secrets_agreed=True, logged_in=True):
  """What Run now waits for, in words ("connect jedi", "log in to Globus"; []: nothing); a Globus transfer needs no
  tab. ends: its endpoints as they are now ({"name", "kind", "state", "words", "connected"}); secrets_agreed (rclone
  on the cluster): the user agreed to send the endpoint's secrets there; logged_in (Globus): to Globus"""
  if t.route in ("rclone-here", "rclone-cluster"):
    out = []
    for e in ends:
      if e["kind"] in E.RCLONE_KINDS and not e["connected"]:
        out.append(f"{e['name']}: {e['words']} (Edit…)" if e["state"] == "not set up" else f"connect {e['name']}")
      elif e["kind"] == "tab" and not e["connected"]: # (rclone here reaches a tab over its SSH session: it too)
        out.append(f"connect {e['name']}")
    if t.route == "rclone-cluster" and not secrets_agreed:
      out.append("agree to send the secrets of the endpoint to the cluster (Edit…, Route)")
    return out
  if t.route == "globus":
    out = [] if logged_in else ["log in to Globus"]
    for e in ends:
      if e["kind"] == "globus" and not e["connected"] and logged_in:
        out.append(f"connect {e['name']}" if e["state"] not in ("expired", "needs consent") else f"log in to Globus again ({e['name']}: {e['state']})")
    return out
  return [f"connect {e['name']}" for e in ends if not e["connected"]]


# ---- a click on a path of a card
GLOBUS_FILES = "https://app.globus.org/file-manager?origin_id={collection}&origin_path={folder}"

def path_target(t, index, kind="", settings=None, tab_open=True):
  """Where a click on a path leads (index: a source's, -1: the destination): ("copy", its address) for an S3, SMB or
  WebDAV endpoint, ("url", its folder in Globus's web app) for a Globus endpoint, ("closed", the tab's name) for a tab
  that is not open, else ("tab", the path: to open in the tab of its cluster; braces: the first of its paths); None:
  no such path. kind, settings: of the end's defined endpoint ("": a tab, this machine)"""
  if index < 0:
    path, name = t.dest.get("path", ""), t.dest_name
  else:
    paths = t.source.get("paths", [])
    if index >= len(paths):
      return None
    path, name = R.braces(paths[index])[0], t.source_name
  if kind in E.RCLONE_KINDS:
    import types
    from .transfer import rclone as RC
    return "copy", RC.address(types.SimpleNamespace(kind=kind, settings=settings or {}), path)
  if kind == "globus":
    import os
    from urllib.parse import quote
    folder = path if index < 0 else os.path.dirname(path.rstrip("/")) # (a source: the folder it is in)
    return "url", GLOBUS_FILES.format(collection=(settings or {}).get("collection") or None, folder=quote(folder or "/~/"))
  return ("tab", path) if tab_open else ("closed", name)

def tab_closed(name):
  return f"the tab {name} is not open"

def path_place(path, shown):
  """(a worker, with the tab's connection) Where a path of a transfer opens in the tab of its cluster: ("path", it,
  "") in its view (a folder, a file that can be shown: shown(path)), or ("dir", a folder, what it is searched for): a
  pattern (*.log): its folder searched for it; a file that cannot be shown: its folder searched for it; a path that is
  not there (yet: a destination): the nearest folder that is. OSError: the cluster gives no answer"""
  import os
  import re
  from .cluster.remote import fs_kind
  folder, name = os.path.dirname(path.rstrip("/")) or "/", os.path.basename(path.rstrip("/"))
  if re.search(r"[*?\[]", name):
    return "dir", folder, name
  kind = fs_kind(path)
  if kind == "dir" or kind == "file" and shown(path):
    return "path", path, ""
  if kind:
    return "dir", folder, name
  while folder not in ("/", "") and fs_kind(folder) != "dir":
    folder = os.path.dirname(folder)
  return "dir", folder or "/", ""

def path_notice(path, where, search):
  """What is said when a path opens as a folder that is not it ("": nothing: its own folder)"""
  import os
  if search or where != os.path.normpath(path):
    return f"{path}: " + (f"its folder, searched for {search}" if search else f"not there (yet): {where}")
  return ""


# ---- its route, under the picture of the flow; your login of a direct route
def flow_of(t, src, dst, src_kind="", dst_kind=""):
  """The flow of a transfer (flow: src, dst as end_data; the kinds of ends that are no tab), with how its direct
  route logs in"""
  login = M.login_of(t) if t.route in DIRECT else ""
  rr = ((t.plan.get("routes") or {}).get(t.route) or {}).get("rrsync")
  return flow(t.route, t.runs_on, src, dst, t.source_name, t.dest_name, t.run.get("job", ""), src_kind, dst_kind, login,
              RN.key_scope(t, t.route) if login == "key" and rr else None)

def route_lines(t):
  """Under the flow: [(a line, its style)]: the route and where it runs (its job, its task), where its secrets go"""
  words = f"{M.ROUTES.get(t.route, t.route)}, {M.RUNS_ON.get(t.runs_on, t.runs_on)}"
  if t.run.get("job"):
    words += f", job {t.run['job']}"
  if t.run.get("task"):
    words += f", task {t.run['task']}"
  if t.route in ("globus", "rclone-cluster"):
    words += " · not through the machine slurp runs on"
  lines = [(words, "dim")]
  if t.secrets_to:
    lines.append((f"the secrets of the endpoint go to {next(iter(t.secrets_to))} for each run (read and deleted when it starts)", "yellow"))
  return lines

def your_login(t, known):
  """Your login of a direct route, as it is known: known = ((open, the login node) or (None, why), when asked) or None
  (not asked yet: the manager's logins) -> {"applies": it is such a route, "open": True, False, None (not known),
  "line": (its line under the flow, its style) or None}; Establish connection shows while it applies and is not known
  to be open, Disconnect while it is"""
  if not (t.route in DIRECT and M.login_of(t) == "you" and t.runs_on != "job"):
    return {"applies": False, "open": None, "line": None}
  state = known[0] if known else (None, "")
  client, server = (t.source_name, t.dest_name) if t.route == "direct-push" else (t.dest_name, t.source_name)
  if state[0]:
    line = f"your login {client} → {server}: open on {state[1] or client} (until {RN.PERSIST} unused)", "green"
  elif state[0] is False:
    line = f"your login {client} → {server}: not open · Establish connection (Run now does it first)", "yellow"
  else:
    line = f"your login {client} → {server}: " + (f"not known ({state[1][:80]})" if state[1] else "asking …"), "dim"
  return {"applies": True, "open": state[0], "line": line}


# ---- its buttons: when each shows, when it is disabled, what its tooltip says (the terminal's name its keys)
TIPS = {"pause": "stop the run; Continue goes on", "resume": "a new run: it goes on where it stopped", "run": "a run now",
        "login": "your login to the other cluster, in a terminal (a password, a code): Run now does it first if needed",
        "logout": "close your login to the other cluster", "edit": "its settings, in the wizard",
        "job": "the job window of its transfer job", "reload": "ask again now: its run on the cluster or at Globus, its endpoints",
        "verify": "rclone check: is everything of the sources on the destination, the same? (it copies nothing)",
        "copy": "the command of a run, to put into scrontab or cron by hand", "delete": "its settings and history (not the files)",
        "runs": "all its runs: when, how long, how they ended (a click on one: its details)",
        "recheck": "check it again as it is set up: what remains (in sync?), both sides, the routes and their speed",
        "run-job": "the job window of this run's transfer job"}
KEYS = {"pause": "p", "resume": "c", "run": "s", "edit": "e", "reload": "r"} # (the terminal's)
VERIFYING_TIP = "its Verify goes on: after it" # (Run now, Continue: no run while the two sides are compared)

def tip(name, keys=False):
  """A button's tooltip; keys: with the terminal's key for it"""
  return TIPS[name] + (f" ({KEYS[name]})" if keys and name in KEYS else "")

def buttons(t, waits=(), checking=False, verifying=False, login=None):
  """The buttons of a transfer's view, by its state: {name: {"shown", "enabled", "tip"}} for pause, resume, run,
  login (Establish connection), logout (Disconnect), edit, job (Its job), reload, verify, copy, delete, runs, recheck
  (Check again). waits: what Run now waits for (waits_for); checking, verifying: a check, a Verify of it under way
  (no run starts while a Verify goes on: Run now and Continue wait for it);
  login: your_login's answer. Edit… and Delete are never disabled: they say why not (transferlist.edit_refusal,
  delete_refusal)"""
  login = login or {"applies": False, "open": None}
  def button(shown=True, enabled=True, tip_=None, name=None):
    return {"shown": bool(shown), "enabled": bool(enabled), "tip": tip_ or TIPS[name]}
  active, waiting = t.active, t.state == "waiting"
  return {
    "pause": button(active or waiting, name="pause"),
    "resume": button(t.state == "paused", not verifying, VERIFYING_TIP if verifying else None, name="resume"),
    "run": button(not (active or waiting), not (waits or verifying),
                  ("first " + " and ".join(waits)) if waits else VERIFYING_TIP if verifying else None, name="run"),
    "login": button(login["applies"] and login["open"] is not True, name="login"),
    "logout": button(login["applies"] and login["open"] is True, name="logout"),
    "edit": button(name="edit"),
    "job": button(t.run.get("job") or (t.runs and t.runs[-1].get("job")), name="job"),
    "reload": button(name="reload"),
    "verify": button(t.route == "rclone-here", not (active or verifying or waits), name="verify"),
    "copy": button(name="copy"),
    "delete": button(name="delete"),
    "runs": button(True, t.runs, name="runs"),
    "recheck": button(True, not (checking or active), "a run is under way: after it" if active else "checking …" if checking else None, name="recheck"),
  }


# ---- its job
def job_of(t, jid=""):
  """The job a transfer's Its job opens: of its run under way, else of its last run that had one ("": none)"""
  return jid or t.run.get("job") or next((r.get("job") for r in reversed(t.runs) if r.get("job")), "")

def job_tab_closed(jid):
  return f"job {jid}: its tab is closed"

def job_not_connected(jid, cluster):
  return f"job {jid}: connect {cluster} first"

def job_unknown(jid, cluster):
  return f"job {jid} is not known to Slurm on {cluster} (any more)"


# ---- its progress, what it does now
def progress_view(t):
  """(the bar's percent or None: no bar; the words beside it: how much of how much, how fast, how long, the files,
  the errors; before a run: what the check found to copy)"""
  p = t.progress
  percent = shown_percent(t) if t.state == "done" else p.get("percent")
  if percent is not None:
    percent = max(0.0, min(100.0, percent))
  parts = []
  if p.get("percent") is not None or p.get("bytes") or t.state == "done":
    total = p.get("total")
    parts.append((f"{human(p.get('bytes'))}" + (f" of {human(total)}" if total else ""), ""))
    if t.state == "running":
      if p.get("rate"):
        parts.append((f" · {rate_text(p['rate'])}", ""))
      if p.get("transport") and t.route == "relay":
        parts.append((f" (through slurp {rate_text(p['transport'])})", "dim"))
      if p.get("eta"):
        parts.append((f" · {P.duration(p['eta'])} left", "bold"))
    files = p.get("files") or 0
    if files or p.get("files_total"):
      parts.append((f" · {files} files" + (f" of {p['files_total']}" if p.get("files_total") else ""), ""))
    if p.get("errors"):
      parts.append((f" · {p['errors']} errors", "yellow"))
  elif t.plan.get("remaining_bytes") is not None:
    parts.append((f"To copy: {human(t.plan['remaining_bytes'])} in {t.plan.get('remaining_files', '?')} files (at the check)", "dim"))
  return percent, parts

def current_parts(t, spinner="", now=None):
  """What a run does now: rsync compares the files of both sides (for how long, with checksums: about how long), or
  the file it copies; []: nothing to say"""
  import time
  p = t.progress
  if t.state == "running" and p.get("phase") == "comparing":
    started = t.run.get("started") or time.time()
    words = "rsync compares the files of both sides" + (
      f" by their contents (checksums): it reads all {human(t.plan.get('total_bytes'))} on both sides, also when "
      "nothing changed" if t.options.get("checksum") else "")
    seconds = P.checksum_seconds(t.plan.get("total_bytes"), (t.plan.get("routes", {}).get(t.route) or {}).get("rate")) if t.options.get("checksum") else None
    return [(f"{spinner} {words}; for {P.duration((now or time.time()) - started)}" + (f" (about {P.duration(seconds)} expected)" if seconds else "")
             + ". Progress comes with the files it copies.", "yellow")]
  return [(f"now: {p['current']}", "dim")] if t.state == "running" and p.get("current") else []

def rates(history):
  """[(time, bytes per second)] from the progress history ([[time, bytes]])"""
  out = []
  for (t0, b0), (t1, b1) in zip(history, history[1:]):
    if t1 > t0:
      out.append((t1, max(b1 - b0, 0) / (t1 - t0)))
  return out

def errors_text(t, last=30):
  """The errors of the last run (rsync's, rclone's about single files): its last lines ("": none)"""
  return "\n".join((t.errors or [])[-last:])

def log_text(t, last=25):
  """Its log: the last events, a line each"""
  return "\n".join(f"{datetime.fromtimestamp(ts).strftime('%m-%d %H:%M:%S')}  {text}" for ts, text in t.log[-last:])


# ---- its check
def routes_parts(plan):
  """The routes a check found: a line each (in columns, for a fixed-width font): possible or not, its speed, the
  estimate, the one recommended; one that failed: why, and which login could"""
  parts = []
  routes = plan.get("routes", {})
  for route in ("same-fs", "direct-push", "direct-pull", "relay"):
    info = routes.get(route)
    if info is None:
      continue
    rec = route == plan.get("recommended")
    est = info.get("estimate")
    line = f" {'●' if rec else '○'} {M.ROUTES[route]:28}"
    if info.get("ok"):
      parts += [(line, "bold" if rec else ""), (f" ✓ {rate_text(info.get('rate')) or 'speed ?':>12}  ", ""),
                (f"{P.duration(est[0])} – {P.duration(est[1])}" if est else "no estimate", "bold" if rec else ""),
                ("  (recommended)\n" if rec else "\n", "green")]
    else:
      could = " or ".join(w for w, k in (("the temporary key", "keyable"), ("your login", "askable")) if info.get(k))
      parts += [(line, "dim"), (f" ✗ {info.get('why', '')[:90]}" + (f"  ({could} could)" if could else "") + "\n", "dim")]
  return parts

def check_parts(t, checking=False, spinner=""):
  """The check of a transfer: its steps (plan_parts; checking: a running one's mark is the spinner), when it was
  checked, its routes"""
  parts = plan_parts(t.plan, spinner if checking else "") if t.plan.get("steps") else [("no check", "dim")]
  if t.plan.get("ended") and not checking:
    parts.append((f" checked {when_text(t.plan['ended'])}\n", "dim"))
  if t.plan.get("routes"):
    parts += routes_parts(t.plan)
  return parts


# ---- its runs: the field, the list, one run
RUN_GONE = "This run is no longer in the history."
RUNS_HINT = " · Enter or a click: the details of a run" # (the terminal's)

def runs_label(t):
  """The Runs field: how many times it ran, how they ended, the last one"""
  if not t.runs:
    return "never ran yet"
  counts = {}
  for r in t.runs:
    counts[r["result"]] = counts.get(r["result"], 0) + 1
  parts = ", ".join(f"{n} {M.STATES.get(k, k)}" for k, n in sorted(counts.items(), key=lambda kv: -kv[1]))
  last = t.runs[-1]
  shown = f" (the last {len(t.runs)}: {parts})" if t.run_count > len(t.runs) else f" ({parts})"
  return (f"ran {t.run_count} time{'s' if t.run_count != 1 else ''}{shown} · last: {when_text(last['ended'])} "
          f"{M.STATES.get(last['result'], last['result'])} · show all …")

def took(r):
  return P.duration(max(r["ended"] - r["started"], 0))

def stamp(epoch):
  return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S") if epoch else "—"

RUN_COLUMNS = [("n", "#"), ("started", "Started"), ("ended", "Ended"), ("took", "Took"), ("result", "Result"),
               ("bytes", "Copied"), ("files", "Files"), ("rate", "Rate"), ("how", "Route"), ("where", "Job / host"),
               ("message", "Message")]

def runs_title(t, hint=RUNS_HINT):
  """Over the list of its runs: its name, the Runs field's words, how a run opens (hint: the frontend's)"""
  return [(t.name, "bold"), (f": {runs_label(t).removesuffix(' · show all …')}{hint}", "")]

def run_rows(t):
  """The runs of a transfer, the last first: [{"key": str(its start), a cell per RUN_COLUMNS' key: text; "result":
  (its words, their style)}]"""
  first = t.run_count - len(t.runs) + 1
  rows = []
  for i, r in reversed(list(enumerate(t.runs))):
    rows.append({"key": str(r["started"]), "n": str(r.get("number") or first + i), "started": stamp(r["started"]), "ended": stamp(r["ended"]),
                 "took": took(r), "result": (M.STATES.get(r["result"], r["result"]), STATE_STYLES.get(r["result"], "")),
                 "bytes": human(r.get("bytes")), "files": str(r.get("files") or 0), "rate": rate_text(r.get("rate")),
                 "how": how_text(r.get("route", ""), r.get("runs_on", ""), relayed(t) and r.get("route") == t.route),
                 "where": (f"job {r['job']}" if r.get("job") else "") or r.get("host", ""), "message": (r.get("message") or "")[:80]})
  return rows

def run_of(t, started):
  """The run of a transfer (None: gone) that started then (None: it is no longer in the history)"""
  return next((r for r in (t.runs if t is not None else []) if r["started"] == started), None)

def run_head(t, r):
  """One run: which one of which transfer, how it ended and why"""
  return [(f"Run {r.get('number') or '?'} of {t.name}", "bold"), ("  ", ""),
          (M.STATES.get(r["result"], r["result"]), STATE_STYLES.get(r["result"], "")), *([(f" · {r['message']}", "")] if r.get("message") else [])]

def run_facts(r):
  """[(label, value, the value's style)] of a run: when and how long, what it copied, its route, where it ran, its
  folder there, from where into where, its options"""
  rows = [("Started", stamp(r["started"]), ""), ("Ended", stamp(r["ended"]), ""), ("Took", took(r), ""),
          ("Copied", human(r.get("bytes")) + (f" of {human(r['total'])}" if r.get("total") else "") + f", {r.get('files') or 0} files"
           + (f", {rate_text(r['rate'])} on average" if r.get("rate") else ""), ""),
          ("Route", f"{M.ROUTES.get(r.get('route'), r.get('route', ''))}, {M.RUNS_ON.get(r.get('runs_on'), r.get('runs_on', ''))}", "")]
  if r.get("job") or r.get("host"):
    rows.append(("Ran on", ", ".join(x for x in (f"job {r['job']}" if r.get("job") else "", r.get("host", "")) if x), ""))
  if r.get("folder"):
    rows.append(("Its folder", r["folder"], "dim"))
  if r.get("sources"):
    rows += [("From", ", ".join(r["sources"]), ""), ("Into", r.get("dest", ""), "")]
  ro = r.get("options") or {}
  opts = [w for k, w in (("checksum", "checksums"), ("compress", "compressed"), ("temp_key", "temporary key")) if ro.get(k)]
  if ro.get("login") in ("key", "you"):
    opts.append({"key": "temporary key", "you": "your login"}[ro["login"]])
  if ro.get("bwlimit"):
    opts.append(f"at most {ro['bwlimit']} MB/s")
  rows.append(("Options", ", ".join(opts) or "—", ""))
  return rows

RUN_STATS = {"files": "files and folders", "transferred": "files copied", "created": "files created", "total_size": "total size",
             "to_transfer": "size of the files copied", "literal": "data sent as is", "sent": "bytes sent", "received": "bytes received"}
NO_STATS = "none (it ended before rsync said them)"

def run_stats(r):
  """rsync's statistics of a run: [(label, value)] ([]: none: NO_STATS)"""
  stats = r.get("stats") or {}
  return [(label, human(stats[key]) if key in ("total_size", "to_transfer", "literal", "sent", "received") else str(stats[key]))
          for key, label in RUN_STATS.items() if key in stats]

def run_errors(r):
  """The errors of a run: how many, then those kept ("": none)"""
  errors = r.get("errors") or []
  if not (errors or r.get("error_count")):
    return ""
  return (f"{r.get('error_count')} errors" + (f", the first {len(errors)}:" if len(errors) < (r.get("error_count") or 0) else ":")
          + "\n" + "\n".join(errors))

def run_events(r):
  """The events of a run, a line each ("": none)"""
  return "\n".join(f"{stamp(ts)}  {words}" for ts, words in r.get("events") or [])


# ---- your login of a direct route: the terminal's dialog
LOGIN_RUNNING = "logging in · answer what it asks in the terminal (it has the keys) · Ctrl-] closes" # (the terminal's)

def login_title(cluster, other):
  return f"Log in from {cluster} to {other}"

def login_note(cluster, other):
  """What the dialog says over its terminal. cluster: the one that runs rsync (the terminal is on it), other: the one
  it logs in to"""
  return (f"A terminal on {cluster} (the login node slurp is connected to; rsync runs there too): it logs in to "
          f"{other}. Answer what it asks; slurp keeps no password or code. The connection stays open there until "
          f"{RN.PERSIST} unused, or Disconnect.")

def login_status(done, code, running=LOGIN_RUNNING):
  """(the dialog's status line, its style): while the login runs (running: the frontend's words for it), once it is
  open (code 0), or did not work"""
  if not done:
    return running, "yellow"
  if code == 0:
    return "✓ connected", "bold green"
  return f"✗ the login did not work (it ended with {code}): Again, or Close", "bold red"

def login_opened(cluster, other):
  """The event of a login that opened"""
  return f"your login to {other} opened on {cluster}"
