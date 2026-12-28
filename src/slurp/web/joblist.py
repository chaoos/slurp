"""A tab's job list in a browser: the TUI's job list (slurp/joblist.py decides what it shows and says), with this
browser's own sort, filter, only problems, marks and opened arrays (the TUI's ViewState, per browser). The list itself
is the tab's: loaded once for every view (the app's loader; Reload, Abort, "finished since" and the scope act on it),
its changes pushed by the app (topic "jobs"). Every action the TUI reaches by a key is a visible control here."""

import time

from .. import joblist
from ..resources import icons
from ..state import ClusterState
from ..cluster.jobs import COLLAPSE_MIN, array_task_id, collapse_arrays, fmt_time, progress_for_job
from . import pull, theme
from .away import away
from .busy import busy_click, settled
from .help import help_button
from .toast import toast

# the styles of joblist's texts, as the page's classes
STYLE_CLASS = {"": "", "bold": "text-weight-bold", "dim": "text-grey-6", "green": "text-green-8",
               "bold green": "text-green-8 text-weight-bold", "blue": "text-blue-8", "yellow": "text-amber-9",
               "bold yellow": "text-amber-9 text-weight-bold", "bold blue": "text-blue-8 text-weight-bold", "red": "text-red-8",
               "bold red": "text-red-8 text-weight-bold", "magenta": "text-purple-7", "bold magenta": "text-purple-7 text-weight-bold",
               # (the transfers': a path, what moves the data, the words on an arrow, …)
               "cyan": "text-cyan-8", "bold cyan": "text-cyan-8 text-weight-bold", "italic": "text-italic",
               "bold dim": "text-grey-6 text-weight-bold", "dim italic": "text-grey-6 text-italic"}

# where the TUI's texts name its keys, the web names its controls (drafts, for Roman's OK)
PRESETS = [v for _, v in joblist.SINCE_CHOICES if v != "custom"] # (the values of finished since's choices)
HINTS = {"problems": "Only problems: all", "marked": "Categorize…; the header's checkbox: none", "hidden": ": Categories (☰ Menu → Categories), Show in the job list",
         "reload": " (reload the list to try again)", "abort": " · Abort", "connect": "click Connect to load the jobs"}

FOLD = "which jobs are listed" # (a phone's button beside the filter: finished since, whose, arrays, only problems)

# parts: each its words in its classes, an icon (i) in front of them if it has one
PARTS = '<span v-for="p in props.value" :class="p.c"><q-icon v-if="p.i" :name="p.i" class="slurp-pi"/>{{ p.t }}</span>'
PARTS_CELL = ('<q-td :props="props"><q-spinner v-if="props.row[props.col.name + \'_spin\']" size="1em" color="grey-6"/>'
              f'<template v-else>{PARTS}</template></q-td>')
TEXT_CELL = ('<q-td :props="props"><q-spinner v-if="props.row[props.col.name + \'_spin\']" size="1em" color="grey-6"/>'
             '<template v-else>{{ props.value }}</template></q-td>')
JOBID_CELL = ('<q-td :props="props" :class="props.row.kind === \'array\' ? \'slurp-row-soft slurp-row-first\' : \'\'"><span :style="{paddingLeft: props.row.under ? \'1.5em\' : \'0\'}">'
              '<span v-if="props.row.kind === \'array\'" class="cursor-pointer q-pr-xs slurp-toggle" @click.stop="$parent.$parent.$emit(\'toggle\', props.row.array)">'
              '{{ props.row.open ? \'▾\' : \'▸\' }}</span>'
              f'{PARTS}</span></q-td>')
PROGRESS_CELL = ('<q-td :props="props"><q-spinner v-if="props.row.progress_spin" size="1em" color="grey-6"/>'
                 '<q-linear-progress v-else-if="props.value !== null" :value="props.value" size="10px" style="width: 64px"/>'
                 # (running, its progress not known: a thin bar that moves, as the job runs)
                 '<q-linear-progress v-else-if="props.row.progress_run" indeterminate size="3px" color="grey-5" style="width: 64px"/></q-td>')
