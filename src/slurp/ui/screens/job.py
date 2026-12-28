"""The job window"""

import os
import shlex
import subprocess
import time
import weakref

from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.coordinate import Coordinate
from textual.css.query import NoMatches
from textual.widgets import Button, DataTable, Input, Label, Markdown, OptionList, ProgressBar, Select, Static
from textual.widgets.option_list import Option
from textual.worker import get_current_worker


from ...state import PRESETS
from ...cluster.remote import cluster_work, in_background, run, run_cmd, SLURM_ENV, start_worker, tab_name
from ...cluster.jobs import (
  annotate, array_ids_not_running_or_completed, array_task_id, array_task_states, compress_array_ids, expand_array_spec, FAILED_JOB_STATES, guess_array_progress, load_jobs, original_array_spec, original_submission, output_progress, PROGRESS, progress_path, progress_pattern, progress_state, record_progress, restart_args, set_array_pattern, set_progress_file, with_array_spec
)
from ...cluster.details import (
  load_details, MEMORY_EVERY, memory_watch, record_memory, run_on_nodes, sacct_all
)
from ...cluster.paths import job_vars
from ...resources import icons
from ..widgets import ClickTable, state_text, TimePlot
from .dialogs import RestartScreen, RunArrayScreen
from .base import SplitScreen
from .files import FilePickScreen, FileScreen, open_path
from .links import ShellChoiceScreen
from .checks import FindingsView
from ..notes import open_link, show_notes
from ...checks import engine as checks

from ...jobview import (CPU_SOURCES, STEP_COLUMNS, cpu_memory_text, details_rows, file_entry, gpu_memory_text, memory_text, # noqa: F401
                        node_hours_parts, step_rows, step_text)
from ...cancel import answer_note, step_cancel_plan, step_cancellable
from ... import jobprogress # (the progress, the memory, Run on the nodes: as the web UI's)
from ...diagnostics import PLOTS, last_measured, memory_row, plot_points, plot_text, watch_status
from ...jobnodes import output_title, running_text, why_not_run

def node_hours_text(job):
  """The node hours a job used (jobview.node_hours_parts)"""
  return Text.assemble(*node_hours_parts(job))

def parts_text(parts, actions):
  """Text of jobview's parts; a link: underlined, a click runs its action (actions: target -> the action)"""
  out = Text()
  for part in parts:
    if len(part) == 3:
      text, _, target = part
      kind, _, arg = target.partition(":")
      action = actions.get(kind)
      out.append(text, style=Style(underline=True) + Style.from_meta({"@click": action.format(arg)}) if action else None)
    else:
      out.append(part[0], style=part[1] or None)
  return out

def progress_preview(path, tail):
  """What the progress of a file would be (the file chooser's preview: jobprogress's, the web UI's too)"""
  parts = jobprogress.preview_parts(path, tail)
  return Text(*parts[0]) if len(parts) == 1 else Text.assemble(*parts)

OPEN = weakref.WeakSet() # the job windows open (the app redraws those of a tab when its categories change)

def categories_changed(cluster):
  """A tab's categories changed (a job's notes, category, why it was cancelled: also from a browser): its job windows
  show them at once, not with their next reload"""
  for screen in list(OPEN):
    if screen.checks_tab is cluster and screen.is_attached:
      try:
        screen.show_job()
        screen.show_notes()
      except NoMatches: # (closed, Textual takes it apart: still attached, its widgets already gone)
        pass


