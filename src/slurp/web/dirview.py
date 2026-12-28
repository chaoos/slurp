"""A directory in a browser (a subtab of the tab's panel): the TUI's directory window (ui/screens/files.py DirScreen;
slurp/files.py says what it shows): the path to edit, the tab's places, Shell here, the status line, the listing with
permissions, owners, what you cannot do and ACLs (sorted by a click on a header, directories first), hidden files,
follow, Reload, the search of names (here, or also in the subdirectories, in the background), Download of a file. A
click on a directory enters it here (Back returns), one on a file opens it in its view (a subtab of its own). Listed
and searched with the tab's connection (never remote.CURRENT, the TUI's tab), on threads, the results on this page
(web/workers.py). Also Open a directory… (the TUI's d) of the tab's panel: the places, or a path."""

import os
import time

from . import pull, theme, viewbox
from .. import files
from ..cluster import listing as lister, remote
from ..resources.icons import file_kind
from .away import away
from .files import connection, label_of, reachable, ready
from .joblist import HEADER_CELL, PARTS_CELL, STYLE_CLASS
from .help import help_button, help_corner
from .toast import toast
from .view import name_tab
from .busy import busy_click

FOLLOW_EVERY = 2.0 # seconds between listings while following (the TUI's)
SEARCH_PAUSE = 0.5 # seconds of no typing before a search in the subdirectories starts (the TUI's)
STYLES = {**STYLE_CLASS, "cyan": "text-cyan-8", "bold blue dim": "text-blue-4 text-weight-bold",
          "bold blue": "text-blue-8 text-weight-bold"}
DOWNLOAD_CELL = ('<q-td :props="props"><template v-if="props.row.file">'
                 '<q-btn class="slurp-wide" flat dense no-caps size="sm" label="Download" @click.stop="$parent.$parent.$emit(\'download\', props.row.key)"/>'
                 '<q-btn class="slurp-narrow" flat dense icon="sym_o_download" aria-label="Download" @click.stop="$parent.$parent.$emit(\'download\', props.row.key)"/>'
                 '</template></q-td>')

# where the TUI's texts name its keys, the web names its controls or says nothing (drafts, for Roman's OK)
SEARCH_HINT = "search names: a part of them, or *.out, run_? …"   # (the TUI's: … (Esc: all again))
SHELL_TIP = "a shell in this directory, in a subtab"               # (the TUI's: … (s))
RECURSIVE_TIP = "search the subdirectories too, in the background" # (the TUI's: … (Ctrl+R))


def symbol(entry):
  """The icon of its kind (a file of no kind of its own: a file's)"""
  return theme.icon(file_kind(os.path.basename(entry["name"]), entry["dir"])) or theme.icon("file")


def parts(*pairs):
  return [{"t": t, "c": STYLES.get(s, "")} for t, s in pairs if t]


def row_of(entry):
  """An entry as a row of the table (styled parts per cell, as the TUI's add_entry)"""
  marks = files.access_marks(entry)
  you = []
  for i, (t, s) in enumerate(marks):
    you += parts((" " if i else "", ""), (t, s))
  return {"key": entry["name"], "name": [dict(parts((files.entry_name(entry), files.entry_style(entry)))[0], i=symbol(entry))],
          "size": parts((files.size_text(entry), "")), "mtime": parts((files.mtime_text(entry), "")),
          "mode": parts((lister.mode_text(entry), "bold" if entry["acl"] else "")),
          "owner": parts((f"{entry['owner']}:{entry['group']}", "")), "you": you,
          "acl": parts((lister.short_acl(entry["acl"]), "cyan")), "file": not entry["dir"]}

UP_ROW = {"key": "..", "name": [dict(parts(("../", "bold"))[0], i=theme.icon("folder"))], "size": [], "mtime": [], "mode": [], "owner": [], "you": [],
          "acl": [], "file": False}


