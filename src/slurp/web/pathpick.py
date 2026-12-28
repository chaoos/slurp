"""Picking paths on an endpoint in a browser (the TUI's PickPathsScreen; slurp/transferwizard.py says what it shows): a
dialog with a folder's listing, Up, the path to type, Reload, the places of a tab. The sources (multi): the checkboxes
mark files and folders, a click on a folder goes into it, a click on a file toggles its mark; Choose the marked, Choose
this folder, or a pattern (*.h5: the list shows its matches) and Choose the pattern. The destination: Choose this
folder, and New folder… (made in the folder shown, shown to be writable, then into it).

The end is listed by the app (core.wizard_list: ui/webcore_transferwizard.py), with that end's own connection, whatever
tab this browser shows: a tab's folder on its cluster, a bucket with rclone, a collection through Globus."""

import threading
import time

from . import pull, theme
from .. import transferview as TV, transferwizard as TW
from .joblist import STYLE_CLASS
from .help import help_corner

STYLES = {**STYLE_CLASS, "bold blue": "text-blue-8 text-weight-bold"}
CELL = '<q-td :props="props" :class="props.row[props.col.name + \'_c\']">{{ props.value }}</q-td>'
# (the mark of a row: Quasar's selection, not for the row ".."; a click on it marks, and does not go into the folder)
MARK = '<q-checkbox v-if="props.row.key !== \'..\'" dense v-model="props.selected" @click.stop :aria-label="\'mark \' + props.row.key"/>'

# where the TUI's texts name its keys, the web names its controls (drafts, for Roman's OK)
HINT_MULTI = "the checkboxes mark, a click: into a folder" # (the TUI's: Space marks, Enter: into a folder)
HINT_SINGLE = "a click: into a folder"                     # (the TUI's: Enter: into a folder)
UP_TIP = "the folder above"                                # (the TUI's: … (Backspace))
RELOAD_TIP = "list the folder shown again"                 # (the TUI's: … (r))


