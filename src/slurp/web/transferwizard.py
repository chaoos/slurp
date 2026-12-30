"""The transfer wizard in a browser (the TUI's TransferWizard; slurp/transferwizard.py says what its steps offer, ask
and refuse): New transfer, and Edit… of one. A large dialog of the page: five steps as buttons over their panels
(1 Source, 2 Destination, 3 Options, 4 Route, 5 Summary: a step can be gone to when the steps before it are complete;
editing: every step), Cancel, ← Back, Next → (waits until its step is complete: its tooltip says what is missing),
Add (new) or Save (editing, on every step). It closes only by its buttons or Esc.

What it shows of the endpoints follows the app live (the snapshot's "endpoints": panel.need_endpoints while it is
open, read again from the keyring when it opens). What it asks of an end (its home, its places, what the sources hold,
your accounts, a folder's listing) the app does with THAT END's connection (ui/webcore_transferwizard.py), whatever tab
this browser shows. The check, its probes and Add / Save are the app's commands on a draft (ui/webcore_transfers.py):
the page keeps its own draft; what the check reports comes as it goes (on_page) and is dropped once the dialog is gone;
the check is stopped when the wizard closes. A reload of the page loses the wizard.

A login that needs you ("Log in in its tab"): the tab's shared login in a dialog over the wizard, which stays as it
is. Connect / Log in / Edit… of an endpoint that is no tab, and your login of a direct route (Log in now…), are their
own dialogs (web/endpoint_forms.py, web/transfer_login.py)."""

import itertools
import threading

from . import theme
from .. import transferview as TV, transferwizard as TW
from ..transfer import model as M
from .joblist import STYLE_CLASS
from .help import help_corner
from .busy import busy_click

STYLES = {**STYLE_CLASS, "dim italic": "text-grey-6 text-italic"}
WARNING_BOX = "border: 1px solid var(--s-warn); border-radius: 4px; padding: 4px 8px"
BOX = "border: 1px solid var(--s-line); border-radius: 4px; padding: 4px 8px"
WIZARDS = itertools.count(1) # (who a wizard is to its panel, while it needs the endpoints)
RUNNING = "…" # (the mark of what is being checked, in a choice's label and a step's line: the terminal's spinner frame)

# where the TUI's texts name its keys or what only it does, the web names its own (drafts, for Roman's OK)
LOGIN_IN_TAB_TIP = "its login needs you: it is shown here, over the wizard, which stays as it is" # (the TUI's: its tab is
#                    shown with the login; T brings this back, as it is)
LOGIN_NOTE = "Log in here; Close leaves the login as it is (the wizard stays as it was)." # (the TUI's notification: log in,
#                    then T (Transfer data) brings the wizard back as it was)
SOURCE_PLACEHOLDER = "a path or a pattern (*.h5): Enter adds it; ~ and relative paths are in your home" # (the TUI's own)


class Tipped:
  """A button whose tooltip shows also while it is disabled (a disabled button of Quasar's hears no mouse: the
  tooltip is of a wrapper around it)"""
  def __init__(self, label, on_click, props="no-caps", color="primary"):
    from nicegui import ui
    self.text, self.tip = None, None
    with ui.element("span") as self.wrap:
      self.button = ui.button(label, on_click=on_click, color=color).props(props)

  def tooltip(self, text):
    from nicegui import ui
    text = text or ""
    if text == (self.text or ""):
      return
    self.text = text
    if self.tip is not None:
      self.tip.delete()
      self.tip = None
    if text:
      with self.wrap:
        self.tip = ui.tooltip(text)

  def set(self, enabled=True, tip=None, visible=True):
    self.button.enabled = enabled
    self.wrap.visible = visible
    self.tooltip(tip)


def parts_box(style=""):
  from nicegui import ui
  return ui.element("div").classes("w-full").style(f"white-space: pre-wrap; {style}")

def show(box, parts):
  """Texts with style names in a box (job_actions.show_parts with this module's styles)"""
  from nicegui import ui
  box.clear()
  with box:
    for text, style in parts:
      ui.label(text).classes(STYLES.get(style, "")).style("display: inline; white-space: pre-wrap")


