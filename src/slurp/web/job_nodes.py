"""Run on the nodes of a running job (the TUI's #nodes): the command, the node, Run, the presets; the output read only.

A run is a step of the job on its nodes (cluster/details.py's run_on_nodes), with the tab's connection; its output
shows in this browser only, in the pager (the TUI's text window: Run again, Watch), a subtab of its own."""

from .. import jobnodes
from ..cluster import remote
from ..state import PRESETS
from .job_diagnostics import not_connected, notify, work_connection
from .jobview import SECTION
from .busy import busy_click


class NodesSection:
  """(built in its place of the job view; update() after the job or its details changed; tick() each second)"""

  def __init__(self, view):
    from nicegui import ui
    self.view = view
    with ui.column().classes("w-full gap-1") as self.box:
      ui.label("Run on the nodes of the job").classes(SECTION)
      with ui.row().classes("items-center gap-2 w-full no-wrap slurp-bar"):
        self.cmd = ui.input(placeholder="command, e.g. nvidia-smi").props("dense").classes("grow slurp-full")
        self.cmd.on("keydown.enter", self.run_pressed)
        self.node = ui.select({"": "all nodes"}, value="").props("dense options-dense").classes("w-56")
        ui.button("Run", on_click=busy_click(self.run_pressed)).props("no-caps dense")
      with ui.row().classes("items-center gap-2 slurp-presets"):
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

  def show_output(self, job, cmd, node, text):
    """The output in the pager, run again by Run again and Watch (a subtab for each command and node: run again, it
    shows the new output there)"""
    from .files import open_text
    from ..cluster.details import run_on_nodes
    view = self.view
    bases, env = view.context()
    title = f"{job.jid} · {jobnodes.output_title(cmd, node)}"
    key = f"{job.jid} nodes {node} {cmd}"
    pager = view.panel.views.get(f"text {key}")
    if pager is not None: # (open already: the new output in it)
      pager[2].text = text
      pager[2].load(rerun=True)
    asks = "" if cmd in PRESETS.values() else jobnodes.output_title(cmd, node) # (one typed may do more than show something)
    open_text(view.panel, key, title, text, refresher=lambda: run_on_nodes(job, cmd, node), crumbs=["Jobs", job.jid],
              bases=bases, env=env, asks=asks, says=jobnodes.running_text(cmd, node))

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
        self.show_output(job, cmd, node, text)
    remote.in_background(view.scheduler, lambda: run_on_nodes(job, cmd, node), done, group="nodes", connection=connection)
