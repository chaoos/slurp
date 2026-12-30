"""Helpers of the web UI's tests: a fake core (what the app hands the web UI), the holder in front of the real web UI
(NiceGUI on its thread), a browser as plain requests (no JavaScript)."""
import asyncio
import json
import re
from fake_actions import FakeActionCommands
from fake_categories import FakeCategoryCommands
from fake_cancel import FakeCancelCommands
from fake_checks import FakeCheckCommands
from fake_diagnostics import FakeDiagnosticCommands
from fake_endpoints import FakeEndpointCommands
from fake_links import FakeLinkCommands
from fake_options import FakeOptionCommands
from fake_phones import FakePhoneCommands
from fake_shells import FakeShellCommands
from fake_stage4 import FakeStage4Commands
from fake_tabs import FakeTabCommands
from fake_transfers import FakeTransferCommands
from fake_transferwizard import FakeTransferWizardCommands

def tab(uid, name, where, connection, level, destination=None, state="local", ready=True, needs_login=False, in_tui=False):
  return {"id": uid, "name": name, "where": where, "connection": connection, "level": level, "destination": destination,
          "state": state, "wanted": state not in ("local", "new", "closed"), "ready": ready, "needs_login": needs_login,
          "login": None, "in_tui": in_tui}

TABS = [tab(10, "Local", "this machine", "● local", "good"),
        tab(11, "daint", "user@daint.alps.cscs.ch", "● healthy · 12 ms", "good", "daint", "ready", in_tui=True),
        tab(12, "jureca", "jureca", "○ not connected", "warn", "jureca", "new", ready=False, needs_login=True)]


class FakeCore(FakeCheckCommands, FakeDiagnosticCommands, FakeActionCommands, FakeCategoryCommands, FakeCancelCommands, FakeShellCommands,
               FakeTabCommands, FakeLinkCommands, FakeTransferCommands, FakeTransferWizardCommands, FakeEndpointCommands, FakeOptionCommands,
               FakeStage4Commands, FakePhoneCommands):
  """What the app gives the web UI (ui/webui.py's WebCore): the tabs as plain data, the commands (recorded), a login
  (login_view's answer: login; its sink: sinks)"""
  def __init__(self, rows=()):
    self.rows = [dict(r) for r in rows]
    self.calls = []
    self.sinks = []
    self.login = None # what login_view answers (None: no login)
    self.clusters = {} # uid -> ClusterState (the tabs' shared objects, as the app has them)
    self.setup_transfers() # (fake_transfers.py: the transfers' snapshot, a real manager on first use)
    self.setup_links() # (fake_links.py: the links' snapshot, the knobs; a real ShareManager with the stand-in app)
    self.setup_tabs() # (fake_tabs.py: the connection windows' snapshots, the knobs)
    self.setup_categories() # (fake_categories.py: what Slurm and the cluster's file have)
    self.setup_stage4() # (fake_stage4.py: the overview, Quota, scratch, HDF5, the documents, the updates)

  def tabs(self):
    return list(self.rows)

  def cluster(self, uid):
    return self.clusters.get(uid)

  async def reload(self, uid):
    self.calls.append(("reload", uid))

  async def refresh_due(self, uid):
    self.calls.append(("refresh_due", uid))

  async def fetch_scripts(self, uid, ids):
    self.calls.append(("fetch_scripts", uid, ids))

  async def abort(self, uid):
    self.calls.append(("abort", uid))
    return "list"

  async def set_since(self, uid, value):
    self.calls.append(("set_since", uid, value))
    self.clusters[uid].since_value = value

  async def set_scope(self, uid, value):
    self.calls.append(("set_scope", uid, value))
    self.clusters[uid].scope = value

  async def set_auto_refresh(self, on):
    self.calls.append(("set_auto_refresh", on))

  async def connect(self, uid):
    self.calls.append(("connect", uid))
    return True

  async def login_again(self, uid):
    self.calls.append(("login_again", uid))

  async def login_close(self, uid):
    self.calls.append(("login_close", uid))

  async def login_view(self, uid, sink):
    self.calls.append(("login_view", uid))
    if self.login is None:
      return None
    self.sinks.append(sink)
    sink("reset", dict(self.login)) # (the app's way: the first drawing through the sink, ahead of the output)
    return dict(self.login)

  async def login_unview(self, sink):
    self.calls.append(("login_unview",))

  async def login_write(self, uid, data):
    self.calls.append(("login_write", uid, data))


class Front:
  """A holder (in this process, without an app: its web view only) in front of the real web UI"""
  def __init__(self, holder, server, port):
    self.holder, self.server, self.port = holder, server, port
    self.base = f"http://127.0.0.1:{port}"

  async def command(self, cmd, **kw):
    return await self.holder.web_command({"cmd": cmd, **kw})


