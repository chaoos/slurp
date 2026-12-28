"""The categories window of a tab in a browser (the TUI's CategoriesScreen, ui/screens/categories.py; slurp/
categoryview.py says what it shows): the categories as a tree with their counts, and of the one chosen its numbers, its
notes, its jobs (asked of Slurm: core.category_jobs, only while shown), New, Rename, Delete, Reload, In the job list,
Categorize…, Take job out, Notes…, Rules… (web/category_rules.py), Hide. A subtab of the browser's per category, as
the terminal (decision L2.6 of M5): "categories" (all of them: the menu's Categories), "category <path>" (a job's
category link in web/jobview.py).

The categories are the tab's, shared by every view: the window draws them from one read of the app's
(core.category_facts), again at each change of the tab's jobs (the topic "jobs": another view changed them, the job
list loaded) and after each change of its own; a change goes through the app on the categories as they are then
(core.change_categories), and one of a category another view took away meanwhile is not made, said so. What Slurm
said of a category's jobs (known, asked), the category chosen, the row chosen and the marks are this browser's."""

import time
from types import SimpleNamespace

from . import pull, theme
from .. import categoryview as CV
from .joblist import parts, state_part
from .help import help_button, help_corner
from .busy import busy_click
from .away import away
from .view import PathLabel

# where the TUI's texts name its keys or have none, the web's (drafts, for Roman's OK)
GONE = "the category {} was deleted or moved meanwhile (elsewhere)"
NOTE_NONE = "no jobs here"
ARRAY_WORDS = "array {} ({} tasks)"

TREE_ALL, TREE_NONE = "/", "@none" # (the tree's ids of all categories and of "not categorized"; a category's: / + its path)
# a cell of the jobs' table; the row chosen is marked (the columns carry its key: a click sends the columns, not every row)
CELL = ('<q-td :props="props" :class="props.row.key === props.col.sel ? \'bg-blue-1\' : \'\'">'
        '<span v-for="p in props.value" :class="p.c" style="white-space: pre"><q-icon v-if="p.i" :name="p.i" class="slurp-pi"/>{{ p.t }}</span></q-td>')
TEXT_CELL = '<q-td :props="props" :class="props.row.key === props.col.sel ? \'bg-blue-1\' : \'\'">{{ props.value }}</q-td>'
# the Job cell: a link that opens the job (an array: its window)
JOB_CELL = ('<q-td :props="props" :class="props.row.key === props.col.sel ? \'bg-blue-1\' : \'\'">'
            '<a role="link" tabindex="0" class="cursor-pointer text-primary" style="text-decoration: underline" '
            ':class="props.row.array ? \'text-weight-bold\' : \'\'" '
            '@click.stop="$parent.$parent.$emit(\'open\', props.row.key)" '
            '@keydown.enter.stop="$parent.$parent.$emit(\'open\', props.row.key)">{{ props.value }}</a></q-td>')
PARTS_KEYS = ("category", "state")


def node_id(path):
  return TREE_NONE if path == CV.NONE else TREE_ALL + path

def path_of(node):
  return CV.NONE if node == TREE_NONE else (node or TREE_ALL)[1:]

def tree_of(store, loose):
  """The tree of the window (CV.tree) as ui.tree takes it: the root (all categories), the categories, "not
  categorized" at the end"""
  from .job_actions import tree_nodes
  def encoded(node):
    return {**node, "path": node_id(node["path"]), "children": [encoded(c) for c in node["children"]]}
  return tree_nodes([encoded(CV.tree(store, loose))])

def table_row(row):
  """A row of CV.job_row as the table takes it"""
  kind, state = row["state"]
  shown = {"key": row["key"], "array": row["array"], "job": row["words"], "name": row["name"], "category": parts(row["category"]),
           "state": [state_part(state)] if kind == "job" else parts(state)}
  for key in ("nodes", "elapsed", "node_h", "gpu_h", "submit", "end", "cancelled"):
    shown[key] = row[key]
  return shown


