"""The window of an endpoint that is no tab (S3, SMB, WebDAV, Globus), as the connection window of a tab: where it
points, its settings (its secrets: only whether the keyring has them), its connection (its state, its last test, what
reaches it), the transfers that use it, and the course of its tests; Test, Edit…, Disconnect, Copy address"""
import threading

from rich.table import Table
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Static

from ... import endpointview as EV
from ...transfer import endpoints as E, rclone as RC, secrets as S
from ...resources import icons

# What the window shows and says is decided in slurp/endpointview.py (the web UI's window shows the same): here the
# TUI's names for it, and its parts as Rich tables
LABELS, SECRET_LABELS, LEVELS, STYLES = EV.LABELS, EV.SECRET_LABELS, EV.LEVELS, EV.STYLES
level_of, address_of = EV.level_of, EV.address_of

def drawn(rows, first="bold"):
  """Rows of a view model ([(label, parts)]; one without a label: only its text) as a Rich grid (or Text)"""
  if len(rows) == 1 and rows[0][0] is None:
    return Text.assemble(*rows[0][1])
  g = Table.grid(padding=(0, 2))
  g.add_column(style=first, no_wrap=True)
  g.add_column()
  for label, parts in rows:
    g.add_row(label, Text.assemble(*parts))
  return g

