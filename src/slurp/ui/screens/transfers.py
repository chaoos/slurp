"""Transfers: the top-level tab Transfers (its list, a subtab for each transfer shown), the wizard that sets one up
(source, destination, check, how, when, summary: Go), and a window that picks paths on any tab"""

import asyncio
import os
import time
from datetime import datetime

from rich.progress_bar import ProgressBar as RichProgressBar
from rich.style import Style
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, ContentSwitcher, DataTable, Input, Label, ProgressBar, RadioButton, RadioSet, Select, Static

from ... import transferlist as TL, transferview as TV, transferwizard as TW, endpointview as EV # noqa: F401 (the view models, for both frontends: of the list and the tab, of what the windows here share, of the wizard, of the endpoints)
from ...cluster.listing import listing
from ...cluster.remote import in_background
from ...transfer import endpoints as E, model as M, plan as P, rsync as R, runner as RN
from ...transfer.host import Host
from ...transfer.manager import site_of
from ...resources import icons
from ..widgets import ClickTable, TimePlot
from .base import SplitScreen
from .dialogs import ConfirmScreen, copy_text
from .files import expand_path, home_of, with_places

# What the windows here share (a transfer's state, its route, its ends, the flow, the check's steps, an endpoint's
# state) is decided in slurp/transferview.py, for the web UI too. Here: the TUI's names for it, its texts as Rich Text
# with the icons of the set in use.
STATE_STYLES, STATE_ICONS, ROUTE_SHORT, TOOLS, RUNS_SHORT = TV.STATE_STYLES, TV.STATE_ICONS, TV.ROUTE_SHORT, TV.TOOLS, TV.RUNS_SHORT
RUNS_WHERE, STORE_KINDS, DIRECT = TV.RUNS_WHERE, TV.STORE_KINDS, TV.DIRECT
when_text, shown_percent, human, rate_text, route_text, relayed, how_text = (
  TV.when_text, TV.shown_percent, TV.human, TV.rate_text, TV.route_text, TV.relayed, TV.how_text)
if_slurp_closes = TV.if_slurp_closes

def text_of(parts, icon=icons.icon):
  """Parts of a view model ([(text, style)], an icon by its name) as a Rich Text; icon: a name's glyph in the set in use"""
  return Text.assemble(*TV.with_icons(parts, icon))

def key_icon(name):
  return icons.icon(name) or "*" # (no icons: a star marks the line of a login)

def state_text(t):
  return text_of(TV.state_parts(t))

class ListBar(RichProgressBar):
  """The bar of the list: as the job list's (Rich's, 8 wide); its text is its percent, so that the list, refreshed in
  place, updates the cell only when it changed"""
  def __str__(self):
    return f"{self.completed:.0f}%"

def bar(percent, width=8):
  """How far it is, as in the job list ("" when not known)"""
  if percent is None:
    return ""
  return ListBar(total=100, completed=max(0.0, min(100.0, percent)), width=width)

def dot(cluster):
  """● connected, ◌ connecting, ○ not connected (this machine: ⌂; a closed tab: ✕)"""
  mark, style = TV.dot_parts(TV.end_data(cluster))
  return Text(mark, style=style)

def login_line(route, login, src_name, dst_name, scope=None):
  """Under the flow of a direct route: how the one that runs rsync logs in to the other (the key, your login)"""
  return text_of(TV.login_parts(route, login, src_name, dst_name, scope), key_icon)

def flow_diagram(route, runs_on, src, dst, src_name, dst_name, job="", moving=None, rate=None, estimate=None, measuring=False,
                 src_kind="", dst_kind="", login="", scope=None):
  """How the data flows, as boxes and arrows (transferview.flow, drawn in characters by flow_lines): the source, slurp
  (the relay between two clusters), the destination; on each arrow how (push, pull, relay, the same filesystem), under
  it the bandwidth measured (rate; measuring: not yet), under each box what runs there, and below all the estimate (a
  line of words). src, dst: the tabs of the ends (None: not open, or no tab); moving: a frame number while it runs (a
  dot moves along the arrows); src_kind, dst_kind: the kinds of ends that are no tab (s3, smb, webdav)"""
  flow = TV.flow(route, runs_on, TV.end_data(src), TV.end_data(dst), src_name, dst_name, job, src_kind, dst_kind, login, scope)
  return Text("\n").join(text_of(line, key_icon) for line in TV.flow_lines(flow, moving, rate, measuring, estimate))

# New folder… on a tab: made, and shown to be writable (a marker written and deleted in it)
MAKE_FOLDER = 'mkdir -p -- "$1" || exit 1\nf="$1/.slurp-test-$$"\n{ : > "$f"; } 2>/dev/null || { echo "$1 cannot be written" >&2; exit 1; }\nrm -f -- "$f"\n'


class TransferLoginScreen(ModalScreen[bool]):
  """Your login for a direct route: a terminal on the cluster that runs rsync, where you answer what the other
  cluster asks (a password, a one-time code; slurp keeps nothing of it); dismissed with True once it is open"""
  DEFAULT_CSS = """
  TransferLoginScreen { align: center middle; }
  #tl-dialog { width: 96%; height: 80%; border: thick $accent; background: $surface; padding: 0 1; }
  #tl-title { text-style: bold; height: auto; margin: 1 0 0 0; }
  #tl-note { height: auto; color: $text-muted; }
  #tl-status { height: 1; }
  #tl-buttons { height: auto; align-horizontal: right; margin: 1 0 0 0; }
  #tl-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close"), Binding("ctrl+right_square_bracket", "close", "Close", priority=True)]

  def __init__(self, title, argv, note):
    super().__init__()
    self.title_text, self.argv, self.note = title, argv, note
    self.session = None
    self.closing = False

  def compose(self) -> ComposeResult:
    from ..terminal import TerminalView
    with Vertical(id="tl-dialog"):
      yield Static(self.title_text, id="tl-title", markup=False)
      yield Static(self.note, id="tl-note", markup=False)
      yield Static(id="tl-status")
      yield TerminalView(session=self.new_session())
      with Horizontal(id="tl-buttons"):
        yield Button("Again", id="tl-again", compact=True, tooltip="log in once more")
        yield Button("Close", id="tl-close", variant="primary", compact=True, tooltip="close (Ctrl-] while it runs)")

  def new_session(self):
    from ..terminal import TerminalSession
    self.session = TerminalSession(self.app, self.argv, self.title_text)
    return self.session

  def on_mount(self):
    from ..terminal import TerminalView
    view = self.query_one(TerminalView)
    view.focus()
    self.call_after_refresh(view.attach)
    self.set_interval(0.3, self.show_status)

  def show_status(self):
    s = self.session
    words, style = TV.login_status(s is not None and s.done, s.code if s is not None else None)
    self.query_one("#tl-status", Static).update(Text(words, style=style))
    if s is not None and s.done and s.code == 0 and not self.closing: # (open: back to where it was asked, after a moment to see it)
      self.closing = True
      self.set_timer(1.2, lambda: self.dismiss(True) if self.is_attached else None)

  @on(Button.Pressed, "#tl-again")
  def again(self, event):
    event.stop()
    from ..terminal import TerminalView
    if self.session is not None and not self.session.done:
      self.session.terminate()
    view = self.query_one(TerminalView)
    view.own_session = self.new_session()
    view.focus()
    self.call_after_refresh(view.attach)

  @on(Button.Pressed, "#tl-close")
  def action_close(self, event=None):
    if event is not None:
      event.stop()
    if self.session is not None and not self.session.done:
      self.session.terminate()
    self.dismiss(bool(self.session is not None and self.session.done and self.session.code == 0))

def open_login(app, t, then=None):
  """Your login of a direct route t (in a terminal on the cluster that runs rsync); then(ok) after it"""
  try:
    cluster, script, args = app.transfers.login_parts(t)
  except Exception as e:
    app.notify(f"cannot log in: {e}", title=t.name, severity="error")
    return
  if cluster.destination and (cluster.connection is None or not cluster.connection.ready):
    app.notify(f"connect {cluster.name} first", title=t.name, severity="warning")
    return
  command = ["sh", "-c", script, "sh", *args]
  argv = cluster.connection.command_argv(command, interactive=True) if cluster.destination else command
  other = t.dest_name if t.route == "direct-push" else t.source_name
  def done(ok):
    app.transfers.logins.pop(t.id, None)
    if ok:
      t.event(TV.login_opened(cluster.name, other))
    if then is not None:
      then(bool(ok))
  app.push_screen(TransferLoginScreen(TV.login_title(cluster.name, other), argv, TV.login_note(cluster.name, other)), done)

class PickPathsScreen(ModalScreen):
  """Pick paths on a tab: a directory listing (Enter or a click: into a folder), Space marks entries (several:
  multi), a pattern (*.h5: the listing shows its matches), Choose. Dismissed with [paths] (the marked ones, the folder
  shown, or the pattern in it), or None"""
  DEFAULT_CSS = """
  PickPathsScreen { align: center middle; }
  #pp-dialog { width: 110; max-width: 96%; height: 90%; border: thick $accent; background: $surface; padding: 1 2; }
  #pp-title { text-style: bold; height: auto; }
  #pp-bar { height: auto; margin-top: 1; }
  #pp-bar Button { margin-right: 1; }
  #pp-path { width: 1fr; }
  #pp-places { height: auto; margin-top: 1; }
  #pp-places Button { margin-right: 1; }
  #pp-list { height: 1fr; margin-top: 1; }
  #pp-status { height: auto; color: $text-muted; }
  #pp-pattern-row { height: auto; margin-top: 1; }
  #pp-pattern { width: 1fr; margin-right: 1; }
  #pp-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #pp-new-row { height: auto; margin-top: 1; display: none; }
  #pp-new-row.-open { display: block; }
  #pp-new-name { width: 1fr; margin-right: 1; }
  #pp-new-row Button { margin-left: 1; }
  #pp-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel"), Binding("space", "mark", "Mark"), Binding("backspace", "up", "Up", show=False),
              Binding("r", "reload", "Reload")]

  def __init__(self, cluster, start="", multi=True, title="", lister=None, name="", maker=None):
    super().__init__()
    self.cluster, self.multi = cluster, multi
    self.lister = lister # (instead of a tab: lister(path) -> entries, e.g. of a Globus collection)
    self.maker = maker   # (with a lister: maker(path) makes a folder there and shows it writable -> a note or ""; raises with why not)
    self.made = set()    # (folders made here: shown in their folder also while empty, e.g. on S3, which keeps no empty folders)
    self.path = TW.pick_start(start, home_of(cluster) if cluster is not None else "", cluster is None)
    self.entries, self.marked = [], set()
    self.title_text = title or TW.pick_title(name or (cluster.name if cluster is not None else "?"), multi)

  def compose(self) -> ComposeResult:
    with Vertical(id="pp-dialog"):
      yield Static(self.title_text, id="pp-title", markup=False)
      with Horizontal(id="pp-bar"):
        yield Button("↑ Up", id="pp-up", compact=True, tooltip="the folder above (Backspace)")
        yield Input(self.path, id="pp-path", tooltip=TW.PATH_TIP)
        yield Button(icons.label("reload", "Reload"), id="pp-reload", compact=True, tooltip="list the folder shown again (r)")
      yield Horizontal(id="pp-places")
      yield ClickTable(id="pp-list", cursor_type="row", zebra_stripes=True)
      yield Static(id="pp-status")
      if self.multi:
        with Horizontal(id="pp-pattern-row"):
          yield Input(placeholder=TW.PATTERN_PLACEHOLDER, id="pp-pattern", tooltip=TW.PATTERN_TIP)
          yield Button("Choose the pattern", id="pp-choose-pattern", compact=True, disabled=True)
      if not self.multi: # (the destination: a new folder in the one shown)
        with Horizontal(id="pp-new-row"):
          yield Input(placeholder=TW.NEW_FOLDER_PLACEHOLDER, id="pp-new-name")
          yield Button("Create", id="pp-new-create", variant="primary", compact=True)
          yield Button("Cancel", id="pp-new-cancel", compact=True)
      with Horizontal(id="pp-buttons"):
        if not self.multi:
          yield Button("New folder…", id="pp-new", compact=True, tooltip=TW.NEW_FOLDER_TIP)
        yield Button("Cancel", id="pp-cancel", compact=True)
        if self.multi:
          yield Button("Choose the marked", id="pp-marked", compact=True, disabled=True)
        yield Button("Choose this folder", id="pp-here", variant="primary", compact=True)

  def on_mount(self):
    table = self.query_one("#pp-list", ClickTable)
    for key, label in (("mark", " "), ("name", "Name"), ("size", "Size"), ("mtime", "Modified")):
      table.add_column(label, key=key)
    if self.lister is None:
      with_places(self, self.cluster, self.show_places)
    self.go(self.path)
    table.focus()

  def show_places(self, places):
    bar_ = self.query_one("#pp-places", Horizontal)
    bar_.remove_children()
    buttons = []
    for label, path in places:
      button = Button(label, classes="pp-place", compact=True, tooltip=path)
      button.place = path
      buttons.append(button)
    bar_.mount(*buttons)

  def go(self, path, keep=False):
    """List path (keep: the same folder again, its marks and the cursor kept where they still are)"""
    self.query_one("#pp-status", Static).update(Text(f"listing {path} …", style="dim"))
    self.asked = asked = object() # (only the latest listing is shown: an earlier one that comes later, e.g. the start
    # folder after a path typed, is dropped)
    field = self.query_one("#pp-path", Input)
    before = field.value # (what the path field had: typed into since, it is not overwritten by the listing)
    def work():
      try:
        if self.lister is not None:
          entries = self.lister(path)
          return TW.pick_where(path, True), entries, "" # (a Globus home: its entries, the path as Globus names it)
        return path, listing(path, 20000)[1], ""
      except OSError as e:
        return None, None, str(e)
      except Exception as e: # (Globus)
        return None, None, getattr(e, "words", None) or str(e)
    def listed(result):
      if result is None or self.asked is not asked:
        return
      where, entries, error = result
      if where is None:
        self.query_one("#pp-status", Static).update(Text(error, style="red"))
        return
      table = self.query_one("#pp-list", ClickTable)
      cursor = table.cursor_row if keep else 0
      entries = TW.pick_entries(entries, self.made, where, time.time()) # (made here, not listed (S3: none in it yet): there all the same)
      names = {e["name"] for e in entries}
      self.path, self.entries, self.marked = where, entries, (self.marked & names if keep else set())
      if field.value == before:
        field.value = where
      self.populate()
      if keep and table.row_count:
        table.move_cursor(row=min(cursor, table.row_count - 1))
    in_background(self, work, listed, group="pp-list", name="listing the folder",
                  connection=self.cluster.connection if self.cluster is not None and self.cluster.destination else None)

  def populate(self):
    table = self.query_one("#pp-list", ClickTable)
    table.clear()
    pattern = self.pattern()
    if TW.pick_up_row(self.path, pattern):
      table.add_row("", Text("..", style="bold"), "", "", key="..")
    shown = TW.pick_shown(self.entries, pattern)
    for e in shown:
      table.add_row("✓" if e["name"] in self.marked else "", Text(e["name"] + ("/" if e["dir"] else ""), style="bold blue" if e["dir"] else ""),
                    "" if e["dir"] else human(e["size"]), TW.pick_mtime(e), key=e["name"])
    status = TW.pick_status(self.path, len(self.marked), pattern, len(shown), self.multi, "Space marks, Enter: into a folder", "Enter: into a folder")
    self.query_one("#pp-status", Static).update(Text(status, style="dim"))
    for b in self.query("#pp-marked").results(Button):
      b.disabled = not self.marked
    for b in self.query("#pp-choose-pattern").results(Button):
      b.disabled = not pattern

  def new_folder(self):
    """Create: the folder named in the folder shown (a tab: mkdir there; Globus, S3, SMB, WebDAV: theirs), then into it"""
    name = self.query_one("#pp-new-name", Input).value.strip()
    status = self.query_one("#pp-status", Static)
    if not TW.folder_name_ok(name):
      status.update(Text(TW.BAD_FOLDER_NAME, style="yellow"))
      return
    path = self.full(name)
    if any(e["name"] == name for e in self.entries):
      status.update(Text(f"{name} is there already: into it", style="dim"))
      self.close_new()
      self.go(path)
      return
    status.update(Text(f"creating {path} …", style="yellow"))
    def work():
      try:
        if self.lister is not None:
          if self.maker is None:
            return TW.NO_MAKER, ""
          note = self.maker(path) # (Globus: its mkdir is the write test; its answer is no note)
          return "", note if isinstance(note, str) else ""
        from ...cluster.remote import run_cmd
        result = run_cmd(["sh", "-c", MAKE_FOLDER, "sh", path], timeout=60, retry=False)
        if result.returncode == 0:
          return "", ""
        return (result.stderr or "").strip()[:200] or f"mkdir ended with {result.returncode}", ""
      except Exception as e:
        return getattr(e, "words", None) or str(e), ""
    def made(result):
      if result is None:
        return
      error, note = result
      if error:
        status.update(Text(f"not created: {error}", style="red"))
        self.app.notify(f"{path} not created: {error}", severity="error", timeout=8)
        return
      self.close_new()
      self.made.add(path)
      message, seconds = TW.made_note(path, note)
      self.app.notify(message, timeout=seconds)
      self.go(path)
    in_background(self, work, made, group="pp-mkdir", name="creating the folder",
                  connection=self.cluster.connection if self.cluster is not None and self.cluster.destination else None)

  def close_new(self):
    row = self.query_one("#pp-new-row")
    row.remove_class("-open")
    self.query_one("#pp-new-name", Input).value = ""
    self.query_one("#pp-list", ClickTable).focus()

  @on(Input.Submitted, "#pp-new-name")
  def new_name_submitted(self, event):
    event.stop()
    self.new_folder()

  def pattern(self):
    """The pattern typed ("" when none, or in a picker without one: the destination's)"""
    found = list(self.query("#pp-pattern").results(Input))
    return TW.pick_pattern(found[0].value if found else "")

  @on(Input.Changed, "#pp-pattern")
  def pattern_typed(self, event):
    event.stop()
    self.populate()

  @on(Input.Submitted, "#pp-pattern")
  def pattern_submitted(self, event):
    event.stop()
    if self.pattern():
      self.dismiss([self.full(self.pattern())])

  def full(self, name):
    return TW.pick_full(self.path, name)

  @on(ClickTable.RowSelected, "#pp-list")
  def selected(self, event):
    event.stop()
    name = event.row_key.value
    if name == "..":
      self.action_up()
      return
    entry = next((e for e in self.entries if e["name"] == name), None)
    if entry and entry["dir"]:
      self.go(self.full(name))
    elif entry and self.multi:
      self.toggle(name)

  def toggle(self, name):
    if name in ("..", None):
      return
    self.marked ^= {name}
    table = self.query_one("#pp-list", ClickTable)
    row = table.cursor_row
    self.populate()
    table.move_cursor(row=min(row + 1, table.row_count - 1))

  def action_mark(self):
    if not self.multi:
      return
    table = self.query_one("#pp-list", ClickTable)
    if table.row_count:
      self.toggle(table.coordinate_to_cell_key((table.cursor_row, 0)).row_key.value)

  def action_reload(self):
    self.go(self.path, keep=True)

  def action_up(self):
    if TW.pick_parent(self.path) is not None:
      self.go(TW.pick_parent(self.path))

  @on(Input.Submitted, "#pp-path")
  def typed(self, event):
    event.stop()
    self.go(TW.pick_typed(event.value, "", True) if self.lister is not None else expand_path(event.value, home_of(self.cluster) or "/"))

  @on(Button.Pressed)
  def pressed(self, event):
    bid = event.button.id or ""
    if event.button.has_class("pp-place"):
      event.stop()
      self.go(event.button.place)
    elif bid == "pp-up":
      event.stop()
      self.action_up()
    elif bid == "pp-reload":
      event.stop()
      self.action_reload()
    elif bid == "pp-new":
      event.stop()
      self.query_one("#pp-new-row").add_class("-open")
      self.query_one("#pp-new-name", Input).focus()
    elif bid == "pp-new-create":
      event.stop()
      self.new_folder()
    elif bid == "pp-new-cancel":
      event.stop()
      self.close_new()
    elif bid == "pp-cancel":
      event.stop()
      self.dismiss(None)
    elif bid == "pp-marked":
      event.stop()
      self.dismiss([self.full(n) for n in sorted(self.marked)])
    elif bid == "pp-here":
      event.stop()
      self.dismiss([self.path])
    elif bid == "pp-choose-pattern" and self.pattern():
      event.stop()
      self.dismiss([self.full(self.pattern())])

  def action_cancel(self):
    self.dismiss(None)