def with_front(scenario, web_ui=True):
  """Run scenario(front) with a holder's web view, and the web UI registered with it (web_ui False: not)"""
  async def run():
    import os

    from slurp.links import holder
    from slurp.web.server import WebServer
    h = holder.Holder("/nonexistent", [])
    h.master = os.openpty()[0] # (no app: a pty all the same, which takes the size of the active view)
    port = await h.web_start()
    server = WebServer(FakeCore(TABS))
    try:
      if web_ui:
        path = await asyncio.to_thread(server.start)
        reply = await h.web_command({"cmd": "web_app", "socket": path, "version": server.version})
        assert reply == {"ok": True}, reply
      await scenario(Front(h, server, port))
    finally:
      await asyncio.to_thread(server.stop)
      async with h.web_lock:
        await h.web_stop()
      os.close(h.master)
  asyncio.run(run())


def browser():
  """A browser's cookies (also for 127.0.0.1)"""
  import aiohttp
  return aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True))


def client_id(page):
  """The id of the page's client in the web UI (in the page's socket query)"""
  m = re.search(r"""["']client_id["']:\s*["']([0-9a-f-]{36})["']""", page)
  return m.group(1) if m else ""


def socket_url(base, cid, transport="websocket", tab="tab-1"):
  return (f"{base}/_nicegui_ws/socket.io/?client_id={cid}&next_message_id=0&implicit_handshake=true&document_id=doc-1"
          f"&tab_id={tab}&old_tab_id=null&EIO=4&transport={transport}")


async def open_socket(session, base, cid, origin=None, headers=None, **kw):
  """The page's socket as its script opens it: engine.io's open, socket.io's connect -> (status, the websocket or None,
  socket.io's answer)"""
  import aiohttp
  h = {"Origin": base if origin is None else origin} if origin != "" else {}
  try:
    ws = await session.ws_connect(socket_url(base, cid, **kw), headers={**h, **(headers or {})})
  except aiohttp.WSServerHandshakeError as e:
    return e.status, None, ""
  opened = await ws.receive(timeout=5)
  if opened.type != aiohttp.WSMsgType.TEXT or not opened.data.startswith("0"):
    return 101, ws, ""
  await ws.send_str("40")
  answer = await ws.receive(timeout=5)
  return 101, ws, answer.data if answer.type == aiohttp.WSMsgType.TEXT else ""


def connected(answer):
  """socket.io's answer to the connect: accepted (40{"sid": ...}), not refused (44{...})"""
  return answer.startswith("40") and "sid" in json.loads(answer[2:] or "{}")


async def raw_get(port, path):
  """The status of a GET of path as sent, not cleaned up by a client (a request as anyone could make it)"""
  reader, writer = await asyncio.open_connection("127.0.0.1", port)
  writer.write(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n".encode())
  await writer.drain()
  line = await reader.readline()
  writer.close()
  return int(line.split()[1]) if line.startswith(b"HTTP/") else 0


def of_page(kind):
  """The object of that class (a TabPanel, a JobView) of a page that is open now: not one of an earlier test's page,
  which Python has not freed yet (which of them a walk of all objects meets first is chance)"""
  import gc
  from nicegui import Client
  def open_now(o):
    view = o.view if hasattr(getattr(o, "view", None), "client") else o.panel.view
    return view.client.id in Client.instances
  return next(o for o in gc.get_objects() if isinstance(o, kind) and open_now(o))


def emit(element, kind, args):
  """What the browser sends for an element (an event of its, e.g. a table's custom "sort"), as NiceGUI hands it over"""
  from nicegui.events import GenericEventArguments, handle_event
  for listener in list(element._event_listeners.values()):
    if listener.type == kind: # (as NiceGUI calls a handler: in the sender's slot, with the arguments if it takes them)
      handle_event(listener.handler, GenericEventArguments(sender=element, client=element.client, args=args))


def document(client):
  """What a page says of itself at each of its connections: (its id of the browser tab, its own id)"""
  return client.tab_id, next(iter(client._socket_to_document_id.values()))


def disconnect(client):
  """The page's socket closes (a reload, a closed browser tab, a drop it comes back from) -> document(client), for back"""
  was = document(client)
  client.page.reconnect_timeout = 300 # (it is kept, as long as a test takes: the simulated server gives a page up after 3 s)
  for sid in list(client._socket_to_document_id):
    client.handle_disconnect(sid)
  return was


async def back(client, was, sid="back"):
  """The page's socket is up again (a new one, as after a drop)"""
  await client.handle_handshake(sid, was[0], None, was[1], None)
  await asyncio.sleep(0.05) # (its handlers are tasks)
