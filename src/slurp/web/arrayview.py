"""An array in a browser (a subtab of the tab's panel): the TUI's array window (slurp/arrayview.py decides what it shows
and says): what the array is, its tasks by state (their ids to copy, each opens its task) and as a table, Reload,
cancelling its pending tasks or all of it (web/cancel.py), a task opened in a subtab of its own. Loaded with the tab's
connection (never remote.CURRENT, the TUI's tab), on threads, its results on this page (web/workers.py); its own
countdown to the next automatic reload, as the TUI's array window. Long arrays: the tasks in a table that draws only
the rows in sight (virtual scroll), the ids of a state as one element."""

import json
import time

from .. import arrayview, joblist
from ..cluster import remote
from ..cluster.jobs import annotate, array_overview, compress_array_ids, load_jobs
from ..resources import icons
from .cancel import cancel_array
from .joblist import HEADER_CELL, PROGRESS_CELL, STYLE_CLASS

IDS_CSS = ".slurp-ids u { cursor: pointer; }"
# a click on an id (one element for all ids of a state, however many: the browser says which one)
IDS_CLICK = "(e) => { if (e.target.tagName === 'U') emit(e.target.textContent) }"
# the clipboard of the browser (only where it lets a page have it: https, localhost) -> whether it took the text
COPY = "if (window.isSecureContext && navigator.clipboard) return navigator.clipboard.writeText(%s).then(() => true, () => false); return false;"

# the TUI's help of the array window, its keys named by their controls (a draft, for Roman's OK; plain text in M1)
HELP = """One job array as a whole.
It refreshes by itself every 60 s ("refresh_seconds" in the config): ⟳ 0:42 beside Reload counts down to it; a click
there switches automatic refreshing off (⟳ off) and on again, for the job list, the job window and the array window
(kept). Reload reloads at once.

- Overview: what it is, how many tasks in which state, node hours, queue waits and run times.
- By state: the task ids of every state (ended ones also by exit code, pending ones by reason), compressed for
  copying (Copy); a click on an id opens that task's job window, in a subtab of its own.
- Tasks: every task with its progress bar; a click on a header sorts, a click on a task opens it (in a subtab).
- Cancel the whole array or only its pending tasks (after asking). Reload reloads."""


def state_label(state):
  """A Slurm state with its symbol in front (the TUI's plain set)"""
  symbol = icons.ICONS.get(icons.state_icon(state), ("",))[0]
  return f"{symbol} {state}" if symbol else state


def bar(progress):
  """A progress bar's value (0 to 1), None: no bar"""
  return progress.current / max(progress.total, 1) if progress else None


def parts_row(parts, link=None, kinds=("job",)):
  """Texts with style names in a row; a link (text, "link", target) of those kinds: link(target) on a click (the
  others, e.g. the guides of a later milestone: plain text)"""
  from nicegui import ui
  with ui.row().classes("gap-0 items-baseline"):
    for part in parts:
      label = ui.label(part[0]).style("white-space: pre")
      if len(part) == 2:
        label.classes(STYLE_CLASS.get(part[1], ""))
      elif link is not None and part[2].partition(":")[0] in kinds:
        label.classes("text-primary cursor-pointer underline").on("click", lambda _, t=part[2]: link(t))


