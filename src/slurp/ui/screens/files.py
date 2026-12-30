"""Files and directories: opening a path in the fitting window, the directory browser, the text viewer"""

import os
from dataclasses import dataclass

import humanize
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.coordinate import Coordinate
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, DataTable, Input, MarkdownViewer, OptionList, Static, TextArea
from textual.widgets.option_list import Option
from textual.widgets.text_area import Selection


from ...state import TAIL_BYTES
from ...cluster.remote import (
  cluster_work, fs_getsize, fs_kind, fs_read, in_background, local_kind, start_worker, tab_name
)
from ...cluster.paths import is_binary, resolve_path
from ...cluster.storage import drive_dirs
from ...cluster.listing import can_read, listing, local_listing, mode_text, search, short_acl
from ...resources import icons
from ...files import ( # noqa: F401 (also the TUI's names: neutral, the web UI's too)
  CHUNK, DIR_COLUMNS, DIR_LIMIT, PLACE_LABELS, PREVIEW_BYTES, SEARCH_LIMIT, WINDOW, Decoder, access_marks, dir_status,
  entry_name, entry_style, expand_path, find_in, grep_offset, home_of, is_markdown, lines_before, mtime_text, next_sort,
  offset_of_line, pager_status, part_at, part_before, pick_mtime, pick_shown, pick_status, preview_lines, read_part, rewrites,
  search_status, shell_in, shown_entries, shown_results, size_text, sorted_entries, too_long
)
from ..widgets import clean, ClickTable, crumb_title, PathArea
from ..workers import look
from .base import SplitScreen

@dataclass
class FileView:
  """A specialized viewer selected by inspecting a file, before the text fallback."""
  name: str
  matches: object
  open: object

FILE_VIEWS = []

def register_file_view(name, matches, open_view):
  FILE_VIEWS.append(FileView(name, matches, open_view))

def open_path(app, crumbs, path, bases=(), env=None, follow=False, here=False, at_end=None, then=None):
  """Open a directory or dispatch a file to its first matching specialized view, in a subtab of its own (one per
  path: open already, its subtab is shown). here: a directory opens where it is opened (a folder entered in a
  directory view: ← goes back); a file still gets a subtab. What the path is (and what the view needs) is found
  out in a worker: on a remote cluster that takes round trips, which must not block the UI. A view's open() runs in
  the worker and returns what to do on the UI thread. A text file opens at its top, not followed; at_end: at its end
  (a job's log, its progress file), follow: followed (the log of a running job; at its end too)."""
  def work():
    kind = fs_kind(path)
    if kind == "dir":
      show = lambda: app.open_window(DirScreen(crumbs, path, bases=bases, env=env))
      return show if here else (lambda: app.in_new_subtab(show, key=f"path {os.path.normpath(path)}"))
    show = file_view() if kind else lambda: app.notify(f"{path} does not exist (yet)", severity="warning")
    return (lambda: app.in_new_subtab(show, key=f"path {os.path.normpath(path)}")) if show is not None else None

  def file_view():
    for view in FILE_VIEWS:
      if view.matches(path):
        return view.open(app, crumbs, path, bases, env)
    if is_binary(path):
      return lambda: app.notify(f"{path} is a binary file", severity="warning")
    more_bases = list(dict.fromkeys([*bases, os.path.dirname(path)]))
    return lambda: app.open_window(FileScreen([*crumbs, os.path.basename(path)], path=path, follow=follow, at_end=at_end,
                                              bases=more_bases, env=env))
  def opened(show):
    if show:
      show()
    if then is not None: # (opened, or said why not)
      then()
  in_background(app, work, opened, group="open", name=f"opening {path}")

def open_resolved(screen, word, crumbs, bases, env, quiet=True):
  """Open the file or directory a word of a text names (looked up in the background)"""
  def find():
    path = resolve_path(word, bases, env)
    if not path and not quiet:
      fs_kind(word) # (OSError: it is not known, the cluster gives no answer)
    return path or ""
  def opened(path):
    if path:
      open_path(screen.app, crumbs, path, bases, env)
    elif path is not None and not quiet:
      screen.notify(f"no existing file or directory named {word}", severity="warning")
  in_background(screen, find, opened, group="resolve", name=f"looking up {word}")

def open_markdown(app, crumbs, path, bases=(), env=None):
  """(runs in a worker)"""
  try:
    markdown = fs_read(path, size=TAIL_BYTES).decode("utf-8", errors="replace") # the first TAIL_BYTES at most
  except OSError as e:
    msg = f"cannot read {path}: {e}" # (e is gone after the except block)
    return lambda: app.notify(msg, severity="error")
  return lambda: app.open_window(MarkdownScreen(crumbs, path, markdown, bases=bases, env=env))

class MarkdownScreen(SplitScreen):
  """Render a Markdown file with Textual's viewer and table of contents."""

  @property
  def icon_name(self): # (of its subtab)
    return icons.file_kind(os.path.basename(self.path))
  SHOW_BACK = True
  BINDINGS = [Binding("escape", "back", "Back"), Binding("r", "reload", "Reload")]

  def __init__(self, crumbs, path, markdown, bases=(), env=None):
    super().__init__()
    self.path = path
    self.crumbs = [*crumbs, os.path.basename(path)]
    self.markdown = markdown
    self.bases, self.env = list(bases), env

  def compose_left(self):
    yield MarkdownViewer(self.markdown, id="markdown-viewer", show_table_of_contents=True)

  def on_mount(self):
    self.sub_title = crumb_title(self.crumbs)
    self.query_one("#markdown-viewer", MarkdownViewer).focus()

  def action_reload(self):
    def read():
      try:
        return fs_read(self.path, size=TAIL_BYTES).decode("utf-8", errors="replace")
      except OSError as e:
        self.app.call_from_thread(self.notify, f"cannot read {self.path}: {e}", title=tab_name(), severity="error")
        return None
    def show(markdown):
      if markdown is not None:
        self.markdown = markdown
        self.query_one("#markdown-viewer", MarkdownViewer).update(markdown)
    in_background(self, read, show, group="reload")

  def action_back(self):
    self.pop_back()

def with_places(node, cluster, then):
  """then(places) with the places of a tab: [(label, path)] of its home, $SCRATCH, $PROJECT, $STORE and $WORK (those
  set on the cluster), looked up in the background the first time (then kept with the tab)"""
  home = home_of(cluster)
  if cluster.places is not None or not home:
    then(cluster.places or ([("Home", home)] if home else []))
    return
  def found(dirs):
    if dirs:
      cluster.places = [(PLACE_LABELS.get(var, var.title()), path) for var, path in dirs]
    then(cluster.places or [("Home", home)])
  in_background(node, lambda: drive_dirs(home), found, group="places", name="looking up the directories",
                connection=cluster.connection if cluster.destination else None)

