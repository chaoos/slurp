"""The Endpoints subtab of the Transfers tab in a browser (the TUI's EndpointsScreen): this machine, the cluster tabs,
and the defined ones (S3, Globus, SMB, WebDAV), with their states and how many transfers use each; and the window of
one that is no tab (the TUI's EndpointScreen), in a dialog. slurp/endpointview.py decides what they show and say.

The endpoints are the app's, the same in every view (the snapshot's "endpoints", there while a page shows them); this
browser's own: the row chosen. A click chooses a row (the terminal's cursor; web/chosenrow.py, as the list of
transfers): the note under the list describes it, the bar above acts on it (Connect, Disconnect, Test, Edit…, Globus
link…, Delete, as the terminal's keys), its name opens its window. What a tab's row opens in the terminal (its
connection window, its SSH settings) is not in the web UI yet: said so."""

import time

from . import pull, theme
from .clipboard import copy_button
from .away import away
from .. import endpointview as EV, joblist
from .joblist import PARTS_CELL, STYLE_CLASS, parts
from .transferlist import NAME_CELL
from .help import help_button, help_corner
from .toast import toast
from .busy import busy_click

# where the TUI's texts name its keys, the web names its controls or says nothing (drafts, for Roman's OK)
HINTS = {"open": "", "untested": " (Test)"}
LEVEL_BORDER = {"good": "var(--s-ok)", "warn": "var(--s-warn)", "bad": "var(--s-err)"} # (the window's border, by its level)


def browser_rows(endpoints):
  """The snapshot's endpoints as the table takes them"""
  out = []
  for e in endpoints:
    row = EV.list_row(e, len(e["users"]))
    out.append({**row, "title": e["name"], "name": parts(row["name"]), "state": parts(row["state"])})
  return out

def show_rows(box, rows, shown=None):
  """Rows of a view model ([(label, parts)]; one without a label: only its text) in box, as a grid of labels and
  values; shown: what it shows now (drawn again only when it differs) -> rows"""
  from nicegui import ui
  if rows == shown:
    return rows
  box.clear()
  with box:
    if len(rows) == 1 and rows[0][0] is None:
      with ui.element("div"):
        for text, style in rows[0][1]:
          ui.label(text).classes(STYLE_CLASS.get(style, "")).style("display: inline; white-space: pre-wrap")
      return rows
    with ui.grid(columns="max-content 1fr").classes("gap-x-4 gap-y-0 w-full"):
      for label, items in rows:
        ui.label(label).classes("text-weight-bold").style("white-space: nowrap")
        with ui.element("div").style("min-width: 0; overflow-wrap: anywhere"):
          for text, style in items:
            ui.label(text).classes(STYLE_CLASS.get(style, "")).style("display: inline; white-space: pre-wrap")
  return rows


