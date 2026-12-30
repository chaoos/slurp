"""Categories of jobs (see cluster/categories.py): the dialog that puts the marked jobs in one, and the window that browses
them as a tree, with the numbers and the jobs of the one selected"""

import time

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Markdown, Static, TextArea, Tree
from ...resources import icons

from ... import categoryview as CV
from ...cluster import categories as cat
from ...cluster.remote import in_background
from ..widgets import ClickTable, state_text
from .base import SplitScreen
from .dialogs import ConfirmScreen
from ..notes import open_link, show_notes

def category_text(path, style=""):
  """a/b/c with the categories it is in dimmed"""
  return Text.assemble(*CV.category_parts(path, style)) if path else Text("")

def fill_tree(tree, store, counts=True):
  """The categories as the nodes of a tree (data: the path; the root: "" for all of them)"""
  from ...jobactions import category_nodes # (the tree as data: also the web UI's)
  tree.clear()
  tree.root.data = ""
  def add(node, children):
    for child in children:
      sub = node.add(Text.assemble(*child["parts"]), data=child["path"], expand=True)
      add(sub, child["children"])
  add(tree.root, category_nodes(store, counts))
  tree.root.expand()

def find_node(tree, path):
  stack = [tree.root]
  while stack:
    node = stack.pop()
    if node.data == path:
      return node
    stack.extend(node.children)
  return None

def change_categories(app, cluster, op, done, what="changing the categories"):
  """A change ([name, args...], see categories.OPS) on the file of the tab's cluster (in a worker), then
  done(store, result) on the UI thread. The cluster cannot be reached: done here (the categories kept with the job
  list) and remembered, the next load writes it to the cluster."""
  import threading
  from ...cluster import jobcache
  if app.offline(cluster) and cluster.categories is None: # (no connection: the commands would run on this machine)
    app.notify("the cluster cannot be reached, and no categories of it are kept on the machine slurp runs on yet", severity="error")
    return
  if app.offline(cluster):
    store = cat.Store(cluster.categories.cluster, cluster.categories.to_data())
    try:
      result = cat.apply_op(store, op)
    except ValueError as e:
      app.notify(str(e), severity="error")
      return
    cluster.categories = store
    cluster.pending_categories.append(list(op))
    app.jobs_changed(cluster) # (the browsers that show its list)
    threading.Thread(target=jobcache.save_pending, args=(cluster,), daemon=True, name="keeping the categories").start()
    app.notify("the cluster cannot be reached: the change is kept on the machine slurp runs on and written to the cluster with the next load",
               title=cluster.name, severity="warning", timeout=8)
    done(store, result)
    return
  before = list(cluster.pending_categories) # (one that is kept while this one still waits is newer)
  def work():
    with cat.alone(("made", cluster.uid)): # (one after the other: two that are made shortly after each other)
      if cluster.slurm_cluster is None:
        cluster.slurm_cluster = cat.cluster_name()
      app.write_pending_categories(cluster, before) # (the next load would write them over it)
      return cat.change(cluster.slurm_cluster, lambda st: cat.apply_op(st, op))
  def changed(res):
    if res is None:
      return
    cluster.categories = res[0]
    threading.Thread(target=jobcache.save_pending, args=(cluster,), daemon=True, name="keeping the categories").start()
    app.jobs_changed(cluster) # (the browsers that show its list)
    done(*res)
  in_background(app, work, changed, group="categories", name=what, connection=cluster.connection)