HEADER_CELL = ('<q-th :props="props" class="cursor-pointer" @click="$parent.$parent.$emit(\'sort\', props.col.name)">'
               '{{ props.col.label }}</q-th>')


def symbol(name):
  """The icon of a concept (Material Symbols: theme.icon), for a part's i or a control's icon"""
  return theme.icon(name)

def state_part(state):
  """A Slurm state ("FAILED (1:0)", "PENDING (Priority)") as a part: a badge of its colour with its icon, as the TUI's
  state cells show its symbol"""
  return {"t": state, "c": theme.badge_class(joblist.state_style(state)), "i": symbol(icons.state_icon(state))}


def parts(items):
  return [{"t": text, "c": STYLE_CLASS.get(style, "")} for text, style in items if text]

def badge(state):
  """A Slurm state as a badge in the page (state_part's), made where the caller is"""
  from nicegui import ui
  part = state_part(state)
  with ui.element("span").classes(part["c"]).props('data-testid="state-badge"') as box:
    if part["i"]:
      ui.icon(part["i"]).classes("slurp-pi")
    ui.label(state).style("display: inline")
  return box

def icon_parts(items):
  """Parts with the TUI's icon parts ("icon" or "icon <style>": its text names the concept) as an icon in front of the
  words after it"""
  out, pending = [], ""
  for text, style in items:
    if style == "icon" or style.startswith("icon "):
      pending = symbol(text) or pending
    elif text:
      out.append({"t": text, "c": STYLE_CLASS.get(style, ""), "i": pending})
      pending = ""
  if pending:
    out.append({"t": "", "c": "", "i": pending})
  return out

def badges(items):
  """Parts as badges (counts of states: 30R 10PD), each of its colour; the spaces between them go"""
  return [{"t": text, "c": theme.badge_class(style)} for text, style in items if text.strip()]


def job_row(job, cluster, under=False):
  """A job's row of the list (as data: the TUI's cells, joblist's texts)"""
  rec = job.rec
  waiting = job.running and not job.annotated # (its files are still being read)
  progress = progress_for_job(job)
  checks = job.checks
  return {"key": job.jid, "kind": "task" if under else "job", "under": under,
          "jobid": [{"t": job.jid, "c": "", "i": symbol("array") if array_task_id(job) is not None and not under else ""}],
          "name": rec["JobName"], "category": parts(joblist.category_parts(job.category)),
          "user": rec["User"], "state": [state_part(joblist.state_label(job))],
          "progress": (progress.current / progress.total if progress.total else 0.0) if progress else None, "progress_spin": waiting and not progress,
          "eta_now": parts([joblist.eta_parts(job)]) if not waiting else [], "eta_now_spin": waiting,
          "progress_run": job.running and not waiting and not progress,
          "nodes": rec["NNodes"], "time": f"{rec['Elapsed']} / {rec['Timelimit']}", "start": joblist.start_text(job),
          "end": fmt_time(rec["End"]),
          "checks": parts(joblist.checks_parts(checks)) if checks is not None else [],
          "checks_spin": checks is None and bool(getattr(cluster, "checking", False)),
          "err": parts([joblist.err_parts(job.err)]) if job.annotated else [], "err_spin": not job.annotated,
          "cmd": job.command[:150] if job.annotated else "", "cmd_spin": not job.annotated}


def array_row(key, tasks, opened):
  """The row of an array's tasks (as the TUI's group row)"""
  cells = joblist.array_cells(tasks)
  progress = joblist.array_progress(tasks)
  checks = [f for j in tasks for f in (j.checks or [])]
  return {"key": "group|" + key, "kind": "array", "array": key, "open": opened, "under": False,
          "jobid": [{"t": f"{key}_[{joblist.array_ids(key, tasks)}] {len(tasks)} tasks", "c": STYLE_CLASS["bold"], "i": symbol("array")}],
          "name": tasks[0].rec["JobName"], "category": parts(cells["category"]), "user": cells["user"],
          "state": badges(joblist.mixed_state_parts(tasks)),
          "progress": (progress[0] / progress[1] if progress[1] else 0.0) if progress else None, "progress_spin": False, "progress_run": False,
          "eta_now": [], "eta_now_spin": False, "nodes": cells["nodes"], "time": "", "start": cells["start"], "end": cells["end"],
          "checks": parts(joblist.checks_parts(checks)), "checks_spin": False,
          "err": parts([(f"! {cells['errors']}", "bold red")]) if cells["errors"] else [], "err_spin": False,
          "cmd": tasks[0].command[:150], "cmd_spin": False}