class EndpointsView:
  """The endpoints, in the box of the panel's Endpoints subtab (made when it is first shown). panel: the
  TransfersPanel (web/transfers.py); the endpoints are in the snapshot while the subtab is shown
  (panel.snapshot()["endpoints"]). It is made BEFORE the snapshot has them (the panel tells the app after: None at
  first): it draws empty and fills when the snapshot is a new one (panel.subscribe)"""

  def __init__(self, panel, box):
    from nicegui import ui
    from .chosenrow import ChosenRow
    self.panel, self.core, self.client = panel, panel.core, panel.client
    self.shown_rows = None
    self.shown_note = None
    self.to_choose = None # an endpoint to choose once the snapshot has it (just added)
    self.shown_at = time.time()
    self.reloading = False
    with box, ui.column().classes("w-full gap-1") as self.box:
      with ui.row().classes("items-center gap-2 w-full slurp-bar"):
        ui.button("New endpoint…", icon=theme.icon("new_script"), on_click=busy_click(self.new), color="primary").props("no-caps dense").classes("q-px-sm")
        reload = ui.button("Reload", icon=theme.icon("reload"), on_click=busy_click(self.reload)).props("no-caps dense outline").classes("q-px-sm").tooltip(EV.TIPS["reload"])
        pull.reloads(reload, self.reload)
        ui.space()
        self.countdown = ui.button("", icon=theme.icon("reload"), on_click=busy_click(self.toggle_auto_refresh)).props("flat dense no-caps").classes("slurp-countdown") \
          .tooltip("the next automatic refresh of this view (a click: automatic refreshing off, or on again)")
        help_button("EndpointsScreen")
      with ui.row().classes("items-center gap-2 w-full slurp-bar") as self.actions: # (what acts on the row chosen)
        flat = "no-caps dense flat"
        self.buttons = {
          "open": ui.button("Open", on_click=lambda: self.open(self.row.id)).props(flat).tooltip("its window (also: a click on its name)"),
          "connect": ui.button("Connect", icon=theme.icon("connect"), on_click=busy_click(self.connect)).props(flat).tooltip(EV.TIPS["connect"]),
          "disconnect": ui.button("Disconnect", icon=theme.icon("disconnect"), on_click=busy_click(self.disconnect)).props(flat),
          "test": ui.button("Test", icon=theme.icon("check"), on_click=busy_click(self.test)).props(flat).tooltip(EV.TIPS["test"]),
          "edit": ui.button("Edit…", icon=theme.icon("edit"), on_click=busy_click(self.edit)).props(flat).tooltip("its settings"),
          "globus": ui.button("Globus link…", on_click=busy_click(self.globus_link)).props(flat).tooltip(EV.TIPS["globus"]),
          "delete": ui.button("Delete", icon=theme.icon("cancel_job"), on_click=busy_click(self.delete), color="negative").props(flat),
        }
      columns = [{"name": key, "label": label, "field": key, "align": "left"} for key, label in EV.COLUMNS]
      self.table = ui.table(columns=theme.row_classes(columns, "name", "state"), rows=[], row_key="id", pagination={"rowsPerPage": 0}) \
        .classes("w-full slurp-rows").props('flat dense virtual-scroll hide-bottom table-style="max-height: calc(100dvh - 280px)"')
      theme.row_height(self.table, 62)
      theme.sortable(self.table) # (a click on a header sorts; the order slurp gives first)
      self.note = ui.element("div").classes("q-px-sm").props('data-testid="endpoints-note"')
      self.timer = ui.timer(1.0, self.tick)
    self.table.add_slot("body-cell-state", PARTS_CELL)
    self.table.add_slot("body-cell-name", NAME_CELL)
    self.table.on("open", lambda e: self.open(e.args))
    self.row = ChosenRow(self.table, self.show_chosen) # (the row chosen: a click on it, its mark; web/chosenrow.py)
    self.end = panel.subscribe(lambda ids: self.refresh() if ids is None else None) # (None: the endpoints changed; ids: only transfers)
    self.refresh()

  def ended(self):
    """Its page is gone: what it began ends"""
    self.end()
    self.timer.cancel()

  # ---- the rows
  def endpoints(self):
    """The endpoints of the snapshot (None: it has none now: this view is not the one shown)"""
    return self.panel.snapshot()["endpoints"]

  def current(self):
    """The endpoint of the row chosen, as it is now (None: no rows)"""
    return next((e for e in self.endpoints() or () if e["id"] == self.row.id), None)

  def refresh(self):
    """The list drawn again from the snapshot (it is a new one); while it has no endpoints (this subtab is not the
    one shown, or the app did not hear yet that it is): as it was"""
    endpoints = self.endpoints()
    if self.box.is_deleted:
      return
    if endpoints is None:
      if self.shown_rows is None: # (nothing yet: nothing to act on)
        self.show_chosen()
      return
    rows = browser_rows(endpoints)
    if rows != self.shown_rows: # (sent to the browser only when they changed)
      self.table.rows = self.shown_rows = rows
    if self.to_choose is not None and any(r["id"] == self.to_choose for r in rows):
      self.row.id, self.to_choose = self.to_choose, None
    self.row.follow(rows) # (at the start: the first; the one chosen is gone: the row where it was)
    self.show_chosen()

  def show_chosen(self):
    """The note of the endpoint chosen, and which of the actions it can take now"""
    from .job_actions import show_parts
    e = self.current()
    note = EV.note_parts(e, e["users"] if e else (), HINTS["open"])
    if note != self.shown_note:
      self.shown_note = note
      show_parts(self.note, note)
    can = {**EV.actions(e), "open": e is not None}
    for name, button in self.buttons.items():
      if name == "globus": # (only a cluster tab has it)
        if button.visible != can[name]:
          button.visible = can[name]
      elif button.enabled != can[name]:
        button.set_enabled(can[name])

  def tick(self):
    """Each second while the endpoints are shown: the countdown to the next automatic reload, and the reload when it
    is due (shared with the list of transfers: one that another view made within the time counts)"""
    if self.box.is_deleted or not self.panel.shows("endpoints") or away(self.client):
      return
    on, every, now = joblist.auto_refresh(), joblist.refresh_seconds(), time.time()
    last = max(self.panel.snapshot()["reloaded"], self.shown_at)
    if on and last + every - now <= 0 and not self.reloading:
      from nicegui import background_tasks
      self.reloading = True
      async def due():
        try:
          await self.core.transfers_refresh_due()
          self.shown_at = time.time()
        finally:
          self.reloading = False
      background_tasks.create(due(), name="endpoints reload")
    theme.show_countdown(self.countdown, on, every, last, now, None)

  async def reload(self):
    """Reload: the S3, SMB, WebDAV and Globus endpoints are tested again (and the transfers' runs looked at)"""
    await self.core.transfers_reload()
    self.shown_at = time.time()
    self.tick()

  async def toggle_auto_refresh(self):
    on = not joblist.auto_refresh()
    await self.core.set_auto_refresh(on)
    toast(f"automatic refreshing {'on: every ' + str(joblist.refresh_seconds()) + ' s' if on else 'off (reload this view by hand)'}", timeout=4000)
    self.tick()

  # ---- what acts on the endpoint chosen (the terminal's questions and messages)
  async def new(self):
    from .endpoint_forms import new_endpoint
    eid = await new_endpoint(self.panel.view)
    if eid is not None:
      self.choose(eid)

  def choose(self, eid):
    """That endpoint is the one chosen (one just added: once the snapshot has it)"""
    self.to_choose = eid
    self.refresh()

  async def open(self, eid):
    """Its name (or Open): its window; a tab's is its connection window (web/connwindow.py)"""
    from .job_actions import tell
    if eid is None:
      return
    self.row.choose(eid)
    e = self.current()
    if e is None:
      return
    if e["is_tab"]: # (a tab's window is its connection window, as the terminal's)
      from .connwindow import open_connection
      uid = e["uid"]
      if uid is None:
        tell(EV.not_open(e["name"]), "warning", EV.TITLE)
      else:
        await open_connection(self.panel.view, uid)
      return
    await EndpointWindow(self.panel, eid).show()

  async def connect(self):
    e = self.current()
    if e is None or e["connected"]:
      return
    if e["is_tab"]: # (its tab, with its login: this browser shows it and connects, as the terminal)
      tab = self.panel.view.show_cluster(e["uid"]) if e["uid"] is not None else None
      if tab is not None:
        await tab.connect()
      return
    from .endpoint_forms import connect_endpoint
    await connect_endpoint(self.panel.view, e["id"])

  async def disconnect(self):
    e = self.current()
    if e is not None and e["connected"] and e["kind"] != "local":
      from .tabs import by
      await self.core.endpoint_disconnect(e["id"], by=by(self.panel.view)) # (a tab's: the views showing it are told who did it)

  async def test(self):
    e = self.current()
    if e is not None:
      from .endpoint_forms import test_endpoint
      await test_endpoint(self.panel.view, e["id"])

  async def edit(self):
    from .job_actions import tell
    e = self.current()
    if e is None:
      return
    if e["kind"] == "tab": # (a tab's Edit…: its SSH settings, as the terminal's)
      from .sshform import edit_settings
      uid = e["uid"]
      if uid is None:
        tell(EV.not_open(e["name"]), "warning", EV.TITLE)
      else:
        await edit_settings(self.panel.view, uid)
    elif e["kind"] == "local":
      tell(EV.NOTHING_TO_SET, "information", EV.TITLE, 4)
    else:
      from .endpoint_forms import edit_endpoint
      await edit_endpoint(self.panel.view, e["id"], e["kind"])

  async def globus_link(self):
    """A cluster tab: its link to a Globus collection (its site's)"""
    e = self.current()
    if e is not None and e["kind"] == "tab":
      from .endpoint_forms import edit_endpoint
      await edit_endpoint(self.panel.view, e["id"], "tab")

  async def delete(self):
    from .job_actions import tell
    from .scriptview import confirm
    e = self.current()
    if e is None:
      return
    refused = EV.delete_refusal(e, e["users"])
    if refused:
      tell(*refused)
      return
    if await confirm(*EV.delete_question(e["name"])):
      await self.core.endpoint_delete(e["id"], self.panel.tell)