def select(radio_set, button):
  """Press one button of a radio set from code (None: none): the others off, and the set knows which one is pressed.
  The set is told directly, its buttons' messages held back: while a RadioSet.Changed is handled it would hear nothing
  of them (two stayed pressed), and a button turned off it turns on again (a radio set never has none). The caller
  does what follows from the choice."""
  with radio_set.prevent(RadioButton.Changed):
    for b in radio_set.query(RadioButton).results(RadioButton):
      if b is not button and b.value:
        b.value = False
    if button is not None:
      button.value = True
  radio_set._pressed_button = button

STEP_STATE, STEP_ORDER = TV.STEP_STATE, TV.STEP_ORDER

def plan_text(plan, spinner=""):
  """The steps of a check, as they came"""
  return text_of(TV.plan_parts(plan, spinner))

def routes_text(plan):
  """The routes: possible or not, speed, estimate"""
  return text_of(TV.routes_parts(plan))

def globus_text(plan):
  return text_of(TV.globus_parts(plan))

class TransferWizard(ModalScreen):
  """Set up a transfer: 1 source and 2 destination (each an endpoint and its paths), 3 options (checksums,
  compression, a speed limit), 4 route (the check, the choice of what it found, where it runs; a route that did not
  pass will do: Run now checks first), 5 summary (Add). A transfer runs only on Run now. Dismissed with
  {"transfer": Transfer, "go": bool} or None. editing: a transfer whose settings it changes (its id stays)"""
  STEPS, ROUTE_ORDER = TW.STEPS, TW.ROUTE_ORDER # (what the steps offer, ask and refuse: slurp/transferwizard.py, the web UI's too)
  DEFAULT_CSS = """
  TransferWizard { align: center middle; }
  #tw-dialog { width: 120; max-width: 98%; height: 94%; border: thick $accent; background: $surface; padding: 0 2; }
  #tw-title { text-style: bold; margin: 1 0 0 0; height: auto; }
  #tw-steps { height: 1; margin-bottom: 1; }
  #tw-steps Button { margin-right: 1; }
  #tw-steps Button:disabled { color: $text-disabled; }
  #tw-switch { height: 1fr; }
  #tw-switch > VerticalScroll { height: 1fr; }
  .tw-row { height: auto; margin-top: 1; }
  .tw-row Label { padding: 0 1 0 0; width: auto; }
  .tw-row Button { margin-right: 1; }
  .tw-note { color: $text-muted; height: auto; }
  .tw-warn { color: $warning; height: auto; }
  #tw-src-tab, #tw-dst-tab { width: 40; }
  #tw-src-paths { height: auto; max-height: 12; border: round $panel; padding: 0 1; }
  #tw-src-path, #tw-dst-path { width: 1fr; }
  #tw-check-steps, #tw-globus { height: auto; }
  #tw-globus { margin-top: 1; }
  #tw-route, #tw-runs-on, #tw-when { height: auto; width: 1fr; }
  #tw-job { height: auto; border: round $panel; padding: 0 1; margin-top: 1; }
  #tw-partition, #tw-time, #tw-account { width: 24; margin-right: 2; }
  #tw-account-list { width: 32; margin-right: 2; }
  #tw-bwlimit, #tw-every, #tw-daily, #tw-job-id { width: 16; margin-right: 2; }
  #tw-at { width: 24; margin-right: 2; }
  #tw-key-warning { height: auto; color: $warning; border: round $warning; padding: 0 1; display: none; }
  #tw-login-box { height: auto; border: round $panel; padding: 0 1; margin-top: 1; display: none; }
  #tw-login { height: auto; width: 1fr; }
  #tw-login-row { margin-top: 0; }
  #tw-login-state { width: 1fr; }
  #tw-name { width: 1fr; }
  #tw-summary { height: auto; }
  #tw-flow, #tw-summary-flow { height: auto; margin: 1 0; }
  #tw-buttons { height: auto; align-horizontal: right; margin: 1 0; }
  #tw-buttons Button { margin-left: 1; }
  #tw-missed { width: 40; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, app, editing=None, source_cluster=None, draft=None):
    super().__init__()
    from ...transfer import secrets as S
    S.forget() # (it opens: what the keyring has is read again, for the endpoints it offers)
    self.editing = editing
    self.step = 0
    self.plan = dict(editing.plan) if editing else {}
    self.checking = None # (the stop event of a check under way)
    self.checked_for = None # (what the plan was made for: source, paths, destination)
    self.offline = []       # (editing: the ends not connected, so not checked again)
    manager = app.transfers
    # (the endpoints it offers: this machine, the cluster tabs, Globus collections; the others come with their movers)
    self.endpoints = [e for e in E.listing(app, manager.endpoint_store, manager.endpoint_status) if e.is_tab or e.kind in ("globus", *E.RCLONE_KINDS)]
    self.tested = set() # (Globus endpoints tested in the wizard: once)
    by_id = {e.id: e for e in self.endpoints}
    draft = draft or {}
    if editing:
      self.src_id, self.dst_id = E.ref_id(editing.source), E.ref_id(editing.dest)
      for end, eid in ((editing.source, self.src_id), (editing.dest, self.dst_id)):
        if eid not in by_id: # (its tab is closed: listed as such)
          by_id[eid] = E.resolve(app, manager.endpoint_store, end, manager.endpoint_status)
          self.endpoints.append(by_id[eid])
      self.paths, self.dest_path = list(editing.source.get("paths", [])), editing.dest.get("path", "")
    else:
      first = E.tab_id(source_cluster) if source_cluster is not None and source_cluster in app.clusters else E.LOCAL
      self.src_id = draft.get("src") if draft.get("src") in by_id else first
      self.dst_id = draft.get("dst") if draft.get("dst") in by_id else next((e.id for e in self.endpoints if e.id != self.src_id), self.src_id)
      self.paths, self.dest_path = list(draft.get("paths", [])), draft.get("dest_path", "")
    self.draft_options = draft.get("options") or {}
    self.src = by_id[self.src_id].cluster if self.src_id in by_id else None
    self.dst = by_id[self.dst_id].cluster if self.dst_id in by_id else None
    self.tid = editing.id if editing else M.new_id()
    self.rebuilding = asyncio.Lock() # (the choices of step 4 are rebuilt one at a time)
    self.sizes = {}       # (id(tab), path) -> {"bytes", "files", "dirs", "links"} | None (not there) | "counting" | "failed"
    self.node_checks = {} # (route, partition, account) -> ("running" | True | False | None, words): the login from a node
    self.job_tests = {}   # (route, partition, time, account) -> ("running" | True | False, words): sbatch --test-only
    self.node_timer = None

  # ---- the window
  def compose(self) -> ComposeResult:
    with Vertical(id="tw-dialog"):
      yield Static("Edit the transfer" if self.editing else "Transfer data", id="tw-title")
      with Horizontal(id="tw-steps"):
        for i, name in enumerate(self.STEPS):
          yield Button(f"{i + 1} {name}", id=f"tw-goto-{i}", compact=True)
      with ContentSwitcher(id="tw-switch", initial="tw-step-0"):
        with VerticalScroll(id="tw-step-0"):
          yield Static(TW.SOURCE_NOTE, classes="tw-note")
          with Horizontal(classes="tw-row"):
            yield Label("From")
            yield Select(self.endpoint_options(), id="tw-src-tab", allow_blank=False, value=self.src_id, compact=True)
            yield Button(icons.label("connect", "Connect"), id="tw-src-connect", compact=True, tooltip="log in to it")
            yield Button("Log in in its tab", id="tw-src-login", compact=True,
                         tooltip="its login needs you: its tab is shown with the login; T brings this back, as it is")
          yield Static(id="tw-src-state", classes="tw-note")
          yield Static(id="tw-src-paths")
          with Horizontal(classes="tw-row"):
            yield Input(placeholder="a path or a pattern (*.h5): Enter adds it; ~ and relative paths are in your home", id="tw-src-path")
            yield Button("Browse…", id="tw-src-browse", compact=True)
            yield Button("Remove the last", id="tw-src-remove", compact=True)
        with VerticalScroll(id="tw-step-1"):
          yield Static(TW.DEST_NOTE, classes="tw-note")
          with Horizontal(classes="tw-row"):
            yield Label("To")
            yield Select(self.endpoint_options(), id="tw-dst-tab", allow_blank=False, value=self.dst_id, compact=True)
            yield Button(icons.label("connect", "Connect"), id="tw-dst-connect", compact=True, tooltip="log in to it")
            yield Button("Log in in its tab", id="tw-dst-login", compact=True,
                         tooltip="its login needs you: its tab is shown with the login; T brings this back, as it is")
          yield Static(id="tw-dst-state", classes="tw-note")
          with Horizontal(classes="tw-row"):
            yield Input(self.dest_path, placeholder="the destination folder", id="tw-dst-path")
            yield Button("Browse…", id="tw-dst-browse", compact=True)
          yield Horizontal(id="tw-dst-places", classes="tw-row")
          yield Static(id="tw-dst-preview", classes="tw-note")
        with VerticalScroll(id="tw-step-3"):
          yield Static(TW.ROUTE_NOTE, classes="tw-note")
          yield Static(id="tw-check-steps")
          yield Label("Route")
          with RadioSet(id="tw-route"):
            for route in self.ROUTE_ORDER:
              b = RadioButton(f"… {M.ROUTES[route]}", classes=f"tw-r-{route}", disabled=True)
              b.route = route
              yield b
          with Vertical(id="tw-login-box"): # (a direct route: how the cluster that runs rsync logs in to the other)
            yield Label("How it logs in", id="tw-login-label")
            with RadioSet(id="tw-login"):
              for login in M.LOGINS:
                b = RadioButton(M.LOGINS[login], classes=f"tw-l-{login}")
                b.login = login
                yield b
            with Horizontal(classes="tw-row", id="tw-login-row"):
              yield Button("Log in now…", id="tw-login-now", variant="primary", compact=True,
                           tooltip=TW.LOGIN_NOW_TIP)
              yield Static(id="tw-login-state", classes="tw-note")
            yield Static(id="tw-key-warning")
          yield Static(id="tw-globus")
          yield Static(id="tw-flow")
          yield Static(id="tw-route-note", classes="tw-note")
          yield Label("Runs")
          yield RadioSet(id="tw-runs-on")
          with Vertical(id="tw-job"):
            yield Static("The transfer job", classes="tw-note")
            with Horizontal(classes="tw-row"):
              yield Label("partition")
              yield Input(id="tw-partition", compact=True)
              yield Label("time limit")
              yield Input("24:00:00", id="tw-time", compact=True)
              yield Label("account")
              # (your accounts there, to choose from; where they cannot be looked up: a field to type one)
              yield Select([], prompt="looking up your accounts …", id="tw-account-list", compact=True, disabled=True)
              yield Input(id="tw-account", placeholder="(default)", compact=True)
            yield Checkbox(TW.RESUBMIT_LABEL, value=True, id="tw-resubmit", compact=True)
            yield Static(id="tw-job-test")
            yield Static(id="tw-node-check")
          with Horizontal(classes="tw-row"):
            yield Checkbox("Send the secrets of the endpoint to the cluster for each run", id="tw-secrets", compact=True)
          yield Static(id="tw-secrets-warning", classes="tw-warn")
          with Horizontal(classes="tw-row"):
            yield Button(icons.label("reload", "Check again"), id="tw-recheck", compact=True)
        with VerticalScroll(id="tw-step-2"):
          yield Static(TW.OPTIONS_NOTE, classes="tw-note")
          with Horizontal(classes="tw-row"):
            yield Checkbox(TW.CHECKSUM_LABEL, id="tw-checksum", compact=True)
          yield Static(id="tw-checksum-note", classes="tw-warn")
          with Horizontal(classes="tw-row"):
            yield Checkbox(TW.VERIFY_LABEL, value=True, id="tw-verify", compact=True)
          with Horizontal(classes="tw-row", id="tw-compress-row"):
            yield Checkbox(TW.COMPRESS_LABEL, id="tw-compress", compact=True)
          yield Static(id="tw-compress-note", classes="tw-note")
          with Horizontal(classes="tw-row", id="tw-transfers-row"):
            yield Label("files at a time")
            yield Input(placeholder="4", id="tw-transfers", compact=True)
            yield Label("(rclone: more for many small files)")
          with Horizontal(classes="tw-row", id="tw-bwlimit-row"):
            yield Label("limit the speed to")
            yield Input(placeholder="MB/s (none)", id="tw-bwlimit", compact=True)
            yield Label("MB/s (empty: no limit)")
          yield Static(id="tw-options-flow", classes="tw-note")
        with VerticalScroll(id="tw-step-4"):
          with Horizontal(classes="tw-row"):
            yield Label("Name")
            yield Input(id="tw-name")
          yield Static(id="tw-summary-flow")
          yield Static(id="tw-summary")
      with Horizontal(id="tw-buttons"):
        yield Button("Cancel", id="tw-cancel", compact=True)
        yield Button("← Back", id="tw-back", compact=True)
        yield Button("Next →", id="tw-next", variant="primary", compact=True)
        yield Button("Add", id="tw-go", variant="success", compact=True, tooltip=TW.ADD_TIP)
        yield Button("Save", id="tw-store", variant="primary", compact=True) # (editing: Cancel and Save only)

  def endpoint_options(self):
    """The endpoints to pick: connected first (what each is, its state)"""
    return TW.endpoint_options([(e.id, e.name, e.kind, e.connected, e.words) for e in self.endpoints])

  def endpoint(self, eid):
    return next((e for e in self.endpoints if e.id == eid), None)

  def side(self, side):
    return self.endpoint(self.src_id if side == "src" else self.dst_id)

  def side_name(self, side):
    e = self.side(side)
    return e.name if e is not None else "?"

  def end_values(self, side):
    """An end as the wizard's texts ask it (transferwizard.end)"""
    e, cluster = self.side(side), (self.src if side == "src" else self.dst)
    return TW.end(self.side_name(side), e.kind if e is not None else "", cluster.name if cluster is not None else None,
                  bool(cluster is not None and cluster.destination))

  def globus_only(self):
    """An end is a Globus endpoint: only Globus can move the data"""
    store = self.app.transfers.endpoint_store
    return E.globus_only(store, {"endpoint": self.src_id}, {"endpoint": self.dst_id})

  def rclone_pair(self):
    """An end is an S3, SMB or WebDAV endpoint: rclone moves the data"""
    store = self.app.transfers.endpoint_store
    return E.rclone_pair(store, {"endpoint": self.src_id}, {"endpoint": self.dst_id})

  def rclone_routes(self):
    store = self.app.transfers.endpoint_store
    return E.rclone_routes(store, {"endpoint": self.src_id}, {"endpoint": self.dst_id})

  def globus_possible(self):
    store = self.app.transfers.endpoint_store
    return E.globus_possible(store, {"endpoint": self.src_id}, {"endpoint": self.dst_id})

  def live_state(self, side):
    """(state, words) of an end now (a tab: its login; Globus: its test of this session)"""
    e = self.side(side)
    if e is None:
      return "failed", "no endpoint"
    if e.is_tab:
      return E.tab_state(self.src if side == "src" else self.dst, self.app)
    m = self.app.transfers
    r = E.resolve(self.app, m.endpoint_store, {"endpoint": e.id}, m.endpoint_status)
    return r.state, r.words

  def unchanged(self, side):
    """Editing: is the end as the transfer has it (its endpoint, its paths)?"""
    return TW.unchanged(self.editing, side, self.src_id if side == "src" else self.dst_id, self.paths, self.dest_path)

  def side_ok(self, side):
    """(ok, why) of an end: connected (a Globus endpoint: tested), or, a tab for Globus, linked to a collection.
    Editing, an end as it was is fine though not connected: the other steps can be changed meanwhile"""
    ok, why = self.side_ready(side)
    if not ok and self.unchanged(side):
      return True, ""
    return ok, why

  def side_ready(self, side):
    e, cluster = self.side(side), (self.src if side == "src" else self.dst)
    if e is None:
      return TW.side_ready(None, "", "", "")
    defined = e.kind in TW.DEFINED_KINDS
    state, words = self.live_state(side) if defined else ("", "")
    only = not defined and self.globus_only()
    linked = only and E.collection_of(self.app.transfers.endpoint_store, {"endpoint": e.id})[0] is not None
    return TW.side_ready(e.name, e.kind, state, words, only, linked, cluster is not None, self.ready(cluster))

  def expand(self, side, value):
    """A path typed for an end (~ and relative paths: in its home)"""
    cluster = self.src if side == "src" else self.dst
    return TW.expand(self.side(side).kind if self.side(side) is not None else "", value, home_of(cluster) if cluster is not None else "")

  def snapshot(self):
    """What it says so far, to come back to (after a login in a tab)"""
    return {"src": self.src_id, "dst": self.dst_id, "paths": list(self.paths), "dest_path": self.dest_path,
            "options": self.options() if self.is_mounted else {}}

  def on_mount(self):
    if self.editing:
      self.prefill(self.editing)
      if self.plan.get("done"): # (its check is for its sources and destination: the steps after it can be gone to)
        self.checked_for = (self.src_id, tuple(self.paths), self.dst_id, self.dest_path)
        self.refresh_routes()
    elif self.draft_options: # (a wizard that stepped aside for a login: as it was)
      self.prefill_options(self.draft_options)
    self.show_step()
    self.refresh_sources()
    self.refresh_dest()
    # (in on_mount it is not mounted yet: shown once it is (the sources, the preview of what goes where, Next); a
    # source that is not counted here (S3, SMB, WebDAV, Globus) is not shown again by its count)
    self.call_after_refresh(lambda: (self.show_sources(), self.refresh_preview(), self.update_next()))
    self.set_interval(0.5, self.tick)

  def prefill(self, t):
    self.query_one("#tw-name", Input).value = t.name
    self.query_one("#tw-secrets", Checkbox).value = any(t.secrets_to.values()) if t.secrets_to else False
    self.prefill_options(t.options)

  def prefill_options(self, o):
    q = self.query_one
    q("#tw-checksum", Checkbox).value = bool(o.get("checksum"))
    q("#tw-verify", Checkbox).value = not o.get("no_verify")
    q("#tw-transfers", Input).value = str(o.get("transfers") or "")
    q("#tw-compress", Checkbox).value = bool(o.get("compress"))
    q("#tw-bwlimit", Input).value = str(o.get("bwlimit") or "")
    q("#tw-partition", Input).value = o.get("partition", "")
    q("#tw-time", Input).value = o.get("time", "24:00:00")
    q("#tw-account", Input).value = o.get("account", "")
    q("#tw-resubmit", Checkbox).value = o.get("resubmit", True)

  def tick(self):
    if self.step == 3 and self.checking is not None:
      self.show_plan()
    if self.step == 3 and any(v[0] == "running" for v in self.node_checks.values()):
      self.show_node_check()
    if self.step == 3 and any(v[0] == "running" for v in self.job_tests.values()):
      self.show_job_test()
    if self.step in (0, 1):
      self.refresh_states()
    if self.step == 0 and "counting" in self.sizes.values():
      self.show_sources()
    if self.step == 0 and self.paths and self.ready(self.src) and any((id(self.src), p) not in self.sizes for p in self.paths):
      self.refresh_sources() # (its tab connected meanwhile: counted now)

  # ---- the steps
  def show_step(self):
    self.query_one("#tw-switch", ContentSwitcher).current = f"tw-step-{self.step}"
    q = self.query_one
    editing = self.editing is not None # (editing: every step a click away, and Cancel and Save)
    q("#tw-back", Button).display = self.step > 0 and not editing
    q("#tw-next", Button).display = self.step < len(self.STEPS) - 1 and not editing
    last = self.step == len(self.STEPS) - 1
    q("#tw-go", Button).display = last and not editing
    q("#tw-store", Button).display = editing
    if self.step == 2:
      self.show_options()
    if self.step == 3:
      self.start_check()
      self.refresh_routes()
    if self.step == 4:
      self.fill_summary()
    self.update_next()

  def reachable(self, step):
    """A step can be gone to when every step before it is complete; editing: every step"""
    editing = self.editing is not None
    return TW.reachable(step, self.step, editing, [] if editing or step == self.step else [self.step_ok(i) for i in range(step)])

  def incomplete(self):
    """The first step that is not complete: "3 Route: why" ("" when all are)"""
    return TW.incomplete([self.step_ok(i) for i in range(len(self.STEPS) - 1)])

  def update_steps(self):
    """The steps at the top: the one shown, those that can be gone to (a click), the others not yet"""
    for i in range(len(self.STEPS)):
      b = self.query_one(f"#tw-goto-{i}", Button)
      b.variant = "primary" if i == self.step else "default"
      b.disabled = not self.reachable(i)
      b.tooltip = TW.step_tip(i, self.step, not b.disabled, [] if not b.disabled else [self.step_ok(j) for j in range(i)])

  @on(Button.Pressed, "#tw-steps Button")
  async def goto_pressed(self, event):
    event.stop()
    step = int(event.button.id.rsplit("-", 1)[1])
    if step == self.step or not self.reachable(step):
      return
    self.step = step
    self.show_step()

  def update_next(self):
    if not self.is_mounted:
      return
    self.update_steps()
    ok, why = self.step_ok()
    nxt = self.query_one("#tw-next", Button)
    nxt.disabled = not ok
    nxt.tooltip = why or None
    self.query_one("#tw-go", Button).disabled = self.step == len(self.STEPS) - 1 and bool(self.incomplete())
    if self.editing is not None:
      store = self.query_one("#tw-store", Button)
      missing = self.incomplete()
      store.disabled = bool(missing)
      store.tooltip = f"first: {missing}" if missing else TW.SAVE_TIP

  def plan_current(self):
    """Is the plan of the check for the sources and the destination chosen now?"""
    return self.checked_for == (self.src_id, tuple(self.paths), self.dst_id, self.dest_path)

  def step_ok(self, step=None):
    step = self.step if step is None else step
    if step == 0:
      return TW.source_ok(self.side_ok("src"), self.paths)
    if step == 1:
      return TW.dest_ok(self.side_ok("dst"), self.dest_path)
    if step == 2:
      return self.options_ok()
    if step == 3:
      # (a transfer runs only on Run now, which checks first: a route that did not pass will do)
      if self.rebuilding.locked(): # (its choices of where it runs are being built anew)
        return False, "a moment …"
      return self.how_ok() if self.chosen_route() else (False, TW.NO_ROUTE)
    return True, ""

  def manual(self):
    """(every transfer runs only on Run now, which checks first: a route need not pass the check now)"""
    return True

  @staticmethod
  def ready(cluster):
    return cluster is not None and (not cluster.destination or (cluster.connection is not None and cluster.connection.ready))

  @on(Button.Pressed, "#tw-next")
  def next_pressed(self, event):
    event.stop()
    if self.step_ok()[0] and self.step < len(self.STEPS) - 1:
      self.step += 1
      self.show_step()

  @on(Button.Pressed, "#tw-back")
  def back_pressed(self, event):
    event.stop()
    if self.step > 0:
      self.step -= 1
      self.show_step()

  @on(Button.Pressed, "#tw-cancel")
  def cancel_pressed(self, event):
    event.stop()
    self.action_cancel()

  def action_cancel(self):
    if self.checking is not None:
      self.checking.set()
    self.dismiss(None)

  # ---- 1: the source
  @on(Select.Changed, "#tw-src-tab")
  def src_changed(self, event):
    event.stop()
    if event.value in (None, Select.BLANK) or event.value == self.src_id:
      return
    self.src_id = event.value
    e = self.endpoint(self.src_id)
    self.src, self.paths = (e.cluster if e else None), []
    self.refresh_sources()

  def refresh_states(self):
    """The state of each endpoint chosen, live (its tab's login), and the buttons that fit it"""
    if not self.is_mounted:
      return
    for side, eid, cluster in (("src", self.src_id, self.src), ("dst", self.dst_id, self.dst)):
      e = self.endpoint(eid)
      if e is None:
        continue
      state, words = self.live_state(side)
      if e.kind in ("globus", *E.RCLONE_KINDS) and state == "not connected" and e.id not in self.tested: # (tested at once)
        self.tested.add(e.id)
        self.app.transfers.test_globus(e) if e.kind == "globus" else self.app.transfers.test_s3(e)
      only = e.is_tab and self.globus_only()
      linked = only and bool(E.collection_of(self.app.transfers.endpoint_store, {"endpoint": e.id})[0])
      text = Text.assemble(*TW.side_state_parts(e.kind, state, words, e.is_tab, only, linked))
      self.query_one(f"#tw-{side}-state", Static).update(text)
      connect = self.query_one(f"#tw-{side}-connect", Button)
      label = TW.connect_label(e.kind, state, cluster is not None)
      connect.display = label is not None
      if e.kind in TW.DEFINED_KINDS and str(connect.label) != icons.label("connect", label or "Connect"):
        connect.label = icons.label("connect", label or "Connect")
      self.query_one(f"#tw-{side}-login", Button).display = state == "needs you"
      # (its paths change only while it is there: typed paths need its home, Browse… its listing)
      offline = not self.side_ready(side)[0]
      ids = ("#tw-src-path", "#tw-src-browse", "#tw-src-remove") if side == "src" else ("#tw-dst-path", "#tw-dst-browse")
      for wid in ids:
        self.query_one(wid).disabled = offline
      if offline and self.editing is not None:
        text.append("\n" + TW.offline_note(side), style="dim")
        self.query_one(f"#tw-{side}-state", Static).update(text)
    self.update_next()

  def connect_side(self, side):
    """Connect: the tab's login; one that needs input shows itself in the tab (Log in in its tab)"""
    e = self.side(side)
    if e is not None and e.kind in ("globus", *E.RCLONE_KINDS):
      self.tested.add(e.id)
      self.app.connect_endpoint(self.app.endpoint_named(e.id))
      return
    cluster = self.src if side == "src" else self.dst
    if cluster is None or not cluster.destination:
      return
    if self.app.needs_login(cluster):
      cluster.attempts = 0
      self.app.login(cluster, show=False)
    self.refresh_states()

  def login_in_tab(self, side):
    """Its login needs the user: the wizard steps aside (T brings it back as it is), the tab shows the login"""
    cluster = self.src if side == "src" else self.dst
    self.app.wizard_draft = self.snapshot()
    if self.checking is not None:
      self.checking.set()
    self.dismiss(None)
    if cluster is not None:
      self.app.connect_cluster(cluster)
      self.app.notify("log in, then T (Transfer data) brings the wizard back as it was", title=cluster.name, timeout=8)

  @on(Button.Pressed, "#tw-src-connect, #tw-dst-connect")
  def connect_pressed(self, event):
    event.stop()
    self.connect_side(event.button.id.split("-")[1])

  @on(Button.Pressed, "#tw-src-login, #tw-dst-login")
  def login_pressed(self, event):
    event.stop()
    self.login_in_tab(event.button.id.split("-")[1])

  def refresh_sources(self):
    self.count_sources()
    self.show_sources()
    self.refresh_states()
    self.refresh_preview()

  def count_sources(self):
    """What the sources hold (size, files, folders), counted on their tab in the background (each path once)"""
    cluster = self.src
    if cluster is None or not self.ready(cluster):
      return
    wanted = [p for p in self.paths if (id(cluster), p) not in self.sizes]
    if not wanted:
      return
    for p in wanted:
      self.sizes[(id(cluster), p)] = "counting"
    expanded, flat = TW.count_paths(wanted) # (a source with braces: all its paths, counted together)
    def done(found):
      for p, count in TW.merge_counts(wanted, expanded, found).items():
        self.sizes[(id(cluster), p)] = count
      self.show_sources()
    in_background(self, lambda: P.count(cluster and Host(cluster), flat), done, group=f"tw-count-{len(self.sizes)}",
                  name="counting the sources", connection=cluster.connection if cluster.destination else None)

  def show_sources(self):
    """The sources with what each holds, and in all"""
    if not self.is_mounted:
      return
    if not self.paths:
      self.query_one("#tw-src-paths", Static).update(Text(TW.NO_SOURCES, style="dim"))
      return
    from rich.cells import cell_len
    width = min(max(cell_len(p) for p in self.paths), 70)
    counted = self.src is not None and self.ready(self.src) # (not: a Globus collection, a tab not connected)
    rows, total = TW.source_rows(self.paths, {p: self.sizes.get((id(self.src), p)) for p in self.paths}, counted,
                                 not counted and self.globus_only(), not counted and self.rclone_pair())
    text = Text()
    for row in rows:
      text.append(f"  {short_path(row['path'], width):{width}}  ")
      text.append((f"{self.app.spinner()} " if row["counting"] else "") + row["text"], style=row["style"])
      text.append("\n")
    if total is not None:
      text.append(f"  {'in all':{width}}  ", style="bold")
      text.append(total[0], style=total[1])
    self.query_one("#tw-src-paths", Static).update(text)

  @on(Input.Submitted, "#tw-src-path")
  def src_typed(self, event):
    event.stop()
    if event.value.strip() and self.side("src") is not None:
      path = self.expand("src", event.value)
      many, note = TW.typed_source(path)
      if many is None: # (its braces make too many paths)
        self.app.notify(note, severity="warning", timeout=8)
        return
      if note:
        self.app.notify(note, timeout=4)
      if path not in self.paths:
        self.paths.append(path)
      event.input.value = ""
      self.refresh_sources()

  @on(Button.Pressed, "#tw-src-browse")
  def src_browse(self, event):
    event.stop()
    picker = self.globus_picker("src", True)
    if picker is not None:
      self.app.push_screen(picker, lambda paths: self.add_paths(paths))
      return
    if not self.ready(self.src):
      self.app.notify(f"connect {self.side_name('src')} first" + (", or type the paths" if self.globus_only() else ""), severity="warning")
      return
    def chosen(paths):
      for p in paths or []:
        if p not in self.paths:
          self.paths.append(p)
      self.refresh_sources()
    self.app.push_screen(PickPathsScreen(self.src, os.path.dirname(self.paths[-1]) if self.paths else "", multi=True), chosen)

  def add_paths(self, paths):
    for p in paths or []:
      if p not in self.paths:
        self.paths.append(p)
    self.refresh_sources()

  def globus_picker(self, side, multi):
    """Browse… of a Globus endpoint: its collection listed through Globus (None: not one)"""
    e = self.side(side)
    if e is None or e.kind not in ("globus", *E.RCLONE_KINDS) or e.definition is None:
      return None
    start = (self.paths[-1].rsplit("/", 1)[0] if side == "src" and self.paths else self.dest_path if side == "dst" else "")
    if e.kind in E.RCLONE_KINDS: # (S3, SMB, WebDAV: listed with rclone)
      from ...transfer import rclone as RC
      s3 = RC.Endpoint(e.definition)
      return PickPathsScreen(None, start or e.definition.settings.get("path") or "/", multi=multi,
                             lister=lambda path: RC.lsjson(s3.env, s3.path(path)), name=e.name,
                             maker=lambda path: RC.make_folder(s3, path))
    from ...transfer import globus as G
    cid = e.definition.settings.get("collection")
    return PickPathsScreen(None, start or e.definition.settings.get("path") or "/~/", multi=multi,
                           lister=lambda path: G.ls(G.client(), cid, path), name=e.name,
                           maker=lambda path: G.call(G.client().operation_mkdir, cid, path))

  @on(Button.Pressed, "#tw-src-remove")
  def src_remove(self, event):
    event.stop()
    if self.paths:
      self.paths.pop()
      self.refresh_sources()

  # ---- 2: the destination
  @on(Select.Changed, "#tw-dst-tab")
  def dst_changed(self, event):
    event.stop()
    if event.value in (None, Select.BLANK) or event.value == self.dst_id:
      return
    self.dst_id = event.value
    e = self.endpoint(self.dst_id)
    self.dst = e.cluster if e else None
    self.refresh_dest()

  def refresh_dest(self):
    self.refresh_states()
    places_bar = self.query_one("#tw-dst-places", Horizontal)
    places_bar.remove_children()
    if self.ready(self.dst):
      def places(found):
        places_bar.remove_children()
        buttons = []
        for label, path in found:
          b = Button(label, classes="tw-place", compact=True, tooltip=path)
          b.place = path
          buttons.append(b)
        places_bar.mount(*buttons)
      with_places(self, self.dst, places)
    self.refresh_preview()

  @on(Input.Changed, "#tw-dst-path")
  def dst_typed(self, event):
    event.stop()
    self.dest_path = self.expand("dst", event.value) if event.value.strip() and self.side("dst") is not None else ""
    self.refresh_preview()
    self.update_next()

  @on(Button.Pressed, "#tw-dst-browse")
  def dst_browse(self, event):
    event.stop()
    picker = self.globus_picker("dst", False)
    if picker is not None:
      self.app.push_screen(picker, lambda paths: self.set_dest(paths[0]) if paths else None)
      return
    if not self.ready(self.dst):
      self.app.notify(f"connect {self.side_name('dst')} first" + (", or type the path" if self.globus_only() else ""), severity="warning")
      return
    self.app.push_screen(PickPathsScreen(self.dst, self.dest_path, multi=False),
                         lambda paths: self.set_dest(paths[0]) if paths else None)

  def set_dest(self, path):
    self.query_one("#tw-dst-path", Input).value = path

  def refresh_preview(self):
    if not self.is_mounted:
      return
    preview = self.query_one("#tw-dst-preview", Static)
    lines = TW.preview_lines(self.paths, self.dest_path, self.side_name("dst") if self.side("dst") is not None else None)
    preview.update(Text("\n".join(lines)) if lines else "")

  # ---- 3: the check
  def draft(self):
    """A transfer of what the wizard says so far (its id stays)"""
    src, dst = self.endpoint(self.src_id), self.endpoint(self.dst_id)
    source, dest = E.ref_of(src, paths=list(self.paths)), E.ref_of(dst, path=self.dest_path)
    route = self.chosen_route() if self.is_mounted and self.query("#tw-route") else None
    return TW.draft(self.tid, source, dest, self.editing, route, self.chosen_login() if route else "own")

  def start_check(self, force=False):
    key = TW.check_key(self.src_id, self.paths, self.dst_id, self.dest_path)
    missing = [self.side_name(s) for s in ("src", "dst") if not self.side_ready(s)[0]]
    self.offline = missing if self.editing is not None else []
    if self.checking is not None or (key == self.checked_for and self.plan.get("done") and not force) or self.offline:
      # (editing with an end not connected: not checked again; what the last check found stays, Run now checks first)
      self.show_plan()
      return
    self.checked_for = key
    self.plan = {"steps": {}, "routes": {}}
    def report(plan):
      if self.checking is not None:
        self.plan = plan
    def done(plan):
      self.plan, self.checking = plan, None
      self.show_plan()
    self.checking = self.app.transfers.check(self.draft(), report, done)
    self.show_plan()

  def show_plan(self):
    if not self.is_mounted:
      return
    spinner = self.app.spinner() if self.checking is not None else ""
    steps = text_of(TW.check_parts(self.plan, self.checking is not None, self.offline, spinner)) # (the routes: on their choices)
    self.query_one("#tw-check-steps", Static).update(steps)
    self.query_one("#tw-globus", Static).update(globus_text(self.plan))
    self.refresh_routes()
    if self.step == 3:
      self.show_flow() # (the bandwidth and the estimate, as the check measures them)
    self.update_next()

  def refresh_routes(self):
    """The choices of the route as the check found them: passed (its speed, its estimate), the temporary key could,
    failed (why), not checked yet; the recommended one chosen when the check is done and none is"""
    plan = self.plan
    routes, checking, spinner = plan.get("routes", {}), self.checking is not None, self.app.spinner()
    rs = self.query_one("#tw-route", RadioSet)
    buttons = {b.route: b for b in rs.query(RadioButton).results(RadioButton)}
    only, possible, rclone = self.globus_only(), self.globus_possible(), self.rclone_routes()
    shown = TW.shown_routes(only, possible, rclone) # (Globus: where both ends have a collection; between Globus endpoints only it; S3: rclone)
    for route, b in buttons.items():
      b.display = route in shown
    for route, b in buttons.items():
      words, state = TW.route_label(route, plan, checking, spinner)
      usable = state in ("ok", "warn")
      if str(b.label) != words:
        b.label = words
      usable = (usable or self.manual()) and b.display # (manual: also a route that did not pass, or is not checked yet)
      b.disabled = not usable
      b.usable = usable
    chosen = self.chosen_route()
    if chosen is not None and not buttons[chosen].usable and (routes.get(chosen) is not None or not checking):
      select(rs, None) # (it did not pass: no longer chosen)
      chosen = None
    if chosen is None:
      wanted = TW.route_wanted(plan, self.editing.route if self.editing else None, [r for r, b in buttons.items() if b.usable])
      if wanted is not None:
        select(rs, buttons[wanted])
        self.call_later(self.route_changed)

  @on(Button.Pressed, "#tw-recheck")
  def recheck(self, event):
    event.stop()
    self.start_check(force=True)

  # ---- 3: the route (and how it runs)
  def chosen_route(self):
    for b in self.query("#tw-route RadioButton").results(RadioButton):
      if b.value:
        return b.route
    return None

  @on(RadioSet.Changed, "#tw-route")
  async def route_set(self, event):
    event.stop()
    await self.route_changed()

  async def route_changed(self):
    async with self.rebuilding:
      await self.fill_runs()
    self.runs_changed()
    self.update_next()
    self.key_changed()

  def job_client(self, route):
    """The cluster that runs it (its job, its accounts, its partition): rclone on the cluster: the end that is a tab
    (the other is no cluster); a pull: the destination; else the source"""
    if route == "rclone-cluster":
      return self.src if self.src is not None and self.side("src").is_tab else self.dst
    return self.dst if route == "direct-pull" else self.src

  async def fill_runs(self):
    route = self.chosen_route()
    info = self.plan.get("routes", {}).get(route or "", {})
    login = self.fill_login(route, info)
    client = self.job_client(route)
    editing = self.editing
    runs, current = TW.runs_choices(route, info, login, bool(P.partition_of(client, site_of)), editing.route if editing else None,
                                    editing.runs_on if editing else None, self.chosen_runs_on())
    rs = self.query_one("#tw-runs-on", RadioSet)
    await rs.remove_children()
    buttons = []
    for kind in runs:
      b = RadioButton(TW.runs_label(kind, route), classes=f"tw-o-{kind}")
      b.kind = kind
      buttons.append(b)
    await rs.mount(*buttons)
    for b in buttons:
      if b.kind == current:
        select(rs, b)
    note = TW.route_note(route, login, self.end_values("src"), self.end_values("dst")) if route else ""
    self.query_one("#tw-route-note", Static).update(note)
    self.show_secrets()

  # ---- how a direct route logs in: by itself, a temporary key, your login now (never your own keys: slurp copies none)
  def chosen_login(self):
    for b in self.query("#tw-login RadioButton").results(RadioButton):
      if b.value:
        return b.login
    return "own"

  def login_ends(self, route):
    """(the cluster that runs rsync, the one it logs in to)"""
    return (self.src, self.dst) if route == "direct-push" else (self.dst, self.src)

  def fill_login(self, route, info):
    """The login choice of a direct route: what the check found possible (labels with the names), the one chosen kept
    (else: by itself if it can, the key, your login). -> the login chosen ("own" for other routes)"""
    box = self.query_one("#tw-login-box")
    box.display = route in DIRECT
    if route not in DIRECT:
      return "own"
    cn, sn = TW.login_names(route, self.end_values("src"), self.end_values("dst"))
    choices = TW.login_choices(route, info, cn, sn, M.login_of(self.editing) if self.editing is not None and self.editing.route == route else None,
                               strict=not self.manual())
    labels, can = choices["labels"], choices["can"]
    buttons = {b.login: b for b in self.query("#tw-login RadioButton").results(RadioButton)}
    for login, b in buttons.items():
      if str(b.label) != labels[login]:
        b.label = labels[login]
      b.disabled = not can[login]
    chosen = self.chosen_login() if any(b.value for b in buttons.values()) else None
    if chosen is None or not can[chosen]:
      wanted = choices["default"]
      select(self.query_one("#tw-login", RadioSet), buttons[wanted])
      chosen = wanted
    self.show_login(route, chosen)
    return chosen

  def show_login(self, route, login):
    """What the login chosen means (a warning for the key and your login), Log in now and whether it is open"""
    cn, sn = TW.login_names(route, self.end_values("src"), self.end_values("dst"))
    info = self.plan.get("routes", {}).get(route or "", {})
    warning = self.query_one("#tw-key-warning", Static)
    warning.display = login in ("key", "you")
    self.query_one("#tw-login-row").display = login == "you"
    if login in ("key", "you"):
      warning.update(TW.login_warning(route, login, info, cn, sn, RN.key_scope(self.draft(), route) if login == "key" else None))
    if login == "you":
      self.query_one("#tw-login-state", Static).update(Text(*TW.login_open_parts(info)))

  @on(RadioSet.Changed, "#tw-login")
  async def login_set(self, event):
    event.stop()
    if self.rebuilding.locked():
      return
    await self.route_changed()

  @on(Button.Pressed, "#tw-login-now")
  def login_now(self, event):
    """Your login, in a terminal on the cluster that runs rsync; then the route is checked again (through it)"""
    event.stop()
    t = self.draft()
    open_login(self.app, t, lambda ok: self.start_check(force=True) if ok else None)

  def chosen_runs_on(self):
    for b in self.query("#tw-runs-on RadioButton").results(RadioButton):
      if b.value:
        return b.kind
    return None

  @on(RadioSet.Changed, "#tw-runs-on")
  def runs_set(self, event):
    event.stop()
    self.runs_changed()

  def estimate_words(self, route):
    """The estimate of a route in words (with checksums: their time too), "" while it is not known"""
    return TW.estimate_words(self.plan, route, self.query_one("#tw-checksum", Checkbox).value, self.chosen_runs_on())

  def show_flow(self):
    route = self.chosen_route()
    flow = self.query_one("#tw-flow", Static)
    info = self.plan.get("routes", {}).get(route or "", {})
    flow.update(flow_diagram(route, self.chosen_runs_on(), self.src, self.dst, self.side_name("src"),
                             self.side_name("dst"), rate=info.get("rate"), estimate=self.estimate_words(route),
                             measuring=self.checking is not None and not info, **self.kinds(), **self.login_kw(route)) if route else "")

  def login_kw(self, route):
    """The login of a direct route for the flow diagram (and the folder a restricted key is kept to)"""
    if route not in DIRECT:
      return {}
    login = self.chosen_login()
    info = self.plan.get("routes", {}).get(route, {})
    return {"login": login, "scope": RN.key_scope(self.draft(), route) if login == "key" and info.get("rrsync") else None}

  def kinds(self):
    """The kinds of both ends, for the flow diagram"""
    return {f"{side}_kind": getattr(self.side(side), "kind", "") or "" for side in ("src", "dst")}

  def runs_changed(self):
    self.show_flow()
    self.checksum_note()
    job = self.chosen_runs_on() == "job"
    self.query_one("#tw-job", Vertical).display = job
    route = self.chosen_route()
    client = self.job_client(route)
    part = self.query_one("#tw-partition", Input)
    if job and not part.value:
      part.value = str(site_of(client).get("transfer_partition") or "")
    if job:
      self.fill_accounts(client)
    self.ensure_node_check()
    self.ensure_job_test()
    self.update_next()

  def fill_accounts(self, cluster):
    """The Slurm accounts of the cluster that runs the job: a list to choose from (looked up once per tab); none found
    (no sacctmgr, no associations; no cluster to ask): a field to type one"""
    pick, field = self.query_one("#tw-account-list", Select), self.query_one("#tw-account", Input)
    if cluster is None: # (never "looking up" for ever)
      pick.display, field.display = False, True
      return
    def show(accounts):
      if accounts is not None:
        cluster.accounts = list(accounts)
      found = list(cluster.accounts or [])
      if accounts is None and cluster.accounts is None: # (the lookup failed: not kept, looked up again next time)
        found = []
      if field.value and field.value not in found: # (one set before, not among them: kept, to choose again)
        found.append(field.value)
      pick.display, field.display = bool(found), not found
      if not found:
        return
      pick.set_options([(a, a) for a in found])
      pick.prompt = "choose one of your accounts"
      pick.disabled = False
      if not field.value and len(found) == 1: # (one account: that one)
        field.value = found[0]
      if field.value:
        with pick.prevent(Select.Changed):
          pick.value = field.value
    if cluster.accounts is not None:
      show(None)
      return
    pick.display, field.display, pick.disabled = True, False, True
    from ...cluster.jobs import slurm_accounts
    in_background(self, slurm_accounts, show, group="tw-accounts", name="looking up your Slurm accounts",
                  connection=cluster.connection if cluster.destination else None)

  @on(Select.Changed, "#tw-account-list")
  def account_picked(self, event):
    event.stop()
    self.query_one("#tw-account", Input).value = "" if event.value in (None, Select.BLANK) else str(event.value)

  # (a transfer job: its batch script tested with sbatch --test-only as soon as it is chosen, and when its partition,
  # time limit or account change; refused: Next refuses, and says what Slurm said)
  def job_test_key(self):
    q = self.query_one
    return TW.job_test_key(self.chosen_route(), self.chosen_runs_on(), q("#tw-partition", Input).value, q("#tw-time", Input).value,
                           q("#tw-account", Input).value)

  def ensure_job_test(self):
    key = self.job_test_key()
    if key is not None and key not in self.job_tests:
      self.job_tests[key] = ("running", TW.JOB_TESTING)
      t = self.draft()
      t.route, t.runs_on, t.options = key[0], "job", self.options()
      def done(result):
        self.job_tests[key] = result
        self.show_job_test()
        self.update_next()
      self.app.transfers.test_job(t, key[0], done)
    self.show_job_test()

  def show_job_test(self):
    if not self.is_mounted:
      return
    key = self.job_test_key()
    state, words = self.job_tests.get(key, (None, "")) if key else (None, "")
    text, style = TW.job_test_parts(state, words, self.app.spinner())
    self.query_one("#tw-job-test", Static).update(Text(text, style=style) if text else "")

  # (a direct route as a transfer job: rsync logs in from a node of the partition, not from the login node the check
  # ran on; some sites accept a key only from some hosts: the login is checked there too, before Next)
  def node_check_key(self):
    route = self.chosen_route()
    info = self.plan.get("routes", {}).get(route or "", {})
    return TW.node_check_key(route, self.chosen_runs_on(), info, self.query_one("#tw-partition", Input).value,
                             self.query_one("#tw-account", Input).value)

  def ensure_node_check(self):
    key = self.node_check_key()
    if key is not None and key[1] and key not in self.node_checks:
      route, partition, account = key
      self.node_checks[key] = ("running", TW.node_checking(route, partition))
      def done(result):
        self.node_checks[key] = result
        self.show_node_check()
        self.update_next()
      if route == "rclone-cluster":
        t = self.draft()
        t.route = route
        self.app.transfers.probe_rclone_node(t, partition, account, done)
      else:
        self.app.transfers.probe_node(self.draft(), route, partition, account, done)
    self.show_node_check()

  def show_node_check(self):
    if not self.is_mounted:
      return
    key = self.node_check_key()
    state, words = self.node_checks.get(key, (None, "")) if key else (None, "")
    text, style = TW.node_check_parts(key, state, words, self.app.spinner())
    self.query_one("#tw-node-check", Static).update(Text(text, style=style) if text else "")

  @on(Input.Changed, "#tw-partition, #tw-account, #tw-time")
  def job_place_typed(self, event):
    event.stop()
    if self.node_timer is not None:
      self.node_timer.stop()
    self.node_timer = self.set_timer(1.0, lambda: (self.ensure_node_check(), self.ensure_job_test()))
    self.update_next()

  @on(Checkbox.Changed, "#tw-checksum")
  def checksum_toggled(self, event):
    event.stop()
    self.checksum_note()
    self.show_flow()
    if self.step == 2:
      self.show_options()

  def checksum_note(self):
    self.query_one("#tw-checksum-note", Static).update(
      TW.checksum_note(self.plan, self.chosen_route(), self.query_one("#tw-checksum", Checkbox).value))

  def show_secrets(self):
    """rclone on a cluster needs the secrets of the endpoint (keys, a password, a token) there: asked, with what it means"""
    route = self.chosen_route()
    box, warning = self.query_one("#tw-secrets", Checkbox), self.query_one("#tw-secrets-warning", Static)
    texts = TW.secrets_texts(route, self.end_values("src"), self.end_values("dst"))
    box.display = warning.display = texts is not None
    if texts is not None:
      box.label = texts[0]
      warning.update(texts[1])
    self.update_next()

  @on(Checkbox.Changed, "#tw-secrets")
  def secrets_toggled(self, event):
    event.stop()
    self.update_next()

  def key_changed(self):
    self.update_next()

  def how_ok(self):
    route = self.chosen_route()
    if route is None:
      return False, "choose a route"
    info = self.plan.get("routes", {}).get(route, {})
    strict = not self.manual()
    runs_on, q = self.chosen_runs_on(), self.query_one
    client = self.job_client(route) if runs_on == "job" else None
    test, key = self.job_test_key(), self.node_check_key()
    return TW.how_ok(route, info, self.chosen_login() if route in DIRECT else "own", runs_on, q("#tw-secrets", Checkbox).value,
                     q("#tw-time", Input).value, q("#tw-account", Input).value, client.name if client is not None else None,
                     client.accounts if client is not None else None,
                     job_test=self.job_tests.get(test, ("running", "")) if strict and test is not None else None,
                     node_check=(key[1], *self.node_checks.get(key, ("running", ""))) if strict and key is not None and key[1] else None,
                     strict=strict)

  # ---- 4: options
  def options_ok(self):
    return TW.options_ok(self.query_one("#tw-transfers", Input).value, self.query_one("#tw-bwlimit", Input).value)

  def show_options(self):
    """The options as they suit the route chosen (compression only for the relay), and the estimate with them"""
    route = self.chosen_route()
    shown = TW.options_shown(self.globus_only(), self.globus_possible(), self.rclone_pair())
    self.query_one("#tw-verify", Checkbox).display = shown["verify"]
    self.query_one("#tw-bwlimit-row").display = shown["bwlimit"]
    self.query_one("#tw-compress-row").display = self.query_one("#tw-compress-note", Static).display = shown["compress"]
    self.query_one("#tw-transfers-row").display = shown["transfers"]
    self.query_one("#tw-compress-note", Static).update(TW.COMPRESS_NOTE)
    self.checksum_note()
    words = self.estimate_words(route) if route else ""
    self.query_one("#tw-options-flow", Static).update(f"⏱ {words}" if words else "")

  @on(Input.Changed, "#tw-transfers")
  def transfers_typed(self, event):
    event.stop()
    self.update_next()

  @on(Input.Changed, "#tw-bwlimit")
  def bwlimit_typed(self, event):
    event.stop()
    self.update_next()

  # ---- 5: when
  # ---- 5: the summary
  def options(self):
    q = self.query_one
    route = self.chosen_route()
    return TW.options_of(route, self.chosen_runs_on(), self.chosen_login(), q("#tw-checksum", Checkbox).value,
                         q("#tw-compress", Checkbox).value, q("#tw-bwlimit", Input).value, q("#tw-verify", Checkbox).value,
                         q("#tw-transfers", Input).value, q("#tw-partition", Input).value, q("#tw-time", Input).value,
                         q("#tw-account", Input).value, q("#tw-resubmit", Checkbox).value)

  def build(self):
    return TW.build(self.draft(), self.query_one("#tw-name", Input).value, self.chosen_route(), self.chosen_runs_on(), self.options(),
                    self.plan, self.query_one("#tw-secrets", Checkbox).value) # (agreed: the keys go there for each run)

  def fill_summary(self):
    name = self.query_one("#tw-name", Input)
    if not name.value:
      name.value = self.editing.name if self.editing else M.default_name(self.paths, {"name": self.side_name("src")}, {"name": self.side_name("dst")})
    t = self.build()
    client = self.job_client(t.route)
    self.query_one("#tw-summary-flow", Static).update(
      flow_diagram(t.route, t.runs_on, self.src, self.dst, self.side_name("src"), self.side_name("dst"),
                   rate=self.plan.get("routes", {}).get(t.route, {}).get("rate"), estimate=self.estimate_words(t.route),
                   **self.kinds(), **self.login_kw(t.route)))
    rows, tail = TW.summary(t, self.plan, self.side_name("src"), self.side_name("dst"), client.name if client else "",
                            TW.login_names(t.route, self.end_values("src"), self.end_values("dst"))[0], site_of(client))
    text = Text()
    for label, value, style in rows:
      text.append(f"{label:10}", style="bold")
      text.append(f"{value}\n", style=style)
    text.append_text(text_of(tail))
    self.query_one("#tw-summary", Static).update(text)

  @on(Input.Changed, "#tw-name")
  def name_typed(self, event):
    event.stop()

  @on(Button.Pressed, "#tw-go")
  def go_pressed(self, event):
    """Add: it is added to the transfers (it runs on Run now)"""
    event.stop()
    if not self.incomplete():
      self.dismiss({"transfer": self.build()})

  @on(Button.Pressed, "#tw-store")
  def store_pressed(self, event):
    event.stop()
    if self.editing is not None and not self.incomplete():
      self.dismiss({"transfer": self.build(), "saved": True})

  @on(Button.Pressed)
  def place_pressed(self, event):
    if event.button.has_class("tw-place"):
      event.stop()
      self.set_dest(event.button.place)

