"""Cancelling in a browser: a job or one of its steps (from its view) or an array (all of it, or its pending tasks; from the array view),
with the TUI's choices and its "why?" (slurp/cancel.py: the reasons, the dialog's texts, what is cancelled), kept with
the job as the TUI keeps it. The app cancels it (ui/webcore_cancel.py, on Textual's loop, with the tab's connection)
and keeps why, also when the view or its page is gone by then; what it says goes to the browser that asked."""

from . import theme
from .. import cancel
from ..state import log
from .joblist import STYLE_CLASS
from .help import help_corner
from .toast import toast

# where the TUI's texts name its keys, the web names its controls (drafts, for Roman's OK): no Enter in the search
# (a click chooses a job); the quota is in the ☰ Menu; the job window is the job view
HINTS = {"choose": "a click selects one", "quota": " (☰ Menu → Quota)", "window": "job view"}
GUIDE_TIP = "the guides at arrays and dependencies, in a subtab of the tab (behind this dialog)"

SEVERITY = {"information": None, "warning": "warning", "error": "negative"} # (the TUI's severities, as NiceGUI's types)


def notify(message, severity="information", title="", timeout=None, position="bottom"):
  """A notification as the app makes it (its severity, its tab as the title, its seconds: None the usual), in this page"""
  toast(message, type=SEVERITY.get(severity), caption=title or None, timeout=(timeout or 5) * 1000, multi_line=severity == "error", position=position)


def on_page(client, fn):
  """fn, callable from Textual's loop (or any thread): it runs on NiceGUI's loop in the page's context, not at all once
  the page is gone"""
  from nicegui import core
  loop = core.loop
  def call(*args):
    def run():
      if client.is_deleted:
        return
      try:
        with client:
          fn(*args)
      except Exception:
        log.exception("the web UI: showing what the app said failed")
    try:
      loop.call_soon_threadsafe(run)
    except RuntimeError: # (NiceGUI's loop ended)
      pass
  return call


