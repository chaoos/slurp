"""The fake core's part for the tabs themselves (nicekit.FakeCore): the app's own commands and snapshot
(ui/webcore_tabs.py's TabCommands, as they are) over the stand-in app (fake_transfers.TransferApp, which is a TabApp
too): its tabs are the core's rows with their ClusterState objects, added, changed and closed as the app does it in
short (the real app's own handling: tests/ui/test_web_core_tabs.py). What a command asks of the machine (ssh -G, the
ssh process's TCP connection) is answered from the test's knobs; the form's own looks (~/.ssh/config, the site packs,
a directory's listing, whether an identity file is there, ssh -G) are the real ones, in the test's HOME and XDG
directories (tabskit.ssh_home: ssh itself reads the user's config from the passwd entry's home, so a wrapper gives it
the test's).

A test's knobs (core.xfer is the stand-in app):
  core.xfer.unsaved: {a tab's uid: [the scripts with unsaved edits in slurp's terminal]} (a browser cannot close it)
  core.xfer.close_ends: {a tab's uid: {"shells", "others", "transfers"}} (what its close question counts)
  core.xfer.said: what every view was told of a tab ((name, message, severity, seconds, by)), core.xfer.told: what
    the views showing a tab were told ((uid, message, by)), core.xfer.notes: what the terminal was told
  core.ssh_config_answer (ssh -G's, for a connection window), core.tcp_answer (the ssh process's TCP connections)
  core.pump(): a second of the app (also the connection windows' snapshots)
The terminal shows the tab whose row says "in_tui"."""
from slurp import connview as CV, sshform as SF
from slurp.cluster import remote
from slurp.ui.webcore_tabs import TabCommands


class TabApp:
  """The app, as the tabs' commands ask it (a base of fake_transfers.TransferApp: its core, notify and publish are
  that one's)"""
  RECONNECT_DELAYS = remote.RECONNECT_DELAYS

  def setup_tabs(self):
    self.unsaved, self.close_ends, self.said, self.told = {}, {}, [], []

  @property
  def cluster(self):
    """The tab slurp's terminal shows (the row that says in_tui; none does: the first)"""
    shown = next((row["id"] for row in self.core.rows if row.get("in_tui")), None)
    clusters = self.clusters
    return next((c for c in clusters if c.uid == shown), clusters[0] if clusters else None)

  def row_of(self, cluster):
    """The tab's row as the pages get it (the app's WebCore.update, in short)"""
    from nicekit import tab
    c = cluster.connection
    if not cluster.destination:
      return tab(cluster.uid, cluster.name, "the machine slurp runs on", "● local", "good")
    state = getattr(c, "state", "new") if c is not None else "new"
    ready = bool(c is not None and getattr(c, "ready", False))
    return tab(cluster.uid, cluster.name, cluster.destination, "● healthy · 12 ms" if ready else "◌ connecting" if state == "connecting" else "○ not connected",
               "good" if ready else "warn", cluster.destination, state, ready=ready, needs_login=state in ("new", "closed"))

  def refresh_row(self, cluster):
    rows = self.core.rows
    old = next((i for i, row in enumerate(rows) if row["id"] == cluster.uid), None)
    new = {**self.row_of(cluster), **({"in_tui": rows[old].get("in_tui", False)} if old is not None else {})}
    if old is None:
      rows.append(new)
    else:
      rows[old] = new

  def add_cluster(self, destination, activate=True, by=None):
    """A new tab (ui/app.py's add_cluster, in short): a row and its ClusterState; said"""
    from slurp.cluster import sshsetup
    from slurp.state import ClusterState
    where, full, pre_login, fallback, name = SF.parsed(destination)
    cluster = ClusterState(sshsetup.label(full) if full else name or where or "Local", where or None)
    cluster.ssh, cluster.pre_login, cluster.pre_login_fallback = full, pre_login if where else "", fallback if where else False
    # (a uid of its own: the app's counter gives small numbers, which may be those the tests gave their tabs' rows)
    cluster.uid = max([1000, *self.core.clusters, *(row["id"] for row in self.core.rows)]) + 1
    self.core.clusters[cluster.uid] = cluster
    self.refresh_row(cluster)
    self.core.calls.append(("add_cluster", where, activate))
    self.tab_said(cluster.name, SF.added_notice(SF.facts(cluster), by), by)
    return cluster

  def offline(self, cluster):
    from slurp import joblist
    return joblist.offline(cluster)

  def connect_from_view(self, cluster):
    self.core.calls.append(("connect", cluster.uid))
    return True

  def apply_ssh_settings(self, cluster, result, by=None):
    if result is None or cluster.uid not in self.core.clusters:
      return "" if result is None else "its tab is closed"
    done = SF.apply(cluster, result)
    if "error" in done:
      return done["error"]
    self.refresh_row(cluster)
    said = SF.settings_notice(done["before"], done["after"], by, done["ready"] and done["changed"])
    if said is not None:
      self.tab_said(cluster.name, said, by)
    return ""

  def close_facts(self, cluster):
    return {"remote": bool(cluster.destination), "shells": 0, "others": 0, "transfers": 0, **self.close_ends.get(cluster.uid, {})}

  def unsaved_in(self, cluster):
    return list(self.unsaved.get(cluster.uid, []))

  def close_cluster(self, cluster, by=None):
    if self.core.clusters.pop(cluster.uid, None) is None:
      return
    self.core.rows[:] = [row for row in self.core.rows if row["id"] != cluster.uid]
    self.core.calls.append(("close_cluster", cluster.uid))
    self.tab_said(cluster.name, SF.closed_notice(cluster.name, by), by)

  def reconnect_from_view(self, cluster, by=""):
    self.core.calls.append(("reconnect", cluster.uid))
    self.tab_told(cluster, CV.reconnect_notice(cluster.name, by), by)
    return True

  def disconnect(self, cluster, by=None, tell=False):
    self.core.calls.append(("disconnect", cluster.uid))
    cluster.connection = None
    self.refresh_row(cluster)
    if tell:
      self.tab_told(cluster, CV.disconnect_notice(cluster.name, by), by)

  def tab_said(self, name, said, by=None):
    text, severity, seconds = said
    self.said.append((name, text, severity, seconds, by))
    if by is not None:
      self.notify(text, title=name, severity=severity, timeout=seconds)
    self.core.tabs_changed()
    self.publish(None, "tab-notice", (name, text, severity, seconds))

  def tab_told(self, cluster, said, by=None):
    text, severity, seconds = said
    self.told.append((cluster.uid, text, by))
    if by is not None:
      self.notify(text, title=cluster.name, severity=severity, timeout=seconds)
    self.publish(cluster, "notice", (cluster.name, text, severity))


class FakeTabCommands(TabCommands):
  """The app's TabCommands over the stand-in app; what waits for the machine is answered from the knobs"""

  def setup_tabs(self):
    """(FakeCore.__init__) The state WebCore.__init__ makes, and the knobs"""
    self.conn_viewers, self.conn_data, self.conn_facts = {}, {}, {}
    self.pages_away = set()
    self.ssh_config_answer = {"user": "me", "hostname": "daint.alps.cscs.ch", "port": "22"}
    self.tcp_answer = []

  def web_server(self):
    return self.server

  def look_config(self, destination, args):
    return dict(self.ssh_config_answer)

  def look_tcp(self, pid):
    return list(self.tcp_answer)

  def pump(self):
    """A second of the app: the connection windows' snapshots (the pages open: as the server knows them), then the
    links' and the transfers'"""
    self.connections_update(tuple(self.server.pages) if self.server is not None else None)
    super().pump()
