"""The overview of a tab as both frontends show it (the TUI: ui/screens/overview.py, the subtab a tab shows when none of
its others is; the web UI: web/overview.py): what the cluster is, its health, the SSH session, the site's pack and
pages, Jobs with how many run and wait. No Textual, no Rich: a text with a style is parts, [(text, style)] with Rich's
style names; a link is a part whose style is "link <url>". web=True: as a page of the web UI says it, where the
terminal's text names a key or its layout.

What the overview loads (cluster_info, clusterinfo.py) is the tab's (cluster.overview: {"info", "info_at", "loading"}),
ONE load per tab whoever asks: the app's load_overview (ui/app.py) runs it, in a worker bound to the tab's connection,
again when the last answer is older than STALE and a view shows the overview."""

import fnmatch
import time

from .clusterinfo import cluster_health, health_parts

STALE = 300 # seconds: the cluster is asked again when the overview is shown after this long

NO_SLURM = "No Slurm available"
# the tooltips of its buttons (the terminal's, with its key; web: without)
TIPS = {"jobs": ("the job list (j)", "the job list"),
        "quota": ("your quotas on the filesystems (Q)", "your quotas on the filesystems"),
        "health": ("health with the reasons, occupancy, partitions, node topology (C)", "health with the reasons, occupancy, partitions, node topology"),
        "connect": ("log in to the cluster of this tab",) * 2,
        "disconnect": ("end the SSH session of this tab",) * 2,
        "abort": ("give up the login (the tab stays not connected; Connect tries again)",) * 2,
        "config": ("how this tab logs in: its destination or full SSH settings, what ~/.ssh/config says, Check",) * 2}

def tip(key, web=False):
  return TIPS[key][1 if web else 0]


def data(cluster):
  """What the overview loaded of the tab (cluster.overview, made a dict)"""
  if not isinstance(cluster.overview, dict):
    cluster.overview = {}
  return cluster.overview

def reachable(cluster):
  """The tab's cluster can be asked now (a local tab; a remote one with its session ready)"""
  return not cluster.destination or (cluster.connection is not None and cluster.connection.ready)

def due(d, now=None):
  """The overview's answer is missing or older than STALE"""
  return "info" not in d or (now or time.time()) - d.get("info_at", 0) > STALE

def needs_login(cluster):
  """A remote tab without a live session (none yet, closed, or broken with the login process gone)"""
  if not cluster.destination:
    return False
  c = cluster.connection
  if c is None or c.state in ("new", "closed"):
    return True
  return c.state == "broken" and (cluster.login_terminal is None or cluster.login_terminal.done)

def connect_state(cluster, shows_login):
  """A remote tab without a session the user wants: "idle" (Connect), "connecting" (after Connect: shows_login, the
  view shows its login), else None"""
  c = cluster.connection
  if not cluster.destination or c is None or c.ready:
    return None
  if c.state == "connecting":
    return "connecting" if shows_login else None
  return "idle" if needs_login(cluster) and (c.state in ("new", "closed") or not c.wanted) else None


def about(cluster, info, pack=None):
  """A line about the cluster: the site, Slurm's version, nodes and partitions"""
  words = []
  pack = find_pack(cluster) if pack is None else pack
  if pack.get("name"):
    words.append(str(pack["name"]))
  words.append(f"SSH {cluster.destination}" if cluster.destination else "the machine slurp runs on")
  if info and not info.get("failed"):
    if info.get("slurm"):
      words.append(f"Slurm {info['slurm']}")
    parts = [p["name"].rstrip("*") for p in info.get("partitions", [])]
    if info.get("nodes"):
      words.append(f"{info['nodes']} nodes" + (f" in {len(parts)} partition{'s' if len(parts) != 1 else ''}"
                                               f" ({', '.join(parts[:4])}{', …' if len(parts) > 4 else ''})" if parts else ""))
  return " · ".join(words)