class CancelDialog:
  """The TUI's cancel dialog (CancelScreen) as a NiceGUI dialog: cancel? and why. ask() -> {"reason": {…} or None}
  (cancel it, with the reason or none) or None (do not cancel: also Esc, its view closed; a click beside it keeps it)."""

  def __init__(self, title, message, ok_label, choices=(), panel=None):
    from nicegui import ui
    from .job_actions import asking
    # (the jobs to choose from for a reason that names one: [(job, alike)], cancel.job_choices: taken once, when it opens)
    self.choices = list(choices)
    self.reason = None # (the key chosen; None: not said)
    self.related_jid = "" # (the job chosen)
    with asking() as self.dialog, ui.card().classes("gap-2").style("width: min(110ch, 95vw); max-width: 95vw"):
      help_corner("CancelScreen")
      ui.label(title).classes("text-weight-bold")
      ui.label(message).style("white-space: pre-wrap")
      with ui.column().classes("w-full gap-1 no-wrap slurp-dialog-body").style("max-height: 60dvh; overflow-y: auto"):
        ui.label(cancel.WHY).classes("text-weight-bold")
        self.reasons = ui.radio({key: label for key, label, _, _ in cancel.REASONS}, value=None, on_change=self.reason_changed) \
          .props("dense")
        self.hint = ui.label("").classes("text-grey-7")
        with ui.column().classes("w-full gap-1") as self.related:
          self.search = ui.input(placeholder=cancel.SEARCH, on_change=lambda: self.show_jobs()).props("dense").classes("w-full")
          self.jobs = ui.list().props("dense").classes("w-full").style("max-height: 14em; overflow-y: auto")
          self.chosen = ui.row().classes("gap-0 items-baseline")
        # (the guides at dependencies, in a subtab of the tab, behind this dialog: as the terminal's, it stays)
        self.guide = ui.label(cancel.GUIDE).classes("text-primary cursor-pointer underline").props('data-testid="cancel-guide"') \
          .on("click", lambda: self.open_guide(panel)).tooltip(GUIDE_TIP)
        self.details = ui.input(placeholder=cancel.DETAILS).props(f"dense {theme.PROSE}").classes("w-full")
      self.error = ui.label("").classes("text-red-8")
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button(cancel.BACK, on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
        ui.space() # (Cancel at the left, the actions at the right)
        self.ok_button = ui.button(ok_label, on_click=self.ok, color="negative").props("no-caps")
    self.show_jobs()
    self.show_choice()

  async def ask(self):
    try:
      return await self.dialog
    finally:
      if not self.dialog.is_deleted:
        self.dialog.delete()

  def open_guide(self, panel):
    """Dependencies in the guides: the guides of the job's tab there"""
    from .guides import open_guides
    if panel is not None:
      open_guides(panel, cancel.DEPENDENCY_GUIDE)

  def show_jobs(self):
    """The jobs that match the search (the likely ones first: marked ★), each chosen by a click"""
    from nicegui import ui
    found = cancel.matching(self.choices, self.search.value or "")
    self.jobs.clear()
    with self.jobs:
      for job, alike in found[:cancel.SHOWN]:
        with ui.item(on_click=lambda _, jid=cancel.choice_id(job): self.choose(jid)).props("dense").classes("q-py-none"):
          with ui.row().classes("gap-0 items-baseline no-wrap"):
            ui.label("★ " if alike else "  ").classes(f"{STYLE_CLASS['yellow']} slurp-pre")
            ui.label(cancel.job_label(job)).classes("slurp-pre")
    self.show_chosen(len(found))

  def show_chosen(self, found=None):
    from nicegui import ui
    self.chosen.clear()
    with self.chosen:
      for text, style in cancel.chosen_parts(self.choices, self.related_jid, found, HINTS):
        ui.label(text).classes(f"{STYLE_CLASS.get(style, '')} slurp-pre")

  def choose(self, jid):
    self.related_jid = jid
    self.show_chosen()

  def show_choice(self):
    hint = cancel.reason_hint(self.reason, HINTS)
    self.hint.text = hint
    self.hint.visible = bool(hint)
    self.related.visible = cancel.wants(self.reason) == "job" and bool(self.choices)
    self.guide.visible = self.reason == "dependency"
    self.details.props["placeholder"] = cancel.details_placeholder(self.reason)

  def reason_changed(self, e):
    self.reason = e.value
    self.error.text = ""
    self.show_choice()

  def ok(self):
    """The OK button (no Enter in the details: it cancels, which cannot be undone): another reason must be said"""
    details = self.details.value or ""
    error = cancel.missing_reason(self.reason, details)
    if error:
      self.error.text = error
      self.details.run_method("focus")
      return
    self.dialog.submit({"reason": cancel.reason_entry(self.reason, details, self.related_jid, bool(self.choices))})


async def cancel_job(view):
  """Cancel job (the job view's button): asks why, then the app cancels the job (scancel of its raw id) and keeps why
  with it, as the TUI's job window; the view then loads it again"""
  job = view.job
  if job is None:
    return
  plan = cancel.job_cancel_plan(job)
  cluster = view.cluster()
  choices = cancel.job_choices(job, list(cluster.jobs.values())) if cluster is not None else []
  answer = await CancelDialog(plan["title"], plan["message"], plan["ok"], choices, view.panel).ask()
  if answer is None:
    return None
  gone = lambda: view.box.is_deleted
  def kept():
    if not gone():
      view.show_job()
  done = await view.core.cancel(view.uid, plan, answer["reason"], on_page(view.client, notify), on_page(view.client, kept))
  if done and not gone():
    view.load(refresh_job=True)
  return done


async def cancel_step(view, step):
  """Cancel of a step (in its row of the job view's steps): asks, then the app cancels that step alone; the view then
  loads the job again"""
  from .scriptview import confirm
  plan = cancel.step_cancel_plan(view.job, step)
  if not await confirm(plan["title"], plan["message"], plan["ok"]):
    return None
  done = await view.core.cancel(view.uid, plan, None, on_page(view.client, notify))
  if done is not None and not view.box.is_deleted: # (refused: it may have ended by itself)
    view.load(refresh_job=True)
  return done


async def cancel_array(view, pending):
  """Cancel pending tasks or Cancel the whole array (the array view's buttons): asks why, then the app cancels them
  (scancel --state=PENDING of the array, or of all of it) and keeps why with the array, as the TUI's array window; the
  view then loads again"""
  plan = cancel.array_cancel_plan(view.array_id, (view.overview or {}).get("tasks", {}), pending)
  cluster = view.cluster()
  choices = cancel.job_choices(view.job, list(cluster.jobs.values())) if view.job is not None and cluster is not None else []
  answer = await CancelDialog(plan["title"], plan["message"], plan["ok"], choices, view.panel).ask()
  if answer is None:
    return
  def kept():
    if view.alive():
      view.show_info()
  done = await view.core.cancel(view.uid, plan, answer["reason"], on_page(view.client, notify), on_page(view.client, kept))
  if done is not None and view.alive():
    view.reload()
