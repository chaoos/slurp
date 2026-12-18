"""The job list"""


from textual.binding import Binding
from textual.containers import Center, Horizontal, Vertical
from textual.widgets import (
  Button, Checkbox, Input, Label, Select, Static
)


from ...resources import icons
from ..widgets import ClickTable
from .base import SplitScreen

from ...joblist import COLUMNS, SINCE_CHOICES, SORT_KEYS, refresh_waits # noqa: F401 (the job list as data)

class MainScreen(SplitScreen):
  AUTO_REFRESH = True # (the app reloads the job list every refresh_seconds while it is shown; the title bar counts down)

  @property
  def last_refresh(self):
    """(the job list counts from its last load, by hand or not)"""
    cluster = self.app.cluster if self.app.clusters else None
    if cluster is not None and cluster.updated:
      return cluster.updated.timestamp()
    import time
    return self.__dict__.setdefault("_shown_at", time.time()) # (never loaded yet: from when it was shown)

  def refresh_waits(self):
    """Why the refresh that is due does not start (the countdown says it instead of 0:00): joblist.refresh_waits"""
    return refresh_waits(self.app.cluster if self.app.clusters else None)

  def auto_reload(self):
    if self.refresh_waits() is None:
      self.app.reload_cluster(self.app.cluster)

  """The job table"""
  SHOW_NOTABS = True
  BINDINGS = [
    Binding("slash", "filter", "Filter jobs"),
    Binding("escape", "clear_filter", "Clear filter", show=False),
    Binding("space", "app.toggle_group", "Open/close array", show=False),
    Binding("g", "app.toggle_collapse", "Group arrays"),
    Binding("exclamation_mark", "app.toggle_problems", "Only problems"),
    Binding("n", "app.new_script", "New job script"),
    Binding("m", "app.mark", "Mark"),
    Binding("M", "app.mark_all", "Mark all / none", show=False),
    Binding("c", "app.categorize", "Categorize"),
    Binding("K", "app.categories", "Categories", show=False),
  ]

  def compose_left(self):
    with Horizontal(id="toolbar"):
      yield Button(icons.label("reload", "Reload"), id="reload", variant="primary", compact=True)
      yield Label("finished since")
      yield Select(SINCE_CHOICES, value="1d", allow_blank=False, id="since-choice",
                   tooltip="also list the jobs that finished within this time", compact=True)
      yield Input("1d", id="since", placeholder="e.g. 3d12h", tooltip="s, m, h, d, w, mo, y, combined (1d12h); Enter: load", compact=True)
      yield Select([("my jobs", "me"), ("all my accounts", "all")], value="me", allow_blank=False, id="scope",
                   tooltip="whose jobs are listed: yours, or those of one or all of your Slurm accounts", compact=True)
      yield Checkbox("group arrays", value=True, id="collapse-arrays", compact=True,
                     tooltip="big arrays as one row (on) or every task individually (off) (g)")
    yield Static(id="status")
    yield ClickTable(id="jobs", cursor_type="row", zebra_stripes=True)
    yield Static(id="no-slurm")
    with Vertical(id="connect-panel"):
      yield Static(id="connect-note")
      with Center():
        yield Button(icons.label("connect", "Connect"), id="connect", variant="primary", compact=True, tooltip="log in to the cluster of this tab")
    yield Input(id="jfilter", placeholder=icons.label("filter", "filter jobs by name, command, ID, state, user, account, path, category… "
                                                                   "(cat:a/b: only that category)"))

  def action_filter(self):
    search = self.query_one("#jfilter", Input)
    search.add_class("visible")
    search.value = self.app.job_filter
    search.focus()

  def action_clear_filter(self):
    search = self.query_one("#jfilter", Input)
    if search.has_class("visible"):
      search.value = ""
      search.remove_class("visible")
      self.app.job_filter = ""
      self.app.populate()
      self.query_one("#jobs", ClickTable).focus()

  def on_screen_resume(self):
    """Back to the job list: draw it again if results came while another window was shown (the checks)"""
    cluster = self.app.cluster if self.app.clusters else None
    if cluster is not None and getattr(cluster, "stale_list", False) and cluster.loader is None:
      cluster.stale_list = False
      self.call_after_refresh(self.app.populate)

  def on_mount(self):
    self.app.main = self
    # the job list is the default mode; Textual does not register that one, so it could not be switched back to
    self.app._modes.setdefault(self.app.DEFAULT_MODE, lambda: self)
    from .overview import OverviewScreen
    self.app._modes.setdefault("overview", OverviewScreen) # (the first subtab of every tab: one screen for all of them)
    self.app.setup_job_columns()
    table = self.query_one("#jobs", ClickTable)
    table.focus()
    if self.app.clusters:
      self.app.activate_cluster(self.app.cluster_index, connect=False) # (no login at the start: Connect in the overview)
    else:
      self.set_class(True, "-no-tabs")
    self.app.restore_transfers() # (the subtabs of the Transfers tab, and the tab itself if it was shown)