def with_places(panel, scheduler, then):
  """then(places) with the places of the panel's tab: [(label, path)] of its home, $SCRATCH, $PROJECT, $STORE and $WORK
  (those set on the cluster), looked up in the background the first time, then kept with the tab (the TUI's
  with_places: the TUI's too)"""
  cluster = panel.view.core.cluster(panel.uid)
  home = files.home_of(cluster) if cluster is not None else ""
  if cluster is None or cluster.places is not None or not home:
    then((cluster.places if cluster is not None else None) or ([("Home", home)] if home else []))
    return
  if cluster.destination and cluster.connection is None:
    then([("Home", home)])
    return
  def found(places):
    if places:
      cluster.places = places
    then(cluster.places or [("Home", home)])
  remote.in_background(scheduler, lambda: files.find_places(home), found, group="places", name="looking up the directories",
                       connection=connection(panel))


class DirView:
  """A directory's view in one browser (here: what its path, places and directory clicks go to; Back: where it was)"""

  def __init__(self, panel, box, path, crumbs=(), bases=(), env=None, search="", **how):
    from nicegui import ui
    from .workers import PageScheduler
    self.panel, self.core, self.uid, self.outer = panel, panel.view.core, panel.uid, box
    self.path = os.path.normpath(path)
    self.crumbs, self.bases, self.env = list(crumbs), list(bases), env # (passed on to the files opened from here)
    self.history = [] # where Back goes: the states of the directories before
    self.entries, self.this = [], None
    self.results = None   # the search's matches in the subdirectories (None: no such search; the listing is shown)
    self.searching = None # (directories looked at, still to look at) while a search runs
    self.search_gen = 0   # (results of an older search are dropped)
    self.search_text = ""
    self.typed_at = None  # (the search field changed: a search in the subdirectories starts once the typing pauses)
    self.scanning = False
    self.listed_at = 0.0
    self.show_hidden, self.following = True, False
    self.sort = ("name", False)
    self.places = []
    with box:
      self.box = ui.column().classes(f"w-full gap-1 {viewbox.FILL}")
    self.scheduler = PageScheduler(panel.view.client, self.box)
    with self.box:
      with ui.row().classes("items-center w-full no-wrap gap-2 slurp-path-bar"):
        self.back_button = ui.button("← Back", on_click=self.back).props("no-caps dense flat") \
          .tooltip("the directory before, as you left it")
        self.path_field = ui.input(value=self.path).props("dense").classes("col-grow slurp-path") \
          .tooltip("The directory: edit and Enter to go there (~ is your home)")
        self.path_field.on("keydown.enter", self.path_submitted)
        self.places_box = ui.row().classes("items-center gap-1 no-wrap slurp-places")
        ui.button("Shell here", icon=theme.icon("shell"), on_click=busy_click(self.shell_here)).props("no-caps dense flat").tooltip(SHELL_TIP)
        help_button("DirScreen")
      with ui.row().classes("items-center w-full gap-3 slurp-bar"): # (two groups: each a line on a phone)
        with ui.element("div").classes("slurp-group"):
          pull.reloads(ui.button("Reload", icon=theme.icon("reload"), on_click=busy_click(self.reload)).props("no-caps dense"), self.reload, lambda: self.scanning)
          self.follow_box = ui.checkbox("Follow", on_change=self.follow_changed).props("dense") \
            .tooltip("list it again every 2 s, while it is shown")
          self.hidden_box = ui.checkbox("Hidden files", value=True, on_change=self.hidden_changed).props("dense")
        with ui.element("div").classes("slurp-group"):
          self.search = ui.input(placeholder=SEARCH_HINT, value=search, on_change=self.search_changed) \
            .props("dense clearable").classes("w-80")
          self.search.on("keydown.enter", self.search_submitted)
          self.recursive = ui.checkbox("Subdirectories", on_change=self.recursive_changed).props("dense").tooltip(RECURSIVE_TIP)
          self.stop_button = ui.button("Stop", on_click=self.stop_pressed).props("no-caps dense flat") \
            .tooltip("stop the search (what it found stays)")
      self.status = ui.row().classes("gap-0 items-baseline").props('data-testid="dir-status"')
      self.table = ui.table(columns=self.columns(), rows=[], row_key="key", pagination={"rowsPerPage": 0}) \
        .classes(f"w-full slurp-listing {viewbox.GROW}").props('flat dense virtual-scroll hide-bottom table-style="max-height: calc(100dvh - 290px)"')
      theme.row_height(self.table, 40)
      ui.timer(0.25, self.tick) # (in its box: it ends with the subtab)
    for key in ("name", "size", "mtime", "mode", "owner", "you", "acl"):
      self.table.add_slot(f"body-cell-{key}", PARTS_CELL)
    self.table.add_slot("body-cell-download", DOWNLOAD_CELL)
    self.table.add_slot("header-cell", HEADER_CELL)
    self.table.on("sort", lambda e: self.sort_by(e.args))
    self.table.on("rowClick", lambda e: self.open(e.args[1]["key"]) if len(e.args) > 1 and e.args[1] else None, [[], ["key"], None])
    self.table.on("download", lambda e: self.download(e.args))
    self.show_buttons()
    self.show_status_text("listing …")
    self.reload()
    with_places(panel, self.scheduler, self.show_places)

  def columns(self):
    return [*({"name": key, "label": label, "field": key, "align": "left", "classes": "slurp-listing-name" if key == "name" else ""} for key, label in files.DIR_COLUMNS),
            {"name": "download", "label": "", "field": "key", "align": "left", "classes": "slurp-listing-end"}]

  def cluster(self):
    return self.core.cluster(self.uid)

  def alive(self):
    return not self.box.is_deleted

  def shown_now(self):
    return self.alive() and self.outer.visible and self.panel.box.visible

  def notify(self, message, kind=None):
    cluster = self.cluster()
    toast(message, type=kind, caption=cluster.name if cluster is not None else None, multi_line=len(message) > 80)

  # ---- listing
  def reload(self):
    """List the directory in the background (also every 2 s while following, one listing at a time)"""
    if self.scanning or not reachable(self.panel):
      return
    self.list_now()

  def list_now(self):
    self.scanning, self.listed_at = True, time.monotonic()
    path = self.path
    def scan():
      try:
        return lister.listing(path, files.DIR_LIMIT)
      except OSError as e:
        message = f"cannot list {path}: {e}" # (e is gone after the except block)
        self.scheduler.call_soon(lambda: self.notify(message, "negative"))
        return None, []
    def listed(result):
      self.scanning = False
      if result is not None and path == self.path:
        self.this, self.entries = result
        self.populate()
    remote.in_background(self.scheduler, scan, listed, group="scan", name=f"listing {path}", connection=connection(self.panel))

  def tick(self):
    """Each quarter second: a search in the subdirectories once the typing paused; while following and shown, a listing
    every 2 s"""
    if not self.alive():
      return
    if self.typed_at is not None and time.monotonic() - self.typed_at >= SEARCH_PAUSE:
      self.start_search()
    if (self.following and not self.scanning and ready(self.panel) and self.shown_now() and not away(self.box.client)
        and time.monotonic() - self.listed_at >= FOLLOW_EVERY):
      self.list_now()

  def shown(self):
    """The entries shown: the search's matches in the subdirectories, or the listing (filtered by the search)"""
    if self.results is not None:
      return files.shown_results(self.results, self.show_hidden)
    return files.shown_entries(self.entries, self.show_hidden, self.search.value or "")

  def put_rows(self, rows):
    """The table's rows, sent to the browser only when they changed (a listing while following: mostly the same); the
    rows of the directory before, dimmed while this one is listed, as they are now"""
    self.table.classes(remove="slurp-busy")
    if rows != getattr(self, "shown_rows", None):
      self.table.rows = self.shown_rows = rows

  def populate(self):
    shown = files.sorted_entries(self.shown(), *self.sort) # (directories first)
    rows = ([UP_ROW] if self.path != "/" and self.results is None else []) + [row_of(e) for e in shown]
    self.put_rows(rows)
    self.show_status(len(shown))

  def show_status(self, count=None):
    if count is None:
      count = len(self.shown())
    text = (self.search.value or "").strip()
    if self.results is not None:
      self.show_parts(files.search_status(count, text, self.searching, self.results, stop_hint=""))
    else:
      self.show_parts(files.dir_status(count, self.entries, self.this, text, self.following, follow_hint=""))
    self.stop_button.visible = self.searching is not None
    self.table.props(remove="loading") # (listed: the table's bar goes)

  def show_parts(self, pairs):
    from nicegui import ui
    self.status.clear()
    with self.status:
      for t, s in pairs:
        ui.label(t).classes(STYLES.get(s, "")).style("white-space: pre")

  def show_status_text(self, text):
    self.show_parts([(text, "")])
    if text == "listing …": # (the table's bar while it lists; its rows stay until the new ones are there)
      self.table.props("loading")

  def sort_by(self, column):
    if column not in dict(files.DIR_COLUMNS):
      return
    self.sort = files.next_sort(column, *self.sort)
    self.populate()

  # ---- going places (here: Back returns)
  def show_buttons(self):
    self.back_button.visible = bool(self.history)
    self.path_field.value = self.path

  def state(self):
    return {"path": self.path, "sort": self.sort, "hidden": self.show_hidden, "follow": self.following,
            "search": self.search.value or "", "recursive": self.recursive.value}

  def enter(self, path, state=None):
    """Show another directory here (state: as it was left, Back): a new one starts with the TUI's defaults"""
    self.stop_search()
    state = state or {"path": path, "sort": ("name", False), "hidden": True, "follow": False, "search": "", "recursive": False}
    self.path, self.sort = os.path.normpath(state["path"]), state["sort"]
    self.entries, self.this, self.results, self.typed_at = [], None, None, None
    self.show_hidden, self.following = state["hidden"], state["follow"]
    self.quiet = True # (the controls set here start nothing)
    try:
      self.hidden_box.value, self.follow_box.value = state["hidden"], state["follow"]
      self.search.value, self.recursive.value = state["search"], state["recursive"]
    finally:
      self.quiet = False
    self.show_buttons()
    for tab, _, view in self.panel.views.values(): # (its subtab's label: the directory shown now, as the TUI's)
      if view is self:
        name_tab(tab, label_of(self.path, "dir"))
    self.table.classes("slurp-busy") # (the rows before stay, dimmed, until this one's are there: no empty table between)
    self.show_status_text("listing …")
    self.list_now()
    if state["recursive"] and state["search"].strip():
      self.start_search()

  quiet = False

  def go(self, path):
    """To a directory (a click on one, its path typed, a place): here, after the one shown (Back returns to it)"""
    if not reachable(self.panel):
      return
    self.history.append(self.state())
    self.enter(path)

  def back(self):
    if self.history:
      self.enter(None, self.history.pop())

  def go_path(self, path):
    """A path typed or a place: a directory goes here, anything else opens in its view (a subtab of its own)"""
    if not reachable(self.panel):
      return
    self.table.props("loading") # (until it is known what it is)
    def found(isdir):
      if not self.table.is_deleted:
        self.table.props(remove="loading") # (a directory: entered, listing it sets it again)
      if isdir:
        self.go(path)
      elif isdir is not None:
        self.open_file(path)
    remote.in_background(self.scheduler, lambda: remote.fs_isdir(path), found, group="go", name=f"opening {path}",
                         connection=connection(self.panel))

  def open(self, name):
    """A click on an entry: a directory (or ..) entered here, a file opened in its view"""
    if name == "..":
      self.go(os.path.dirname(self.path) or "/")
      return
    entry = next((e for e in (self.results if self.results is not None else self.entries) if e["name"] == name), None)
    path = os.path.normpath(os.path.join(self.path, name))
    if entry is not None and entry["dir"]:
      self.go(path)
    else:
      self.open_file(path)

  def open_file(self, path):
    self.panel.open_path(path, crumbs=[*self.crumbs, self.path.rstrip("/") + "/"], bases=self.bases, env=self.env)

  def path_submitted(self):
    cluster = self.cluster()
    home = files.home_of(cluster) if cluster is not None else ""
    path = files.expand_path(self.path_field.value or "", home or "/")
    self.path_field.value = self.path
    if path != self.path:
      self.go_path(path)

  def show_places(self, places):
    """The places of the tab as buttons next to the path (home, scratch, project, …)"""
    from nicegui import ui
    if not self.alive():
      return
    self.places = places
    self.places_box.clear()
    with self.places_box:
      for label, path in places:
        ui.button(label, on_click=busy_click(lambda p=path: self.go_path(p))).props("no-caps dense outline").tooltip(path)

  def shell_here(self):
    """A shell of this browser's in this directory, in a subtab: the login shell of the tab's cluster (or this
    machine's), started there"""
    from nicegui import background_tasks
    from .shells import open_in
    cluster = self.cluster()
    if cluster is None:
      return
    name = os.path.basename(self.path.rstrip("/")) or self.path
    where = cluster.name if cluster.destination else "the machine slurp runs on" # (in a browser "this machine" is the browser's)
    background_tasks.create(open_in(self.panel, files.shell_in(self.path), f"shell in {name} on {where}"), name="shell here",
                            context=self.panel.view.client)

  def download(self, name):
    from .files import download
    entry = next((e for e in (self.results if self.results is not None else self.entries) if e["name"] == name), None)
    if entry is not None and not entry["dir"]:
      download(self.panel, os.path.normpath(os.path.join(self.path, name)))

  # ---- the controls
  def follow_changed(self, e):
    if self.quiet:
      return
    self.following = bool(e.value)
    self.show_status()

  def hidden_changed(self, e):
    if self.quiet:
      return
    self.show_hidden = bool(e.value)
    self.populate()

  def search_changed(self, e):
    if self.quiet:
      return
    if not self.recursive.value: # (this directory: filtered as you type)
      self.populate()
    else: # (the subdirectories: searched when the typing pauses)
      self.typed_at = time.monotonic()

  def search_submitted(self):
    if self.recursive.value and (self.results is None or self.search_text != (self.search.value or "").strip()):
      self.start_search()

  def recursive_changed(self, e):
    if self.quiet:
      return
    if e.value:
      self.start_search()
    else:
      self.stop_search()
      self.results = None
      self.populate()

  def stop_pressed(self):
    self.stop_search()
    self.show_status()

  # ---- the search in the subdirectories
  def start_search(self):
    """Search the subdirectories for the names in the search field, in the background: the matches come in batches
    (each a round trip on a cluster), the table and the status follow; a new search, Stop or leaving stops it"""
    self.typed_at = None
    self.stop_search()
    text = (self.search.value or "").strip()
    self.search_text = text
    if not text or not self.recursive.value:
      self.results = None
      self.populate()
      return
    if not reachable(self.panel):
      return
    self.results, self.searching = [], (0, 1)
    self.populate()
    gen, root, scheduler = self.search_gen, self.path, self.scheduler
    def found(matches, done, left):
      scheduler.call_soon(lambda: self.search_found(gen, matches, done, left))
    def body():
      lister.search(root, text, found, files.SEARCH_LIMIT)
      scheduler.call_soon(lambda: self.search_done(gen))
    remote.start_worker(scheduler, body, "search", exclusive=True, connection=connection(self.panel), name=f"searching {root}")

  def search_found(self, gen, matches, done, left):
    if gen != self.search_gen or self.results is None or not self.alive():
      return
    for e in matches:
      e["name"] = os.path.relpath(e["name"], self.path)
      self.results.append(e)
    self.searching = (done, left)
    shown = files.shown_results(self.results, self.show_hidden) # (in the order they came; sorted when the search is done)
    self.put_rows([row_of(e) for e in shown])
    self.show_status(len(shown))

  def search_done(self, gen):
    if gen != self.search_gen or not self.alive():
      return
    self.searching = None
    self.populate()

  def stop_search(self):
    """The search running stops (its results stay)"""
    self.search_gen += 1
    self.scheduler.cancel_group("search")
    self.searching = None


