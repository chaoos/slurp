"""The Diagnostics of a job (the TUI's #memory-controls and #memory-watch): Query runtime diagnostics…, the CPU and
GPU memory texts, the shared memory watch (its repeat, its status line) and its CPU and GPU plots, also after the job
ended.

The watch is the app's, one per job of a tab (the TUI's and every browser's): the page reads it, its repeat changes on
Textual's loop (the core's commands), and the app measures it when it is due. slurp/diagnostics.py says what is shown."""

import html
import time
from datetime import datetime

from . import pull, theme
from .. import diagnostics
from ..cluster import remote
from ..cluster.details import MEMORY_EVERY
from .joblist import STYLE_CLASS
from .jobview import SECTION
from .help import help_button, help_corner
from .toast import toast

SPAN_CLASS = {**STYLE_CLASS, "bold underline": "text-weight-bold underline"}
COLORS = {"cyan": "#00838f", "magenta": "#7b1fa2"} # (the plots' colours: the TUI's, as Quasar's cyan-8 and purple-7)
UNITS = ["B", "KiB", "MiB", "GiB", "TiB", "PiB"]


def work_connection(view):
  """(whether work for the view's tab can start, the connection it runs with: None for this machine). A tab on a
  cluster without a connection cannot: its work would run on this machine (never remote.CURRENT: the TUI's tab)"""
  cluster = view.cluster()
  if cluster is None or cluster.destination and cluster.connection is None:
    return False, None
  return True, cluster.connection if cluster.destination else None

def notify(view, message, kind=None, timeout=None):
  """A notification for this browser, titled with the view's tab (as the TUI titles them)"""
  cluster = view.cluster()
  toast(message, type=kind, caption=cluster.name if cluster is not None else None, multi_line="\n" in message,
            **({"timeout": timeout * 1000} if timeout else {}))

def not_connected(view):
  cluster = view.cluster()
  notify(view, f"not connected to {cluster.destination}" if cluster is not None else "the tab is closed", "warning")

def spans_html(parts):
  """diagnostics' parts as HTML, every text escaped, its style a class"""
  return "".join(f'<span class="{SPAN_CLASS[style]}">{html.escape(text)}</span>' if SPAN_CLASS.get(style) else html.escape(text)
                 for text, style in parts)

def unit_of(top):
  """The binary unit a plot shows its values in, as free and nvidia-smi: the largest not above its largest value ->
  (bytes of it, its name)"""
  i = 0
  while i + 1 < len(UNITS) and top >= 1024 ** (i + 1):
    i += 1
  return 1024 ** i, UNITS[i]

def plot_options(points, color):
  """An ECharts chart of a plot's points [(time, bytes)]: the last value at each moment (a step line), from zero, in
  the binary unit of the largest value"""
  scale, unit = unit_of(max((v for _, v in points), default=0))
  return {"animation": False, "grid": {"left": 56, "right": 16, "top": 28, "bottom": 24}, "tooltip": {"trigger": "axis"},
          "xAxis": {"type": "time", "axisLabel": {"hideOverlap": True}}, "yAxis": {"type": "value", "min": 0, "name": unit},
          "series": [{"type": "line", "step": "end", "showSymbol": False, "color": COLORS[color],
                      "data": [[t * 1000, round(v / scale, 2)] for t, v in points]}]}