class TransfersBase(SplitScreen):
  """(the screens of the Transfers tab: its subtab bar shows its own subtabs). They show what slurp knows, each second;
  a reload (r, Reload, and automatically every refresh_seconds, counted down in the title bar as in the other views)
  asks again now: the runs on clusters and at Globus, and the S3 and Globus endpoints"""
  TRANSFERS = True
  AUTO_REFRESH = True
  shown_since = 0.0 # (when it was first shown, or its automatic reload was last due)
  BINDINGS = [Binding("r", "reload", "Reload")]

  def reloaded_transfers(self):
    """The transfers a reload asks about (None: all)"""
    return None

  @property
  def last_refresh(self):
    """What the countdown counts from (app.show_refresh_timer): the last reload of what it shows by any view (the
    manager's: a browser's Reload and automatic reload too), or since it is shown"""
    if not self.shown_since:
      self.shown_since = time.time()
    shown = self.reloaded_transfers()
    last = self.manager.last_reload() if shown is None else min((self.manager.last_reload(t.id) for t in shown), default=0.0)
    return max(self.shown_since, last)

  def action_reload(self):
    self.manager.reload(self.reloaded_transfers())
    self.refresh_view()

  def auto_reload(self):
    """The automatic reload: shared by the views (manager.reload_due): what another view reloaded within the time is
    not asked again"""
    shown = self.reloaded_transfers()
    self.shown_since = time.time()
    if self.manager.reload_due(self.app.refresh_seconds(), None if shown is None else [t.id for t in shown]):
      self.refresh_view()

  @on(Button.Pressed, ".xfer-reload")
  def reload_pressed(self, event):
    event.stop()
    self.action_reload()

  @property
  def manager(self):
    return self.app.transfers

  def on_mount(self):
    super().on_mount()
    self.manager.listeners.append(self.changed)
    self.set_interval(1, self.refresh_view)
    self.call_after_refresh(self.refresh_view)

  def on_unmount(self):
    if self.changed in self.manager.listeners:
      self.manager.listeners.remove(self.changed)

  def on_screen_resume(self):
    self.refresh_view()

  def changed(self, t=None):
    if self.is_mounted and self.app.screen is self:
      self.refresh_view()

  def refresh_view(self):
    pass

  def confirm_pause(self, t):
    """Pause; a transfer job is cancelled for it: said first"""
    client = self.manager.client_cluster(t)
    question = TL.pause_question(t, client.name if client else "")
    if question is not None:
      title, message, label = question
      self.app.push_screen(ConfirmScreen(title, message, label, variant="warning"), lambda ok: self.manager.pause(t) if ok else None)
      return
    self.manager.pause(t)

  @staticmethod
  def can_continue(t):
    """Only a paused transfer continues (the run goes on where it stopped); one that ended runs
    anew with Run now"""
    return TL.can_continue(t)

  def run_now(self, t):
    if not TL.can_run_now(t):
      return
    if TL.needs_login(t): # (your login: open first, then the run)
      self.with_login(t, lambda: self.manager.run_now(t))
      return
    self.manager.run_now(t)

  def with_login(self, t, then):
    """then() once your login of t is open: asked first; not open: the terminal to log in"""
    def known(state):
      if state[0]:
        then()
      elif state[0] is False:
        open_login(self.app, t, lambda ok: then() if ok else None)
      else: # (not known now, e.g. a tab not connected: the run waits for it; a login that is not open then: said)
        then()
    self.manager.login_state(t, known)

  def edit(self, t):
    why = TL.edit_refusal(t, t.id in self.manager.checking)
    if why:
      self.app.notify(why, title=t.name, severity="warning")
      return
    self.app.edit_transfer(t)

  def delete(self, t):
    why = TL.delete_refusal(t, t.id in self.manager.checking)
    if why:
      self.app.notify(why, title=t.name, severity="warning")
      return
    self.app.push_screen(ConfirmScreen(*TL.delete_question(t)), lambda ok: self.app.delete_transfer(t) if ok else None)

