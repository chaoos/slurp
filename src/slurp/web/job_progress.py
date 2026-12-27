"""The Progress of a job (the TUI's #job-progress): the bar, the progress line with its estimates, its age, Progress
file… (the file picker: web/filepick.py, with what the file under its cursor would give) and Use stdout.

Its file is chosen for the job of the tab (shared: the TUI's and every browser's, kept in the config): through the
core's commands, on Textual's loop. Its reads run with the tab's connection (where cluster/jobs.py keeps what it saw of
the job's progress, under the tab's name). slurp/jobprogress.py says what is shown."""

import os
import time

from .. import jobprogress
from ..cluster import remote
from .job_diagnostics import not_connected, notify, work_connection
from .jobview import SECTION
from .busy import busy_click

# where the TUI's help names its file chooser and a key, the web's names its controls (drafts, for Roman's OK)
CHOOSER = (" in a dialog with the\n  directory listing, which shows the end of the file clicked and whether it has progress "
           "in it")
OPTIONS = "**Options** (☰ Menu → Options, *Progress*)"


def percent_text(bar):
  """The bar's percentage, as the TUI's bar shows it (--% while it runs on)"""
  return "--%" if bar is None else f"{round(min(bar[1] / bar[0], 1) * 100)}%"


class ProgressSection:
  """(built in its place of the job view; update() after the job or its details changed; tick() each second)"""

  def __init__(self, view):
    from nicegui import ui
    self.view = view
    self.at = None             # time.monotonic() of the last read of the progress (a load, or a read every 10 s)
    self.reading = False
    self.started = time.monotonic() # (of the last read: the next one EVERY seconds after it)
    self.loaded = view.details # (the details of the last load: new ones, a new read)
    self.help_dialog = None
    with ui.column().classes("w-full gap-1") as self.box:
      ui.label("Progress").classes(SECTION)
      with ui.row().classes("items-center gap-2"):
        self.bar = ui.linear_progress(0, show_value=False, size="10px").style("width: 20rem")
        self.percent = ui.label("--%")
        self.file_button = ui.button("Progress file…", on_click=busy_click(self.choose_file)).props("no-caps dense flat") \
          .tooltip("choose the (log) file checked for n/N or M% lines, for this job")
        self.stdout_button = ui.button("Use stdout", on_click=busy_click(self.use_stdout)).props("no-caps dense flat")
        ui.button(icon="sym_o_help", on_click=self.help).props('flat dense round size=sm aria-label="help"') \
          .tooltip("what the progress is, what it needs (a file with progress lines), how the estimates are made")
      self.line = ui.label("").style("white-space: pre-wrap")
      self.age = ui.label("").classes("text-grey-6")
    self.box.visible = False

  def chosen(self):
    """The file chosen for the job (None: its output), the tab's (read only here)"""
    from ..cluster.jobs import PROGRESS
    cluster = self.view.cluster()
    if cluster is None or self.view.job is None:
      return None
    return PROGRESS.get((cluster.destination or "Local", self.view.job.jid), {}).get("file")

  def update(self):
    job = self.view.job
    if job is None:
      return
    if self.view.details is not self.loaded: # (a load: it read the progress too)
      self.loaded, self.at = self.view.details, time.monotonic()
    view = jobprogress.progress_view(job, self.chosen())
    self.box.visible = view is not None
    if view is not None:
      self.file_button.visible, self.stdout_button.visible = view["file"], view["stdout"]
      bar = view["bar"]
      if bar is None: # (no progress: the bar runs on)
        self.bar.props("indeterminate")
      else:
        self.bar.props(remove="indeterminate")
        self.bar.set_value(min(bar[1] / bar[0], 1))
      self.percent.text = percent_text(bar)
      self.line.text = view["line"]
    self.show_age()

  def tick(self):
    """Each second: the age of the progress; every 10 s (while the job runs) it is read again"""
    job = self.view.job
    if job is None:
      return
    if job.running and not self.reading and time.monotonic() - self.started >= jobprogress.PROGRESS_EVERY:
      self.refresh()
    self.show_age()

  def show_age(self):
    """When the progress was read (counting up), how often"""
    job = self.view.job
    self.age.visible = bool(job is not None and job.running)
    if self.age.visible:
      ago = None if self.at is None else time.monotonic() - self.at
      self.age.text = jobprogress.progress_age_text(jobprogress.PROGRESS_EVERY, ago, self.reading)

  def refresh(self):
    """Read the progress of the running job again (in the background, with its tab's connection)"""
    from ..cluster.jobs import output_progress, progress_path, record_progress
    view, job = self.view, self.view.job
    self.started = time.monotonic()
    ok, connection = work_connection(view)
    if not ok:
      return
    self.reading = True
    def read():
      return record_progress(job, output_progress(progress_path(job), job=job))
    def got(progress):
      self.reading, self.at = False, time.monotonic()
      if job is view.job:
        job.progress = progress
        self.update()
    remote.in_background(view.scheduler, read, got, group="progress", connection=connection)
    self.show_age()

  # ---- the file it is read from
  async def choose_file(self):
    """Progress file…: another file for this job, chosen in the file picker (from the directory of the file it has, or
    of its output), which says whether the file under its cursor has progress in it"""
    from .filepick import pick_file
    job = self.view.job
    if job is None:
      return
    ok, _ = work_connection(self.view)
    if not ok:
      not_connected(self.view)
      return
    chosen = self.chosen()
    start = os.path.dirname(chosen or job.stdout_path() or "") or job.rec.get("WorkDir") or "/"
    path = await pick_file(self.view.panel, f"The progress file of job {job.jid}: the file its progress (n/N or M%) is read from",
                           start, describe=jobprogress.preview_parts, chosen=chosen or "", parent=self.box) # (it goes with the view)
    if path and not self.box.is_deleted and self.view.job is job:
      await self.picked(path)

  async def picked(self, path):
    """The file chosen: kept for the job (for an array task: the other tasks' files guessed), read at once"""
    view = self.view
    try:
      await view.core.set_progress_file(view.uid, view.job.jid, path)
    except RuntimeError: # (slurp ends)
      return
    await self.guess_array(path)
    notify(view, f"progress of job {view.job.jid} from {path}", timeout=4)
    view.load()

  async def guess_array(self, path):
    """For an array task: the progress files of the other tasks, from the name of the file chosen for this one"""
    from ..cluster.jobs import array_task_id, guess_array_progress, progress_pattern
    view, job = self.view, self.view.job
    task = array_task_id(job)
    if task is None:
      return
    array_id = job.jid.partition("_")[0]
    pattern = progress_pattern(path, task, job.rec.get("JobIDRaw", ""))
    if pattern is None:
      notify(view, jobprogress.no_pattern_text(path, task), "warning", timeout=8)
      return
    await view.core.set_array_pattern(view.uid, array_id, pattern)
    cluster = view.cluster()
    ok, connection = work_connection(view)
    if cluster is None or not ok:
      return
    tasks, running = jobprogress.other_tasks(job, list(cluster.jobs.values())) # (the job list of the job's tab)
    def guessed(found):
      if found is not None:
        notify(view, jobprogress.guessed_text(array_id, len(found), len(running), len(tasks)), timeout=8)
    remote.in_background(view.scheduler, lambda: guess_array_progress(running), guessed, group="guess-array", connection=connection)

  async def use_stdout(self):
    """Use stdout: the job's output again"""
    view = self.view
    try:
      await view.core.set_progress_file(view.uid, view.job.jid, None)
    except RuntimeError: # (slurp ends)
      return
    view.load()

  def help(self):
    """?: what the progress is, what it needs, how the estimates are made (the TUI's text, its words for the web)"""
    from nicegui import ui
    if self.help_dialog is None:
      with self.box:
        with ui.dialog() as self.help_dialog, ui.card().classes("w-full max-w-4xl"):
          self.help_text = ui.markdown("").classes("slurp-dialog-body")
          with ui.row().classes("w-full justify-end slurp-dialog-buttons"):
            ui.button("Close", on_click=self.help_dialog.close).props("flat no-caps")
    self.help_text.content = jobprogress.progress_help_markdown(jobprogress.PROGRESS_EVERY, chooser=CHOOSER, options=OPTIONS) \
      .replace("job window", "job view")
    self.help_dialog.open()