# ---- Open a directory… (the TUI's d, OpenDirScreen)
LOOKING = "looking up $SCRATCH, $PROJECT, … "

async def ask_directory(panel, cluster, home):
  """Which directory to open: the places of the tab (home first, the default) or a path typed in -> its path, or None"""
  from nicegui import ui
  from .job_actions import answer_of, asking
  from .workers import PageScheduler
  with asking() as dialog, ui.card().classes("w-full max-w-3xl"):
    help_corner("OpenDirScreen")
    ui.label(f"Open a directory on {cluster.name}").classes("text-weight-bold")
    places_box = ui.column().classes("w-full gap-0 slurp-dialog-body")
    path = ui.input(placeholder="or a path (~/… and relative paths are in your home)").props("dense " + theme.AUTOFOCUS).classes("w-full")
    def chosen():
      typed = (path.value or "").strip()
      dialog.submit(files.expand_path(typed, home) if typed else home)
    path.on("keydown.enter", chosen)
    with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
      ui.button("Cancel", on_click=lambda: dialog.submit(None)).props("flat no-caps")
      ui.space() # (Cancel at the left, the actions at the right)
      ui.button("Open", on_click=chosen).props("no-caps")
  def show(places, looking=False):
    if dialog.is_deleted:
      return
    places_box.clear()
    with places_box:
      for label, where in places:
        with ui.item(on_click=lambda _, p=where: dialog.submit(p)).props("dense clickable").classes("w-full"):
          with ui.item_section():
            with ui.row().classes("gap-x-3 gap-y-0 no-wrap items-baseline slurp-wrap"):
              ui.label(label).classes("text-weight-bold").style("min-width: 6em")
              ui.label(where).classes("text-grey-7")
      if looking:
        ui.label(LOOKING).classes("text-grey-6 text-italic q-px-md")
  show([("Home", home)], looking=cluster.places is None)
  with_places(panel, PageScheduler(panel.view.client, dialog), show)
  from .tabs import closes_with_tab
  end = closes_with_tab(panel.view, panel.uid, dialog) # (its tab closed by another view: as Cancel)
  try:
    return await answer_of(dialog)
  finally:
    end()

