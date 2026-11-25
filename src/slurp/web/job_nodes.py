"""Run on the nodes of a running job (the TUI's #nodes): the command, the node, Run, the presets; the output read only.

A run is a step of the job on its nodes (cluster/details.py's run_on_nodes), with the tab's connection; its output
shows in this browser only (the TUI's text window, with its keys as buttons: Run again, Watch)."""

from .. import jobnodes
from ..cluster import remote
from ..state import PRESETS
from .job_diagnostics import not_connected, notify, work_connection
from .jobview import SECTION

WATCH_EVERY = 5 # seconds between the runs of a watched command (the TUI's text window: w)


class NodesOutput:
  """The output of a command on the nodes, read only, in a dialog over the job: Run again; Watch (again every 5 s)"""

  def __init__(self, section, cmd, node, text):
    from nicegui import ui
    from .workers import PageScheduler
    view = section.view
    self.view, self.job, self.cmd, self.node = view, view.job, cmd, node
    with section.box: # (the dialog goes with the job's view)
      with ui.dialog() as self.dialog, ui.card().classes("w-full max-w-5xl"):
        with ui.row().classes("items-center w-full no-wrap gap-2"):
          ui.label(f"{self.job.jid} · {jobnodes.output_title(cmd, node)}").classes("font-bold")
          ui.space()
          ui.button("↻ Run again", on_click=self.run_again).props("no-caps dense flat").tooltip("run the command again")
          self.watch_button = ui.button("Watch", on_click=self.toggle_watch).props("no-caps dense flat") \
            .tooltip(f"run the command again every {WATCH_EVERY} s")
          ui.button("✕", on_click=self.dialog.close).props("flat dense")
        self.status = ui.label(f"watching every {WATCH_EVERY} s").classes("text-grey-6")
        self.text = ui.label("").classes("w-full font-mono").style("white-space: pre; overflow: auto; max-height: 70vh")
        self.timer = ui.timer(WATCH_EVERY, self.watched, active=False)
    self.status.visible = False
    self.scheduler = PageScheduler(view.client, self.dialog)
    self.dialog.on_value_change(lambda e: None if e.value else self.closed())
    self.show(text)
    self.dialog.open()

  def show(self, text):
    if text is not None:
      self.text.text = jobnodes.clean(text)

  def run_again(self):
    """Run the command again (a run that has not ended is given up)"""
    from ..cluster.details import run_on_nodes
    ok, connection = work_connection(self.view)
    if not ok:
      not_connected(self.view)
      return
    self.scheduler.cancel_group("rerun")
    job, cmd, node = self.job, self.cmd, self.node
    remote.in_background(self.scheduler, lambda: run_on_nodes(job, cmd, node), self.show, group="rerun", connection=connection)

  def toggle_watch(self):
    self.timer.active = not self.timer.active
    self.watch_button.text = "Stop watching" if self.timer.active else "Watch"
    self.status.visible = self.timer.active

  def watched(self):
    if not self.scheduler.running("rerun"): # (a run that takes longer: the next one after it)
      self.run_again()

  def closed(self):
    """Closed: gone (its runs are dropped)"""
    self.timer.active = False
    self.scheduler.close()
    self.dialog.delete()


class NodesSection:
  """(built in its place of the job view; update() after the job or its details changed; tick() each second)"""

  def __init__(self, view):
    from nicegui import ui
    self.view = view
    with ui.column().classes("w-full gap-1") as self.box:
      ui.label("Run on the nodes of the job").classes(SECTION)
      with ui.row().classes("items-center gap-2 w-full no-wrap"):
        self.cmd = ui.input(placeholder="command, e.g. nvidia-smi").props("dense").classes("grow")
        self.cmd.on("keydown.enter", self.run_pressed)
        self.node = ui.select({"": "all nodes"}, value="").props("dense options-dense").classes("w-56")
        ui.button("Run", on_click=self.run_pressed).props("no-caps dense")
      with ui.row().classes("items-center gap-2"):
        for name, cmd in PRESETS.items():
          ui.button(name, on_click=lambda cmd=cmd: self.preset(cmd)).props("no-caps dense flat")
    self.box.visible = False

  def update(self):
    job = self.view.job
    if job is None:
      return
    self.box.visible = job.running
    nodes = list(self.view.details["nodes"] or [])
    if nodes and list(self.node.options)[1:] != nodes: # (the nodes of the job, once its details loaded)
      self.node.set_options({"": "all nodes", **{n: n for n in nodes}}, value=self.node.value if self.node.value in nodes else "")

  def tick(self):
    pass

  def chosen_node(self):
    """The node chosen (None: all nodes)"""
    return self.node.value or None

  def run_pressed(self):
    self.run_command((self.cmd.value or "").strip())

  def preset(self, cmd):
    self.cmd.value = cmd
    self.run_command(cmd)

  def run_command(self, cmd):
    from ..cluster.details import run_on_nodes
    view, job = self.view, self.view.job
    if job is None:
      return
    why = jobnodes.why_not_run(cmd, job)
    if why is not None:
      notify(view, why[1], "warning" if why[0] == "warning" else "negative")
      return
    ok, connection = work_connection(view)
    if not ok:
      not_connected(view)
      return
    node = self.chosen_node()
    notify(view, jobnodes.running_text(cmd, node))
    def done(text):
      if text is not None and not self.box.is_deleted:
        NodesOutput(self, cmd, node, text)
    remote.in_background(view.scheduler, lambda: run_on_nodes(job, cmd, node), done, group="nodes", connection=connection)