class PathPicker:
  """The dialog of one choice (its answer: [paths], None: cancelled). endpoint: its data as the snapshot has it; home:
  its tab's login directory ("": none, or no tab)"""

  def __init__(self, view, endpoint, start, multi, home=""):
    from nicegui import ui
    from .job_actions import asking
    self.core, self.client = view.core, view.client
    self.eid, self.name, self.multi, self.home = endpoint["id"], endpoint["name"], multi, home
    self.lister = not endpoint["is_tab"] # (a bucket, a collection: listed by its engine, / or /~/ is its top)
    self.path = TW.pick_start(start, home, self.lister)
    self.entries, self.marked = [], set() # (marked: names in the folder shown)
    self.made = set() # folders made here: shown in their folder also while a listing does not have them (S3)
    self.asked = None # the listing asked for last, until it is there (an earlier one that comes later is dropped)
    self.abort = threading.Event() # set when it closes or its page goes: what the app asks its end for it stops
    self.pattern_field = self.new_row = self.marked_button = self.pattern_button = None
    with asking() as self.dialog, ui.card().classes("w-full max-w-5xl").style("height: 85dvh"):
      help_corner("PickPathsScreen")
      ui.label(TW.pick_title(self.name, multi)).classes("text-weight-bold")
      with ui.row().classes("items-center w-full no-wrap gap-2 slurp-path-bar"):
        ui.button("↑ Up", on_click=self.up).props("no-caps dense flat").tooltip(UP_TIP)
        self.path_field = ui.input(value=self.path).props("dense").classes("col-grow slurp-path").tooltip(TW.PATH_TIP)
        self.path_field.on("keydown.enter", self.path_submitted)
        reload = ui.button("Reload", icon=theme.icon("reload"), on_click=self.reload).props("no-caps dense flat aria-label=Reload").classes("slurp-icon").tooltip(RELOAD_TIP)
        pull.reloads(reload, self.reload, lambda: self.asked is not None)
      self.places = ui.row().classes("items-center gap-1")
      self.table = ui.table(columns=[{"name": k, "label": label, "field": k, "align": "left"}
                                     for k, label in (("name", "Name"), ("size", "Size"), ("mtime", "Modified"))],
                            rows=[], row_key="key", pagination={"rowsPerPage": 0}, selection="multiple" if multi else None,
                            on_select=self.selected if multi else None) \
        .classes("w-full col-grow slurp-dialog-body slurp-dialog-fill").props('flat dense virtual-scroll hide-bottom table-style="max-height: calc(85dvh - 300px)"')
      theme.sortable(self.table) # (a click on a header sorts; the order slurp gives first)
      theme.row_height(self.table, 40)
      self.status = ui.label("").classes("text-grey-7").props('data-testid="path-pick-status"')
      if multi:
        with ui.row().classes("items-center w-full no-wrap gap-2"):
          self.pattern_field = ui.input(placeholder=TW.PATTERN_PLACEHOLDER, on_change=lambda: self.populate()).props("dense clearable") \
            .classes("col-grow").tooltip(TW.PATTERN_TIP)
          self.pattern_field.on("keydown.enter", self.choose_pattern)
          self.pattern_button = ui.button("Choose the pattern", on_click=self.choose_pattern).props("no-caps dense flat")
      else: # (the destination: a new folder in the one shown)
        with ui.row().classes("items-center w-full no-wrap gap-2") as self.new_row:
          self.new_name = ui.input(placeholder=TW.NEW_FOLDER_PLACEHOLDER).props("dense").classes("col-grow")
          self.new_name.on("keydown.enter", self.new_folder)
          ui.button("Create", on_click=self.new_folder).props("no-caps dense")
          ui.button("Cancel", on_click=self.close_new).props("no-caps dense flat")
        self.new_row.visible = False
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
        ui.space() # (Cancel at the left, the actions at the right)
        if not multi:
          ui.button("New folder…", on_click=self.open_new).props("flat no-caps").tooltip(TW.NEW_FOLDER_TIP)
        if multi:
          self.marked_button = ui.button("Choose the marked", on_click=self.choose_marked).props("flat no-caps")
        ui.button("Choose this folder", on_click=lambda: self.dialog.submit([self.path])).props("no-caps")
    self.table.add_slot("body-cell", CELL)
    if multi:
      self.table.add_slot("body-selection", MARK)
      self.table.add_slot("header-selection", "") # (no mark for all of them: the terminal has none)
    self.table.on("rowClick", lambda e: self.clicked(e.args[1]["key"]) if len(e.args) > 1 and e.args[1] else None, [[], ["key"], None])
    self.populate()

  async def answer(self):
    from nicegui import background_tasks
    from .hub import when_gone
    from .job_actions import answer_of
    background_tasks.create(self.go(self.path), name="listing a folder", context=self.client)
    if not self.lister:
      background_tasks.create(self.show_places(), name="the places", context=self.client)
    forget = when_gone(self.client, self.abort.set)
    try:
      return await answer_of(self.dialog)
    finally:
      self.abort.set()
      forget()

  def gone(self):
    return self.dialog.is_deleted or self.client.is_deleted

  def say(self, text, style="dim"):
    self.status.text = text
    self.status.classes(replace=STYLES.get(style, ""))

  async def show_places(self):
    from nicegui import ui
    places = await self.core.wizard_places(self.eid, abort=self.abort)
    if self.gone():
      return
    self.places.clear()
    with self.places:
      for label, path in places:
        ui.button(label, on_click=lambda path=path: self.go(path)).props("no-caps dense flat").tooltip(path)

  async def go(self, path, keep=False):
    """List path (keep: the same folder again, its marks kept where their entries still are)"""
    self.say(f"listing {path} …")
    self.asked = asked = object()
    before = self.path_field.value # (what the path field had: typed into since, it is not overwritten by the listing)
    where, entries, error = await self.core.wizard_list(self.eid, path, abort=self.abort)
    if self.gone() or self.asked is not asked:
      return
    self.asked = None
    if where is None: # (it stays where it was)
      self.say(error, "red")
      return
    entries = TW.pick_entries(entries, self.made, where, time.time())
    names = {e["name"] for e in entries}
    self.path, self.entries, self.marked = where, entries, (self.marked & names if keep else set())
    if self.path_field.value == before:
      self.path_field.value = where
    self.populate()

  def pattern(self):
    """The pattern typed ("" when none, or in a picker without one: the destination's)"""
    return TW.pick_pattern(self.pattern_field.value if self.pattern_field is not None else "")

  def populate(self):
    pattern = self.pattern()
    shown = TW.pick_shown(self.entries, pattern)
    rows = [{"key": "..", "name": "..", "name_c": STYLES["bold"], "size": "", "mtime": "", "_first": True}] if TW.pick_up_row(self.path, pattern) else []
    for e in shown:
      rows.append({"key": e["name"], "name": e["name"] + ("/" if e["dir"] else ""), "_group": 0 if e["dir"] else 1, "name_c": STYLES["bold blue"] if e["dir"] else "",
                   "size": "" if e["dir"] else TV.human(e["size"]), "mtime": TW.pick_mtime(e)})
    self.table.rows = rows
    if self.multi:
      marked = [r for r in rows if r["key"] in self.marked]
      if self.table.selected != marked:
        self.table.selected = marked
      self.marked_button.enabled = bool(self.marked)
      self.pattern_button.enabled = bool(pattern)
    self.say(TW.pick_status(self.path, len(self.marked), pattern, len(shown), self.multi, HINT_MULTI, HINT_SINGLE))

  def selected(self, e=None):
    """The checkboxes changed: the marks of the rows shown are theirs (a marked one a pattern hides stays marked)"""
    shown = {r["key"] for r in self.table.rows}
    self.marked = (self.marked - shown) | {r["key"] for r in self.table.selected if r["key"] != ".."}
    self.populate()

  async def clicked(self, name):
    """A click on a row: into a folder (..: up); a file: its mark toggled (the sources)"""
    if name == "..":
      await self.up()
      return
    entry = next((e for e in self.entries if e["name"] == name), None)
    if entry is None:
      return
    if entry["dir"]:
      await self.go(TW.pick_full(self.path, name))
    elif self.multi:
      self.marked ^= {name}
      self.populate()

  async def up(self):
    parent = TW.pick_parent(self.path)
    if parent is not None:
      await self.go(parent)

  async def reload(self):
    await self.go(self.path, keep=True)

  async def path_submitted(self):
    await self.go(TW.pick_typed(self.path_field.value or "", self.home, self.lister))

  def choose_marked(self):
    if self.marked:
      self.dialog.submit([TW.pick_full(self.path, n) for n in sorted(self.marked)])

  def choose_pattern(self):
    if self.pattern():
      self.dialog.submit([TW.pick_full(self.path, self.pattern())])

  # ---- New folder… (the destination)
  def open_new(self):
    self.new_row.visible = True
    self.new_name.run_method("focus")

  def close_new(self):
    self.new_row.visible = False
    self.new_name.value = ""

  async def new_folder(self):
    """Create: the folder named, in the folder shown, then into it"""
    from .job_actions import tell
    name = (self.new_name.value or "").strip()
    if not TW.folder_name_ok(name):
      self.say(TW.BAD_FOLDER_NAME, "yellow")
      return
    path = TW.pick_full(self.path, name)
    if any(e["name"] == name for e in self.entries):
      self.say(f"{name} is there already: into it")
      self.close_new()
      await self.go(path)
      return
    self.say(f"creating {path} …", "yellow")
    error, note = await self.core.wizard_mkdir(self.eid, path, abort=self.abort)
    if self.gone():
      return
    if error:
      self.say(f"not created: {error}", "red")
      tell(f"{path} not created: {error}", "error", self.name, 8)
      return
    self.close_new()
    self.made.add(path)
    message, seconds = TW.made_note(path, note)
    tell(message, "information", self.name, seconds)
    await self.go(path)


async def pick_paths(view, endpoint, start, multi):
  """Paths of an endpoint (its data as the snapshot has it: endpoint_data), picked in a dialog that starts in the
  folder start; multi: several (the sources) -> [paths], None: cancelled. view: the BrowserView"""
  home = ""
  if endpoint["is_tab"]: # (where it starts without a folder, and what ~ and a relative path typed mean)
    home = (await view.core.wizard_end(endpoint["id"]))["home"]
  return await PathPicker(view, endpoint, start, multi, home).answer()
