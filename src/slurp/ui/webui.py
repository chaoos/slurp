"""The app's side of the web UI (slurp.web: NiceGUI in this process): starting and stopping it with the web view, what
its pages show (built here, on Textual's loop, and handed over as plain data), and the session holder's web commands:
the web links' own tokens, the web UI's socket, the end of a link. See links/holder.py and
docs/remote/web-access.md."""

import asyncio
import logging
import threading
import time

from ..cluster import remote
from ..links import holder
from ..links.phones import phone_id
from .webcore_actions import ActionCommands
from .webcore_cancel import CancelCommands
from .webcore_checks import CheckCommands
from .webcore_diagnostics import DiagnosticCommands
from .webcore_docs import DocCommands
from .webcore_endpoints import EndpointCommands
from .webcore_h5 import H5Commands
from .webcore_links import LinkCommands, empty as no_links
from .webcore_options import OptionCommands
from .webcore_overview import OverviewCommands
from .webcore_phones import PhoneCommands
from .webcore_shells import ShellCommands
from .webcore_storage import StorageCommands
from .webcore_tabs import TabCommands
from .webcore_transfers import TransferCommands, empty as no_transfers
from .webcore_transferwizard import TransferWizardCommands

log = logging.getLogger("slurp")


class WebCore(CheckCommands, DiagnosticCommands, ActionCommands, CancelCommands, ShellCommands, TransferCommands,
              TransferWizardCommands, EndpointCommands, LinkCommands, TabCommands, OptionCommands, OverviewCommands,
              StorageCommands, H5Commands, DocCommands, PhoneCommands):
  """What the web UI gets of the app (web/ imports nothing of slurp.ui: the app hands it this). On NiceGUI's loop it
  reads plain data the app builds on Textual's loop (update) and the tabs' shared objects (ClusterState: read only), and
  hears what the app publishes (WebServer.push, web/hub.py). What changes the app's state runs on Textual's loop:
  call()."""
  def __init__(self, app):
    self.app = app
    self.rows = ()
    self.loop = None # Textual's loop (taken by WebUI.tick)
    self.taps = {} # a browser's sink of a login -> the login (TerminalSession) it taps
    self.pages_away = set() # the pages (client ids) that are open in no browser now, of a locked phone (web/away.py; as of the last second): nothing is asked for them
    # the transfers (webcore_transfers.py)
    self.transfer_data = no_transfers() # the last snapshot: replaced as a whole on Textual's loop, only read elsewhere
    self.transfer_viewers = {}  # (a page's client id, a view's name) -> (the transfers it shows, whether the endpoints)
    self.transfer_counted = {}  # ... -> the transfers it shows, of those that are not away: as counted into manager.shown
    self.transfer_copies = {}   # id -> (its fingerprint, its copy): a transfer is copied again only when it changed
    self.transfer_dirty = set() # ids the manager said changed (None: something else) since the last snapshot
    self.transfer_flush = False # a snapshot is due in this turn of the loop
    self.transfer_asking = set() # ids whose login is being looked at
    self.transfer_kept = {}     # what was asked of the keyring, kept (the kinds of endpoints)
    # the links and the drives (webcore_links.py)
    self.link_data = no_links() # the last snapshot: replaced as a whole on Textual's loop, only read elsewhere
    self.link_mark = None       # what it was built of: (what every page shows, what only a list or a window shows)
    self.link_flush = False     # a snapshot is due in this turn of the loop
    self.link_viewers = {}      # (a page's client id, a view's name) -> the tab whose drive it shows with the links
    self.link_pages = {}        # a page's client id -> the web link it came through (WebServer.pages, as of the last second)
    self.link_probes = {}       # a tab's uid -> (its sftp-server, the folders a drive link offers), as last looked up
    self.link_making = set()    # the web links being made for a page (each a marker: the web view stays meanwhile)
    # the connection windows (webcore_tabs.py)
    self.conn_viewers = {}      # (a page's client id, a view's name) -> the tab whose connection window it shows
    self.conn_data = {}         # a tab's uid -> its window's last snapshot (replaced as a whole; None: its tab is closed)
    self.conn_facts = {}        # a tab's uid -> what its window asked of the machine (ssh -G, the ssh process's TCP)
    # the overview, Health, Quota, scratch, HDF5, the documents, the updates (webcore_overview.py, webcore_storage.py,
    # webcore_h5.py, webcore_docs.py)
    self.scratch_viewers = {}   # (a page's client id, a view's name) -> the tab whose old files in scratch it shows
    self.h5_files = {}          # a handle -> an HDF5 file a page's view has open (webcore_h5.OpenFile)

  def tabs(self):
    return list(self.rows)

  def cluster(self, uid):
    """The tab with that id (ClusterState: read only), None if it is gone"""
    return next((c for c in list(self.app.clusters) if c.uid == uid), None)

  async def call(self, fn, *args):
    """(on NiceGUI's loop) fn(*args) on Textual's loop, where the app's state changes; its result (its error: raised).
    NiceGUI's loop is not held meanwhile (app.call_from_thread would hold it: every browser would wait)."""
    loop = self.loop
    if loop is None or loop.is_closed():
      raise RuntimeError("slurp is ending")
    async def run():
      return fn(*args)
    coro = run()
    try:
      future = asyncio.run_coroutine_threadsafe(coro, loop)
    except BaseException: # (its loop closed meanwhile: "Event loop is closed")
      coro.close() # (else a RuntimeWarning: never awaited)
      raise
    return await asyncio.wrap_future(future)

  # ---- commands (on NiceGUI's loop; each runs on Textual's loop, through the app's own code)
  def on_tab(self, uid, fn, *args):
    cluster = self.cluster(uid)
    return fn(cluster, *args) if cluster is not None else None

  async def connect(self, uid):
    """Connect the tab (log in): True if a login started"""
    return await self.call(self.on_tab, uid, self.app.connect_from_view)

  async def login_again(self, uid):
    return await self.call(self.on_tab, uid, self.app.login_again_from_view)

  async def login_close(self, uid):
    """✕ on the login: gives up the connection"""
    return await self.call(self.on_tab, uid, self.app.close_login_from_view)

  async def login_view(self, uid, sink):
    """Show the tab's login in a browser: sink(kind, data) gets what to draw first ("reset": its snapshot, size, end),
    then its output, size and end (called on Textual's loop: the sink hands it over to NiceGUI's loop itself, in this
    order) -> that first one, None without a login. The snapshot and the start of the tap are taken at once, and the
    snapshot goes through the sink ahead of what follows: nothing is lost or doubled in between."""
    def view(cluster):
      t = cluster.login_terminal
      if t is None:
        return None
      self.drop_tap(sink)
      t.taps.append(sink)
      self.taps[sink] = t
      first = {"session": id(t), "snapshot": t.snapshot(), "size": t.size, "done": t.done, "code": t.code, "title": t.title}
      sink("reset", first)
      return first
    return await self.call(self.on_tab, uid, view)

  async def login_unview(self, sink):
    await self.call(self.drop_tap, sink)

  def drop_tap(self, sink):
    t = self.taps.pop(sink, None)
    if t is not None and sink in t.taps:
      t.taps.remove(sink)

  async def login_write(self, uid, data):
    """The browser's keys to the tab's login (bytes)"""
    def write(cluster):
      t = cluster.login_terminal
      if t is not None and not t.done:
        t.write(data)
    await self.call(self.on_tab, uid, write)

  # ---- the job list (the tab's one load, shared by every view)
  async def reload(self, uid):
    """Reload the tab's job list, as the TUI's Reload (a load that runs is replaced) -> None, or why not"""
    def reload(cluster):
      if cluster.destination and cluster.connection is None:
        return f"not connected to {cluster.destination}"
      self.app.reload_cluster(cluster)
      return None
    return await self.call(self.on_tab, uid, reload)

  async def refresh_due(self, uid):
    """A view's automatic refresh is due: the load starts, unless it waits (another view started it already)"""
    def due(cluster):
      from .. import joblist
      if joblist.refresh_waits(cluster) is None:
        self.app.reload_cluster(cluster)
    await self.call(self.on_tab, uid, due)

  async def fetch_scripts(self, uid, ids):
    """A view shows these jobs and arrays, whose batch scripts are not here (app.fetch_scripts)"""
    await self.call(self.on_tab, uid, self.app.fetch_scripts, ids)

  async def abort(self, uid):
    """Abort the tab's load -> "files", "list" (app.abort_load), None"""
    return await self.call(self.on_tab, uid, self.app.abort_load)

  async def set_since(self, uid, value):
    """The tab's "finished since" (shared: the tab's one list), kept for the next start; its list loads again -> None,
    or why it does not (to the browser that set it)"""
    def since(cluster):
      cluster.since_value = value
      self.app.save_tabs()
      if cluster is self.app.cluster:
        self.app.update_since_widgets()
      return self.load_again(cluster)
    return await self.call(self.on_tab, uid, since)

  def load_again(self, cluster):
    """(on Textual's loop) The tab's list loads again (its since or scope changed) -> None, or why not"""
    if cluster.destination and cluster.connection is None:
      return f"not connected to {cluster.destination}: the list loads once you are logged in"
    self.app.reload_cluster(cluster)
    return None

  async def set_scope(self, uid, value):
    """Whose jobs the tab lists (shared: the tab's one list), kept for the next start; its list loads again"""
    def scope(cluster):
      cluster.scope = value
      self.app.save_tabs()
      if cluster is self.app.cluster:
        self.app.update_scope_select()
        self.app.setup_job_columns()
      return self.load_again(cluster)
    return await self.call(self.on_tab, uid, scope)

  async def set_auto_refresh(self, on):
    """Automatic refreshing on or off (one setting, the TUI's too)"""
    def auto(_):
      from ..config import update_config
      update_config(auto_refresh=on)
      self.app.show_refresh_timer()
    await self.call(auto, None)

  def update(self):
    """(on Textual's loop) The tabs and the state of their connections -> whether they changed"""
    rows = []
    for cluster in self.app.clusters:
      c = cluster.connection
      if not cluster.destination:
        where, level, words = "the machine slurp runs on", "good", "local" # (in a page "this machine" is the browser's computer)
      elif c is None:
        where, level, words = cluster.destination, "warn", "not connected"
      else:
        where = c.identity if c.ready and c.identity else cluster.destination
        level, words = remote.connection_health(c)
        if c.ready and c.latency is not None:
          words += f" · {c.latency * 1000:.0f} ms"
      # (the dot as on the TUI's tabs: ● connected, ◌ connecting or not answering, ○ not connected)
      dot = ("●" if not cluster.destination or c is not None and c.ready and (c.responding() or 0) <= remote.PING_SLOW
             else "○" if c is None or c.state in ("new", "closed") else "◌")
      t = cluster.login_terminal
      login = None
      if t is not None:
        printed = t.vt is not None and any(line.strip() for line in t.vt.display) # (pyte's screen: read here only)
        login = {"session": id(t), "done": t.done, "code": t.code, # (may need the user: as the TUI's login_visible)
                 "may_need_user": bool(c is not None and c.state == "connecting" and printed and time.monotonic() - c.connecting_since > 1)}
      # (the state of its session as the TUI's footer says it; a browser that shows the login: "log in below")
      status, _ = remote.connection_status(cluster)
      status_login, _ = remote.connection_status(cluster, shows_login=True, login_where="below")
      # (its site's status page while the login fails: as the TUI's footer says it)
      failing = c is not None and (c.state not in ("new", "closed", "ready", "connecting") or c.state == "connecting" and cluster.attempts > 1)
      from ..sites import status_page
      rows.append({"id": cluster.uid, "name": cluster.name, "where": where, "connection": f"{dot} {words}", "level": level,
                   "status": status, "status_login": status_login, "loading": cluster.loader is not None,
                   "status_page": status_page(cluster.name, cluster.destination) if failing and cluster.destination else None,
                   "destination": cluster.destination, "state": "local" if not cluster.destination else c.state if c is not None else "new",
                   "wanted": bool(c is not None and c.wanted), "ready": bool(not cluster.destination or c is not None and c.ready),
                   "needs_login": self.app.needs_login(cluster), "login": login, "in_tui": cluster is self.app.cluster})
    rows = tuple(rows)
    changed, self.rows = rows != self.rows, rows
    return changed