short_path = TV.short_path

def end_text(cluster, name, paths, width=34):
  """A tab with its path (the first of several: +n) for the list"""
  return text_of(TV.end_parts(TV.end_data(cluster), name, paths, width))

# The list as data (its columns, its sort, its rows, its summary and note, what its actions ask and refuse) is decided in
# slurp/transferlist.py, for the web UI too; here its table
COLUMNS, STATE_ORDER, SORT_FIRST_DOWN = TL.COLUMNS, TL.STATE_ORDER, TL.SORT_FIRST_DOWN

def sort_key(column, manager=None):
  """The key of a transfer for sorting the list by a column"""
  return TL.sort_key(column)

class TransfersScreen(TransfersBase):
  """The list of transfers: the first subtab of the Transfers tab"""
  DEFAULT_CSS = """
  #xfer-toolbar { height: auto; padding: 0 1; }
  #xfer-toolbar Button { margin-right: 1; }
  #xfer-summary { width: 1fr; color: $text-muted; padding: 0 1; }
  #xfer-list { height: 1fr; }
  #xfer-note { height: auto; max-height: 4; padding: 0 1; background: $panel; }
  """
  BINDINGS = [Binding("n", "new", "New transfer"), Binding("p", "pause", "Pause"), Binding("c", "resume", "Continue"),
              Binding("s", "run_now", "Run now"), Binding("e", "edit", "Edit"), Binding("delete", "delete", "Delete")]
  icon_name = "transfer"

  def compose_left(self):
    with Horizontal(id="xfer-toolbar"):
      yield Button(icons.label("new_script", "New transfer"), id="xfer-new", variant="primary", compact=True, tooltip="set up a transfer (n)")
      yield Button(icons.label("reload", "Reload"), id="xfer-reload", classes="xfer-reload", compact=True,
                   tooltip="ask again now: the runs on the clusters and at Globus, the endpoints (r)")
      yield Static(id="xfer-summary")
    yield ClickTable(id="xfer-list", cursor_type="row", zebra_stripes=True)
    yield Static(id="xfer-note")

  def on_mount(self):
    table = self.query_one("#xfer-list", ClickTable)
    for key, label in COLUMNS:
      table.add_column(label, key=key)
    super().on_mount()
    table.focus()

  def refresh_view(self):
    if not self.is_mounted:
      return
    table = self.query_one("#xfer-list", ClickTable)
    transfers = self.manager.transfers
    column, reverse = self.list_order()
    self.mark_sort_column(table, column, reverse)
    ends = lambda t: tuple(TV.end_data(c) for c in self.manager.ends(t))
    rows = []
    for row in TL.list_rows(transfers, ends, (column, reverse)):
      progress = (Text(f"{self.app.spinner()} comparing", style="yellow") if row["comparing"] else
                  bar(row["progress"]) if row["progress"] is not None else "")
      rows.append((row["id"], [text_of(row["name"]), text_of(row["from"]), text_of(row["to"]), row["how"], text_of(row["state"]), progress,
                               row["rate"], row["left"], row["when"]]))
    fill_table(table, rows)
    self.query_one("#xfer-summary", Static).update(TL.summary(transfers))
    self.show_note()

  def list_order(self):
    """(column, reverse) the list is sorted by (no column: in the order the transfers were made); kept for the next start"""
    order = getattr(self.app, "transfer_sort", None)
    if order is None:
      order = self.app.transfer_sort = TL.kept_sort()
    return order

  def mark_sort_column(self, table, column, reverse):
    """▲ (ascending) or ▼ (descending) after the label of the column it is sorted by"""
    for key, col in table.columns.items():
      label = TL.header_label(key.value, dict(COLUMNS).get(key.value, str(col.label)), column, reverse)
      if str(col.label) != label:
        col.label = Text(label)
        col.content_width = max(col.content_width, len(label))

  @on(DataTable.HeaderSelected, "#xfer-list")
  def header_clicked(self, event):
    """A click on a column's header: sorted by it; again: the other way"""
    event.stop()
    self.app.transfer_sort = TL.next_sort(event.column_key.value, self.list_order())
    from ...config import update_config
    update_config(transfer_sort={"column": self.app.transfer_sort[0], "reverse": self.app.transfer_sort[1]})
    self.refresh_view()

  def show_note(self):
    self.query_one("#xfer-note", Static).update(text_of(TL.note_parts(self.current())))

  def current(self):
    table = self.query_one("#xfer-list", ClickTable)
    if not table.row_count:
      return None
    try:
      key = table.coordinate_to_cell_key((table.cursor_row, 0)).row_key.value
    except Exception:
      return None
    return self.manager.get(key)

  @on(ClickTable.RowHighlighted, "#xfer-list")
  def highlighted(self, event):
    self.show_note()

  @on(ClickTable.RowSelected, "#xfer-list")
  def selected(self, event):
    event.stop()
    t = self.manager.get(event.row_key.value)
    if t is not None:
      self.app.open_transfer(t)

  @on(Button.Pressed, "#xfer-new")
  def new_pressed(self, event):
    event.stop()
    self.action_new()

  def action_new(self):
    self.app.action_transfer_data()

  def action_pause(self):
    t = self.current()
    if t is not None:
      self.confirm_pause(t)

  def action_resume(self):
    t = self.current()
    if t is not None and self.can_continue(t):
      self.manager.resume(t)

  def action_run_now(self):
    t = self.current()
    if t is not None:
      self.run_now(t)

  def action_edit(self):
    t = self.current()
    if t is not None:
      self.edit(t)

  def action_delete(self):
    t = self.current()
    if t is not None:
      self.delete(t)

