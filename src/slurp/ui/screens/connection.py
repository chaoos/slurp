"""The connection window of a tab"""

import time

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


from ...cluster.remote import HEALTH_STYLES, in_background
from ..widgets import ClickTable, open_clicked_url, url_text
from ... import connview as CV, linkview as LV, transferview as TV
from .links import LinkScreen, rich
from .dialogs import ConfirmScreen

process_tree, tcp_connections, ssh_config, ago = CV.process_tree, CV.tcp_connections, CV.ssh_config, CV.ago # (connview.py's)

def rich_text(parts, base=False):
  """Parts of connview.py as a Text: [(text, style)], a link as (text, "link", its URL). base: the first part's style
  is the whole text's (what follows adds its own to it: the course of a connect is bold throughout)"""
  parts = list(parts)
  text = Text(style=parts[0][1]) if base and parts else Text()
  for part in parts:
    text.append_text(url_text(part[2])) if len(part) > 2 and part[1] == "link" else text.append(part[0], style=part[1])
  return text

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
          yield Button("Check…", id="conn-check-button", compact=True, tooltip=CV.CHECK_TIP)
          yield Button(icons.label("reconnect", "Reconnect"), id="conn-reconnect", variant="primary", tooltip=CV.RECONNECT_TIP, compact=True)
          yield Button(icons.label("disconnect", "Disconnect"), id="conn-disconnect", variant="error", compact=True)
        yield Button("Close", id="conn-close", compact=True)

  def show_title(self):
    parts, level = CV.title(self.cluster)
    text = rich_text(parts)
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
    return rich_text(CV.status(self.cluster, self.app.RECONNECT_DELAYS), base=True)

  def site_status(self):
    """When the login fails: the cluster may be down; its site's status page (a link), if a rule pack knows it"""
    return rich_text(CV.site_status(self.cluster))

  def on_click(self, event):
    if open_clicked_url(self.app, event): # (the status page in the window's text)
      event.stop()

  def show(self):
    if not self.is_mounted:
      return
    self.show_title()
    self.show_drive()
    self.show_links()
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold", no_wrap=True)
    grid.add_column()
    if not self.cluster.destination:
      for label, parts in CV.rows(self.cluster):
        grid.add_row(label, rich_text(parts, base=label == "Status"))
      self.query_one("#conn-info", Static).update(grid)
      return
    self.poll_tcp()
    for label, parts in CV.rows(self.cluster, self.config, self.tcp, self.app.RECONNECT_DELAYS):
      if parts is None: # (a section's title)
        grid.add_row("", "")
        grid.add_row(Text(label, style="bold underline"), "")
      else:
        grid.add_row(label, rich_text(parts, base=label == "Status"))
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
    self.app.disconnect(self.cluster, tell=True)
    self.show()

  @on(Button.Pressed, "#conn-close")
  def action_close(self):
    self.dismiss()
