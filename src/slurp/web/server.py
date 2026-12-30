"""The web UI's server: NiceGUI in the app process, on a thread with its own event loop (Textual has the main thread's),
serving a Unix socket in a directory only this user can enter. Only the session holder connects to it: browsers reach
slurp through the holder, which checks the web link's token and the browser's ticket and passes the requests on
(links/holder.py, docs/remote/web-access.md). NiceGUI has no access control of its own and its socket.io takes any
origin, so it never listens on a port: on a login node every user can reach a port of 127.0.0.1.

Started at W (the first web view), stopped when the web view stops and when slurp ends. There is one per process
(NiceGUI's app, its socket.io server and its loop are global). Its pages are pages.py's; the app gives the server a core
(what the pages show), so that this package imports neither Textual nor slurp.ui. Everything here that touches NiceGUI
runs on NiceGUI's loop (call()): NiceGUI is not thread-safe."""

import asyncio
import json
import logging
import os
import socket
import stat
import threading
import time

from . import away

log = logging.getLogger("slurp.web")

SESSION_ENDED = "Session ended."

# A page that ends (its web link ended, the web view stopped, slurp quit) says so and stops reconnecting: else it stays on
# the screen under NiceGUI's "Connection lost. Trying to reconnect..." for good. Its socket closes a moment later, once
# the answer to this script is on its way. A page that was away then ends itself so, when it is back (pages.py). One with
# edits that are not saved shows them, as it does then too
END_PAGE = """(said) => {
  if (window.slurpUnsaved?.().length) { window.slurpStay(true); return true; }
  window.slurpEnded = true;
  const s = window.socket;
  if (s) { s.io.reconnection(false); setTimeout(() => { try { s.off(); s.disconnect(); } catch (e) {} }, 300); }
  const box = document.createElement("div");
  box.id = "slurp-ended";
  box.style.cssText = "font: 18px system-ui, sans-serif; margin: 20vh auto; text-align: center;";
  const text = document.createElement("p");
  text.textContent = said;
  const again = document.createElement("button");
  again.textContent = "Restart";
  again.style.cssText = "font: inherit; padding: 4px 16px; cursor: pointer; border: 1px solid #888; border-radius: 4px; background: #f4f4f4;";
  again.onclick = () => location.reload();
  box.append(text, again);
  document.body.replaceChildren(box);
  return true;
}"""

# NiceGUI's loggers and those of what it runs on: into slurp's log file (with --log), never onto the terminal (the
# app's output is the TUI's screen)
LOGGERS = ("nicegui", "uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi", "fastapi", "starlette", "engineio",
           "engineio.server", "engineio.client", "socketio", "socketio.server", "socketio.client", "python_multipart",
           "multipart")

def quiet():
  """NiceGUI's loggers (and those of uvicorn, socket.io): warnings into slurp's log file, nothing on the terminal"""
  files = [h for h in logging.getLogger("slurp").handlers if isinstance(h, logging.FileHandler)]
  for name in LOGGERS:
    lg = logging.getLogger(name)
    lg.handlers.clear()
    lg.propagate = False
    lg.setLevel(logging.WARNING)
    for h in files or [logging.NullHandler()]:
      lg.addHandler(h)

def import_nicegui():
  """Import NiceGUI without its side effects on slurp: its storage directory (.nicegui in the working directory
  otherwise; slurp keeps nothing in it), matplotlib (NiceGUI imports it when it is there), its loggers"""
  import sys
  if "nicegui" not in sys.modules:
    from ..private import make_state_dir
    try:
      make_state_dir() # (NiceGUI makes its folder in it: slurp's state directory only for the user, first)
    except OSError:
      pass
    state = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "slurp", "nicegui")
    saved = {k: os.environ.get(k) for k in ("NICEGUI_STORAGE_PATH", "MATPLOTLIB")}
    os.environ["NICEGUI_STORAGE_PATH"], os.environ["MATPLOTLIB"] = state, "false"
    try:
      import nicegui # noqa: F401
    finally: # (not for what slurp starts: shells inherit its environment)
      for k, v in saved.items():
        if v is None:
          os.environ.pop(k, None)
        else:
          os.environ[k] = v
  quiet()

