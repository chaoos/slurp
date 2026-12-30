"""Links (shells and drives for the user's own terminal, web links) and a tab's drive in a browser: the header's
control (what the terminal's footer says of the shown tab's links and its drive; a click: the list of links and
sessions with the drive, web/linklist.py), the countdown to the web link that ends first (⏱; a click: its window,
web/linkwindow.py) with the warning a few minutes before, in the pages that came through that link, and what the
parts share: which link a page came through, a Copy, the snapshot and its topic.

What they show is the app's snapshot of the links (core.links(): ui/webcore_links.py), heard of by the topic "links";
linkview.py says it in words (the terminal's). A link's password and the token of its URL are dots in the snapshot
(decision 3 of M4): only copy() and helper_url() ask the app for the real text, which goes to the browser's clipboard
or, as the helper's link, to the slurp helper (Open on my computer), and is shown nowhere."""

import time

from .. import linkview as LV
from .toast import toast

NO_LINKS = "Links" # (the control when nothing is open: it is always there; its icon: the terminal's ⇄)
GONE = "that link is gone"
# Where a page says what happens to links and drives (what the app says of them to every browser, a Copy, a refusal,
# how a mount went): at the bottom left. Their dialogs are tall, with their buttons at the bottom right; NiceGUI puts
# a notification at the bottom centre, where it lay over New password, Extend lifetime…, Revoke until it went (at the
# top it would lie over the header's own controls). On a phone each is at the top all the same (web/narrow.py): there a
# dialog is a sheet at the bottom, and a tap goes through what is said to the control under it.
SAID = "bottom-left"


def page_link(view):
  """The id of the web link the view's page came through ("": not known: no session holder in front)"""
  return view.server.pages.get(view.client.id, "")

def this_view(view, link):
  """The page came through this link (per link, not per session: the page knows its link's id; decision 8)"""
  return bool(link is not None and link.kind == "web" and page_link(view) == link.id)

def find(view, link_id):
  """A link's masked copy in the snapshot of the moment (None: gone)"""
  return next((l for l in view.core.links()["links"] if l.id == link_id), None)

def subscribe(view, fn):
  """fn() at each new snapshot of the links, in the page's context, until the page is gone or the returned function
  is called (a dialog: call it when it closes)"""
  return view.hub.subscribe(view.client, None, "links", lambda _data=None: fn())

def tell(message, severity="information", caption=None, timeout=None):
  """A notification of the links' dialogs on this page (job_actions.tell, at SAID)"""
  from .job_actions import tell
  tell(message, severity, caption, timeout, position=SAID)

def said(message, severity="information", title="", timeout=None):
  """What the app says of a link or a drive (cancel.notify, at SAID)"""
  from .cancel import notify
  notify(message, severity, title, timeout, position=SAID)

def teller(view):
  """The tell to pass to a command of the core: what it says later is shown in this page"""
  from .cancel import on_page
  return on_page(view.client, said)

async def through_cloudflare(view):
  """The page came through a Cloudflare web link: Cloudflare carries what is copied or typed in it (a dialog that
  hands out a secret says so: linkview.CLOUDFLARE_COPY)"""
  return await view.core.link_is_cloudflare(page_link(view))

async def copy(view, link_id, what, parent=None):
  """Copy of a link: its password ("password"), a command ("command <n>": linkview.link_commands), its helper link
  ("helper"), a Cloudflare link's address ("address"): the app's real text to this browser's clipboard, shown
  nowhere (a browser that does not let the page: said, not shown) -> whether it was copied. What the app refuses (a
  command of a link whose relay is not ready any more) is said, nothing is copied"""
  from .clipboard import copy_secret
  found = await view.core.link_copy(link_id, what)
  if view.client.is_deleted:
    return False
  if found is None:
    toast(GONE if find(view, link_id) is None else "that is not there (any more)", type="warning", position=SAID)
    return False
  text, label = found
  if text is None: # (refused: why, e.g. its relay was lost since the commands were drawn)
    toast(label, type="warning", position=SAID)
    return False
  return await copy_secret(text, label, parent=parent)

async def helper_url(view, link_id):
  """The slurp:// link of the slurp helper for a link (None: none): for Open on my computer, which the page opens
  itself (decision 11); never shown"""
  found = await view.core.link_copy(link_id, "helper")
  return None if found is None else found[0] # (None also if refused)