class TransferScreen(TransfersBase):
  """A transfer: its state, route, progress (a bar, the rate over time), what happens if slurp closes,
  the errors of its last run, its runs, its check and its log (what it says, when a button shows and what its tooltip
  says: slurp/transferview.py, for the web UI's view too)"""
  DEFAULT_CSS = """
  #xd-body { height: 1fr; padding: 0 1; }
  #xd-body Static { height: auto; }
  #xd-actions { height: auto; margin: 1 0; }
  #xd-actions Button { margin-right: 1; }
  #xd-rate { height: 6; margin-top: 1; }
  #xd-closes { color: $text-muted; }
  #xd-progress-row { height: auto; }
  #xd-bar { width: 40; margin-right: 2; }
  #xd-progress { width: 1fr; }
  #xd-ends { height: auto; margin-top: 1; }
  .xd-card { width: 1fr; height: auto; border: round $panel; padding: 0 1; margin-right: 1; }
  .xd-card Button { margin-top: 0; }
  #xd-sync { margin-top: 1; padding: 0 1; border: round $panel; }
  #xd-status { padding: 0 1; border: round $panel; text-style: bold; }
  #xd-check-bar { height: auto; margin-bottom: 1; }
  """
  BINDINGS = [Binding("p", "pause", "Pause"), Binding("c", "resume", "Continue"), Binding("s", "run_now", "Run now"),
              Binding("e", "edit", "Edit")]
  icon_name = "transfer"

  def __init__(self, tid):
    super().__init__()
    self.tid = tid

  def reloaded_transfers(self):
    return [self.transfer] if self.transfer is not None else []

  @property
  def transfer(self):
    return self.manager.get(self.tid)

  def compose_left(self):
    tip = lambda name: TV.tip(name, keys=True)
    with VerticalScroll(id="xd-body"):
      yield Static(id="xd-status")
      yield Static(id="xd-head")
      with Horizontal(id="xd-ends"):
        with Vertical(id="xd-src-card", classes="xd-card"):
          yield Static(id="xd-src-end")
          yield Button(icons.label("connect", "Connect"), id="xd-src-connect", compact=True)
        with Vertical(id="xd-dst-card", classes="xd-card"):
          yield Static(id="xd-dst-end")
          yield Button(icons.label("connect", "Connect"), id="xd-dst-connect", compact=True)
      yield Static(id="xd-route")
      yield Static(id="xd-sync")
      with Horizontal(id="xd-actions"):
        yield Button(icons.label("suspended", "Pause"), id="xd-pause", variant="warning", compact=True, tooltip=tip("pause"))
        yield Button(icons.label("running", "Continue"), id="xd-resume", variant="primary", compact=True, tooltip=tip("resume"))
        yield Button(icons.label("reload", "Run now"), id="xd-run", compact=True, tooltip=f"{tip('run')}: when its endpoints are connected")
        yield Button(icons.label("connect", "Establish connection"), id="xd-login", variant="primary", compact=True, tooltip=tip("login"))
        yield Button(icons.label("disconnect", "Disconnect"), id="xd-logout", compact=True, tooltip=tip("logout"))
        yield Button(icons.label("edit", "Edit…"), id="xd-edit", compact=True, tooltip=tip("edit"))
        yield Button(icons.label("jobs", "Its job"), id="xd-job", compact=True, tooltip=tip("job"))
        yield Button(icons.label("reload", "Reload"), id="xd-reload", classes="xfer-reload", compact=True, tooltip=tip("reload"))
        yield Button(icons.label("check", "Verify"), id="xd-verify", compact=True, tooltip=tip("verify"))
        yield Button(icons.label("copy", "Copy as a command"), id="xd-copy", compact=True, tooltip=tip("copy"))
        yield Button(icons.label("cancel_job", "Delete"), id="xd-delete", variant="error", compact=True, tooltip=tip("delete"))
      with Horizontal(id="xd-progress-row"): # (as the job window's progress: its bar, then the words)
        yield ProgressBar(total=100, show_eta=False, id="xd-bar")
        yield Static(id="xd-progress")
      yield Static(id="xd-current")
      yield Static("Rate", classes="section")
      yield TimePlot(color="green", fmt=lambda v: human(v) + "/s", id="xd-rate")
      yield Static("If slurp closes", classes="section")
      yield Static(id="xd-closes")
      yield Static("Errors of the last run", classes="section", id="xd-errors-title")
      yield Static(id="xd-errors")
      yield Static("Runs", classes="section")
      yield Button("", id="xd-runs", compact=True, tooltip=tip("runs"))
      yield Static("The check", classes="section")
      with Horizontal(id="xd-check-bar"):
        yield Button(icons.label("reload", "Check again"), id="xd-recheck", compact=True, tooltip=tip("recheck"))
      yield Static(id="xd-check")
      yield Static("Log", classes="section")
      yield Static(id="xd-log")

  def on_mount(self):
    super().on_mount()
    self.manager.shown.add(self.tid)

  def on_unmount(self):
    super().on_unmount()
    self.manager.shown.discard(self.tid)

  def refresh_view(self):
    if not self.is_mounted:
      return
    t = self.transfer
    q = self.query_one
    if t is None:
      q("#xd-head", Static).update(Text(TV.DELETED, style="dim"))
      q("#xd-actions", Horizontal).display = False
      return
    src, dst = self.manager.ends(t)
    q("#xd-head", Static).update(text_of(TV.head_parts(t)))
    status = q("#xd-status", Static)
    status.update(status_text(t, self.manager, self.app.spinner()))
    status.styles.border = ("round", STATUS_BORDER.get(t.state, "grey"))
    self.frame = getattr(self, "frame", 0) + 1
    store = self.app.transfers.endpoint_store
    kind = lambda end: getattr(store.get(end.get("endpoint", "")), "kind", "") or ""
    login = M.login_of(t) if t.route in DIRECT else ""
    rr = ((t.plan.get("routes") or {}).get(t.route) or {}).get("rrsync")
    route = flow_diagram(t.route, t.runs_on, src, dst, t.source_name, t.dest_name, t.run.get("job", ""),
                         moving=self.frame if t.state == "running" else None, src_kind=kind(t.source), dst_kind=kind(t.dest),
                         login=login, scope=RN.key_scope(t, t.route) if login == "key" and rr else None)
    your_login = self.show_login(t)
    for words, style in [*TV.route_lines(t), *([your_login["line"]] if your_login["line"] else [])]:
      route.append(f"\n{words}", style=style)
    q("#xd-route", Static).update(route)
    for side in ("src", "dst"):
      self.show_end(t, side)
    waits_for = self.waits_for(t) # (Run now: when every endpoint the mover needs is connected)
    checking = t.id in self.manager.checking
    rules = TV.buttons(t, waits_for, checking, t.id in self.manager.verifying, your_login) # (verifying: the manager's, whichever view started it)
    for name in ("pause", "resume", "run", "login", "logout", "job", "verify"):
      q(f"#xd-{name}", Button).display = rules[name]["shown"]
    for name in ("run", "verify", "runs", "recheck"):
      q(f"#xd-{name}", Button).disabled = not rules[name]["enabled"]
    q("#xd-run", Button).tooltip = rules["run"]["tip"] if waits_for else TV.tip("run", keys=True)
    q("#xd-recheck", Button).tooltip = rules["recheck"]["tip"]
    percent, words = TV.progress_view(t)
    progress_bar = q("#xd-bar", ProgressBar)
    progress_bar.display = percent is not None
    if percent is not None:
      progress_bar.update(total=100, progress=percent)
    q("#xd-progress", Static).update(text_of(words))
    q("#xd-current", Static).update(text_of(TV.current_parts(t, self.app.spinner())) or "")
    q("#xd-rate", TimePlot).set_data(rates(t.progress.get("history") or []))
    client = self.manager.client_cluster(t)
    q("#xd-closes", Static).update(if_slurp_closes(t, client.name if client else "", t.run.get("host", ""), site_of(client)))
    q("#xd-errors-title", Static).display = q("#xd-errors", Static).display = bool(t.errors)
    q("#xd-errors", Static).update(Text(TV.errors_text(t), style="yellow"))
    q("#xd-runs", Button).label = runs_label(t)
    q("#xd-sync", Static).update(sync_text(t, checking, self.app.spinner()))
    q("#xd-check", Static).update(text_of(TV.check_parts(t, checking, self.app.spinner())))
    q("#xd-log", Static).update(Text(TV.log_text(t), style="dim"))

  def show_login(self, t):
    """Your login of a direct route: open or not (asked every 20 s), its buttons -> transferview.your_login's answer
    (its line under the flow)"""
    known = self.manager.logins.get(t.id)
    if TL.needs_login(t) and (known is None or time.monotonic() - known[1] > 20) and not getattr(self, "asking_login", False):
      self.asking_login = True
      def got(_):
        self.asking_login = False
        self.refresh_view()
      self.manager.login_state(t, got)
    return TV.your_login(t, known)

  def end(self, t, side):
    """The endpoint of a side ("src", "dst") as it is now"""
    m = self.manager
    return E.resolve(self.app, m.endpoint_store, t.source if side == "src" else t.dest, m.endpoint_status)

  def waits_for(self, t):
    """What Run now waits for, in words ("connect jedi", "log in to Globus"); a Globus transfer needs no tab. An
    endpoint its run needs that was not tested in this session is tested once"""
    ends = [self.end(t, "src"), self.end(t, "dst")]
    logged_in = True
    if t.route == "globus":
      from ...transfer import globus as G
      logged_in = G.logged_in()
    for e in ends:
      if not e.connected and (t.route in ("rclone-here", "rclone-cluster") and e.kind in E.RCLONE_KINDS
                              or t.route == "globus" and e.kind == "globus" and logged_in):
        self.manager.ensure_tested(e)
    return TV.waits_for(t, [as_data(e) for e in ends], t.route != "rclone-cluster" or self.manager.secrets_agreed(t), logged_in)

  def show_end(self, t, side):
    """The card of an endpoint: what it is, its state, its paths (links: a click opens one in its tab), and the
    button that fits its state (Connect, Log in in its tab, Open its tab)"""
    e = as_data(self.end(t, side))
    text = text_of(TV.card_parts(t, side, e))
    for path, i in TV.card_paths(t, side):
      text.append(path, style=Style(underline=True) + Style.from_meta({"@click": f"screen.open_end({i})"}))
      text.append("\n")
    self.query_one(f"#xd-{side}-end", Static).update(text)
    button = self.query_one(f"#xd-{side}-connect", Button)
    label = TV.card_button(t, e)
    button.display = label is not None
    if label and str(button.label) != icons.label("connect", label):
      button.label = icons.label("connect", label)

  def connect_end(self, t, side):
    """The button of an endpoint card: log in (a tab: in its tab), or open its tab again"""
    e = self.end(t, side)
    ref = t.source if side == "src" else t.dest
    if e.state == "tab not open":
      tab = ref.get("tab") or {}
      before = {"pre_login": tab.get("pre_login", ""), "pre_login_fallback": tab.get("pre_login_fallback", False)}
      self.app.add_cluster({"ssh": tab["ssh"], **before} if tab.get("ssh") else {"destination": tab.get("destination") or "", **before})
      return
    if e.is_tab and e.cluster is not None:
      self.app.connect_cluster(e.cluster)
    elif not e.is_tab:
      self.app.connect_endpoint(e)

  def action_open_end(self, index):
    """A source (index) or the destination (-1), opened in the tab of its cluster (transferview.path_target: an S3,
    SMB or WebDAV endpoint: its address, to copy; a Globus collection: its folder in Globus's web app)"""
    t = self.transfer
    if t is None:
      return
    src, dst = self.manager.ends(t)
    cluster = dst if index < 0 else src
    d = self.manager.endpoint_store.get(E.ref_id(t.dest if index < 0 else t.source))
    target = TV.path_target(t, index, d.kind if d is not None else "", d.settings if d is not None else None, cluster is not None)
    if target is None:
      return
    how, what = target
    if how == "copy":
      copy_text(self.app, what, "its address")
    elif how == "url":
      self.app.open_url(what)
    elif how == "closed":
      self.app.notify(TV.tab_closed(what), title=t.name, severity="warning")
    else:
      self.app.open_transfer_path(cluster, what, [t.name])

  @on(Button.Pressed)
  def pressed(self, event):
    t = self.transfer
    bid = event.button.id or ""
    if t is None or not bid.startswith("xd-"):
      return
    event.stop()
    if bid == "xd-pause":
      self.confirm_pause(t)
    elif bid == "xd-resume":
      self.manager.resume(t)
    elif bid == "xd-run":
      self.run_now(t)
    elif bid == "xd-edit":
      self.edit(t)
    elif bid == "xd-delete":
      self.delete(t)
    elif bid in ("xd-src-connect", "xd-dst-connect"):
      self.connect_end(t, bid.split("-")[1])
    elif bid == "xd-verify":
      self.manager.verify_now(t)
      self.refresh_view()
    elif bid == "xd-copy":
      in_background(self, lambda: self.manager.command_text(t), lambda text: text and copy_text(self.app, text, "the command"),
                    group="xd-copy", name="the command of the transfer", connection=None)
    elif bid == "xd-job":
      self.app.open_transfer_job(t)
    elif bid == "xd-login":
      open_login(self.app, t, lambda ok: self.refresh_view())
    elif bid == "xd-logout":
      self.manager.close_login(t, self.refresh_view)
    elif bid == "xd-recheck":
      self.manager.recheck(t)
      self.refresh_view()
    elif bid == "xd-runs" and t.runs:
      self.app.push_screen(TransferRunsScreen(t.id))

  def action_pause(self):
    if self.transfer is not None:
      self.confirm_pause(self.transfer)

  def action_resume(self):
    if self.transfer is not None and self.can_continue(self.transfer):
      self.manager.resume(self.transfer)

  def action_run_now(self):
    if self.transfer is not None:
      self.run_now(self.transfer)

  def action_edit(self):
    if self.transfer is not None:
      self.edit(self.transfer)