def health(cluster, d, info, spinner="", web=False):
  """The health line (parts): asking, no answer, Slurm's error, or the level and why"""
  if info is None:
    if d.get("loading") or "info" not in d:
      return [(f"{spinner} asking the cluster …" if spinner else "asking the cluster …", "yellow")]
    return [("the cluster did not answer (reload this view to ask again)" if web else "the cluster did not answer (r asks again)", "red")]
  if info.get("failed") and info.get("no_slurm"):
    return [("the machine did not answer: " + "; ".join(info["errors"])[:120], "red")]
  if info.get("failed"):
    return [("Slurm did not answer: " + "; ".join(info["errors"])[:120], "red")]
  return health_parts(info)

def idle_why(cluster):
  """Why a tab is not connected, in a few words"""
  c = cluster.connection
  return ("never connected" if c is None or c.state == "new" else "the session was closed" if c.state == "closed"
          else f"disconnected{': ' + c.error if c.error else ''}")

def host_key_changed(said):
  """ssh said that the host key changed"""
  return any("REMOTE HOST IDENTIFICATION HAS CHANGED" in line or "Host key verification failed" in line
             or ("Host key for" in line and "has changed" in line) for line in said)

def ssh(destination, state, live, connection, said, why="", web=False):
  """The SSH session (parts): its state (connection: as the footer has it, parts); not connected: what happened (why),
  and Connect; while it connects: what ssh printed last (said; a changed host key: said plainly)"""
  if not destination:
    return []
  if state == "idle":
    return [(f"Not connected to {destination}", "bold"), (f"\n{why}", "")]
  if state == "connecting":
    return [(f"Connecting to {destination} …", "bold yellow"), ("\nlog in below" if web else "\nlog in on the right", "")]
  out = list(connection)
  if not live:
    if host_key_changed(said):
      out.append((f"\nThe host key of {destination} changed: ssh does not trust it. Ask the site whether that is "
                  "expected before you remove the old key (ssh-keygen -R <host>) and log in again.", "bold red"))
    elif said:
      out.append(("\nssh: " + " | ".join(said[-2:])[:160], "dim"))
  return out

def ssh_said(cluster):
  """The last lines of the login's terminal (what ssh printed)"""
  t = cluster.login_terminal
  if t is None or t.vt is None:
    return []
  return [line.strip() for line in t.vt.display if line.strip()]

def job_counts(cluster):
  """(running, pending) of the tab's job list, None before it was loaded"""
  if not cluster.loaded:
    return None
  queued = [j for j in cluster.jobs.values() if j.queued]
  running = sum(j.running for j in queued)
  return running, len(queued) - running

def jobs_text(cluster):
  """The label of Jobs: "Jobs · 3 running, 2 pending" (without its icon)"""
  counts = job_counts(cluster)
  return "Jobs" if counts is None else f"Jobs · {counts[0]} running, {counts[1]} pending"

def find_pack(cluster):
  """The site pack (sites/) that knows the tab's cluster, {} if none"""
  from .sites import load_packs
  names = [n.lower() for n in (cluster.name, cluster.destination or "") if n]
  names += [n.split("@")[-1] for n in names if "@" in n]
  return next((p for p in load_packs() if any(fnmatch.fnmatch(n, pat.lower()) for pat in p.get("match", []) for n in names)), {})

def site(cluster, pack=None, label=lambda icon, text: text):
  """The site pack of the tab (its name and version) and the site's status page and documentation (parts; their links:
  "link <url>" parts), if a pack knows the site; label(icon, text): the text with its icon (the terminal's)"""
  from .sites import pack_name
  pack = find_pack(cluster) if pack is None else pack
  out = []
  if pack:
    out.append((pack_name(pack) + (f" · pack {pack['version']}" if pack.get("version") else "") + ("" if pack.get("_builtin") else " (yours)"), "dim"))
  for key, word in (("status", "status"), ("docs", "docs")):
    url = str(pack.get(key) or "")
    if url.startswith(("https://", "http://")):
      if out:
        out.append((" · ", ""))
      out.append((label(key, word) + " ", ""))
      out.append((url.split("://", 1)[1].rstrip("/"), f"link {url}"))
  return out

def level(info):
  """(level, why) of a loaded overview, (None, "") before or when Slurm did not answer"""
  if not info or info.get("failed"):
    return None, ""
  return cluster_health(info)
