"""The state of a tab's cluster (Health, a subtab; the overview uses its health): health, reservations,
occupancy, partitions, node topology"""

from rich.table import Table
from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Static
from ...resources import icons


from ...cluster.remote import in_background # noqa: F401 (the tests' stand-ins)
from ... import clusterinfo as CI
from ...clusterinfo import (  # noqa: F401 (moved to slurp/clusterinfo.py, for both frontends: their names here as before)
  cluster_health, cluster_info, HEALTH_STYLES, NODE_FLAGS, nodes_text, SECTIONS
)

def parts_text(parts):
  return Text.assemble(*parts) if parts else Text("")

def info_grid(info, parts=SECTIONS):
  """The sections of cluster_info() asked for, as one grid (a title row each)"""
  grid = Table.grid(padding=(0, 2))
  grid.add_column(style="bold", no_wrap=True)
  grid.add_column()
  for section in CI.info_sections(info, parts):
    if section["title"]:
      if grid.row_count:
        grid.add_row("", "")
      grid.add_row(Text(section["title"], style="bold underline"), "")
    for row in section["rows"]:
      if row[0] == "row":
        grid.add_row(parts_text(row[1]), parts_text(row[2]))
        continue
      table = Table(box=None, padding=(0, 1), header_style="bold")
      for col, justify in row[1]:
        table.add_column(col, justify=justify)
      for cells in row[2]:
        table.add_row(*[parts_text(c) for c in cells])
      grid.add_row("", table)
  return grid


class ClusterInfoScreen(ModalScreen):
  """Health: everything about the cluster of a tab (a window): health with the reasons, reservations, occupancy,
  partitions, node topology; the title (and the border's colour) says healthy, degraded or unhealthy and why"""
  DEFAULT_CSS = """
  ClusterInfoScreen { align: center middle; }
  #ci-dialog { width: 120; max-width: 98%; height: 90%; border: thick $accent; background: $surface; padding: 0 1; }
  #ci-dialog.-good { border: thick $success; }
  #ci-dialog.-warn { border: thick $warning; }
  #ci-dialog.-bad { border: thick $error; }
  #ci-title { height: auto; margin-bottom: 1; }
  #ci-body { height: 1fr; }
  #ci-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #ci-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close"), Binding("r", "reload", "Reload")]

  def __init__(self, cluster):
    super().__init__()
    self.cluster, self.info, self.fetching = cluster, None, False

  def compose(self):
    with Vertical(id="ci-dialog"):
      yield Static(id="ci-title")
      with VerticalScroll(id="ci-body"):
        yield Static(id="ci-info")
      with Horizontal(id="ci-buttons"):
        yield Button(icons.label("reload", "Reload"), id="ci-reload", variant="primary", compact=True)
        yield Button("Close", id="ci-close", compact=True)

  def on_mount(self):
    cached = (self.cluster.overview or {}).get("info") if isinstance(self.cluster.overview, dict) else None
    if cached:
      self.info = cached
      self.show()
    self.action_reload()

  @on(Button.Pressed, "#ci-close")
  def action_close(self):
    self.dismiss()

  def title_text(self):
    text = Text(icons.label("health", f"Health of {self.cluster.name}"), style="bold")
    dialog = self.query_one("#ci-dialog")
    for level in HEALTH_STYLES:
      dialog.remove_class(f"-{level}")
    if self.info is not None and not self.info["failed"]:
      dialog.add_class(f"-{cluster_health(self.info)[0]}")
    return text.append_text(parts_text(CI.title_parts(self.info, self.fetching)))

  @on(Button.Pressed, "#ci-reload")
  def action_reload(self, event=None):
    if event is not None:
      event.stop()
    if self.fetching:
      return
    c = self.cluster.connection
    if self.cluster.destination and (c is None or not c.ready):
      self.query_one("#ci-title", Static).update(self.title_text())
      self.query_one("#ci-info", Static).update(Text(f"Not connected to {self.cluster.destination}: Connect in the overview or "
                                                     "the job list, then load this again.", style="bold yellow"))
      return
    self.fetching = True
    self.query_one("#ci-title", Static).update(self.title_text())
    def loaded(info):
      if not self.is_attached:
        return
      self.fetching = False
      if info is not None:
        self.info = info
      self.show()
    self.app.load_overview(self.cluster, force=True, done=loaded) # (the tab's one load: the overview's, a browser's)

  def show(self):
    self.query_one("#ci-title", Static).update(self.title_text())
    if self.info is None:
      return
    if self.info["failed"]:
      self.shown = parts_text(CI.failed_parts(self.info))
    else:
      self.shown = info_grid(self.info)
    self.query_one("#ci-info", Static).update(self.shown)