def as_data(e):
  """An endpoint of the moment (endpoints.resolve) as transferview's functions take it"""
  return {"name": e.name, "kind": e.kind, "where": e.where, "state": e.state, "words": e.words, "connected": e.connected, "is_tab": e.is_tab}

# (a transfer's view, its runs: what they say is slurp/transferview.py's, for the web UI too; here its names, as Rich Text)
sync_state, SYNC_LOOK, STATUS_BORDER = TV.sync_state, TV.SYNC_LOOK, TV.STATUS_BORDER

def sync_text(t, checking=False, spinner=""):
  return text_of(TV.sync_parts(t, checking, spinner))

def status_text(t, manager, spinner=""):
  """The state of a transfer in big, with what it means now"""
  return text_of(TV.status_parts(t, spinner), lambda name: icons.icon(name) or "●")

def fill_table(table, rows):
  """Show rows ([(key, [cells])]) in a table that is refreshed while it is looked at: the same rows, new values: the
  cells that changed are updated in place (scrolling and the cursor stay); rows came or went: it is built anew and
  scrolled back to where it was, the cursor on the same row (as the links table of the connection window)"""
  shown = getattr(table, "slurp_shown", None)
  plain = [(key, [str(c) for c in cells]) for key, cells in rows]
  if shown is not None and [k for k, _ in shown] == [k for k, _ in plain] and table.row_count == len(rows):
    columns = [c.key for c in table.ordered_columns]
    for (key, cells), (_, now), (_, before) in zip(rows, plain, shown):
      for column, cell, new, old in zip(columns, cells, now, before):
        if new != old:
          table.update_cell(key, column, cell, update_width=True)
    table.slurp_shown = plain
    return
  x, y = table.scroll_x, table.scroll_y
  cursor_key = None
  if table.row_count and 0 <= table.cursor_row < table.row_count:
    try:
      cursor_key = table.coordinate_to_cell_key((table.cursor_row, 0)).row_key.value
    except Exception:
      cursor_key = None
  cursor = table.cursor_row
  table.clear()
  for key, cells in rows:
    table.add_row(*cells, key=key)
  table.slurp_shown = plain
  keys = [k for k, _ in rows]
  if rows:
    row = keys.index(cursor_key) if cursor_key in keys else min(max(cursor, 0), len(rows) - 1)
    table.move_cursor(row=row, scroll=False)
  table.call_after_refresh(table.scroll_to, x, y, animate=False)