class WebUI:
  """The web UI of this slurp: started with the web view (W), stopped with it. The web commands go to the holder over
  the app's own connection (holder.control: web_channel)."""
  def __init__(self, app):
    self.app = app
    self.core = WebCore(app)
    self.server = None # slurp.web.server.WebServer, once started
    self.lock = threading.Lock() # (start and stop run on worker threads)
    self.healing = False

  @property
  def running(self):
    return self.server is not None and self.server.running

  @property
  def active(self):
    """It runs, or it is being started (slurp's end then waits for that, and stops it)"""
    return self.server is not None or self.lock.locked()

  @staticmethod
  def request(cmd, timeout=5, **kw):
    return holder.control(cmd, timeout=timeout, **kw)

  def start(self):
    """(a worker) The holder's web view (web_start), then the web UI in this process, registered with the holder ->
    (web_start's reply, why the web UI does not run: None if it does). Without the web UI the web links open the
    terminal page."""
    with self.lock:
      reply = self.request("web_start")
      if not reply or not reply.get("port"):
        return reply, None
      from .. import web
      why = web.missing()
      if why is not None:
        return reply, why
      from ..web.server import StartFailed, WebServer
      try:
        if self.server is None:
          self.server = WebServer(self.core)
        path = self.server.start()
        answer = self.request("web_app", socket=path, version=self.server.version)
        if not answer or answer.get("error"):
          # it does not run then: the web links open the terminal page, as the notice, the Web dialog and the link
          # window say
          self.server.stop(None)
          if nested(answer):
            return reply, NESTED
          why = refusal(answer, "the session holder did not take the web UI")
          self.request("web_app") # (so / is the terminal page)
      except StartFailed as e: # (it says so, and why)
        log.warning(str(e))
        why = str(e)
      except Exception as e:
        log.exception("the web UI did not start")
        why = f"the web UI did not start: {e}"
      return reply, why

  def heal(self):
    """(a worker) The web UI's socket file was removed (a cleaner of /tmp): a new one, registered with the holder (its
    pages come back by themselves)"""
    try:
      with self.lock:
        if self.running and not self.server.socket_ok():
          path = self.server.start()
          self.request("web_app", socket=path, version=self.server.version)
    finally:
      self.healing = False

  def stop(self):
    """(a worker) The web UI's pages end (they say so), the holder forgets the web UI, it stops; then the web view"""
    with self.lock:
      if self.running:
        self.server.end_link(None)
        self.request("web_app")
        self.server.stop()
      self.request("web_stop")

  def link_token(self, link):
    """(a worker) Ask the holder for a web link's own token, with its end -> (token or None: the link keeps the web
    view's token (no holder: tests), why it cannot be made or None). Its URLs carry the token, which opens nothing once
    the link ended."""
    reply = self.request("web_link", link=link.id, expires=link.expires)
    if isinstance(reply, dict) and reply.get("token"):
      link.web_expires_sent = link.expires
      return reply["token"], None
    if isinstance(reply, dict) and reply.get("error"):
      return None, refusal(reply, "the session holder made no token for the link")
    if reply is None and holder.under_holder():
      return None, "the session holder did not answer: try again"
    return None, None # (no holder, or one that answers no token: the link keeps the web view's)

  def link_changed(self, link):
    """(a worker) A web link's address (Cloudflare: new with each tunnel; Tailscale) or its end (Extend) changed: the
    holder takes requests for the address, and ends the link at its end itself if the app does not"""
    kw, address = {"expires": link.expires}, link.address()
    if link.by_address and link.public_host:
      kw["host"] = link.public_host
      if link.tailscale: # (one name for several links; Cloudflare's names are one link's each)
        kw["port"] = link.relay_port
        if not link.https:
          kw["https"] = False # (plain HTTP: its tailnet address)
    if self.request("web_link", link=link.id, change=True, **kw) is not None:
      link.web_expires_sent, link.web_address_sent = kw["expires"], address

  def links_to_tell(self):
    """(on Textual's loop) The web links whose address or end the holder does not know yet"""
    return [l for l in self.app.web_links() if not l.web_ended and l.web_ending is None and getattr(l, "web_expires_sent", "never") != "never"
            and (l.expires != l.web_expires_sent or l.by_address and l.public_host and l.address() != getattr(l, "web_address_sent", ""))]

  async def end_link(self, link):
    """(ShareManager, on Textual's loop) A web link ended (revoked, expired): its pages say so and stop reconnecting,
    then the holder forgets its token and closes what came through it. Its transport is cut after this. If the holder
    does not confirm, the whole web view stops (else the link's token might still open slurp). The phones' way in: each
    phone's pages (a phone is a web link of its own)."""
    if self.running:
      ids = {l for l in list(self.server.pages.values()) if phone_id(l) is not None} if link.phones else {link.id}
      await asyncio.gather(*(asyncio.to_thread(self.server.end_link, l) for l in ids))
    for _ in range(2):
      reply = await asyncio.to_thread(self.request, "web_unlink", link=link.id)
      if not holder.under_holder() or isinstance(reply, dict) and not reply.get("error"):
        return
    log.warning(f"the session holder did not confirm the end of web link {link.id}: the web view stops")
    await self.app.link_manager.cut_phones() # (their address before the port behind it is free)
    reply = await asyncio.to_thread(self.request, "web_stop")
    if isinstance(reply, dict) and reply.get("ok"):
      self.app.web_port = None # (every web link ends with it)
      if self.running:
        await asyncio.to_thread(self.server.stop)
      self.app.notify(f"the session holder did not confirm the end of web link {link.id}: the web view stopped (every "
                      "web link's browsers lost it)", severity="warning", timeout=15)
    else:
      self.app.notify(f"the session holder did not confirm the end of web link {link.id}: its URL may open slurp until "
                      "slurp quits", severity="error", timeout=20)

  def browsers(self):
    """The pages of the web UI open now (blocking: a second at most)"""
    return self.server.browsers() if self.running else 0

  def link_pages(self):
    """(on Textual's loop) {a web link's id: the pages of the web UI open through it}, as of the last second (the
    connection window's table says it in the link's row)"""
    return dict(self.core.links()["pages"]) if self.running else {}

  def publish(self, cluster, topic, data=None):
    """(on Textual's loop) What changed of a tab (cluster None: of every tab), to the pages that show it (web/hub.py's
    topics); nothing without the web UI"""
    if self.running:
      self.server.push(cluster.uid if cluster is not None else None, topic, data)

  def tick(self):
    """(each second, on Textual's loop) What the pages show; a socket file that was removed"""
    if self.core.loop is None:
      self.core.loop = asyncio.get_running_loop()
    if self.running:
      if self.core.update():
        self.publish(None, "tabs", self.core.tabs())
      self.core.pages_away = set(getattr(self.server, "away", ())) # (a test's stand-in server has none)
      self.core.transfers_update(tuple(self.server.pages)) # (after the tabs: an endpoint's state reads its tab's row)
      self.core.links_update(dict(self.server.pages), self.core.pages_away)
      self.core.connections_update(tuple(self.server.pages)) # (the connection windows some page shows)
      if self.core.scratch_viewers or self.core.h5_files: # (of pages that are gone: their search left, their files closed)
        pages = set(self.server.pages)
        self.core.storage_pages(pages)
        self.core.h5_pages(pages)
      self.app.show_warnings() # (also those of a browser's work: to the views showing their tab)
      self.server.keep_fresh()
      if not self.healing and not self.server.socket_ok():
        self.healing = True
        from ..cluster.remote import in_background
        in_background(self.app, self.heal, lambda _: None, group="web-ui", connection=None)
    else: # (it stopped: its pages are gone, whether or not each said so)
      if self.core.transfer_viewers:
        self.core.transfers_unshown()
      if self.core.link_viewers or self.core.link_pages or self.app.web_setup_pages:
        self.core.links_gone()
      if self.core.conn_viewers or self.core.conn_data:
        self.core.connections_gone()
      if self.core.scratch_viewers or self.core.h5_files:
        self.core.storage_pages(set())
        self.core.h5_pages(set())

# W of a slurp started in a shell of another slurp: its session holder is that one's, which takes the web commands only
# from its own app
NESTED = "this slurp runs in a shell of another slurp, whose web links these are: make them there"

def nested(reply):
  """The holder refused a web command as it did not come over the app's own connection, or does not know it (an older
  slurp's; an app's own is as new as the app): this slurp was started in a shell of another slurp"""
  error = (reply or {}).get("error", "")
  return "own connection" in error or error.startswith("unknown request")

def refusal(reply, what):
  """Why the holder refused a web command, in words"""
  if nested(reply):
    return f"{what}: {NESTED}"
  return f"{what}: {(reply or {}).get('error', 'no answer')}"
