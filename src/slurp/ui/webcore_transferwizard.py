"""The app's side of the web UI, for the transfer wizard (New transfer, Edit…: its steps, its check, the path picker):
commands of WebCore (ui/webui.py), each an async method that runs its work on Textual's loop through self.call(...)
where it changes the app's shared state. What the wizard shares with a transfer's view is in webcore_transfers.py (the
check of a draft, its probes, its login, transfer_save). The wizard that opens says panel.need_endpoints(who) (web/
transfers.py): the endpoints are in the snapshot, and what the keyring has is read again, as for the terminal's.

Here: what the wizard and its path picker ask of ONE END (an endpoint's id: "local", "tab:<destination>", a defined
endpoint's), whatever tab the browser or the terminal shows: what its tab knows (wizard_end), the folders of its
places, your Slurm accounts there, what the sources hold, a folder's listing, a new folder. What waits for a cluster
runs in a thread with THAT END's connection (remote.run_with: never the active tab's, never on a loop); an S3, SMB or
WebDAV endpoint is listed with rclone on this machine and a Globus collection through Globus, as the terminal's picker
does (their secrets are read from the keyring here, in the thread: they never go to a page).

What a tab is asked stops with who asked: a wizard or a picker passes its abort (a threading.Event of its own, set when
it closes or its page goes): the command the thread waits for is given up and killed on the cluster (remote.run_with:
a count of the sources may take minutes). rclone's and Globus's own calls are not stopped (they end by themselves)."""

import asyncio
import logging

from .. import endpointview as EV, files, transferwizard as TW
from ..cluster import remote
from ..transfer import endpoints as E, model as M

log = logging.getLogger("slurp")

LIST_LIMIT = 20000 # entries of a folder the picker lists (the terminal's)


STOPPED = "stopped: who asked is gone"

class NotThere(Exception):
  """An end that cannot be asked now: said to the page"""


class TransferWizardCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""

  def end_cluster(self, eid):
    """(any loop; to read only) The tab of an end: the tab with that destination, this machine's (its stand-in while no
    local tab is open); None: its tab is not open, or the end is no tab"""
    if eid == E.LOCAL:
      return E.this_machine(list(self.app.clusters))
    if isinstance(eid, str) and eid.startswith("tab:"):
      return M.find_tab(list(self.app.clusters), {"destination": eid[4:]})
    return None

  def end_connection(self, eid):
    """(any loop) (the tab of an end, its connection: None for this machine) for work in a thread; NotThere: its tab
    is not open or not connected (None would be this machine: the work would run here)"""
    cluster = self.end_cluster(eid)
    if cluster is None:
      raise NotThere("its tab is not open")
    if not cluster.destination:
      return cluster, None
    if cluster.connection is None or not cluster.connection.ready:
      raise NotThere(f"connect {cluster.name} first")
    return cluster, cluster.connection

  async def wizard_resolve(self, ref):
    """The endpoint of a transfer's end ({"endpoint": id, "tab": …}) that the endpoints offered do not have: a tab that
    is not open ("tab not open", with its name), an endpoint that was deleted -> endpoint_data (webcore_transfers.py)"""
    from .webcore_transfers import ForBrowsers
    if not isinstance(ref, dict) or not isinstance(ref.get("endpoint", ""), str):
      return None
    def resolve():
      m = self.app.transfers
      return self.endpoint_data(E.resolve(ForBrowsers(self), m.endpoint_store, ref, m.endpoint_status))
    return await self.call(resolve)

  async def wizard_end(self, eid):
    """What the tab of an end knows, as the wizard asks it -> {"home": its login directory ("": not connected, no
    tab), "tab": how a transfer names it (model.tab_ref; None: not open, no tab), "partition": the transfer partition
    of its site ("": none), "site": its site pack, "accounts": your Slurm accounts there (None: not looked up yet),
    "places": [(label, path)] (None: not looked up yet)}"""
    from ..transfer import plan as P
    from ..transfer.manager import site_of
    def facts():
      cluster = self.end_cluster(eid)
      if cluster is None:
        return {"home": "", "tab": None, "partition": "", "site": {}, "accounts": None, "places": None}
      return {"home": files.home_of(cluster), "tab": M.tab_ref(cluster), "partition": P.partition_of(cluster, site_of),
              "site": dict(site_of(cluster) or {}), "accounts": None if cluster.accounts is None else list(cluster.accounts),
              "places": None if cluster.places is None else [tuple(p) for p in cluster.places]}
    return await self.call(facts)

  async def wizard_test(self, eid):
    """A defined endpoint that was not tested in this session is tested now (the wizard: once, when it is chosen), as
    the terminal's wizard does; its state comes with the snapshot -> whether a test started"""
    def test():
      m = self.app.transfers
      d = m.endpoint_store.get(eid)
      if d is None:
        return False
      e = E.resolve(self.app, m.endpoint_store, {"endpoint": eid}, m.endpoint_status)
      if e.state != "not connected":
        return False
      m.test_globus(e) if e.kind == "globus" else m.test_s3(e)
      return True
    return await self.call(test)

  async def in_thread(self, eid, work, abort=None):
    """work() in a thread with the end's connection -> its result; NotThere, OSError and the engines' errors are the
    caller's. abort: the event of who asks (set: the command it waits for is stopped; NotThere)"""
    cluster, connection = self.end_connection(eid)
    try:
      return cluster, await asyncio.to_thread(remote.run_with, connection, lambda: work(cluster), abort)
    except remote.Cancelled: # (a BaseException: it would pass every except Exception up to the page's task)
      raise NotThere(STOPPED) from None

  async def wizard_places(self, eid, abort=None):
    """The places of an end's tab: [(label, path)] of its home, $SCRATCH, $PROJECT, … (looked up once, then kept with
    the tab: the terminal's too); [] where there is none to ask"""
    try:
      cluster, _ = self.end_connection(eid)
    except NotThere:
      return []
    home = files.home_of(cluster)
    if cluster.places is not None or not home:
      return [tuple(p) for p in cluster.places or ([("Home", home)] if home else [])]
    try:
      _, places = await self.in_thread(eid, lambda c: files.find_places(home), abort)
    except Exception as e:
      if str(e) != STOPPED:
        log.warning(f"looking up the directories of {cluster.name} failed: {e}")
      places = []
    def keep():
      if places and cluster.places is None:
        cluster.places = list(places)
      return [tuple(p) for p in cluster.places or [("Home", home)]]
    return await self.call(keep)

  async def wizard_accounts(self, eid, abort=None):
    """Your Slurm accounts on an end's cluster (sacctmgr; looked up once per tab, then kept with it) -> the list, None:
    they could not be looked up (not kept: asked again next time), or there is no cluster to ask"""
    from ..cluster.jobs import slurm_accounts
    cluster = self.end_cluster(eid)
    if cluster is None:
      return None
    if cluster.accounts is not None:
      return list(cluster.accounts)
    try:
      _, accounts = await self.in_thread(eid, lambda c: slurm_accounts(), abort)
    except Exception as e:
      if str(e) != STOPPED:
        log.warning(f"looking up your Slurm accounts on {cluster.name} failed: {e}")
      return None
    def keep():
      cluster.accounts = list(accounts)
      return list(cluster.accounts)
    return await self.call(keep)

  async def wizard_count(self, eid, paths, abort=None):
    """What paths of an end's tab hold (one find through each; a pattern: its matches) -> {path: {"bytes", "files",
    "dirs", "links"[, "matches"]} or None: not there}; None: it could not be counted (its tab is not connected, the
    count failed)"""
    from ..transfer import plan as P
    from ..transfer.host import Host
    paths = [p for p in paths if isinstance(p, str) and not TW.has_control(p)]
    try:
      _, found = await self.in_thread(eid, lambda c: P.count(Host(c), paths), abort)
    except Exception as e:
      if str(e) != STOPPED:
        log.warning(f"counting the sources failed: {e}")
      return None
    return found

  def end_lister(self, eid):
    """(on Textual's loop) How an end that is no tab is listed: its definition -> None: it is a tab"""
    return self.app.transfers.endpoint_store.get(eid)

  async def wizard_list(self, eid, path, abort=None):
    """A folder of an end, for the path picker -> (the folder as it is named, its entries: [{"name", "dir", "size",
    "mtime"}], "") or (None, None, why not). A tab: listed with its connection; S3, SMB, WebDAV: with rclone here;
    Globus: through Globus"""
    if not isinstance(path, str) or TW.has_control(path):
      return None, None, "a path: a line of text"
    definition = await self.call(self.end_lister, eid)
    def plain(entries):
      return [{"name": e["name"], "dir": bool(e["dir"]), "size": e.get("size") or 0, "mtime": e.get("mtime") or 0.0} for e in entries]
    try:
      if definition is not None:
        entries = await asyncio.to_thread(self.defined_list, definition, path)
        return TW.pick_where(path, True), plain(entries), ""
      from ..cluster.listing import listing
      _, entries = await self.in_thread(eid, lambda c: listing(path, LIST_LIMIT)[1], abort)
      return path, plain(entries), ""
    except (OSError, NotThere) as e:
      return None, None, str(e)
    except Exception as e: # (Globus, rclone: their words; without the password of a URL they may name)
      return None, None, EV.without_password(getattr(e, "words", None) or str(e))

  @staticmethod
  def defined_list(definition, path):
    """(a thread) A folder of a defined endpoint (the keyring is read here)"""
    if definition.kind in E.RCLONE_KINDS:
      from ..transfer import rclone as RC
      s3 = RC.Endpoint(definition)
      return RC.lsjson(s3.env, s3.path(path))
    from ..transfer import globus as G
    return G.ls(G.client(), definition.settings.get("collection"), path)

  @staticmethod
  def defined_mkdir(definition, path):
    """(a thread) A new folder of a defined endpoint, shown to be writable -> a note for people ("")"""
    if definition.kind in E.RCLONE_KINDS:
      from ..transfer import rclone as RC
      note = RC.make_folder(RC.Endpoint(definition), path)
    else:
      from ..transfer import globus as G
      note = G.call(G.client().operation_mkdir, definition.settings.get("collection"), path) # (its mkdir is the write test)
    return note if isinstance(note, str) else ""

  async def wizard_mkdir(self, eid, path, abort=None):
    """New folder… of the picker: the folder made on the end and shown to be writable (a tab: mkdir and a marker
    written and deleted in it; S3, SMB, WebDAV: rclone's; Globus: its mkdir) -> (why not: "" made, a note for people)"""
    if not isinstance(path, str) or TW.has_control(path) or not path.startswith("/"):
      return "a path: a line of text", ""
    definition = await self.call(self.end_lister, eid)
    def make(_cluster):
      result = remote.run_cmd(["sh", "-c", TW.MAKE_FOLDER, "sh", path], timeout=60, retry=False)
      return "" if result.returncode == 0 else (result.stderr or "").strip()[:200] or f"mkdir ended with {result.returncode}"
    try:
      if definition is not None:
        return "", EV.without_password(await asyncio.to_thread(self.defined_mkdir, definition, path))
      return (await self.in_thread(eid, make, abort))[1], ""
    except Exception as e:
      return EV.without_password(getattr(e, "words", None) or str(e)), ""