runs_label, took, stamp, RUN_COLUMNS, rates = TV.runs_label, TV.took, TV.stamp, TV.RUN_COLUMNS, TV.rates

class TransferRunsScreen(TransfersBase):
  """The runs of a transfer, the last first: when, how long, how they ended, how much; a click on one: its details"""
  SHOW_BACK = True
  DEFAULT_CSS = """
  #xr-title { height: auto; padding: 0 1; background: $panel; }
  #xr-list { height: 1fr; }
  """
  BINDINGS = [Binding("escape", "back", "Back")]
  icon_name = "transfer"

  def __init__(self, tid):
    super().__init__()
    self.tid = tid
    self.shown_keys = None

  def compose_left(self):
    yield Static(id="xr-title")
    yield ClickTable(id="xr-list", cursor_type="row", zebra_stripes=True)

  def on_mount(self):
    table = self.query_one("#xr-list", ClickTable)
    for key, label in RUN_COLUMNS:
      table.add_column(label, key=key)
    super().on_mount()
    table.focus()

  def refresh_view(self):
    if not self.is_mounted:
      return
    t = self.manager.get(self.tid)
    if t is None:
      self.query_one("#xr-title", Static).update(Text(TV.DELETED, style="dim"))
      return
    self.query_one("#xr-title", Static).update(text_of(TV.runs_title(t)))
    keys = [str(r["started"]) for r in t.runs]
    if keys == self.shown_keys: # (only when the runs changed: the cursor stays)
      return
    self.shown_keys = keys
    fill_table(self.query_one("#xr-list", ClickTable),
               [(row["key"], [Text(*row[key]) if key == "result" else row[key] for key, _ in RUN_COLUMNS]) for row in TV.run_rows(t)])

  @on(ClickTable.RowSelected, "#xr-list")
  def selected(self, event):
    event.stop()
    self.app.push_screen(TransferRunScreen(self.tid, float(event.row_key.value)))

  def action_back(self):
    self.app.pop_screen()