class EndpointWindow:
  """The window of an endpoint that is no tab, in a dialog (it only shows: a click beside it closes it too): its
  settings (its secrets: only whether the keyring has them), what its server says of itself, its connection, the
  transfers that use it, the course of its tests; Copy address, Test, Edit…, Disconnect. It follows the snapshot while
  it is open, and closes when its endpoint is gone"""

  def __init__(self, panel, eid):
    self.panel, self.core, self.eid = panel, panel.core, eid
    self.who = f"endpoint window {eid}"
    self.rclone = None      # rclone's version there (None: being asked; (): none)
    self.server = None      # what its server says of itself (None: being asked)
    self.server_for = None  # the last test it was asked after
    self.asking = False
    self.facts = None       # the keyring, the Globus login (core.endpoint_facts; None: being asked)
    self.shown = {}
    self.title_shown = None

  def endpoint(self):
    return next((e for e in self.panel.snapshot()["endpoints"] or () if e["id"] == self.eid), None)

  async def show(self):
    """The window, until it is closed"""
    from nicegui import background_tasks, ui
    from .job_actions import answer_of
    try:
      from .busy import opening
      _, closed = await opening(self.panel.view, self.panel.need_endpoints(self.who)) # (it opens: what the keyring has is read again)
      if closed:
        return
      e = self.endpoint()
      if e is None or e["definition"] is None:
        return
      with ui.dialog() as self.dialog, ui.card().style("width: min(110ch, 96vw); max-width: 96vw; max-height: 90dvh") as self.card:
        help_corner("EndpointScreen")
        self.title = ui.element("div").classes("text-weight-bold").props('data-testid="endpoint-title"')
        with ui.scroll_area().classes("slurp-dialog-body slurp-dialog-fill").style("height: min(60dvh, 40rem)"):
          self.parts = {}
          for part, head in EV.WINDOW_PARTS:
            ui.label(head).classes("slurp-section")
            self.parts[part] = ui.element("div").classes("w-full q-mb-sm").props(f'data-testid="endpoint-{part}"')
        with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
          copy_button(self.copy, EV.TIPS["copy"], "Copy address", "no-caps flat")
          ui.button("Test", icon=theme.icon("check"), on_click=busy_click(self.test), color="primary").props("no-caps").tooltip(EV.TIPS["test"])
          ui.button("Edit…", icon=theme.icon("edit"), on_click=busy_click(self.edit)).props("no-caps flat").tooltip(EV.TIPS["edit_window"])
          self.disconnect_button = ui.button("Disconnect", icon=theme.icon("disconnect"), on_click=busy_click(self.disconnect), color="negative").props("no-caps flat")
          ui.button("Close", on_click=self.dialog.close).props("no-caps flat").classes("slurp-last")
        self.timer = ui.timer(1.0, self.draw) # (how long ago its last test was)
      self.end = self.panel.subscribe(lambda ids: self.draw())
      self.draw()
      if e["kind"] in EV.FIELDS:
        background_tasks.create(self.ask_rclone(), name="rclone version")
      background_tasks.create(self.ask_facts(), name="endpoint facts")
      self.ask_server()
      await answer_of(self.dialog)
    finally:
      self.panel.release_endpoints(self.who)
      for end in (getattr(self, "end", None), getattr(getattr(self, "timer", None), "cancel", None)):
        if end is not None:
          end()

  @property
  def gone(self):
    return self.dialog.is_deleted

  async def ask_rclone(self):
    self.rclone = await self.core.rclone_version()
    self.draw()

  async def ask_facts(self):
    self.facts = await self.core.endpoint_facts()
    self.draw()

  def ask_server(self):
    """What its server says of itself, asked by the app in a thread; again after each test"""
    from nicegui import background_tasks
    e = self.endpoint()
    if e is None or self.asking:
      return
    self.asking, self.server, self.server_for = True, None, e["tested"]
    async def ask():
      try:
        rows = await self.core.endpoint_probe(self.eid)
      finally:
        self.asking = False
      self.server = list(rows or ())
      self.draw()
    background_tasks.create(ask(), name="server info")

  def draw(self):
    from .job_actions import show_parts
    if self.gone:
      return
    e = self.endpoint()
    if e is None or e["definition"] is None: # (deleted meanwhile)
      self.dialog.close()
      return
    d = EV.definition_of(e["definition"])
    title, level = EV.window_title(e)
    if title != self.title_shown:
      self.title_shown = title
      show_parts(self.title, title)
      self.card.style(f"border-left: 4px solid {LEVEL_BORDER[level]}")
    if self.server is not None and e["tested"] != self.server_for: # (tested again: asked again)
      self.ask_server()
    facts = self.facts or {}
    rows = {"settings": EV.settings_rows(d, e["definition"]["secrets"]), "server": EV.server_rows(self.server),
            "connection": EV.connection_rows(e, d, e["tested"], self.rclone, facts.get("keyring", ""), facts.get("globus"), hint=HINTS["untested"]),
            "used": EV.used_rows(self.eid, [entry["t"] for entry in self.panel.snapshot()["transfers"].values()]),
            "course": EV.course_rows(e["events"])}
    for part, box in self.parts.items():
      self.shown[part] = show_rows(box, rows[part], self.shown.get(part))
    if self.disconnect_button.enabled != e["connected"]:
      self.disconnect_button.set_enabled(e["connected"])

  # ---- the buttons
  async def test(self):
    from .endpoint_forms import test_endpoint
    await test_endpoint(self.panel.view, self.eid)
    if not self.gone:
      await self.ask_facts() # (it may have logged in to Globus)

  async def edit(self):
    from .endpoint_forms import edit_endpoint
    e = self.endpoint()
    if e is not None:
      await edit_endpoint(self.panel.view, self.eid, e["kind"]) # (its form, over the window)
      if not self.gone:
        await self.ask_facts()

  async def disconnect(self):
    from .tabs import by
    await self.core.endpoint_disconnect(self.eid, window=True, by=by(self.panel.view))

  async def copy(self):
    from .clipboard import copy_text
    e = self.endpoint()
    address = EV.address_of(EV.definition_of(e["definition"])) if e is not None else ""
    if address:
      return await copy_text(address, "the address")
