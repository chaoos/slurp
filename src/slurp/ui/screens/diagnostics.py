"""Runtime diagnostics of a running job: on which node (or all), then what the job does there now: memory, CPU, GPUs,
I/O, local disks, its busiest processes (scripts/memory_probe.sh "full", measured over one second)"""

from datetime import datetime

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, RadioButton, RadioSet, Static

from ...cluster.details import runtime_diagnostics
from ...cluster.remote import in_background
from ...resources import icons
from ..widgets import crumb_title
from .base import SplitScreen

from ...diagnostics import ALL # (the choice of all nodes)


class NodeChoiceScreen(ModalScreen):
  """On which node of the job (or all of them): radio buttons; dismissed with the node, ALL, or None"""
  DEFAULT_CSS = """
  NodeChoiceScreen { align: center middle; }
  #nc-dialog { width: 70; max-width: 95%; height: auto; border: thick $accent; background: $surface; padding: 1 2; }
  #nc-title { text-style: bold; margin-bottom: 1; }
  #nc-nodes { height: auto; max-height: 16; width: 1fr; margin-bottom: 1; }
  #nc-buttons { height: auto; align-horizontal: right; }
  #nc-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, title, nodes, node=ALL, action="Query"):
    super().__init__()
    self.title_text, self.nodes, self.action = title, list(nodes), action
    self.node = node if node in self.nodes else ALL

  def compose(self) -> ComposeResult:
    with Vertical(id="nc-dialog"):
      yield Static(self.title_text, id="nc-title", markup=False)
      with RadioSet(id="nc-nodes"):
        yield RadioButton(f"All nodes ({len(self.nodes)})", value=self.node == ALL, name="*")
        for name in self.nodes:
          yield RadioButton(name, value=name == self.node, name=name)
      with Horizontal(id="nc-buttons"):
        yield Button("Cancel", id="nc-cancel", compact=True)
        yield Button(self.action, id="nc-ok", variant="primary", compact=True)

  def on_mount(self):
    nodes = self.query_one("#nc-nodes", RadioSet)
    try: # (the keys start at the choice, not at the first: Textual has no public way to say so)
      nodes._selected = 0 if self.node == ALL else self.nodes.index(self.node) + 1
    except (AttributeError, ValueError):
      pass
    nodes.focus()

  @on(RadioSet.Changed, "#nc-nodes")
  def node_changed(self, event):
    event.stop()
    self.node = ALL if event.pressed.name == "*" else event.pressed.name

  @on(Button.Pressed, "#nc-ok")
  def ok(self, event):
    event.stop()
    self.dismiss(self.node)

  @on(Button.Pressed, "#nc-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)


from ...diagnostics import NOT_MEASURED, diagnostics_parts, measured_text, measuring_text, node_parts, size # noqa: E402,F401 (also the web UI's)

def node_text(name, d):
  """What the job does on one node, in sections; what looks wrong highlighted (diagnostics.node_parts)"""
  return Text.assemble(*node_parts(name, d))


def diagnostics_text(result):
  return Text.assemble(*diagnostics_parts(result))


class DiagnosticsScreen(SplitScreen):
  """The runtime diagnostics of a job on a node (or all of them): queried when opened and with Again"""
  SHOW_BACK = True
  icon_name = "health"
  BINDINGS = [Binding("escape", "back", "Back"), Binding("r", "again", "Again")]
  DEFAULT_CSS = """
  #diag-bar { height: auto; margin: 1 0 0 0; }
  #diag-bar Button { margin-right: 1; }
  #diag-status { height: auto; padding: 0 1; }
  #diag-body { height: 1fr; padding: 0 1; }
  """

  def __init__(self, job, node=ALL, done=None):
    super().__init__()
    self.job, self.node, self.done = job, node, done
    self.crumbs = ["Jobs", job.jid, f"diagnostics {job.jid}" + (f" {node}" if node else "")] # (the last: the subtab's title)
    self.said = NOT_MEASURED # (the status, but while it measures)

  def compose_left(self):
    with Horizontal(id="diag-bar"):
      yield Button(icons.label("reload", "Again"), id="diag-again", compact=True, tooltip="measure again (r)")
    yield Static(id="diag-status")
    with VerticalScroll(id="diag-body"):
      yield Static(id="diag-text")

  def on_mount(self):
    self.sub_title = crumb_title(self.crumbs)
    self.action_again()

  @on(Button.Pressed, "#diag-again")
  def again_pressed(self, event):
    event.stop()
    self.action_again()

  def action_again(self):
    self.query_one("#diag-status", Static).update(Text(measuring_text(self.node), style="dim"))
    self.query_one("#diag-again", Button).disabled = True
    job, node = self.job, self.node or None
    in_background(self, lambda: runtime_diagnostics(job, node), self.measured, group="diagnostics",
                  name=f"diagnostics of job {job.jid}")

  def measured(self, result):
    self.query_one("#diag-again", Button).disabled = False
    error = (result or {}).get("error") # (None: it failed otherwise: said so)
    if error and self.said != NOT_MEASURED: # (what was measured before stays)
      self.notify(f"no diagnostics: {error}", severity="error", timeout=10)
    elif result is not None:
      self.said = NOT_MEASURED if error else measured_text(self.job.jid, self.node, result, datetime.now())
      self.query_one("#diag-text", Static).update(diagnostics_text(result))
    self.query_one("#diag-status", Static).update(Text(self.said, style="dim"))
    if result is not None and self.done is not None:
      self.done(result)

  def action_back(self):
    self.pop_back()