def no_process_pool():
  """(instead of NiceGUI's run.setup) No pool of processes for run.cpu_bound, which slurp does not use: making one
  starts multiprocessing's resource tracker with the process's stderr, and under Textual that is a capture without a
  file descriptor (-1): NiceGUI's start failed"""

def configure():
  """What ui.run does before it starts uvicorn, without what slurp must not have (a port, a browser opened, output on
  the terminal, environment variables, no second start): before each start, while NiceGUI does not run (its app is
  global; NiceGUI's test fixture resets it)"""
  from fastapi.middleware.gzip import GZipMiddleware
  from starlette.middleware.gzip import DEFAULT_EXCLUDED_CONTENT_TYPES
  from nicegui import app, core, run
  from nicegui.middlewares import RedirectWithPrefixMiddleware, SetCacheControlMiddleware
  from ..resources import logo
  run.setup = no_process_pool
  # (the viewport: a phone's keyboard makes the page lower, so that a dialog's buttons stay above it (Android; Safari ignores
  # it); a page that is wider than the screen scrolls sideways: without a minimum-scale all that stays in place is laid out as
  # wide as that page, so the header's buttons and a dialog's are beside the screen)
  app.config.add_run_config(reload=False, title="slurp",
                            viewport="width=device-width, initial-scale=1, minimum-scale=1, interactive-widget=resizes-content",
                            favicon=logo.svg(boxed=True), dark=None, language=None, binding_refresh_interval=0.1,
                            reconnect_timeout=away.RECONNECT, message_history_length=1000, # (a page: longer, pages.py)
                            # (never "public": a cache on the way, e.g. Cloudflare's, would serve it without the holder)
                            cache_control_directives="private, max-age=31536000, immutable", tailwind=True, unocss=None,
                            prod_js=True, show_welcome_message=False, markdown=False)
  # the socket: the websocket only, from the page's own address only (the holder checks both too; NiceGUI's default
  # also takes long-polling, from any origin)
  app.config.socket_io_js_transports = ["websocket"]
  core.sio.eio.transports = ["websocket"]
  core.sio.eio.cors_allowed_origins = None
  app.user_middleware.clear() # (exactly these, also after an earlier start: Starlette builds them anew at the next request)
  app.middleware_stack = None
  # (a download, octet-stream: not compressed, its length known; a file of the cluster is streamed as it is)
  app.add_middleware(GZipMiddleware, exclude_content_types=(*DEFAULT_EXCLUDED_CONTENT_TYPES, "application/octet-stream"))
  app.add_middleware(RedirectWithPrefixMiddleware)
  app.add_middleware(SetCacheControlMiddleware)

def listen_dir():
  """/tmp/slurp-<uid>: only this user can enter it (checked, not only made), and it outlives the user's login sessions
  (systemd removes $XDG_RUNTIME_DIR at the last logout, while slurp runs on). If another user made it first: a new
  directory of a random name (the holder checks the owner of the socket and its directory at every connection) ->
  (the directory, whether it was made for this start)"""
  import tempfile
  path = f"/tmp/slurp-{os.getuid()}"
  try:
    os.mkdir(path, 0o700)
  except FileExistsError:
    pass
  except OSError as e:
    log.warning(f"{path}: {e}")
  try:
    st = os.lstat(path)
    if stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid():
      if stat.S_IMODE(st.st_mode) != 0o700:
        os.chmod(path, 0o700)
      return path, False
  except OSError:
    pass
  log.warning(f"{path} is not a directory of this user: the web UI listens in a directory of its own")
  return tempfile.mkdtemp(prefix=f"slurp-{os.getuid()}-"), True

def _remove(path):
  try:
    os.unlink(path)
  except FileNotFoundError:
    pass

def socket_header(client, name):
  """A header of the request that opened the client's socket (the holder's own, e.g. x-slurp-link), "" if it is not
  there exactly once"""
  scope = (client.environ or {}).get("asgi.scope") or {}
  found = [v for k, v in scope.get("headers", []) if k == name]
  return found[0].decode("latin-1") if len(found) == 1 else ""

