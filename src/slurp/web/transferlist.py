"""The list of transfers in a browser: the first subtab of the Transfers tab (the TUI's TransfersScreen;
slurp/transferlist.py decides what it shows and says). The transfers are the app's, the same in every view; this
browser's own: the sort (a click on a header; it starts from the order the terminal kept, and is not written back) and
the row chosen. A click chooses a row (the terminal's cursor: the first one at the start, kept by its transfer; marked
with a radio mark: web/chosenrow.py, the endpoints' list chooses the same way): the note under the list describes it,
the bar above acts on it (Pause, Continue, Run now, Edit…, Delete, as the terminal's keys), its name opens it in a
subtab."""

import time

from . import pull, theme
from .. import joblist, transferlist as TL, transferview as TV
from .away import away
from .joblist import HEADER_CELL, PARTS_CELL, icon_parts
from .help import help_button
from .toast import toast
from .busy import busy_click

# where the TUI's texts name its keys, the web names its controls or says nothing (drafts, for Roman's OK)
HINTS = {"summary": "", "tabs": TL.HINTS["tabs"]} # (+ is in the header here too)

NAME_CELL = ('<q-td :props="props"><a role="link" tabindex="0" class="cursor-pointer text-primary text-weight-bold" '
             'style="text-decoration: underline" @click.stop="$parent.$parent.$emit(\'open\', props.row.id)" '
             '@keydown.enter.stop="$parent.$parent.$emit(\'open\', props.row.id)">{{ props.row.title }}</a></q-td>')
PROGRESS_CELL = ('<q-td :props="props"><span v-if="props.row.comparing" class="text-amber-9">'
                 '<q-spinner size="1em" color="amber-9"/> comparing</span>'
                 '<q-linear-progress v-else-if="props.value !== null" :value="props.value" size="10px" style="width: 64px"/></q-td>')


def sym(name, text):
  """(the words; the icon: the control's)"""
  return text

def drawn(items):
  """Parts with their icons, for a cell"""
  return icon_parts(items)

def browser_rows(rows):
  """transferlist.list_rows' rows as the table takes them"""
  return [{"id": r["id"], "title": TV.plain(r["name"]), "name": drawn(r["name"]), "from": drawn(r["from"]), "to": drawn(r["to"]),
           "how": r["how"], "state": drawn(r["state"]), "comparing": r["comparing"],
           "progress": None if r["progress"] is None else r["progress"] / 100, "rate": r["rate"], "left": r["left"], "when": r["when"]}
          for r in rows]