class TransferRunScreen(TransfersBase):
  """One run of a transfer: when and how long, how it ended and why, what it copied, where it ran, rsync's statistics,
  its errors, its events"""
  SHOW_BACK = True
  DEFAULT_CSS = """
  #xu-body { height: 1fr; padding: 0 1; }
  #xu-body Static { height: auto; }
  #xu-actions { height: auto; margin: 1 0 0 0; }
  #xu-actions Button { margin-right: 1; }
  """
  BINDINGS = [Binding("escape", "back", "Back")]
  icon_name = "transfer"

  def __init__(self, tid, started):
    super().__init__()
    self.tid, self.started = tid, started

  def compose_left(self):
    with VerticalScroll(id="xu-body"):
      yield Static(id="xu-head")
      with Horizontal(id="xu-actions"):
        yield Button(icons.label("jobs", "Its job"), id="xu-job", compact=True, tooltip=TV.tip("run-job"))
      yield Static(id="xu-facts")
      yield Static("rsync's statistics", classes="section")
      yield Static(id="xu-stats")
      yield Static("Errors", classes="section", id="xu-errors-title")
      yield Static(id="xu-errors")
      yield Static("Events", classes="section")
      yield Static(id="xu-events")

  def run_and_transfer(self):
    t = self.manager.get(self.tid)
    return t, TV.run_of(t, self.started)

  def refresh_view(self):
    if not self.is_mounted:
      return
    t, r = self.run_and_transfer()
    q = self.query_one
    if r is None:
      q("#xu-head", Static).update(Text(TV.RUN_GONE, style="dim"))
      return
    q("#xu-head", Static).update(text_of(TV.run_head(t, r)))
    q("#xu-job", Button).display = bool(r.get("job"))
    facts = Text()
    for label, value, style in TV.run_facts(r):
      facts.append(f"{label:12}", style="bold")
      facts.append(f"{value}\n", style=style)
    q("#xu-facts", Static).update(facts)
    stats = Text()
    for label, value in TV.run_stats(r):
      stats.append(f"{label:26}", style="dim")
      stats.append(f"{value}\n")
    q("#xu-stats", Static).update(stats if r.get("stats") else Text(TV.NO_STATS, style="dim"))
    errors = TV.run_errors(r)
    q("#xu-errors-title", Static).display = q("#xu-errors", Static).display = bool(errors)
    q("#xu-errors", Static).update(Text(errors, style="yellow"))
    events = TV.run_events(r)
    q("#xu-events", Static).update(Text(events or "none", style="dim"))

  @on(Button.Pressed, "#xu-job")
  def job_pressed(self, event):
    event.stop()
    t, r = self.run_and_transfer()
    if r is not None and r.get("job"):
      self.app.open_transfer_job(t, r["job"])

  def action_back(self):
    self.app.pop_screen()

# ---- the endpoints: the second fixed subtab of the Transfers tab
STATE_MARKS = TV.STATE_MARKS

def endpoint_state_text(e):
  return text_of(TV.endpoint_state_parts(e.state, e.words))

ENDPOINT_COLUMNS = [("name", "Name"), ("kind", "Kind"), ("where", "Where"), ("state", "Status"), ("used", "Used by")]

class NewEndpointScreen(ModalScreen):
  """Which kind of endpoint: dismissed with the kind, or None"""
  DEFAULT_CSS = """
  NewEndpointScreen { align: center middle; }
  #ne-dialog { width: 70; max-width: 95%; height: auto; border: thick $accent; background: $surface; padding: 1 2; }
  #ne-title { text-style: bold; margin-bottom: 1; }
  #ne-kinds { height: auto; }
  #ne-note { color: $text-muted; height: auto; margin-top: 1; }
  #ne-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]
  KINDS = [("ssh", "SSH: a cluster (it opens as a tab)"), ("s3", "S3 or S3-compatible storage"), ("globus", "Globus collection"),
           ("smb", "SMB share (Windows, Samba)"), ("webdav", "WebDAV (Nextcloud, ownCloud, SharePoint, …)")]

  def __init__(self, available=None):
    super().__init__()
    self.available = dict(available or {"ssh": ""}) # (kind: "" if it can be made, or why not; others: not yet)

  def compose(self) -> ComposeResult:
    with Vertical(id="ne-dialog"):
      yield Static("New endpoint", id="ne-title")
      with RadioSet(id="ne-kinds"):
        for kind, words in self.KINDS:
          why = self.available.get(kind, "not here yet")
          b = RadioButton(words + (f"  ({why})" if why else ""), value=kind == "ssh",
                          disabled=bool(why), classes=f"ne-{kind}")
          b.kind = kind
          yield b
      yield Static("This machine and the cluster tabs are endpoints already.", id="ne-note")
      with Horizontal(id="ne-buttons"):
        yield Button("Cancel", id="ne-cancel", compact=True)
        yield Button("Next", id="ne-next", variant="primary", compact=True)

  @on(Button.Pressed, "#ne-next")
  def next_pressed(self, event):
    event.stop()
    kind = next((b.kind for b in self.query(RadioButton).results(RadioButton) if b.value), None)
    self.dismiss(kind)

  @on(Button.Pressed, "#ne-cancel")
  def cancel_pressed(self, event):
    event.stop()
    self.dismiss(None)

  def action_cancel(self):
    self.dismiss(None)

class EndpointsScreen(TransfersBase):
  """The endpoints: this machine, the cluster tabs (as their logins are), the endpoints defined (S3, Globus, …), how
  many transfers use each"""
  DEFAULT_CSS = """
  #ep-toolbar { height: auto; padding: 0 1; }
  #ep-toolbar Button { margin-right: 1; }
  #ep-list { height: 1fr; }
  #ep-note { height: auto; max-height: 4; padding: 0 1; background: $panel; }
  """
  BINDINGS = [Binding("n", "new", "New endpoint"), Binding("c", "connect", "Connect"), Binding("t", "test", "Test"),
              Binding("e", "edit", "Edit"), Binding("g", "globus_link", "Globus link", show=False),
              Binding("delete", "delete", "Delete")]
  icon_name = "transfer"

  def compose_left(self):
    with Horizontal(id="ep-toolbar"):
      yield Button(icons.label("new_script", "New endpoint…"), id="ep-new", variant="primary", compact=True, tooltip="(n)")
      yield Button(icons.label("reload", "Reload"), id="ep-reload", classes="xfer-reload", compact=True,
                   tooltip="test the S3 and Globus endpoints again (r)")
      yield Button(icons.label("connect", "Connect"), id="ep-connect", compact=True, tooltip="log in to it (c)")
      yield Button(icons.label("disconnect", "Disconnect"), id="ep-disconnect", compact=True)
      yield Button(icons.label("check", "Test"), id="ep-test", compact=True, tooltip="does it answer? (t)")
      yield Button(icons.label("edit", "Edit…"), id="ep-edit", compact=True, tooltip="its settings (a cluster tab: its SSH settings) (e)")
      yield Button("Globus link…", id="ep-globus", compact=True,
                   tooltip="a cluster tab: the Globus collection of its site, so that Globus can move its data (g)")
      yield Button(icons.label("cancel_job", "Delete"), id="ep-delete", variant="error", compact=True, tooltip="(Del)")
    yield ClickTable(id="ep-list", cursor_type="row", zebra_stripes=True)
    yield Static(id="ep-note")

  def on_mount(self):
    table = self.query_one("#ep-list", ClickTable)
    for key, label in ENDPOINT_COLUMNS:
      table.add_column(label, key=key)
    super().on_mount()
    table.focus()

  def endpoints(self):
    m = self.manager
    return E.listing(self.app, m.endpoint_store, m.endpoint_status)

  def used_by(self, eid):
    return [t for t in self.manager.transfers if eid in (E.ref_id(t.source), E.ref_id(t.dest))]

  def refresh_view(self):
    if not self.is_mounted:
      return
    rows = []
    for e in self.endpoints():
      n = len(self.used_by(e.id))
      rows.append((e.id, [Text(e.name, style="bold"), E.KINDS.get(e.kind, e.kind), e.where, endpoint_state_text(e),
                          f"{n} transfer{'s' if n != 1 else ''}" if n else ""]))
    fill_table(self.query_one("#ep-list", ClickTable), rows)
    self.show_note()

  def current(self):
    table = self.query_one("#ep-list", ClickTable)
    if not table.row_count:
      return None
    try:
      eid = table.coordinate_to_cell_key((table.cursor_row, 0)).row_key.value
    except Exception:
      return None
    return next((e for e in self.endpoints() if e.id == eid), None)

  def show_note(self):
    e = self.current()
    note = self.query_one("#ep-note", Static)
    if e is None:
      note.update("")
      return
    text = Text.assemble(("Enter: its window · ", "dim"), (e.name, "bold"), f" · {E.KINDS.get(e.kind, e.kind)}", (f" · {e.where}" if e.where else ""), " · ",
                         endpoint_state_text(e))
    users = self.used_by(e.id)
    if users:
      text.append("\nused by: " + ", ".join(t.name for t in users[:8]) + (" …" if len(users) > 8 else ""), style="dim")
    note.update(text)
    q = self.query_one
    q("#ep-connect", Button).disabled = e.connected or e.kind == "local"
    q("#ep-disconnect", Button).disabled = not e.connected or e.kind == "local"
    q("#ep-delete", Button).disabled = e.is_tab
    q("#ep-edit", Button).disabled = e.kind == "local"
    q("#ep-globus", Button).display = e.kind == "tab"

  @on(ClickTable.RowHighlighted, "#ep-list")
  def highlighted(self, event):
    self.show_note()

  @on(ClickTable.RowSelected, "#ep-list")
  def selected(self, event):
    """Enter or a click: its window (a tab: its connection window, as the tab's; the others: theirs)"""
    event.stop()
    self.action_open()

  def action_open(self):
    e = self.current()
    if e is None:
      return
    if e.is_tab:
      if e.cluster is None:
        self.app.notify(f"{e.name}: its tab is not open", title="Endpoints", severity="warning")
        return
      from .connection import ConnectionScreen
      self.app.push_screen(ConnectionScreen(e.cluster))
      return
    from .endpoint import EndpointScreen
    self.app.push_screen(EndpointScreen(e.id))

  @on(Button.Pressed, "#ep-toolbar Button")
  def pressed(self, event):
    if event.button.id == "ep-reload":
      return # (the Reload of every view of the Transfers tab)
    event.stop()
    {"ep-new": self.action_new, "ep-connect": self.action_connect, "ep-disconnect": self.action_disconnect,
     "ep-test": self.action_test, "ep-edit": self.action_edit, "ep-globus": self.action_globus_link,
     "ep-delete": self.action_delete}[event.button.id]()

  def action_new(self):
    def chosen(kind):
      if kind == "ssh": # (an SSH endpoint is a tab: the + dialog)
        from .dialogs import AddClusterScreen
        self.app.push_screen(AddClusterScreen(), self.app.add_cluster)
      elif kind:
        self.app.edit_endpoint(None, kind)
    self.app.push_screen(NewEndpointScreen(self.app.endpoint_kinds()), chosen)

  def action_connect(self):
    e = self.current()
    if e is None or e.connected:
      return
    if e.is_tab:
      if e.cluster is not None:
        self.app.connect_cluster(e.cluster) # (its tab, with its login)
      return
    self.app.connect_endpoint(e)

  def action_disconnect(self):
    e = self.current()
    if e is None or not e.connected or e.kind == "local":
      return
    if e.is_tab:
      self.app.disconnect(e.cluster)
    else:
      self.manager.endpoint_status[e.id] = ("not connected", "")
    self.refresh_view()

  def action_test(self):
    e = self.current()
    if e is None:
      return
    if e.is_tab:
      self.app.notify(f"{e.name}: {e.state}" + (f" ({e.words})" if e.words else ""), title="Endpoints", timeout=5)
      return
    self.app.test_endpoint(e)

  def action_edit(self):
    e = self.current()
    if e is None:
      return
    if e.kind == "tab": # (a cluster tab, an SSH endpoint: its SSH settings, as its tab's SSH settings…)
      if e.cluster is not None:
        self.app.edit_ssh_settings(e.cluster)
      else:
        self.app.notify(f"{e.name}: its tab is not open", title="Endpoints", severity="warning")
    elif e.kind == "local":
      self.app.notify("this machine has nothing to set", title="Endpoints", timeout=4)
    else:
      self.app.edit_endpoint(e, e.kind)

  def action_globus_link(self):
    """A cluster tab: its link to a Globus collection (its site's)"""
    e = self.current()
    if e is not None and e.kind == "tab":
      self.app.edit_endpoint(e, "tab")

  def action_delete(self):
    e = self.current()
    if e is None:
      return
    if e.is_tab:
      self.app.notify("this machine and the cluster tabs are endpoints as long as they are open: close a tab to remove it",
                      title="Endpoints", severity="warning")
      return
    users = self.used_by(e.id)
    if users:
      self.app.notify(f"{e.name} cannot be deleted: {E.InUse([t.name for t in users])}", title="Endpoints", severity="warning", timeout=10)
      return
    self.app.push_screen(ConfirmScreen("Delete the endpoint?", f"{e.name}: its settings and its secrets in the keyring go away.",
                                       "Delete"), lambda ok: self.app.delete_endpoint(e) if ok else None)
