"""The quota window, and the scratch window: the oldest files of the user in $SCRATCH, which the cluster may delete
after some time without asking, and touching them"""


from rich.progress_bar import ProgressBar as RichProgressBar
from rich.table import Table
from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.coordinate import Coordinate
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Input, Label, Select, Static
from ...resources import icons

from ...cluster.remote import in_background
from ..widgets import ClickTable
from .base import SplitScreen
from ...cluster.storage import oldest_files, quota_info, scratch_dir, touch_files # noqa: F401 (as before)
from .dialogs import ConfirmScreen

from ...storageview import not_connected # noqa: F401 (moved to slurp/storageview.py: its name here as before)
from ... import storageview as SV

def usage_bar(used, limit):
  """[bar, 'used of limit (x%)'] with a colour by how full it is"""
  share = SV.usage(used, limit)
  if share is None:
    return "", Text("no limit", style="dim")
  return RichProgressBar(total=limit, completed=min(used, limit), width=16, complete_style=share[1], finished_style="red"), \
         Text(f"{share[0]:.0%}", style=share[1])

class QuotaScreen(ModalScreen):
  """Quotas of the user and the user's groups on the filesystems of the cluster of a tab (a window; loads in the
  background)"""
  DEFAULT_CSS = """
  QuotaScreen { align: center middle; }
  #quota-dialog { width: 130; max-width: 98%; height: 80%; border: thick $accent; background: $surface; padding: 0 1; }
  #quota-title { text-style: bold; height: auto; margin-bottom: 1; }
  #quota-body { height: 1fr; }
  #quota-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #quota-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close"), Binding("r", "reload", "Reload")]

  def __init__(self, cluster):
    super().__init__()
    self.cluster, self.info, self.fetching = cluster, None, False

  def compose(self):
    with Vertical(id="quota-dialog"):
      yield Static(id="quota-title")
      with VerticalScroll(id="quota-body"):
        yield Static(id="quota-info")
      with Horizontal(id="quota-buttons"):
        yield Button(icons.label("reload", "Reload"), id="quota-reload", variant="primary", compact=True)
        yield Button("Close", id="quota-close", compact=True)

  def on_mount(self):
    self.action_reload()

  @on(Button.Pressed, "#quota-close")
  def action_close(self):
    self.dismiss()

  def set_title(self):
    self.query_one("#quota-title", Static).update(Text(icons.label("quota", SV.quota_title(self.cluster.name, self.fetching, self.info))))

  @on(Button.Pressed, "#quota-reload")
  def action_reload(self):
    if self.fetching:
      return
    why = not_connected(self.cluster)
    if why:
      self.query_one("#quota-info", Static).update(Text(why, style="bold yellow"))
      self.set_title()
      return
    self.fetching = True
    self.set_title()
    self.query_one("#quota-info", Static).update(Text(SV.QUOTA_ASKING, style="dim"))
    def loaded(info):
      self.fetching = False
      if info is not None:
        self.info = info
      self.show()
    in_background(self, quota_info, loaded, group="quota", connection=self.cluster.connection if self.cluster.destination else None)

  def show(self):
    self.set_title()
    info = self.info
    if info is None:
      return
    table = Table(box=None, padding=(0, 1), header_style="bold", expand=False)
    for col, justify in SV.QUOTA_COLUMNS:
      table.add_column(col, justify=justify)
    for e, row in zip(info["entries"], SV.quota_rows(info)):
      kb_limit = e["kb_hard"] or e["kb_soft"]
      files_limit = e["files_hard"] or e["files_soft"]
      space_bar, space_pct = usage_bar(e["kb"], kb_limit)
      files_bar, files_pct = usage_bar(e["files"], files_limit)
      table.add_row(Text.assemble(*row["filesystem"]), row["of"], row["space_used"], row["space_limit"], space_bar, space_pct,
                    row["files_used"], row["files_limit"], files_bar, files_pct)
    parts = [table] if info["entries"] else []
    parts += [Text.assemble(*note) for note in SV.quota_notes(info)]
    space = SV.space_rows(info)
    if space: # (the space of the storage directories' filesystems: always, also where a quota was found)
      parts += [Text.assemble(("\n" + SV.SPACE_TITLE, "bold"), (f"  {SV.SPACE_NOTE}", "dim"))]
      table = Table(box=None, padding=(0, 1), header_style="bold", expand=False)
      for col, justify in SV.SPACE_COLUMNS:
        table.add_column(col, justify=justify)
      for row in space:
        bar, pct = usage_bar(*row["kb"])
        table.add_row(row["filesystem"], row["of"], row["size"], row["used"], row["free"], bar, pct)
      parts.append(table)
    from rich.console import Group
    self.shown = Group(*parts)
    self.query_one("#quota-info", Static).update(self.shown)


DAY = SV.DAY

class ScratchScreen(SplitScreen):
  """The oldest files of the user in the scratch directory (searched in the background), to see what an automatic
  cleanup of the cluster may delete soon, and to touch them. The search is the tab's one (the app's: every view that
  shows the tab's old files shows it, ui/scratchsearch.py)"""
  SHOW_BACK = True
  BINDINGS = [Binding("escape", "back", "Back"), Binding("space", "toggle", "Select"),
              Binding("A", "select_all", "Select all"), Binding("r", "search", "Search again")]

  def __init__(self, cluster):
    super().__init__()
    self.cluster = cluster
    self.result, self.selected = None, set()
    self.search = None # the tab's search (the app's), while shown
    self.shown_dir = None # the search's directory put in its field last
    self.touching = False # a touch ran when the search was shown last
    self.crumbs = [SV.SCRATCH_TITLE]

  @property
  def worker(self):
    """The search's worker while it runs"""
    return self.search.worker if self.search is not None else None

  def compose_left(self):
    with Horizontal(id="scratch-bar"):
      yield Label("directory")
      yield Input(id="scratch-dir", placeholder=SV.DIR_PLACEHOLDER, compact=True)
      yield Label("by")
      yield Select(SV.BY, value="atime", allow_blank=False, id="scratch-by", compact=True)
      yield Label("older than")
      yield Input(SV.DAYS, id="scratch-days", type="integer", compact=True)
      yield Label("days")
      yield Button("Search", id="scratch-search", variant="primary", compact=True)
    with Horizontal(id="scratch-actions"):
      yield Input(id="scratch-exclude", placeholder=SV.EXCLUDE_PLACEHOLDER, tooltip=SV.tip(SV.EXCLUDE_TIP), compact=True)
      yield Button(SV.TOUCH_BUTTONS["touch-selected"], id="touch-selected", compact=True)
      yield Button(SV.TOUCH_BUTTONS["touch-listed"], id="touch-listed", compact=True)
      yield Button(SV.TOUCH_BUTTONS["touch-all"], id="touch-all", variant="warning", compact=True)
    yield Static(id="scratch-status")
    yield ClickTable(id="scratch-files", cursor_type="row", zebra_stripes=True)

  def on_mount(self):
    self.sub_title = f"{SV.SCRATCH_TITLE} · {self.cluster.name}"
    table = self.query_one("#scratch-files", ClickTable)
    for key, label in SV.COLUMNS:
      table.add_column(label, key=key)
    from .help import help_key_in_numbers
    help_key_in_numbers(self)
    self.search = self.app.scratch_join(self.cluster, self, self.scratch_changed)
    self.show_search() # (the search it joined, also one that runs or ran: is_mounted is not yet True here)

  def on_unmount(self):
    self.app.scratch_leave(self.cluster.uid, self)

  def scratch_changed(self):
    """The tab's search changed (here, or in another view): its directory, its state, its result"""
    if self.search is not None and self.is_mounted:
      self.show_search()

  def show_search(self):
    s = self.search
    self.query_one("#scratch-search", Button).label = "Abort" if s.worker is not None else "Search"
    if s.directory and s.directory != self.shown_dir:
      self.shown_dir = s.directory
      self.query_one("#scratch-dir", Input).value = s.directory
    if s.result is not self.result:
      self.result = s.result
      self.selected.clear()
      by = self.query_one("#scratch-by", Select)
      if self.result is not None and by.value != self.result["by"]:
        by.value = self.result["by"]
      self.show()
    elif self.touching and not s.touching and s.state == "done":
      self.show() # (a touch ended and no search follows, e.g. it failed: the result says it again, not "touching …")
    self.touching = s.touching
    if s.state != "done" or s.touching:
      self.status(*s.status(own_abort=s.aborted is not None and s.aborted[0] is None)) # (the terminal's Abort: no web link)

  def connection(self):
    return self.cluster.connection if self.cluster.destination else None

  def status(self, text, style=""):
    self.query_one("#scratch-status", Static).update(Text(text, style=style))

  def days(self):
    return SV.days(self.query_one("#scratch-days", Input).value)

  @on(Button.Pressed, "#scratch-search")
  def search_pressed(self, event):
    event.stop()
    if self.worker is not None:
      self.app.scratch_abort(self.cluster)
    else:
      self.action_search()

  def action_search(self):
    directory = self.query_one("#scratch-dir", Input).value.strip()
    if not directory or self.worker is not None or self.search is None:
      return
    self.shown_dir = directory
    self.search.search(directory, self.query_one("#scratch-by", Select).value)

  def exclude(self):
    """The compiled exclude regex (None: none or invalid)"""
    rx, why = SV.exclude(self.query_one("#scratch-exclude", Input).value)
    if why:
      self.notify(why, severity="error")
    return rx

  def visible(self):
    """Indices of the listed files that are not excluded"""
    return SV.visible(self.result, self.exclude()) if self.result else []

  @on(Input.Submitted, "#scratch-exclude")
  def exclude_changed(self, event):
    self.selected &= set(self.visible())
    self.show()

  @on(Input.Submitted, "#scratch-days")
  @on(Select.Changed, "#scratch-by")
  def options_changed(self, event):
    if isinstance(event, Select.Changed):
      if self.result is not None and self.result["by"] != event.value:
        self.action_search()
    else:
      self.show()

  def show(self):
    r = self.result
    table = self.query_one("#scratch-files", ClickTable)
    table.clear()
    if r is None:
      return
    if r["error"]:
      self.status(*SV.status(r, [], self.days()))
      return
    shown = self.visible()
    for row in SV.scratch_rows(r, shown, self.selected, self.days()):
      table.add_row(row["mark"], row["atime"], row["mtime"], Text(row["age"], style=row["level"]), row["size"],
                    Text(row["path"], style=row["level"]), key=str(row["key"]))
    self.status(*SV.status(r, shown, self.days()))

  @on(DataTable.RowSelected, "#scratch-files")
  def row_selected(self, event):
    event.stop()
    self.query_one("#scratch-files", ClickTable).take_clicked_column()
    self.toggle(int(event.row_key.value))

  def toggle(self, i):
    self.selected.symmetric_difference_update({i})
    self.query_one("#scratch-files", ClickTable).update_cell(str(i), "mark", "✓" if i in self.selected else "")

  def action_toggle(self):
    table = self.query_one("#scratch-files", ClickTable)
    if table.row_count:
      self.toggle(int(table.coordinate_to_cell_key(Coordinate(table.cursor_row, 0)).row_key.value))

  def action_select_all(self):
    if self.result:
      everything = set(self.visible())
      self.selected = set() if self.selected == everything else everything
      self.show()

  @on(Button.Pressed, "#touch-selected, #touch-listed, #touch-all")
  def touch_pressed(self, event):
    event.stop()
    r = self.result
    if r is None or r["error"]:
      self.notify(SV.SEARCH_FIRST, severity="warning")
      return
    which = event.button.id
    if which == "touch-selected" and not self.selected:
      self.notify(SV.tip(SV.SELECT_FIRST), severity="warning")
      return
    shown = self.visible()
    paths = SV.touch_targets(which, r, shown, self.selected)
    what = SV.touch_what(r)
    exclude = self.query_one("#scratch-exclude", Input).value.strip() if self.exclude() else ""
    title, message, button = SV.touch_question(which, r, paths, exclude)
    self.app.push_screen(ConfirmScreen(title, message, button, variant="warning"),
                         lambda ok: self.touch(paths, what, r["directory"] if which == "touch-all" else None, exclude) if ok else None)

  def touch(self, paths, what, directory, exclude=""):
    if self.search is not None:
      self.search.touch(paths, what, directory, exclude)

  def action_back(self):
    self.pop_back()