class LinksControl:
  """The header's part for links: the footer's words of the tab shown, the countdown; built in the header (the
  current slot)"""

  def __init__(self, view):
    from nicegui import ui
    self.view = view
    self.warned = set() # what this page was warned about (linkview.warn_key)
    self.now = time.time # (the clock the countdown is counted with)
    self.web = ui.button("This slurp in your browser…", on_click=self.web_setup).props("flat dense no-caps") \
      .tooltip("a web link: this slurp in a browser, from anywhere")
    self.timer = ui.button("", on_click=self.open_deadline).props('flat dense no-caps data-testid="web-timer"') \
      .tooltip("until the web link that ends first ends (a click: its window)")
    self.timer.visible = False
    self.button = ui.button(NO_LINKS, icon="sym_o_link", on_click=self.open_list).props('flat dense no-caps data-testid="links"') \
      .tooltip("links (shells and drives from your own terminal, web links) and the tab's drive: the list")
    self.ticker = ui.timer(1.0, self.tick)
    self.end = subscribe(view, self.refresh)
    self.refresh()

  def ended(self):
    self.end()
    self.ticker.cancel()

  def text(self):
    """What the terminal's footer says of the links of the tab shown (Transfers: of the web links) and its drive"""
    footer = self.view.core.links()["footer"]
    uid = None if self.view.in_transfers else self.view.shown
    parts = footer.get(uid, footer.get(None, []))
    return LV.plain(parts).removeprefix(" · ").removeprefix("⇄ ").replace(" · ⛁", "  ⛁") or NO_LINKS # (⇄: the button's icon)

  def alarming(self):
    footer = self.view.core.links()["footer"]
    parts = footer.get(None if self.view.in_transfers else self.view.shown, [])
    return any("red" in style for _, style in parts)

  def refresh(self):
    """A new snapshot, or another tab shown"""
    text = self.text()
    if self.button.text != text:
      self.button.text = text
    self.button.classes(add="text-red-8" if self.alarming() else "", remove="" if self.alarming() else "text-red-8")
    self.web.visible = not self.view.core.links()["can_web"]
    self.view.narrow_items["web_view"].visible = self.web.visible # (its twin in ☰, on a phone)
    self.tick()

  def deadline(self):
    """(seconds left, the link's id, what) of the web link that ends first, None: none"""
    found = self.view.core.links()["deadline"]
    if found is None:
      return None
    left = found["when"] - self.now()
    return (left, found["link"], found["what"]) if left > 0 else None

  def own_deadline(self):
    """(seconds left, its masked copy, what) of the web link this page came through, None: it does not end (or the
    page came through none that is known)"""
    link = find(self.view, page_link(self.view)) if page_link(self.view) else None
    return LV.web_deadline([link], self.now()) if link is not None else None

  def tick(self):
    """(each second) The countdown, counted here from the end of the web link that ends first (as the terminal's);
    the warning, once, in a page that came through a link that ends (decision 9): for the page's OWN link, at its
    time (another link that ends some seconds before it does not put it off until that one is gone)"""
    found = self.deadline()
    self.timer.visible = found is not None
    if found is not None:
      left = found[0]
      text = LV.timer_text(left)
      if self.timer.text != text:
        self.timer.text = text
      ending = left <= LV.WEB_WARN
      self.timer.classes(add="text-amber-9" if ending else "", remove="" if ending else "text-amber-9")
    own = self.own_deadline()
    if own is None or own[0] > LV.WEB_WARN:
      return
    left, link, what = own
    key = LV.warn_key(link, what)
    if key in self.warned:
      return
    self.warned.add(key)
    from nicegui import background_tasks
    from .linkwindow import warn_ending
    background_tasks.create(warn_ending(self.view, link.id, what, left), name="a web link ends", context=self.view.client)

  async def open_deadline(self):
    found = self.deadline()
    if found is not None:
      from .linkwindow import open_link
      await open_link(self.view, found[1])

  async def open_list(self):
    from .linklist import open_links
    await open_links(self.view)

  async def web_setup(self):
    from .linksetup import open_setup
    await open_setup(self.view, "web", self.view.shown)
