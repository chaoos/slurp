"""Downloads (Download of a file in a directory's listing): the file of a tab, to the computer of the browser that
asked, streamed from the cluster through the holder; nothing of it is kept on the machine slurp runs on. A file, not a
directory, of any size.

The page that asked gets a key: one-time, unguessable, for some minutes, bound to that page (its NiceGUI client and the web
link it came through), its tab and the path; its browser fetches it at ROUTE (the holder passes it on only with the
browser's live ticket, GET only). The route reads the file in parts with the tab's connection, on threads (never on
NiceGUI's loop), one part ahead of the one sent: the browser saves it as it comes. A part that cannot be read (the
connection lost, the file gone or shortened) cuts the response: the browser says the download failed, it does not
keep a file cut short as complete.

Also bytes slurp made itself (the setup file of the slurp helper: offer_bytes, save): the same one-time key and route,
answered at once from memory."""

import asyncio
import os
import secrets
import threading
import time
import urllib.parse

from .. import files
from ..cluster import remote
from ..state import log
from .away import KEEP
from .toast import toast

ROUTE = "/_nicegui/slurp/download/{key}" # (under NiceGUI's own prefix: the holder passes it on, links/holder.py NG_DOWNLOAD)
EXPIRY = KEEP + 60.0 # seconds a key lives unused (a page that is away hears of it only when it is back: a phone locked during the check of the file)
PART = 4 << 20    # bytes read in one round trip
MEDIA = "application/octet-stream"


class Offer:
  """A file offered to one page"""
  __slots__ = ("client", "link", "uid", "path", "expires")

  def __init__(self, client, link, uid, path):
    self.client, self.link, self.uid, self.path = client, link, uid, path
    self.expires = time.monotonic() + EXPIRY


class BytesOffer:
  """Bytes slurp made (a small file: the helper's setup), offered to one page under a name"""
  __slots__ = ("client", "link", "name", "data", "expires")

  def __init__(self, client, link, name, data):
    self.client, self.link, self.name, self.data = client, link, name, bytes(data)
    self.expires = time.monotonic() + EXPIRY


def purge(server):
  now = time.monotonic()
  for key, offer in list(server.downloads.items()):
    if offer.expires < now:
      del server.downloads[key]

def offer(server, client, uid, path):
  """(on NiceGUI's loop) A key for the page's browser to fetch the file with -> the URL it fetches"""
  purge(server)
  key = secrets.token_urlsafe(32)
  server.downloads[key] = Offer(client.id, server.pages.get(client.id, ""), uid, path)
  return ROUTE.format(key=key)

def offer_bytes(server, client, name, data):
  """(on NiceGUI's loop) A key for the page's browser to fetch these bytes with, saved as name -> the URL it fetches"""
  purge(server)
  key = secrets.token_urlsafe(32)
  server.downloads[key] = BytesOffer(client.id, server.pages.get(client.id, ""), name, data)
  return ROUTE.format(key=key)

def save(view, name, data):
  """Bytes of slurp's to this browser's computer, as a file of that name (the browser fetches them once)"""
  from nicegui import ui
  ui.download.from_url(offer_bytes(view.server, view.client, name, data), filename=name)

def take(server, key, link):
  """(on NiceGUI's loop) The offer of a key, used up (asked again: none); None when it expired, its page is gone, or
  the request came through another web link than its page"""
  from nicegui import Client
  purge(server)
  found = server.downloads.pop(key, None)
  if found is None:
    return None
  client = Client.instances.get(found.client)
  if client is None or client.is_deleted or link != found.link:
    return None
  return found


def disposition(name):
  """Content-Disposition of an attachment: a plain ASCII name, and the real one (RFC 5987) when it is not that"""
  plain = "".join(c if 32 <= ord(c) < 127 and c not in '"\\/;%' else "_" for c in name).strip() or "download"
  header = f'attachment; filename="{plain}"'
  if plain != name:
    header += "; filename*=UTF-8''" + urllib.parse.quote(name, safe="")
  return header


async def parts(connection, path, size, part=None):
  """The file's bytes [0, size), part by part, each read on a thread with the tab's connection while the one before is
  sent; a part that fails (or a file shorter than size) raises: the response is cut"""
  part = part or PART
  abort = threading.Event()
  def read(offset):
    return remote.run_with(connection, lambda: remote.fs_read(path, offset, min(part, size - offset)), abort)
  offset = 0
  ahead = asyncio.ensure_future(asyncio.to_thread(read, 0)) if size else None
  try:
    while offset < size:
      data = await ahead
      ahead = None
      if not data:
        raise OSError(f"{path} ended at {offset} of {size} bytes")
      offset += len(data)
      if offset < size:
        ahead = asyncio.ensure_future(asyncio.to_thread(read, offset))
      yield data
  except (Exception, remote.Cancelled) as e:
    log.warning(f"download of {path}: {e!r}, cut at {offset} of {size} bytes")
    raise OSError(f"download of {path} failed") from None
  finally:
    abort.set() # (a read still running: its command stops)
    if ahead is not None:
      ahead.cancel()


def route(server):
  """The route of the downloads on NiceGUI's app (again at each build: replaced)"""
  from fastapi import Request
  from fastapi.responses import PlainTextResponse, Response, StreamingResponse
  from nicegui import app

  def refused(status, text):
    return PlainTextResponse(f"slurp: {text}", status_code=status, headers={"Cache-Control": "no-store"})

  async def serve(request: Request, key: str):
    found = take(server, key, request.headers.get("x-slurp-link", ""))
    if found is None:
      return refused(404, "this download is not there (any more): Download again")
    if isinstance(found, BytesOffer):
      return Response(found.data, media_type=MEDIA, headers={"Content-Disposition": disposition(found.name), "Cache-Control": "no-store",
                                                             "X-Content-Type-Options": "nosniff"})
    cluster = server.core.cluster(found.uid)
    if cluster is None:
      return refused(404, "its tab is closed")
    connection = cluster.connection if cluster.destination else None # (the tab's: never remote.CURRENT, the TUI's)
    if cluster.destination and connection is None:
      return refused(503, f"not connected to {cluster.destination}")
    try:
      size = await asyncio.to_thread(remote.run_with, connection, lambda: files.readable_size(found.path))
    except (OSError, EOFError, TimeoutError) as e:
      return refused(404, f"cannot download {found.path}: {e}")
    headers = {"Content-Disposition": disposition(os.path.basename(found.path)), "Content-Length": str(size),
               "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    return StreamingResponse(parts(connection, found.path, size), media_type=MEDIA, headers=headers)

  app.remove_route(ROUTE)
  app.add_api_route(ROUTE, serve, methods=["GET"], include_in_schema=False)


def start(panel, path):
  """Download: the file to this browser's computer (checked first, in a worker with the tab's connection: a file you
  can read), then fetched by the browser"""
  from nicegui import ui
  from .files import connection, reachable, scheduler
  if not reachable(panel):
    return
  def check():
    try:
      return files.readable_size(path), None
    except OSError as e:
      return None, str(e)
  def checked(result):
    if result is None:
      return
    size, why = result
    if why is not None:
      toast(f"cannot download {path}: {why}", type="warning")
      return
    import humanize
    view = panel.view
    url = offer(view.server, view.client, panel.uid, path)
    name = os.path.basename(path)
    ui.download.from_url(url, filename=name)
    toast(f"downloading {name} ({humanize.naturalsize(size)})")
  remote.in_background(scheduler(panel), check, checked, group="download", name=f"downloading {path}", connection=connection(panel))
