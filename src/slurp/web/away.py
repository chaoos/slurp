"""A page that is away: it had its connection to slurp and has it no more (a locked phone, another app in front, a
network that went, a browser tab that was closed). NiceGUI keeps it for KEEP, and it goes on where it was when it is
back within that time. Nobody looks at it meanwhile, so:

- its timers ask the cluster nothing: each tick that would looks first (away),
- its views do not draw the tab's jobs again each time they change: once, when it is back (once_back; web/hub.py),
- what changed on it before slurp knew that it is away is sent again when it is back, as it is then (Presence.as_it_is),
- quiet news that nobody on this page asked for is dropped (unheard), else all of it appears at once when it is back,
- a terminal that may show a password prompt ends after a short drop's time (when_away), as when its page went,
- the time its shells are kept runs from the moment the connection went (web/shells.py).

A page that is being built has no connection yet: it is not away. WebServer.page_opened watches each page, before any
other handler of its connection is there: so they find it as it is now."""

import asyncio
import logging
import time

log = logging.getLogger("slurp.web")

KEEP = 300.0 # seconds NiceGUI keeps a page without a connection (pages.py), and the holder the ticket its socket needs
             # (holder.WEB_GRACE: the same time, else one of them is kept for nothing)
RECONNECT = 15.0 # seconds a short drop of the connection lasts: what ends without its page goes on after it. NiceGUI
                 # derives its pings from it (server.py: every 12 s, answered within 6 s; from KEEP: minutes)
NEWS = 60.0 # seconds of quiet news a page that is away still gets: the answer to what was done on it just before (made a
            # link, closed a tab: said to every page, the one that did it too) may be among them
ENDED = "ended while this page was away · Again, or Close" # (a terminal that when_away ended, in its dialog's status line)


class Presence:
  """Of one page: since when it is away, and what ends when it stays away"""
  def __init__(self, client):
    self.client = client
    self.since = None # (time.monotonic()) its connection went then; None: it has one, or had none yet
    self.timer = None # (a handle of the loop) what ends when it stays away, ends then
    self.ends = {}    # a token -> fn (when_away)
    self.later = {}   # a key -> fn (once_back)

  def left(self):
    if self.client.has_socket_connection: # (it is back already: the old connection was found dead only now)
      return
    if self.since is None:
      self.since = time.monotonic()
    self.wait()

  def back(self):
    self.since = None
    self.gone()
    self.run(self.as_it_is, "sending a page that is back what it missed failed")
    later, self.later = self.later, {}
    for fn in later.values():
      self.run(fn, "telling a page that is back what changed failed")

  def as_it_is(self):
    """A connection that died is found dead up to 18 s later: what changed on the page until then went nowhere. NiceGUI
    sends it again, each change with the state of then, and after what changed since: the older state would stay. So each
    element of these goes out once, as it is now, before the scripts, like what changed since"""
    box, missed, code, others = self.client.outbox, set(), False, []
    for message in box.messages:
      if message[1] == "update":
        missed.update(message[2])
      elif message[1] == "load_js_components":
        code = True
      else:
        others.append(message)
    if missed:
      from nicegui.outbox import deleted
      if code: # (what loads the code of an element was missed too: it goes out before the element again)
        box._loaded_components.clear()
      box.messages.clear()
      box.messages.extend(others)
      for i in missed - {"_id"}:
        box.updates.setdefault(i, self.client.elements.get(i, deleted))

  def gone(self):
    if self.timer is not None:
      self.timer.cancel()
      self.timer = None

  def wait(self):
    if self.ends and self.timer is None:
      self.timer = asyncio.get_running_loop().call_later(RECONNECT, self.stayed)

  def stayed(self):
    self.timer = None
    for token in list(self.ends): # (one that ends may take others off)
      end = self.ends.get(token)
      if end is not None:
        self.run(end, "ending what a page that is away had open failed")

  def run(self, fn, failed):
    try:
      with self.client:
        fn()
    except Exception:
      log.exception(failed)


def watch(client):
  """(once per page, first) Its connection's coming and going"""
  presence = client.slurp_presence = Presence(client)
  client.on_connect(presence.back)
  client.on_disconnect(presence.left)
  client.on_delete(presence.gone)

def away_for(client):
  """The seconds since the page's connection went (0.0: it has one, or had none yet)"""
  since = getattr(getattr(client, "slurp_presence", None), "since", None)
  return 0.0 if since is None else time.monotonic() - since

def away(client):
  """The page had its connection and has it no more: nobody looks at it now; it may come back"""
  return getattr(getattr(client, "slurp_presence", None), "since", None) is not None

def unheard(client, severity):
  """News that nobody on this page asked for is not shown: the page is away, and it is no warning and no error"""
  return severity not in ("warning", "error") and away_for(client) > NEWS

def once_back(client, key, fn):
  """fn() (in the page's context) when the page, which is away, is back: once for a key, however often it was asked for"""
  client.slurp_presence.later[key] = fn

def when_away(client, fn):
  """fn() (in the page's context) each time the page is away for RECONNECT seconds, until the returned function is
  called. The page may come back: fn leaves what it shows in a state that can be gone on with, or closed"""
  presence = getattr(client, "slurp_presence", None)
  if presence is None: # (a page of a test, not watched)
    return lambda: None
  token = object()
  presence.ends[token] = fn
  if presence.since is not None: # (opened while it is away: what was asked for just before)
    presence.wait()
  def forget():
    presence.ends.pop(token, None)
  return forget
