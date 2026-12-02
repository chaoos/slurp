"""The overview of a tab, shown when none of its subtabs is open (at the start, and after the last one closed): in its
middle, what the cluster is, its health and the SSH session, and the ways on: the job list, the quota, the health.
Not connected: Connect, with the state of the connection."""

from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Center, Horizontal, Vertical
from textual.widgets import Button, Static

from ... import overviewview as OV
from ...resources import icons
from ..widgets import open_clicked_url, url_text
from .base import SplitScreen
from .clusterinfo import cluster_health, cluster_info, HEALTH_STYLES # noqa: F401 (as before)

STALE = OV.STALE # seconds: the cluster is asked again when the overview is shown after this long

def parts_text(parts):
  """Parts as a Text; a "link <url>" part as a link a click opens"""
  text = Text()
  for part, style in parts:
    text.append_text(url_text(style[5:], part) if style.startswith("link ") else Text(part, style=style))
  return text

class OverviewScreen(SplitScreen):
  """What a tab shows while none of its subtabs is open"""
  DEFAULT_CSS = """
  #ov-middle { height: 1fr; align: center middle; }
  #ov-card { width: 72; max-width: 95%; height: auto; border: round $panel-lighten-2; padding: 1 2; }
  #ov-card Static { width: 100%; text-align: center; }
  #ov-name { text-style: bold; }
  #ov-about { color: $text-muted; margin-bottom: 1; }
  #ov-links { width: auto; height: auto; }
  #ov-card Center { width: 100%; height: auto; margin-top: 1; }
  #ov-links Button { margin: 0 1; }
  #ov-card #ov-no-slurm { width: auto; margin: 0 1; }
  #ov-site { color: $text-muted; margin-top: 1; }
  """
  BINDINGS = [Binding("r", "reload_overview", "Reload"), Binding("j", "jobs", "Jobs")]

  def compose_left(self):
    with Vertical(id="ov-middle"):
      with Vertical(id="ov-card"):
        yield Static(id="ov-name")
        yield Static(id="ov-about")
        yield Static(id="ov-health")
        yield Static(id="ov-ssh")
        yield Static(id="ov-transfers")
        with Center():
          with Horizontal(id="ov-links"):
            yield Button(icons.label("jobs", "Jobs"), id="ov-jobs", variant="primary", compact=True, tooltip=OV.tip("jobs"))
            yield Static(id="ov-no-slurm")
            yield Button(icons.label("quota", "Quota"), id="ov-quota", compact=True, tooltip=OV.tip("quota"))
            yield Button(icons.label("health", "Health"), id="ov-info", compact=True,
                         tooltip=OV.tip("health"))
        with Center(id="ov-connect-row"):
          yield Button(icons.label("connect", "Connect"), id="ov-connect", variant="primary", compact=True, tooltip=OV.tip("connect"))
        with Center(id="ov-disconnect-row"):
          yield Button(icons.label("disconnect", "Disconnect"), id="ov-disconnect", compact=True, tooltip=OV.tip("disconnect"))
        with Center(id="ov-config-row"):
          yield Button(icons.label("options", "SSH settings…"), id="ov-config", compact=True,
                       tooltip=OV.tip("config"))
        yield Static(id="ov-site")

  def on_mount(self):
    super().on_mount()
    self.set_interval(1, self.tick)
    self.call_after_refresh(self.refresh_overview)

  def on_screen_resume(self):
    self.refresh_overview()

  def tick(self):
    if self.app.screen is self:
      self.refresh_overview()

  @property
  def cluster(self):
    return self.app.cluster

  def data(self, cluster):
    return OV.data(cluster)

  def refresh_overview(self, force=False):
    """Ask the cluster (in the background) if it can be asked and the last answer is old, then show"""
    if not self.is_mounted or not self.app.clusters:
      return
    cluster = self.cluster
    d = self.data(cluster)
    if OV.reachable(cluster) and not cluster.no_slurm and not d.get("loading") and (force or OV.due(d)):
      self.load(cluster)
    self.show()

  def load(self, cluster):
    """The tab's one load of the overview (the app's: a browser's overview, Health, and this one share it)"""
    def done(info):
      if self.is_mounted and self.app.clusters and self.cluster is cluster:
        self.show()
    self.app.load_overview(cluster, force=True, done=done)

  def action_reload_overview(self):
    self.refresh_overview(force=True)

  def action_jobs(self):
    if not self.cluster.no_slurm:
      self.app.show_view(None)

  @on(Button.Pressed, "#ov-jobs")
  def jobs_pressed(self, event):
    event.stop()
    self.action_jobs()

  @on(Button.Pressed, "#ov-quota")
  def quota_pressed(self, event):
    event.stop()
    self.app.action_quota()

  @on(Button.Pressed, "#ov-info")
  def info_pressed(self, event):
    event.stop()
    self.app.action_cluster_info()

  @on(Button.Pressed, "#ov-connect")
  def connect_pressed(self, event):
    event.stop()
    self.app.connect_tab()
    self.show()

  @on(Button.Pressed, "#ov-config")
  def config_pressed(self, event):
    event.stop()
    self.app.edit_ssh_settings(self.cluster)

  @on(Button.Pressed, "#ov-disconnect")
  def disconnect_pressed(self, event):
    event.stop()
    if self.cluster.destination:
      self.app.disconnect(self.cluster, tell=True)
    self.show()

  def on_click(self, event):
    if open_clicked_url(self.app, event): # (the site's status page, its docs)
      event.stop()
      return
    if getattr(event.widget, "id", None) == "ov-transfers" and self.app.transfers.summary_for(self.cluster): # (its transfers)
      event.stop()
      self.app.show_transfers()

  # ---- what it shows
  def show(self):
    if not self.is_mounted:
      return
    q = lambda sel: self.query_one(sel)
    cluster = self.cluster if self.app.clusters else None
    d = self.data(cluster) if cluster else {}
    info = d.get("info")
    state = self.app.connect_state(cluster) if cluster else None
    c = cluster.connection if cluster and cluster.destination else None
    live = cluster is not None and (not cluster.destination or (c is not None and c.ready)) # (its session answers)
    connected = cluster is not None and state is None and live
    lines = {"#ov-name": Text(icons.label("cluster" if cluster.destination else "local", cluster.name), style="bold") if cluster else Text(""),
             "#ov-about": self.about(cluster, info) if cluster else Text(""),
             "#ov-health": self.health(cluster, d, info) if connected else Text(""),
             "#ov-ssh": self.ssh(cluster, state, live) if cluster else Text(""),
             "#ov-transfers": Text(self.app.transfers.summary_for(cluster), style="cyan") if cluster else Text(""),
             "#ov-site": self.site(cluster) if cluster else Text("")}
    for sel, text in lines.items():
      q(sel).update(text)
      q(sel).display = bool(text.plain.strip()) # (no empty lines)
    q("#ov-links").display = connected
    q("#ov-connect-row").display = state == "idle"
    q("#ov-disconnect-row").display = c is not None and c.state not in ("new", "closed") and state != "idle"
    button = q("#ov-disconnect")
    label = icons.label("disconnect", "Disconnect" if live else "Abort") # (not connected yet: the login is given up)
    if str(button.label) != label:
      button.label = label
      button.tooltip = OV.tip("disconnect" if live else "abort")
      # (its width follows the label: Abort → Disconnect; a hidden row would keep the narrow one)
      button.refresh(layout=True)
      q("#ov-disconnect-row").refresh(layout=True)
    q("#ov-config-row").display = bool(cluster and cluster.destination)
    if connected:
      jobs = q("#ov-jobs")
      jobs.display = not cluster.no_slurm
      q("#ov-no-slurm").display = cluster.no_slurm
      q("#ov-no-slurm").update(Text("No Slurm available", style="yellow"))
      label = self.jobs_label(cluster)
      if str(jobs.label) != label:
        jobs.label = label

  def about(self, cluster, info):
    """A line about the cluster: the site, Slurm's version, nodes and partitions"""
    return Text(OV.about(cluster, info, self.pack(cluster)))

  def health(self, cluster, d, info):
    return parts_text(OV.health(cluster, d, info, self.app.spinner()))

  def ssh(self, cluster, state, live=True):
    """The SSH session: its state (as the footer has it); not connected: what happened, and Connect; while it
    connects: what ssh printed last (a changed host key: said plainly)"""
    if not cluster.destination:
      return Text("")
    if state in ("idle", "connecting"):
      return parts_text(OV.ssh(cluster.destination, state, live, [], [], OV.idle_why(cluster) if state == "idle" else ""))
    text = self.app.connection_text(cluster)
    if not live:
      text.append_text(parts_text(OV.ssh(cluster.destination, state, live, [], self.ssh_said(cluster))))
    return text

  def ssh_said(self, cluster):
    """The last lines of the login's terminal (what ssh printed)"""
    return OV.ssh_said(cluster)

  def jobs_label(self, cluster):
    return icons.label("jobs", OV.jobs_text(cluster))

  def pack(self, cluster):
    return OV.find_pack(cluster)

  def site(self, cluster):
    """The site pack of the tab (its name and version) and the site's status page and documentation (a click opens
    them), if a pack knows the site"""
    return parts_text(OV.site(cluster, self.pack(cluster), icons.label))
