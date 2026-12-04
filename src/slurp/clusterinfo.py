"""The state of a tab's cluster as both frontends show it (Health: the TUI's window ui/screens/clusterinfo.py, the web
UI's web/clusterinfo.py; the overview's health line): what Slurm says of it (cluster_info: one round trip, in a worker
bound to the tab's connection, never on a UI's loop), its health, and the sections Health shows. No Textual, no Rich:
a text with a style is parts, [(text, style)] with Rich's style names."""

import collections
import re
import shlex
from datetime import datetime

from .state import log
from .cluster.remote import run_many
from .checks.engine import mem_text

NODE_FLAGS = {"*": "not responding", "~": "powered off", "#": "powering up", "!": "powering down", "%": "powering down",
              "$": "maintenance", "@": "pending reboot", "^": "rebooting", "-": "planned"}

def no_slurm_info(host, errors=()):
  """cluster_info() of a machine without Slurm: only the machine (hostinfo)"""
  C = collections.Counter
  return {"facts": None, "errors": list(errors), "time": datetime.now(), "failed": host is None, "slurm": "", "no_slurm": True,
          "host": host, "nodes": 0, "states": C(), "flags": C(), "partitions": [], "reasons": [], "jobs": C(), "job_nodes": C(),
          "pending_reasons": C(), "reservations": []}

def cluster_info(slurm=True):
  """Nodes, partitions, reasons, reservations and the queue of the cluster, and the state of the machine it is logged
  in to (hostinfo; one round trip on a remote cluster). slurm=False, or no Slurm found there: the machine only"""
  from . import hostinfo
  if not slurm:
    r = run_many([hostinfo.command()])[0]
    host = hostinfo.parse(r.stdout)
    return no_slurm_info(host, [] if host is not None else [(r.stderr or "").strip()[:200] or f"exit {r.returncode}"])
  cmds = [["sinfo", "-h", "-N", "-o", "%N|%T"],
          ["sinfo", "-h", "-o", "%P|%a|%F|%l|%D"],
          ["sinfo", "-h", "-R", "-o", "%E|%T|%D|%N|%H"],
          ["squeue", "-h", "-a", "-r", "--format=%T|%D|%r"],
          ["scontrol", "show", "reservation", "-o"],
          ["sinfo", "--version"],
          hostinfo.command()]
  res = run_many(cmds)
  host = hostinfo.parse(res[6].stdout) if len(res) > 6 else None
  if all(r.returncode and re.search(r"not found|No such file or directory", r.stderr or "") for r in res[:4]): # (no Slurm there)
    return no_slurm_info(host)
  try:
    from .checks.engine import gather_facts
    facts = gather_facts()
  except Exception as e:
    log.debug(f"facts for the node topology: {e!r}")
    facts = None
  info = {"facts": facts, "errors": [f"{shlex.join(c[:3])}: {(r.stderr or '').strip()[:200]}" for c, r in zip(cmds[:5], res[:5]) if r.returncode
                     and "No reservations" not in (r.stdout + r.stderr)],
          "time": datetime.now(), "failed": all(r.returncode for r in res[:4]),
          "slurm": res[5].stdout.strip().removeprefix("slurm ") if len(res) > 5 and not res[5].returncode else "", "host": host}
  nodes = {}
  for line in res[0].stdout.splitlines():
    name, _, state = line.partition("|")
    if name and state:
      nodes[name] = state.strip()
  states, flags = collections.Counter(), collections.Counter()
  for state in nodes.values():
    base = state.rstrip("".join(NODE_FLAGS)).split("+")[0].lower()
    states[base] += 1
    for ch, label in NODE_FLAGS.items():
      if state.endswith(ch) or f"+{ch}" in state:
        flags[label] += 1
    for extra in state.lower().split("+")[1:]:
      flags[extra.rstrip("".join(NODE_FLAGS))] += 1
  info["nodes"], info["states"], info["flags"] = len(nodes), states, flags
  info["partitions"] = []
  for line in res[1].stdout.splitlines():
    f = line.split("|")
    if len(f) == 5:
      counts = (f[2].split("/") + ["0"] * 4)[:4]
      info["partitions"].append({"name": f[0], "avail": f[1], "alloc": counts[0], "idle": counts[1], "other": counts[2],
                                 "total": counts[3], "limit": f[3]})
  info["reasons"] = [dict(zip(["reason", "state", "count", "nodes", "since"], line.split("|", 4)))
                     for line in res[2].stdout.splitlines() if line.count("|") >= 4]
  jobs, job_nodes, pending_reasons = collections.Counter(), collections.Counter(), collections.Counter()
  for line in res[3].stdout.splitlines():
    f = line.split("|")
    if len(f) == 3:
      jobs[f[0]] += 1
      job_nodes[f[0]] += int(f[1]) if f[1].isdigit() else 0
      if f[0] == "PENDING":
        pending_reasons[f[2]] += 1
  info["jobs"], info["job_nodes"], info["pending_reasons"] = jobs, job_nodes, pending_reasons
  info["reservations"] = []
  for line in res[4].stdout.splitlines():
    fields = dict(re.findall(r"(\w+)=(\S*)", line))
    if "ReservationName" in fields:
      info["reservations"].append(fields)
  return info