class NameScreen(ModalScreen[str | None]):
  """The name (path) of a category: a new one, or a rename"""
  DEFAULT_CSS = """
  NameScreen { align: center middle; }
  #nm-dialog { width: 76; max-width: 95%; height: auto; border: thick $accent; background: $surface; padding: 1 2; }
  #nm-title { text-style: bold; margin-bottom: 1; }
  #nm-note { color: $text-muted; height: auto; margin-top: 1; }
  #nm-error { color: $error; height: auto; }
  #nm-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #nm-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, title, value, note, ok_label):
    super().__init__()
    self.title_text, self.value, self.note, self.ok_label = title, value, note, ok_label

  def compose(self) -> ComposeResult:
    with Vertical(id="nm-dialog"):
      yield Static(self.title_text, id="nm-title", markup=False)
      yield Input(self.value, id="nm-path", placeholder=CV.NAME_PLACEHOLDER)
      yield Static(self.note, id="nm-note", markup=False)
      yield Static(id="nm-error")
      with Horizontal(id="nm-buttons"):
        yield Button("Cancel", id="nm-cancel", compact=True)
        yield Button(self.ok_label, id="nm-ok", variant="primary", compact=True)

  def on_mount(self):
    self.query_one("#nm-path", Input).focus()

  @on(Button.Pressed, "#nm-ok")
  @on(Input.Submitted, "#nm-path")
  def ok(self, event):
    event.stop()
    try:
      path = cat.normalize(self.query_one("#nm-path", Input).value)
    except ValueError as e:
      self.query_one("#nm-error", Static).update(str(e))
      return
    self.dismiss(path)

  @on(Button.Pressed, "#nm-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)

class NotesScreen(ModalScreen[str | None]):
  """The notes of a category, in Markdown; dismissed with the text ("": none) or None (cancelled)"""
  DEFAULT_CSS = """
  NotesScreen { align: center middle; }
  #nt-dialog { width: 100; max-width: 95%; height: 32; max-height: 95%; border: thick $accent; background: $surface; padding: 1 2; }
  #nt-title { text-style: bold; height: auto; }
  #nt-note { color: $text-muted; height: auto; margin-bottom: 1; }
  #nt-text { height: 1fr; }
  #nt-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #nt-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel"), Binding("ctrl+s", "save", "Save", priority=True)]

  def __init__(self, path, text, shown="in the categories window"):
    super().__init__()
    self.path, self.text, self.shown = path, text, shown

  def compose(self) -> ComposeResult:
    with Vertical(id="nt-dialog"):
      yield Static(f"Notes of {self.path}", id="nt-title", markup=False)
      yield Static(CV.notes_note(self.shown), id="nt-note", markup=False)
      yield TextArea(self.text, id="nt-text", language="markdown", soft_wrap=True, show_line_numbers=False)
      with Horizontal(id="nt-buttons"):
        yield Button("Cancel", id="nt-cancel", compact=True)
        yield Button("Save", id="nt-ok", variant="primary", compact=True)

  def on_mount(self):
    self.query_one("#nt-text", TextArea).focus()

  @on(Button.Pressed, "#nt-ok")
  def action_save(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(self.query_one("#nt-text", TextArea).text)

  @on(Button.Pressed, "#nt-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)

class CategorizeScreen(ModalScreen[tuple | None]):
  """Put jobs in a category: one of the tree, or a new one typed in; or take them out of theirs.
  Dismissed with ("assign", path), ("remove", None) or None."""
  DEFAULT_CSS = """
  CategorizeScreen { align: center middle; }
  #cz-dialog { width: 90; max-width: 96%; height: auto; max-height: 90%; border: thick $accent; background: $surface; padding: 1 2; }
  #cz-title { text-style: bold; }
  #cz-now { color: $text-muted; height: auto; margin-bottom: 1; }
  #cz-tree { height: 14; border: round $panel; margin-bottom: 1; }
  #cz-note { color: $text-muted; height: auto; }
  #cz-error { color: $error; height: auto; }
  #cz-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #cz-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, store, jids, describe):
    super().__init__()
    self.store, self.jids, self.describe = store, list(jids), describe

  def compose(self) -> ComposeResult:
    from ...jobactions import CATEGORIZE_NOTE, CATEGORIZE_PLACEHOLDER, categorize_now # (also the web UI's)
    now, self.current = categorize_now(self.store, self.jids)
    with Vertical(id="cz-dialog"):
      yield Static(f"Categorize {self.describe}", id="cz-title", markup=False)
      yield Static(now, id="cz-now", markup=False)
      tree = Tree("all categories", id="cz-tree")
      tree.show_root = False
      yield tree
      yield Input(self.current[0] if len(self.current) == 1 else "", id="cz-path", placeholder=CATEGORIZE_PLACEHOLDER)
      yield Static(CATEGORIZE_NOTE, id="cz-note")
      yield Static(id="cz-error")
      with Horizontal(id="cz-buttons"):
        yield Button("Cancel", id="cz-cancel", compact=True)
        yield Button("Take out of its category", id="cz-remove", variant="warning", disabled=not self.current, compact=True)
        yield Button("Put in the category", id="cz-ok", variant="primary", compact=True)

  def on_mount(self):
    tree = self.query_one("#cz-tree", Tree)
    fill_tree(tree, self.store)
    if not self.store.paths:
      tree.display = False
    if len(self.current) == 1 and (node := find_node(tree, self.current[0])) is not None:
      tree.move_cursor(node)
    self.query_one("#cz-path", Input).focus()

  @on(Tree.NodeHighlighted, "#cz-tree")
  @on(Tree.NodeSelected, "#cz-tree")
  def picked(self, event):
    if event.node.data:
      self.query_one("#cz-path", Input).value = event.node.data

  @on(Button.Pressed, "#cz-ok")
  @on(Input.Submitted, "#cz-path")
  def ok(self, event):
    event.stop()
    try:
      path = cat.normalize(self.query_one("#cz-path", Input).value)
    except ValueError as e:
      self.query_one("#cz-error", Static).update(str(e))
      return
    self.dismiss(("assign", path))

  @on(Button.Pressed, "#cz-remove")
  def take_out(self, event):
    event.stop()
    self.dismiss(("remove", None))

  @on(Button.Pressed, "#cz-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)

NONE = CV.NONE # (the tree's "not categorized": the jobs of the job list that are in no category)
hours_text = CV.hours_text

class CategoriesScreen(SplitScreen):
  """The categories of the tab's cluster as a tree; the one selected (with the ones in it): its numbers and its jobs"""
  SHOW_BACK = True
  BINDINGS = [
    Binding("escape", "back", "Back"),
    Binding("n", "new", "New category"),
    Binding("e", "rename", "Rename / move"),
    Binding("delete", "delete", "Delete category"),
    Binding("x", "take_out", "Take job out"),
    Binding("c", "categorize", "Categorize job"),
    Binding("m", "mark", "Mark"),
    Binding("M", "mark_all", "Mark all / none", show=False),
    Binding("l", "in_list", "In the job list"),
    Binding("r", "reload", "Reload"),
    Binding("o", "notes", "Notes"),
    Binding("u", "rules", "Rules"),
    Binding("h", "hide", "Hide / show in the job list"),
  ]
  DEFAULT_CSS = """
  #cat-body { height: 1fr; }
  #cat-side { width: 42; height: 1fr; }
  #cat-tree { height: 1fr; border: round $panel; }
  #cat-side-buttons { height: auto; }
  #cat-side-buttons Button { width: 1fr; margin: 0 1 0 0; min-width: 8; }
  #cat-main { width: 1fr; height: 1fr; padding: 0 0 0 1; }
  #cat-info { height: auto; }
  #cat-notes-box { height: auto; max-height: 40%; border: round $panel; border-title-color: $text-muted; padding: 0 1; }
  #cat-notes-box.-empty { display: none; }
  #cat-notes { margin: 0; padding: 0; }
  #cat-main-buttons { height: auto; margin: 1 0 0 0; }
  #cat-main-buttons Button { margin: 0 1 0 0; }
  #cat-hide-row { height: auto; }
  #cat-jobs { height: 1fr; }
  """
  COLUMNS = CV.COLUMNS

  def __init__(self, path=""):
    super().__init__()
    self.crumbs = ["Jobs", "Categories"]
    self.path = path           # the category shown ("": all of them)
    self.known = {}            # job id -> [Job] (an array: its tasks), as Slurm reported them
    self.asked = set()         # job ids asked from Slurm (also those it no longer knows)
    self.fetching = False
    self.loose = {}            # "not categorized" shown: its jobs, {job or array id: [jobs]}
    self.marked = set()        # job ids marked (m) among those shown: c and x work on them

  @property
  def cluster(self):
    return self.app.cluster

  @property
  def store(self):
    return CV.store_of(self.cluster)

  def compose_left(self):
    with Horizontal(id="cat-body"):
      with Vertical(id="cat-side"):
        tree = Tree("all categories", id="cat-tree")
        yield tree
        with Horizontal(id="cat-side-buttons"):
          yield Button("New", id="cat-new", tooltip=CV.tip("new"), compact=True)
          yield Button("Rename", id="cat-rename", tooltip=CV.tip("rename"), compact=True)
          yield Button("Delete", id="cat-delete", variant="error", tooltip=CV.tip("delete"), compact=True)
      with Vertical(id="cat-main"):
        yield Static(id="cat-info")
        with VerticalScroll(id="cat-notes-box", classes="-empty"):
          yield Markdown(id="cat-notes", open_links=False)
        with Horizontal(id="cat-main-buttons"):
          yield Button(icons.label("reload", "Reload"), id="cat-reload", variant="primary", tooltip=CV.tip("reload"), compact=True)
          yield Button("In the job list", id="cat-list", tooltip=CV.tip("list"), compact=True)
          yield Button("Categorize…", id="cat-categorize", tooltip=CV.tip("categorize"), compact=True)
          yield Button("Take job out", id="cat-take-out", variant="warning", tooltip=CV.tip("take_out"), compact=True)
          yield Button("Notes…", id="cat-notes-edit", tooltip=CV.tip("notes"), compact=True)
          yield Button("Rules…", id="cat-rules", tooltip=CV.tip("rules"), compact=True)
        with Horizontal(id="cat-hide-row"):
          yield Button(CV.BUTTONS["hide"][0], id="cat-hide", compact=True, tooltip=CV.tip("hide"))
        yield ClickTable(id="cat-jobs", cursor_type="row", zebra_stripes=True)

  def on_mount(self):
    self.sub_title = "Categories"
    table = self.query_one("#cat-jobs", ClickTable)
    for key, label in self.COLUMNS:
      table.add_column(label, key=key)
    self.refresh_tree()
    self.show_category()

  def on_screen_resume(self):
    self.refresh_tree()
    self.show_category()

  def refresh_tree(self, select=None):
    tree = self.query_one("#cat-tree", Tree)
    store = self.store
    shown = CV.tree(store, self.uncategorized())
    tree.root.set_label(Text.assemble(*shown["parts"]))
    fill_tree(tree, store)
    tree.root.add_leaf(Text.assemble(*shown["children"][-1]["parts"]), data=NONE)
    self.path = CV.shown_path(store, self.path if select is None else select)
    # (the new nodes have their lines only once the tree is drawn: the cursor goes there then; until then the tree's
    # own move to its first line must not change what is shown)
    self.refilling = True
    def restore():
      tree.last_line # (builds the tree's lines, which it does only when drawn: a subtab shown again is not yet)
      self.refilling = False
      tree.move_cursor(find_node(tree, self.path) or tree.root)
    self.call_after_refresh(restore)

  refilling = False

  @on(Tree.NodeHighlighted, "#cat-tree")
  def highlighted(self, event):
    # (a late one from the refill, for a line the cursor has left: not a choice)
    if self.refilling or event.node is not self.query_one("#cat-tree", Tree).cursor_node:
      return
    path = event.node.data or ""
    if path != self.path:
      self.path = path
      self.show_category()

  def uncategorized(self):
    """The jobs of the job list (queued, and those finished since …) in no category: {job id or array id: [jobs]}"""
    return CV.uncategorized(self.store, self.cluster.jobs.values())

  # ---- the category shown
  def show_category(self):
    store = self.store
    self.show_notes()
    if self.path == NONE:
      self.loose = self.uncategorized()
      ids = list(self.loose)
      self.show_info(ids)
      self.show_jobs(ids)
      return
    ids = store.job_ids(self.path)
    missing = [j for j in ids if j not in self.asked]
    if missing and not self.fetching and not self.app.offline(self.cluster):
      self.load(missing)
    self.show_info(ids)
    self.show_jobs(ids)

  def load(self, ids):
    """The jobs of the category from Slurm (sacct -j: also old ones), in chunks; an array id gives all its tasks"""
    self.fetching, self.load_started = True, time.monotonic()
    def work():
      return CV.fetch_jobs(ids)
    def loaded(found):
      self.fetching = False
      self.asked.update(ids)
      for jid, jobs in (found or {}).items():
        self.known[jid] = jobs
      self.show_category()
    in_background(self, work, loaded, group="categories-load", name="loading the jobs of the categories")

  def jobs_of(self, jid):
    """What Slurm reported for a job id of the store: the job, or the tasks of an array (or one task)"""
    return CV.jobs_of(jid, self.known, self.asked, self.cluster.jobs.values(), self.loose if self.path == NONE else None)

  def show_info(self, ids):
    parts = CV.info_parts(self.store, self.path, ids, self.jobs_of, self.cluster, self.fetching, getattr(self, "load_started", 0.0),
                          self.app.offline(self.cluster), self.asked)
    self.query_one("#cat-info", Static).update(Text.assemble(*parts))

  def show_jobs(self, ids):
    table = self.query_one("#cat-jobs", ClickTable)
    store = self.store
    current = None
    if table.row_count:
      try:
        current = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
      except Exception:
        pass
    table.clear()
    self.marked &= set(ids) # (marks of jobs no longer shown: gone)
    offline = self.app.offline(self.cluster)
    for jid in ids:
      row = CV.job_row(jid, store, self.path, self.jobs_of(jid), self.asked, offline)
      kind, state = row["state"]
      state = state_text(state) if kind == "job" else Text.assemble(*state) # (an array's: the app's mixed_state)
      table.add_row(self.job_cell(jid, row["array"], row["tasks"]), row["name"], Text.assemble(*row["category"]), state,
                    *(row[k] for k in ("nodes", "elapsed", "node_h", "gpu_h", "submit", "end", "cancelled")), key=jid)
    if current is not None:
      try:
        table.move_cursor(row=table.get_row_index(current))
      except Exception:
        pass
    self.show_marked()

  def job_cell(self, jid, array, tasks=0):
    """The Job cell: marked as in the job list (● and bold)"""
    words = f"{jid} ({tasks} tasks)" if array else jid
    if jid in self.marked:
      return Text.assemble(("● ", "bold magenta"), (words, "bold"))
    return Text(words, style="bold") if array else words

  def show_marked(self):
    """The buttons say what they work on: the marked jobs, or the one selected"""
    n = len(self.marked)
    self.query_one("#cat-categorize", Button).label = CV.categorize_label(n)
    self.query_one("#cat-take-out", Button).label = CV.take_out_label(n)

  def refresh_row(self, jid):
    jobs = self.jobs_of(jid)
    array = CV.whole_array(jid, jobs)
    self.query_one("#cat-jobs", ClickTable).update_cell(jid, "job", self.job_cell(jid, array, len(jobs)), update_width=True)

  def action_mark(self):
    """m: mark the job under the cursor (again: unmark it), then the next row"""
    jid = self.selected_job()
    if jid is None:
      return
    self.marked ^= {jid}
    self.refresh_row(jid)
    table = self.query_one("#cat-jobs", ClickTable)
    table.move_cursor(row=min(table.cursor_row + 1, table.row_count - 1))
    self.show_marked()

  def action_mark_all(self):
    """M: mark every job shown; if some are marked: none"""
    table = self.query_one("#cat-jobs", ClickTable)
    before = set(self.marked)
    self.marked = set() if self.marked else {str(k.value) for k in table.rows}
    for jid in before | self.marked:
      self.refresh_row(jid)
    self.show_marked()

  def targets(self):
    """The jobs c and x work on: the marked ones (in the order shown), else the one selected"""
    if self.marked:
      table = self.query_one("#cat-jobs", ClickTable)
      return [str(k.value) for k in table.rows if str(k.value) in self.marked]
    jid = self.selected_job()
    return [jid] if jid is not None else []

  @on(ClickTable.RowSelected, "#cat-jobs")
  def job_selected(self, event):
    jid = str(event.row_key.value)
    jobs = self.jobs_of(jid)
    if not jobs:
      return
    # (in a subtab of its own: the one that shows it already, if open)
    if len(jobs) > 1 or ("_" in jobs[0].jid and "_" not in jid):
      self.app.open_array_subtab(jid, jobs[0])
    else:
      from .job import JobScreen
      job = jobs[0]
      self.app.open_view(f"job {job.jid}", lambda: JobScreen(job), kind="job", key=f"job {job.jid}")

  def selected_job(self):
    table = self.query_one("#cat-jobs", ClickTable)
    if not table.row_count:
      return None
    return str(table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value)

  # ---- changes
  def show_hide_button(self):
    """Hide …, or Show … for a hidden one; hidden with a category it is in: that one says so"""
    button = self.query_one("#cat-hide", Button)
    label, enabled, hidden = CV.hide_button(self.store, self.path)
    button.disabled = not enabled
    button.label = label
    button.variant = "warning" if hidden else "default"

  @on(Button.Pressed, "#cat-hide")
  def action_hide(self, event=None):
    op = CV.hide_op(self.store, self.path)
    if op is None:
      if self.path in ("", NONE):
        self.notify(CV.SELECT_FIRST, severity="warning")
      return
    _, path, hide, _there = op
    def done(st, p):
      self.changed(p)
      self.notify(CV.hidden_text(st, path, hide, self.cluster.jobs.values()), title=self.cluster.name)
    change_categories(self.app, self.cluster, op, done, "hiding a category" if hide else "showing a category")

  def show_notes(self):
    """The notes of the category selected, rendered (none: the box is hidden)"""
    text = self.store.notes_of(self.path) if self.path and self.path != NONE else ""
    box = self.query_one("#cat-notes-box", VerticalScroll)
    box.border_title = CV.notes_title(self.path, text)
    box.set_class(not text, "-empty")
    self.query_one("#cat-notes-edit", Button).disabled = not self.path or self.path == NONE
    self.show_hide_button()
    if getattr(self, "notes_shown", None) != text:
      self.notes_shown = text
      show_notes(self, self.query_one("#cat-notes", Markdown), text, self.note_bases())

  def note_bases(self):
    """Relative paths in the notes: from the home directory"""
    from .files import home_of
    home = home_of(self.cluster)
    return [home] if home else []

  @on(Markdown.LinkClicked, "#cat-notes")
  def note_link(self, event):
    event.stop()
    open_link(self, event.href, ["Jobs", "Categories"], self.note_bases())

  @on(Button.Pressed, "#cat-notes-edit")
  def action_notes(self, event=None):
    path = self.path
    if not path or path == NONE:
      self.notify(CV.SELECT_FIRST, severity="warning")
      return
    def saved(text):
      if text is not None and text.strip() != self.store.notes_of(path):
        change_categories(self.app, self.cluster, ["note", path, text, True], lambda st, p: self.changed(p), "writing notes")
    self.app.push_screen(NotesScreen(path, self.store.notes_of(path)), saved)

  def changed(self, select=None):
    self.refresh_tree(select)
    self.show_category()
    if self.app.main is not None:
      self.app.call_later(self.app.populate) # (the job list's column)

  @on(Button.Pressed, "#cat-categorize")
  def action_categorize(self, event=None):
    """The marked jobs, else the one selected (an array: the whole array), in a category"""
    jids = self.targets()
    if not jids:
      return
    def whole(jid):
      return CV.whole_array(jid, self.jobs_of(jid))
    def after():
      self.marked.clear()
      self.changed()
    self.app.categorize_jobs(jids, {jid for jid in jids if whole(jid)}, after=after)

  @on(Button.Pressed, "#cat-new")
  def action_new(self, event=None):
    base = "" if self.path == NONE else self.path
    def made(path):
      if path:
        change_categories(self.app, self.cluster, ["add", path], lambda st, p: self.changed(p), "making a category")
    self.app.push_screen(NameScreen(*CV.new_name(base)), made)

  @on(Button.Pressed, "#cat-rename")
  def action_rename(self, event=None):
    old = self.path
    if not old or old == NONE:
      self.notify(CV.SELECT_FIRST, severity="warning")
      return
    def renamed(new):
      if new and new != old:
        change_categories(self.app, self.cluster, ["rename", old, new], lambda st, p: self.changed(p), "renaming a category")
    self.app.push_screen(NameScreen(*CV.rename_name(old)), renamed)

  @on(Button.Pressed, "#cat-delete")
  def action_delete(self, event=None):
    path = self.path
    if not path or path == NONE:
      self.notify(CV.SELECT_FIRST, severity="warning")
      return
    def done(yes):
      if yes:
        change_categories(self.app, self.cluster, ["delete", path], lambda st, p: self.changed(p), "deleting a category")
    self.app.push_screen(ConfirmScreen(*CV.delete_question(self.store, path)), done)

  @on(Button.Pressed, "#cat-take-out")
  def action_take_out(self, event=None):
    """The marked jobs, else the one selected, out of their category"""
    jids = self.targets()
    if not jids or self.path == NONE:
      return
    def done(store, result):
      self.marked.clear()
      self.changed()
    change_categories(self.app, self.cluster, ["unassign", jids], done, "taking jobs out")

  @on(Button.Pressed, "#cat-rules")
  def action_rules(self, event=None):
    """The rules of the categories (a new one: into the category selected)"""
    from .category_rules import RulesScreen
    def closed(_):
      self.changed()
    self.app.push_screen(RulesScreen("" if self.path == NONE else self.path), closed)

  @on(Button.Pressed, "#cat-list")
  def action_in_list(self, event=None):
    """The job list, filtered to this category (the jobs it lists: queued, and those that finished since ...)"""
    if not self.path:
      self.notify(CV.SELECT_FIRST, severity="warning")
      return
    app = self.app
    app.show_view(None)
    def filtered():
      search = app.main.query_one("#jfilter", Input)
      search.add_class("visible")
      search.value = CV.list_filter(self.path)
      app.job_filter = search.value
      app.populate()
    app.call_after_refresh(filtered)

  @on(Button.Pressed, "#cat-reload")
  def action_reload(self, event=None):
    """The categories from the file again (another slurp may have changed them), and the jobs from Slurm"""
    cluster = self.cluster
    if self.app.offline(cluster): # (no connection: the commands would run on this machine, not the cluster)
      self.notify(CV.RELOAD_OFFLINE, severity="warning")
      self.refresh_tree()
      self.show_category()
      return
    def work():
      cluster.told_categories = False # (one has asked: said again if they cannot be read)
      self.app.load_categories(cluster)
      return True
    def done(_):
      self.app.jobs_changed(cluster) # (every view of the tab: the job list's categories, the job windows, the browsers)
      self.known, self.asked = {}, set()
      self.refresh_tree()
      self.show_category()
    in_background(self, work, done, group="categories", name="reading the categories", connection=cluster.connection)

  def action_back(self):
    self.pop_back()
