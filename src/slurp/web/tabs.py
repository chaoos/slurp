"""The tabs themselves in a browser: what the parts of M5's stage 1 share (the SSH form: web/sshform.py; + and ✕ in
the header: web/tabsbar.py; the connection window: web/connwindow.py). Which web link a page came through (who did it:
the app logs and says it), the note where something secret is typed in a page that came through Cloudflare, the
snapshot of a tab's connection window and its topic, a new tab shown with its login, Reconnect and Disconnect of the
tab from this browser, Check… of a tab.

What they do goes through the app's commands (ui/webcore_tabs.py: core.ssh_*, core.tab_*, core.connection*); the
texts are sshform.py's and connview.py's (the terminal's, said for a page: web=True). What someone did to a tab (added,
its SSH settings saved, closed) the app says to every browser itself (the topic "tab-notice": BrowserView shows it);
a page says only what the app refused."""

from .. import endpointview as EV
from .links import SAID, page_link, said, tell, teller # noqa: F401 (where and how the tabs' dialogs say things: as the links')

GONE = "its tab is closed"
WAIT_FOR_TAB = 4.0 # seconds a page waits for the row of a tab the app just added


def by(view):
  """Who a command of this page is done by: the id of the web link the page came through ("": not known), as the
  holder said it (never what the browser says of itself)"""
  return page_link(view)

def not_there(what):
  """(the stubs of M5's stage 4: its parts replace them) What a part will show is not there yet"""
  tell(f"{what} is not there yet: see it in slurp's terminal", "warning")

async def through_cloudflare(view):
  """The page came through a Cloudflare web link: Cloudflare carries what is typed in it"""
  try:
    return await view.core.link_is_cloudflare(page_link(view))
  except RuntimeError: # (slurp is ending)
    return False

def cloudflare_note():
  """The note over a terminal in which something secret may be typed (the check's, the tab's shared login: a
  passphrase, a password, a one-time code), in a page that came through a Cloudflare web link (the endpoints' forms
  say the same: decision 8 of M3) -> its label (in the current slot)"""
  from nicegui import ui
  return ui.label(EV.CLOUDFLARE).classes("text-amber-9").props('data-testid="cloudflare-note"')

# ---- a tab's connection window: its snapshot (core.connection(uid)) and its topic
def subscribe_connection(view, uid, fn):
  """fn() at each new snapshot of the tab's connection window, in the page's context, until the page is gone or the
  returned function is called (a dialog: call it when it closes)"""
  return view.hub.subscribe(view.client, uid, "connection", lambda _data=None: fn())

# ---- a tab of this browser
def closes_with_tab(view, uid, dialog):
  """A dialog of a tab (it asks about the tab, or for something on it, or shows it) goes when its tab is closed by
  another view, as closed without an answer -> the function that ends this (call it when the dialog closes). Every
  browser is told who closed the tab (the app's notice): the dialog says nothing more. (A dialog made in the tab's
  panel needs none of it: it goes with the panel.)"""
  def tabs_changed(rows):
    if all(row["id"] != uid for row in rows) and not dialog.is_deleted:
      dialog.submit(None)
  return view.hub.subscribe(view.client, None, "tabs", tabs_changed)

async def show_new(view, uid, login=True):
  """Show the tab the app just added for this page (core.tab_add's uid): its row comes with the app's next publish.
  login: its login shows in this browser at once (this browser asked for the tab: as Connect) -> its panel, None: the
  page or the tab went meanwhile"""
  import asyncio
  for _ in range(int(WAIT_FOR_TAB / 0.05)):
    if uid in view.rows or view.client.is_deleted:
      break
    await asyncio.sleep(0.05)
  if view.client.is_deleted or uid not in view.rows:
    return None
  panel = view.show_cluster(uid)
  if panel is not None and login:
    panel.asked = True
    panel.refresh()
  return panel

async def reconnect(view, uid):
  """Reconnect of a tab from this browser (decision L1.7 of M5): the page shows the tab, and its new login at once
  (the terminal shows it only once it waits for input) -> "" or why not (said by the caller)"""
  panel = view.show_cluster(uid)
  if panel is None:
    return GONE
  panel.asked = True
  try:
    why = await view.core.tab_reconnect(uid, by=by(view))
  except RuntimeError: # (slurp is ending)
    why = "slurp is ending"
  if why and not view.client.is_deleted:
    panel.asked = False
  return why

async def disconnect(view, uid):
  """Disconnect of a tab from this browser -> "" or why not (the views showing the tab are told by the app)"""
  try:
    return await view.core.tab_disconnect(uid, by=by(view))
  except RuntimeError:
    return "slurp is ending"

async def check_tab(view, uid):
  """Check… of a tab (its connection window): the check of its connection as it is set up, in a terminal of this
  page (web/sshform.py: open_check); what the app refuses is said"""
  from .sshform import open_check
  check = await view.core.tab_check(uid)
  if view.client.is_deleted:
    return
  if "error" in check:
    tell(check["error"], "warning")
    return
  await open_check(view, {**check, "uid": uid}) # (the check of a tab: it goes with its tab)
