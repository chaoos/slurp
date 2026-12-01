"""The connection window of a tab"""

import os
import re
import shlex
import subprocess
import time
from datetime import datetime

import humanize
from rich.table import Table
from rich.text import Text

from ...cluster import sshsetup
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Static
from ...resources import icons


from ...cluster import remote # (remote.PING_*: the settings of the heartbeat, read where they are set)
from ...cluster.remote import connection_health, HEALTH_STYLES, in_background
from ..widgets import ClickTable, open_clicked_url, url_text
from ... import linkview as LV, transferview as TV
from .links import LinkScreen, rich
from .dialogs import ConfirmScreen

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

class ConnectionScreen(ModalScreen):
  """The SSH session of a tab: state, the course of a (re)connect, traffic and diagnostics; reconnect/disconnect"""
  DEFAULT_CSS = """
  ConnectionScreen { align: center middle; }
  #conn-dialog { width: 110; max-width: 98%; height: 90%; border: thick $accent; background: $surface; padding: 0 1; }
  #conn-title { text-style: bold; height: 1; margin-bottom: 1; }
  #conn-dialog.-good { border: thick $success; }
  #conn-dialog.-warn { border: thick $warning; }
  #conn-dialog.-bad { border: thick $error; }
  #conn-body { height: 1fr; }
  #conn-links-title, #conn-drive-title { text-style: bold underline; height: auto; }
  #conn-drive { height: auto; }
  #conn-drive-buttons { height: auto; margin-bottom: 1; }
  #conn-drive-buttons Button { margin-right: 1; }
  #conn-links { height: auto; max-height: 14; margin-bottom: 1; }
  #conn-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #conn-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close"), Binding("R", "reconnect", "Reconnect")]

  def __init__(self, cluster):
    super().__init__()
    self.cluster = cluster
    self.config, self.tcp, self.tcp_time = None, None, 0.0

  def compose(self) -> ComposeResult:
    with Vertical(id="conn-dialog"):
      yield Static(id="conn-title")
      with VerticalScroll(id="conn-body"):
        if self.cluster.destination:
          yield Static(icons.label("drive", "Drive on the machine slurp runs on"), id="conn-drive-title")
          yield Static(id="conn-drive")
          with Horizontal(id="conn-drive-buttons"):
            yield Button("Mount…", id="conn-drive-mount", variant="primary", tooltip=LV.DRIVE_TIPS["mount"], compact=True)
            yield Button("Unmount", id="conn-drive-unmount", compact=True)
            yield Button("Remount", id="conn-drive-remount", tooltip=LV.DRIVE_TIPS["remount"], compact=True)
            yield Button("Force unmount", id="conn-drive-force", variant="error",
                         tooltip=LV.DRIVE_TIPS["force"], compact=True)
        yield Static(id="conn-links-title")
        yield ClickTable(id="conn-links", cursor_type="row", zebra_stripes=True)
        yield Static(id="conn-info")
      with Horizontal(id="conn-buttons"):
        if self.cluster.destination:
          yield Button("Check…", id="conn-check-button", compact=True,
                       tooltip="try the connection from scratch in a terminal, as the login goes, and say what is wrong")
          yield Button(icons.label("reconnect", "Reconnect"), id="conn-reconnect", variant="primary", tooltip="end the session and log in again (R)", compact=True)
          yield Button(icons.label("disconnect", "Disconnect"), id="conn-disconnect", variant="error", compact=True)
        yield Button("Close", id="conn-close", compact=True)

  def show_title(self):
    text = Text(f"Connection of the tab {self.cluster.name}" + (f" · ssh {self.cluster.destination}" if self.cluster.destination else ""))
    level, words = connection_health(self.cluster.connection if self.cluster.destination else None)
    text.append(f" · ● {words}", style=HEALTH_STYLES[level])
    self.query_one("#conn-title", Static).update(text)
    dialog = self.query_one("#conn-dialog")
    for other in HEALTH_STYLES:
      dialog.set_class(other == level, f"-{other}")

  def show_drive(self):
    """The login directory as a drive on this machine: state, details, the buttons that fit"""
    if not self.cluster.destination:
      return
    drive = LV.drive_data(self.app.drive_of(self.cluster))
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold", no_wrap=True)
    grid.add_column()
    for label, parts in LV.drive_rows(drive):
      grid.add_row(label, rich(parts))
    self.query_one("#conn-drive", Static).update(grid)
    for name, shown in LV.drive_buttons(drive).items():
      self.query_one(f"#conn-drive-{name}", Button).display = shown

  @on(Button.Pressed, "#conn-drive-mount")
  def drive_mount_pressed(self, event):
    event.stop()
    self.app.action_cluster_drive(self.cluster) # (this window's tab: also when opened from the Endpoints)

  @on(Button.Pressed, "#conn-drive-unmount")
  def drive_unmount_pressed(self, event):
    event.stop()
    self.app.unmount_drive(self.cluster)

  @on(Button.Pressed, "#conn-drive-remount")
  def drive_remount_pressed(self, event):
    event.stop()
    self.app.remount_drive(self.cluster)

  @on(Button.Pressed, "#conn-drive-force")
  def drive_force_pressed(self, event):
    event.stop()
    drive = self.app.drive_of(self.cluster)
    def done(yes):
      if yes:
        self.app.unmount_drive(self.cluster, lazy=True)
    self.app.push_screen(ConfirmScreen(*LV.force_question(LV.drive_data(drive))), done)

  links_shown = None

  def show_links(self):
    """The links of this tab (shells and drives for the user's own terminal) and the web links (this whole slurp, in
    the window of every tab), and their sessions: a click on a link shows it (commands, password, Revoke), on a
    session offers to disconnect it"""
    links = LV.shown_links(self.app.link_manager.links, self.cluster.name)
    title = self.query_one("#conn-links-title", Static)
    table = self.query_one("#conn-links", ClickTable)
    table.display = bool(links)
    title.update(Text(LV.LINKS_TITLE, style="bold underline") if links else Text(LV.NO_LINKS, style="dim"))
    if not links:
      return
    rows = [(key, tuple(rich(TV.with_icons(cell, icons.icon)) if cell else "" for cell in cells))
            for key, cells in LV.link_table(links, this_view_link=self.app.this_view_link, this_view=self.app.this_view,
                                            pages=self.app.webui.link_pages())]
    signature = [(k, tuple(str(v) for v in values)) for k, values in rows]
    if signature == self.links_shown:
      return
    old_keys = [k for k, _ in (self.links_shown or [])]
    self.links_shown = signature
    if not table.columns:
      for label in LV.LINK_COLUMNS:
        table.add_column(label, key=label)
    if old_keys == [k for k, _ in rows] and table.row_count == len(rows):
      # the same rows, new values (traffic, durations): update the cells, the view (scrolling, cursor) stays as it is
      columns = [c.key for c in table.ordered_columns]
      for key, values in rows:
        for column, value in zip(columns, values):
          table.update_cell(key, column, value, update_width=True)
      return
    # rows came or went: build anew, but keep where the table was scrolled to (it is wide: often scrolled sideways)
    x, y = table.scroll_x, table.scroll_y
    cursor = table.cursor_row
    table.clear()
    for key, values in rows:
      table.add_row(*values, key=key)
    if 0 <= cursor < table.row_count:
      table.move_cursor(row=cursor, scroll=False)
    table.call_after_refresh(table.scroll_to, x, y, animate=False)

  @on(DataTable.RowSelected, "#conn-links")
  def link_selected(self, event):
    event.stop()
    kind, link_id, session_id = LV.row_of(event.row_key.value)
    link = next((l for l in self.app.link_manager.links if l.id == link_id), None)
    if link is None:
      return
    if kind == "link":
      self.app.push_screen(LinkScreen(link))
      return
    session = next((s for s in link.sessions if s.id == session_id), None)
    if session is None or session.ended is not None:
      return
    def done(yes):
      if yes:
        self.app.link_manager.disconnect(session)
    title, message, button = LV.disconnect_question(session, self.app.this_view(session))
    self.app.push_screen(ConfirmScreen(title, Text.assemble(*message), button), done)

  def on_mount(self):
    self.show_title()
    if self.cluster.destination:
      dest, args = self.cluster.destination, sshsetup.ssh_args(self.cluster.ssh)
      in_background(self, lambda: ssh_config(dest, args), self.got_config, group="ssh-config", connection=None)
    self.set_interval(0.5, self.show)
    self.show()

  def got_config(self, config):
    self.config = config or {}
    self.show()

  def poll_tcp(self):
    """the TCP connection of the ssh process, from ss (every 2 s, in the background)"""
    c = self.cluster.connection
    proc = c.proc if c else None
    if proc is None or proc.poll() is not None or time.monotonic() - self.tcp_time < 2:
      return
    self.tcp_time = time.monotonic()
    pid = proc.pid
    def got(conns):
      self.tcp = conns
    in_background(self, lambda: tcp_connections(process_tree(pid)), got, group="tcp", connection=None)

  def status(self):
    """The course of the current (re)connect, in words"""
    cluster, c = self.cluster, self.cluster.connection
    if c is None or c.state == "new":
      return Text("not connected", style="dim")
    now = time.monotonic()
    if c.state == "ready":
      waiting = c.responding()
      if waiting is not None and waiting > remote.PING_SLOW:
        return Text(f"connected, but no answer to the heartbeat for {waiting:.0f} s "
                    f"(given up after {remote.PING_DEAD} s)", style="bold red")
      return Text(f"connected since {c.ready_at:%Y-%m-%d %H:%M:%S} ({ago((datetime.now() - c.ready_at).total_seconds())})",
                  style="bold green")
    if c.state == "connecting":
      t = cluster.login_terminal
      printed = t is not None and t.vt is not None and any(line.strip() for line in t.vt.display)
      text = Text(f"connecting for {now - c.connecting_since:.0f} s (attempt {max(cluster.attempts, 1)})", style="bold yellow")
      if printed:
        text.append(" · the login may wait for input: answer it in the pane on the right (close this window)",
                    style="yellow")
      return text.append_text(self.site_status()) if cluster.attempts > 1 else text
    if c.state == "closed":
      return Text("disconnected (closed) · Reconnect logs in again", style="bold")
    delay = self.app.RECONNECT_DELAYS[min(cluster.attempts, len(self.app.RECONNECT_DELAYS) - 1)]
    left = max(0, delay - (now - (cluster.broken_at or now)))
    text = Text(f"failed: {c.error or 'the session ended'}" + (f" (ssh exit code {c.exit_code})" if c.exit_code is not None else ""),
                style="bold red")
    if c.wanted:
      text.append(f" · next attempt in {left:.0f} s" if left >= 1 else " · reconnecting", style="red")
    return text.append_text(self.site_status())

  def site_status(self):
    """When the login fails: the cluster may be down; its site's status page (a link), if a rule pack knows it"""
    from ...sites import status_page
    url = status_page(self.cluster.name, self.cluster.destination or "")
    text = Text("\nThe cluster may be down or in maintenance: ", style="yellow")
    if url:
      text.append("check its status page ", style="yellow")
      text.append_text(url_text(url))
      text.append(" (a click opens it)", style="dim")
    else:
      text.append("check the status page of the site (its web pages, or the news of its support)", style="yellow")
    return text

  def on_click(self, event):
    if open_clicked_url(self.app, event): # (the status page in the window's text)
      event.stop()

  def show(self):
    if not self.is_mounted:
      return
    self.show_title()
    self.show_drive()
    self.show_links()
    cluster, c = self.cluster, self.cluster.connection
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold", no_wrap=True)
    grid.add_column()
    def section(title):
      grid.add_row("", "")
      grid.add_row(Text(title, style="bold underline"), "")
    if not cluster.destination:
      grid.add_row("Machine", f"local ({os.uname().nodename}), commands run directly, no SSH")
      self.query_one("#conn-info", Static).update(grid)
      return
    self.poll_tcp()
    grid.add_row("Status", self.status())
    if cluster.ssh:
      grid.add_row("SSH settings", " ".join(sshsetup.ssh_args(cluster.ssh) + [cluster.destination]))
    if cluster.pre_login:
      grid.add_row("Before the login", Text(f"{cluster.pre_login}  " + ("(runs in the login pane when a login without it fails)"
                                                                        if cluster.pre_login_fallback else "(runs in the login pane before every login)")))
    if c is not None:
      grid.add_row("Logged in as", f"{c.user or '-'} on {c.hostname or '-'}" + (f" (home {c.home})" if c.home else ""))
      if c.groups:
        grid.add_row("Groups", ", ".join(c.groups))
      grid.add_row("Session", f"number {c.generation}" + (f", started {c.started_at:%H:%M:%S}" if c.started_at else "")
                   + (f", reconnect attempts {cluster.attempts}" if cluster.attempts > 1 else ""))
    conf = self.config
    if conf is None:
      grid.add_row("Destination", f"{cluster.destination} …")
    elif conf:
      target = f"{conf.get('user', '?')}@{conf.get('hostname', '?')}:{conf.get('port', '?')}"
      grid.add_row("Destination", f"{cluster.destination} → {target}")
      for key, label in [("proxyjump", "Proxy jump"), ("identityfile", "Identity file"),
                         ("serveraliveinterval", "Server alive"), ("connecttimeout", "Connect timeout")]:
        value = conf.get(key)
        if value and value != "none":
          if key == "serveraliveinterval":
            value = f"every {value} s, gives up after {conf.get('serveralivecountmax', '?')} missed"
          grid.add_row(label, value)
    if c is not None:
      section("Command channel")
      now = time.monotonic()
      grid.add_row("Traffic", f"{humanize.naturalsize(c.bytes_sent)} sent, {humanize.naturalsize(c.bytes_received)} received, "
                   f"{c.commands} commands (all sessions)")
      grid.add_row("Waiting", f"{len(c.pending)} commands" + (f", last answer {ago(now - c.last_answer)} ago" if c.last_answer else ""))
      if c.latencies:
        grid.add_row("Heartbeat", f"round trip {c.latencies[-1] * 1000:.0f} ms (average {sum(c.latencies) / len(c.latencies) * 1000:.0f} ms, "
                     f"max {max(c.latencies) * 1000:.0f} ms of {len(c.latencies)}), every {remote.PING_INTERVAL} s when idle")
      else:
        grid.add_row("Heartbeat", f"none yet (sent after {remote.PING_INTERVAL} s without an answer from the cluster)")
      section("SSH process")
      proc = c.proc
      if proc is None:
        grid.add_row("Process", "-")
      else:
        code = proc.poll()
        grid.add_row("Process", f"pid {proc.pid}, " + ("running" if code is None else f"ended with exit code {code}"))
      grid.add_row("Control socket", c.control_path)
      if c.argv:
        grid.add_row("Command", shlex.join(c.argv))
      if self.tcp is None:
        grid.add_row("TCP", "…" if proc is not None and proc.poll() is None else "-")
      elif not self.tcp:
        grid.add_row("TCP", "no TCP connection of the ssh process found")
      for conn in self.tcp or []:
        details = [f"{conn['local']} → {conn['peer']} ({conn['state']})"]
        if conn["bytes_sent"] is not None:
          details.append(f"{humanize.naturalsize(conn['bytes_sent'])} sent, {humanize.naturalsize(conn['bytes_received'] or 0)} received "
                         "(the whole connection, shells included)")
        if conn["rtt"] is not None:
          details.append(f"rtt {conn['rtt']:.1f} ms" + (f", {conn['retrans']:.0f} retransmissions" if conn["retrans"] else "")
                         + (f", last data received {conn['lastrcv'] / 1000:.1f} s ago" if conn["lastrcv"] is not None else ""))
        grid.add_row("TCP", "\n".join(details))
      t = cluster.login_terminal
      lines = [line.rstrip() for line in t.vt.display if line.strip()] if t is not None and t.vt is not None else []
      if lines:
        section("Login output")
        for line in lines[-10:]:
          grid.add_row("", Text(line))
      section("Events")
      for when, text in list(c.events)[-25:][::-1]:
        style = "red" if any(w in text for w in ("ended", "no answer", "failed")) else "green" if "connected as" in text else ""
        grid.add_row(f"{when:%H:%M:%S}", Text(text, style=style))
    self.query_one("#conn-info", Static).update(grid)
    self.shown = grid

  @on(Button.Pressed, "#conn-check-button")
  def check_pressed(self, event):
    """The check of the add dialog for this tab: in a window with a terminal, as the login goes"""
    event.stop()
    from .dialogs import SshCheckScreen
    cluster = self.cluster
    self.app.push_screen(SshCheckScreen(cluster.destination, cluster.ssh, cluster.pre_login, cluster.pre_login_fallback))

  @on(Button.Pressed, "#conn-reconnect")
  def action_reconnect(self):
    """Log in again: the window closes and the login comes up in the pane, with the focus"""
    if self.cluster.destination:
      self.app.reconnect(self.cluster)
      self.dismiss()

  @on(Button.Pressed, "#conn-disconnect")
  def disconnect_pressed(self):
    self.app.disconnect(self.cluster)
    self.show()

  @on(Button.Pressed, "#conn-close")
  def action_close(self):
    self.dismiss()