def open_categories(panel, path=""):
  """The categories window of the panel's tab (a TabPanel) in a subtab of this browser's, at the category path ("":
  all of them): one per path, as the terminal ("categories", "category <path>"), shown again if it is open"""
  from .job_actions import tell
  cluster = panel.view.core.cluster(panel.uid)
  if cluster is None:
    return
  name = f"category {path}" if path else "categories"
  if name not in panel.views and cluster.categories is None: # (as the terminal: they come with the job list)
    tell(CV.not_read(web=True), "warning", cluster.name)
    return
  panel.open_view(name, lambda box: CategoriesView(panel, box, path, name), PathLabel(name, name) if path else "Categories", icon="categories")


async def name_dialog(title, value, note, label):
  """The name (path) of a category: a new one, or a rename (the TUI's NameScreen) -> the path, normalized; None:
  cancelled. What is wrong with the name typed is said in it in red; it stays"""
  from nicegui import ui
  from ..cluster.categories import normalize
  from .job_actions import answer_of, asking, buttons
  def ok():
    try:
      path = normalize(field.value)
    except ValueError as e:
      error.text = str(e)
      return
    dialog.submit(path)
  with asking() as dialog, ui.card().classes("w-full max-w-2xl").props('data-testid="category-name"'):
    help_corner("NameScreen")
    ui.label(title).classes("text-weight-bold")
    field = ui.input(value=value, placeholder=CV.NAME_PLACEHOLDER).props(theme.AUTOFOCUS).classes("w-full")
    field.on("keydown.enter", ok)
    ui.label(note).classes("text-grey-7")
    error = ui.label("").classes("text-red-8")
    buttons(dialog, label, ok)
  return await answer_of(dialog)


