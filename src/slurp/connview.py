"""The connection window of a tab, the part that is not links and drives (those: linkview.py), as both frontends show
it: its title with the connection's health, the course of the current (re)connect in words, the rows (who is logged
in, what ssh makes of the destination, the command channel's traffic and heartbeat, the ssh process and its TCP
connection, the login's last output, the events), its buttons; and what is asked of the machine slurp runs on for it
(ssh -G, /proc, ss). No Textual, no Rich: a text with a style is parts, [(text, style)] with Rich's style names; a link
is a part (text, "link", its URL). The terminal's window (ui/screens/connection.py) and the web UI's
(web/connwindow.py) draw the same rows.

The rows are made where the tab may be read (the app's loop: they read its connection and its login's screen), each
time anew: they count time. web=True: for a page of the web UI, where the terminal's text names a key or its pane
(WEB_WORDS)."""

import os
import re
import shlex
import subprocess
import time
from datetime import datetime

import humanize

from .cluster import remote, sshsetup
from .cluster.remote import HEALTH_STYLES, connection_health

CHECK_TIP = "try the connection from scratch in a terminal, as the login goes, and say what is wrong"
RECONNECT_TIP = "end the session and log in again (R)"
SETTINGS_TIP = "the SSH settings of the tab: its destination, or its full settings"
# what a page of the web UI says in place of the terminal's words (its keys, its pane)
WEB_WORDS = (("answer it in the pane on the right (close this window)", "answer it in the tab's login (close this window)"),
             ("(runs in the login pane ", "(runs in the login's terminal "),
             ("log in again (R)", "log in again"))

def web_words(text, web=True):
  """A text of the terminal's as a page of the web UI says it (web False: as it is)"""
  if web:
    for old, new in WEB_WORDS:
      text = text.replace(old, new)
  return text

def plain(parts):
  return "".join(part[0] for part in parts)

# ---- what is asked of the machine slurp runs on (they wait: in a worker, never on a loop)
def process_tree(pid):
  """pid and its descendants (e.g. the ssh -W of a ProxyJump, which holds the TCP connection)"""
  children = {}
  for entry in os.listdir("/proc"):
    if entry.isdigit():
      try:
        with open(f"/proc/{entry}/stat") as f:
          ppid = int(f.read().rsplit(")", 1)[1].split()[1])
        children.setdefault(ppid, []).append(int(entry))
      except (OSError, ValueError, IndexError):
        pass
  pids, todo = [], [pid]
  while todo:
    p = todo.pop()
    pids.append(p)
    todo += children.get(p, [])
  return pids

def tcp_connections(pids):
  """TCP sockets of the processes, from ss: [{"local", "peer", "pid", "bytes_sent", "bytes_received", "rtt", ...}]"""
  try:
    out = subprocess.run(["ss", "-tinpH"], capture_output=True, text=True, timeout=5).stdout
  except (OSError, subprocess.TimeoutExpired):
    return None
  conns, header = [], None
  for line in out.splitlines():
    if not line[:1].isspace():
      header = line
      continue
    if header is None:
      continue
    pid = next((p for p in pids if f"pid={p}," in header), None)
    if pid is None:
      continue
    fields = header.split()
    info = {"local": fields[3] if len(fields) > 4 else "?", "peer": fields[4] if len(fields) > 4 else "?", "pid": pid,
            "state": fields[0] if fields else "?"}
    for key, pattern in [("bytes_sent", r"bytes_sent:(\d+)"), ("bytes_received", r"bytes_received:(\d+)"),
                         ("rtt", r"\brtt:([\d.]+)"), ("retrans", r"retrans:\d+/(\d+)"), ("lastrcv", r"lastrcv:(\d+)"),
                         ("lastsnd", r"lastsnd:(\d+)")]:
      m = re.search(pattern, line)
      info[key] = float(m.group(1)) if m else None
    conns.append(info)
  return conns

def ssh_config(destination, args=()):
  """What OpenSSH makes of a destination, with a tab's full SSH settings (args) (ssh -G: no connection is made)"""
  try:
    out = subprocess.run(["ssh", "-G", *args, destination], capture_output=True, text=True, timeout=5).stdout
  except (OSError, subprocess.TimeoutExpired):
    return {}
  conf = {}
  for line in out.splitlines():
    key, _, value = line.partition(" ")
    conf.setdefault(key, value)
  return conf

