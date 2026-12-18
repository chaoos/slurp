"""Placement of a running job: a map of its nodes (NUMA domains, cores, GPUs) coloured by task, and its problems"""

from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Static
from ...resources import icons

from ...cluster.remote import cluster_work
from ...checks import placement

from ...checks.placement import COLORS, SYMBOLS, node_map # noqa: F401 (the map as parts: also the web UI's)

def render_node(node):
  return Text.assemble(*node_map(node))

class PlacementScreen(ModalScreen):
  """Runs placement.sh on the nodes of the job; dismisses with the result (for the checks, N05) or None"""
  DEFAULT_CSS = """
  PlacementScreen { align: center middle; }
  #pl-dialog { width: 95%; height: 90%; border: thick $accent; background: $surface; padding: 0 1; }
  #pl-title { text-style: bold; margin: 1 0; }
  #pl-body { height: 1fr; }
  #pl-buttons { height: auto; align-horizontal: right; margin: 1 0; }
  #pl-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close")]

  def __init__(self, job):
    super().__init__()
    self.job, self.result = job, None

  def compose(self):
    with Vertical(id="pl-dialog"):
      yield Static(f"Placement of job {self.job.jid}: where its tasks and threads run", id="pl-title")
      with VerticalScroll(id="pl-body"):
        yield Static(Text(placement.ASKING, style="dim"), id="pl-problems")
        yield Static(id="pl-map")
        yield Static(Text(placement.LEGEND + ". NUMA guide: F1", style="dim"), id="pl-legend")
      with Horizontal(id="pl-buttons"):
        yield Button(icons.label("reload", "Refresh"), id="pl-refresh", compact=True)
        yield Button("Close", id="pl-close", variant="primary", compact=True)

  def on_mount(self):
    self.probe()

  @cluster_work("placement")
  def probe(self):
    result = placement.probe(self.job)
    self.app.call_from_thread(self.show, result)

  def show(self, result):
    self.result = result
    self.query_one("#pl-problems", Static).update(Text.assemble(*placement.problem_parts(result)))
    body = Text()
    for node in result["nodes"]:
      body.append_text(render_node(node))
      body.append("\n")
    self.query_one("#pl-map", Static).update(body)

  @on(Button.Pressed, "#pl-refresh")
  def refresh_pressed(self, event):
    event.stop()
    self.query_one("#pl-problems", Static).update(Text(placement.ASKING, style="dim"))
    self.probe()

  @on(Button.Pressed, "#pl-close")
  def action_close(self):
    self.dismiss(self.result if self.result and not self.result.get("error") else None)