class EndpointScreen(ModalScreen):
  """An endpoint (no tab): its window, refreshed every second"""
  DEFAULT_CSS = """
  EndpointScreen { align: center middle; }
  #epd-dialog { width: 110; max-width: 98%; height: 90%; border: thick $accent; background: $surface; padding: 0 1; }
  #epd-dialog.-good { border: thick $success; }
  #epd-dialog.-warn { border: thick $warning; }
  #epd-dialog.-bad { border: thick $error; }
  #epd-title { text-style: bold; height: 1; margin-bottom: 1; }
  #epd-body { height: 1fr; }
  .epd-head { text-style: bold underline; height: auto; }
  .epd-part { height: auto; margin-bottom: 1; }
  #epd-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #epd-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close"), Binding("t", "test", "Test"), Binding("e", "edit", "Edit")]

  def __init__(self, eid):
    super().__init__()
    self.eid = eid
    self.rclone = None # (rclone's version here: asked once, when it opens; None: being asked, (): none here)
    self.server = None # (what its server says of itself: [(label, value)]; None: being asked)
    self.server_for = None # (the last test it was asked after)

  def compose(self) -> ComposeResult:
    with Vertical(id="epd-dialog"):
      yield Static(id="epd-title")
      with VerticalScroll(id="epd-body"):
        for part, head in EV.WINDOW_PARTS:
          yield Static(head, classes="epd-head")
          yield Static(id=f"epd-{part}", classes="epd-part")
      with Horizontal(id="epd-buttons"):
        yield Button("Copy address", id="epd-copy", compact=True, tooltip=EV.TIPS["copy"])
        yield Button(icons.label("check", "Test"), id="epd-test", variant="primary", compact=True, tooltip=f"{EV.TIPS['test']} (t)")
        yield Button(icons.label("edit", "Edit…"), id="epd-edit", compact=True, tooltip=f"{EV.TIPS['edit_window']} (e)")
        yield Button(icons.label("disconnect", "Disconnect"), id="epd-disconnect", variant="error", compact=True)
        yield Button("Close", id="epd-close", compact=True)

  def on_mount(self):
    S.forget() # (it opens: what the keyring has is read again)
    e = self.endpoint()
    if e is not None and e.kind in RC.KINDS:
      self.ask_rclone()
    self.ask_server()
    self.show()

  def ask_rclone(self):
    """rclone's version on this machine, in a thread (rclone version: a process, a moment; one that hangs: 20 s)"""
    def work():
      found = RC.version() or ()
      self.app.call_from_thread(self.got_rclone, found)
    threading.Thread(target=work, daemon=True, name="rclone version").start()

  def got_rclone(self, found):
    self.rclone = found
    if self.is_attached:
      self.show()

  def ask_server(self):
    """What its server says of itself (software, version, protocol, space), in a thread; again after each test"""
    e = self.endpoint()
    if e is None or e.definition is None:
      return
    self.server, self.server_for = None, self.manager.endpoint_tested.get(self.eid)
    from ...transfer import probe
    def work():
      try:
        rows = probe.server_info(e.definition)
      except Exception as err:
        rows = EV.not_asked(err)
      self.app.call_from_thread(self.got_server, rows)
    threading.Thread(target=work, daemon=True, name=f"server info {e.name}").start()

  def got_server(self, rows):
    if self.is_attached:
      self.server = rows
      self.show()
    self.set_interval(1, self.show)

  @property
  def manager(self):
    return self.app.transfers

  def endpoint(self):
    m = self.manager
    return next((e for e in E.listing(self.app, m.endpoint_store, m.endpoint_status) if e.id == self.eid), None)

  def show(self):
    e = self.endpoint()
    if e is None or e.definition is None: # (deleted meanwhile)
      self.dismiss()
      return
    d = e.definition
    title, level = EV.window_title(EV.data_of(e))
    self.query_one("#epd-title", Static).update(Text.assemble(*title))
    dialog = self.query_one("#epd-dialog")
    for other in STYLES:
      dialog.set_class(other == level, f"-{other}")
    self.query_one("#epd-settings", Static).update(self.settings_grid(d))
    if self.server is not None and self.manager.endpoint_tested.get(self.eid) != self.server_for: # (tested again: asked again)
      self.ask_server()
    self.query_one("#epd-server", Static).update(self.server_grid())
    self.query_one("#epd-connection", Static).update(self.connection_grid(e))
    self.query_one("#epd-used", Static).update(self.used_text())
    self.query_one("#epd-course", Static).update(self.course_grid())
    self.query_one("#epd-disconnect", Button).disabled = not e.connected

  def settings_grid(self, d):
    # (its secrets: only whether the keyring has them: never a value; asked once, not every second)
    return drawn(EV.settings_rows(d, E.secrets_there(d) if d.secrets else {}))

  def server_grid(self):
    return drawn(EV.server_rows(self.server))

  def connection_grid(self, e):
    globus = None
    if e.kind == "globus":
      from ...transfer import globus as G
      ok, why = G.available()
      logged = ok and G.logged_in()
      globus = {"ok": ok, "why": why, "logged_in": logged, "consented": G.consented() if logged and e.definition.settings.get("needs_consent") else ()}
    return drawn(EV.connection_rows(EV.data_of(e), e.definition, self.manager.endpoint_tested.get(e.id), self.rclone,
                                    S.available()[1] if e.kind in RC.KINDS else "", globus))

  def used_text(self):
    return drawn(EV.used_rows(self.eid, self.manager.transfers))

  def course_grid(self):
    return drawn(EV.course_rows(self.manager.endpoint_events.get(self.eid, [])), first="dim")

  # ---- the buttons
  @on(Button.Pressed, "#epd-test")
  def action_test(self):
    e = self.endpoint()
    if e is not None:
      self.app.test_endpoint(e)
      self.show()

  @on(Button.Pressed, "#epd-edit")
  def action_edit(self):
    e = self.endpoint()
    if e is not None:
      self.app.edit_endpoint(e, e.kind)

  @on(Button.Pressed, "#epd-disconnect")
  def disconnect_pressed(self):
    if self.endpoint() is not None:
      self.manager.endpoint_status[self.eid] = ("not connected", "")
      self.manager.endpoint_event(self.eid, EV.DISCONNECTED, "not connected")
      self.show()

  @on(Button.Pressed, "#epd-copy")
  def copy_pressed(self):
    e = self.endpoint()
    if e is not None and address_of(e.definition):
      from .dialogs import copy_text
      copy_text(self.app, address_of(e.definition), "the address")

  @on(Button.Pressed, "#epd-close")
  def action_close(self):
    self.dismiss()