class StartFailed(RuntimeError):
  """NiceGUI did not start (the message says so, and why)"""

class WebServer:
  """NiceGUI on its thread; the pages open in it and the web link each came through"""
  def __init__(self, core):
    from .hub import Hub
    from .shells import BrowserShells
    self.core = core
    self.hub = Hub() # the pages' subscriptions to what the app publishes
    self.shells = BrowserShells(self) # the browsers' own shells, by browser tab (they end with their web link, and the web UI)
    self.server = self.thread = self.path = None
    self.inode = None     # (of the socket it bound: a socket file removed meanwhile is found)
    self.own_dir = False  # (its directory was made for it: removed with it)
    self.version = ""     # NiceGUI's (the holder passes the paths of its own code for that version only)
    self.pages = {} # NiceGUI client id -> the web link its page came through (the holder's X-Slurp-Link)
    self.away = set() # the pages (client ids) without a socket (not connected yet, or dropped: kept for away.KEEP seconds): open in no browser now
    self.browser_tabs = {} # NiceGUI client id -> (its web link, NiceGUI's id of the browser tab), of the pages that connected
    self.showing = {} # NiceGUI client id -> the tab (its uid) the page shows now (none while it shows Transfers): BrowserView keeps it
    self.downloads = {} # key -> the file a page offered its browser (web/download.py)
    self.told = (0, 0) # the last end of pages: (pages told, pages that answered)
    self.lock = threading.Lock()
    self.touched = 0.0

  @property
  def running(self):
    return self.thread is not None and self.thread.is_alive()

  def socket_ok(self):
    """Its socket file is still the one it bound (a cleaner of /tmp, or rm -rf /tmp/slurp-*, did not remove it)"""
    try:
      st = os.lstat(self.path)
    except (OSError, TypeError):
      return False
    return stat.S_ISSOCK(st.st_mode) and st.st_ino == self.inode

  def start(self):
    """Start it, if it does not run -> the path of its socket. Blocking (a second or so the first time, for the
    imports): on a worker thread, not on Textual's loop."""
    with self.lock:
      if self.running and self.socket_ok():
        return self.path
      if self.running: # (its socket file is gone: nothing reaches it any more; a new one, served as it runs)
        try:
          self.rebind()
          log.warning(f"the web UI's socket {self.path} was gone: a new one")
          return self.path
        except Exception as e:
          log.warning(f"the web UI's socket {self.path} is gone, and a new one could not be added ({e!r}): it starts "
                      "again (the browsers' shells end)")
          self._stop(None)
      import_nicegui()
      import nicegui
      import uvicorn
      from nicegui import app, core, run
      configure()
      from . import pages
      pages.build(self)
      if app.is_stopped and core.loop is not None: # (it ran before in this process: what its stop shut down)
        run.reset()
        core.sio.eio.start_service_task = True
      folder, self.own_dir = listen_dir()
      path = os.path.join(folder, f"n{os.getpid()}.sock")
      _remove(path) # (left by a slurp of this pid that was killed)
      sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
      sock.bind(path)
      os.chmod(path, 0o600)
      self.inode, self.version = os.lstat(path).st_ino, nicegui.__version__
      # forwarded_allow_ips: a Unix socket has no peer address, and only the holder reaches it (its X-Forwarded-Proto:
      # https through Cloudflare); uvicorn's loggers stay slurp's (log_config None)
      config = uvicorn.Config(app, log_config=None, log_level="warning", access_log=False, loop="asyncio", ws="wsproto",
                              lifespan="on", timeout_graceful_shutdown=2, proxy_headers=True, forwarded_allow_ips="*")
      server = uvicorn.Server(config)
      failed = []
      def serve():
        from ..cluster import remote
        remote.ui_threads.add(threading.get_ident()) # (no remote command on NiceGUI's loop: it would hold every browser)
        try:
          server.run(sockets=[sock])
        except BaseException as e: # (uvicorn ends with sys.exit when its start fails)
          failed.append(e)
        finally:
          remote.ui_threads.discard(threading.get_ident())
          sock.close()
      thread = threading.Thread(target=serve, name="slurp-web", daemon=True)
      thread.start()
      deadline = time.monotonic() + 30
      while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
          server.should_exit = True
          _remove(path)
          raise StartFailed("the web UI did not start" + (f": {failed[0]!r}" if failed else ""))
        time.sleep(0.02)
      self.server, self.thread, self.path, self.touched = server, thread, path, time.time()
      log.info(f"web UI on {path}")
      return path

  def rebind(self):
    """(its lock held) A new socket at its path, served by the running server: its pages, their shells and the state
    of each stay (a restart would end them); uvicorn's own way to serve a socket, on NiceGUI's loop"""
    server, path = self.server, self.path
    async def listen():
      config = server.config
      def protocol(_loop=None):
        return config.http_protocol_class(config=config, server_state=server.server_state, app_state=server.lifespan.state,
                                          _loop=_loop)
      _remove(path)
      sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
      try:
        sock.bind(path)
        os.chmod(path, 0o600)
        listener = await asyncio.get_running_loop().create_server(protocol, sock=sock, backlog=config.backlog)
      except BaseException:
        sock.close()
        raise
      server.servers.append(listener) # (closed with the others when it stops)
      return os.lstat(path).st_ino
    self.inode = self.call(listen(), 10)

  def stop(self, message=SESSION_ENDED):
    """Every page says the message and stops reconnecting (message None: they are not told, they come back), then
    NiceGUI stops. Blocking (a few seconds at most): on a worker thread, or before Textual's loop ends."""
    with self.lock:
      self._stop(message)

  def _stop(self, message):
    if self.thread is None:
      return
    server, thread, path = self.server, self.thread, self.path
    if self.running:
      try:
        self.call(self._end_pages(None, message, delete=True), 5)
      except Exception as e:
        log.debug(f"ending the web pages: {e!r}")
    server.should_exit = True
    thread.join(10)
    self.shells.reap() # (a browser's shell that outlived its hangup: its loop is gone, it is killed now)
    if self.inode is not None and self.socket_ok():
      _remove(path)
    if self.own_dir:
      try:
        os.rmdir(os.path.dirname(path))
      except OSError:
        pass
    self.server = self.thread = self.path = self.inode = None
    self.pages.clear()
    self.away.clear()
    self.browser_tabs.clear()
    self.showing.clear()
    log.info("web UI stopped")

  def end_link(self, link, message=SESSION_ENDED):
    """The pages that came through the web link say the message and stop reconnecting: before the link's transport is
    cut, else they stay on the screen trying to reconnect. Then they are gone from the web UI: a socket that still
    comes for one finds nothing (a second fence, beside the holder's). Blocking (three seconds at most)."""
    if self.running:
      try:
        self.call(self._end_pages(link, message, delete=True), 4)
      except Exception as e:
        log.debug(f"ending the web pages of link {link}: {e!r}")

  def browsers(self):
    """The pages that are open (connected), in all browsers. Blocking (a second at most)."""
    if not self.running:
      return 0
    async def count():
      from nicegui import Client
      return sum(1 for c in list(Client.instances.values()) if c.has_socket_connection and c.id in self.pages)
    try:
      return self.call(count(), 1)
    except Exception:
      return 0

  def keep_fresh(self):
    """(each hour) Touch the socket file: a cleaner of /tmp removes files untouched for days"""
    if self.path and time.time() - self.touched > 3600:
      self.touched = time.time()
      try:
        os.utime(self.path)
      except OSError as e:
        log.warning(f"the web UI's socket {self.path}: {e}")

  def call(self, coro, timeout):
    """Run a coroutine on NiceGUI's loop, from another thread; its result"""
    from nicegui import core
    try:
      future = asyncio.run_coroutine_threadsafe(coro, core.loop)
    except BaseException: # (its loop closed: "Event loop is closed"; none: not started)
      coro.close() # (else a RuntimeWarning: never awaited)
      raise
    return future.result(timeout)

  def push(self, uid, topic, data=None):
    """(any thread; it does not wait) What the app published, to the pages that show it (web/hub.py)"""
    from nicegui import core
    loop = core.loop
    if loop is None or loop.is_closed():
      return
    try:
      loop.call_soon_threadsafe(self.hub.dispatch, uid, topic, data)
    except RuntimeError: # (its loop ended meanwhile)
      pass

  async def _end_pages(self, link, message, delete=False):
    from nicegui import Client
    clients = [c for c in list(Client.instances.values())
               if not c.is_deleted and c.id in self.pages and (link is None or self.pages[c.id] == link)]
    told = [c for c in clients if c.has_socket_connection] if message is not None else []
    script = f"({END_PAGE})({json.dumps(message)})"
    async def tell(client): # (NiceGUI's answer must be awaited right where it is made)
      if client.has_socket_connection: # (one that closed since: NiceGUI would wait for it to come back, whatever the timeout)
        return await client.run_javascript(script, timeout=3) # (a slow machine's WebKit took more than 1.5 s)
    if told: # (the answer: the browser has the message; its socket closes after it)
      got = await asyncio.gather(*(tell(c) for c in told), return_exceptions=True)
      self.told = (len(told), sum(1 for g in got if g is True))
      log.info(f"web UI: {len(told)} page(s) of {'every link' if link is None else 'link ' + link} told {message!r}, "
               f"{sum(1 for g in got if g is True)} answered")
    if delete:
      for c in clients:
        self.delete(c)
      self.shells.end(link) # (then the browser shells that came through the link: their pages are gone)

  # ---- the pages (on NiceGUI's loop)
  def delete(self, client):
    """The page is given up now"""
    if not client.is_deleted:
      for task in list(getattr(client, "_delete_tasks", {}).values()): # (NiceGUI's own deletion after a disconnect: it
        task.cancel()                                                  # would delete it a second time)
      getattr(client, "_delete_tasks", {}).clear()
      client.delete()

  def give_up_replaced(self, client):
    """The browser tab of the page loaded it anew (a reload, a phone that had put the page away): nothing comes back to
    the pages it had before, so they are kept as long as a short drop, not for away.KEEP (each reload would add one).
    Not at once: a duplicated browser tab may have the same id"""
    from nicegui import Client
    key = self.browser_tabs.get(client.id)
    pages = sorted((c for c in list(Client.instances.values()) if key is not None and self.browser_tabs.get(c.id) == key),
                   key=lambda c: c.created)
    newest = max((i for i, c in enumerate(pages) if c.has_socket_connection), default=0)
    for c in pages[:newest]:
      if away.away_for(c) > away.RECONNECT - 0.1: # (one that went only now: once its own time is up)
        self.delete(c)

  def page_opened(self, client, request):
    """A page is being built: the web link it came through (the holder says so in X-Slurp-Link); its socket must come
    through the same one (else the tab loads the page again, through the holder: the token and the ticket again)"""
    link = request.headers.get("x-slurp-link", "")
    self.pages[client.id] = link
    away.watch(client)
    if not client.has_socket_connection: # (not open in a browser before its socket is there: a GET by curl or a
      self.away.add(client.id)           # prefetch never gets one, and NiceGUI keeps its client for a while)
    def connected():
      self.away.discard(client.id)
      if socket_header(client, b"x-slurp-link") != link:
        log.info("a page's socket came through another web link than the page: loaded again")
        client.run_javascript("location.reload()")
        return
      self.browser_tabs[client.id] = (link, client.tab_id)
      asyncio.get_running_loop().call_later(away.RECONNECT, self.give_up_replaced, client)
    client.on_connect(connected)
    away.when_away(client, lambda: asyncio.get_running_loop().call_soon(self.give_up_replaced, client))
    def disconnected(): # (a reload, a closed tab: not counted as open while NiceGUI keeps it)
      if not client.has_socket_connection:
        self.away.add(client.id)
    client.on_disconnect(disconnected)
    def deleted():
      self.pages.pop(client.id, None)
      self.away.discard(client.id)
      self.browser_tabs.pop(client.id, None)
      self.showing.pop(client.id, None)
    client.on_delete(deleted)
