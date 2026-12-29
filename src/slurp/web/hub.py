"""What the app pushes, to the pages that show it: on NiceGUI's loop, each page subscribes to a tab's topics (or to a
topic of every tab), and gets what the app publishes there, in its own client's context (its notifications, its
elements), as long as the page is there. The app publishes on Textual's loop; WebServer.push hands it over.

Topics (data):
  tabs        the tabs and the state of their connections (None: every tab)
  jobs        the job list of the tab changed (listed, loaded, checked, its categories, its load started or ended).
              A page that is away hears of it once, when it is back (ONCE): with thousands of jobs its views would take
              seconds of the loop, for nobody
  login       the tab's login: ("data", bytes) its output, ("new", None) a new login (start again from its snapshot)
  connection  the snapshot of the tab's connection window is a new one (core.connection(uid): ui/webcore_tabs.py);
              data None; published while some page shows that window
  notice      a notification nobody caused (an automatic reconnect, "connected to", a link event): (title, message,
              severity)
  overview    the tab's overview loads, or has its answer (ui/webcore_overview.py's overview_snapshot: health, Slurm,
              nodes, Jobs' counts, what ssh said last, the site; no secrets); Health reads the same answer
  scratch     the tab's one search of old files in scratch changed (ui/webcore_storage.py's scratch_snapshot; None: no
              view shows it any more): its state, its directory, the last result, an Abort with who did it
Of no tab (published with the tab None, to every page that subscribed with uid ANY), besides tabs:
  transfers   the transfers' snapshot is a new one (core.transfers(): ui/webcore_transfers.py): the ids of the
              transfers that changed ([]: only the tab's label or the footer), None: the list itself, the endpoints
  transfer-notice  what a transfer says that nobody caused (a run ended: done, failed: …, paused): (its id, its name,
              message, severity, seconds), shown by every page whatever it shows
  links       the snapshot of the links and drives is a new one (core.links(): ui/webcore_links.py); data None
  link-notice what someone did to a link (made, extended, revoked, a new password) and what a web link says (a login,
              its relay lost): (title, message, severity, seconds), shown by every page whatever it shows
  tab-notice  what someone did to a tab (added it, saved its SSH settings, closed it, touched files in its scratch), with who did it: (the tab's
              name, message, severity, seconds), shown by every page whatever it shows
  options     a view saved Options or muted a rule (ui/webcore_options.py): {"keys": the config keys written, "by": who
              (None: slurp's terminal; else a web link's id, "": not known), "said": the notice (shown by every page
              but the one that did it: "page", its client id), "said_web": the same with the web's field labels}; open dialogs and windows follow
  update      a newer slurp is known, or it was skipped (ui/webcore_docs.py's update_snapshot: {"version": None when
              there is none, "current", "how", "command", "by": who skipped it (None: slurp's terminal), "skipped": the
              version skipped, else None}); the header's ⬆ follows
Subscribers must be quick: they run on NiceGUI's loop, which serves every browser."""

import logging

from . import away

log = logging.getLogger("slurp")

ANY = None # (the "tab" of a topic of no tab: the tabs themselves)
ONCE = {"jobs"} # (topics whose subscribers draw all of what is there then)


ENDS = "slurp_ends" # (a page's client keeps there what ends with it: {a token: fn}, when_gone)

def when_gone(client, fn):
  """fn() when the page goes, until the returned function is called: what ends before its page (a subscription of a
  subtab that closed, a wizard, a dialog) does not stay with the page. NiceGUI keeps every handler of client.on_delete
  until the page goes, with all it holds: so the page has ONE handler, which calls what is still open then"""
  fns = getattr(client, ENDS, None)
  if fns is None:
    fns = {}
    setattr(client, ENDS, fns)
    def gone():
      for token in list(fns): # (one that ends may end others: each once, while it is still there)
        end = fns.pop(token, None)
        if end is not None:
          try:
            end()
          except Exception:
            log.exception("the web UI: ending what a page had open failed")
    client.on_delete(gone)
  token = object()
  fns[token] = fn
  return lambda: fns.pop(token, None)

def open_ends(client):
  """How many things of the page end with it now (when_gone)"""
  return len(getattr(client, ENDS, None) or ())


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
      forget() # (ended before its page: the page no longer keeps it, nor the view it belongs to)
    forget = when_gone(client, end)
    return end

  def dispatch(self, uid, topic, data):
    """(on NiceGUI's loop) What the app published, to its subscribers"""
    keys = [((uid, topic), (data,))] + ([(("*", topic), (uid, data))] if uid is not ANY else [])
    for key, args in keys:
      for entry in list(self.subscribers.get(key, [])):
        client = entry[0]
        if client.is_deleted:
          continue
        if topic in ONCE and away.away(client):
          def back(key=key, entry=entry, args=args):
            if entry in self.subscribers.get(key, ()): # (else its view was closed meanwhile)
              self.tell(topic, entry, args)
          away.once_back(client, (uid, id(entry)), back) # (of each tab, for one who hears of every tab)
          continue
        self.tell(topic, entry, args)

  def tell(self, topic, entry, args):
    client, fn = entry
    try:
      with client:
        fn(*args)
    except Exception:
      log.exception(f"the web UI: a page's subscriber of {topic} failed")