class JobList:
  """A tab's job list, as one browser shows it"""

  def __init__(self, panel):
    from nicegui import ui
    self.panel, self.core, self.uid = panel, panel.view.core, panel.uid
    self.client = panel.view.client
    cluster = self.cluster()
    self.sort = ("jobid", True)
    self.filter = ""
    self.problems = False
    self.marked = set()
    self.centred = False # (not connected, no jobs: the panel's Connect in place of the table)
    self.custom_chosen = False # ("custom …" chosen in this browser, nothing typed yet: kept until the tab's value changes)
    self.since_shown = None
    self.expanded = set()
    self.collapse = bool(getattr(getattr(cluster, "view", None), "collapse_arrays", True)) # (from the tab's saved value)
    self.keys = []
    self.shown_rows = None
    self.shown_columns = None
    self.shown_at = time.time()
    self.in_sight = (0, 60) # the rows this page shows (first, last): until it is scrolled, the first ones
    self.on_open = None # fn(row) when a row is opened (the job, the array)
    self.on_screen = True # its subtab and its tab are shown in this page (shown_changed)
    self.dirty = False    # it changed while hidden: drawn when it is shown again
    self.unfolded = False # (on a phone: what says which jobs are listed is shown, beside the filter)
    with ui.column().classes("w-full gap-1") as self.box:
      with ui.column().classes("slurp-panel w-full gap-1"): # (its controls and its status, on a panel)
        with ui.row().classes("items-center gap-2 w-full slurp-controls") as self.controls: # (slurp-fold: on a phone folded away)
          self.reload_button = ui.button("Reload", icon=theme.icon("reload"), on_click=self.reload_or_abort).props("no-caps dense").classes("q-px-sm")
          pull.reloads(self.reload_button, self.pulled)
          ui.label("finished since").classes("slurp-fold")
          self.since = ui.select({v: label for label, v in joblist.SINCE_CHOICES}, value="1d", on_change=self.since_chosen) \
            .props("dense options-dense").classes("w-32 slurp-fold").tooltip("also list the jobs that finished within this time")
          self.since_custom = ui.input(placeholder="e.g. 3d12h").props("dense").classes("w-28 slurp-fold") \
            .tooltip("s, m, h, d, w, mo, y, combined (1d12h); Enter: load")
          self.since_custom.on("keydown.enter", self.since_typed)
          self.scope = ui.select({"me": "my jobs", "all": "all my accounts"}, value="me", on_change=self.scope_chosen) \
            .props("dense options-dense").classes("w-44 slurp-fold") \
            .tooltip("whose jobs are listed: yours, or those of one or all of your Slurm accounts")
          self.group = ui.switch("group arrays", value=self.collapse, on_change=self.group_changed).props("dense").classes("slurp-fold") \
            .tooltip("big arrays as one row (on) or every task individually (off)")
          with ui.input(placeholder="filter jobs by name, command, ID, state, user, account, "
                        "path, category… (cat:a/b: only that category)", on_change=self.filter_changed) \
              .props("dense outlined clearable debounce=300").classes("w-96 slurp-filter") as self.filter_input: # (the TUI's words; the list filtered once the typing paused)
            with self.filter_input.add_slot("prepend"):
              ui.icon(symbol("filter"), size="18px")
          self.fold_button = ui.button(icon="sym_o_tune", on_click=self.fold, color=None) \
            .props(f'flat dense aria-label="{FOLD}" aria-expanded=false data-testid="jobs-fold"').classes("slurp-narrow")
          self.problems_box = ui.chip("Only problems", icon=theme.icon("failed"), color=None, selectable=True,
                                      on_selection_change=self.problems_changed).classes("slurp-chip slurp-fold").props("dense clickable") \
            .tooltip("only the jobs whose checks found errors or warnings")
          self.categorize_button = ui.button("Categorize…", on_click=self.categorize).props("no-caps dense flat")
          ui.space()
          ui.button("New job script…", icon=theme.icon("new_script"), on_click=self.new_script).props('no-caps dense flat data-testid="new-script"').classes("slurp-wide") \
            .tooltip("a commented job script with the cluster's numbers, written to a file and opened in the script view")
          self.countdown = ui.button("", icon=theme.icon("reload"), on_click=self.toggle_auto_refresh).props("flat dense no-caps").classes("slurp-countdown") \
            .tooltip("the next automatic refresh of this view (a click: automatic refreshing off, or on again)")
          self.loads = ui.label("").classes("text-amber-9 slurp-narrow slurp-loads") # (a phone's self.load, beside Abort: under the status it moved the list down)
          help_button("MainScreen")
        with ui.row().classes("items-center gap-2 w-full"):
          self.stale = ui.label("").classes("text-amber-9 text-weight-bold")
          self.status = ui.label("").props('data-testid="status"')
          ui.space()
          self.load_spin = ui.spinner(size="1em").props('data-testid="load-spin"').classes("slurp-wide") # (while the list loads)
          self.load_spin.visible = False
          self.load = ui.label("").classes("text-amber-9 slurp-wide")
      # (an empty state, as the page's without tabs: an icon, what it is, Reload)
      with ui.column().classes("w-full items-center q-pa-xl gap-2 text-center").props('data-testid="no-slurm"') as self.no_slurm_box:
        ui.icon(theme.icon("cluster"), size="48px").classes("text-grey-6")
        self.no_slurm = ui.markdown("").classes("text-grey-7").style("max-width: 60ch")
        for words, where in (("**Reload** looks again", "slurp-no-finger"), ("Pull down to look again", "slurp-finger")): # (web/pull.py)
          ui.markdown(f"{words} (e.g. after module load slurm).").classes(f"text-grey-7 {where}")
        pull.reloads(ui.button("Reload", icon=theme.icon("reload"), on_click=busy_click(self.reload_or_abort)).props("no-caps unelevated color=primary"), self.pulled)
      self.no_slurm_box.visible = False # (until the list says there is no Slurm)
      with ui.column().classes("w-full gap-2 q-pa-sm").props('data-testid="jobs-skeleton"') as self.skeleton: # (the first load: rows to come)
        for width in (100, 92, 97, 85, 95, 88):
          ui.skeleton("text", height="18px").style(f"width: {width}%")
      self.skeleton.visible = False
      self.table = ui.table(columns=[], rows=[], row_key="key", selection="multiple", pagination={"rowsPerPage": 0},
                            on_select=lambda e: self.marks_changed()) \
        .classes("w-full slurp-rows").props('flat dense virtual-scroll hide-bottom table-style="max-height: calc(100dvh - 230px)"')
    for key in ("category", "state", "eta_now", "checks", "err"):
      self.table.add_slot(f"body-cell-{key}", PARTS_CELL)
    for key in ("cmd",):
      self.table.add_slot(f"body-cell-{key}", TEXT_CELL)
    self.table.add_slot("body-cell-jobid", JOBID_CELL)
    self.table.add_slot("body-cell-progress", PROGRESS_CELL)
    self.table.add_slot("header-cell", HEADER_CELL)
    self.table.on("sort", lambda e: self.sort_by(e.args))
    self.table.on("toggle", lambda e: self.toggle(e.args))
    self.table.on("virtualScroll", self.scrolled, args=["from", "to"], throttle=0.3)
    self.table.on("rowClick", lambda e: self.opened(e.args[1] if len(e.args) > 1 else None))
    panel.view.hub.subscribe(self.client, self.uid, "jobs", lambda _: self.refresh())
    with self.box:
      ui.timer(1.0, self.tick)
    self.refresh()

  def cluster(self):
    return self.core.cluster(self.uid)

  # ---- the rows
  def shown_changed(self, shown):
    """Its subtab or its tab was shown or hidden in this page: what changed meanwhile is drawn now"""
    self.on_screen = shown
    if shown and self.dirty:
      self.refresh()

  def refresh(self):
    """The list drawn again from the tab's jobs (they changed, or this view's sort, filter, marks, arrays); while it is
    hidden only marked, drawn when it is shown (shown_changed)"""
    cluster = self.cluster()
    if cluster is None:
      return
    if not self.on_screen:
      self.dirty = True
      return
    self.dirty = False
    all_jobs = list(cluster.jobs.values())
    store = cluster.categories
    columns = joblist.visible_columns(all_jobs, store, cluster.scope)
    keys = [k for k, _ in columns]
    self.sort = joblist.sort_for(keys, *self.sort)
    listed, hidden = joblist.select_jobs(all_jobs, store, self.filter, self.problems)
    self.marked = joblist.known_marks(self.marked, all_jobs)
    ordered = sorted(listed, key=joblist.SORT_KEYS[self.sort[0]], reverse=self.sort[1])
    rows = []
    try:
      items = list(collapse_arrays(ordered, self.expanded, COLLAPSE_MIN)) if self.collapse else ordered
    except Exception: # the list must show in any case: then without collapsed arrays
      items = ordered
    groups = {item[0] for item in items if isinstance(item, tuple)}
    for item in items:
      if isinstance(item, tuple):
        rows.append(array_row(item[0], item[1], item[0] in self.expanded))
      else:
        under = bool(groups) and item.jid.partition("_")[0] in groups and array_task_id(item) is not None
        rows.append(job_row(item, cluster, under))
    self.keys = keys
    columns = [{"name": k, "label": joblist.header_label(k, label, *self.sort), "field": k, "align": "left"} for k, label in columns]
    columns = theme.row_classes(columns, "name", "state", more=("nodes", "start", "end", "cmd"), shown=self.sort[0], last=("cmd",), soft=("category",), tail=("time",))
    if columns != self.shown_columns: # (sent to the browser only when they changed)
      self.table.columns = self.shown_columns = columns
      theme.row_height(self.table, 84 if self.sort[0] == "cmd" else 62) # (sorted by Command: its line under the two)
    if rows != self.shown_rows:
      self.table.rows = self.shown_rows = rows
      self.table.selected = [r for r in rows if r["key"] in self.marked]
    self.status.text = joblist.summary(cluster, all_jobs, listed, hidden, self.filter, self.problems, self.marked, HINTS)
    self.show_controls(cluster)

  def refresh_status(self):
    """The status line and the controls again (the tab's connection changed; the rows did not)"""
    cluster = self.cluster()
    if cluster is None:
      return
    all_jobs = list(cluster.jobs.values())
    listed, hidden = joblist.select_jobs(all_jobs, cluster.categories, self.filter, self.problems)
    self.status.text = joblist.summary(cluster, all_jobs, listed, hidden, self.filter, self.problems, self.marked, HINTS)
    self.show_controls(cluster)

  def show_controls(self, cluster):
    from nicegui import ui # noqa: F401 (NiceGUI is imported by then)
    loading = cluster.loader is not None
    self.reload_button.text = "Abort" if loading else "Reload"
    self.reload_button.props(f'icon={theme.icon("cancel_job" if loading else "reload")}')
    self.reload_button.props("color=negative" if loading else "color=primary")
    self.reload_button.classes(**{"add" if loading else "remove": "slurp-aborts"}) # (Abort is there on a phone too: web/narrow.py)
    since = cluster.since_value
    if since != self.since_shown: # (changed, by any view: shown as it is now; "custom …" chosen here goes)
      self.since_shown, self.custom_chosen = since, False
      if since not in PRESETS:
        self.since_custom.value = since
    custom = self.custom_chosen or since not in PRESETS
    self.since.set_value("custom" if custom else since)
    self.since_custom.visible = custom
    options = {"me": "my jobs", **{a: f"account {a}" for a in cluster.accounts or ()}, "all": "all my accounts"}
    if cluster.scope not in options:
      options = {**{k: v for k, v in options.items() if k != "all"}, cluster.scope: f"account {cluster.scope}", "all": "all my accounts"}
    if self.scope.options != options:
      self.scope.set_options(options, value=cluster.scope)
    elif self.scope.value != cluster.scope:
      self.scope.set_value(cluster.scope)
    self.categorize_button.visible = bool(self.marked)
    usual = cluster.scope == "me" and since == ClusterState.since_value and self.collapse
    self.fold_button.props(remove="color") if usual else self.fold_button.props("color=primary") # (what is folded lists others than usual)
    where = cluster.destination or "the machine slurp runs on" # (as the terminal says it: "this machine" would be the browser's computer in a page)
    no_slurm = cluster.no_slurm
    self.no_slurm.content = (f"**No Slurm on {where}**\n\nsqueue is not found there, so there are "
                             "no jobs to list." if no_slurm else "")
    self.no_slurm_box.visible = no_slurm and not self.centred
    self.table.visible = not no_slurm and not self.centred
    self.tick()

  def tick(self):
    """Each second: the countdown (and the refresh when it is due), the load's seconds, whether the list is outdated"""
    cluster = self.cluster()
    if cluster is None or not self.box.visible or not self.panel.box.visible or away(self.client):
      return
    stale = joblist.stale_text(cluster, HINTS)
    self.stale.text = stale or ""
    self.load.text = joblist.load_text(cluster, "", HINTS)
    self.loads.text = joblist.load_text(cluster, "", HINTS | {"abort": ""})
    loading = cluster.loader is not None
    first = loading and cluster.updated is None and not cluster.jobs and not cluster.no_slurm
    if self.skeleton.visible != first: # (nothing loaded yet: grey rows where the jobs will be)
      self.skeleton.visible = first
    if self.load_spin.visible != loading: # (a load runs: a spinner, the table's bar; its rows stay)
      self.load_spin.visible = loading
      if loading:
        self.table.props("loading")
      else:
        self.table.props(remove="loading")
    on, every = joblist.auto_refresh(), joblist.refresh_seconds()
    last = cluster.updated.timestamp() if cluster.updated else self.shown_at # (from the tab's last load, any view's)
    now = time.time()
    waits = joblist.refresh_waits(cluster)
    due = last + every - now <= 0
    if on and due and waits is None:
      from nicegui import background_tasks
      background_tasks.create(self.core.refresh_due(self.uid), name="job list refresh")
    theme.show_countdown(self.countdown, on, every, last, now, waits if due else None)

    self.want_scripts(cluster)

  def scrolled(self, e):
    if isinstance(e.args, dict) and e.args.get("to") is not None:
      self.in_sight = (int(e.args.get("from") or 0), int(e.args["to"]))

  def want_scripts(self, cluster):
    """The batch scripts of the rows in sight, where they are not here yet (they tell the job's command and are checked);
    all of the user's while what is listed, or its order, depends on them"""
    if not cluster.scriptless or cluster.loader is not None or not self.on_screen:
      return
    if self.problems or self.filter or self.sort[0] in ("cmd", "checks"):
      ids = list(cluster.scriptless)
    else:
      first, last = self.in_sight
      ids = [i for row in (self.shown_rows or [])[first:last + 1] if (i := joblist.script_id_of(row["key"])) in cluster.scriptless]
    if ids:
      from nicegui import background_tasks
      background_tasks.create(self.core.fetch_scripts(self.uid, list(dict.fromkeys(ids))), name="batch scripts of the jobs shown")

  # ---- this browser's view of it
  def fold(self):
    """On a phone: what says which jobs are listed (finished since, whose, arrays, only problems) shown under the filter, or
    folded away again"""
    self.unfolded = not self.unfolded
    self.controls.classes(toggle="slurp-open")
    self.fold_button.props(f"aria-expanded={'true' if self.unfolded else 'false'}")

  def sort_by(self, key):
    self.sort = joblist.next_sort(key, *self.sort)
    self.refresh()

  def toggle(self, array):
    self.expanded.symmetric_difference_update({array})
    self.refresh()

  def group_changed(self, e):
    self.collapse = bool(e.value)
    self.refresh()

  def filter_changed(self, e):
    self.filter = e.value or ""
    self.refresh()

  def problems_changed(self, e):
    self.problems = bool(e.value)
    self.refresh()

  def marks_changed(self):
    shown = {r["key"] for r in self.table.rows}
    self.marked = {r["key"] for r in self.table.selected} | (self.marked - shown) # (those the filter hides stay marked)
    self.refresh_status()

  def opened(self, row):
    if row and self.on_open is not None:
      self.on_open(row)

  # ---- the tab's list (shared)
  async def reload_or_abort(self):
    cluster = self.cluster()
    if cluster is not None and cluster.loader is not None:
      aborted = await self.core.abort(self.uid)
      if aborted is not None:
        toast(self.ABORTED[aborted], caption=cluster.name)
      return
    self.say(await self.core.reload(self.uid))

  async def pulled(self):
    """Pulled down (web/pull.py): Reload, never Abort: a load that runs is waited for. It ends once the new list is there
    (what the files of the jobs say comes after that), or with these if they are being read already"""
    cluster = self.cluster()
    if cluster is None:
      return
    files = cluster.loader is not None and cluster.listed
    if cluster.loader is None:
      self.say(await self.core.reload(self.uid))
    await settled(lambda: cluster.loader is None or cluster.listed and not files, pull.LONGEST)

  ABORTED = {"files": "reading the files of the jobs aborted: commands, error files and progress of the new jobs are missing",
             "list": "loading aborted: the list is the one loaded before"}

  async def since_chosen(self, e):
    """A choice of 'finished since': a preset loads at once; "custom …" shows the field (with the value now: off
    empty, as the TUI's), kept in this browser until a value is typed or the tab's changes"""
    cluster = self.cluster()
    if cluster is None or e.value is None:
      return
    if e.value == "custom":
      if not self.custom_chosen and cluster.since_value in PRESETS:
        self.custom_chosen = True
        self.since_custom.value = "" if cluster.since_value == "off" else cluster.since_value
      self.since_custom.visible = True
      return
    self.custom_chosen = False
    self.since_custom.visible = False
    if e.value != cluster.since_value:
      self.say(await self.core.set_since(self.uid, e.value))

  async def since_typed(self):
    from ..cluster.slurm import parse_duration
    value = (self.since_custom.value or "").strip()
    if value.lower() not in ("", "0", "off", "no", "none"):
      try:
        parse_duration(value)
      except Exception as e:
        toast(str(e), type="negative")
        return
    self.custom_chosen = False # (shown as the tab's value once it is set: a preset's value as that preset)
    self.say(await self.core.set_since(self.uid, value or "off"))
    cluster = self.cluster()
    if cluster is not None:
      self.show_controls(cluster)

  async def scope_chosen(self, e):
    cluster = self.cluster()
    if cluster is None or e.value in (None, cluster.scope):
      return
    self.say(await self.core.set_scope(self.uid, e.value))

  def say(self, why):
    """Why the tab's list does not load now (not connected), if it does not"""
    cluster = self.cluster()
    if why:
      toast(why, type="warning", caption=cluster.name if cluster is not None else None)

  async def toggle_auto_refresh(self):
    on = not joblist.auto_refresh()
    await self.core.set_auto_refresh(on)
    toast(f"automatic refreshing {'on: every ' + str(joblist.refresh_seconds()) + ' s' if on else 'off (reload this view by hand)'}", timeout=4000)
    self.tick()

  async def categorize(self):
    """Categorize… (the TUI's c): this browser's marked rows (an array's row: the whole array) in a category, or out
    of theirs; the marks go then"""
    from .. import jobactions
    from .job_actions import categorize_jobs, clear_marks, tell
    cluster = self.cluster()
    if cluster is None:
      return
    jids = jobactions.category_targets(self.marked)
    if not jids:
      tell("no job here to categorize", "warning", cluster.name)
      return
    await categorize_jobs(self.core, self.uid, cluster, jids, jobactions.marked_arrays(self.marked), after=lambda: clear_marks(self))

  async def new_script(self):
    """New job script… (the TUI's n of the job list): its dialog for this tab (web/newscript.py)"""
    from .newscript import open_new_script
    await open_new_script(self.panel)