class OpenDirScreen(ModalScreen[str | None]):
  """Which directory to open (dismissed with its path, or None): the places of the tab (home first, the default) or
  a path typed in"""
  DEFAULT_CSS = """
  OpenDirScreen { align: center middle; }
  #opendir-dialog { width: 80; max-width: 95%; height: auto; border: thick $accent; background: $surface; padding: 1 2; }
  #opendir-title { text-style: bold; margin-bottom: 1; }
  #opendir-places { height: auto; max-height: 10; margin-bottom: 1; }
  #opendir-path { width: 1fr; }
  #opendir-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #opendir-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, cluster):
    super().__init__()
    self.cluster = cluster
    self.home = home_of(cluster)
    self.places = []

  def compose(self) -> ComposeResult:
    with Vertical(id="opendir-dialog"):
      yield Static(f"Open a directory on {self.cluster.name}", id="opendir-title", markup=False)
      yield OptionList(id="opendir-places")
      yield Input(placeholder="or a path (~/… and relative paths are in your home)", id="opendir-path")
      with Horizontal(id="opendir-buttons"):
        yield Button("Cancel", id="opendir-cancel", compact=True)
        yield Button("Open", id="opendir-open", variant="primary", compact=True)

  def on_mount(self):
    self.show_places([("Home", self.home)], looking=True)
    self.query_one("#opendir-places", OptionList).focus()
    with_places(self, self.cluster, self.show_places)

  def show_places(self, places, looking=False):
    self.places = places
    options = self.query_one("#opendir-places", OptionList)
    highlighted = options.highlighted or 0
    width = max((len(label) for label, _ in places), default=0) + 2
    options.clear_options()
    for i, (label, path) in enumerate(places):
      options.add_option(Option(Text.assemble((label.ljust(width), "bold"), (path, "dim")), id=str(i)))
    if looking:
      options.add_option(Option(Text("looking up $SCRATCH, $PROJECT, … ", style="dim italic"), disabled=True))
    options.highlighted = min(highlighted, len(places) - 1) if places else None

  @on(OptionList.OptionSelected, "#opendir-places")
  def place_chosen(self, event):
    event.stop()
    self.dismiss(self.places[int(event.option.id)][1])

  @on(Button.Pressed, "#opendir-open")
  @on(Input.Submitted, "#opendir-path")
  def open_pressed(self, event):
    event.stop()
    typed = self.query_one("#opendir-path", Input).value.strip()
    if typed:
      self.dismiss(expand_path(typed, self.home))
      return
    highlighted = self.query_one("#opendir-places", OptionList).highlighted
    if highlighted is not None and highlighted < len(self.places):
      self.dismiss(self.places[highlighted][1])

  @on(Button.Pressed, "#opendir-cancel")
  def cancel_pressed(self, event):
    event.stop()
    self.dismiss(None)

  def action_cancel(self):
    self.dismiss(None)

class FilePickScreen(ModalScreen[str | None]):
  """A window to choose a file of the cluster: a directory listing (Enter or a click: into a directory, or the file),
  the path to type, a filter, and for the file under the cursor its end (and what describe(path, tail) says of it);
  dismissed with the path, or None. local: a file of this machine (slurp's), not of the tab's cluster; preview=False:
  nothing of the file is read (a private key: its content is never shown)"""
  DEFAULT_CSS = """
  FilePickScreen { align: center middle; }
  #fp-dialog { width: 120; max-width: 95%; height: 90%; border: thick $accent; background: $surface; padding: 1 2; }
  #fp-title { text-style: bold; height: auto; }
  #fp-bar { height: auto; margin: 1 0 0 0; }
  #fp-up { margin-right: 1; }
  #fp-path { width: 1fr; }
  #fp-reload { margin-left: 1; }
  #fp-filter { margin: 1 0 0 0; }
  #fp-list { height: 1fr; margin: 1 0 0 0; }
  #fp-status { height: auto; color: $text-muted; }
  #fp-preview { height: 9; border: round $panel; padding: 0 1; overflow: hidden hidden; }
  #fp-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #fp-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel"), Binding("backspace", "up", "Up", show=False),
              Binding("r", "reload", "Reload")]
  PREVIEW_BYTES = PREVIEW_BYTES

  def __init__(self, title, start, describe=None, chosen="", local=False, preview=True):
    super().__init__()
    self.title_text, self.path, self.describe, self.chosen = title, start or "/", describe, chosen
    self.local, self.show_preview = local, preview
    self.entries = []
    self.previewed = None

  def compose(self) -> ComposeResult:
    with Vertical(id="fp-dialog"):
      yield Static(self.title_text, id="fp-title", markup=False)
      with Horizontal(id="fp-bar"):
        yield Button("↑ Up", id="fp-up", compact=True, tooltip="the directory above (Backspace)")
        yield Input(self.path, id="fp-path", tooltip="a directory or a file: Enter goes there (~: your home)")
        yield Button(icons.label("reload", "Reload"), id="fp-reload", compact=True, tooltip="list the directory shown again (r)")
      yield Input(id="fp-filter", placeholder="filter the files: a part of the name, or a pattern: run_123*.log, step_??.out, *.[oe]*")
      yield ClickTable(id="fp-list", cursor_type="row", zebra_stripes=True)
      yield Static(id="fp-status")
      yield Static(id="fp-preview", markup=False)
      with Horizontal(id="fp-buttons"):
        yield Button("Cancel", id="fp-cancel", compact=True)
        yield Button("Choose", id="fp-ok", variant="primary", compact=True, disabled=True)

  def on_mount(self):
    table = self.query_one("#fp-list", ClickTable)
    for key, label in (("name", "Name"), ("size", "Size"), ("mtime", "Modified")):
      table.add_column(label, key=key)
    self.go(self.path)
    table.focus()

  def go(self, path, select=""):
    """List a directory (in the background); a file: its directory, the file under the cursor; select: the entry to
    put the cursor on (a file or a directory of it)"""
    self.query_one("#fp-status", Static).update(Text(f"listing {path} …", style="dim"))
    kind_of, lister = (local_kind, local_listing) if self.local else (fs_kind, listing)
    def work():
      try:
        kind = kind_of(path)
        if kind == "file":
          return os.path.dirname(path) or "/", lister(os.path.dirname(path) or "/", DIR_LIMIT)[1], os.path.basename(path)
        if not kind:
          raise OSError(f"{path}: no such directory")
        return path, lister(path, DIR_LIMIT)[1], select
      except OSError as e:
        return None, None, str(e)
    def listed(result):
      if result is None:
        return
      where, entries, select = result
      if where is None: # (it stays where it was)
        self.query_one("#fp-status", Static).update(Text(select, style="red"))
        return
      self.path, self.entries = where, entries
      self.query_one("#fp-path", Input).value = self.path
      self.populate(select or (os.path.basename(self.chosen) if os.path.dirname(self.chosen) == self.path else ""))
    in_background(self, work, listed, group="fp-list")

  def populate(self, select=""):
    table = self.query_one("#fp-list", ClickTable)
    table.clear()
    text = self.query_one("#fp-filter", Input).value.strip()
    if self.path != "/":
      table.add_row(Text("..", style="bold"), "", "", key="..")
    # (the filter is for files: a part of the name, or a pattern, run_12*.log, step_??.out; directories stay, to go on)
    shown = pick_shown(self.entries, text)
    for e in shown:
      name = Text(e["name"] + ("/" if e["dir"] else ""), style="bold blue" if e["dir"] else "" if can_read(e) else "dim")
      size = "" if e["dir"] else humanize.naturalsize(e["size"] or 0)
      table.add_row(name, size, pick_mtime(e), key=e["name"])
    self.query_one("#fp-status", Static).update(Text(pick_status(self.path, shown, self.entries, text), style="dim"))
    if select and select in [e["name"] for e in shown]:
      table.move_cursor(row=table.get_row_index(select))
    elif shown and self.path != "/":
      table.move_cursor(row=1)
    self.preview()

  def current(self):
    """The entry under the cursor (None: none, or ..)"""
    table = self.query_one("#fp-list", ClickTable)
    if not table.row_count:
      return None
    try:
      name = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
    except Exception:
      return None
    return next((e for e in self.entries if e["name"] == name), None)

  @on(ClickTable.RowHighlighted, "#fp-list")
  def highlighted(self, event):
    self.preview()

  def preview(self):
    """The end of the file under the cursor (in the background), and what describe says of it"""
    entry = self.current()
    ok = self.query_one("#fp-ok", Button)
    box = self.query_one("#fp-preview", Static)
    ok.disabled = entry is None or entry["dir"]
    if entry is None or entry["dir"]:
      self.previewed = None
      box.update(Text("a directory: Enter goes into it" if entry else "", style="dim"))
      return
    path = os.path.join(self.path, entry["name"])
    if not self.show_preview:
      box.update(Text("(its content is not shown)", style="dim"))
      return
    if path == self.previewed:
      return
    self.previewed = path
    box.update(Text("reading its end …", style="dim"))
    describe, size = self.describe, entry["size"] or 0
    def work():
      try:
        tail = fs_read(path, max(0, size - self.PREVIEW_BYTES), self.PREVIEW_BYTES).decode("utf-8", errors="replace")
      except OSError as e:
        return None, Text(f"cannot read it: {e}", style="yellow")
      return tail, (describe(path, tail) if describe else None)
    def got(result):
      if result is None or self.previewed != path:
        return
      tail, said = result
      if tail is None:
        box.update(said)
        return
      lines = preview_lines(tail)
      out = Text()
      if said is not None:
        out.append_text(said if isinstance(said, Text) else Text(str(said)))
        out.append("\n")
      out.append("\n".join(lines) or "(empty)", style="dim")
      box.update(out)
    in_background(self, work, got, group="fp-preview")

  @on(ClickTable.RowSelected, "#fp-list")
  def selected(self, event):
    event.stop()
    name = event.row_key.value
    if name == "..":
      self.action_up()
      return
    entry = next((e for e in self.entries if e["name"] == name), None)
    if entry is None:
      return
    if entry["dir"]: # (the filter stays: the same kind of files there)
      self.go(os.path.join(self.path, name))
    else:
      self.dismiss(os.path.join(self.path, name))

  @on(Input.Changed, "#fp-filter")
  def filter_changed(self, event):
    self.populate()

  @on(Input.Submitted, "#fp-filter")
  def filter_submitted(self, event):
    self.query_one("#fp-list", ClickTable).focus()

  @on(Input.Submitted, "#fp-path")
  def path_submitted(self, event):
    text = event.value.strip()
    if text:
      home = os.path.expanduser("~") if self.local or not self.app.clusters else home_of(self.app.cluster)
      self.go(expand_path(text, home or "/"))
    self.query_one("#fp-list", ClickTable).focus()

  @on(Button.Pressed, "#fp-up")
  def action_up(self, event=None):
    if event is not None:
      event.stop()
    if self.focused is not None and isinstance(self.focused, Input) and event is None:
      return # (Backspace while typing)
    if self.path != "/":
      self.go(os.path.dirname(self.path.rstrip("/")) or "/")

  @on(Button.Pressed, "#fp-reload")
  def action_reload(self, event=None):
    """The directory shown, listed again (new files, ones gone); the cursor stays on its entry (a file or a directory)
    if it is still there"""
    if event is not None:
      event.stop()
    entry = self.current()
    self.previewed = None # (the file under the cursor: read again too, it may have grown)
    self.go(self.path, select=entry["name"] if entry else "") # (the directory shown, not the one highlighted)

  @on(Button.Pressed, "#fp-ok")
  def ok(self, event):
    event.stop()
    entry = self.current()
    if entry is not None and not entry["dir"]:
      self.dismiss(os.path.join(self.path, entry["name"]))

  @on(Button.Pressed, "#fp-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)

def access_text(entry):
  """What the user cannot do with an entry: "no read" (red), "no write" (yellow); empty if both"""
  return Text(" ").join(Text(text, style=style) for text, style in access_marks(entry))
class DirScreen(SplitScreen):
  """Directory browser: click (or Enter) a subdirectory to enter it, a file to open it"""
  SHOW_BACK = True
  icon_name = "folder" # (of its subtab)
  BINDINGS = [
    Binding("escape", "back", "Back"),
    Binding("backspace,u", "parent", "Parent"),
    Binding("slash", "filter", "Search"),
    Binding("ctrl+r", "recursive", "Subdirectories", show=False, priority=True),
    Binding("f", "follow", "Follow"),
    Binding("r", "reload", "Reload"),
    Binding("full_stop", "hidden", "Hidden files"),
    Binding("s", "shell_here", "Shell here"),
  ]

  def __init__(self, crumbs, path, bases=(), env=None, search=""):
    super().__init__()
    self.path = os.path.normpath(path)
    self.initial_search = search # (shown with its search open on these names: a part of them, or a pattern, *.log)
    self.base_crumbs = list(crumbs)
    self.crumbs = [*crumbs, self.path.rstrip("/") + "/"]
    self.bases, self.env = list(bases), env # passed on to the files opened from here (e.g. the job's WorkDir)
    self.entries = []
    self.this = None # the directory itself (its permissions, what the user may do)
    self.results = None   # the search's matches in the subdirectories (None: no such search; the listing is shown)
    self.searching = None # (directories looked at, still to look at) while a search runs
    self.search_gen = 0   # (results of an older search are dropped)
    self.search_timer = None
    self.show_hidden = True
    self.following = False
    self.sort_column, self.sort_reverse = "name", False
    self.cluster, self.places = None, []

  def compose_left(self):
    with Horizontal(id="dbar"):
      yield Input(self.path, id="dpath", tooltip="The directory: edit and Enter to go there (~ is your home)")
      yield Horizontal(id="dplaces")
      yield Button(icons.label("shell", "Shell here"), id="dshell", compact=True, tooltip="a shell in this directory, in a subtab (s)")
    yield Static(id="dstatus")
    yield ClickTable(id="dir", cursor_type="row", zebra_stripes=True)
    with Horizontal(id="dsearch"):
      yield Input(id="dfilter", placeholder="search names: a part of them, or *.out, run_? … (Esc: all again)")
      yield Checkbox("Subdirectories", id="drecursive", compact=True,
                     tooltip="search the subdirectories too, in the background (Ctrl+R)")

  def on_mount(self):
    self.sub_title = crumb_title(self.crumbs)
    table = self.query_one("#dir", ClickTable)
    for key, label in DIR_COLUMNS:
      table.add_column(label, key=key)
    self.timer = self.set_interval(2.0, look(self, self.action_reload), pause=True)
    if self.initial_search:
      self.query_one("#dsearch").add_class("visible")
      self.query_one("#dfilter", Input).value = self.initial_search
    self.query_one("#dstatus", Static).update("listing …")
    self.action_reload()
    table.focus()
    self.cluster = self.app.cluster if self.app.clusters else None
    if self.cluster is not None:
      with_places(self, self.cluster, self.show_places)

  def show_places(self, places):
    """The places of the tab as buttons next to the path (home, scratch, project, …)"""
    self.places = places
    bar = self.query_one("#dplaces", Horizontal)
    bar.remove_children()
    bar.mount_all(Button(label, id=f"dplace-{i}", compact=True, tooltip=path) for i, (label, path) in enumerate(places))

  @on(Button.Pressed, "#dshell")
  def shell_pressed(self, event):
    event.stop()
    self.action_shell_here()

  def action_shell_here(self):
    """A shell in this directory, in a subtab: the login shell of the tab's cluster (or this machine's), started there"""
    cluster = self.app.cluster
    name = os.path.basename(self.path.rstrip("/")) or self.path
    where = (cluster.name if cluster is not None and cluster.destination else "the machine slurp runs on")
    self.app.open_shell(shell_in(self.path), f"shell in {name} on {where}", focus=True)

  @on(Button.Pressed, "#dplaces Button")
  def place_pressed(self, event):
    event.stop()
    self.go(self.places[int(event.button.id.removeprefix("dplace-"))][1])

  @on(Input.Submitted, "#dpath")
  def path_submitted(self, event):
    event.stop()
    home = home_of(self.cluster) if self.cluster is not None else ""
    path = expand_path(event.value, home or "/")
    event.input.value = self.path
    self.query_one("#dir").focus()
    if path != self.path:
      self.go(path)

  def go(self, path):
    """To another directory (from the path or a place): here (← comes back); a file opens in a subtab"""
    open_path(self.app, self.base_crumbs, path, bases=self.bases, env=self.env, here=True)

  def scan(self):
    """(the directory, its entries) with permissions, owners, ACLs and what the user may do (cluster/listing.py)"""
    try:
      return listing(self.path, DIR_LIMIT)
    except OSError as e:
      self.app.call_from_thread(self.notify, f"cannot list {self.path}: {e}", title=tab_name(), severity="error")
      return None, []

  scanning = False

  def action_reload(self):
    """List the directory in the background (also every 2 s while following, one listing at a time)"""
    if self.scanning:
      return
    self.scanning = True
    def listed(result):
      self.scanning = False
      if result is not None:
        self.this, self.entries = result
        self.populate()
    in_background(self, self.scan, listed, group="scan")

  def populate(self):
    table = self.query_one("#dir", ClickTable)
    current = None
    if table.row_count:
      try:
        current = table.coordinate_to_cell_key(Coordinate(table.cursor_row, 0)).row_key.value
      except Exception:
        pass
    table.clear()
    if self.path != "/" and self.results is None:
      table.add_row(Text(icons.label("folder", "../"), style="bold"), "", "", "", "", "", "", key="..")
    shown = sorted_entries(self.shown(), self.sort_column, self.sort_reverse) # (directories first)
    for e in shown:
      self.add_entry(table, e)
    if current is not None:
      try:
        table.move_cursor(row=table.get_row_index(current))
      except Exception:
        pass
    self.show_status(len(shown))

  def shown(self):
    """The entries shown: the search's matches in the subdirectories, or the listing (filtered by the search)"""
    if self.results is not None:
      return shown_results(self.results, self.show_hidden)
    text = self.query_one("#dfilter", Input).value if self.query_one("#dsearch").has_class("visible") else ""
    return shown_entries(self.entries, self.show_hidden, text)

  def add_entry(self, table, e):
    name = Text(icons.label(icons.file_kind(os.path.basename(e["name"]), e["dir"]), entry_name(e)), style=entry_style(e))
    table.add_row(name, size_text(e), mtime_text(e), Text(mode_text(e), style="bold" if e["acl"] else ""),
                  f"{e['owner']}:{e['group']}", access_text(e), Text(short_acl(e["acl"]), style="cyan"), key=e["name"])

  def show_status(self, count=None):
    if count is None:
      count = len(self.shown())
    text = self.query_one("#dfilter", Input).value.strip()
    if self.results is not None:
      self.query_one("#dstatus", Static).update(Text.assemble(*search_status(count, text, self.searching, self.results)))
      return
    self.query_one("#dstatus", Static).update(Text.assemble(*dir_status(count, self.entries, self.this, text, self.following)))

  def open(self, name):
    path = os.path.dirname(self.path) if name == ".." else os.path.join(self.path, name)
    open_path(self.app, self.crumbs, path, bases=self.bases, env=self.env, here=True)

  @on(DataTable.RowSelected, "#dir")
  def selected(self, event):
    event.stop()
    self.query_one("#dir", ClickTable).take_clicked_column()
    if event.row_key.value is not None:
      self.open(event.row_key.value)

  @on(DataTable.HeaderSelected, "#dir")
  def sort_by(self, event):
    event.stop()
    self.sort_column, self.sort_reverse = next_sort(event.column_key.value, self.sort_column, self.sort_reverse)
    self.populate()

  def action_back(self):
    bar, path = self.query_one("#dsearch"), self.query_one("#dpath", Input)
    if path.has_focus: # (Esc while editing the path: as it was)
      path.value = self.path
      self.query_one("#dir").focus()
    elif self.searching is not None: # (first Esc: the search stops, its results stay)
      self.stop_search()
      self.show_status()
    elif bar.has_class("visible"): # (then: no search, the listing again)
      bar.remove_class("visible")
      self.query_one("#dfilter", Input).value = ""
      self.results = None
      self.populate()
      self.query_one("#dir").focus()
    else:
      self.pop_back()

  def action_parent(self):
    if self.path != "/":
      self.open("..")

  def action_filter(self):
    self.query_one("#dsearch").add_class("visible")
    self.query_one("#dfilter", Input).focus()

  def action_recursive(self):
    if self.query_one("#dsearch").has_class("visible"):
      box = self.query_one("#drecursive", Checkbox)
      box.value = not box.value

  def recursive(self):
    return self.query_one("#drecursive", Checkbox).value

  @on(Input.Changed, "#dfilter")
  def filter_changed(self, event):
    if not self.recursive(): # (this directory: filtered as you type)
      self.populate()
      return
    if self.search_timer is not None: # (the subdirectories: searched when the typing pauses)
      self.search_timer.stop()
    self.search_timer = self.set_timer(0.5, self.start_search)

  @on(Input.Submitted, "#dfilter")
  def filter_submitted(self, event):
    if self.recursive() and (self.results is None or self.search_text != event.value.strip()):
      self.start_search()
    self.query_one("#dir").focus()

  @on(Checkbox.Changed, "#drecursive")
  def recursive_changed(self, event):
    if event.value:
      self.start_search()
    else:
      self.stop_search()
      self.results = None
      self.populate()

  search_text = ""

  def start_search(self):
    """Search the subdirectories for the names in the search field, in the background: the matches come in batches
    (each a round trip on a cluster), the table and the status follow; a new search, Esc or leaving stops it"""
    if self.search_timer is not None:
      self.search_timer.stop()
      self.search_timer = None
    self.stop_search()
    text = self.query_one("#dfilter", Input).value.strip()
    self.search_text = text
    if not text or not self.recursive():
      self.results = None
      self.populate()
      return
    self.results, self.searching = [], (0, 1)
    self.populate()
    gen, root = self.search_gen, self.path
    def found(matches, done, left):
      self.app.call_from_thread(self.search_found, gen, matches, done, left)
    def body():
      search(root, text, found, SEARCH_LIMIT)
      self.app.call_from_thread(self.search_done, gen)
    start_worker(self, body, "search", exclusive=True, name=f"searching {root}")

  def search_found(self, gen, matches, done, left):
    if gen != self.search_gen or self.results is None:
      return
    table = self.query_one("#dir", ClickTable)
    for e in matches:
      e["name"] = os.path.relpath(e["name"], self.path)
      self.results.append(e)
      if self.show_hidden or not os.path.basename(e["name"]).startswith("."):
        self.add_entry(table, e) # (added as they come; sorted when the search is done)
    self.searching = (done, left)
    self.show_status()

  def search_done(self, gen):
    if gen != self.search_gen:
      return
    self.searching = None
    self.populate()

  def stop_search(self):
    """The search running stops (its results stay)"""
    self.search_gen += 1
    for w in list(self.app.workers):
      if w.node is self and w.group == "search":
        getattr(w, "abort", None) and w.abort.set()
        w.cancel()
    self.searching = None

  def on_unmount(self):
    self.stop_search()

  def action_follow(self):
    self.following = not self.following
    (self.timer.resume if self.following else self.timer.pause)()
    self.populate()

  def action_hidden(self):
    self.show_hidden = not self.show_hidden
    self.populate()

class FileScreen(SplitScreen):
  """Read-only viewer for a file (with tail -f style following) or for text (optionally re-run by a refresher). A
  large file is never read as a whole: a window of it (WINDOW at most) is shown, read on in parts while scrolling past
  its ends; g, G, a line or a percentage (:) and searches jump in it, like less."""
  SHOW_BACK = True

  @property
  def icon_name(self): # (of its subtab)
    return icons.file_kind(os.path.basename(self.path)) if self.path else "file"
  BINDINGS = [
    Binding("escape", "back", "Back"),
    Binding("enter", "open_path", "Open path"),
    Binding("f", "follow", "Follow"),
    Binding("slash", "search", "Search"),
    Binding("n", "find(True)", "Next", show=False),
    Binding("N", "find(False)", "Prev", show=False),
    Binding("g", "top", "Top"),
    Binding("G", "bottom", "Bottom"),
    Binding("colon", "goto", "Go to line / %"),
    Binding("space", "page(1)", "Page down", show=False),
    Binding("b", "page(-1)", "Page up", show=False),
    Binding("j", "line(1)", "Line down", show=False),
    Binding("k", "line(-1)", "Line up", show=False),
    Binding("r", "reload", "Reload"),
    Binding("w", "watch", "Watch"),
    Binding("A", "load_more", "Earlier part", show=False),
  ]

  def __init__(self, crumbs, path=None, text=None, refresher=None, follow=False, bases=(), env=None, at_end=None):
    super().__init__()
    self.crumbs, self.path, self.text, self.refresher = crumbs, path, text, refresher
    self.bases, self.env = list(bases), env # to resolve relative paths in the text
    self.following = follow and path is not None
    # (a file opens at its top; at its end a log (at_end), and one that is followed)
    self.from_top = not (self.following or at_end)
    self.watching = False
    self.chunks = []       # the parts of the file shown: [start, end, lines, whether its first line is written anew in it (a progress
                           # bar)], in order, each but the last up to a line end
    self.first_line = 1    # the number of the first line shown (None: not known yet, being counted)
    self.reading = False   # a part is being read, or the rest of the file searched
    self.searching = False # …the latter, for (a word, forward): what is written meanwhile is shown all the same
    self.asked = 0         # (the places gone to: what was read, or found, for an earlier one is not shown)
    self.term = ""
    self.decoder = None    # (for what follows the end shown: a character may be split between two reads)
    self.timer = None

  # (where the text shown is in the file)
  @property
  def start_pos(self):
    return self.chunks[0][0] if self.chunks else 0

  @property
  def file_pos(self):
    return self.chunks[-1][1] if self.chunks else 0

  @property
  def truncated(self): # (not from the file's start)
    return self.start_pos > 0

  @property
  def head_only(self): # (not up to the file's end)
    return bool(self.chunks) and self.file_size is not None and self.file_pos < self.file_size

  @property
  def whole(self):
    return not self.truncated and not self.head_only

  def compose_left(self):
    yield Static(id="fstatus")
    area = PathArea(id="text", read_only=True, show_line_numbers=True, soft_wrap=False, highlight_cursor_line=False)
    yield area
    yield Input(id="search", placeholder="search (Enter: find, Esc: cancel)")
    yield Input(id="goto", placeholder="go to: a line number (12000), or a place in the file (50%) · Enter: go, Esc: cancel")

  def on_mount(self):
    self.sub_title = crumb_title(self.crumbs)
    self.load()
    self.timer = self.set_interval(1.0, look(self, self.poll), pause=not self.following)
    self.rerun_timer = self.set_interval(5.0, look(self, self.rerun), pause=True)
    self.watch(self.area, "scroll_y", lambda _: self.read_on(), init=False)
    self.query_one("#text").focus()

  def check_action(self, action, parameters):
    if action in ("follow", "load_more", "goto"):
      return self.path is not None
    if action == "watch":
      return self.refresher is not None
    return True

  @property
  def area(self):
    return self.query_one("#text", TextArea)

  file_size = None # as last read

  def update_status(self):
    """Two lines: the file (its path and size; a long path wraps), then what is shown of it and whether it is followed"""
    head, parts = pager_status(self.path, self.file_size, bool(self.decoder), self.first_line, self.area.document.line_count,
                               self.start_pos, self.file_pos, self.whole, self.reading, self.following, self.refresher,
                               self.watching)
    status = Text(head, style="bold") if head else Text()
    if parts:
      status.append(("\n" if head else "") + " · ".join(parts))
    self.query_one("#fstatus", Static).update(status)

  def show_line_numbers(self):
    area = self.area
    area.show_line_numbers = self.first_line is not None
    if self.first_line is not None:
      area.line_number_start = self.first_line

  def count_lines(self):
    """The number of the first line shown, counted on the cluster (in the background) when it is not known"""
    start, path = self.start_pos, self.path
    def counted(n):
      if n is None:
        return
      if start != self.start_pos: # (read on meanwhile: counted again for the start now, unless it is known by then)
        if self.first_line is None and self.start_pos > 0:
          self.count_lines()
        return
      self.first_line = n + 1
      self.show_line_numbers()
      self.update_status()
    in_background(self, lambda: lines_before(path, start), counted, group="count-lines")

  def load(self):
    """Show the text, or read the file (its start or its end, as it opens) in the background"""
    if self.path is None:
      self.area.load_text(clean(self.text or ""))
      self.update_status()
      return
    self.jump("top" if self.from_top and not self.following else "end")

  def jump(self, where, value=None, select="", still=None):
    """Show the part of the file at: "top", "end", "offset" (a byte), "line" (a number), "percent"; the line there
    centred (select: a term to select in it; still: whether one is still where it was read for, when nobody asked for it)"""
    self.asked += 1
    path, asked = self.path, self.asked
    def read():
      try:
        return part_at(path, where, value)
      except OSError as e:
        return None, 0, 0, f"cannot read {path}: {e}\n".encode(), None
    def got(result):
      if asked != self.asked: # (one has gone to another place since)
        return
      self.reading = False
      if result is not None and still and not still(): # (one has gone elsewhere: reading on goes on from there)
        self.update_status()
        self.read_on()
      elif result is not None:
        self.show_part(where, *result, select=select)
    self.reading = True
    in_background(self, read, got, group="load")
    self.update_status()

  def elsewhere(self):
    """One goes to what is shown already: the place that is being read for, or searched, is not wanted any more"""
    self.asked += 1
    if self.reading:
      self.reading = self.searching = False
      self.update_status()

  def show_part(self, where, size, start, end, data, at, select=""):
    area = self.area
    self.file_size = size if where != "end" or size is None else end # (its size may be ahead of what can be read, on a network disk)
    self.decoder = Decoder()
    if size is None: # (unreadable: what went wrong)
      self.chunks, self.first_line = [], 1
      area.load_text(data.decode())
      self.show_line_numbers()
      self.update_status()
      return
    text = self.decoder.decode(data)
    self.chunks = [[start, end, data.count(b"\n"), rewrites(text)]]
    self.first_line = 1 if start == 0 else None
    self.settling = True
    area.load_text(clean(text))
    area.history.clear()
    self.show_line_numbers()
    if start > 0:
      self.count_lines()
    if where == "top":
      area.move_cursor((0, 0))
      area.scroll_home(animate=False)
    elif where == "end" and at is None:
      area.move_cursor((area.document.line_count - 1, 0))
      self.show_end()
    else:
      row = min(data[:max(0, (at or 0) - start)].count(b"\n"), area.document.line_count - 1)
      line = area.document.get_line(row)
      col = line.lower().find(select.lower()) if select else -1
      area.selection = Selection((row, col), (row, col + len(select))) if col >= 0 else Selection.cursor((row, 0))
      place = area.selection, area.scroll_y
      self.call_after_refresh(lambda: place == (area.selection, area.scroll_y) and area.scroll_cursor_visible(center=True, animate=False))
    def settled():
      self.settling = False
    self.call_after_refresh(lambda: self.call_after_refresh(settled))
    self.update_status()

  settling = False # (a part just shown: the view goes to its place first)

  def show_end(self):
    """The view at the end of what is shown: at once, and again once that is drawn, as its height is known only then (not if
    one has gone elsewhere in between)"""
    area = self.area
    area.scroll_end(animate=False, immediate=True)
    y = area.scroll_y
    self.call_after_refresh(lambda: area.scroll_y == y and area.scroll_end(animate=False, immediate=True))

  # ---- reading on: past the ends of the part shown
  def read_on(self):
    """Near the top of what is shown: the part before it; near its end: the part after it (in the background)"""
    if self.path is None or self.reading or self.settling or not self.chunks or self.file_size is None:
      return
    area = self.area # (by what is in sight: a cursor that the mouse has left behind does not count, a key brings it into sight)
    if area.scroll_y <= 1 and area.scroll_y >= area.max_scroll_y - 1 and sum(map(len, area.document.lines)) + CHUNK > WINDOW:
      return # (all of it is in sight, a few lines of a megabyte: no more is read by itself)
    if self.start_pos > 0 and area.scroll_y <= 1:
      self.read_before()
    elif self.head_only and area.scroll_y >= area.max_scroll_y - 1:
      self.read_after()

  @on(TextArea.SelectionChanged, "#text")
  def cursor_moved(self, event):
    self.read_on()

  def read_before(self):
    end, path, area = self.start_pos, self.path, self.area
    def got(result):
      other = 1 < area.max_scroll_y <= area.scroll_y + 1 # (one is at the end of what is shown by now)
      try:
        shown(result)
      finally: # (only now: what the insert moves would read the same part again, its answer then dropped as late)
        self.reading = False
      self.update_status()
      if other:
        self.call_after_refresh(self.read_on)
    def shown(result):
      if result is None or end != self.start_pos:
        return
      start, _end, data = result
      text, anew = part_before(data, self.chunks[0][3])
      row, col = area.cursor_location
      y = area.scroll_y
      area.insert(text, (0, 0))
      area.history.clear()
      added = data.count(b"\n")
      self.chunks.insert(0, [start, end, added, anew])
      if start == 0:
        self.first_line = 1
      elif self.first_line is not None:
        self.first_line -= added
      area.move_cursor((row + added, col))
      self.trim("top", y + added)
    self.reading = True
    # (up to the part shown, whole: not cut at its last line end, which a line longer than a part has not)
    in_background(self, lambda: read_part(path, max(0, end - CHUNK), end, end), got, group="read-on")
    self.update_status()

  def read_after(self):
    start, path, size, area = self.file_pos, self.path, self.file_size, self.area
    def got(result):
      other = area.scroll_y <= 1 < area.max_scroll_y # (one is at the top of what is shown by now)
      try:
        shown(result)
      finally: # (only now: the insert moves the cursor, which would read the same part again, its answer then dropped as
        self.reading = False # late, and the view stuck at the end shown: nothing moves any more there to read on)
      self.update_status()
      if other:
        self.call_after_refresh(self.read_on)
    def shown(result):
      if result is None or start != self.file_pos:
        return
      _start, end, data = result
      if not data: # (its end: it was cut meanwhile, or its size was ahead)
        self.file_size = start
        return
      kept, y = area.selection, area.scroll_y
      anew = self.append_text(data)
      area.selection = kept # (an insert at the end takes a cursor that is there along, and so on to the file's end: PageDown)
      self.chunks.append([start, end, data.count(b"\n"), anew])
      self.trim("bottom", y)
    self.reading = True
    # (from where the text shown ends, also within a line)
    in_background(self, lambda: read_part(path, start, min(size, start + CHUNK), size, align=False), got, group="read-on")
    self.update_status()

  def append_text(self, data):
    """What follows the text shown: its last line goes on, or is written anew (a progress bar) -> whether it is"""
    text, area = self.decoder.decode(data), self.area
    end, anew = area.document.end, rewrites(text)
    area.replace(clean(text), (end[0], 0) if anew else end, end, maintain_selection_offset=True)
    area.history.clear()
    return anew

  def trim(self, keep, y):
    """More than WINDOW shown: the parts farthest from where one reads go (keep: "top" or "bottom", the end read), and row y
    is at the top of the view"""
    area = self.area
    while too_long(self.chunks, area.document.lines):
      first = y <= self.chunks[0][2] + 1
      last = y + area.scrollable_content_region.height >= area.document.line_count - self.chunks[-1][2] - 2
      if first and last and self.file_pos - self.start_pos <= 2 * WINDOW:
        break # (lines of 100 kB: the first and the last part are in sight. The one that goes would be read again at once, then the other one, for ever)
      if first != last: # (one has gone to the first or to the last part meanwhile: what is in sight stays)
        keep = "top" if first else "bottom"
      if keep == "bottom": # (the first part goes; the view stays on the same text)
        if self.file_pos - self.chunks[1][0] < CHUNK: # (…unless hardly anything would be left: it has grown long, append)
          break
        lines = self.chunks.pop(0)[2]
        row, col = area.cursor_location
        area.delete((0, 0), (lines, 0))
        area.move_cursor((max(0, row - lines), col))
        y -= lines
        if self.first_line is not None:
          self.first_line += lines
      else: # (the last part goes: what follows the end shown is read again when needed)
        self.chunks.pop()
        rows = sum(c[2] for c in self.chunks)
        area.delete((rows, 0), area.document.end)
        self.decoder = Decoder()
    area.history.clear()
    self.show_line_numbers()
    area.scroll_to(y=max(0, y), animate=False) # (last, what was in sight: each insert scrolls to the cursor, which the mouse leaves behind)

  polling = False

  def poll(self):
    """Append what was written to the file since the last poll (when its end is shown). Read in a worker: on a remote
    cluster it takes round trips, which must not block the UI."""
    if self.polling or (self.reading and not self.searching) or self.decoder is None or self.head_only:
      return
    self.polling, pos = True, self.file_pos
    def read():
      size, data = None, b""
      try:
        size = fs_getsize(self.path)
        if size > pos:
          data = fs_read(self.path, pos, TAIL_BYTES)
      except OSError: # (the next poll)
        size = None
      finally:
        self.app.call_from_thread(self.append, pos, size, data)
    start_worker(self, read, "poll", exclusive=False)

  def append(self, pos, size, data):
    self.polling = False
    if size is None or pos != self.file_pos or not self.is_mounted or self.decoder is None: # unreadable, reloaded
      return
    if not self.chunks: # (it could not be read when it was loaded again)
      if data: # (it can now)
        self.load()
      return
    self.file_size = size if size < pos or len(data) >= TAIL_BYTES else pos + len(data) # (less than its size said: that is its end)
    if size < pos: # truncated or replaced
      self.load()
      return
    if not data:
      return
    area = self.area
    here = lambda: area.scroll_y >= area.max_scroll_y - 1
    at_end = here()
    if size > pos + TAIL_BYTES and not self.reading and at_end:
      self.jump("end", still=here) # (more than one read brings: its end at once, as it opens; not while one is on the way
      return                       # elsewhere, or when one has gone there by then)
    last, whole = self.chunks[-1], self.decoder.whole # (whole: the text shown ends with a line's end)
    full, more = last[1] - last[0] >= CHUNK, pos + len(data) < self.file_size # (more: than one read brings)
    if more or (full and not whole): # (up to a line's end, where another part can begin)
      data = data[:data.rfind(b"\n") + 1] or data
    if not more: # (…the line begun after it comes with the next look)
      self.file_size = pos + len(data)
    y = area.scroll_y
    anew = self.append_text(data)
    if whole and full: # (a new part: the parts before can go when it all gets too long)
      self.chunks.append([pos, pos + len(data), data.count(b"\n"), anew])
    else:
      last[1:] = last[1] + len(data), last[2] + data.count(b"\n"), last[3] or (anew and not last[2])
    self.trim("bottom", y)
    if at_end:
      self.show_end()
    self.update_status()

  def action_back(self):
    for name in ("#search", "#goto"):
      box = self.query_one(name, Input)
      if box.has_class("visible"):
        box.remove_class("visible")
        self.area.focus()
        return
    self.pop_back()

  @on(PathArea.PathClicked)
  def path_clicked(self, event):
    open_resolved(self, event.word, self.crumbs, self.bases, self.env)

  def action_open_path(self):
    word = self.area.word_at_cursor()
    if word:
      open_resolved(self, word, self.crumbs, self.bases, self.env, quiet=False)
    else:
      self.notify("no file or directory name at the cursor", severity="warning")

  def action_follow(self):
    self.following = not self.following
    if self.following and (self.head_only or not self.chunks): # (the end is read, then followed; also of a file that is just being opened)
      self.from_top = False
      self.jump("end")
      self.timer.resume()
      self.update_status()
      return
    if self.following:
      self.action_bottom()
      self.poll()
      self.timer.resume()
    else:
      self.timer.pause()
    self.update_status()

  def action_top(self):
    if self.path and (self.truncated or not self.chunks): # (the file's start is not shown, also while it is being opened: read it)
      self.jump("top")
      return
    self.elsewhere()
    self.area.move_cursor((0, 0))
    self.area.scroll_home(animate=False)

  def action_bottom(self):
    if self.path and (self.head_only or not self.chunks): # (the file's end is not shown, also while it is being opened: read it)
      self.from_top = False
      self.jump("end")
      return
    self.elsewhere()
    area = self.area
    area.move_cursor((area.document.line_count - 1, 0))
    self.show_end()

  def action_page(self, direction):
    (self.area.action_cursor_page_down if direction > 0 else self.area.action_cursor_page_up)()

  def action_line(self, direction):
    (self.area.action_cursor_down if direction > 0 else self.area.action_cursor_up)()

  def action_goto(self):
    box = self.query_one("#goto", Input)
    box.add_class("visible")
    box.value = ""
    box.focus()

  @on(Input.Submitted, "#goto")
  def goto_submitted(self, event):
    text = event.value.strip().replace(",", "").replace("_", "")
    event.input.remove_class("visible")
    self.area.focus()
    try:
      if text.endswith("%"):
        self.jump("percent", float(text[:-1]))
        return
      line = int(text)
    except ValueError:
      self.notify("a line number (12000) or a place in the file (50%)", severity="warning")
      return
    first = self.first_line
    rows = self.area.document.line_count
    read = self.chunks or not self.path # (else it is just being opened, or it says why the file could not be read: it is read)
    if read and first is not None and first <= line < first + rows: # (shown already)
      self.elsewhere()
      area = self.area
      area.move_cursor((line - first, 0))
      area.scroll_cursor_visible(center=True, animate=False)
    else:
      self.jump("line", max(1, line))

  def action_load_more(self):
    """The part before the text shown (A; scrolling up past the top reads it too)"""
    if not self.path or self.start_pos <= 0:
      self.notify("the file is shown from its start")
      return
    if not self.reading:
      self.read_before()

  def action_reload(self):
    if self.refresher:
      self.rerun()
    else:
      self.load()

  def action_watch(self):
    self.watching = not self.watching
    (self.rerun_timer.resume if self.watching else self.rerun_timer.pause)()
    self.update_status()

  @cluster_work("rerun")
  def rerun(self):
    text = self.refresher()
    self.app.call_from_thread(self.show_text, text)

  def show_text(self, text):
    self.text = text
    self.load()

  def action_search(self):
    search = self.query_one("#search", Input)
    search.add_class("visible")
    search.value = self.term
    search.focus()

  @on(Input.Submitted, "#search")
  def search_submitted(self, event):
    event.input.remove_class("visible")
    self.term = event.value
    self.area.focus()
    self.action_find(True)

  def action_find(self, forward):
    """The next (previous) match: in the text shown, then (a large file) in the rest of the file, searched on the
    cluster; the whole file shown: around"""
    if not self.term:
      self.action_search()
      return
    area, term = self.area, self.term.lower()
    doc = area.document
    n = doc.line_count
    sel = area.selection
    row, col = (max(sel.start, sel.end) if forward else min(sel.start, sel.end))
    around = self.path is None or self.whole
    found = find_in(doc.get_line, n, row, col, term, forward, around)
    if found is not None:
      r, c = found
      area.selection = Selection((r, c), (r, c + len(term)))
      area.scroll_cursor_visible(center=True)
      return
    if around or (forward and not self.head_only) or (not forward and not self.truncated):
      self.notify(f"'{self.term}' not found" + ("" if around else " " + ("below" if forward else "above")), severity="warning")
      return
    if self.searching == (self.term, forward): # (pressed again: it does not start over)
      return
    self.asked += 1
    path, offset, raw, asked = self.path, (self.file_pos if forward else self.start_pos), self.term, self.asked
    def found(result):
      if asked != self.asked:
        return
      self.reading = self.searching = False
      if result and result[0] is not None:
        self.jump("offset", result[0], select=raw)
        return
      if result: # (None: it failed, which is said already)
        self.notify(f"'{raw}' not found {'below' if forward else 'above'} (in the rest of the file)", severity="warning")
      self.update_status()
      self.read_on() # (one may have come to an end of what is shown meanwhile)
    self.reading, self.searching = True, (raw, forward)
    self.notify(f"searching the rest of the file for '{raw}' …", timeout=3)
    in_background(self, lambda: (grep_offset(path, raw, offset, forward),), found, group="search-file", name="searching the file")
    self.update_status()

register_file_view("Markdown", is_markdown, open_markdown)