def ago(seconds):
  if seconds is None:
    return "-"
  seconds = int(seconds)
  if seconds < 60:
    return f"{seconds} s"
  if seconds < 3600:
    return f"{seconds // 60} min {seconds % 60} s"
  return f"{seconds // 3600} h {seconds // 60 % 60} min"

# ---- the window in words
def title(cluster):
  """The window's title -> (parts, the connection's level: "good", "warn", "bad": the window's border)"""
  level, words = connection_health(cluster.connection if cluster.destination else None)
  if cluster.destination and cluster.connection is None: # (a tab nobody showed yet has no session at all)
    level, words = "warn", "not connected"
  return [(f"Connection of the tab {cluster.name}" + (f" · ssh {cluster.destination}" if cluster.destination else ""), ""),
          (f" · ● {words}", HEALTH_STYLES[level])], level

def buttons(cluster):
  """The window's buttons that fit: Check…, Reconnect and Disconnect (a tab of a cluster; Close is always there)"""
  remote_tab = bool(cluster.destination)
  return {"check": remote_tab, "reconnect": remote_tab, "disconnect": remote_tab}

def login_lines(cluster):
  """The lines of the tab's login as its screen has them (read where the screen may be read)"""
  t = cluster.login_terminal
  return [line.rstrip() for line in t.vt.display if line.strip()] if t is not None and t.vt is not None else []

def site_status(cluster):
  """When the login fails: the cluster may be down; its site's status page (a link), if a rule pack knows it"""
  from .sites import status_page
  url = status_page(cluster.name, cluster.destination or "")
  out = [("\nThe cluster may be down or in maintenance: ", "yellow")]
  if url:
    out += [("check its status page ", "yellow"), (url, "link", url), (" (a click opens it)", "dim")]
  else:
    out.append(("check the status page of the site (its web pages, or the news of its support)", "yellow"))
  return out

def status(cluster, delays=remote.RECONNECT_DELAYS, web=False):
  """The course of the current (re)connect, in words"""
  c = cluster.connection
  if c is None or c.state == "new":
    return [("not connected", "dim")]
  now = time.monotonic()
  if c.state == "ready":
    waiting = c.responding()
    if waiting is not None and waiting > remote.PING_SLOW:
      return [(f"connected, but no answer to the heartbeat for {waiting:.0f} s (given up after {remote.PING_DEAD} s)", "bold red")]
    return [(f"connected since {c.ready_at:%Y-%m-%d %H:%M:%S} ({ago((datetime.now() - c.ready_at).total_seconds())})", "bold green")]
  if c.state == "connecting":
    out = [(f"connecting for {now - c.connecting_since:.0f} s (attempt {max(cluster.attempts, 1)})", "bold yellow")]
    if login_lines(cluster):
      out.append((web_words(" · the login may wait for input: answer it in the pane on the right (close this window)", web), "yellow"))
    return out + site_status(cluster) if cluster.attempts > 1 else out
  if c.state == "closed":
    return [("disconnected (closed) · Reconnect logs in again", "bold")]
  delay = delays[min(cluster.attempts, len(delays) - 1)]
  left = max(0, delay - (now - (cluster.broken_at or now)))
  out = [(f"failed: {c.error or 'the session ended'}" + (f" (ssh exit code {c.exit_code})" if c.exit_code is not None else ""), "bold red")]
  if c.wanted:
    out.append((f" · next attempt in {left:.0f} s" if left >= 1 else " · reconnecting", "red"))
  return out + site_status(cluster)