class TransferList:
  """The list of transfers, as one browser shows it. panel: the TransfersPanel"""

  def __init__(self, panel):
    from nicegui import ui
    from .chosenrow import ChosenRow
    self.panel, self.core, self.client = panel, panel.core, panel.client
    self.sort = TL.kept_sort() # (this browser's: from the order the terminal kept)
    self.shown_rows = self.shown_columns = None
    self.shown_at = time.time()
    self.reloading = False
    with ui.column().classes("w-full gap-1") as self.box:
      with ui.row().classes("items-center gap-2 w-full slurp-bar"):
        ui.button("New transfer", icon=theme.icon("new_script"), on_click=busy_click(self.new_transfer), color="primary").props("no-caps dense").classes("q-px-sm") \
          .tooltip("set up a transfer")
        reload = ui.button("Reload", icon=theme.icon("reload"), on_click=busy_click(self.reload)).props("no-caps dense outline").classes("q-px-sm") \
          .tooltip("ask again now: the runs on the clusters and at Globus, the endpoints")
        pull.reloads(reload, self.reload)
        self.summary = ui.label("").classes("text-grey-7").props('data-testid="transfers-summary"')
        ui.space()
        self.countdown = ui.button("", icon=theme.icon("reload"), on_click=busy_click(self.toggle_auto_refresh)).props("flat dense no-caps").classes("slurp-countdown") \
          .tooltip("the next automatic refresh of this view (a click: automatic refreshing off, or on again)")
        help_button("TransfersScreen")
      with ui.row().classes("items-center gap-2 w-full slurp-bar") as self.actions: # (what acts on the row chosen)
        self.open_button = ui.button("Open", on_click=lambda: self.open(self.chosen)).props("no-caps dense flat") \
          .tooltip("its details, in a subtab (also: a click on its name)")
        self.pause_button = ui.button("Pause", icon=theme.icon("suspended"), on_click=busy_click(self.pause), color="warning").props("no-caps dense flat") \
          .tooltip("stop the run; Continue goes on")
        self.continue_button = ui.button("Continue", icon=theme.icon("running"), on_click=busy_click(self.resume)).props("no-caps dense flat") \
          .tooltip("a new run: it goes on where it stopped")
        self.run_button = ui.button("Run now", icon=theme.icon("reload"), on_click=busy_click(self.run_now)).props("no-caps dense flat").tooltip("a run now")
        self.edit_button = ui.button("Edit…", icon=theme.icon("edit"), on_click=busy_click(self.edit)).props("no-caps dense flat").tooltip("its settings, in the wizard")
        self.delete_button = ui.button("Delete", icon=theme.icon("cancel_job"), on_click=busy_click(self.delete), color="negative").props("no-caps dense flat") \
          .tooltip("its settings and history (not the files)")
      self.table = ui.table(columns=[], rows=[], row_key="id", pagination={"rowsPerPage": 0}) \
        .classes("w-full slurp-rows").props('flat dense virtual-scroll hide-bottom table-style="max-height: calc(100dvh - 280px)"')
      theme.row_height(self.table, 105)
      self.note = ui.element("div").classes("q-px-sm").props('data-testid="transfers-note"') # (two lines of text)
      self.timer = ui.timer(1.0, self.tick, active=False) # (only while the list is the one shown: active())
    for key in ("from", "to", "state"):
      self.table.add_slot(f"body-cell-{key}", PARTS_CELL)
    self.table.add_slot("body-cell-name", NAME_CELL)
    self.table.add_slot("body-cell-progress", PROGRESS_CELL)
    self.table.add_slot("header-cell", HEADER_CELL)
    self.table.on("sort", lambda e: self.sort_by(e.args))
    self.table.on("open", lambda e: self.open(e.args))
    self.row = ChosenRow(self.table, self.refresh) # (the row chosen: a click on it, its mark; web/chosenrow.py)
    panel.subscribe(lambda ids: self.refresh() if self.timer.active else None) # (not shown: drawn when it is, active())
    self.refresh()

  def active(self, on):
    """The list is the one shown (or no longer): its countdown runs only then; shown: as it is now"""
    if on and not self.timer.active:
      self.refresh()
      self.tick()
    self.timer.active = bool(on)

  # ---- the rows
  def transfers(self):
    """The transfers of the snapshot (copies), as they were made"""
    snapshot = self.panel.snapshot()
    return [snapshot["transfers"][tid]["t"] for tid in snapshot["order"]]

  def current(self):
    """The transfer of the row chosen (None: no rows)"""
    entry = self.panel.entry(self.chosen) if self.chosen is not None else None
    return entry["t"] if entry is not None else None

  def checking(self, t):
    """Is a check of it under way (any view's: Check again, Run now's check first)"""
    return bool((self.panel.entry(t.id) or {}).get("checking"))

  def verifying(self, t):
    """Is a Verify of it under way (any view's)"""
    return bool((self.panel.entry(t.id) or {}).get("verifying"))

  def refresh(self):
    """The list drawn again from the snapshot (it is a new one, or this browser's sort or choice changed)"""
    if self.box.is_deleted:
      return
    snapshot = self.panel.snapshot()
    transfers = self.transfers()
    rows = browser_rows(TL.list_rows(transfers, lambda t: snapshot["transfers"][t.id]["ends"], self.sort))
    columns = [{"name": key, "label": TL.header_label(key, label, *self.sort), "field": key, "align": "left"} for key, label in TL.COLUMNS]
    columns = theme.row_classes(columns, "name", "state", lines=("from", "to"), labels=("from", "to"))
    if columns != self.shown_columns: # (sent to the browser only when they changed)
      self.table.columns = self.shown_columns = columns
    if rows != self.shown_rows:
      self.table.rows = self.shown_rows = rows
    self.row.follow(rows) # (at the start: the first; the one chosen is gone: the row where it was)
    self.summary.text = TL.summary(transfers, HINTS["summary"])
    self.show_chosen()

  def show_chosen(self):
    """The note of the transfer chosen, and which of the actions it can take now"""
    from .job_actions import show_parts
    t = self.current()
    note = TL.note_parts(t)
    if note != getattr(self, "shown_note", None):
      self.shown_note = note
      show_parts(self.note, note)
    for button, on in ((self.open_button, t is not None), (self.pause_button, t is not None and TL.can_pause(t)),
                       (self.continue_button, t is not None and TL.can_continue(t)), (self.run_button, t is not None and TL.can_run_now(t, self.verifying(t))),
                       (self.edit_button, t is not None), (self.delete_button, t is not None)):
      if button.enabled != on:
        button.set_enabled(on)

  def tick(self):
    """Each second while the list is shown: the countdown to the next automatic reload, and the reload when it is due
    (shared: one that another view made within the time counts)"""
    if self.box.is_deleted or not self.panel.shows("list") or away(self.client):
      return
    on, every, now = joblist.auto_refresh(), joblist.refresh_seconds(), time.time()
    last = max(self.panel.snapshot()["reloaded"], self.shown_at)
    if on and last + every - now <= 0 and not self.reloading:
      from nicegui import background_tasks
      self.reloading = True
      async def due():
        try:
          await self.core.transfers_refresh_due()
          self.shown_at = time.time() # (reloaded now, or by another view meanwhile: counted from here)
        finally:
          self.reloading = False
      background_tasks.create(due(), name="transfers reload")
    theme.show_countdown(self.countdown, on, every, last, now, None)

  # ---- this browser's view of it
  def sort_by(self, key):
    self.sort = TL.next_sort(key, self.sort)
    self.refresh()

  @property
  def chosen(self):
    """The id of the transfer chosen (None: no rows)"""
    return self.row.id

  @chosen.setter
  def chosen(self, tid):
    self.row.id = tid

  def choose(self, tid):
    """That row is the one chosen (a click on it: web/chosenrow.py)"""
    self.row.choose(tid)

  def open(self, tid):
    """Its name (or Open): its subtab"""
    if tid is not None:
      self.choose(tid)
      self.panel.open_transfer(tid)

  # ---- the transfers (shared)
  async def reload(self):
    await self.core.transfers_reload()
    self.shown_at = time.time()
    self.tick()

  async def toggle_auto_refresh(self):
    on = not joblist.auto_refresh()
    await self.core.set_auto_refresh(on)
    toast(f"automatic refreshing {'on: every ' + str(joblist.refresh_seconds()) + ' s' if on else 'off (reload this view by hand)'}", timeout=4000)
    self.tick()

  async def new_transfer(self):
    """New transfer: the wizard; added: its subtab"""
    from .job_actions import tell
    from .transferwizard import open_wizard
    if not self.core.tabs():
      tell(TL.no_tabs(HINTS["tabs"]), "warning")
      return
    tid = await open_wizard(self.panel.view)
    if tid is not None:
      self.chosen = tid
      self.panel.open_transfer(tid)

  # ---- what acts on the transfer chosen (the terminal's questions and messages)
  async def pause(self):
    from .scriptview import confirm
    t = self.current()
    if t is None or not TL.can_pause(t):
      return
    client = (self.panel.entry(t.id) or {}).get("client") or {}
    question = TL.pause_question(t, client.get("name", ""))
    if question is None or await confirm(*question, color="warning"):
      await self.core.transfer_pause(t.id, self.panel.tell)

  async def resume(self):
    t = self.current()
    if t is not None and TL.can_continue(t):
      await self.core.transfer_resume(t.id, self.panel.tell)

  async def run_now(self):
    """Run now; a direct route with your login: is it open? Not: the login terminal first (not known, e.g. its tab is
    not connected: the run waits)"""
    from .job_actions import tell
    t = self.current()
    if t is None or not TL.can_run_now(t):
      return
    why = TL.run_refusal(t, self.verifying(t)) # (before your login is opened for it)
    if why:
      tell(why, "warning", t.name)
      return
    if TL.needs_login(t):
      state = await self.core.transfer_login_state(t.id)
      if state[0] is False:
        from .transfer_login import log_in
        if not await log_in(self.panel.view, t.id):
          return
    await self.core.transfer_run(t.id, self.panel.tell)

  async def edit(self):
    """Edit…: the wizard on it; saved: its subtab"""
    from .job_actions import tell
    from .transferwizard import open_wizard
    t = self.current()
    if t is None:
      return
    why = TL.edit_refusal(t, self.checking(t), self.verifying(t))
    if why:
      tell(why, "warning", t.name)
      return
    tid = await open_wizard(self.panel.view, editing=t.id)
    if tid is not None: # (saved: opened, as the terminal does)
      self.chosen = tid
      self.panel.open_transfer(tid)

  async def delete(self):
    from .job_actions import tell
    from .scriptview import confirm
    t = self.current()
    if t is None:
      return
    why = TL.delete_refusal(t, self.checking(t), self.verifying(t))
    if why:
      tell(why, "warning", t.name)
      return
    if await confirm(*TL.delete_question(t)):
      await self.core.transfer_delete(t.id, self.panel.tell)