async def open_directory(panel):
  """Open a directory… of the panel's tab (home, $SCRATCH, $PROJECT, … or a path, asked in a dialog) in a new subtab:
  each time another one"""
  from .files import label_of, scheduler
  cluster = panel.view.core.cluster(panel.uid)
  if cluster is None:
    return
  if cluster.destination and (cluster.connection is None or not cluster.connection.ready):
    toast(f"{cluster.name}: log in first", type="warning")
    return
  home = files.home_of(cluster)
  if not home:
    toast(f"{cluster.name}: the login directory is not available yet", type="warning")
    return
  path = await ask_directory(panel, cluster, home)
  if not path or panel.box.is_deleted:
    return
  def work():
    if remote.fs_isdir(path):
      return "dir"
    return "file" if remote.fs_isfile(path) else "missing"
  def checked(kind):
    if kind == "dir":
      panel.next_dir = getattr(panel, "next_dir", 0) + 1
      panel.open_view(f"dir {panel.next_dir}", lambda box: DirView(panel, box, path, crumbs=[cluster.name], bases=[home]),
                      label=label_of(path, "dir")) # (a key of its own: never an open subtab instead)
    elif kind is not None:
      toast(f"{path} is not a directory" if kind == "file" else f"{path} does not exist", type="warning")
  remote.in_background(scheduler(panel), work, checked, group="open", name=f"opening {path}", connection=connection(panel))
