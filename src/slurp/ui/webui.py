"""The app's side of the web UI (slurp.web: NiceGUI in this process): starting and stopping it with the web view, what
its pages show (built here, on Textual's loop, and handed over as plain data), and the session holder's web commands:
the web links' own tokens, the web UI's socket, the end of a link. See links/holder.py and
docs/remote/web-access.md."""

import asyncio
import logging
import threading

from ..cluster import remote
from ..links import holder

log = logging.getLogger("slurp")

class WebCore:
  """What the web UI gets of the app (web/ imports nothing of slurp.ui: the app hands it this). On NiceGUI's loop it
  reads plain data the app builds on Textual's loop (update) and the tabs' shared objects (ClusterState: read only), and
  hears what the app publishes (WebServer.push, web/hub.py). What changes the app's state runs on Textual's loop:
  call()."""
  def __init__(self, app):
    self.app = app
    self.rows = ()
    self.loop = None # Textual's loop (taken by WebUI.tick)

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
    return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(run(), loop))

  def update(self):
    """(on Textual's loop) The tabs and the state of their connections -> whether they changed"""
    rows = []
    for cluster in self.app.clusters:
      c = cluster.connection
      if not cluster.destination:
        where, level, words = "this machine", "good", "local"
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
      rows.append({"id": cluster.uid, "name": cluster.name, "where": where, "connection": f"{dot} {words}", "level": level})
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
    """(a worker) A web link's address (Cloudflare: new with each tunnel) or its end (Extend) changed: the holder
    takes requests for the address, and ends the link at its end itself if the app does not"""
    kw = {"expires": link.expires}
    if link.cloudflare and link.public_host:
      kw["host"] = link.public_host
    if self.request("web_link", link=link.id, **kw) is not None:
      link.web_expires_sent, link.web_host_sent = link.expires, link.public_host

  def links_to_tell(self):
    """(on Textual's loop) The web links whose address or end the holder does not know yet"""
    return [l for l in self.app.web_links() if not l.web_ended and l.web_ending is None and getattr(l, "web_expires_sent", "never") != "never"
            and (l.expires != l.web_expires_sent or l.cloudflare and l.public_host and l.public_host != getattr(l, "web_host_sent", ""))]

  async def end_link(self, link):
    """(ShareManager, on Textual's loop) A web link ended (revoked, expired): its pages say so and stop reconnecting,
    then the holder forgets its token and closes what came through it. Its transport is cut after this. If the holder
    does not confirm, the whole web view stops (else the link's token might still open slurp)."""
    if self.running:
      await asyncio.to_thread(self.server.end_link, link.id)
    for _ in range(2):
      reply = await asyncio.to_thread(self.request, "web_unlink", link=link.id)
      if not holder.under_holder() or isinstance(reply, dict) and not reply.get("error"):
        return
    log.warning(f"the session holder did not confirm the end of web link {link.id}: the web view stops")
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
      self.server.keep_fresh()
      if not self.healing and not self.server.socket_ok():
        self.healing = True
        from ..cluster.remote import in_background
        in_background(self.app, self.heal, lambda _: None, group="web-ui", connection=None)

# W of a slurp started in a shell of another slurp: its session holder is that one's, which takes the web commands only
# from its own app
NESTED = "this slurp runs in a shell of another slurp, whose web links these are: make them there"

def nested(reply):
  """The holder refused a web command as it did not come over the app's own connection: this slurp was started in a
  shell of another slurp"""
  return "own connection" in (reply or {}).get("error", "")

def refusal(reply, what):
  """Why the holder refused a web command, in words"""
  if nested(reply):
    return f"{what}: {NESTED}"
  return f"{what}: {(reply or {}).get('error', 'no answer')}"