class CategoriesView:
  """The window in one subtab of one browser (name: its subtab's; path: the category it shows first)"""

  def __init__(self, panel, box, path, name):
    from nicegui import ui
    from .job_actions import TREE_NODE
    from .jobview import NEW_TAB
    from .workers import PageScheduler
    self.panel, self.view, self.core, self.uid = panel, panel.view, panel.view.core, panel.uid
    self.client, self.outer, self.name = panel.view.client, box, name
    self.viewer = (self.client.id, name) # (its asks of Slurm: a newer one aborts the one before)
    self.path = path           # the category shown ("": all of them; CV.NONE: the jobs in no category)
    self.known = {}            # job id -> [Job] (an array: its tasks), as Slurm reported them
    self.asked = set()         # job ids asked of Slurm (also those it no longer knows)
    self.fetching, self.started = False, 0.0
    self.waits = False         # jobs came into the category while the page was away: asked when it is back (tick)
    self.loose = {}            # the jobs in no category, {job or array id: [jobs]}
    self.marked = set()        # the job ids marked: Categorize… and Take job out work on them
    self.chosen, self.index = None, 0 # the row chosen, and where it was (gone: the row there)
    self.facts = None          # the app's last read of the tab (core.category_facts)
    self.listed = {}           # …its job list by job id and array id (what jobs_of looks through: thousands of rows)
    self.jobs_ns = None        # …as the numbers read it (.jobs, .since)
    self.shown = False         # its subtab is shown (told by its panel: shown_changed)
    self.reads = self.asks = 0 # (the last read and the last ask: an older one's answer is not shown)
    self.notes_shown = None
    self.shown_tree = self.shown_info = self.shown_rows = self.shown_note = None
    with box:
      self.box = ui.column().classes("w-full gap-2").props('data-testid="categories-window"')
    self.scheduler = PageScheduler(self.client, self.box) # (the paths of the notes looked up)
    flat = "no-caps dense outline"
    with self.box:
      with ui.row().classes("w-full no-wrap items-start gap-4 slurp-split"): # (a phone: the tree over what it chooses)
        with ui.column().classes("gap-1").style("width: 24rem; min-width: 14rem"):
          self.tree = ui.tree([], on_select=self.tree_chosen).props('no-selection-unset dense data-testid="categories-tree"') \
            .classes("w-full").style("max-height: calc(100dvh - 260px); overflow: auto")
          self.tree.add_slot("default-header", TREE_NODE)
          with ui.row().classes("gap-1"):
            self.new = ui.button(CV.BUTTONS["new"][0], on_click=busy_click(self.new_pressed)).props(flat).tooltip(CV.tip("new", web=True))
            self.rename = ui.button(CV.BUTTONS["rename"][0], on_click=busy_click(self.rename_pressed)).props(flat).tooltip(CV.tip("rename", web=True))
            self.delete = ui.button(CV.BUTTONS["delete"][0], on_click=busy_click(self.delete_pressed), color="negative").props(flat) \
              .tooltip(CV.tip("delete", web=True))
        with ui.column().classes("col gap-2 min-w-0"):
          self.info = ui.element("div").classes("w-full").props('data-testid="categories-info"')
          with ui.card().classes("w-full q-pa-sm").props('flat bordered data-testid="categories-notes"') as self.notes_box:
            self.notes_title = ui.label("").classes("text-grey-7 text-caption")
            self.notes = ui.markdown("").classes("w-full").style("max-height: 30dvh; overflow: auto")
            self.notes.on("click", self.note_link, js_handler=NEW_TAB)
          self.notes_box.visible = False
          with ui.row().classes("items-center gap-2"):
            self.reload = ui.button(CV.BUTTONS["reload"][0], icon=theme.icon("reload"), on_click=busy_click(self.reload_pressed), color="primary") \
              .props("no-caps dense").tooltip(CV.tip("reload", web=True))
            pull.reloads(self.reload, self.reload_pressed, lambda: self.fetching)
            self.in_list = ui.button(CV.BUTTONS["list"][0], on_click=self.in_list_pressed).props(flat).tooltip(CV.tip("list", web=True))
            self.categorize = ui.button(CV.categorize_label(0), on_click=busy_click(self.categorize_pressed)).props(flat) \
              .tooltip(CV.tip("categorize", web=True))
            self.take_out = ui.button(CV.take_out_label(0), on_click=busy_click(self.take_out_pressed), color="warning").props(flat) \
              .tooltip(CV.tip("take_out", web=True))
            self.notes_edit = ui.button(CV.BUTTONS["notes"][0], on_click=busy_click(self.notes_pressed)).props(flat).tooltip(CV.tip("notes", web=True))
            self.rules = ui.button(CV.BUTTONS["rules"][0], on_click=busy_click(self.rules_pressed)).props(flat).tooltip(CV.tip("rules", web=True))
            help_button("CategoriesScreen")
          with ui.row().classes("items-center gap-2"):
            self.hide = ui.button(CV.BUTTONS["hide"][0], on_click=busy_click(self.hide_pressed)).props(flat).tooltip(CV.tip("hide", web=True))
          columns = [{"name": key, "label": label, "field": key, "align": "left", "sel": None} for key, label in CV.COLUMNS]
          columns = theme.row_classes(columns, "name", "state", last=("cancelled",), labels=("nodes", "elapsed", "node_h", "gpu_h", "submit", "end"))
          self.table = ui.table(columns=columns, rows=[], row_key="key", selection="multiple", pagination={"rowsPerPage": 0},
                                on_select=lambda e: self.marks_changed()) \
            .classes("w-full slurp-rows").props('flat dense virtual-scroll hide-bottom table-style="max-height: calc(100dvh - 360px)" '
                                                'data-testid="categories-jobs"')
          theme.row_height(self.table, 84)
          theme.sortable(self.table) # (a click on a header sorts; the order slurp gives first)
          self.table.add_slot("body-cell", TEXT_CELL)
          for key in PARTS_KEYS:
            self.table.add_slot(f"body-cell-{key}", CELL)
          self.table.add_slot("body-cell-job", JOB_CELL)
          self.table.on("rowClick", lambda e: self.choose((e.args[1] or {}).get("key") if len(e.args) > 1 else None))
          self.table.on("rowDblclick", lambda e: self.open_row((e.args[1] or {}).get("key") if len(e.args) > 1 else None))
          self.table.on("open", lambda e: self.open_row(e.args))
          self.note = ui.element("div").classes("q-px-sm").props('data-testid="categories-note"')
      self.timer = ui.timer(1.0, self.tick) # ("asking Slurm … 4 s" counts; in its box: it ends with the subtab)
    self.unsubscribe = self.view.hub.subscribe(self.client, self.uid, "jobs", lambda _data=None: self.jobs_changed())
    self.later()

  # ---- the tab's categories, as the app has them now
  def gone(self):
    return self.outer.is_deleted or self.client.is_deleted

  def later(self):
    """The window drawn again from a new read of the app's, soon (in the page's context)"""
    from nicegui import background_tasks
    if not self.gone():
      background_tasks.create(self.refresh(), name="the categories window", context=self.client)

  async def read(self):
    """The app's read of the tab now (None: the tab is closed, slurp ends)"""
    try:
      return await self.core.category_facts(self.uid)
    except RuntimeError: # (slurp is ending)
      return None

  async def refresh(self):
    """Drawn again from what the app has now; the jobs of the category shown that Slurm was not asked for yet are
    asked (while shown)"""
    self.reads += 1
    n = self.reads
    facts = await self.read()
    if n != self.reads or facts is None or self.gone(): # (a newer read comes; the tab closed: its panel goes)
      return
    self.take(facts)
    self.draw()
    self.ask_missing()

  def jobs_changed(self):
    """The tab's jobs or categories changed (another view, the job list loaded, a change of this one's): drawn again
    while shown (hidden: when it is shown again)"""
    if self.shown:
      self.later()

  def shown_changed(self, shown):
    """Its subtab is shown, or hidden (another subtab, another tab, Transfers): Slurm is asked only while it is shown"""
    from nicegui import background_tasks
    self.shown = shown
    if shown:
      self.later()
      return
    if self.fetching: # (asked again when it is shown again)
      self.asks += 1
      self.fetching = False
    background_tasks.create(self.stop(), name="the categories window hidden")

  async def stop(self):
    try:
      await self.core.category_jobs_stop(self.viewer)
    except RuntimeError:
      pass

  def ended(self):
    """Its subtab closed, its tab closed, the page gone: what it asked of Slurm stops; its dialogs close unanswered"""
    from nicegui import background_tasks, ui
    self.unsubscribe()
    self.timer.cancel()
    self.asks += 1
    self.fetching = False
    for dialog in [e for e in self.outer.descendants() if isinstance(e, ui.dialog)]:
      if not dialog.is_deleted and dialog.value:
        dialog.submit(None)
    background_tasks.create(self.stop(), name="the categories window ended")

  def take(self, facts):
    """The app's read is the one drawn from"""
    from ..cluster.categories import array_of
    self.facts = facts
    self.listed = {}
    for job in facts["jobs"]:
      self.listed.setdefault(job.jid, []).append(job)
      if "_" in job.jid:
        self.listed.setdefault(array_of(job.jid), []).append(job)
    self.jobs_ns = SimpleNamespace(jobs={j.jid: j for j in facts["jobs"]}, since=facts["since"])

  @property
  def store(self):
    return self.facts["store"]

  def ids(self):
    return CV.ids_of(self.store, self.path, self.loose)

  def jobs_of(self, jid):
    """What is known of a job id of the category shown: Slurm's answer, else the job list's"""
    return CV.jobs_of(jid, self.known, self.asked, self.listed.get(jid, ()), self.loose if self.path == CV.NONE else None)

  def tab_name(self):
    return self.facts["name"] if self.facts else None

  # ---- Slurm asked for the jobs of the category shown (only while shown)
  def ask_missing(self):
    from nicegui import background_tasks
    facts = self.facts
    if not self.shown or self.fetching or facts is None or facts["offline"] or self.path == CV.NONE:
      return
    missing = [jid for jid in self.ids() if jid not in self.asked]
    self.waits = bool(missing) and away(self.client)
    if missing and not self.waits:
      self.asks += 1
      self.fetching, self.started = True, time.monotonic()
      self.show_info()
      self.show_jobs()
      background_tasks.create(self.ask(missing, self.asks), name="the jobs of a category", context=self.client)

  async def ask(self, ids, n):
    """sacct -j of the ids in chunks, by the app in a worker bound to the tab's connection"""
    from .job_actions import tell
    try:
      answer = await self.core.category_jobs(self.uid, ids, self.viewer)
    except RuntimeError:
      answer = None
    if n != self.asks or self.gone(): # (a newer ask, Reload, hidden: aborted)
      return
    self.fetching = False
    if answer is None: # (the tab closed: its panel goes)
      return
    if answer.get("offline"): # (the cluster cannot be reached meanwhile: nothing asked, shown so until the next read)
      self.facts = dict(self.facts, offline=True)
    elif answer["found"] is None:
      for message, severity, title, timeout in answer.get("notices") or ():
        tell(message, severity, title or self.tab_name(), timeout)
      if answer.get("notices"): # (it failed: as the terminal, not asked again; aborted: asked again when shown)
        self.asked.update(ids)
    else:
      self.asked.update(ids)
      self.known.update(answer["found"])
    self.draw()
    self.ask_missing()

  def tick(self):
    if self.waits and not away(self.client):
      self.ask_missing()
    if self.fetching and self.shown and self.facts is not None:
      self.show_info()

  # ---- what it shows
  def draw(self):
    if self.facts is None or self.gone():
      return
    store = self.store
    self.loose = self.facts["loose"]
    self.path = CV.shown_path(store, self.path) # (a category that went: the one it was in, else all)
    tree = tree_of(store, self.loose)
    if tree != self.shown_tree:
      self.shown_tree = tree
      self.tree.props["nodes"] = tree
      self.tree.expand()
    self.tree.select(node_id(self.path))
    self.show_notes()
    self.show_info()
    self.show_jobs()
    self.show_buttons()

  def tree_chosen(self, e):
    """A click on a category of the tree (on "not categorized", on all of them): it is shown"""
    if self.facts is None:
      return
    if e.value is None: # (its node clicked again: it stays chosen)
      self.tree.select(node_id(self.path))
      return
    path = path_of(e.value)
    if path != self.path:
      self.path = path
      self.chosen, self.index = None, 0
      self.draw()
      self.ask_missing()

  def show_info(self):
    from .job_actions import show_parts
    info = CV.info_parts(self.store, self.path, self.ids(), self.jobs_of, self.jobs_ns, self.fetching, self.started, self.facts["offline"],
                         self.asked, web=True)
    if info != self.shown_info:
      self.shown_info = info
      show_parts(self.info, info)

  def show_notes(self):
    """The notes of the category chosen, with their links (none: no box); the paths in them looked up on the cluster"""
    from ..cluster import remote
    from ..cluster.paths import resolve_path
    from ..notes import candidates, linked
    from .files import connection
    path, store = self.path, self.store
    text = store.notes_of(path) if path and path != CV.NONE else ""
    self.notes_box.visible = bool(text)
    self.notes_title.text = CV.notes_title(path, text)
    if text == self.notes_shown:
      return
    self.notes_shown = text
    self.notes.content = linked(text) if text else ""
    words = candidates(text) if text else []
    if not words or self.facts["offline"]:
      return
    bases = self.note_bases()
    def work():
      return {w: p for w in words if (p := resolve_path(w, bases, None))}
    def looked_up(found):
      if found and self.notes_shown == text:
        self.notes.content = linked(text, found)
    remote.in_background(self.scheduler, work, looked_up, group="notes-paths", name="looking up the paths of the notes",
                         connection=connection(self.panel))

  def note_bases(self):
    """Relative paths in the notes: from the home directory"""
    from ..files import home_of
    cluster = self.core.cluster(self.uid)
    home = home_of(cluster) if cluster is not None else ""
    return [home] if home else []

  def note_link(self, e):
    """A click on a link of the notes that is not a web address (those open in a new browser tab): the path (as
    written, looked up again) in slurp"""
    import re
    from .pager import open_resolved
    href = (e.args if isinstance(e.args, str) else "").strip().strip("<>")
    if href and not re.match(r"\w+:", href):
      open_resolved(self.panel, href, ["Jobs", "Categories"], self.note_bases(), None, quiet=False)

  def show_jobs(self):
    """The jobs of the category shown, in the store's order (thousands: the table draws those in sight)"""
    store, offline = self.store, self.facts["offline"]
    ids = self.ids()
    rows = [table_row(CV.job_row(jid, store, self.path, self.jobs_of(jid), self.asked, offline)) for jid in ids]
    self.marked &= set(ids) # (marks of jobs no longer shown: gone)
    if rows != self.shown_rows:
      self.table.rows = self.shown_rows = rows
      self.table.selected = [r for r in rows if r["key"] in self.marked]
    self.follow()
    self.show_marked()

  def follow(self):
    """The row chosen stays by its key; gone: the row in its place; at first: the first"""
    keys = [r["key"] for r in self.table.rows]
    if self.chosen not in keys:
      self.chosen = keys[min(self.index, len(keys) - 1)] if keys else None
    self.index = keys.index(self.chosen) if self.chosen in keys else 0
    if any(c.get("sel") != self.chosen for c in self.table.columns):
      self.table.columns = [dict(c, sel=self.chosen) for c in self.table.columns]
    self.show_note()

  def show_note(self):
    """Under the table: the job chosen"""
    from .job_actions import show_parts
    row = next((r for r in self.table.rows if r["key"] == self.chosen), None)
    if row is None:
      note = [(NOTE_NONE, "dim")]
    else:
      words = ARRAY_WORDS.format(row["key"], len(self.jobs_of(row["key"]))) if row["array"] else f"job {row['key']}"
      note = [(words, "bold")] + ([(f" · {row['name']}", "")] if row["name"] else [])
    if note != self.shown_note:
      self.shown_note = note
      show_parts(self.note, note)

  def show_marked(self):
    """The buttons say what they work on: the marked jobs, or the one chosen"""
    n = len(self.marked)
    for button, text in ((self.categorize, CV.categorize_label(n)), (self.take_out, CV.take_out_label(n))):
      if button.text != text:
        button.text = text

  def show_buttons(self):
    path = self.path
    category = bool(path) and path != CV.NONE
    self.notes_edit.enabled = category
    self.take_out.enabled = path != CV.NONE # (in no category: nothing to take out)
    label, enabled, hidden = CV.hide_button(self.store, path)
    self.hide.text = label
    self.hide.enabled = enabled
    self.hide.props(f"color={'warning' if hidden else 'primary'}")

  # ---- the rows
  def choose(self, key):
    """A click on a row: it is the one chosen (the bar acts on it when none is marked)"""
    if key is not None and any(r["key"] == key for r in self.table.rows):
      self.chosen = key
      self.follow()

  def marks_changed(self):
    shown = {r["key"] for r in self.table.rows}
    self.marked = {r["key"] for r in self.table.selected} & shown
    self.show_marked()

  def targets(self):
    """The jobs Categorize… and Take job out work on: the marked ones (in the order shown), else the one chosen"""
    if self.marked:
      return [r["key"] for r in self.table.rows if r["key"] in self.marked]
    return [self.chosen] if self.chosen is not None else []

  def open_row(self, key):
    """A job's id, or a double click on its row: its view (an array: the array's), in a subtab of its own"""
    from .jobview import open_asked_job
    if not key or self.facts is None:
      return
    self.choose(key)
    jobs = self.jobs_of(key)
    if not jobs:
      return
    if CV.whole_array(key, jobs):
      self.panel.open_array(key) # (web/arrayview.py asks Slurm for the array by its id: also an old one)
      return
    cluster = self.core.cluster(self.uid)
    jid = jobs[0].jid
    if cluster is not None and jid in cluster.jobs:
      self.panel.open_job(jid)
    else: # (an old one, not in the job list: Slurm is asked for it)
      open_asked_job(self.panel, jid)

  # ---- changes (through the app, on the categories as they are then)
  async def change(self, op, what):
    """A change of the tab's categories (categories.OPS) -> (whether it was made, its result); what it says, here"""
    from .job_actions import tell
    try:
      answer = await self.core.change_categories(self.uid, op, what)
    except RuntimeError:
      return False, None
    if not self.client.is_deleted:
      for message, severity, title, timeout in answer["notices"]:
        tell(message, severity, title or self.tab_name(), timeout)
    return answer["done"], answer.get("result")

  async def changed(self, select=None):
    """After a change: the category select chosen (None: the one shown stays), drawn from the app's categories now"""
    if select is not None:
      self.path = select
      self.chosen, self.index = None, 0
    await self.refresh()

  async def still_there(self, path):
    """The category is there in the categories as they are now (another view may have taken it away meanwhile: said
    so, the window follows) -> the app's read, None: it is not"""
    from .job_actions import tell
    facts = await self.read()
    if facts is None or self.gone():
      return None
    if path not in facts["store"].paths:
      tell(GONE.format(path), "warning", facts["name"])
      self.take(facts)
      self.draw()
      return None
    return facts

  def select_first(self):
    from .job_actions import tell
    tell(CV.SELECT_FIRST, "warning")

  def ready(self):
    """The app's categories were read (a button pressed before: nothing)"""
    return self.facts is not None and not self.gone()

  async def new_pressed(self):
    base = "" if self.path == CV.NONE else self.path
    path = await name_dialog(*CV.new_name(base))
    if path and not self.gone():
      done, result = await self.change(["add", path], "making a category")
      if done and not self.gone():
        await self.changed(result or path)

  async def rename_pressed(self):
    old = self.path
    if not old or old == CV.NONE:
      self.select_first()
      return
    new = await name_dialog(*CV.rename_name(old))
    if not new or new == old or self.gone() or await self.still_there(old) is None:
      return
    done, result = await self.change(["rename", old, new], "renaming a category")
    if done and not self.gone():
      await self.changed(result or new)

  async def delete_pressed(self):
    from .scriptview import confirm
    path = self.path
    if not path or path == CV.NONE:
      self.select_first()
      return
    facts = await self.still_there(path)
    if facts is None or not await confirm(*CV.delete_question(facts["store"], path)) or self.gone():
      return
    if await self.still_there(path) is None:
      return
    done, result = await self.change(["delete", path], "deleting a category")
    if done and not self.gone():
      await self.changed(result or "")

  async def hide_pressed(self):
    from .job_actions import tell
    if not self.ready():
      return
    op = CV.hide_op(self.store, self.path)
    if op is None:
      if self.path in ("", CV.NONE):
        self.select_first()
      return
    _, path, hide, _there = op
    if await self.still_there(path) is None:
      return
    done, result = await self.change(op, "hiding a category" if hide else "showing a category")
    if not done or self.gone():
      return
    await self.changed(result)
    if self.facts is not None:
      tell(CV.hidden_text(self.store, path, hide, self.facts["jobs"]), caption=self.tab_name())

  async def notes_pressed(self):
    from .job_actions import notes_dialog
    path = self.path
    if not self.ready():
      return
    if not path or path == CV.NONE:
      self.select_first()
      return
    text = await notes_dialog(None, self.store.notes_of(path), what=path, shown="in the categories view")
    if text is None or self.gone():
      return
    facts = await self.still_there(path)
    if facts is None or text.strip() == facts["store"].notes_of(path): # (unchanged: nothing written)
      return
    done, result = await self.change(["note", path, text, True], "writing notes")
    if done and not self.gone():
      await self.changed(result)

  async def categorize_pressed(self):
    """The marked jobs, else the one chosen (an array: the whole array), in a category (web/job_actions.py's
    Categorize…: its dialog, the change, what it says)"""
    from .job_actions import categorize_jobs, clear_marks
    jids = self.targets()
    if not jids:
      return
    arrays = {jid for jid in jids if CV.whole_array(jid, self.jobs_of(jid))}
    cluster = self.core.cluster(self.uid)
    if cluster is None:
      return
    def after():
      self.marked = set()
      self.table.selected = []
      clear_marks(self.panel.jobs) # (the job list's marks too, as the terminal's)
      self.later()
    await categorize_jobs(self.core, self.uid, cluster, jids, arrays, after)

  async def take_out_pressed(self):
    """The marked jobs, else the one chosen, out of their category"""
    jids = self.targets()
    if not jids or self.path == CV.NONE:
      return
    done, _ = await self.change(["unassign", jids], "taking jobs out")
    if done and not self.gone():
      self.marked = set()
      self.table.selected = []
      await self.changed()

  async def rules_pressed(self):
    """The rules of the categories (a new one: into the category chosen), web/category_rules.py's; then drawn again"""
    from . import category_rules
    await category_rules.open_rules(self.view, self.uid, "" if self.path == CV.NONE else self.path)
    if not self.gone():
      await self.changed()

  def in_list_pressed(self):
    """The job list, filtered to the category shown (the jobs it lists: queued, and those that finished since …)"""
    if not self.path:
      self.select_first()
      return
    self.panel.show_jobs(CV.list_filter(self.path))

  async def reload_pressed(self):
    """The categories from the cluster's file again (another slurp may have changed them), and the jobs from Slurm"""
    from .job_actions import tell
    try:
      answer = await self.core.categories_reload(self.uid)
    except RuntimeError:
      return
    if self.gone():
      return
    if answer.get("offline"):
      tell(answer["offline"], "warning", self.tab_name())
      await self.refresh()
      return
    for message, severity, title, timeout in answer["notices"]:
      tell(message, severity, title or self.tab_name(), timeout)
    if answer["done"]:
      if self.fetching: # (what is asked now: asked again)
        self.asks += 1
        self.fetching = False
      self.known, self.asked = {}, set()
      await self.refresh()