class DiagnosticsView:
  """The runtime diagnostics of the job on one node or all of them, read only, in a dialog over the job (the TUI: a
  subtab, one per job and node): measured when it opens, again with Again; those of all nodes also feed the memory
  row and the watch"""

  def __init__(self, section, job, node):
    from nicegui import ui
    from .workers import PageScheduler
    self.section, self.job, self.node = section, job, node
    self.said = diagnostics.NOT_MEASURED # (the status, but while it measures)
    with section.box: # (the dialog goes with the job's view)
      with ui.dialog() as self.dialog, ui.card().classes("w-full max-w-5xl"):
        with ui.row().classes("items-center w-full no-wrap gap-2 slurp-dialog-top"):
          ui.label(f"diagnostics {job.jid}" + (f" {node}" if node else "")).classes("font-bold")
          ui.space()
          self.again_button = ui.button("Again", icon=theme.icon("reload"), on_click=self.again).props("no-caps dense flat").tooltip("measure again")
          pull.reloads(self.again_button, self.again, lambda: self.scheduler.running("diagnostics"))
          help_button("DiagnosticsScreen")
          ui.button("✕", on_click=self.dialog.close).props("flat dense")
        self.status = ui.label(self.said).classes("text-grey-6")
        self.text = ui.html("", tag="pre").classes("w-full q-ma-none slurp-dialog-body").style("max-height: 70dvh; overflow: auto")
    self.scheduler = PageScheduler(section.view.client, self.dialog)

  def again(self):
    """Measure (again), shown here"""
    from ..cluster.details import runtime_diagnostics
    self.dialog.open()
    ok, connection = work_connection(self.section.view)
    if not ok:
      not_connected(self.section.view)
      return
    self.status.text = diagnostics.measuring_text(self.node)
    self.again_button.disable()
    job, node = self.job, self.node or None
    remote.in_background(self.scheduler, lambda: runtime_diagnostics(job, node), self.measured, group="diagnostics",
                         name=f"diagnostics of job {job.jid}", connection=connection)

  def measured(self, result):
    self.again_button.enable()
    error = (result or {}).get("error") # (None: it failed otherwise: said so)
    if error and self.said != diagnostics.NOT_MEASURED: # (what was measured before stays)
      notify(self.section.view, f"no diagnostics: {error}", "negative", 10)
    elif result is not None:
      self.said = diagnostics.NOT_MEASURED if error else diagnostics.measured_text(self.job.jid, self.node, result, datetime.now(), "")
      self.text.content = spans_html(diagnostics.diagnostics_parts(result))
    if result is not None:
      self.section.diagnosed(self.node, result)
    self.status.text = self.said


