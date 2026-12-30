"""A transfer in a browser (the TUI's TransferScreen; slurp/transferview.py decides what it shows and says), in its
subtab of the Transfers tab, in the terminal's order: its state in big, its name, the cards of its endpoints (each
path a link: it opens in the tab of its cluster; the button its state needs), the picture of how its data flows, in
sync?, what acts on it, its progress and the rate over time, what happens if slurp closes, the errors of its last run,
its runs (the list and one run show here too, with ← Back: web/transfer_runs.py), its check, its log.

What it shows is the app's snapshot (panel.entry(tid): the transfer's copy, and its details while this subtab is the
one shown), heard of by the panel's subscription and drawn each second while it is shown (the times in its texts
move); what acts on the transfer is the app's command, with its id, and what that says comes to this browser
(panel.tell). What acts on a cluster (its job, a path, a login) goes to that cluster's tab of this browser."""

import asyncio
import time

from . import pull, theme
from .. import joblist, transferlist as TL, transferview as TV
from ..diagnostics import plot_note
from .away import away
from .transfers import subtab_of
from .clipboard import on_copy
from .help import help_button
from .busy import busy_click

# where the TUI's texts name its keys, the web names its controls or says nothing (drafts, for Roman's OK): the
# buttons' tooltips are the terminal's without their keys (transferview.tip); over the runs: no Enter
RUNS_HINT = " · a click: the details of a run"
SECTION = "text-subtitle1 text-primary text-weight-bold q-mt-sm" # (a section's title: as the job view's)
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏" # (the terminal's spinner: where its texts have a frame, the page has a spinner that turns)
BORDER = {"green": "var(--s-ok)", "cyan": "var(--s-cyan)", "yellow": "var(--s-warn)", "orange": "var(--s-orange)", "red": "var(--s-err)", "grey": "var(--s-muted)"}
BOX = "border: 1px solid var(--s-line); border-radius: 6px; padding: 2px 10px" # (the terminal's round border)
LINK = "text-primary cursor-pointer"
RATE_COLOR = "#2e7d32" # (the terminal's plot: green)
TEXT = "white-space: pre-wrap; font-family: monospace; margin: 0" # (lines as they came: errors, the check's columns, the log)


def sym(name, text):
  return text # (the icon: the control's)

def rate_options(points):
  """An ECharts chart of the rate over time [(time, bytes per second)]: from zero, in the unit of the largest value,
  per second (the job view's plots: web/job_diagnostics.py)"""
  from .job_diagnostics import unit_of
  scale, unit = unit_of(max((v for _, v in points), default=0))
  return {"animation": False, "grid": {"left": 64, "right": 16, "top": 28, "bottom": 24}, "tooltip": {"trigger": "axis"},
          "xAxis": {"type": "time", "axisLabel": {"hideOverlap": True}}, "yAxis": {"type": "value", "min": 0, "name": f"{unit}/s"},
          "series": [{"type": "line", "step": "end", "showSymbol": False, "color": RATE_COLOR, "areaStyle": {"opacity": 0.15},
                      "data": [[t * 1000, round(v / scale, 2)] for t, v in points]}]}