class ArrayView:
  """An array's view in one browser"""

  def __init__(self, panel, array_id, box):
    from nicegui import app, ui
    from .workers import PageScheduler
    self.panel, self.core, self.uid, self.array_id = panel, panel.view.core, panel.uid, str(array_id)
    self.client, self.outer = panel.view.client, box
    cluster = self.cluster()
    # (as the TUI's: the first task of the array in the job list, else none; it is not refreshed)
    self.job = next((j for j in list(cluster.jobs.values()) if j.jid.partition("_")[0] == self.array_id), None) if cluster else None
    self.overview, self.groups = None, {}
    self.fetching, self.failed, self.load_started = False, False, 0.0
    self.last_refresh = time.time()
    self.sort = ("task", False)
    self.shown_rows = None
    with box:
      self.box = ui.column().classes("w-full gap-2")
    self.scheduler = PageScheduler(self.client, self.box)
    if not app.storage.client.get("ids_css"): # (once per page)
      app.storage.client["ids_css"] = True
      ui.add_css(IDS_CSS)
    with self.box:
      with ui.row().classes("w-full items-start no-wrap gap-4"):
        self.info = ui.grid(columns="auto 1fr").classes("gap-x-6 gap-y-0 items-baseline")
        ui.space()
        with ui.column().classes("gap-1 items-stretch"):
          with ui.row().classes("gap-1 no-wrap"):
            ui.button("↻ Reload", on_click=self.reload).props("no-caps dense").classes("col-grow")
            self.countdown = ui.button("⟳", on_click=self.panel.jobs.toggle_auto_refresh).props("flat dense no-caps") \
              .tooltip("the next automatic refresh of this view (a click: automatic refreshing off, or on again)")
            ui.button("?", on_click=self.help).props("flat dense").tooltip("about this window: what it shows, what it can do")
          ui.button("⧉ Copy all ids", on_click=self.copy_all).props("no-caps dense outline")
          ui.button("⊘ Cancel pending tasks", on_click=lambda: cancel_array(self, True), color="warning").props("no-caps dense") \
            .tooltip("scancel --state=PENDING: the tasks that have not started")
          ui.button("⊘ Cancel the whole array", on_click=lambda: cancel_array(self, False), color="negative").props("no-caps dense") \
            .tooltip("scancel of the array job")
      with ui.tabs(value="states").props("dense no-caps align=left") as tabs:
        ui.tab(name="states", label="By state")
        ui.tab(name="tasks", label="Tasks")
      with ui.tab_panels(tabs, value="states", animated=False).classes("w-full"):
        with ui.tab_panel("states").classes("q-pa-none"):
          self.groups_box = ui.column().classes("w-full gap-3")
        with ui.tab_panel("tasks").classes("q-pa-none"):
          self.table = ui.table(columns=self.columns(), rows=[], row_key="key", pagination={"rowsPerPage": 0}) \
            .classes("w-full").props('flat dense virtual-scroll hide-bottom table-style="max-height: calc(100vh - 330px)"')
      ui.timer(1.0, self.tick) # (in its box: they end with the subtab)
      ui.timer(5.0, self.refresh_progress) # (the job list reads the progress of running tasks)
    self.table.add_slot("body-cell-progress", PROGRESS_CELL)
    self.table.add_slot("header-cell", HEADER_CELL)
    self.table.on("sort", lambda e: self.sort_by(e.args))
    self.table.on("rowClick", lambda e: self.open_task(e.args[1]["key"]) if len(e.args) > 1 and e.args[1] else None, [[], ["key"], None])
    self.unsubscribe = panel.view.hub.subscribe(self.client, self.uid, "jobs", lambda _: self.jobs_changed())
    self.show_info()
    self.show_groups()
    self.reload()

  def cluster(self):
    return self.core.cluster(self.uid)

  def connection(self):
    """The connection of the tab this view shows (None: this machine)"""
    cluster = self.cluster()
    return cluster.connection if cluster is not None and cluster.destination else None

  def unreachable(self):
    """Why the tab's commands cannot run now (None: they can; a remote tab without a connection would run them here)"""
    cluster = self.cluster()
    if cluster is None:
      return "the tab is closed"
    if cluster.destination and cluster.connection is None:
      return f"not connected to {cluster.destination}"
    return None

  def alive(self):
    return not self.box.is_deleted

  def notify(self, message, kind=None, seconds=5):
    from nicegui import ui
    cluster = self.cluster()
    ui.notify(message, type=kind, caption=cluster.name if cluster is not None else None, timeout=seconds * 1000)

  # ---- loading (array_overview: sacct and squeue of all its tasks, one round trip)
  def reload(self):
    """Reload (also the automatic one): a press while it loads restarts the countdown only"""
    self.last_refresh = time.time()
    if self.fetching:
      return
    why = self.unreachable()
    if why:
      self.notify(why, "warning")
      return
    self.fetching, self.load_started, self.failed = True, time.monotonic(), False
    self.show_info()
    array_id = self.array_id
    def loaded(overview):
      self.fetching = False
      if overview is None:
        self.failed = True # (the error was told) the tasks as they were
      else:
        self.overview = overview
        self.show_groups()
        self.show_tasks()
      self.show_info()
    remote.in_background(self.scheduler, lambda: array_overview(array_id), loaded, group="array", name=f"loading array {array_id}",
                         connection=self.connection())

  def tick(self):
    """Each second, while it is shown: the countdown to the automatic reload (counted from this view's last reload),
    the reload when due; the seconds Slurm is asked so far"""
    if not self.alive() or not (self.outer.visible and self.panel.box.visible):
      return
    on, every = joblist.auto_refresh(), joblist.refresh_seconds()
    now = time.time()
    if on and self.last_refresh + every - now <= 0 and self.unreachable() is None:
      self.reload()
    self.countdown.text = joblist.countdown(on, every, self.last_refresh, now, None)
    if self.fetching:
      self.show_info()

  def jobs_changed(self):
    """The tab's job list changed (pushed by the app): why the array was cancelled (kept now), the tasks' progress"""
    if not self.alive():
      self.unsubscribe()
      return
    self.show_info()
    self.refresh_progress()

  # ---- what it shows
  def show_info(self):
    """The information about the array; a mistake in it is shown there and logged, it does not end the page"""
    from nicegui import ui
    from ..state import log
    try:
      cluster = self.cluster()
      store = cluster.categories if cluster is not None else None
      rows = arrayview.array_info(self.array_id, self.job.rec if self.job else {}, self.overview,
                                  store.cancel_reason_of(self.array_id) if store else None,
                                  time.monotonic() - self.load_started if self.fetching else None, self.failed)
    except Exception as e:
      log.exception(f"array {self.array_id}: showing the information failed")
      rows = [(("error", "red"), f"showing the information failed: {type(e).__name__}: {e}")]
    self.info.clear()
    with self.info:
      for label, value in rows:
        text, style = label if isinstance(label, tuple) else (label, "")
        ui.label(text).classes("text-weight-bold " + STYLE_CLASS.get(style, ""))
        if isinstance(value, list):
          parts_row(value, self.link)
        else:
          ui.label(value).style("white-space: pre-wrap")

  def link(self, target):
    """A click on a link of the information: the job a kept reason names (its view; an array's: the array's)"""
    from ..cancel import find_job
    arg = target.partition(":")[2]
    cluster = self.cluster()
    found = find_job(cluster.jobs, arg) if cluster is not None else None
    if found is None:
      self.notify(f"job {arg} is not in the job list (any more: its 'finished since' may be too short)", "warning")
    elif found[0] == "array":
      self.panel.open_array(arg)
    else:
      self.panel.open_job(found[1].jid)

  def show_groups(self):
    """Every state (ended ones by exit code, pending ones by reason): how many tasks, their ids (each opens its task)
    and as ranges, to copy"""
    from nicegui import ui
    groups = arrayview.array_groups((self.overview or {}).get("tasks", {}))
    self.groups = dict(groups)
    self.groups_box.clear()
    with self.groups_box:
      for group, ids in groups:
        with ui.column().classes("w-full gap-0"):
          with ui.row().classes("items-center w-full gap-0"):
            ui.label(state_label(group)).classes(STYLE_CLASS[joblist.state_style(group)])
            ui.label(f"  {len(ids)} task{'s' if len(ids) != 1 else ''}").style("white-space: pre")
            ui.space()
            ui.button("⧉ Copy ids", on_click=lambda _, g=group: self.copy(self.groups.get(g, []), g)).props("flat dense no-caps") \
              .tooltip("copy the ids of these tasks")
          # (one element for all its ids: digits only, links by the browser's click)
          ui.html(", ".join(f"<u>{int(i)}</u>" for i in ids), sanitize=False).classes("slurp-ids w-full") \
            .on("click", lambda e: self.open_task(e.args), js_handler=IDS_CLICK)
          ui.label(f"= {compress_array_ids(ids)}").classes("text-grey-6")
      if not groups:
        ui.label("no tasks found").classes("text-grey-6")

  # ---- the tasks as a table (sorted here: the TUI's order of times and durations)
  def columns(self):
    return [{"name": key, "label": arrayview.header_label(key, label, *self.sort), "field": key, "align": "left",
             **({":classes": "row => row.state_class"} if key == "state" else {})} for key, label in arrayview.TASK_COLUMNS]

  def progress(self):
    """(index, task) -> the task's progress, as the tab's job list has it now"""
    cluster = self.cluster()
    jobs = cluster.jobs if cluster is not None else {}
    return lambda index, task: arrayview.task_progress(self.array_id, index, task, jobs)

  def show_tasks(self):
    tasks = (self.overview or {}).get("tasks", {})
    progress_of = self.progress()
    rows = []
    for i, t in sorted(tasks.items(), key=arrayview.task_sort_key(self.sort[0], progress_of), reverse=self.sort[1]):
      cells = arrayview.task_cells(self.array_id, i, t)
      rows.append({"key": str(i), **cells, "state": state_label(cells["state"]), "state_class": STYLE_CLASS[joblist.state_style(t["state"])],
                   "progress": bar(progress_of(i, t))})
    columns = self.columns()
    if columns != self.table.columns:
      self.table.columns = columns
    if rows != self.shown_rows: # (sent to the browser only when they changed: all of them)
      self.table.rows = self.shown_rows = rows

  def refresh_progress(self):
    """The bars of the running tasks again (their progress changes as the job list reads it): sent if one changed"""
    if not self.alive() or not self.shown_rows:
      return
    tasks, progress_of = (self.overview or {}).get("tasks", {}), self.progress()
    running = lambda row: tasks.get(int(row["key"]), {}).get("state") == "RUNNING"
    rows = [dict(row, progress=bar(progress_of(int(row["key"]), tasks[int(row["key"])]))) if running(row) else row for row in self.shown_rows]
    if rows != self.shown_rows:
      self.table.rows = self.shown_rows = rows

  def sort_by(self, key):
    self.sort = arrayview.next_sort(key, *self.sort)
    self.show_tasks()

  # ---- a task opened: its job view, in a subtab of its own
  def open_task(self, index):
    try:
      index = int(index)
    except (TypeError, ValueError):
      return
    jid = f"{self.array_id}_{index}"
    cluster = self.cluster()
    if cluster is not None and jid in cluster.jobs:
      self.panel.open_job(jid)
      return
    why = self.unreachable()
    if why:
      self.notify(why, "warning")
      return
    self.notify(f"loading job {jid} …", seconds=3)
    def loaded(jobs):
      job = next((j for j in jobs or [] if j.jid == jid), None)
      if job is None:
        self.notify(f"job {jid} is not known to Slurm", "warning")
      else:
        self.open_loaded(job)
    remote.in_background(self.scheduler, lambda: annotate(load_jobs(None, jids=[jid])), loaded, group="array-task",
                         name=f"loading job {jid}", connection=self.connection())

  def open_loaded(self, job):
    """A task that is not in the job list, as loaded here: its view shows it (it found none in the list)"""
    self.panel.open_job(job.jid)
    entry = self.panel.views.get(f"job {job.jid}")
    view = entry[2] if entry else None
    if view is not None and view.job is None:
      view.job = job
      view.show_job()
      view.load()

  # ---- copying ids (to the browser's clipboard, else to copy by hand)
  async def copy(self, ids, what):
    from nicegui import ui
    if not ids:
      return
    text = ",".join(map(str, ids))
    label = f"{len(ids)} ids of array {self.array_id} ({what})"
    try:
      took = await ui.run_javascript(COPY % json.dumps(text), timeout=5)
    except TimeoutError:
      took = None
    if took:
      self.notify(f"copied {label} (the browser's clipboard)", seconds=4)
      return
    with ui.dialog() as dialog, ui.card().style("width: min(100ch, 95vw); max-width: 95vw"):
      ui.label(f"Copy {label}").classes("text-weight-bold")
      ui.label("This browser does not let the page put it on the clipboard here (it does over https and on localhost): "
               "select it and copy it.").classes("text-grey-7")
      ui.textarea(value=text).props("readonly outlined autogrow").classes("w-full").style("max-height: 50vh; overflow-y: auto")
      with ui.row().classes("w-full justify-end"):
        ui.button("Close", on_click=dialog.close).props("flat no-caps")
    await shown(dialog)

  async def copy_all(self):
    """Copy all ids: every task id, sorted (nothing before the first load)"""
    if self.overview:
      await self.copy(sorted(self.overview["tasks"]), "all")

  async def help(self):
    from nicegui import ui
    with ui.dialog() as dialog, ui.card().style("width: min(100ch, 95vw); max-width: 95vw"):
      with ui.row().classes("items-center w-full no-wrap"):
        ui.label("Array window").classes("text-weight-bold")
        ui.space()
        ui.button("✕", on_click=dialog.close).props("flat dense")
      ui.label(HELP).style("white-space: pre-wrap")
    await shown(dialog)


async def shown(dialog):
  """A dialog shown until it is closed, then gone"""
  await dialog
  if not dialog.is_deleted:
    dialog.delete()