def rows(cluster, config=None, tcp=None, delays=remote.RECONNECT_DELAYS, web=False):
  """The window's rows -> [(label, parts)]; a section's title: (title, None). config: ssh -G's (ssh_config; None: not
  asked yet, {}: nothing known), tcp: the ssh process's TCP connections (tcp_connections; None: not asked yet)"""
  c = cluster.connection
  out = []
  if not cluster.destination:
    return [("Machine", [(f"local ({os.uname().nodename}), commands run directly, no SSH", "")])]
  row = lambda label, text, style="": out.append((label, [(text, style)]))
  out.append(("Status", status(cluster, delays, web)))
  if cluster.ssh:
    row("SSH settings", " ".join(sshsetup.ssh_args(cluster.ssh) + [cluster.destination]))
  if cluster.pre_login:
    row("Before the login", web_words(f"{cluster.pre_login}  " + ("(runs in the login pane when a login without it fails)"
                                                                 if cluster.pre_login_fallback else "(runs in the login pane before every login)"), web))
  if c is not None:
    row("Logged in as", f"{c.user or '-'} on {c.hostname or '-'}" + (f" (home {c.home})" if c.home else ""))
    if c.groups:
      row("Groups", ", ".join(c.groups))
    row("Session", f"number {c.generation}" + (f", started {c.started_at:%H:%M:%S}" if c.started_at else "")
        + (f", reconnect attempts {cluster.attempts}" if cluster.attempts > 1 else ""))
  if config is None:
    row("Destination", f"{cluster.destination} …")
  elif config:
    target = f"{config.get('user', '?')}@{config.get('hostname', '?')}:{config.get('port', '?')}"
    row("Destination", f"{cluster.destination} → {target}")
    for key, label in [("proxyjump", "Proxy jump"), ("identityfile", "Identity file"),
                       ("serveraliveinterval", "Server alive"), ("connecttimeout", "Connect timeout")]:
      value = config.get(key)
      if value and value != "none":
        if key == "serveraliveinterval":
          value = f"every {value} s, gives up after {config.get('serveralivecountmax', '?')} missed"
        row(label, value)
  if c is None:
    return out
  out.append(("Command channel", None))
  now = time.monotonic()
  row("Traffic", f"{humanize.naturalsize(c.bytes_sent)} sent, {humanize.naturalsize(c.bytes_received)} received, "
      f"{c.commands} commands (all sessions)")
  row("Waiting", f"{len(c.pending)} commands" + (f", last answer {ago(now - c.last_answer)} ago" if c.last_answer else ""))
  if c.latencies:
    row("Heartbeat", f"round trip {c.latencies[-1] * 1000:.0f} ms (average {sum(c.latencies) / len(c.latencies) * 1000:.0f} ms, "
        f"max {max(c.latencies) * 1000:.0f} ms of {len(c.latencies)}), every {remote.PING_INTERVAL} s when idle")
  else:
    row("Heartbeat", f"none yet (sent after {remote.PING_INTERVAL} s without an answer from the cluster)")
  out.append(("SSH process", None))
  proc = c.proc
  if proc is None:
    row("Process", "-")
  else:
    code = proc.poll()
    row("Process", f"pid {proc.pid}, " + ("running" if code is None else f"ended with exit code {code}"))
  row("Control socket", c.control_path)
  if c.argv:
    row("Command", shlex.join(c.argv))
  if tcp is None:
    row("TCP", "…" if proc is not None and proc.poll() is None else "-")
  elif not tcp:
    row("TCP", "no TCP connection of the ssh process found")
  for conn in tcp or []:
    details = [f"{conn['local']} → {conn['peer']} ({conn['state']})"]
    if conn["bytes_sent"] is not None:
      details.append(f"{humanize.naturalsize(conn['bytes_sent'])} sent, {humanize.naturalsize(conn['bytes_received'] or 0)} received "
                     "(the whole connection, shells included)")
    if conn["rtt"] is not None:
      details.append(f"rtt {conn['rtt']:.1f} ms" + (f", {conn['retrans']:.0f} retransmissions" if conn["retrans"] else "")
                     + (f", last data received {conn['lastrcv'] / 1000:.1f} s ago" if conn["lastrcv"] is not None else ""))
    row("TCP", "\n".join(details))
  lines = login_lines(cluster)
  if lines:
    out.append(("Login output", None))
    for line in lines[-10:]:
      row("", line)
  out.append(("Events", None))
  for when, text in list(c.events)[-25:][::-1]:
    style = "red" if any(w in text for w in ("ended", "no answer", "failed")) else "green" if "connected as" in text else ""
    row(f"{when:%H:%M:%S}", text, style)
  return out

# ---- what the views showing a tab are told when one of them reconnects or disconnects it (decision L1.8 of M5)
def by_text(by):
  from .sshform import by_text
  return by_text(by)

def reconnect_notice(name, by=None):
  return f"{name}: reconnect asked {by_text(by)}: its session ends, it logs in again", "information", 6

def disconnect_notice(name, by=None):
  return f"{name}: disconnected {by_text(by)}: it stays so until Connect or Reconnect", "information", 6