HEALTH_STYLES = {"good": "bold green", "warn": "bold yellow", "bad": "bold red"}

def cluster_health(info):
  """("good" | "warn" | "bad", why) of the cluster from cluster_info() (a machine without Slurm: of the machine)"""
  if info is not None and info.get("no_slurm"):
    from .hostinfo import host_health
    return host_health(info.get("host"))
  if info is None or info.get("failed"):
    return "bad", "no answer from Slurm"
  states, total = info["states"], info["nodes"] or 0
  broken = sum(n for s, n in states.items() if s in ("down", "fail", "failing"))
  impaired = broken + sum(n for s, n in states.items() if s in ("drained", "draining", "maint", "unknown", "inval"))
  impaired += info["flags"].get("not responding", 0)
  down_parts = [p["name"] for p in info["partitions"] if p["avail"] != "up"]
  now, soon = datetime.now(), []
  for r in info["reservations"]:
    if "MAINT" not in r.get("Flags", ""):
      continue
    try:
      start, end = datetime.fromisoformat(r.get("StartTime", "")), datetime.fromisoformat(r.get("EndTime", ""))
    except ValueError:
      continue
    if start <= now <= end or 0 <= (start - now).total_seconds() <= 86400:
      soon.append(r["ReservationName"] + (" active" if start <= now else f" at {start:%m-%d %H:%M}"))
  if not total or broken >= max(1, total // 10) or down_parts:
    why = [f"{broken} of {total} nodes down"] if total else ["no nodes"]
    return "bad", ", ".join(why + ([f"partition {', '.join(down_parts)} not up"] if down_parts else []))
  if impaired or soon:
    return "warn", ", ".join(([f"{impaired} of {total} nodes not usable"] if impaired else []) + [f"maintenance {s}" for s in soon])
  return "good", f"all {total} nodes usable"

def nodes_text(n):
  return f"{n} node" if n == 1 else f"{n} nodes"

SECTIONS = ("health", "reservations", "occupancy", "partitions", "topology", "host")
LEVEL_WORDS = {"good": "healthy", "warn": "degraded", "bad": "unhealthy"}
GUIDES = "NUMA placement: the guides (F1)"
GUIDES_WEB = "NUMA placement: the guides (☰ Menu → Guides)"

def health_parts(info):
  """"● degraded: 3 of 20 nodes not usable" in the colour of its level (parts), of cluster_info()"""
  level, why = cluster_health(info)
  return [(f"● {LEVEL_WORDS[level]}: {why}", HEALTH_STYLES[level])]

def info_sections(info, parts=SECTIONS, web=False):
  """The sections of cluster_info() asked for: [{"title": its title ("": none), "rows": [("row", label parts, value
  parts) | ("table", [(column, "left" | "right")], [[parts of each cell]])]}]; the errors are rows of the last one"""
  out = []
  if info.get("no_slurm"): # (a machine without Slurm: the machine only)
    from . import hostinfo
    return hostinfo.sections(info.get("host"), hostinfo.HOST_TITLE) if "host" in parts else []
  def section(title):
    out.append({"title": title, "rows": []})
    return out[-1]["rows"]
  def row(rows, label, value):
    rows.append(("row", [(label, "")] if isinstance(label, str) else label, [(value, "")] if isinstance(value, str) else value))
  s, total = info["states"], info["nodes"]
  if "health" in parts:
    unhealthy = {k: v for k, v in s.items() if k in ("down", "drained", "draining", "fail", "failing", "maint", "unknown",
                                                    "inval", "future", "reboot_requested", "planned", "power_down")}
    rows = section("Health")
    if unhealthy or info["flags"]:
      for state, n in sorted(unhealthy.items(), key=lambda kv: -kv[1]):
        row(rows, state, [(nodes_text(n), "red" if state in ("down", "fail", "failing") else "yellow")])
      for flag, n in info["flags"].most_common():
        row(rows, flag, [(nodes_text(n), "yellow")])
    else:
      row(rows, "", [("all nodes are up", "green")])
    for r in info["reasons"][:25]:
      row(rows, [(r["state"], "yellow")], f"{nodes_text(int(r['count']) if r['count'].isdigit() else r['count'])} ({r['nodes']}): {r['reason']}  since {r['since'].replace('T', ' ')}")
  if "reservations" in parts and info["reservations"]:
    rows = section("Reservations")
    for r in info["reservations"]:
      flags = r.get("Flags", "")
      row(rows, [(r["ReservationName"], "bold yellow" if "MAINT" in flags else "")],
          f"{r.get('StartTime', '?').replace('T', ' ')} – {r.get('EndTime', '?').replace('T', ' ')}, "
          f"{r.get('NodeCnt', '?')} nodes, {r.get('State', '')} {flags}")
  if "occupancy" in parts:
    rows = section("Occupancy")
    busy = s.get("allocated", 0) + s.get("mixed", 0) + s.get("completing", 0)
    row(rows, "Nodes", f"{total} in total")
    if total:
      row(rows, "in use", f"{busy} ({busy / total:.0%}): {s.get('allocated', 0)} allocated, {s.get('mixed', 0)} partly (mixed)"
          + (f", {s.get('completing', 0)} completing" if s.get("completing") else ""))
      row(rows, "free", [(f"{s.get('idle', 0)} idle", "green")])
      if s.get("reserved") or s.get("planned"):
        row(rows, "reserved", f"{s.get('reserved', 0) + s.get('planned', 0)}")
    jobs, job_nodes = info["jobs"], info["job_nodes"]
    row(rows, "Jobs", f"{jobs.get('RUNNING', 0)} running on {job_nodes.get('RUNNING', 0)} nodes, "
        f"{jobs.get('PENDING', 0)} pending asking for {job_nodes.get('PENDING', 0)} nodes"
        + "".join(f", {n} {st.lower()}" for st, n in jobs.items() if st not in ("RUNNING", "PENDING")))
    if info["pending_reasons"]:
      row(rows, "pending because", ", ".join(f"{reason} {n}" for reason, n in info["pending_reasons"].most_common(6)))
  if "partitions" in parts and info["partitions"]:
    rows = section("Partitions")
    columns = [(col, "right" if col in ("allocated", "idle", "other", "total") else "left")
               for col in ("partition", "avail", "allocated", "idle", "other", "total", "time limit")]
    rows.append(("table", columns, [[[(p["name"], "")], [(p["avail"], "" if p["avail"] == "up" else "red")], [(p["alloc"], "")],
                                     [(p["idle"], "")], [(p["other"], "")], [(p["total"], "")], [(p["limit"], "")]]
                                    for p in info["partitions"]]))
  facts = info.get("facts")
  if "topology" in parts and facts is not None and facts.partitions:
    rows = section("Node topology")
    columns = [(col, "left" if col == "partition" else "right")
               for col in ("partition", "CPUs", "sockets × cores × threads", "NUMA domains", "GPUs", "memory", "whole nodes")]
    domains = facts.site.get("numa_domains")
    cells = []
    for p in sorted(facts.partitions.values(), key=lambda p: (not p.default, p.name)):
      cells.append([[(text, "")] for text in (p.name, str(p.cpus), f"{p.sockets or '?'} × {p.cores or '?'} × {p.threads}",
                                              str(domains or p.sockets or "?"), str(p.gpus or "-"), mem_text(p.mem_mb) if p.mem_mb else "?",
                                              "yes" if p.exclusive else "no")])
    rows.append(("table", columns, cells))
    row(rows, "", [(GUIDES_WEB if web else GUIDES, "dim")])
  if info["errors"]:
    rows = out[-1]["rows"] if out else section("")
    for err in info["errors"]:
      row(rows, [("error", "red")], err)
  if "host" in parts and info.get("host") is not None: # (the login node the tab is logged in to)
    from . import hostinfo
    out += hostinfo.sections(info["host"], hostinfo.LOGIN_TITLE)
  return out

def title_parts(info, fetching):
  """What Health's title says after "Health of <tab>": its health, loading or as of when (parts, each with " · ")"""
  out = []
  if info is not None and not info["failed"]:
    out += [(" · ", "")] + health_parts(info)
  if fetching:
    out.append((" · loading …", "yellow"))
  elif info:
    out.append((f" · as of {info['time']:%H:%M:%S}", "dim"))
  return out

def failed_parts(info):
  """What Health shows of a cluster_info() that failed"""
  return [("Could not query the cluster:\n" + "\n".join(info["errors"]), "red")]