class JobScreen(SplitScreen):
  """Details, files and steps of one job, commands on its nodes"""
  SHOW_BACK = True
  BINDINGS = [
    Binding("escape,backspace", "back", "Back"),
    Binding("r", "reload", "Reload"),
    Binding("s", "shell", "Shell on node"),
    Binding("c", "categorize", "Categorize"),
    Binding("o", "notes", "Notes"),
    Binding("x", "cancel_step", "Cancel step"),
  ]

  def __init__(self, job):
    super().__init__()
    self.job = job
    self.details = {"files": [], "sstat": {}, "nodes": []}

  def compose_left(self):
    with Horizontal(id="job-actions"):
      yield Button(icons.label("reload", "Reload"), id="reload-job", compact=True,
                   tooltip="the job's state, times, files and progress again (r)")
      yield Button(icons.label("cancel_job", "Cancel job"), id="cancel-job", variant="error", compact=True)
      yield Button(icons.label("restart", "Restart job"), id="restart-job", variant="primary", compact=True)
      yield Button(icons.label("restart", "Run array"), id="run-array", tooltip="submit the array again with another range", compact=True)
      yield Button(icons.label("array", "Array"), id="array-window", tooltip="all tasks of the array by state, to copy or cancel", compact=True)
      yield Button(icons.label("shell", "Shell…"), id="shell", compact=True,
                   tooltip="an interactive shell on a node of the job (you choose the node), in slurp or your own terminal (s)")
      yield Button("Notes…", id="job-notes-edit", compact=True, tooltip="notes of the job, in Markdown (o)")
    with VerticalScroll(id="details"):
      yield Static(id="info")
      with Vertical(id="job-notes-box", classes="-empty"):
        yield Markdown(id="job-notes", open_links=False)
      with Horizontal(id="checks-bar"):
        yield Label(icons.label("check", "Checks"), classes="section")
        yield Button(icons.label("check", "Check"), id="checks-run", compact=True,
                     tooltip="all checks of the script and the job: the record, paths, quota and logs, then the script's "
                             "environment (its setup replayed after a fresh login, the programs' libraries)")
        yield Button("Placement", id="checks-placement", compact=True,
                     tooltip="where the tasks and threads of the running job are: cores, NUMA domains, GPUs")
        yield Button("Fixed copy…", id="checks-fix", compact=True,
                     tooltip="the fixes that are safe to make, in a copy of the script next to the job (then Submit there)")
        yield Button("What changed", id="checks-changed", compact=True,
                     tooltip="the script and the command line, compared with the last run of this job that worked")
        yield Button("Rule catalogue", id="checks-catalogue", compact=True)
      yield FindingsView(id="job-checks")
      yield Label(icons.label("health", "Diagnostics"), id="diagnostics-title", classes="section")
      with Horizontal(id="memory-controls"):
        yield Button(icons.label("health", "Query runtime diagnostics…"), id="diagnostics", variant="primary", compact=True,
                     tooltip="on a node of the job (or all): memory, CPU and GPU use and load, I/O, local disks, its busiest processes")
        yield Label("CPU:")
        yield Static(id="memory-cpu", markup=False)
        yield Label("GPU:")
        yield Static(id="memory-gpu", markup=False)
      with Vertical(id="memory-watch"):
        with Horizontal(id="memory-watch-bar"):
          yield Select(MEMORY_EVERY, value=0, allow_blank=False, id="memory-every",
                       tooltip="query the memory again and again; every query is kept and written to a file", compact=True)
          yield Static(id="memory-watch-status")
        size = lambda v: memory_text(v, "%.3g")
        for key, label, _, color in PLOTS: # (CPU, GPU)
          with Horizontal(classes="memory-plot"):
            yield Label(label, classes="memory-plot-label")
            yield TimePlot(color=color, fmt=size, id=f"spark-{key}")
            yield Static(id=f"spark-{key}-text", classes="memory-plot-text")
      with Vertical(id="job-progress"):
        yield Label(icons.label("progress", "Progress"), classes="section")
        with Horizontal(id="progress-top"):
          yield ProgressBar(total=1, show_eta=False, id="progress-bar")
          yield Button("Progress file…", id="progress-file", compact=True,
                       tooltip="choose the (log) file checked for n/N or M% lines, for this job")
          yield Button("Use stdout", id="progress-stdout", compact=True)
          yield Button("?", id="progress-help", compact=True,
                       tooltip="what the progress is, what it needs (a file with progress lines), how the estimates are made")
        yield Static(id="progress-line", markup=False)
        yield Static(id="progress-age")
      yield Label(icons.label("folder", "Files"), classes="section")
      yield OptionList(Option("loading ...", disabled=True), id="files")
      yield Label(icons.label("steps", "Steps"), classes="section")
      yield ClickTable(id="steps", cursor_type="row", zebra_stripes=True)
      with Vertical(id="nodes"):
        yield Label("Run on the nodes of the job", classes="section")
        with Horizontal(id="nodebar"):
          yield Input(id="cmd", placeholder="command, e.g. nvidia-smi", compact=True)
          yield Select([], id="node", prompt="all nodes", allow_blank=True, compact=True)
          yield Button("Run", id="run", variant="primary", compact=True)
        with Horizontal(id="presets"):
          for i, name in enumerate(PRESETS):
            yield Button(name, id=f"preset{i}", classes="preset", compact=True)

  def on_mount(self):
    self.sub_title = f"Jobs › {self.job.jid}"
    table = self.query_one("#steps", ClickTable)
    for key, label in STEP_COLUMNS:
      table.add_column(label, key=key)
      if key == "state": # (beside it: a click on it cancels a step that runs)
        table.add_column("", key="cancel")
    self.memory = memory_watch(self.job.jid, self.job)
    OPEN.add(self)
    self.show_job()
    self.query_one("#files").focus()
    self.load()
    self.run_checks()
    self.set_interval(self.PROGRESS_EVERY, self.refresh_progress)
    self.show_last_memory()
    self.query_one("#memory-every", Select).value = self.every_known = self.memory["every"]
    self.set_interval(1, self.show_memory_watch)
    self.show_memory_watch()
    self.set_interval(1, self.show_progress_age)

  def show_job(self):
    job = self.job
    self.query_one("#cancel-job", Button).disabled = not (job.queued or job.running)
    self.query_one("#restart-job", Button).disabled = restart_args(job) is None
    self.query_one("#run-array", Button).display = array_task_id(job) is not None and restart_args(job) is not None
    self.query_one("#array-window", Button).display = array_task_id(job) is not None
    self.query_one("#shell", Button).display = job.running
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold")
    grid.add_column()
    store = self.app.cluster.categories if self.app.clusters else None
    category = store.category_of(job.jid) if store else ""
    cancelled = store.cancel_reason_of(job.jid) if store else None
    actions = {"array": "screen.open_array_window", "category": "screen.open_category", "job": "app.open_job('{}')",
               "guides": "app.guides('{}')"}
    for key, val in details_rows(job, category, cancelled): # (jobview: the same rows as the web UI's)
      if key == "State": # (with the state's icon in front, as everywhere in the TUI)
        text = state_text(job.state)
        text.append_text(parts_text(val[1:], actions))
        val = text
      elif isinstance(val, list):
        val = parts_text(val, actions)
      grid.add_row(key, val)
    self.query_one("#info", Static).update(grid)
    self.show_notes()
    # (a job that ended: the last query of its memory, when one was made)
    self.query_one("#memory-controls", Horizontal).display = job.running or bool(self.memory.get("last"))
    self.show_diagnostics_title()
    self.query_one("#diagnostics", Button).display = job.running
    if not job.running:
      self.show_last_memory()
    self.show_progress()
    self.query_one("#nodes").display = job.running
    self.query_one("#checks-placement", Button).display = job.running
    state = job.state.split()[0].rstrip("+") if job.state else ""
    self.query_one("#checks-changed", Button).display = not job.queued and state in FAILED_JOB_STATES
    self.show_steps()

  PROGRESS_EVERY = jobprogress.PROGRESS_EVERY # seconds between reads of the progress of a running job
  progress_at = None  # time.monotonic() of the last read
  progress_reading = False

  def show_progress(self):
    chosen = PROGRESS.get((tab_name(), self.job.jid), {}).get("file")
    view = jobprogress.progress_view(self.job, chosen) # (the same as the web UI's)
    self.query_one("#progress-stdout", Button).display = bool(chosen)
    self.query_one("#job-progress", Vertical).display = view is not None
    if view is not None:
      self.query_one("#progress-file", Button).display = view["file"]
      bar = view["bar"]
      self.query_one("#progress-bar", ProgressBar).update(**{"total": None} if bar is None else {"total": bar[0], "progress": bar[1]})
      self.query_one("#progress-line", Static).update(view["line"])
    self.show_progress_age()

  def show_progress_age(self):
    """When the progress was read (counting up), and how often"""
    age = self.query_one("#progress-age", Static)
    age.display = self.job.running
    if self.job.running:
      ago = None if self.progress_at is None else time.monotonic() - self.progress_at
      age.update(Text(jobprogress.progress_age_text(self.PROGRESS_EVERY, ago, self.progress_reading), style="dim"))

  def refresh_progress(self):
    """Read the progress of a running job again (in the background)"""
    if not self.job.running or self.progress_reading:
      return
    self.progress_reading = True
    job = self.job
    def read():
      return record_progress(job, output_progress(progress_path(job), job=job))
    def got(progress):
      self.progress_reading = False
      self.progress_at = time.monotonic()
      if job is self.job:
        self.job.progress = progress
        self.show_progress()
    in_background(self, read, got, group="progress")
    self.show_progress_age()

  def progress_text(self, job, progress, chosen):
    """The progress line (jobprogress.progress_text)"""
    return jobprogress.progress_text(job, progress, chosen)

  @on(Button.Pressed, "#progress-help")
  def progress_help(self, event):
    event.stop()
    from .help import progress_help_markdown, ViewHelpScreen
    self.app.push_screen(ViewHelpScreen(progress_help_markdown()))

  @on(Button.Pressed, "#progress-file")
  def choose_progress_file(self, event):
    event.stop()
    state = progress_state(self.job.jid)
    start = os.path.dirname(state["file"] or self.job.stdout_path() or "") or self.job.rec.get("WorkDir") or "/"
    def picked(path):
      if not path:
        return
      set_progress_file(self.job.jid, path)
      self.guess_array(path)
      self.notify(f"progress of job {self.job.jid} from {path}", timeout=4)
      self.load()
    self.app.push_screen(FilePickScreen(f"The progress file of job {self.job.jid}: the file its progress (n/N or M%) is "
                                        "read from", start, describe=progress_preview, chosen=state["file"] or ""), picked)

  def guess_array(self, path):
    """For an array task: the progress files of the other tasks, from the name of the file chosen for this one"""
    task = array_task_id(self.job)
    if task is None:
      return
    array_id = self.job.jid.partition("_")[0]
    pattern = progress_pattern(path, task, self.job.rec.get("JobIDRaw", ""))
    if pattern is None:
      self.notify(jobprogress.no_pattern_text(path, task), severity="warning", timeout=8)
      return
    set_array_pattern(array_id, pattern)
    tasks, running = jobprogress.other_tasks(self.job, self.app.jobs.values())
    def guessed(found):
      if found is None:
        return
      self.notify(jobprogress.guessed_text(array_id, len(found), len(running), len(tasks)), timeout=8)
    in_background(self, lambda: guess_array_progress(running), guessed, group="guess-array")

  @on(Button.Pressed, "#progress-stdout")
  def progress_from_stdout(self, event):
    event.stop()
    set_progress_file(self.job.jid, None)
    self.load()

  def show_steps(self):
    table = self.query_one("#steps", ClickTable)
    at = self.step_at_cursor()
    table.clear()
    for row in step_rows(self.job, self.details["sstat"]): # (jobview: the same as the web UI's)
      cells = []
      for key, _ in STEP_COLUMNS:
        cells.append(state_text(row[key]) if key == "state" and row["key"] else row[key])
        if key == "state":
          cells.append(Text(icons.label("cancel_job", "Cancel"), style="bold red") if row["cancel"] else "")
      table.add_row(*cells, key=row["key"] or None)
    if at is not None and at["JobID"] in table.rows: # (a reload leaves the cursor on its step)
      table.move_cursor(row=table.get_row_index(at["JobID"]), scroll=False)
    self.refresh_bindings() # (x: while a step can be cancelled)

  def step_at_cursor(self):
    """The step under the cursor of the steps' table (None: there is none)"""
    table = self.query_one("#steps", ClickTable)
    if not table.is_valid_row_index(table.cursor_row):
      return None
    key = table.coordinate_to_cell_key(Coordinate(table.cursor_row, 0)).row_key.value
    return next((s for s in self.job.steps if s["JobID"] == key), None)

  def show_files(self):
    files = self.query_one("#files", OptionList)
    files.clear_options()
    for i, e in enumerate(self.details["files"]):
      entry = file_entry(e, self.job) # (jobview: the same as the web UI's)
      prompt = Text()
      if icons.icon(entry["icon"]):
        prompt.append(icons.icon(entry["icon"]) + " ")
      prompt.append(f"{entry['kind']:<10} ", style="bold")
      prompt.append(entry["label"], style="" if entry["openable"] else "dim")
      if entry["note"]:
        prompt.append(f"  {entry['note']}", style="dim")
      if entry["error"]:
        prompt.append("  !", style="bold red")
      files.add_option(Option(prompt, id=str(i), disabled=not entry["openable"]))
    if self.details["nodes"]:
      self.query_one("#node", Select).set_options([(n, n) for n in self.details["nodes"]])

  @cluster_work("details")
  def load(self, refresh_job=False):
    job = self.job
    try:
      if refresh_job:
        jobs = annotate(load_jobs(None, jids=[job.jid]))
        job = next((j for j in jobs if j.jid == job.jid), job)
      details = load_details(job)
    except BaseException: # (failed or aborted: the Reload button is back; the error is shown)
      self.app.call_from_thread(self.reload_done)
      raise
    if not get_current_worker().is_cancelled:
      self.app.call_from_thread(self.loaded, job, details)
    else:
      self.app.call_from_thread(self.reload_done)

  def reload_done(self):
    for button in self.query("#reload-job").results(Button):
      button.label, button.disabled = icons.label("reload", "Reload"), False

  def loaded(self, job, details):
    self.reload_done()
    self.job, self.details = job, details
    self.job.progress = details.get("progress")
    self.progress_at = time.monotonic()
    self.show_job()
    self.show_files()
    self.app.show_warnings()

  # ---- checks
  check_context = None
  live = None     # the result of Placement
  checks_tab = None    # the job's tab (shown when the window opened): its checks are shared there
  checks_end = None    # ends hearing the checks of the job that other views make

  def run_checks(self):
    from ...findings import CHECKING, listen
    if self.checks_tab is None and self.app.clusters:
      self.checks_tab = self.app.cluster
      self.checks_end = listen(self.checks_tab.uid, self.job.jid, self.checks_shared)
    view = self.query_one("#job-checks", FindingsView)
    view.busy(Text(CHECKING, style="dim"))
    self.check_worker(self.job, self.live)

  @cluster_work("checks")
  def check_worker(self, job, live):
    """All checks: the job, its script, paths, quota and logs (shown at once), then the script's environment replayed
    on the login node (seconds), added when done"""
    findings, ctx = checks.check_job(job, full=True, live=live)
    worker = get_current_worker()
    if worker.is_cancelled:
      return
    self.app.call_from_thread(self.checks_done, findings, ctx, ctx.script is not None)
    if ctx.script is None:
      return
    from ...checks.environment import replay_environment
    ctx.replay = replay_environment(ctx)
    findings = checks.run_rules(ctx)
    if not worker.is_cancelled:
      self.app.call_from_thread(self.checks_done, findings, ctx)

  def checks_done(self, findings, ctx, environment_follows=False):
    self.show_checks(findings, ctx, environment_follows)
    if self.checks_tab is not None: # (kept for the job's other views, and shown by those open: the browsers')
      from ...findings import Checked
      from ..webcore_checks import share_checks
      share_checks(self.app, self.checks_tab, self.job.jid, self.job, Checked(findings, ctx, environment_follows, by=id(self)))

  def show_checks(self, findings, ctx, environment_follows=False):
    from ...findings import checks_note
    self.check_context = ctx
    self.job.checks = findings
    self.query_one("#job-checks", FindingsView).show(findings, checks_note(ctx, environment_follows))

  def checks_shared(self, checked):
    """A check of this job by another view (a browser): shown, unless this window's own check runs (its result
    follows)"""
    if checked.by == id(self) or not self.is_attached:
      return
    if any(w.node is self and w.group == "checks" and w.is_running for w in self.app.workers):
      return
    self.show_checks(checked.findings, checked.ctx, checked.environment_follows)

  def on_unmount(self):
    OPEN.discard(self)
    if self.checks_end is not None:
      self.checks_end()

  @on(Button.Pressed, "#checks-run")
  def checks_run_pressed(self, event):
    event.stop()
    self.run_checks()

  @on(Button.Pressed, "#checks-catalogue")
  def checks_catalogue_pressed(self, event):
    event.stop()
    self.app.action_rule_catalogue("")

  def recheck(self):
    self.run_checks()

  @on(Button.Pressed, "#checks-fix")
  def checks_fix_pressed(self, event):
    event.stop()
    ctx = self.check_context
    if ctx is None or ctx.script is None:
      self.notify("no batch script known for this job", severity="warning")
      return
    from ...checks.fixes import apply_fixes, fixed_copy_paths
    from ...scriptview import cannot_copy
    from .checks import FixPreviewScreen
    from .script import write_fixed_copy
    base, target = fixed_copy_paths(self.job)
    if ctx.lacks: # (the file on disk, not read whole)
      self.notify(cannot_copy(base, ctx.lacks), severity="warning", timeout=10)
      return
    new, done = apply_fixes(ctx.script.text, self.job.checks or [])
    if not done:
      self.notify("none of the findings can be fixed automatically: see How to fix in each", timeout=6)
      return
    self.app.push_screen(FixPreviewScreen(base, target, ctx.script.text, new, done),
                         lambda ok: write_fixed_copy(self, target, new) if ok else None)

  @on(Button.Pressed, "#checks-changed")
  def checks_changed_pressed(self, event):
    event.stop()
    job = self.job
    def work():
      return checks.what_changed(job)
    def show(text):
      if text:
        self.app.push_screen(FileScreen([f"job {job.jid}", "what changed"], text=text))
    in_background(self, work, show, group="changed")

  @on(Button.Pressed, "#checks-placement")
  def checks_placement_pressed(self, event):
    event.stop()
    if not self.job.running:
      self.notify("the job is not running", severity="warning")
      return
    from .placement import PlacementScreen
    self.app.push_screen(PlacementScreen(self.job), self.placement_done)

  def placement_done(self, live):
    if live:
      self.live = live
      self.run_checks()

  @on(Button.Pressed, "#diagnostics")
  def diagnostics_pressed(self, event):
    event.stop()
    if not self.job.running:
      return
    nodes = list(self.details["nodes"] or [])
    if not nodes:
      self.notify("the nodes of the job are not known yet, try again in a moment", severity="warning")
      return
    from .diagnostics import ALL, DiagnosticsScreen, NodeChoiceScreen
    job = self.job
    def chosen(node):
      if node is None:
        return
      key = f"diagnostics {job.jid} {node or '*'}" # (a subtab of its own, one per job and node: again, it measures again)
      view = self.app.find_view(key)
      if view is not None:
        self.app.show_view(view)
        def again():
          for screen in self.app.screen_stack:
            if isinstance(screen, DiagnosticsScreen):
              screen.action_again()
        self.app.call_after_refresh(again)
        return
      self.app.in_new_subtab(lambda: self.app.open_window(
        DiagnosticsScreen(job, node, done=lambda result: self.diagnosed(node, result))), key=key)
    self.app.push_screen(NodeChoiceScreen(f"Runtime diagnostics of job {job.jid}: on which node?", nodes, ALL), chosen)

  def diagnosed(self, node, result):
    """The memory of a diagnostics query in the memory row (of all nodes: also kept as a measurement of the watch)"""
    if not self.is_mounted or "error" in result:
      return
    if not node:
      self.memory_loaded(result["memory"])
    else:
      self.show_memory_row(*memory_row(result["memory"], f"{node}: "))

  def show_memory_row(self, cpu, gpu):
    self.query_one("#memory-cpu", Static).update(cpu)
    self.query_one("#memory-gpu", Static).update(gpu)

  def show_last_memory(self):
    """The last query of the job's memory in the memory row, with its time (kept: also once the job has ended)"""
    last = self.memory.get("last")
    if not last:
      return
    self.show_memory_row(*memory_row(last, last_measured(last)))

  shown_samples = -1
  every_known = 0 # (the watch's interval as this window last showed or chose it)

  @on(Select.Changed, "#memory-every")
  def memory_every_changed(self, event):
    if event.value is Select.NULL or event.value == self.memory["every"]:
      return
    self.memory["every"], self.memory["misses"] = event.value, 0
    self.every_known = event.value
    self.memory["due"] = time.monotonic() # the first query now
    self.show_memory_watch()

  def show_memory_watch(self):
    """Status of the watch (samples, next query, the file) and the plots of CPU and GPU memory over time"""
    w = self.memory
    if w["every"] != self.every_known: # (the watch is shared: a browser changed it, or it stopped; its Changed returns at
      # once. Not whenever the menu differs: a choice whose Changed has not come yet was put back, whose Changed then
      # put the choice back, and so on, each a query at once)
      self.every_known = w["every"]
      self.query_one("#memory-every", Select).value = w["every"]
    self.query_one("#memory-watch").display = self.job.running or bool(w["samples"])
    self.show_diagnostics_title()
    samples = w["samples"]
    self.query_one("#memory-watch-status", Static).update(Text.assemble(*watch_status(w, time.monotonic())))
    if len(samples) == self.shown_samples:
      return
    self.shown_samples = len(samples)
    for key, _, index, _ in PLOTS: # (diagnostics: the same as the web UI's)
      points = plot_points(samples, index)
      self.query_one(f"#spark-{key}", TimePlot).set_data(points)
      self.query_one(f"#spark-{key}-text", Static).update(plot_text([v for _, v in points], self.job.running))

  def memory_loaded(self, result):
    if not self.is_mounted:
      return
    record_memory(self.memory, result) # a query by hand is kept too
    self.show_memory_watch()
    self.show_memory_row(*memory_row(result))
    if "error" in result:
      self.app.show_warnings()
      return
    if result.get("sstat"):
      self.details["sstat"] = result["sstat"]
    self.show_steps()
    self.app.show_warnings()

  def action_back(self):
    self.pop_back()

  @on(Button.Pressed, "#cancel-job")
  def confirm_cancel(self, event):
    event.stop()
    from .cancel import CancelScreen, job_choices
    jid = self.job.rec["JobIDRaw"]
    args = ["scancel", str(jid)]
    def answered(answer):
      if answer is not None:
        self.cancel_reason = answer["reason"]
        self.run_job_action("cancel", args)
    self.app.push_screen(CancelScreen(f"Cancel job {self.job.jid}?", f"This cannot be undone.  {shlex.join(args)}", "Cancel job",
                                      job_choices(self.job, list(self.app.jobs.values()))), answered)

  cancel_reason = None # (said in the dialog: kept once the cancel worked)

  def action_cancel_step(self):
    """x: the step under the cursor of the steps; from elsewhere in the window it goes there first (which step is seen)"""
    table = self.query_one("#steps", ClickTable)
    if not table.has_focus:
      first = next((s for s in self.job.steps if step_cancellable(self.job, s)), None)
      if first is not None and first["JobID"] in table.rows:
        table.focus()
        table.move_cursor(row=table.get_row_index(first["JobID"]))
        self.notify("x again cancels the step under the cursor")
      return
    step = self.step_at_cursor()
    if step is None:
      return
    if step_cancellable(self.job, step):
      self.confirm_cancel_step(step)
    else:
      self.notify(f"step {step['JobID']} cannot be cancelled on its own: only an srun that runs", severity="warning")

  def confirm_cancel_step(self, step):
    """Asks, then scancel of that step alone (the app receives its answer, also when this window is closed by then)"""
    from .cancel import cancel_and_keep
    from .dialogs import ConfirmScreen
    plan, app, cluster = step_cancel_plan(self.job, step), self.app, self.app.cluster
    def answered(res):
      if res is None:
        return
      message, severity, timeout = answer_note(plan, res.returncode, res.stdout, res.stderr)
      app.notify(message, severity=severity, timeout=timeout)
      if self.is_mounted:
        self.load(refresh_job=True)
    app.push_screen(ConfirmScreen(plan["title"], plan["message"], plan["ok"]),
                    lambda ok: cancel_and_keep(app, cluster, plan, None, answered) if ok else None)

  @on(Button.Pressed, "#restart-job")
  def confirm_restart(self, event):
    event.stop()
    args = restart_args(self.job)
    if args is None:
      self.notify("The original sbatch command is not available for this job", severity="warning")
      return
    self.prepare_restart_options(args)

  @on(Button.Pressed, "#array-window")
  def array_window_pressed(self, event):
    event.stop()
    self.action_open_array_window()

  @on(Button.Pressed, "#run-array")
  def run_array_pressed(self, event):
    event.stop()
    args = restart_args(self.job)
    if args is None or array_task_id(self.job) is None:
      return
    self.prepare_run_array(args)

  @cluster_work("array-options")
  def prepare_run_array(self, args):
    parent = self.job.jid.partition("_")[0]
    try:
      states = array_task_states(parent)
    except Exception as e:
      states = {}
      self.app.call_from_thread(self.notify, f"the states of the array tasks are unknown: {e}", title=tab_name(), severity="warning")
    try:
      ids = expand_array_spec(original_array_spec(self.job) or "")
    except ValueError:
      ids = sorted(int(i) for i in states if i.isdigit())
    self.app.call_from_thread(self.show_run_array, args, states, ids)

  def show_run_array(self, args, states, ids):
    if not self.is_mounted:
      return
    cwd = self.job.rec.get("WorkDir")
    self.app.push_screen(RunArrayScreen(self.job.jid.partition("_")[0], args, states, ids),
                         lambda a: self.run_job_action("restart", a, cwd=cwd) if a else None)

  @cluster_work("restart-options")
  def prepare_restart_options(self, default_args):
    task_id = array_task_id(self.job)
    retry_args, retry_label = None, "Retry array IDs not running/completed (not an array task)"
    if task_id is not None:
      parent_id = self.job.jid.partition("_")[0]
      try:
        spec = original_array_spec(self.job)
        if not spec:
          raise ValueError("the original array range is unavailable")
        all_ids = expand_array_spec(spec)
        states = array_task_states(parent_id)
        retry_ids = array_ids_not_running_or_completed(all_ids, states)
        if retry_ids:
          retry_spec = compress_array_ids(retry_ids)
          retry_args = with_array_spec(default_args, retry_spec)
          retry_label = f"Retry IDs not running/completed (--array={retry_spec})"
        else:
          retry_label = "Retry IDs not running/completed (none found)"
      except Exception as e:
        retry_label = f"Retry IDs not running/completed (unavailable: {str(e)[:80]})"
    original = original_submission(self.job, default_args)
    self.app.call_from_thread(self.show_restart_options, default_args, retry_args, retry_label, original)

  def show_restart_options(self, default_args, retry_args, retry_label, original=None):
    if not self.is_mounted:
      return
    cwd = self.job.rec.get("WorkDir")
    self.app.push_screen(RestartScreen(self.job.jid, default_args, retry_args, retry_label, original),
                         lambda choice: self.restart(choice, original, cwd) if choice else None)

  def restart(self, choice, original, cwd):
    """Submit again; with the environment (env -i NAME=value ... sbatch) and/or the batch script Slurm kept"""
    args = list(choice["args"])
    script = original["script"] if choice["same_script"] and original["script_arg"] is not None else None
    env = original["env"] if choice["same_env"] else None
    if script is None and env is None:
      self.run_job_action("restart", args, cwd=cwd)
      return
    self.restart_with_original(args, script, original["script_arg"], env, cwd)

  @cluster_work("job-action")
  def restart_with_original(self, args, script, script_arg, env, cwd):
    cwd = cwd if cwd and cwd not in ("(null)", "None") else None
    if script is not None:
      path = os.path.join(cwd or ".", f".slurp-restart-{self.job.jid}.sh")
      res = run_cmd(["sh", "-c", 'printf "%s" "$1" > "$2"', "sh", script, path], cwd=cwd, retry=False)
      if res.returncode:
        self.app.call_from_thread(self.job_action_finished, "restart", res.returncode, "", f"cannot save the original script: {res.stderr}")
        return
      args[script_arg] = path
    if env is not None:
      sbatch = run(["sh", "-c", 'command -v "$1"', "sh", args[0]], quiet=True).strip() # PATH of the job may not have it
      args = ["env", "-i", *(f"{k}={v}" for k, v in env.items()), sbatch or args[0], *args[1:]]
    result = run_cmd(args, cwd=cwd, timeout=60, env=SLURM_ENV if env is None else None, retry=False)
    self.app.call_from_thread(self.job_action_finished, "restart", result.returncode, result.stdout, result.stderr)

  @cluster_work("job-action")
  def run_job_action(self, action, args, cwd=None):
    cwd = cwd if cwd and cwd not in ("(null)", "None") else None
    try:
      result = run_cmd(args, cwd=cwd, timeout=60, env=SLURM_ENV, retry=False)
      self.app.call_from_thread(self.job_action_finished, action, result.returncode, result.stdout, result.stderr)
    except (OSError, subprocess.TimeoutExpired) as e:
      self.app.call_from_thread(self.job_action_finished, action, -1, "", str(e))

  def job_action_finished(self, action, returncode, stdout, stderr):
    output = (stdout or stderr).strip()
    if returncode == 0:
      if action == "cancel":
        self.notify(f"Cancellation requested for job {self.job.jid}")
        from .cancel import keep_reason
        keep_reason(self.app, self.app.cluster, self.job.jid, self.cancel_reason,
                    after=lambda: self.show_job() if self.is_mounted else None)
        self.cancel_reason = None
        if self.is_mounted:
          self.load(refresh_job=True)
      else:
        self.notify(f"Restarted {self.job.jid}: {output or 'new job submitted'}")
    else:
      self.notify(f"Could not {action} job {self.job.jid}: {output or 'Slurm command failed'}", severity="error")

  def check_action(self, action, parameters):
    if action == "shell":
      return self.job.running
    if action == "cancel_step":
      return any(step_cancellable(self.job, s) for s in self.job.steps)
    return True

  def action_open_category(self):
    """The category of the job (a click on it): the categories window there, in a subtab of its own"""
    store = self.app.cluster.categories if self.app.clusters else None
    category = store.category_of(self.job.jid) if store else ""
    if category:
      self.app.open_category(category)

  def action_open_array_window(self):
    """The array of the task (a click on it, the Array button): its window, in a subtab of its own"""
    if array_task_id(self.job) is not None:
      self.app.open_array_subtab(self.job.jid.partition("_")[0], self.job)

  def show_diagnostics_title(self):
    """The Diagnostics title: shown with what is under it (the queries of a running job, the measurements kept)"""
    self.query_one("#diagnostics-title").display = (self.query_one("#memory-controls").display
                                                    or self.query_one("#memory-watch").display)

  # ---- notes (Markdown, kept with the categories on the cluster)
  def show_notes(self):
    store = self.app.cluster.categories if self.app.clusters else None
    text = store.job_notes_of(self.job.jid) if store else ""
    box = self.query_one("#job-notes-box", Vertical)
    box.border_title = "notes" if text else ""
    box.set_class(not text, "-empty")
    if getattr(self, "notes_shown", None) != text:
      self.notes_shown = text
      show_notes(self, self.query_one("#job-notes", Markdown), text, self.note_bases(), job_vars(self.job))

  def note_bases(self):
    """Relative paths in the notes: from the job's directory, else the home directory"""
    from .files import home_of
    return [b for b in (self.job.rec.get("WorkDir"), home_of(self.app.cluster)) if b and b not in ("(null)", "None")]

  @on(Markdown.LinkClicked, "#job-notes")
  def note_link(self, event):
    event.stop()
    open_link(self, event.href, ["Jobs", self.job.jid], self.note_bases(), job_vars(self.job))

  @on(Button.Pressed, "#job-notes-edit")
  def action_notes(self, event=None):
    from .categories import NotesScreen, change_categories
    cluster, jid = self.app.cluster, self.job.jid
    if cluster.categories is None:
      self.notify("the notes are read with the job list: load it first (r)", severity="warning")
      return
    def saved(text):
      if text is not None and text.strip() != cluster.categories.job_notes_of(jid):
        change_categories(self.app, cluster, ["job_note", jid, text], lambda st, r: self.show_notes(), "writing notes")
    self.app.push_screen(NotesScreen(f"job {jid}", cluster.categories.job_notes_of(jid), "in the job window"), saved)

  def action_categorize(self):
    """c: this job (an array task: the task) in a category"""
    self.app.categorize_jobs([self.job.jid], after=self.show_job)

  @on(Button.Pressed, "#shell")
  def action_shell(self):
    if not self.job.running:
      self.notify("the job is not running", severity="error")
      return
    nodes = list(self.details["nodes"] or [])
    if not nodes:
      self.notify("the nodes of the job are not known yet, try again in a moment", severity="warning")
      return
    picked = self.query_one("#node", Select).value # (the node of Run on the nodes, if one is chosen there)
    job = self.job
    def chosen(result): # (where, node)
      if not result:
        return
      from ...shells import node_shell
      where, node = result
      args, title = node_shell(job, node)
      if where == "slurp":
        self.app.open_shell(args, title)
      elif where == "own": # (a node: only a shell from the own terminal, never a drive)
        cluster = self.app.cluster
        self.app.open_link_setup("shell", title, cluster, self.app.link_argv(cluster, args))
    self.app.push_screen(ShellChoiceScreen(f"Shell on a node of job {job.jid}", nodes=nodes,
                                           node=picked if picked in nodes else nodes[0]), chosen)

  @on(Button.Pressed, "#reload-job")
  def reload_pressed(self, event):
    event.stop()
    self.action_reload()

  AUTO_REFRESH = True # (the app reloads it every refresh_seconds while it is shown; the title bar counts down)
  last_refresh = 0.0

  def auto_reload(self):
    if not self.query_one("#reload-job", Button).disabled: # (not while a reload runs)
      self.action_reload()

  def action_reload(self):
    """The job from Slurm again, with its files and progress (the button says so meanwhile)"""
    self.last_refresh = time.time()
    button = self.query_one("#reload-job", Button)
    button.label, button.disabled = icons.label("reload", "Reloading …"), True
    self.load(refresh_job=True)

  def context(self):
    """Base directories and variables to resolve paths in texts of this job"""
    return [self.job.rec["WorkDir"]], job_vars(self.job)

  def open_entry(self, e):
    bases, env = self.context()
    crumbs = ["Jobs", self.job.jid]
    key = f"text {self.job.jid} {e.kind} {e.label}" # (a text of the job, as a file: a subtab of its own, once)
    if e.kind == "sacct":
      job = self.job
      in_background(self, lambda: sacct_all(job), lambda text: self.app.in_new_subtab(lambda: self.app.open_window(
        FileScreen([*crumbs, e.label], text=text, refresher=lambda: sacct_all(job), bases=bases, env=env)), key=key)
        if text is not None else None, group="sacct")
    elif e.path:
      log = e.kind in ("stdout", "stderr", "progress") # (a log: at its end, followed while the job runs; other files at their top)
      open_path(self.app, crumbs, e.path, bases, env, follow=log and self.job.running, at_end=log)
    elif e.text is not None:
      self.app.in_new_subtab(lambda: self.app.open_window(FileScreen([*crumbs, e.label], text=e.text, bases=bases, env=env)), key=key)

  @on(OptionList.OptionSelected, "#files")
  def file_selected(self, event):
    self.open_entry(self.details["files"][int(event.option_id)])

  @on(DataTable.RowSelected, "#steps")
  def step_selected(self, event):
    event.stop()
    clicked = self.query_one("#steps", ClickTable).take_clicked_column()
    step = next((s for s in self.job.steps if s["JobID"] == event.row_key.value), None)
    if step and clicked == "cancel" and step_cancellable(self.job, step):
      self.confirm_cancel_step(step)
    elif step:
      text = step_text(step)
      bases, env = self.context()
      self.app.push_screen(FileScreen(["Jobs", self.job.jid, f"step {step['JobID']}"], text=text, bases=bases, env=env))

  @on(Button.Pressed, "#run")
  @on(Input.Submitted, "#cmd")
  def run_pressed(self, event):
    self.run_command(self.query_one("#cmd", Input).value.strip())

  @on(Button.Pressed, ".preset")
  def preset_pressed(self, event):
    cmd = list(PRESETS.values())[int(event.button.id.removeprefix("preset"))]
    self.query_one("#cmd", Input).value = cmd
    self.run_command(cmd)

  def run_command(self, cmd):
    why = why_not_run(cmd, self.job) # (jobnodes: the same as the web UI's)
    if why is not None:
      self.notify(why[1], severity=why[0])
      return
    node = self.query_one("#node", Select).value
    node = None if node is Select.NULL else node
    self.notify(running_text(cmd, node))
    start_worker(self, lambda: self.command_done(cmd, node, run_on_nodes(self.job, cmd, node)), "nodes", exclusive=False)

  def command_done(self, cmd, node, text):
    job = self.job
    crumbs = ["Jobs", job.jid, output_title(cmd, node)]
    bases, env = self.context()
    self.app.call_from_thread(self.app.push_screen, FileScreen(crumbs, text=text, refresher=lambda: run_on_nodes(job, cmd, node),
                                                               bases=bases, env=env))
