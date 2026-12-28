"""Old files in scratch of a tab in a browser (the terminal's ScratchScreen, ui/screens/storage.py; slurp/storageview.py
says what it shows and asks): a subtab with the user's oldest files in the tab's scratch directory, how old each is
(red: older than the days typed, yellow: in their last fifth), Search / Abort, the exclude regex, Touch selected, Touch
all listed, Touch all my files there (with the terminal's question), Select all.

The search is the tab's ONE (the app's, ui/scratchsearch.py; decision L4.4 of M5): a view joins the one that runs or
ran (core.scratch_view: one starts, with $SCRATCH looked up, when none is there) and follows it (the tab's topic
"scratch"); Search starts it again for every view, Abort stops it for every view (the find on the cluster too; the
others say who did it), a touch is the tab's (logged with who did it, said to every view: the app's "tab-notice").
The view leaving (its subtab closed, its tab closed, its page gone: core.scratch_unview) stops nothing another view
shows; the last one gone, the find stops. What a page typed, marked and chose is its own. On a phone a pull searches
again, as the terminal's r (web/pull.py: a search or a touch that runs is waited for, never aborted)."""

from .. import storageview as SV
from . import pull, theme
from .help import help_button

NAME = "scratch" # (its subtab's name: one per tab)
LABEL = SV.SCRATCH_TITLE # (its icon: the subtab's)
LOG_IN_FIRST = "log in first" # (the terminal's)
# where the terminal has a key, the web a control; what the web says that the terminal need not (drafts, for Roman's OK)
SELECT_ALL = "Select all" # (the terminal's A)
SELECT_ALL_TIP = "selects all files listed; again: none"

# a cell: the age and the path coloured by how old the file is, as the terminal's
CELL = ('<q-td :props="props" :class="[\'age\', \'path\'].includes(props.col.name) ? props.row.c : \'\'" '
        'class="slurp-pre">{{ props.value }}</q-td>')

# the mark of a file: a check, where the column's marks have its key (a click sends the column, not every row again); on a
# phone in a box, an empty one while it is not marked: that a tap marks a file is said nowhere else there
MARK_CELL = ('<q-td :props="props"><q-icon v-if="(props.col.marks || []).includes(props.row.key)" name="sym_o_check" size="18px" class="text-primary slurp-mark"/>'
             '<span v-else class="slurp-narrow slurp-mark"/></q-td>')


def open_scratch(panel):
  """Old files in scratch of the panel's tab: its subtab (one per tab; open already: shown). A tab that is not
  logged in: said so, as the terminal (no subtab)"""
  from .job_actions import tell
  cluster = panel.view.core.cluster(panel.uid)
  if cluster is None:
    return
  if cluster.destination and not (cluster.connection is not None and cluster.connection.ready):
    tell(LOG_IN_FIRST, "warning")
    return
  panel.open_view(NAME, lambda box: ScratchView(panel, box), LABEL, icon="scratch")


