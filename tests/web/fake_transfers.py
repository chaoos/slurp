"""The fake core's part for the transfers (nicekit.FakeCore): the app's own commands and snapshot
(ui/webcore_transfers.py's TransferCommands, as they are) over a stand-in app that holds a REAL manager
(slurp.transfer.manager.Manager: free of Textual), its stores in the test's XDG directories. What the manager's threads
hand over runs when the test says so (pump()), on the test's loop; what the app would publish goes through
core.server (if a test gives it), as the app's.

A test's knobs: core.manager (the Manager: add transfers to it, change them, manager.changed(t)), core.add_tab(uid,
cluster) (a ClusterState as a tab, with the id of its row), core.xfer.notes (what the terminal was told),
core.xfer.deleted (the terminal's part of a Delete), core.xfer.kinds, core.pump() (a second of the app: what the
manager's threads handed over, its tick, the snapshot), core.transfer(name, ...) (a transfer between two tabs, added)."""
import queue
import types

from slurp.transfer import endpoints as E, model as M
from slurp.transfer.manager import Manager
from slurp.ui.webcore_transfers import TransferCommands

from fake_links import LinkApp


class TransferApp(LinkApp):
  """The app, as the manager and the transfers' commands ask it: the tabs (the core's ClusterState objects, in the
  order of its rows), the manager, notify (kept: notes), call_from_thread (queued: pump), what it publishes; and as the
  links' commands ask it (fake_links.LinkApp)"""
  def __init__(self, core):
    self.core = core
    self.calls = queue.Queue()
    self.notes = []       # (message, severity, title, seconds): what the terminal was told
    self.deleted = []     # the ids whose terminal's part of a Delete ran (transfer_deleted)
    self.published = []   # (topic, data)
    self.in_transfers = False
    self.kinds = {"ssh": "", "globus": "", "s3": "", "smb": "", "webdav": ""}
    self.webui = types.SimpleNamespace(running=True, publish=self.publish)
    self.setup_links()
    self.transfers = Manager(self, M.Store(), E.EndpointStore())
    self.transfers.listeners.append(core.transfers_changed)
    self.transfers.notices.append(lambda t, message, severity, seconds:
                                  self.publish(None, "transfer-notice", (t.id, t.name, message, severity, seconds)))

  @property
  def clusters(self):
    order = [row["id"] for row in self.core.rows]
    return sorted(self.core.clusters.values(), key=lambda c: order.index(c.uid) if c.uid in order else len(order))

  def call_from_thread(self, fn, *args):
    self.calls.put((fn, args))

  def notify(self, message, title="", severity="information", timeout=None):
    self.notes.append((message, severity, title, timeout))

  def login_visible(self, cluster):
    return False

  def publish(self, cluster, topic, data=None):
    self.published.append((topic, data))
    if self.core.server is not None:
      self.core.server.push(cluster.uid if cluster is not None else None, topic, data)

  def endpoint_kinds(self):
    return dict(self.kinds)

  def transfer_deleted(self, t):
    self.deleted.append(t.id)

  def add_cluster(self, destination, activate=True):
    """A tab opened again (Open its tab): a row and its ClusterState"""
    from nicekit import tab
    from slurp.state import ClusterState
    where = (destination.get("ssh") or {}).get("host") or destination.get("destination") or ""
    cluster = ClusterState(where, where)
    # (a uid of its own: the app's counter gives small numbers, which may be those the tests gave their tabs' rows)
    cluster.uid = max([1000, *self.core.clusters, *(row["id"] for row in self.core.rows)]) + 1
    cluster.pre_login = destination.get("pre_login", "")
    self.core.rows.append(tab(cluster.uid, where, where, "○ not connected", "warn", where, "new", ready=False, needs_login=True))
    self.core.clusters[cluster.uid] = cluster
    self.core.calls.append(("add_cluster", where, activate))
    return cluster

  def connect_from_view(self, cluster):
    self.core.calls.append(("connect", cluster.uid))
    return True

  def pump(self):
    while True:
      try:
        fn, args = self.calls.get_nowait()
      except queue.Empty:
        return
      fn(*args)


class FakeTransferCommands(TransferCommands):
  """The app's TransferCommands over the stand-in app: what a page reads (transfers()) and its commands are the
  app's own code; self.call runs at once (the test's loop stands for Textual's too)"""
  server = None

  def setup_transfers(self):
    """(FakeCore.__init__) The state WebCore.__init__ makes"""
    from slurp import transferlist
    self.transfer_data = transferlist.no_snapshot()
    self.transfer_viewers, self.transfer_copies, self.transfer_kept = {}, {}, {}
    self.transfer_dirty, self.transfer_asking = set(), set()
    self.transfer_flush = False
    self.xfer_app = None

  @property
  def xfer(self):
    """The stand-in app (made on first use: its stores in the XDG directories of the test)"""
    if self.xfer_app is None:
      self.xfer_app = TransferApp(self)
    return self.xfer_app

  app = xfer # (as WebCore's: the commands ask self.app)

  @property
  def manager(self):
    return self.xfer.transfers

  async def call(self, fn, *args):
    return fn(*args)

  def update(self):
    return False

  def add_tab(self, uid, cluster):
    """A ClusterState as the tab of the row with that id (its uid: the row's)"""
    cluster.uid = uid
    self.clusters[uid] = cluster
    return cluster

  def transfer(self, name, src=None, dst=None, paths=("/data/run",), path="/scratch/in", **fields):
    """A transfer between two tabs (ClusterState; None: this machine), added to the manager -> it"""
    def ref(cluster, **more):
      if cluster is None:
        return {"endpoint": E.LOCAL, "name": "Local", "tab": {"destination": None, "name": "Local"}, **more}
      return {"endpoint": E.tab_id(cluster), "name": cluster.name, "tab": M.tab_ref(cluster), **more}
    t = M.Transfer(M.new_id(), name, ref(src, paths=list(paths)), ref(dst, path=path), **fields)
    self.manager.add(t)
    return t

  def pump(self):
    """A second of the app: what the manager's threads handed over, its tick, the snapshot (published when it differs)"""
    self.xfer.pump()
    self.manager.tick()
    self.transfers_update()
