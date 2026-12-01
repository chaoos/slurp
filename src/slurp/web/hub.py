"""What the app pushes, to the pages that show it: on NiceGUI's loop, each page subscribes to a tab's topics (or to a
topic of every tab), and gets what the app publishes there, in its own client's context (its notifications, its
elements), as long as the page is there. The app publishes on Textual's loop; WebServer.push hands it over.

Topics (data):
  tabs        the tabs and the state of their connections (None: every tab)
  jobs        the job list of the tab changed (listed, loaded, checked, its categories, its load started or ended)
  login       the tab's login: ("data", bytes) its output, ("new", None) a new login (start again from its snapshot)
  notice      a notification nobody caused (an automatic reconnect, "connected to", a link event): (title, message,
              severity)
Of no tab (published with the tab None, to every page that subscribed with uid ANY), besides tabs:
  transfers   the transfers' snapshot is a new one (core.transfers(): ui/webcore_transfers.py): the ids of the
              transfers that changed ([]: only the tab's label or the footer), None: the list itself, the endpoints
  transfer-notice  what a transfer says that nobody caused (a run ended: done, failed: …, paused): (its id, its name,
              message, severity, seconds), shown by every page whatever it shows
Subscribers must be quick: they run on NiceGUI's loop, which serves every browser."""

import logging

log = logging.getLogger("slurp")

ANY = None # (the "tab" of a topic of no tab: the tabs themselves)


def when_gone(client, fn):
  """fn() when the page goes, until the returned function is called: it takes fn off the page's list again (what
  ends before its page does not stay with the page: NiceGUI keeps every handler of client.on_delete until then)"""
  client.on_delete(fn)
  handler = client.delete_handlers[-1] # (NiceGUI's wrapper of fn: the one to take off)
  def forget():
    try:
      client.delete_handlers.remove(handler)
    except ValueError: # (taken off already, or the page went: its handlers ran)
      pass
  return forget


class Hub:
  def __init__(self):
    self.subscribers = {} # (tab uid, ANY, or "*": every tab, topic) -> [(client, fn)]

  def subscribe(self, client, uid, topic, fn, every_tab=False):
    """fn(data) when the app publishes the topic for the tab (uid ANY: a topic of no tab, e.g. the tabs; every_tab:
    the topic of each tab, fn(uid, data)), in the client's context, until the client is gone or the returned function
    is called"""
    entry = (client, fn)
    self.subscribers.setdefault(("*" if every_tab else uid, topic), []).append(entry)
    def end():
      entries = self.subscribers.get(("*" if every_tab else uid, topic), [])
      if entry in entries:
        entries.remove(entry)
    client.on_delete(end)
    return end

  def dispatch(self, uid, topic, data):
    """(on NiceGUI's loop) What the app published, to its subscribers"""
    keys = [((uid, topic), (data,))] + ([(("*", topic), (uid, data))] if uid is not ANY else [])
    for key, args in keys:
      for client, fn in list(self.subscribers.get(key, [])):
        if client.is_deleted:
          continue
        try:
          with client:
            fn(*args)
        except Exception:
          log.exception(f"the web UI: a page's subscriber of {topic} failed")
