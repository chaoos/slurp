"""A transfer as data, for both frontends (the TUI: ui/screens/transfers.py; the web UI: web/transfer*.py): the words
and styles of its state, its route and where it runs, how far it is, its ends, the picture of how its data flows, the
steps of its check, what happens if slurp closes, an endpoint's state. What the list, a transfer's view, the wizard and
the endpoints share; the list's own is in transferlist.py, the wizard's in transferwizard.py, the endpoints' in
endpointview.py. No Textual, no Rich: what both show is decided here once.

Texts come as parts [(text, style)] with style names (Rich's: "bold green", "dim", …), which each frontend draws its
own way. An icon is a part (its name, "icon" or "icon <style>"): the frontend puts its own glyph there (with_icons:
the TUI's icon set, the web UI's plain symbols).

The functions take a Transfer (the manager's, or a copy of it) and plain values. An end of a transfer, where its tab
matters, is plain data too (end_data: made once from the tab, where the tab may be read), never a cluster."""

import textwrap
from datetime import datetime, timedelta

import humanize

from .cluster.remote import HEALTH_STYLES, connection_health
from .transfer import endpoints as E, model as M

STATE_STYLES = {"running": "bold green", "starting": "green", "queued": "cyan", "waiting": "yellow", "pausing": "yellow",
                "paused": "yellow", "done": "green", "done-errors": "bold yellow", "failed": "bold red",
                "checking": "cyan", "new": "dim", "interrupted": "yellow"}
STATE_ICONS = {"running": "running", "starting": "running", "queued": "pending", "waiting": "pending", "pausing": "suspended",
               "paused": "suspended", "done": "completed", "done-errors": "completed",
               "failed": "failed", "new": "pending", "checking": "pending"}
ROUTE_SHORT = {"local": "on this machine", "same-fs": "same filesystem", "direct-push": "direct", "direct-pull": "direct (pull)",
               "relay": "relay", "globus": "", "rclone-here": "here", "rclone-cluster": "on the cluster"}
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
    boxes = [collection(src_name, "a Globus collection"), mover("Globus", "moves the data (not through this machine)"),
             collection(dst_name, "a Globus collection")]
    arrows = ["Globus", "Globus"]
  elif route == "rclone-here": # (an end that is no tab: S3, an SMB share, WebDAV; a cluster: over slurp's SSH)
    def here(e, store):
      return store if e is None else "sftp over slurp's SSH" if e["remote"] else "this machine"
    boxes = [end(src, src_name, here(src, src_store)), mover("rclone", "on this machine: the data passes it"),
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