class DiagnosticsSection:
  """(built in its place of the job view; update() after the job or its details changed; tick() each second)"""

  def __init__(self, view):
    from nicegui import background_tasks, ui
    self.view = view
    self.watch = None       # the job's memory watch (the app's: read only here), once the app gave it
    self.setting = None     # a repeat chosen here, until the app has it
    self.shown_samples = -1 # (the plots: drawn again when the number of measurements changed)
    self.results = {}       # node (ALL: all nodes) -> its diagnostics (DiagnosticsView): again, it measures again
    with ui.column().classes("w-full gap-1") as self.box:
      ui.label("Diagnostics").classes(SECTION)
      with ui.row().classes("items-start gap-x-4 gap-y-1 w-full") as self.row:
        self.query_button = ui.button("Query runtime diagnostics…", on_click=self.query).props("no-caps dense") \
          .tooltip("on a node of the job (or all): memory, CPU and GPU use and load, I/O, local disks, its busiest processes")
        with ui.row().classes("items-start gap-2 no-wrap"):
          ui.label("CPU:")
          self.cpu = ui.label("").style("white-space: pre-wrap")
        with ui.row().classes("items-start gap-2 no-wrap"):
          ui.label("GPU:")
          self.gpu = ui.label("").style("white-space: pre-wrap")
      with ui.column().classes("w-full gap-1") as self.watch_box:
        with ui.row().classes("items-center gap-3 w-full"):
          self.every = ui.select({v: label for label, v in MEMORY_EVERY}, value=0, on_change=self.every_changed) \
            .props("dense options-dense").classes("w-40") \
            .tooltip("query the memory again and again; every query is kept and written to a file")
          with ui.row().classes("gap-0 items-baseline"):
            self.status = ui.label("")
            self.error = ui.label("").classes(STYLE_CLASS["yellow"])
        self.plots = [] # (the sample's field, its colour, the chart, what it says without one, the text beside it)
        for _, label, index, color in diagnostics.PLOTS: # (CPU, GPU)
          with ui.row().classes("items-center gap-2 w-full no-wrap slurp-plot"):
            ui.label(label).classes("w-10")
            chart = ui.echart(plot_options([], color)).classes("grow").style("height: 8rem; min-width: 0")
            note = ui.label("").classes("grow text-grey-6")
            text = ui.label("-").classes("w-48 slurp-plot-text")
          self.plots.append((index, color, chart, note, text))
    self.box.visible = False
    background_tasks.create(self.attach(), name="memory watch", context=self.box)

  async def attach(self):
    """The job's memory watch, from the app (made the first time, with the measurements kept in its file)"""
    job = self.view.job
    if job is None:
      return
    try:
      w = await self.view.core.memory_watch(self.view.uid, job.jid, job)
    except RuntimeError: # (slurp ends)
      return
    if w is None or self.box.is_deleted:
      return
    self.watch = w
    self.show_last_memory()
    self.update()

  def update(self):
    job = self.view.job
    if job is None:
      return
    w = self.watch
    self.row.visible = job.running or bool(w and w.get("last")) # (a job that ended: the last query, when one was made)
    self.query_button.visible = job.running
    if not job.running:
      self.show_last_memory()
    self.show_watch()

  def tick(self):
    if self.view.job is not None:
      self.show_watch()

  # ---- the memory row
  def show_row(self, cpu, gpu):
    self.cpu.text, self.gpu.text = cpu, gpu

  def show_last_memory(self):
    """The last query of the job's memory, with its time (kept: also once the job has ended)"""
    last = self.watch.get("last") if self.watch else None
    if last:
      self.show_row(*diagnostics.memory_row(last, diagnostics.last_measured(last)))

  # ---- the watch
  def show_watch(self):
    """Its status (measurements, the next query, the file), its plots of CPU and GPU memory over time"""
    job, w = self.view.job, self.watch
    self.watch_box.visible = w is not None and (job.running or bool(w["samples"]))
    self.box.visible = self.row.visible or self.watch_box.visible # (the title: with what is under it)
    if w is None:
      return
    parts = diagnostics.watch_status(w, time.monotonic())
    self.status.text = parts[0][0]
    self.error.text = parts[1][0] if len(parts) > 1 else ""
    if self.setting is None and self.every.value != w["every"]: # (the repeat of every view; stopped by the app after misses)
      self.every.set_value(w["every"])
    samples = list(w["samples"])
    if len(samples) == self.shown_samples:
      return
    self.shown_samples = len(samples)
    for index, color, chart, note, text in self.plots:
      points = diagnostics.plot_points(samples, index)
      chart.options.clear()
      chart.options.update(plot_options(points, color))
      chart.update()
      chart.visible = len(points) >= 2
      note.text = diagnostics.plot_note(len(points))
      note.visible = not chart.visible
      text.text = diagnostics.plot_text([v for _, v in points], job.running)

  async def every_changed(self, e):
    w = self.watch
    if w is None or e.value is None or e.value == w["every"]:
      return
    self.setting = e.value
    try:
      await self.view.core.set_memory_every(self.view.uid, self.view.job.jid, e.value)
    except RuntimeError: # (slurp ends)
      return
    finally:
      self.setting = None
    if not self.box.is_deleted:
      self.show_watch()

  # ---- the runtime diagnostics
  async def query(self):
    """Query runtime diagnostics…: on which node (or all), then measured in its dialog"""
    job = self.view.job
    if job is None or not job.running:
      return
    nodes = list(self.view.details["nodes"] or [])
    if not nodes:
      notify(self.view, "the nodes of the job are not known yet, try again in a moment", "warning")
      return
    node = await self.choose_node(job, nodes)
    if node is None or self.box.is_deleted:
      return
    result = self.results.get(node)
    if result is None or result.dialog.is_deleted:
      result = self.results[node] = DiagnosticsView(self, job, node)
    result.again()

  async def choose_node(self, job, nodes):
    """All nodes (the default) or one -> the node, ALL, None (cancelled)"""
    from nicegui import ui
    from .job_actions import asking
    with self.box:
      with asking() as dialog, ui.card():
        help_corner("NodeChoiceScreen")
        ui.label(f"Runtime diagnostics of job {job.jid}: on which node?").classes("font-bold")
        choice = ui.radio({diagnostics.ALL: f"All nodes ({len(nodes)})", **{n: n for n in nodes}}, value=diagnostics.ALL).classes("slurp-dialog-body")
        with ui.row().classes("w-full justify-end slurp-dialog-buttons"):
          ui.button("Cancel", on_click=lambda: dialog.submit(None)).props("flat no-caps")
          ui.space() # (Cancel at the left, the actions at the right)
          ui.button("Query", on_click=lambda: dialog.submit(choice.value)).props("no-caps")
    node = await dialog
    if not dialog.is_deleted:
      dialog.delete()
    return node

  def diagnosed(self, node, result):
    """The memory of the diagnostics in the memory row (of all nodes: also kept as a measurement of the watch)"""
    from nicegui import background_tasks
    if self.box.is_deleted or "error" in result:
      return
    memory = result["memory"]
    if node:
      self.show_row(*diagnostics.memory_row(memory, f"{node}: "))
      return
    self.show_row(*diagnostics.memory_row(memory))
    background_tasks.create(self.record(memory), name="memory query kept", context=self.box)

  async def record(self, memory):
    try:
      await self.view.core.record_memory(self.view.uid, self.view.job.jid, memory)
    except RuntimeError: # (slurp ends)
      return
    if not self.box.is_deleted:
      self.show_watch()