class TransferView:
  """The transfer with the id tid, in the box of its subtab. panel: the TransfersPanel (web/transfers.py): it gives the
  snapshot's entry of the transfer (panel.entry(tid): its details too, while its subtab is the one shown: None when
  it is made and while another subtab or a cluster tab is shown) and tells of a new one (panel.subscribe: ended in
  ended(), which the panel calls when the subtab closes or the page goes)"""

  def __init__(self, panel, tid, box):
    from nicegui import ui
    from .flow import flow_picture
    from .transfer_runs import RunsView
    self.panel, self.tid, self.outer = panel, tid, box
    self.core, self.view, self.client = panel.core, panel.view, panel.client
    self.name = subtab_of(tid)
    self.details = None  # the details the snapshot had last (it has none while this subtab is not the one shown)
    self.drawn = {}      # what each place shows (sent to the browser again only when it changed)
    self.mode = "details" # what the subtab shows: "details", "runs" (the list of its runs), "run" (one of them)
    self.shown_at = time.time() # (the countdown to its automatic reload counts from here, or from its last reload)
    self.reloading = False
    self.buttons, self.cards = {}, {}
    def button(name, label, icon, on_click, color=None, tip=None):
      b = ui.button(label, icon=theme.icon(icon), color=color).props("no-caps dense" + (" outline" if color is None else "")).classes("q-px-sm")
      if name == "copy":
        on_copy(b, on_click)
      else:
        b.on_click(busy_click(on_click))
      with b:
        b.tip = ui.tooltip(tip or TV.tip(name))
      self.buttons[name] = b
      return b
    def why(testid): # (a phone: why a button is off, which its tooltip says: a finger sees that only while it is held there)
      label = ui.label("").classes("w-full text-grey-7 slurp-narrow slurp-late").style("white-space: pre-line").props(f'data-testid="transfer-{testid}"')
      label.visible = False
      return label
    with box:
      self.box = ui.column().classes("w-full gap-2")
      runs_box = ui.column().classes("w-full gap-2")
    with self.box.classes("slurp-transfer"): # (the terminal's transfer window, in its order; a phone: its buttons right under its name)
      with ui.row().classes("items-center gap-2 no-wrap slurp-transfer-head"):
        self.status_spin = ui.spinner(size="1.2em").props('data-testid="transfer-status-spin"') # (what goes on: turning, not a frame a second)
        self.status = ui.element("div").classes("text-subtitle1 text-weight-bold").props('data-testid="transfer-status"')
      self.head = ui.element("div").classes("slurp-transfer-head").props('data-testid="transfer-head"')
      with ui.row().classes("w-full gap-2 items-stretch"):
        for side in ("src", "dst"):
          with ui.card().props("flat bordered").classes("col q-pa-sm gap-1").style("min-width: min(18rem, 100%)"):
            text = ui.element("div")
            paths = ui.column().classes("gap-0")
            connect = ui.button("Connect", icon=theme.icon("connect"), on_click=lambda side=side: self.connect_end(side)).props("no-caps dense outline") \
              .classes("q-px-sm")
          self.cards[side] = (text, paths, connect)
      self.flow = flow_picture(None)
      self.route = ui.element("div").props('data-testid="transfer-route"')
      with ui.row().classes("items-center gap-2 no-wrap").style(BOX):
        self.sync_spin = ui.spinner(size="1em").props('data-testid="transfer-sync-spin"')
        self.sync = ui.element("div").props('data-testid="transfer-sync"')
      with ui.row().classes("items-center gap-2 w-full slurp-transfer-bar") as self.actions:
        button("pause", "Pause", "suspended", self.pause, "warning")
        button("resume", "Continue", "running", self.resume, "primary")
        button("run", "Run now", "reload", self.run_now)
        button("login", "Establish connection", "connect", self.log_in, "primary")
        button("logout", "Disconnect", "disconnect", self.log_out)
        button("edit", "Edit…", "edit", self.edit)
        button("job", "Its job", "jobs", self.open_job)
        pull.reloads(button("reload", "Reload", "reload", self.reload), self.reload)
        button("verify", "Verify", "check", self.verify)
        button("copy", "Copy as a command", "copy", self.copy_command).classes("slurp-late")
        button("delete", "Delete", "cancel_job", self.delete, "negative").classes("slurp-late")
        ui.space()
        self.countdown = ui.button("", icon=theme.icon("reload"), on_click=panel.list.toggle_auto_refresh).props("flat dense no-caps").classes("slurp-countdown slurp-late") \
          .tooltip("the next automatic refresh of this view (a click: automatic refreshing off, or on again)")
        help_button("TransferScreen")
        self.why = why("why")
      with ui.row().classes("items-center gap-3 w-full"):
        self.bar = ui.linear_progress(value=0, show_value=False, size="10px").style("width: 20rem")
        self.progress = ui.element("div").props('data-testid="transfer-progress"')
      with ui.row().classes("items-center gap-2 no-wrap"):
        self.current_spin = ui.spinner(size="1em")
        self.current = ui.element("div")
      ui.label("Rate").classes(SECTION)
      self.rate = ui.echart(rate_options([])).classes("w-full").style("height: 10rem")
      self.rate_note = ui.label("").classes("text-grey-6")
      ui.label("If slurp closes").classes(SECTION)
      self.closes = ui.label("").classes("text-grey-7")
      self.errors_title = ui.label("Errors of the last run").classes(SECTION)
      self.errors = ui.label("").classes("text-amber-9").style(TEXT)
      ui.label("Runs").classes(SECTION)
      with ui.row():
        button("runs", "", "jobs", self.show_runs).props(remove="outline").props("flat")
      ui.label("The check").classes(SECTION)
      with ui.row():
        button("recheck", "Check again", "reload", self.recheck)
        self.why_check = why("why-check")
      with ui.row().classes("items-start gap-2 no-wrap"):
        self.check_spin = ui.spinner(size="1em").classes("q-mt-xs")
        self.check = ui.element("div").style(TEXT).props('data-testid="transfer-check"')
      ui.label("Log").classes(SECTION)
      self.log = ui.label("").classes("text-grey-6").style(TEXT)
      self.timer = ui.timer(1.0, self.tick) # (in its box: it ends with the subtab; it works only while this is the one shown)
    self.runs = RunsView(self, runs_box)
    self.show_mode("details")
    self.refresh()
    self.end = panel.subscribe(lambda ids: self.refresh() if ids is None or tid in ids else None)

  def ended(self):
    """Its subtab goes (view.end_view): it no longer hears of the snapshot, its timer stops"""
    self.end()
    self.timer.cancel()

  # ---- what it shows
  def entry(self):
    return self.panel.entry(self.tid)

  def transfer(self):
    """The transfer's copy of the snapshot (None: it is gone)"""
    entry = self.entry()
    return entry["t"] if entry is not None else None

  def put(self, place, parts):
    """Parts in their place, drawn again only when they changed"""
    from .job_actions import show_parts
    parts = [p for p in parts if p[0]]
    if self.drawn.get(place.id) != parts:
      self.drawn[place.id] = parts
      show_parts(place, parts)

  @staticmethod
  def spinning(spin, on):
    """A spinner beside a line, where the terminal's has its spinner's frame"""
    if spin.visible != on:
      spin.visible = on

  def say(self, label, text):
    if label.text != text:
      label.text = text

  def show_mode(self, mode):
    """The details, the list of its runs, or one run, in this subtab (← Back returns)"""
    self.mode = mode
    self.box.visible = mode == "details"
    self.runs.show(mode)

  def waits_for(self, t, details):
    return TV.waits_for(t, details["endpoints"], details["secrets_agreed"], details["globus_logged_in"] if t.route == "globus" else True)

  def refresh(self):
    """Drawn again from the snapshot (it is a new one, or a second went by)"""
    if self.box.is_deleted:
      return
    entry = self.entry()
    if entry is None: # (deleted, in any view: the panel closes its subtab)
      self.put(self.head, [(TV.DELETED, "dim")])
      self.actions.visible = False
      self.runs.refresh(None)
      return
    t = entry["t"]
    details = self.details = entry["details"] or self.details
    self.spinning(self.status_spin, TV.status_parts(t, SPINNER[0]) != TV.status_parts(t, ""))
    self.put(self.status, TV.status_parts(t, ""))
    border = BORDER[TV.STATUS_BORDER.get(t.state, "grey")]
    if self.drawn.get("border") != border:
      self.drawn["border"] = border
      self.status.style(f"border: 2px solid {border}; border-radius: 6px; padding: 2px 10px")
    self.put(self.head, TV.head_parts(t))
    login = TV.your_login(t, details["login"] if details else None)
    kinds = [e["kind"] if e["kind"] in TV.STORE_KINDS else "" for e in details["endpoints"]] if details else ["", ""]
    # (never its run's rate: Mermaid draws the whole picture anew for any change of it)
    self.flow.update(TV.flow_of(t, *entry["ends"], *kinds), moving=0 if t.state == "running" else None)
    self.put(self.route, [(("\n" if i else "") + words, style) for i, (words, style) in
                          enumerate([*TV.route_lines(t), *([login["line"]] if login["line"] else [])])])
    self.spinning(self.sync_spin, TV.sync_parts(t, entry["checking"], SPINNER[0]) != TV.sync_parts(t, entry["checking"], ""))
    self.put(self.sync, TV.sync_parts(t, entry["checking"], ""))
    if details:
      for side, e in zip(("src", "dst"), details["endpoints"]):
        self.show_end(t, side, e)
    rules = TV.buttons(t, self.waits_for(t, details) if details else (), entry["checking"], entry["verifying"], login)
    for name, rule in rules.items():
      b = self.buttons[name]
      enabled = rule["enabled"] and (details is not None or name not in ("run", "verify")) # (what they wait for: not known yet)
      if b.visible != rule["shown"]:
        b.visible = rule["shown"]
      if b.enabled != enabled:
        b.set_enabled(enabled)
      self.say(b.tip, rule["tip"])
    for label, names in ((self.why, ("resume", "run")), (self.why_check, ("recheck",))):
      words = "\n".join(f"{self.buttons[name].text}: {rules[name]['tip']}" for name in names if rules[name]["shown"] and not rules[name]["enabled"])
      if label.text != words:
        label.text, label.visible = words, bool(words)
    self.say(self.buttons["runs"], TV.runs_label(t))
    percent, words = TV.progress_view(t)
    if self.bar.visible != (percent is not None):
      self.bar.visible = percent is not None
    if percent is not None and self.bar.value != percent / 100:
      self.bar.value = percent / 100
    self.put(self.progress, words)
    self.spinning(self.current_spin, TV.current_parts(t, SPINNER[0], 0) != TV.current_parts(t, "", 0))
    self.put(self.current, TV.current_parts(t, ""))
    points = TV.rates(t.progress.get("history") or [])
    if self.drawn.get("rate") != points:
      self.drawn["rate"] = points
      self.rate.options.clear()
      self.rate.options.update(rate_options(points))
      self.rate.update()
      self.rate.visible = len(points) >= 2
      self.rate_note.text = plot_note(len(points))
      self.rate_note.visible = len(points) < 2
    client = entry["client"]
    self.say(self.closes, TV.if_slurp_closes(t, client["name"] if client else "", t.run.get("host", ""), details["site"] if details else None))
    errors = TV.errors_text(t)
    self.errors_title.visible = self.errors.visible = bool(errors)
    self.say(self.errors, errors)
    self.spinning(self.check_spin, TV.check_parts(t, entry["checking"], SPINNER[0]) != TV.check_parts(t, entry["checking"], ""))
    self.put(self.check, TV.check_parts(t, entry["checking"], ""))
    self.say(self.log, TV.log_text(t))
    self.runs.refresh(t)

  def show_end(self, t, side, e):
    """The card of an endpoint: what it is, its state, its paths (links: a click opens one in the tab of its cluster),
    and the button that fits its state (Connect, Log in in its tab, Open its tab, Log in, Edit…)"""
    from nicegui import ui
    text, paths, connect = self.cards[side]
    self.put(text, TV.card_parts(t, side, e))
    rows = [(path, index, *(self.target_of(t, index, e) or ("", ""))) for path, index in TV.card_paths(t, side)]
    if self.drawn.get(paths.id) != rows:
      self.drawn[paths.id] = rows
      paths.clear()
      with paths:
        for path, index, how, what in rows:
          click = lambda index=index: self.open_end(index)
          if how == "url": # (a link: the browser opens the tab itself; opened by slurp's answer it is a popup, which e.g. an iPhone's blocks)
            link = ui.link(path, what, new_tab=True).props('rel="noopener noreferrer"') # (it does not get at this page, nor its address)
          elif how == "copy":
            link = on_copy(ui.label(path), click)
          else:
            link = ui.label(path).on("click", click, [])
          link.classes(LINK).style("text-decoration: underline; word-break: break-all")
    label = TV.card_button(t, e)
    connect.visible = label is not None
    if label:
      self.say(connect, sym("connect", label))

  def tick(self):
    """Each second while this subtab is the one shown: drawn again (the times in its texts move), the countdown to its
    automatic reload, and the reload when it is due (shared: one that another view made within the time counts)"""
    if self.box.is_deleted or not self.panel.shows(self.name) or away(self.client):
      return
    self.refresh()
    entry = self.entry()
    if entry is None:
      return
    on, every, now = joblist.auto_refresh(), joblist.refresh_seconds(), time.time()
    last = max(entry["reloaded"], self.shown_at)
    if on and last + every - now <= 0 and not self.reloading:
      from nicegui import background_tasks
      self.reloading = True
      async def due():
        try:
          await self.core.transfers_refresh_due([self.tid])
          self.shown_at = time.time()
        except RuntimeError: # (slurp is ending)
          pass
        finally:
          self.reloading = False
      background_tasks.create(due(), name="transfer reload")
    theme.show_countdown(self.countdown, on, every, last, now, None)

  # ---- what acts on it (the terminal's questions and messages; the app's commands, by its id)
  def tell(self, message, severity="warning", t=None):
    from .job_actions import tell
    t = t or self.transfer()
    tell(message, severity, t.name if t is not None else None)

  async def pause(self):
    from .scriptview import confirm
    entry = self.entry()
    if entry is None or not TL.can_pause(entry["t"]):
      return
    question = TL.pause_question(entry["t"], (entry["client"] or {}).get("name", ""))
    if question is None or await confirm(*question, color="warning"):
      await self.core.transfer_pause(self.tid, self.panel.tell)

  async def resume(self):
    t = self.transfer()
    if t is not None and TL.can_continue(t):
      await self.core.transfer_resume(self.tid, self.panel.tell)

  async def run_now(self):
    """Run now; a direct route with your login: is it open? Not: the login terminal first (not known, e.g. its tab is
    not connected: the run waits for it)"""
    entry = self.entry()
    t = entry["t"] if entry is not None else None
    if t is None or not TL.can_run_now(t):
      return
    why = TL.run_refusal(t, entry["verifying"]) # (before your login is opened for it)
    if why:
      self.tell(why)
      return
    if TL.needs_login(t):
      state = await self.core.transfer_login_state(self.tid)
      if state[0] is False:
        from .transfer_login import log_in
        if not await log_in(self.view, self.tid):
          return
    await self.core.transfer_run(self.tid, self.panel.tell)

  async def log_in(self):
    """Establish connection: your login, in a terminal"""
    from .transfer_login import log_in
    await log_in(self.view, self.tid)

  async def log_out(self):
    """Disconnect: your login closed"""
    await self.core.transfer_logout(self.tid)

  async def edit(self):
    """Edit…: the wizard on it (not while it runs or is checked: said why)"""
    from .transferwizard import open_wizard
    entry = self.entry()
    if entry is None:
      return
    why = TL.edit_refusal(entry["t"], entry["checking"], entry["verifying"])
    if why:
      self.tell(why)
      return
    tid = await open_wizard(self.view, editing=self.tid)
    if tid is not None: # (saved: its subtab shown, as the terminal does)
      self.panel.open_transfer(tid)

  async def reload(self):
    """Reload: ask again now, about this transfer only"""
    await self.core.transfers_reload([self.tid])
    self.shown_at = time.time()
    self.tick()

  async def verify(self):
    await self.core.transfer_verify(self.tid, self.panel.tell)

  async def copy_command(self):
    """Copy as a command: the command of a run, to this browser's clipboard (its button's check mark)"""
    from .clipboard import copy_text, show_copied
    t = self.transfer()
    if t is None:
      return
    text, why = await self.core.transfer_command(self.tid)
    if text is None:
      self.tell(why, "error", t)
    elif not self.outer.is_deleted:
      if await copy_text(text, "the command", caption=t.name, parent=self.outer):
        show_copied(self.buttons.get("copy"))

  async def delete(self):
    from .scriptview import confirm
    entry = self.entry()
    if entry is None:
      return
    why = TL.delete_refusal(entry["t"], entry["checking"], entry["verifying"])
    if why:
      self.tell(why)
      return
    if await confirm(*TL.delete_question(entry["t"])):
      await self.core.transfer_delete(self.tid, self.panel.tell)

  async def recheck(self):
    await self.core.transfer_recheck(self.tid, self.panel.tell)

  def show_runs(self):
    t = self.transfer()
    if t is not None and t.runs:
      self.runs.open()

  # ---- to the clusters: this browser shows the tab
  def ready(self, uid):
    """(the tab's cluster or None: its tab is gone, whether it answers now)"""
    cluster = self.core.cluster(uid) if uid is not None else None
    if cluster is None:
      return None, False
    return cluster, not cluster.destination or bool(cluster.connection is not None and cluster.connection.ready)

  async def log_in_tab(self, uid, connect=True):
    """This browser shows the tab and its login (connect: it starts one, unless one is under way)"""
    tab = self.view.show_cluster(uid)
    if tab is None:
      return
    tab.asked = True # (this browser asked: the login shows at once)
    if connect and tab.row.get("state") != "connecting":
      await tab.connect()
    else:
      tab.refresh()

  async def open_job(self, jid=""):
    """Its job: the job's view in the tab of the cluster that runs it, also when the job is not in the tab's list as
    loaded (jid: a run's; else of the run under way, or of the last one that had one)"""
    from .jobview import open_asked_job
    entry = self.entry()
    if entry is None:
      return
    t = entry["t"]
    jid = TV.job_of(t, jid if isinstance(jid, str) else "")
    cluster, ready = self.ready((entry["client"] or {}).get("uid"))
    if not jid or cluster is None:
      if cluster is None:
        self.tell(TV.job_tab_closed(jid), "warning", t)
      return
    if not ready:
      self.tell(TV.job_not_connected(jid, cluster.name), "warning", t)
      return
    tab = self.view.show_cluster(cluster.uid)
    if tab is not None:
      open_asked_job(tab, jid, t.name)

  @staticmethod
  def target_of(t, index, e, tab_open=False):
    """What a click on a path of the endpoint e (the details') does (TV.path_target)"""
    d = e["definition"]
    return TV.path_target(t, index, d["kind"] if d else "", d["settings"] if d else None, tab_open)

  async def open_end(self, index):
    """A click on a path (index: a source's, -1: the destination): it opens in the tab of its cluster; the address of
    an S3, SMB or WebDAV endpoint is copied (a Globus collection's folder is a link to Globus's web app)"""
    from .clipboard import copy_text
    from .files import open_transfer_path
    entry = self.entry()
    if entry is None or self.details is None:
      return
    t, side = entry["t"], 1 if index < 0 else 0
    end = entry["ends"][side]
    target = self.target_of(t, index, self.details["endpoints"][side], end is not None and end["uid"] is not None)
    if target is None:
      return
    how, what = target
    if how == "copy":
      await copy_text(what, "its address", caption=t.name, parent=self.outer)
    elif how == "closed":
      self.tell(TV.tab_closed(what), "warning", t)
    else:
      cluster, ready = self.ready(end["uid"])
      if cluster is None:
        self.tell(TV.tab_closed(end["name"]), "warning", t)
      elif not ready: # (as the terminal: said, its tab shown, its login started)
        from .job_actions import tell
        tell(f"connect {cluster.name} first", "warning", cluster.name)
        await self.log_in_tab(cluster.uid)
      else:
        tab = self.view.show_cluster(cluster.uid)
        if tab is not None:
          open_transfer_path(tab, what, [t.name])

  async def connect_end(self, side):
    """The button of an endpoint's card: Connect and Log in in its tab (this browser shows the tab and its login), Open
    its tab (the app opens the tab again, as the transfer kept it; the terminal keeps showing what it shows), or the
    endpoint's own (no tab: its form while it is not set up, the Globus login, a test)"""
    from .endpoint_forms import connect_endpoint, edit_endpoint
    entry = self.entry()
    if entry is None or self.details is None:
      return
    e = self.details["endpoints"][0 if side == "src" else 1]
    if e["state"] == "tab not open":
      from .links import page_link
      uid = await self.core.transfer_open_tab(self.tid, side, by=page_link(self.view))
      if uid is None:
        return
      for _ in range(40): # (the app publishes its tabs: this page has the new one a moment later)
        if uid in self.view.rows or self.client.is_deleted:
          break
        await asyncio.sleep(0.05)
      if not self.client.is_deleted:
        await self.log_in_tab(uid, connect=False) # (it logs in already: its login is shown here)
    elif e["is_tab"]:
      if e["uid"] is not None:
        await self.log_in_tab(e["uid"], connect=e["state"] != "needs you")
    elif e["state"] == "not set up" and e["kind"] in TV.STORE_KINDS:
      await edit_endpoint(self.view, e["id"], e["kind"]) # (its secrets: in its form)
    else:
      await connect_endpoint(self.view, e["id"])
