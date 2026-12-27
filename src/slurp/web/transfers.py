"""The Transfers tab in a browser (the TUI's ui/transfers_tab.py): always there, first in the header. Its subtabs: the
list of transfers and the endpoints (they stay), and one for each transfer this browser opened, labelled with its
name (it follows a rename), closed when its transfer is gone. It has no connection of its own: what acts on a cluster
goes to that cluster's tab (view.show_cluster).

What it shows is the app's snapshot of the transfers (core.transfers(): ui/webcore_transfers.py), heard of by the topic
"transfers"; the panel says to the app what this page shows (the transfer whose subtab is the one shown, while the
browser shows Transfers: its details; the endpoints while their subtab or a wizard is shown)."""

import asyncio

from . import tabmove, theme, viewbox
from .view import SubtabPanel, end_view

LIST, ENDPOINTS = "list", "endpoints"


def label_of(name):
  """A transfer's subtab: its name (40 characters); its icon: the subtab's (the transfer's)"""
  return name[:40]

def subtab_of(tid):
  return f"transfer {tid}"


class TransfersPanel(SubtabPanel):
  """The Transfers tab, as one browser shows it. For its views (the list, a transfer's, the endpoints', a wizard):
  view (the BrowserView), core, hub, client; snapshot(), entry(tid); subscribe(fn); tell (for a command of the core);
  open_transfer(tid); shows(name); need_endpoints(who), release_endpoints(who)"""
  HOME = LIST
  CLOSE_TIP = "close the subtab (the transfer goes on)"

  def __init__(self, view):
    from nicegui import ui
    from .cancel import notify, on_page
    from .transferlist import TransferList
    self.view, self.core, self.hub, self.client = view, view.core, view.hub, view.client
    self.viewer = (self.client.id, "transfers") # (who this page is to the app: what it shows)
    self.tell = on_page(self.client, notify) # (what a command of the core says: in this page)
    self.init_subtabs()
    self.tips = {}       # subtab name -> the tooltip of its tab (a transfer's full name)
    self.needs = set()   # who needs the endpoints in the snapshot (the Endpoints subtab while shown, a wizard)
    self.said = ((), False) # what this page last said it shows (and the app's snapshot has)
    self.saying = asyncio.Lock()
    self.to_open = None  # a transfer to open once the snapshot has it (just added)
    self.endpoints = None # the EndpointsView (made when first shown)
    with ui.column().classes("w-full gap-2 " + viewbox.PANEL) as self.box:
      self.subtabs = ui.tabs(value=LIST, on_change=lambda e: self.show_subtab(e.value)).props("dense inline-label no-caps align=left") \
        .classes("min-w-0 slurp-subnav w-full")
      tabmove.movable(self.subtabs) # (a transfer's subtab moved with the mouse; these two stay first)
      with self.subtabs:
        with tabmove.pinned(ui.tab(name=LIST, label="All transfers", icon=theme.icon("jobs"))):
          ui.tooltip("the list of transfers: the first subtab of the Transfers tab")
        with tabmove.pinned(ui.tab(name=ENDPOINTS, label="Endpoints", icon=theme.icon("connect"))):
          ui.tooltip("the endpoints: the machine slurp runs on, the cluster tabs, S3, Globus, …")
      self.area = ui.column().classes("w-full")
      with self.area:
        self.list = TransferList(self)
        self.endpoints_box = ui.column().classes("w-full " + viewbox.BOX)
    self.endpoints_box.visible = False
    self.fixed = {LIST: self.list.box.classes(viewbox.BOX), ENDPOINTS: self.endpoints_box}
    self.subscribe(self.changed)

  # ---- for its views
  def snapshot(self):
    """The app's snapshot of the transfers (ui/webcore_transfers.py: to read only)"""
    return self.core.transfers()

  def entry(self, tid):
    """A transfer in the snapshot ({"t": its copy, "ends", "client", "checking", "verifying", "reloaded", "details":
    None while its subtab is not the one shown, and until the app heard that it is}); None: it is gone"""
    return self.snapshot()["transfers"].get(tid)

  def subscribe(self, fn):
    """fn(ids) when the snapshot is a new one (ids: the transfers that changed; None: the list itself, the
    endpoints), until the page is gone or the returned function is called"""
    return self.hub.subscribe(self.client, None, "transfers", fn)

  def shows(self, name):
    """Is that subtab the one this browser shows now (a view's timer works only then)"""
    return self.view.in_transfers and self.subtabs.value == name and not self.box.is_deleted

  async def need_endpoints(self, who):
    """who (a name: a wizard, a form) needs the endpoints in the snapshot ("endpoints", "kinds") until
    release_endpoints(who) -> the snapshot with them (always: also for who asks while another's asking is under way).
    What the app read from the keyring is read again for it (a wizard, an endpoint's window that opens: as the
    terminal's)"""
    had = self.said[1] # (the endpoints are shown already: the app does not read the keyring again by itself)
    self.needs.add(who)
    snapshot = await self.say_shown()
    if had:
      try:
        snapshot = await self.core.transfers_keyring_again()
      except RuntimeError: # (slurp is ending)
        pass
    return snapshot

  def release_endpoints(self, who):
    self.needs.discard(who)
    self.say_soon()

  # ---- what this page shows, said to the app
  def transfers_shown(self):
    """The transfers this browser shows now: the one whose subtab is the one shown, while it shows the Transfers tab
    (not every one it has a subtab of: the app looks at a shown one's run every few seconds, at its login)"""
    name = self.subtabs.value or ""
    return (name.split(" ", 1)[1],) if self.view.in_transfers and name.startswith("transfer ") and name in self.views else ()

  async def say_shown(self):
    """What this page shows now (the transfer of the subtab shown, whether the endpoints) to the app, if it changed
    -> the snapshot"""
    async with self.saying: # (one at a time: who comes while it is being said waits for the answer, then has it)
      now = (self.transfers_shown(), bool(self.needs))
      if now != self.said:
        try:
          await self.core.transfers_shown(self.viewer, *now)
        except RuntimeError: # (slurp is ending)
          return self.snapshot()
        self.said = now # (said: the app's snapshot has it)
    return self.snapshot()

  def say_soon(self):
    from nicegui import background_tasks
    background_tasks.create(self.say_shown(), name="transfers shown")

  # ---- its subtabs
  def show(self, sub):
    """Show a subtab: "list", "endpoints", or a transfer's (its id)"""
    if sub in (LIST, ENDPOINTS):
      self.subtabs.set_value(sub)
      self.show_subtab(sub)
    else:
      self.open_transfer(sub)

  def open_transfer(self, tid):
    """A transfer's subtab (open already: shown); one the snapshot does not have yet (just added): once it has it"""
    entry = self.entry(tid)
    if entry is None:
      self.to_open = tid
      return
    self.to_open = None
    name = subtab_of(tid)
    new = name not in self.views
    from .transferview import TransferView
    self.open_view(name, lambda box: TransferView(self, tid, box), label=label_of(entry["t"].name), icon="transfer")
    if new:
      from nicegui import ui
      with self.views[name][0]:
        self.tips[name] = ui.tooltip(entry["t"].name)
      self.say_soon()

  def close_view(self, name, asked=False):
    super().close_view(name, asked)
    if name not in self.views:
      self.tips.pop(name, None)
      self.say_soon()

  def show_subtab(self, name):
    super().show_subtab(name)
    if name == ENDPOINTS and self.endpoints is None:
      from .endpoints import EndpointsView
      self.endpoints = EndpointsView(self, self.endpoints_box)
    self.shown()

  def shown(self):
    """The tab is shown, or another of its subtabs: the list works only while it is the one shown, the endpoints are
    in the snapshot only while their subtab is, a transfer's details only while its subtab is"""
    on = self.view.in_transfers
    self.list.active(on and self.subtabs.value == LIST)
    (self.needs.add if on and self.subtabs.value == ENDPOINTS else self.needs.discard)(ENDPOINTS)
    self.say_soon()

  hidden = shown # (this browser shows a cluster tab)

  def changed(self, ids=None):
    """The snapshot is a new one: the subtab of a transfer that is gone closes, a label follows its name"""
    transfers = self.snapshot()["transfers"]
    for name in [n for n in self.views if n.startswith("transfer ")]:
      entry = transfers.get(name.split(" ", 1)[1])
      if entry is None:
        self.close_view(name, asked=True)
        continue
      tab, label = self.views[name][0], label_of(entry["t"].name)
      if tab.label != label:
        tab.label = label
        tab.update()
      if self.tips[name].text != entry["t"].name: # (its full name)
        self.tips[name].text = entry["t"].name
    if self.to_open is not None and self.to_open in transfers:
      self.open_transfer(self.to_open)

  def ended(self):
    """The page is gone: the work of its views stops, the app is told that it shows nothing any more"""
    super().ended()
    for view in (self.list, self.endpoints):
      end_view(view)
    self.list.active(False)
    self.needs.clear()
    async def gone():
      try:
        await self.core.transfers_shown(self.viewer)
      except Exception: # (slurp is ending; the app drops what a page that is gone showed by itself)
        pass
    try:
      from nicegui import background_tasks
      background_tasks.create(gone(), name="transfers no longer shown")
    except Exception:
      pass