class Wizard:
  """One wizard of a page. editing: the transfer it changes (the snapshot's copy: to read only), None: a new one"""

  def __init__(self, view, panel, snapshot, source_uid=None, editing=None):
    from .cancel import on_page
    self.view, self.panel, self.core, self.client = view, panel, view.core, view.client
    self.editing = editing
    self.on_page = lambda fn: on_page(self.client, fn)
    self.step = 0
    self.plan = dict(editing.plan) if editing else {}
    # editing: the transfer's plan as it was when the wizard's own was made (opened, its last check): another one by
    # Save means that a check of the transfer ended since (another view's Check again, Run now's check)
    self.plan_seen = editing.plan if editing else None
    self.checking = None    # the check under way: {"stop": its stop event (None: not started yet)}
    self.checked_for = None # what the plan was made for: source, paths, destination
    self.offline = []       # editing: the names of the ends not connected, so not checked again
    self.tested = set()     # defined endpoints tested in the wizard: once
    self.extras = {}        # id -> endpoint data of an end the app's endpoints do not have (a closed tab, a deleted one)
    self.endpoints = {}     # id -> endpoint data, as offered now
    self.facts = {}         # id -> what the end's tab knows (core.wizard_end): its home, its site, …
    self.states = {}        # id -> the state its facts were asked in
    self.sizes = {}         # (endpoint id, path) -> a count | None (not there) | "counting" | "failed"
    self.node_checks = {}   # (route, partition, account) -> ("running" | True | False | None, words)
    self.job_tests = {}     # (route, partition, time, account) -> ("running" | True | False, words)
    self.place_timer = None # the job's fields typed: its tests a moment later
    self.filling = False    # the controls are set from code: their handlers wait
    self.saving = False
    self.closed = False
    self.abort = threading.Event() # set when it ends: what the app asks the tabs for it (a count, the places, the accounts) stops
    self.ends_seen = None   # the ends as they were when their tabs were last asked (ends_mark)
    self.take(snapshot)
    if editing:
      from ..transfer import endpoints as E
      self.src_id, self.dst_id = E.ref_id(editing.source), E.ref_id(editing.dest)
      self.paths, self.dest_path = list(editing.source.get("paths", [])), editing.dest.get("path", "")
      self.tid = editing.id
    else:
      first = next((e["id"] for e in self.endpoints.values() if source_uid is not None and e["uid"] == source_uid and e["is_tab"]), "local")
      self.src_id = first if first in self.endpoints else next(iter(self.endpoints), None)
      self.dst_id = next((eid for eid in self.endpoints if eid != self.src_id), self.src_id)
      self.paths, self.dest_path = [], ""
      self.tid = M.new_id() # (one id for the draft: its probe folder on the cluster, and Add twice adds one)
    self.build()
    from .hub import when_gone
    self.end = panel.subscribe(self.snapshot_changed)
    self.forget = when_gone(self.client, self.ended) # (its page gone: it ends with it)

  # ---- the endpoints, live
  def take(self, snapshot):
    """The endpoints the app offers now: this machine, the tabs, Globus, S3, SMB, WebDAV; and the ends chosen that are
    not among them"""
    self.offered = {e["id"]: e for e in snapshot.get("endpoints") or () if e["is_tab"] or e["kind"] in TW.DEFINED_KINDS}
    self.endpoints = {**self.offered, **{eid: e for eid, e in self.extras.items() if eid not in self.offered}}

  def endpoint(self, eid):
    return self.endpoints.get(eid)

  def side(self, side):
    return self.endpoint(self.src_id if side == "src" else self.dst_id)

  def side_name(self, side):
    e = self.side(side)
    return e["name"] if e is not None else "?"

  def ref_of_side(self, side):
    """How the edited transfer names the end chosen (None: not its own)"""
    from ..transfer import endpoints as E
    if self.editing is None:
      return None
    ref = self.editing.source if side == "src" else self.editing.dest
    return ref if E.ref_id(ref) == (self.src_id if side == "src" else self.dst_id) else None

  async def resolve_missing(self):
    """An end chosen that the app's endpoints do not have (its tab closed, an endpoint deleted): as the app says it"""
    self.extras = {eid: e for eid, e in self.extras.items() if eid in (self.src_id, self.dst_id)} # (no longer chosen: no longer offered)
    for side in ("src", "dst"):
      eid = self.src_id if side == "src" else self.dst_id
      if eid is None or eid in self.offered:
        continue
      known = self.extras.get(eid) or {}
      found = await self.core.wizard_resolve(self.ref_of_side(side) or {"endpoint": eid, "tab": {"destination": eid[4:], "name": known.get("name")}
                                                                       if eid.startswith("tab:") else None})
      if found is not None:
        self.extras[eid] = found
    self.take(self.panel.snapshot())

  def variant(self):
    """What the two ends make of it: Globus only, Globus possible, rclone and its routes"""
    def of(eid):
      e = self.endpoint(eid) or {}
      return eid or "", e.get("kind", ""), bool((e.get("link") or {}).get("collection"))
    return TW.variant(of(self.src_id), of(self.dst_id))

  def ready(self, side):
    """Its tab is there and connected (this machine: always)"""
    e = self.side(side)
    return e is not None and e["is_tab"] and e["state"] == "connected"

  def side_ready(self, side):
    e = self.side(side)
    if e is None:
      return TW.side_ready(None, "", "", "")
    only = e["is_tab"] and self.variant()["globus_only"]
    return TW.side_ready(e["name"], e["kind"], e["state"], e["words"], only, bool((e.get("link") or {}).get("collection")),
                         e["state"] != "tab not open", self.ready(side))

  def unchanged(self, side):
    return TW.unchanged(self.editing, side, self.src_id if side == "src" else self.dst_id, self.paths, self.dest_path)

  def side_ok(self, side):
    """(ok, why) of an end; editing, an end as it was is fine though not connected"""
    ok, why = self.side_ready(side)
    return (True, "") if not ok and self.unchanged(side) else (ok, why)

  def end_values(self, side):
    e = self.side(side)
    if e is None:
      return TW.end("?", "")
    there = e["is_tab"] and e["state"] != "tab not open"
    return TW.end(e["name"], e["kind"], e["name"] if there else None, e["kind"] == "tab")

  async def facts_of(self, eid):
    """What the end's tab knows (asked again when its state changed: its home is known once it is connected)"""
    e = self.endpoint(eid)
    state = e["state"] if e is not None else None
    if eid not in self.facts or self.states.get(eid) != state:
      self.states[eid] = state
      self.facts[eid] = await self.core.wizard_end(eid)
    return self.facts[eid]

  def known(self, eid):
    return self.facts.get(eid) or {"home": "", "tab": None, "partition": "", "site": {}, "accounts": None, "places": None}

  def snapshot_changed(self, ids=None):
    """A new snapshot of the app's: the endpoints as they are now (a tab opened, closed, connected; an endpoint tested)"""
    snapshot = self.panel.snapshot()
    if self.closed or self.dialog.is_deleted or ids is not None or snapshot.get("endpoints") is None: # (None: not said yet)
      return
    self.take(snapshot)
    self.later(self.follow())

  async def follow(self):
    """What follows from the endpoints as they are now"""
    await self.resolve_missing()
    for eid in (self.src_id, self.dst_id):
      if eid is not None:
        await self.facts_of(eid)
    if self.gone():
      return
    self.fill_selects()
    self.refresh_states()
    mark = self.ends_mark()
    if mark != self.ends_seen: # (an end connected, closed, linked meanwhile: what its tab is asked, where it runs)
      self.ends_seen = mark
      self.count_sources()
      self.show_sources()
      self.refresh_dest()
      if self.route.value is not None:
        self.route_changed()

  def ends_mark(self):
    """What of the two ends decides what the wizard asks and offers (not what changes each second: a round trip)"""
    return tuple((e["id"], e["state"], e["name"], bool((e.get("link") or {}).get("collection"))) if e is not None else None
                 for e in (self.side("src"), self.side("dst")))

  def later(self, coro):
    from nicegui import background_tasks
    background_tasks.create(coro, name="transfer wizard", context=self.client)

  def gone(self):
    return self.closed or self.dialog.is_deleted or self.client.is_deleted

  # ---- the window
  def build(self):
    from nicegui import ui
    from .job_actions import asking
    editing = self.editing is not None
    with asking() as self.dialog, ui.card().classes("w-full no-wrap").style("max-width: min(1200px, 96vw); height: 92dvh"):
      help_corner("TransferWizard")
      ui.label("Edit the transfer" if editing else "Transfer data").classes("text-weight-bold")
      with ui.row().classes("items-center gap-1"):
        self.goto = [Tipped(f"{i + 1} {name}", lambda i=i: self.go_to(i), "no-caps dense unelevated") for i, name in enumerate(TW.STEPS)]
      with ui.column().classes("w-full gap-2 slurp-dialog-body slurp-dialog-fill").style("flex: 1 1 0; overflow-y: auto; min-height: 0"):
        self.panels = []
        for make in (self.build_source, self.build_dest, self.build_options, self.build_route, self.build_summary):
          with ui.column().classes("w-full gap-2") as box:
            make()
          self.panels.append(box)
      # (a phone: why one cannot go on, which the button's tooltip says: a finger sees that only while it is held there)
      self.why = ui.label("").classes("w-full text-right text-grey-7 slurp-narrow").props('data-testid="wizard-why"')
      with ui.row().classes("w-full justify-end items-center gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
        ui.space() # (Cancel at the left, the actions at the right)
        self.back = ui.button("← Back", on_click=self.back_pressed).props("flat no-caps")
        self.next = Tipped("Next →", self.next_pressed)
        self.add = Tipped("Add", self.add_pressed, color="positive")
        self.save = Tipped("Save", self.save_pressed)
    if editing:
      self.prefill(self.editing)

  def side_row(self, side, label):
    """An end: its endpoint to choose, Connect (or Log in, Edit…), Log in in its tab; under it its state"""
    from nicegui import ui
    with ui.row().classes("items-center w-full gap-2"):
      ui.label(label)
      select = ui.select({}, on_change=lambda e: self.end_chosen(side, e.value)).props("dense options-dense").style("min-width: min(22rem, 100%)")
      connect = ui.button("Connect", icon=theme.icon("connect"), on_click=lambda: self.connect_side(side)).props("no-caps dense flat").tooltip("log in to it")
      login = ui.button("Log in in its tab", on_click=lambda: self.login_in_tab(side)).props("no-caps dense flat").tooltip(LOGIN_IN_TAB_TIP)
    state = parts_box()
    return {"select": select, "connect": connect, "login": login, "state": state}

  def build_source(self):
    from nicegui import ui
    ui.label(TW.SOURCE_NOTE).classes("text-grey-7")
    self.src_row = self.side_row("src", "From")
    self.src_paths = ui.column().classes("w-full gap-0").style(f"{BOX}; max-height: 16rem; overflow-y: auto")
    with ui.row().classes("items-center w-full no-wrap gap-2 slurp-wrap"):
      self.src_path = ui.input(placeholder=SOURCE_PLACEHOLDER).props("dense").classes("col-grow slurp-full")
      self.src_path.on("keydown.enter", self.src_typed)
      self.src_browse = ui.button("Browse…", on_click=busy_click(self.src_browse_pressed)).props("no-caps dense flat")
      self.src_remove = ui.button("Remove the last", on_click=self.src_remove_pressed).props("no-caps dense flat")

  def build_dest(self):
    from nicegui import ui
    ui.label(TW.DEST_NOTE).classes("text-grey-7")
    self.dst_row = self.side_row("dst", "To")
    with ui.row().classes("items-center w-full no-wrap gap-2 slurp-wrap"):
      self.dst_path = ui.input(value=self.dest_path, placeholder="the destination folder", on_change=self.dst_typed).props("dense").classes("col-grow slurp-full slurp-path")
      self.dst_browse = ui.button("Browse…", on_click=busy_click(self.dst_browse_pressed)).props("no-caps dense flat")
    self.dst_places = ui.row().classes("items-center gap-1")
    self.dst_preview = ui.label("").classes("text-grey-7").style("white-space: pre-wrap")

  def build_options(self):
    from nicegui import ui
    ui.label(TW.OPTIONS_NOTE).classes("text-grey-7")
    self.checksum = ui.checkbox(TW.CHECKSUM_LABEL, on_change=self.checksum_toggled)
    self.checksum_note = ui.label("").classes(STYLES["yellow"])
    self.verify = ui.checkbox(TW.VERIFY_LABEL, value=True)
    with ui.row().classes("items-center gap-2") as self.compress_row:
      self.compress = ui.checkbox(TW.COMPRESS_LABEL)
      ui.label(TW.COMPRESS_NOTE).classes("text-grey-7")
    with ui.row().classes("items-center gap-2") as self.transfers_row:
      ui.label("files at a time")
      self.transfers = ui.input(placeholder="4", on_change=lambda: self.update_next()).props("dense").style("width: 6rem")
      ui.label("(rclone: more for many small files)")
    with ui.row().classes("items-center gap-2") as self.bwlimit_row:
      ui.label("limit the speed to")
      self.bwlimit = ui.input(placeholder="MB/s (none)", on_change=lambda: self.update_next()).props("dense").style("width: 9rem")
      ui.label("MB/s (empty: no limit)")
    self.options_flow = ui.label("").classes("text-grey-7")

  def build_route(self):
    from nicegui import ui
    from .flow import flow_picture
    ui.label(TW.ROUTE_NOTE).classes("text-grey-7")
    with ui.row().classes("items-start w-full no-wrap gap-2"):
      self.check_spinner = ui.spinner(size="sm")
      self.check_steps = parts_box()
    ui.label("Route").classes("text-weight-bold")
    self.route = ui.radio({}, on_change=self.route_set).props("dense").style("white-space: pre-wrap") # (two blanks part a label's words)
    with ui.column().classes("w-full gap-1").style(BOX) as self.login_box: # (a direct route: how the cluster that runs rsync logs in to the other)
      ui.label("How it logs in").classes("text-weight-bold")
      self.login = ui.radio({login: label for login, label in M.LOGINS.items()}, on_change=self.login_set).props("dense")
      with ui.row().classes("items-center gap-2") as self.login_row:
        ui.button("Log in now…", on_click=busy_click(self.login_now)).props("no-caps dense").tooltip(TW.LOGIN_NOW_TIP)
        self.login_state = ui.label("")
      self.key_warning = ui.label("").classes(STYLES["yellow"]).style(WARNING_BOX)
    self.globus = parts_box()
    self.flow = flow_picture()
    self.route_note = ui.label("").classes("text-grey-7")
    ui.label("Runs").classes("text-weight-bold")
    self.runs_on = ui.radio({}, on_change=self.runs_set).props("dense")
    with ui.column().classes("w-full gap-1").style(BOX) as self.job_box:
      ui.label("The transfer job").classes("text-grey-7")
      with ui.row().classes("items-center gap-2"):
        ui.label("partition")
        self.partition = ui.input(on_change=self.job_place_typed).props("dense").style("width: 12rem")
        ui.label("time limit")
        self.time = ui.input(value="24:00:00", on_change=self.job_place_typed).props("dense").style("width: 9rem")
        ui.label("account")
        # (your accounts there, to choose from; where they cannot be looked up: a field to type one)
        self.account_list = ui.select([], label="looking up your accounts …", on_change=self.account_picked).props("dense options-dense") \
          .style("min-width: 16rem")
        self.account = ui.input(placeholder="(default)", on_change=self.job_place_typed).props("dense").style("width: 12rem")
      self.resubmit = ui.checkbox(TW.RESUBMIT_LABEL, value=True)
      with ui.row().classes("items-center gap-2 no-wrap"):
        self.job_test_spinner = ui.spinner(size="xs")
        self.job_test = ui.label("").style("white-space: pre-wrap")
      with ui.row().classes("items-center gap-2 no-wrap"):
        self.node_check_spinner = ui.spinner(size="xs")
        self.node_check = ui.label("").style("white-space: pre-wrap")
    self.secrets = ui.checkbox("Send the secrets of the endpoint to the cluster for each run", on_change=lambda: self.update_next())
    self.secrets_warning = ui.label("").classes(STYLES["yellow"])
    self.recheck = ui.button("Check again", icon=theme.icon("reload"), on_click=lambda: self.start_check(force=True)).props("no-caps dense flat")
    self.account_list.visible = False
    for element in (self.login_box, self.job_box, self.secrets, self.secrets_warning, self.job_test_spinner, self.node_check_spinner):
      element.visible = False

  def build_summary(self):
    from nicegui import ui
    from .flow import flow_picture
    with ui.row().classes("items-center w-full no-wrap gap-2"):
      ui.label("Name")
      self.name = ui.input().props("dense").classes("col-grow")
    self.summary_flow = flow_picture()
    self.summary = ui.grid(columns="auto 1fr").classes("w-full gap-x-4 gap-y-0")
    self.summary_tail = parts_box()

  def prefill(self, t):
    o = t.options
    self.filling = True
    try:
      self.name.value = t.name
      self.secrets.value = any(t.secrets_to.values()) if t.secrets_to else False
      self.checksum.value, self.verify.value = bool(o.get("checksum")), not o.get("no_verify")
      self.transfers.value, self.compress.value = str(o.get("transfers") or ""), bool(o.get("compress"))
      self.bwlimit.value = str(o.get("bwlimit") or "")
      self.partition.value, self.time.value = o.get("partition", ""), o.get("time", "24:00:00")
      self.account.value, self.resubmit.value = o.get("account", ""), o.get("resubmit", True)
    finally:
      self.filling = False

  async def answer(self):
    """Shown until it is added, saved or cancelled -> the transfer's id, or None"""
    from .job_actions import answer_of
    await self.resolve_missing()
    for eid in (self.src_id, self.dst_id):
      if eid is not None:
        await self.facts_of(eid)
    self.fill_selects()
    if self.editing is not None and self.plan.get("done"): # (its check is for its sources and destination: the steps after it can be gone to)
      self.checked_for = TW.check_key(self.src_id, self.paths, self.dst_id, self.dest_path)
      self.refresh_routes()
    self.show_step()
    self.refresh_sources()
    self.refresh_dest()
    try:
      return await answer_of(self.dialog)
    finally:
      self.ended()

  def ended(self):
    """It closed (a button, Esc, its page gone): its check stops and what the app asks the tabs for it (the count of
    its sources: minutes, on a big folder), it hears no more of the app"""
    if self.closed:
      return
    self.closed = True
    self.end()
    self.forget() # (the page no longer keeps it)
    self.abort.set()
    if self.place_timer is not None:
      self.place_timer.cancel()
    if self.checking is not None and self.checking["stop"] is not None:
      self.checking["stop"].set()

  # ---- the steps
  def show_step(self):
    for i, box in enumerate(self.panels):
      box.visible = i == self.step
    if self.step == 2:
      self.show_options()
    if self.step == 3:
      self.start_check()
      self.refresh_routes()
    if self.step == 4:
      self.fill_summary()
    self.update_next()

  def step_ok(self, step=None):
    step = self.step if step is None else step
    if step == 0:
      return TW.source_ok(self.side_ok("src"), self.paths)
    if step == 1:
      return TW.dest_ok(self.side_ok("dst"), self.dest_path)
    if step == 2:
      return TW.options_ok(self.transfers.value or "", self.bwlimit.value or "")
    if step == 3:
      # (a transfer runs only on Run now, which checks first: a route that did not pass will do)
      return self.how_ok() if self.route.value else (False, TW.NO_ROUTE)
    return True, ""

  def oks(self):
    return [self.step_ok(i) for i in range(len(TW.STEPS) - 1)]

  def incomplete(self):
    return TW.incomplete(self.oks())

  def update_next(self):
    if self.gone():
      return
    oks, editing, last = self.oks(), self.editing is not None, len(TW.STEPS) - 1
    for i, button in enumerate(self.goto):
      can = TW.reachable(i, self.step, editing, oks)
      button.button.props(remove="outline") if i == self.step else button.button.props("outline")
      button.set(can, TW.step_tip(i, self.step, can, oks))
    ok, why = (True, "") if self.step == last else oks[self.step]
    missing = TW.incomplete(oks)
    self.back.visible = self.step > 0 and not editing
    self.next.set(ok, why, self.step < last and not editing)
    self.add.set(not missing, TW.ADD_TIP, self.step == last and not editing)
    self.save.set(not missing, f"first: {missing}" if missing else TW.SAVE_TIP, editing)
    self.why.text = why if self.step < last and not editing else f"first: {missing}" if missing else ""
    self.why.visible = bool(self.why.text)

  def go_to(self, step):
    if step != self.step and TW.reachable(step, self.step, self.editing is not None, self.oks()):
      self.step = step
      self.show_step()

  def next_pressed(self):
    if self.step_ok()[0] and self.step < len(TW.STEPS) - 1:
      self.step += 1
      self.show_step()

  def back_pressed(self):
    if self.step > 0:
      self.step -= 1
      self.show_step()

  # ---- 1 and 2: the ends
  def fill_selects(self):
    """The endpoints to pick, as they are now (the one chosen stays)"""
    options = {eid: label for label, eid in TW.endpoint_options([(e["id"], e["name"], e["kind"], e["connected"], e["words"]) for e in self.endpoints.values()])}
    self.filling = True
    try:
      for row, eid in ((self.src_row, self.src_id), (self.dst_row, self.dst_id)):
        if row["select"].options != options or row["select"].value != eid:
          row["select"].set_options(options, value=eid if eid in options else None)
    finally:
      self.filling = False

  async def end_chosen(self, side, eid):
    if self.filling or eid is None or eid == (self.src_id if side == "src" else self.dst_id):
      return
    if side == "src":
      self.src_id, self.paths = eid, []
    else:
      self.dst_id = eid
    await self.resolve_missing()
    await self.facts_of(eid)
    if self.gone():
      return
    self.fill_selects()
    self.ends_seen = self.ends_mark()
    if side == "src":
      self.refresh_sources()
    self.refresh_dest()
    if side == "dst" and self.dst_path.value: # (what was typed, as this end reads it)
      await self.dst_typed()

  def refresh_states(self):
    """The state of each endpoint chosen, as the app has it now, and the buttons that fit it"""
    from .job_actions import sym
    only = self.variant()["globus_only"]
    for side, row in (("src", self.src_row), ("dst", self.dst_row)):
      e = self.side(side)
      if e is None:
        row["said"] = []
        show(row["state"], [])
        row["connect"].visible = row["login"].visible = False
        continue
      state, defined = e["state"], e["kind"] in TW.DEFINED_KINDS
      if defined and state == "not connected" and e["id"] not in self.tested: # (tested at once, once)
        self.tested.add(e["id"])
        self.later(self.core.wizard_test(e["id"]))
      words = "slurp's machine" if e["kind"] == "local" else e["words"] # (as the terminal's wizard says it; the endpoints' list: "always")
      parts = TW.side_state_parts(e["kind"], state, words, e["is_tab"], e["is_tab"] and only, bool((e.get("link") or {}).get("collection")))
      label = TW.connect_label(e["kind"], state, state != "tab not open")
      row["connect"].visible = label is not None
      if label is not None and row["connect"].text != sym("connect", label):
        row["connect"].text = sym("connect", label)
      row["login"].visible = state == "needs you"
      # (its paths change only while it is there: typed paths need its home, Browse… its listing)
      offline = not self.side_ready(side)[0]
      for control in ((self.src_path, self.src_browse, self.src_remove) if side == "src" else (self.dst_path, self.dst_browse)):
        control.enabled = not offline
      if offline and self.editing is not None:
        parts.append(("\n" + TW.offline_note(side), "dim"))
      if row.get("said") != parts: # (drawn only when it changed: the app says the endpoints anew with each round trip measured)
        row["said"] = parts
        show(row["state"], parts)
    self.update_next()

  async def connect_side(self, side):
    """Connect: a tab's login (one that needs input: Log in in its tab); an endpoint that is no tab: its form while it
    is not set up, else its login or its test"""
    e = self.side(side)
    if e is None:
      return
    if e["kind"] in TW.DEFINED_KINDS:
      from .endpoint_forms import connect_endpoint, edit_endpoint
      self.tested.add(e["id"])
      if TW.connect_label(e["kind"], e["state"]) == "Edit…":
        await edit_endpoint(self.view, e["id"], e["kind"])
      else:
        await connect_endpoint(self.view, e["id"])
    elif e["uid"] is not None:
      await self.core.connect(e["uid"])

  async def login_in_tab(self, side):
    """Its login needs the user: the tab's shared login, in a dialog over the wizard (which stays as it is)"""
    from nicegui import ui
    from .login import LoginView
    e = self.side(side)
    if e is None or e["uid"] is None:
      return
    with ui.dialog().props("no-backdrop-dismiss no-esc-dismiss") as dialog, ui.card().style("max-width: 96vw"): # (Esc is the login's, as every key)
      help_corner("TransferLoginScreen")
      ui.label(f"Log in to {e['name']}").classes("text-weight-bold")
      ui.label(LOGIN_NOTE).classes("text-grey-7")
      login = LoginView(self.core, self.view.hub, self.client, e["uid"])
      with ui.row().classes("w-full justify-end slurp-dialog-buttons"):
        ui.button("Close", on_click=dialog.close).props("no-caps")
    def changed():
      if login.session is None and not dialog.is_deleted: # (it logged in, or its login was given up: nothing left to show)
        dialog.close()
    dialog.open()
    there = await login.attach()
    login.on_change = changed
    if not there:
      dialog.close()
    else:
      await dialog
    await login.end() # (a later login of the tab is not drawn into it)
    if not dialog.is_deleted:
      dialog.delete()

  # ---- 1: the sources
  def refresh_sources(self):
    self.count_sources()
    self.show_sources()
    self.refresh_states()
    self.refresh_preview()

  def count_sources(self):
    """What the sources hold (size, files, folders), counted on their tab by the app (each path once)"""
    eid = self.src_id
    if not self.ready("src"):
      return
    wanted = [p for p in self.paths if (eid, p) not in self.sizes]
    if not wanted:
      return
    for p in wanted:
      self.sizes[(eid, p)] = "counting"
    expanded, flat = TW.count_paths(wanted) # (a source with braces: all its paths, counted together)
    async def count():
      found = await self.core.wizard_count(eid, flat, abort=self.abort)
      for p, counted in TW.merge_counts(wanted, expanded, found).items():
        self.sizes[(eid, p)] = counted
      if not self.gone():
        self.show_sources()
    self.later(count())

  def show_sources(self):
    """The sources with what each holds, and in all"""
    from nicegui import ui
    self.src_paths.clear()
    with self.src_paths:
      if not self.paths:
        ui.label(TW.NO_SOURCES.strip()).classes(STYLES["dim"])
        return
      counted, variant = self.ready("src"), self.variant()
      rows, total = TW.source_rows(self.paths, {p: self.sizes.get((self.src_id, p)) for p in self.paths}, counted,
                                   variant["globus_only"], variant["rclone_pair"])
      with ui.grid(columns="auto 1fr").classes("w-full gap-x-4 gap-y-0"):
        for row in rows:
          ui.label(row["path"]).style("word-break: break-all")
          with ui.row().classes("items-center gap-1 no-wrap"):
            if row["counting"]:
              ui.spinner(size="xs")
            ui.label(row["text"]).classes(STYLES.get(row["style"], ""))
        if total is not None:
          ui.label("in all").classes("text-weight-bold")
          ui.label(total[0]).classes(STYLES.get(total[1], ""))

  async def src_typed(self):
    from .job_actions import tell
    e, value = self.side("src"), self.src_path.value or ""
    if not value.strip() or e is None:
      return
    path = TW.expand(e["kind"], value, (await self.facts_of(e["id"]))["home"])
    many, note = TW.typed_source(path)
    if many is None: # (its braces make too many paths)
      tell(note, "warning", e["name"], 8)
      return
    if note:
      tell(note, "information", e["name"], 4)
    self.add_paths([path])
    self.src_path.value = ""

  def add_paths(self, paths):
    for p in paths or []:
      if p not in self.paths:
        self.paths.append(p)
    self.refresh_sources()

  def pick_start(self, side):
    """Where Browse… starts: beside the last source, in the destination; an endpoint that is no tab: its own folder"""
    import os
    e = self.side(side)
    if e["kind"] in TW.DEFINED_KINDS:
      start = (self.paths[-1].rsplit("/", 1)[0] if side == "src" and self.paths else self.dest_path if side == "dst" else "")
      settings = (e.get("definition") or {}).get("settings") or {}
      return start or settings.get("path") or ("/~/" if e["kind"] == "globus" else "/")
    return (os.path.dirname(self.paths[-1]) if self.paths else "") if side == "src" else self.dest_path

  async def browse(self, side):
    """Browse…: the path picker on that end -> [paths], None"""
    from .job_actions import tell
    from .pathpick import pick_paths
    e = self.side(side)
    if e is None:
      return None
    if e["kind"] not in TW.DEFINED_KINDS and not self.ready(side):
      what = "the paths" if side == "src" else "the path"
      tell(f"connect {e['name']} first" + (f", or type {what}" if self.variant()["globus_only"] else ""), "warning", e["name"])
      return None
    return await pick_paths(self.view, e, self.pick_start(side), side == "src")

  async def src_browse_pressed(self):
    paths = await self.browse("src")
    if paths and not self.gone():
      self.add_paths(paths)

  def src_remove_pressed(self):
    if self.paths:
      self.paths.pop()
      self.refresh_sources()

  # ---- 2: the destination
  def refresh_dest(self):
    self.refresh_states()
    self.dst_places.clear()
    if self.ready("dst"):
      eid = self.dst_id
      async def places():
        from nicegui import ui
        found = await self.core.wizard_places(eid, abort=self.abort)
        if self.gone() or eid != self.dst_id:
          return
        self.dst_places.clear()
        with self.dst_places:
          for label, path in found:
            ui.button(label, on_click=lambda path=path: self.set_dest(path)).props("no-caps dense flat").tooltip(path)
      self.later(places())
    self.refresh_preview()

  async def dst_typed(self, _e=None):
    e, value = self.side("dst"), self.dst_path.value or ""
    home = (await self.facts_of(e["id"]))["home"] if e is not None and value.strip() else ""
    if self.gone() or value != (self.dst_path.value or ""): # (typed on meanwhile: that one counts)
      return
    self.dest_path = TW.expand(e["kind"], value, home) if value.strip() and e is not None else ""
    self.refresh_preview()
    self.update_next()

  async def dst_browse_pressed(self):
    paths = await self.browse("dst")
    if paths and not self.gone():
      self.set_dest(paths[0])

  def set_dest(self, path):
    self.dst_path.value = path

  def refresh_preview(self):
    self.dst_preview.text = "\n".join(TW.preview_lines(self.paths, self.dest_path, self.side_name("dst") if self.side("dst") is not None else None))

  # ---- 3: the options
  def show_options(self):
    """The options as they suit the ends, and the estimate with them"""
    variant = self.variant()
    shown = TW.options_shown(variant["globus_only"], variant["globus_possible"], variant["rclone_pair"])
    self.verify.visible, self.bwlimit_row.visible = shown["verify"], shown["bwlimit"]
    self.compress_row.visible, self.transfers_row.visible = shown["compress"], shown["transfers"]
    self.show_checksum_note()
    words = self.estimate_words(self.route.value) if self.route.value else ""
    self.options_flow.text = f"⏱ {words}" if words else ""

  def checksum_toggled(self):
    if self.filling:
      return
    self.show_checksum_note()
    self.show_flow()
    if self.step == 2:
      self.show_options()

  def show_checksum_note(self):
    self.checksum_note.text = TW.checksum_note(self.plan, self.route.value, self.checksum.value)
    self.checksum_note.visible = bool(self.checksum_note.text)

  def estimate_words(self, route):
    return TW.estimate_words(self.plan, route, self.checksum.value, self.runs_on.value)

  def options(self):
    return TW.options_of(self.route.value, self.runs_on.value, self.chosen_login(), self.checksum.value, self.compress.value,
                         self.bwlimit.value or "", self.verify.value, self.transfers.value or "", self.partition.value or "",
                         self.time.value or "", self.account.value or "", self.resubmit.value)

  # ---- 4: the check
  def ref(self, side):
    """The end as the transfer names it"""
    e = self.side(side)
    more = {"paths": list(self.paths)} if side == "src" else {"path": self.dest_path}
    # (a tab that is not open: as the edited transfer names it, to open it again)
    tab = self.known(e["id"])["tab"] if e["state"] != "tab not open" else (self.ref_of_side(side) or {}).get("tab")
    return TW.end_ref(e["id"], e["name"], e["kind"], tab, **more)

  def draft(self):
    """A transfer of what the wizard says so far (its id stays)"""
    route = self.route.value
    return TW.draft(self.tid, self.ref("src"), self.ref("dst"), self.editing, route, self.chosen_login() if route else "own")

  def start_check(self, force=False):
    key = TW.check_key(self.src_id, self.paths, self.dst_id, self.dest_path)
    missing = [self.side_name(s) for s in ("src", "dst") if not self.side_ready(s)[0]]
    self.offline = missing if self.editing is not None else []
    if self.checking is not None or (key == self.checked_for and self.plan.get("done") and not force) or self.offline:
      # (editing with an end not connected: not checked again; what the last check found stays, Run now checks first)
      self.show_plan()
      return
    draft = self.draft()
    self.checked_for = key
    self.plan = {"steps": {}, "routes": {}}
    self.checking = run = {"stop": None}
    def report(plan):
      if self.checking is run and not self.gone():
        self.plan = plan
        self.show_plan()
    def done(plan):
      if self.checking is run:
        self.plan, self.checking = plan, None
        self.plan_seen = self.plan_now() # (the wizard's own check: newer than what the transfer has now)
        if not self.gone():
          self.show_plan()
    async def start():
      try:
        run["stop"] = stop = await self.core.transfer_check(draft, self.on_page(report), self.on_page(done))
      except RuntimeError: # (slurp is ending)
        done({"done": True, "error": "slurp is ending", "steps": {}, "routes": {}})
        return
      if self.closed: # (it closed while the check started)
        stop.set()
    self.later(start())
    self.show_plan()

  def show_plan(self):
    checking = self.checking is not None
    self.check_spinner.visible = checking
    show(self.check_steps, TW.check_parts(self.plan, checking, self.offline, RUNNING)) # (the routes: on their choices)
    show(self.globus, TV.globus_parts(self.plan))
    if not self.refresh_routes() and self.route.value is not None:
      self.route_changed() # (the route chosen as the check finds it now: how it logs in, whether your login is open, where it runs)
    if self.step == 3:
      self.show_flow() # (the bandwidth and the estimate, as the check measures them)
    self.update_next()

  def refresh_routes(self):
    """The choices of the route as the check found them: passed (its speed, its estimate), the temporary key could,
    failed (why), not checked yet; the recommended one chosen when the check is done and none is. Every route shown
    can be chosen: Run now checks first"""
    variant = self.variant()
    shown = TW.shown_routes(variant["globus_only"], variant["globus_possible"], variant["rclone_routes"])
    options = {r: TW.route_label(r, self.plan, self.checking is not None, RUNNING)[0] for r in shown}
    chosen = self.route.value if self.route.value in shown else None
    if chosen is None:
      chosen = TW.route_wanted(self.plan, self.editing.route if self.editing else None, shown)
    changed = chosen != self.route.value
    if changed or self.route.options != options:
      self.filling = True
      try:
        self.route.set_options(options, value=chosen)
      finally:
        self.filling = False
    if changed:
      self.route_changed()
    return changed

  # ---- 4: the route (and how it runs)
  def route_set(self):
    if not self.filling:
      self.route_changed()

  def route_changed(self):
    self.fill_runs()
    self.runs_changed()

  def job_side(self, route):
    return TW.job_side(route, self.end_values("src"))

  def job_client(self, route):
    """The end whose cluster runs it (its job, its accounts, its partition): None while its tab is not open"""
    e = self.side(self.job_side(route))
    return e if e is not None and e["is_tab"] and e["state"] != "tab not open" else None

  def fill_runs(self):
    route = self.route.value
    info = self.plan.get("routes", {}).get(route or "", {})
    login = self.fill_login(route, info)
    client, editing = self.job_client(route), self.editing
    partition = self.known(client["id"])["partition"] if client is not None else ""
    runs, current = TW.runs_choices(route, info, login, bool(partition), editing.route if editing else None,
                                    editing.runs_on if editing else None, self.runs_on.value)
    options = {kind: TW.runs_label(kind, route) for kind in runs} if route else {}
    self.filling = True
    try:
      self.runs_on.set_options(options, value=current if route else None)
    finally:
      self.filling = False
    self.route_note.text = TW.route_note(route, login, self.end_values("src"), self.end_values("dst")) if route else ""
    self.show_secrets()

  # ---- how a direct route logs in: by itself, a temporary key, your login now (never your own keys: slurp copies none)
  def chosen_login(self):
    return self.login.value or "own"

  def fill_login(self, route, info):
    """The login choice of a direct route: what the check found (labels with the names), the one chosen kept (else: by
    itself if it can, the key, your login) -> the login chosen ("own" for other routes)"""
    self.login_box.visible = route in TW.DIRECT
    if route not in TW.DIRECT:
      return "own"
    cn, sn = TW.login_names(route, self.end_values("src"), self.end_values("dst"))
    editing = self.editing
    choices = TW.login_choices(route, info, cn, sn, M.login_of(editing) if editing is not None and editing.route == route else None)
    chosen = self.login.value or choices["default"]
    self.filling = True
    try:
      self.login.set_options(choices["labels"], value=chosen)
    finally:
      self.filling = False
    self.show_login(route, chosen)
    return chosen

  def key_scope(self, route):
    from ..transfer import runner as RN
    return RN.key_scope(self.draft(), route)

  def show_login(self, route, login):
    """What the login chosen means (a warning for the key and your login), Log in now and whether it is open"""
    cn, sn = TW.login_names(route, self.end_values("src"), self.end_values("dst"))
    info = self.plan.get("routes", {}).get(route or "", {})
    self.key_warning.visible = login in ("key", "you")
    self.login_row.visible = login == "you"
    self.key_warning.text = TW.login_warning(route, login, info, cn, sn, self.key_scope(route) if login == "key" else None)
    if login == "you":
      text, style = TW.login_open_parts(info)
      self.login_state.text = text
      self.login_state.classes(replace=STYLES.get(style, ""))

  def login_set(self):
    if not self.filling:
      self.route_changed()

  async def login_now(self):
    """Your login, in a terminal on the cluster that runs rsync; then the route is checked again (through it)"""
    from .transfer_login import log_in
    if await log_in(self.view, self.draft()) and not self.gone():
      self.start_check(force=True)

  def runs_set(self):
    if not self.filling:
      self.runs_changed()

  def show_flow(self):
    route = self.route.value
    info = self.plan.get("routes", {}).get(route or "", {})
    self.flow.update(self.flow_of(route, self.runs_on.value) if route else None, rate=info.get("rate"),
                     measuring=self.checking is not None and not info, estimate=self.estimate_words(route))

  def flow_of(self, route, runs_on):
    """The flow of a route between the two ends (transferview.flow), as their tabs are now"""
    def tab(side):
      e = self.side(side)
      return TV.end_data(self.core.end_cluster(e["id"])) if e is not None and e["is_tab"] else None
    kinds = {f"{side}_kind": (self.side(side) or {}).get("kind", "") for side in ("src", "dst")}
    login = {}
    if route in TW.DIRECT:
      chosen = self.chosen_login()
      info = self.plan.get("routes", {}).get(route, {})
      login = {"login": chosen, "scope": self.key_scope(route) if chosen == "key" and info.get("rrsync") else None}
    return TV.flow(route, runs_on, tab("src"), tab("dst"), self.side_name("src"), self.side_name("dst"), **kinds, **login)

  def runs_changed(self):
    self.show_flow()
    self.show_checksum_note()
    job, route = self.runs_on.value == "job", self.route.value
    self.job_box.visible = job
    client = self.job_client(route)
    if job and not self.partition.value and client is not None:
      self.filling = True
      self.partition.value = str(self.known(client["id"])["site"].get("transfer_partition") or "")
      self.filling = False
    if job:
      self.fill_accounts(client)
    self.ensure_node_check()
    self.ensure_job_test()
    self.update_next()

  def fill_accounts(self, client):
    """The Slurm accounts of the cluster that runs the job: a list to choose from (looked up once per tab); none found
    (no sacctmgr, no associations; no cluster to ask): a field to type one"""
    pick, field = self.account_list, self.account
    if client is None: # (never "looking up" for ever)
      pick.visible, field.visible = False, True
      return
    eid = client["id"]
    def show_accounts(accounts):
      found = list(accounts or [])
      if field.value and field.value not in found: # (one set before, not among them: kept, to choose again)
        found.append(field.value)
      pick.visible, field.visible = bool(found), not found
      if not found:
        return
      if not field.value and len(found) == 1: # (one account: that one)
        field.value = found[0]
      self.filling = True
      try:
        pick.props('label="choose one of your accounts"')
        pick.set_options(found, value=field.value or None)
        pick.enable()
      finally:
        self.filling = False
      self.update_next()
    known = self.known(eid)["accounts"]
    if known is not None:
      show_accounts(known)
      return
    pick.visible, field.visible = True, False
    pick.disable()
    async def look_up():
      accounts = await self.core.wizard_accounts(eid, abort=self.abort)
      if accounts is not None and eid in self.facts:
        self.facts[eid]["accounts"] = list(accounts)
      if not self.gone() and self.job_client(self.route.value) is not None and self.job_client(self.route.value)["id"] == eid:
        show_accounts(accounts)
        self.ensure_job_test()
    self.later(look_up())

  def account_picked(self, e):
    if not self.filling:
      self.account.value = e.value or ""

  # (a transfer job: its batch script tested with sbatch --test-only as soon as it is chosen, and when its partition,
  # time limit or account change; its result is shown, Next goes on: Run now checks again)
  def place_refusal(self):
    """Why the job's partition, account or time limit is none Slurm takes ("": they are; no job: "")"""
    if self.runs_on.value != "job":
      return ""
    return TW.place_refusal((self.partition.value or "").strip(), (self.account.value or "").strip(), (self.time.value or "").strip())

  def job_test_key(self):
    return TW.job_test_key(self.route.value, self.runs_on.value, self.partition.value or "", self.time.value or "", self.account.value or "")

  def ensure_job_test(self):
    key = self.job_test_key()
    if key is not None and key not in self.job_tests and not self.place_refusal():
      self.job_tests[key] = ("running", TW.JOB_TESTING)
      t = self.draft()
      t.route, t.runs_on, t.options = key[0], "job", self.options()
      def done(result):
        self.job_tests[key] = result
        if not self.gone():
          self.show_job_test()
          self.update_next()
      self.later(self.core.transfer_test_job(t, key[0], self.on_page(done)))
    self.show_job_test()

  def show_job_test(self):
    key = self.job_test_key()
    state, words = self.job_tests.get(key, (None, "")) if key else (None, "")
    text, style = TW.job_test_parts(state, words)
    self.job_test_spinner.visible = state == "running"
    self.job_test.text = text.strip()
    self.job_test.classes(replace=STYLES.get(style, ""))

  # (a direct route as a transfer job: rsync logs in from a node of the partition, not from the login node the check
  # ran on; some sites accept a key only from some hosts: the login is checked there too)
  def node_check_key(self):
    route = self.route.value
    info = self.plan.get("routes", {}).get(route or "", {})
    return TW.node_check_key(route, self.runs_on.value, info, self.partition.value or "", self.account.value or "")

  def ensure_node_check(self):
    key = self.node_check_key()
    if key is not None and key[1] and key not in self.node_checks and not self.place_refusal():
      route, partition, account = key
      self.node_checks[key] = ("running", TW.node_checking(route, partition))
      def done(result):
        self.node_checks[key] = result
        if not self.gone():
          self.show_node_check()
          self.update_next()
      t = self.draft()
      if route == "rclone-cluster":
        t.route = route
        self.later(self.core.transfer_probe_rclone_node(t, partition, account, self.on_page(done)))
      else:
        self.later(self.core.transfer_probe_node(t, route, partition, account, self.on_page(done)))
    self.show_node_check()

  def show_node_check(self):
    key = self.node_check_key()
    state, words = self.node_checks.get(key, (None, "")) if key else (None, "")
    text, style = TW.node_check_parts(key, state, words)
    self.node_check_spinner.visible = state == "running" and bool(key and key[1])
    self.node_check.text = text.strip()
    self.node_check.classes(replace=STYLES.get(style, ""))

  def job_place_typed(self):
    from nicegui import ui
    if self.filling:
      return
    if self.place_timer is not None:
      self.place_timer.cancel()
    def due():
      if not self.gone():
        self.ensure_node_check()
        self.ensure_job_test()
    with self.job_box:
      self.place_timer = ui.timer(1.0, due, once=True)
    self.update_next()

  def show_secrets(self):
    """rclone on a cluster needs the secrets of the endpoint (keys, a password, a token) there: asked, with what it means"""
    texts = TW.secrets_texts(self.route.value, self.end_values("src"), self.end_values("dst"))
    self.secrets.visible = self.secrets_warning.visible = texts is not None
    if texts is not None:
      self.secrets.text, self.secrets_warning.text = texts

  def how_ok(self):
    route = self.route.value
    info = self.plan.get("routes", {}).get(route, {})
    runs_on = self.runs_on.value
    client = self.job_client(route) if runs_on == "job" else None
    ok, why = TW.how_ok(route, info, self.chosen_login() if route in TW.DIRECT else "own", runs_on, self.secrets.value,
                        self.time.value or "", self.account.value or "", client["name"] if client is not None else None,
                        self.known(client["id"])["accounts"] if client is not None else None)
    # (the job's partition, time limit and account go on the lines of its script: one word each, as Slurm takes them)
    return (ok, why) if not ok or not self.place_refusal() else (False, self.place_refusal())

  # ---- 5: the summary
  def build_transfer(self):
    return TW.build(self.draft(), self.name.value or "", self.route.value, self.runs_on.value, self.options(), self.plan,
                    self.secrets.value) # (agreed: the keys go there for each run)

  def plan_now(self):
    """Editing: the plan the transfer has now (the snapshot's; None: it is gone, or a new transfer)"""
    entry = self.panel.entry(self.editing.id) if self.editing is not None else None
    return entry["t"].plan if entry is not None else None

  def newest_plan(self, t):
    """Save: a check of the transfer that ended after the wizard's plan was made (its Save refused meanwhile: it was
    being checked; another view's Check again) is not written over by the older one: the transfer's own plan, where
    the wizard's sources and destination are the transfer's (else the wizard's is the one for them)"""
    import copy
    entry = self.panel.entry(self.editing.id) if self.editing is not None else None
    if entry is not None and entry["t"].plan != self.plan_seen and TW.same_check(t, entry["t"]):
      t.plan = copy.deepcopy(entry["t"].plan)
    return t

  def fill_summary(self):
    from nicegui import ui
    if not self.name.value:
      self.name.value = self.editing.name if self.editing else M.default_name(self.paths, {"name": self.side_name("src")}, {"name": self.side_name("dst")})
    if not self.route.value: # (editing, a step ahead of its route: nothing to sum up yet)
      self.summary_flow.update(None)
      self.summary.clear()
      show(self.summary_tail, [(TW.NO_ROUTE, "yellow")])
      return
    t = self.build_transfer()
    client = self.job_client(t.route)
    info = self.plan.get("routes", {}).get(t.route, {})
    self.summary_flow.update(self.flow_of(t.route, t.runs_on), rate=info.get("rate"), estimate=self.estimate_words(t.route))
    rows, tail = TW.summary(t, self.plan, self.side_name("src"), self.side_name("dst"), client["name"] if client else "",
                            TW.login_names(t.route, self.end_values("src"), self.end_values("dst"))[0],
                            self.known(client["id"])["site"] if client else {})
    self.summary.clear()
    with self.summary:
      for label, value, style in rows:
        ui.label(label).classes("text-weight-bold")
        ui.label(value).classes(STYLES.get(style, "")).style("word-break: break-word; white-space: pre-wrap")
    show(self.summary_tail, tail)

  async def add_pressed(self):
    """Add: it is added to the transfers (it runs on Run now)"""
    if self.editing is None and not self.incomplete():
      await self.store(None)

  async def save_pressed(self):
    if self.editing is not None and not self.incomplete():
      await self.store(self.editing.id)

  async def store(self, tid):
    """The transfer built into the app's store; refused (a name that is none; Save: it runs by now, it is being
    checked, it was deleted): said, the wizard stays as it is"""
    from .job_actions import tell
    if self.saving:
      return
    t = self.newest_plan(self.build_transfer())
    why = TW.validate(t)
    if why:
      tell(why, "warning", t.name[:60] if isinstance(t.name, str) else None, 10)
      return
    self.saving = True
    try:
      stored, _why = await self.core.transfer_save(t, tid, self.panel.tell)
    except RuntimeError: # (slurp is ending)
      stored = None
    finally:
      self.saving = False
    if stored is not None and not self.dialog.is_deleted:
      self.dialog.submit(stored)


async def open_wizard(view, source_uid=None, editing=None):
  """The wizard, as a dialog of the page: a new transfer (source_uid: the tab its source starts on), or Edit… of the
  transfer with the id editing -> the id of the transfer added or saved (the caller opens its subtab), None: cancelled.
  view: the BrowserView"""
  from .job_actions import tell
  panel = view.transfers()
  who = f"wizard {next(WIZARDS)}"
  try:
    from .busy import opening
    snapshot, closed = await opening(view, panel.need_endpoints(who)) # (the endpoints follow the app; what the keyring has is read again)
    if closed:
      return None
    t = None
    if editing is not None:
      entry = panel.entry(editing)
      if entry is None:
        tell("this transfer was deleted", "warning")
        return None
      t = entry["t"]
    return await Wizard(view, panel, snapshot, source_uid, t).answer()
  finally:
    panel.release_endpoints(who)