class ScratchView:
  """The tab's search in one subtab of one browser"""

  def __init__(self, panel, box):
    from nicegui import ui
    from .hub import when_gone
    from .job_actions import integer_input
    self.panel, self.view, self.core, self.uid = panel, panel.view, panel.view.core, panel.uid
    self.client, self.outer = panel.view.client, box
    self.viewer = (self.client.id, f"{NAME} {self.uid}") # (per tab: a page may show the subtab of two tabs)
    self.snap = None           # the search as the app said it last
    self.seq = -1              # …its number of changes (an older answer is not shown)
    self.result = None         # the result shown (the search's: read only)
    self.selected = set()      # the indices of the files marked (this page's)
    self.shown_dir = None      # the search's directory put in its field last (what is typed meanwhile stays)
    self.setting = False       # (a field set from the search: not taken as the user's change)
    self.left = False
    flat = "no-caps dense outline"
    with box:
      self.box = ui.column().classes("w-full gap-2").props('data-testid="scratch-view"')
    with self.box:
      pull.without_button(self.search_again, self.busy) # (Search stays: it is the way to another directory)
      with ui.row().classes("w-full items-center no-wrap gap-2 slurp-bar"): # (its groups are lines on a phone, nothing when wide)
        with ui.element("div").classes("slurp-group"):
          ui.label("directory")
          self.directory = ui.input(placeholder=SV.DIR_PLACEHOLDER).props('dense data-testid="scratch-dir"').classes("col")
        with ui.element("div").classes("slurp-group"):
          ui.label("by")
          self.by = ui.select({value: label for label, value in SV.BY}, value="atime", on_change=self.by_changed) \
            .props('dense data-testid="scratch-by"').style("min-width: 12rem")
        with ui.element("div").classes("slurp-group"):
          ui.label("older than")
          self.days_field = integer_input(None, SV.DAYS).props('dense data-testid="scratch-days"').style("width: 5rem")
          self.days_field.on("keydown.enter", lambda: self.show())
          ui.label("days")
          self.search = ui.button("Search", on_click=self.search_pressed, color="primary") \
            .props('no-caps dense data-testid="scratch-search"').style("min-width: 6rem")
          help_button("ScratchScreen")
      with ui.row().classes("w-full items-center no-wrap gap-2 slurp-bar"):
        self.exclude_field = ui.input(placeholder=SV.EXCLUDE_PLACEHOLDER).props('dense data-testid="scratch-exclude"').classes("col slurp-full")
        self.exclude_field.tooltip(SV.tip(SV.EXCLUDE_TIP, web=True))
        self.exclude_field.on("keydown.enter", self.exclude_changed)
        self.touch_buttons = {}
        for which, label in SV.TOUCH_BUTTONS.items():
          self.touch_buttons[which] = ui.button(label, on_click=lambda _e=None, which=which: self.touch_pressed(which),
                                                color="warning" if which == "touch-all" else "primary") \
            .props(f'{flat if which != "touch-all" else "no-caps dense"} data-testid="{which}"')
        self.select_all = ui.button(SELECT_ALL, on_click=self.select_all_pressed).props(f'{flat} data-testid="scratch-select-all"') \
          .tooltip(SELECT_ALL_TIP)
      self.status = ui.label(SV.LOOKING).props('data-testid="scratch-status"').style("white-space: pre-wrap")
      columns = [{"name": key, "label": label, "field": key, "align": "right" if key in ("age", "size") else "left"}
                 for key, label in SV.COLUMNS]
      self.table = ui.table(columns=columns, rows=[], row_key="key", pagination={"rowsPerPage": 0}) \
        .classes("w-full slurp-rows").props('flat dense virtual-scroll hide-bottom table-style="max-height: calc(100dvh - 300px)" '
                                            'data-testid="scratch-files"')
      theme.sortable(self.table, skip=("mark",)) # (a click on a header sorts; the order slurp gives first)
      theme.row_height(self.table, 82)
      self.show_time("atime")
      self.table.add_slot("body-cell", CELL)
      self.table.add_slot("body-cell-mark", MARK_CELL)
      self.table.on("rowClick", lambda e: self.toggle((e.args[1] or {}).get("key") if len(e.args) > 1 else None))
    self.unsubscribe = self.view.hub.subscribe(self.client, self.uid, "scratch", self.changed)
    self.forget = when_gone(self.client, self.leave) # (the page gone: the core is told, also without its panel's end)
    self.later(self.join())

  # ---- the tab's search
  def gone(self):
    return self.left or self.outer.is_deleted or self.client.is_deleted

  def later(self, work):
    from nicegui import background_tasks
    background_tasks.create(work, name="old files in scratch", context=self.client)

  async def join(self):
    """It shows the tab's search (one starts when there is none)"""
    try:
      snap = await self.core.scratch_view(self.uid, self.viewer)
    except RuntimeError: # (slurp is ending)
      return
    if self.gone(): # (it went meanwhile: it leaves again, also when its leave reached the app before its join)
      self.leave()
      try:
        await self.core.scratch_unview(self.viewer)
      except RuntimeError:
        pass
      return
    if snap is not None:
      self.changed(snap)

  def changed(self, snap):
    """The tab's search changed (here, or in another view): its directory, its state, its result"""
    if snap is None or self.gone() or snap.get("seq", 0) < self.seq:
      return
    before, self.snap, self.seq = self.snap, snap, snap.get("seq", 0)
    self.search.text = "Abort" if snap["running"] else "Search"
    if snap["directory"] and snap["directory"] != self.shown_dir:
      self.shown_dir = snap["directory"]
      self.set_field(self.directory, snap["directory"])
    if snap["state"] == "searching" and snap.get("by") in ("atime", "mtime"):
      self.set_field(self.by, snap["by"])
    if snap["result"] is not self.result:
      self.result = snap["result"]
      self.selected.clear()
      if self.result is not None:
        self.set_field(self.by, self.result["by"])
        self.show_time(self.result["by"])
      self.show()
    elif before is not None and before["touching"] and not snap["touching"] and snap["state"] == "done":
      self.show() # (a touch ended and no search follows, e.g. it failed: the result says it again, not "touching …")
    if snap["state"] != "done" or snap["touching"]:
      self.say(*self.own_status(snap))

  def own_status(self, snap):
    """What it says while no result says it: an Abort of this page's in its own words, another's with who did it"""
    aborted = snap.get("aborted")
    return tuple(snap["own_status"] if aborted is not None and aborted.get("page") == self.client.id else snap["status"])

  def set_field(self, field, value):
    if field.value != value:
      self.setting = True
      try:
        field.value = value
      finally:
        self.setting = False

  def say(self, text, style=""):
    from .job_actions import STYLES
    self.status.text = text.replace("press Search", "click Search") # (the terminal's words: a button is pressed there)
    self.status.classes(replace=STYLES.get(style, ""))

  def show_time(self, by):
    """On a phone a row has the time searched by, not the other one"""
    self.table.columns = theme.row_classes(self.table.columns, "path", wrap=("path",), mark="mark", more=("mtime" if by == "atime" else "atime",))

  def running(self):
    return self.snap is not None and self.snap["running"]

  def busy(self):
    """What a pull waits for: the search that runs, or a touch, which searches again itself when it is done"""
    return self.snap is not None and bool(self.snap["running"] or self.snap["touching"])

  def days(self):
    return SV.days(self.days_field.value)

  def exclude(self):
    """The compiled exclude regex (None: none, or not one: said so)"""
    from .job_actions import tell
    rx, why = SV.exclude(self.exclude_field.value)
    if why:
      tell(why, "error")
    return rx

  def visible(self):
    """The indices of the files listed that are not excluded"""
    return SV.visible(self.result, self.exclude()) if self.result else []

  def show(self):
    """The result in the table, as the terminal's"""
    r = self.result
    if r is None:
      self.table.rows = []
      self.table.update()
      return
    if r["error"]:
      self.table.rows = []
      self.table.update()
      self.say(*SV.status(r, [], self.days()))
      return
    from .job_actions import STYLES
    shown, days = self.visible(), self.days()
    self.table.rows = [{**{k: v for k, v in row.items() if k != "mark"}, "c": STYLES.get(row["level"], "")}
                       for row in SV.scratch_rows(r, shown, self.selected, days)]
    self.show_marks()
    self.table.update()
    self.say(*SV.status(r, shown, days))

  # ---- what the user does
  async def search_pressed(self):
    """Search, or Abort while the search runs (for every view)"""
    from .tabs import by
    if self.running():
      try:
        await self.core.scratch_abort(self.uid, by(self.view), self.client.id)
      except RuntimeError:
        pass
      return
    await self.search_again()

  async def search_again(self):
    directory = (self.directory.value or "").strip()
    if not directory or self.running():
      return
    self.shown_dir = directory
    try:
      await self.core.scratch_search(self.uid, directory, self.by.value)
    except RuntimeError:
      pass

  def by_changed(self, e):
    """Another time chosen: a result by the other one is searched again (as the terminal). (Not async: a value set
    from the search is known as such only while it is set)"""
    if self.setting or self.result is None or self.result["by"] == e.value:
      return
    self.later(self.search_again())

  def exclude_changed(self):
    """Enter in the exclude field: the list without the files it matches; marks of files left out go"""
    self.selected &= set(self.visible())
    self.show()

  def toggle(self, key):
    """A click on a row marks it, or not (the terminal's Space)"""
    if not isinstance(key, int) or self.result is None or not 0 <= key < len(self.result["files"]):
      return
    self.selected.symmetric_difference_update({key})
    self.show_marks()

  def show_marks(self):
    """The files marked: the mark column carries their keys"""
    marks = sorted(self.selected)
    if any(c["name"] == "mark" and c.get("marks") != marks for c in self.table.columns):
      self.table.columns = [dict(c, marks=marks) if c["name"] == "mark" else c for c in self.table.columns]

  def select_all_pressed(self):
    """All files listed marked; all of them marked already: none (the terminal's A)"""
    if self.result:
      everything = set(self.visible())
      self.selected = set() if self.selected == everything else everything
      self.show()

  async def touch_pressed(self, which):
    """A Touch button: the terminal's question, then the tab's touch (the app says to every view when it is done)"""
    from .job_actions import tell
    from .scriptview import confirm
    from .tabs import by
    r = self.result
    if r is None or r["error"]:
      tell(SV.SEARCH_FIRST, "warning")
      return
    if which == "touch-selected" and not self.selected:
      tell(SV.tip(SV.SELECT_FIRST, web=True), "warning")
      return
    shown = self.visible()
    paths = SV.touch_targets(which, r, shown, self.selected)
    exclude = (self.exclude_field.value or "").strip() if self.exclude() else ""
    title, message, button = SV.touch_question(which, r, paths, exclude)
    if not await confirm(title, message, button, "warning") or self.gone():
      return
    if self.result is not r: # (another view searched again meanwhile: what was asked is not what is there)
      tell(SV.CHANGED, "warning")
      return
    try:
      why = await self.core.scratch_touch(self.uid, which, paths, exclude if which == "touch-all" else "", by(self.view), self.client.id,
                                          directory=r["directory"])
    except RuntimeError:
      return
    if why and not self.gone():
      tell(why, "warning")

  # ---- its end
  def leave(self):
    """It shows the search no more: the app is told (the last view gone, the search stops)"""
    from nicegui import background_tasks
    if self.left:
      return
    self.left = True
    self.forget()
    self.unsubscribe()
    async def unview():
      try:
        await self.core.scratch_unview(self.viewer)
      except RuntimeError: # (slurp is ending)
        pass
    background_tasks.create(unview(), name="old files in scratch ended")

  def ended(self):
    """Its subtab closed, its tab closed, the page gone: it leaves the search; its question closes unanswered"""
    from nicegui import ui
    for dialog in [e for e in self.outer.descendants() if isinstance(e, ui.dialog)]:
      if not dialog.is_deleted and dialog.value:
        dialog.submit(False)
    self.leave()
