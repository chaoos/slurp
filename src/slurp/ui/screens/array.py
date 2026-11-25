"""The window of an array job: what the array is, and all its task ids by state (and exit code), to copy"""

import time

from rich.table import Table
from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Static, TabbedContent, TabPane
from ...resources import icons

from rich.progress_bar import ProgressBar as RichProgressBar
from textual.coordinate import Coordinate
from ... import arrayview
from ...state import log
from ...cluster.remote import in_background
from ...cluster.jobs import annotate, array_overview, compress_array_ids, load_jobs
from ..widgets import ClickTable, state_text
from .base import SplitScreen
from .dialogs import copy_text

from ...arrayview import GROUP_ORDER, epoch, group_rank, seconds, stats_text # noqa: F401 (the array window as data: also the web UI's)

class ArrayScreen(SplitScreen):
  """All tasks of an array job by state, with the exit code of ended tasks and the reason of pending ones: how many,
  their ids (comma separated, and as ranges) and a button to copy them"""
  SHOW_BACK = True
  BINDINGS = [Binding("escape", "back", "Back"), Binding("r", "reload", "Reload")]
  DEFAULT_CSS = """
  #arr-bar { height: auto; padding: 0 1; }
  #arr-info { width: 1fr; height: auto; }
  #arr-buttons { width: auto; height: auto; }
  #arr-buttons Button { margin: 0 0 0 1; width: 26; }
  #arr-tabs { height: 1fr; }
  #arr-groups { height: 1fr; padding: 0 1; }
  #arr-tasks { height: 1fr; }
  .arr-group { height: auto; margin-top: 1; }
  .arr-head { height: auto; }
  .arr-title { width: 1fr; height: auto; padding-top: 1; }
  .arr-ids { height: auto; }
  """

  def __init__(self, array_id, job=None):
    super().__init__()
    self.array_id, self.job = str(array_id), job
    self.crumbs = ["Jobs", f"array {array_id}"]
    self.overview, self.groups, self.fetching = None, {}, False

  def compose_left(self):
    with Horizontal(id="arr-bar"):
      yield Static(id="arr-info")
      with Vertical(id="arr-buttons"):
        yield Button(icons.label("reload", "Reload"), id="arr-reload", variant="primary", compact=True)
        yield Button(icons.label("copy", "Copy all ids"), id="arr-copy-all", compact=True)
        yield Button(icons.label("cancel_job", "Cancel pending tasks"), id="arr-cancel-pending", variant="warning",
                     tooltip="scancel --state=PENDING: the tasks that have not started", compact=True)
        yield Button(icons.label("cancel_job", "Cancel the whole array"), id="arr-cancel", variant="error", tooltip="scancel of the array job", compact=True)
    with TabbedContent(id="arr-tabs"):
      with TabPane("By state", id="arr-tab-states"):
        yield VerticalScroll(id="arr-groups")
      with TabPane("Tasks", id="arr-tab-tasks"):
        yield ClickTable(id="arr-tasks", cursor_type="row", zebra_stripes=True)

  TASK_COLUMNS = arrayview.TASK_COLUMNS

  def on_mount(self):
    self.sub_title = f"array {self.array_id}"
    table = self.query_one("#arr-tasks", ClickTable)
    for key, label in self.TASK_COLUMNS:
      table.add_column(label, key=key, **({"width": 10} if key == "progress" else {}))
    self.action_reload()
    self.set_interval(5, self.refresh_task_progress) # (the job list reads the progress of running tasks)
    self.set_interval(1, lambda: self.show_info() if self.fetching else None) # the seconds asked so far

  def action_back(self):
    self.pop_back()

  AUTO_REFRESH = True # (the app reloads it every refresh_seconds while it is shown; the title bar counts down)
  last_refresh = 0.0

  def auto_reload(self):
    self.action_reload()

  @on(Button.Pressed, "#arr-reload")
  def action_reload(self):
    self.last_refresh = time.time()
    if self.fetching:
      return
    self.fetching, self.load_started, self.load_failed = True, time.monotonic(), False
    self.show_info()
    def loaded(overview):
      self.fetching = False
      if overview is None:
        self.load_failed = True # (the error was shown) the tasks as they were
      else:
        self.overview = overview
        self.show_groups()
        self.show_tasks()
      self.show_info()
    in_background(self, lambda: array_overview(self.array_id), loaded, group="array", name=f"loading array {self.array_id}")

  def show_info(self):
    """The information about the array; a mistake in it is shown there and logged, it does not end the app"""
    try:
      self.fill_info()
    except Exception as e:
      log.exception(f"array {self.array_id}: showing the information failed")
      grid = Table.grid(padding=(0, 2))
      grid.add_row(Text("error", style="red"), f"showing the information failed: {type(e).__name__}: {e}")
      self.info_table = grid
      self.query_one("#arr-info", Static).update(grid)

  def fill_info(self):
    from .cancel import parts_text
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold")
    grid.add_column()
    store = self.app.cluster.categories if self.app.clusters else None
    asking = time.monotonic() - self.load_started if self.fetching else None
    for label, value in arrayview.array_info(self.array_id, self.job.rec if self.job else {}, self.overview,
                                             store.cancel_reason_of(self.array_id) if store else None, asking,
                                             getattr(self, "load_failed", False)):
      grid.add_row(Text(*label) if isinstance(label, tuple) else label, parts_text(value) if isinstance(value, list) else value)
    self.info_table = grid
    self.query_one("#arr-info", Static).update(grid)

  sort_column, sort_reverse = "task", False

  @on(DataTable.HeaderSelected, "#arr-tasks")
  def sort_tasks(self, event):
    event.stop()
    self.sort_column, self.sort_reverse = arrayview.next_sort(event.column_key.value, self.sort_column, self.sort_reverse)
    self.show_tasks()

  def mark_sort_column(self, table):
    """▲ (ascending) or ▼ (descending) after the label of the column the tasks are sorted by"""
    labels = dict(self.TASK_COLUMNS)
    for key, column in table.columns.items():
      label = arrayview.header_label(key.value, labels.get(key.value, str(column.label)), self.sort_column, self.sort_reverse)
      if str(column.label) != label:
        column.label = Text(label)
      if key.value != "progress":
        column.content_width = len(label) # (the rows added next widen it again as needed)
    table.refresh()

  def show_tasks(self):
    """Every task in a table, like the job list (sorted by the column clicked last): a click opens its job window"""
    table = self.query_one("#arr-tasks", ClickTable)
    tasks = (self.overview or {}).get("tasks", {})
    cursor = table.cursor_row
    current = None
    if table.row_count and 0 <= cursor < table.row_count:
      current = table.coordinate_to_cell_key(Coordinate(cursor, 0)).row_key.value
    table.clear()
    self.mark_sort_column(table)
    progress_of = lambda i, t: arrayview.task_progress(self.array_id, i, t, self.app.jobs)
    for i, t in sorted(tasks.items(), key=arrayview.task_sort_key(self.sort_column, progress_of), reverse=self.sort_reverse):
      cells = arrayview.task_cells(self.array_id, i, t)
      table.add_row(cells["task"], state_text(cells["state"]), self.task_progress(i, t),
                    *(cells[key] for key in ("exit", "submit", "wait", "start", "end", "elapsed", "node")), key=str(i))
    if current is not None and current in table.rows: # (the same task, wherever it is now)
      table.move_cursor(row=table.get_row_index(current))
    elif tasks and 0 <= cursor < table.row_count:
      table.move_cursor(row=cursor)

  def task_progress(self, index, task):
    """The progress bar of a task, as in the job list: from its job there if it is listed (a running task: its n/N
    line), else from its state (completed: full, failed: empty)"""
    progress = arrayview.task_progress(self.array_id, index, task, self.app.jobs)
    return RichProgressBar(total=max(progress.total, 1), completed=progress.current, width=8) if progress else ""

  def refresh_task_progress(self):
    """The bars of the running tasks again (their progress changes)"""
    table = self.query_one("#arr-tasks", ClickTable)
    for i, t in (self.overview or {}).get("tasks", {}).items():
      if t["state"] == "RUNNING" and str(i) in table.rows:
        table.update_cell(str(i), "progress", self.task_progress(i, t))

  @on(DataTable.RowSelected, "#arr-tasks")
  def task_selected(self, event):
    event.stop()
    self.query_one("#arr-tasks", ClickTable).take_clicked_column()
    self.action_open_task(event.row_key.value)

  def action_open_task(self, index):
    """The job window of a task, in a subtab of its own (loaded from Slurm first if it is not in the job list)"""
    jid = f"{self.array_id}_{index}"
    job = self.app.jobs.get(jid)
    if job is not None:
      self.app.open_job_subtab(job)
      return
    self.notify(f"loading job {jid} …", timeout=3)
    def loaded(jobs):
      job = next((j for j in jobs or [] if j.jid == jid), None)
      if job is None:
        self.notify(f"job {jid} is not known to Slurm", severity="warning")
      elif self.is_attached:
        self.app.open_job_subtab(job)
    in_background(self, lambda: annotate(load_jobs(None, jids=[jid])), loaded, group="array-task")

  def show_groups(self):
    groups = arrayview.array_groups((self.overview or {}).get("tasks", {}))
    self.groups = dict(groups)
    box = self.query_one("#arr-groups", VerticalScroll)
    box.remove_children()
    widgets = []
    for group, ids in groups:
      head = Horizontal(Static(Text.assemble(state_text(group), f"  {len(ids)} task{'s' if len(ids) != 1 else ''}"),
                               classes="arr-title"),
                        Button(icons.label("copy", "Copy ids"), classes="arr-copy", compact=True, tooltip="copy the ids of these tasks"),
                        classes="arr-head")
      # each id a link to the job window of its task
      links = ", ".join(f"[@click=screen.open_task({i})]{i}[/]" for i in ids)
      body = Static(f"{links}\n[dim]= {compress_array_ids(ids)}[/]", classes="arr-ids")
      widgets.append(Vertical(head, body, classes="arr-group"))
      head.group = group
    if not widgets:
      widgets.append(Static(Text("no tasks found", style="dim")))
    box.mount_all(widgets)

  def copy(self, ids, what):
    text = ",".join(map(str, ids))
    self.copied = text
    copy_text(self.app, text, f"{len(ids)} ids of array {self.array_id} ({what})")

  @on(Button.Pressed, "#arr-cancel, #arr-cancel-pending")
  def cancel_pressed(self, event):
    event.stop()
    from ...cancel import array_cancel_plan
    from .cancel import CancelScreen, job_choices
    plan = array_cancel_plan(self.array_id, (self.overview or {}).get("tasks", {}), event.button.id == "arr-cancel-pending")
    related = job_choices(self.job, list(self.app.jobs.values())) if self.job else []
    cluster = self.app.cluster # (the window's tab: also if another one is shown when scancel answers)
    self.app.push_screen(CancelScreen(plan["title"], plan["message"], plan["ok"], related),
                         lambda answer: self.cancel(plan, cluster, answer["reason"]) if answer is not None else None)

  def cancel(self, plan, cluster, reason=None):
    """scancel, then why is kept with the array, also when this window is closed before scancel answered (the app
    receives its answer); the window loads again if it is still there"""
    from ...cancel import answer_note
    from .cancel import cancel_and_keep
    app = self.app
    def answered(res):
      if res is None:
        return
      message, severity, timeout = answer_note(plan, res.returncode, res.stdout, res.stderr)
      app.notify(message, severity=severity, timeout=timeout)
      if self.is_mounted:
        self.action_reload()
    cancel_and_keep(app, cluster, plan, reason, answered, kept=lambda: self.show_info() if self.is_mounted else None)

  @on(Button.Pressed, "#arr-copy-all")
  def copy_all(self, event):
    event.stop()
    if self.overview:
      self.copy(sorted(self.overview["tasks"]), "all")

  @on(Button.Pressed, ".arr-head Button")
  def copy_group(self, event):
    event.stop()
    group = event.button.parent.group
    self.copy(self.groups[group], group)
