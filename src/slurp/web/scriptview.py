"""A batch script in a browser (a subtab of the tab's panel): the TUI's script view (ui/screens/script.py;
slurp/scriptview.py decides what it checks, runs and says). The script with the findings of the checks, as they come
(its text, then the script, its paths and programs, then the quota and its environment), its lines marked by them;
Check, Explain, Edit in place (checked as you type), Save, Done, Reload, Edit outside (in a shell of this browser's),
Test, Fixed copy…, Submit…, Rule catalogue. Remote work runs in workers bound to the tab's connection (never the TUI's
tab); a change of the file is seen by itself and checked again.

Unsaved edits: Done, Reload and closing the subtab ask first, as the TUI's Esc, Reload and closing do; leaving the page
(a reload, closing the browser's tab) asks the browser's own question, as quitting the TUI asks."""

import asyncio
import json
import math
import os
import shlex
import time

from . import pull, theme
from .. import findings
from .. import scriptview as sv
from ..cluster import remote
from .away import away
from .files import connection, reachable, ready
from .findings_list import FindingsList, fix_preview, mark_lines, show_parts
from .job_actions import answer_of, asking, buttons, command_editor, tell
from .help import help_button, help_corner
from .menu import entry
from .toast import toast
from .busy import busy_click

STATUS = "q-px-xs"
# (run in the page, as Edit begins) the editor forgets what was before: it remembers that slurp put the text in, as if it were an
# edit; undone once too often, the script was gone
FORGET = """import("nicegui-codemirror").then((cm) => {
  const h = getElement(%s)?.editor?.state.field(cm.historyField, false);
  if (h) h.done = h.undone = [];
})"""


async def confirm(title, message, label, color="negative"):
  """A question (the TUI's ConfirmScreen): No, or the button that confirms -> whether it was confirmed"""
  from nicegui import ui
  with asking() as dialog, ui.card().classes("w-full max-w-2xl"):
    help_corner("ConfirmScreen")
    ui.label(title).classes("text-weight-bold")
    ui.label(message).style("white-space: pre-wrap")
    with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
      ui.button("No", on_click=lambda: dialog.submit(False)).props("flat no-caps")
      ui.space() # (No at the left, the action at the right)
      ui.button(label, color=color, on_click=lambda: dialog.submit(True)).props("no-caps")
  return bool(await answer_of(dialog))


class ScriptView:
  """A batch script in one browser"""

  def __init__(self, panel, box, path, crumbs=(), bases=(), env=None, **how):
    from nicegui import ui
    from .workers import PageScheduler
    self.panel, self.path, self.uid = panel, path, panel.uid
    self.core, self.client = panel.view.core, panel.view.client
    self.text = ""          # the file's text, as last read
    self.lacks = ""         # why that is not all that is in the file (it is not edited then, nor copied)
    self.ctx = None         # the last check's context
    self.findings = []
    self.explaining = False
    self.partly = False     # the findings are not of all checks: their last part follows
    self.typed_on = False   # typed since the last full check began: another follows (once the text is the file's again, at Done, after Save)
    self.mtime = None       # the text's time
    self.seen = None        # the file's, when the check that runs, or ran last, is the poll's
    self.saving = False     # a Save is under way: the file may have its new time already, which is not known here yet
    self.written = True     # the last one was not in vain
    self.patience = 0.0     # until when Done, and the ✕ of the subtab, wait for it
    self.closes = False     # that was clicked
    self.editing = False
    self.saved_text = ""    # the text as it is in the file (while editing)
    self.first_shown = False
    self.told_changed = False
    self.at_line = None     # the line a finding went to (outlined)
    self.said = None        # what Test said, while the status shows it
    self.running = None     # the check that runs (its results; an older one's are dropped)
    self.reloading = None   # the Reload that runs, or ran last (likewise)
    self.live_timer = None
    self.setting = False    # the editor's text is set here, not typed
    self.edits_said = None  # what the page was told of the edits last: whether there are any, and the saved text
    self.outer = box
    with box:
      self.box = ui.column().classes("w-full gap-2")
    self.scheduler = PageScheduler(self.client, self.box)
    self.results = PageScheduler(self.client) # (what Submit and Test answer: said also once the subtab is closed)
    with self.box:
      with ui.row().classes("items-center gap-2 w-full slurp-script-bar") as self.bar:
        def button(label, on_click, tooltip=None, **kw):
          b = ui.button(label, on_click=busy_click(on_click), **kw).props("no-caps dense")
          return b.tooltip(tooltip) if tooltip else b
        # (on a phone the bar is one line, which stays in sight while one edits: what is needed less is in ⋮)
        less = [("Explain", self.explain, "explain", "script-explain"), ("Reload", self.reload_pressed, "reload", "script-reload"),
                ("Edit outside", self.edit_outside, "edit", "script-outside"), ("Fixed copy…", self.fixed_copy, "file", "script-fixed-copy"),
                ("Rule catalogue", lambda: self.catalogue(""), "rules", "script-rules")]
        button("Check", self.check,
               "all checks: the script, its paths, programs and quota on the cluster, then its environment (its module loads "
               "and sources replayed after a fresh login, the programs' libraries)", icon=theme.icon("check"))
        self.explain_button = button("Explain", self.explain, "what Slurm makes of each #SBATCH line", icon=theme.icon("explain")).classes("slurp-wide")
        self.edit_button = button("Edit", self.edit, "edit it here, checked as you type; Save writes it", icon=theme.icon("edit"))
        self.save_button = button("Save", self.save, "write it to the file and check it fully", color="positive")
        self.done_button = button("Done", self.done, "stop editing")
        reload = button("Reload", self.reload_pressed,
                        "read the script from the file again (while editing: into the editor, after asking if there are unsaved "
                        "changes)", icon=theme.icon("reload")).classes("slurp-wide")
        pull.reloads(reload, self.reload_pressed, lambda: self.scheduler.running("reload"))
        button("Edit outside", self.edit_outside,
               "open it in your own editor ($VISUAL / $EDITOR), in a shell of this browser's; checked again when saved").classes("slurp-wide")
        button("Test", self.test, "sbatch --test-only: would Slurm accept it, and when would it start?", icon=theme.icon("test"))
        button("Fixed copy…", self.fixed_copy, "the fixes that are safe to make, in a copy of the script").classes("slurp-wide")
        button("Submit…", self.submit_pressed, color="primary", icon=theme.icon("submit"))
        button("Rule catalogue", lambda: self.catalogue("")).classes("slurp-wide")
        with ui.button(icon="more_vert").props('flat round dense aria-label="more" data-testid="script-more"').classes("slurp-narrow"):
          with ui.menu().props("anchor='bottom right' self='top right'"):
            self.more = {label: entry(label, theme.icon(icon), busy_click(on_click), testid) for label, on_click, icon, testid in less}
          self.more["Reload"].classes("slurp-no-finger") # (there it is pulled down)
        help_button("ScriptScreen")
      self.status = ui.element("div").classes(f"w-full {STATUS}")
      self.editor = ui.codemirror("", language="Shell", on_change=self.typed).classes("w-full slurp-script-text")
      self.editor.disable()
      self.found = FindingsList(self.catalogue, self.copy, self.mute, self.go_to_line, self.mute_in_script)
      ui.timer(sv.POLL, self.poll) # (in its box: it ends with the subtab)
    self.show_buttons()
    self.show_status_parts([(path, "bold"), (" · checking …", "dim")])
    self.check()

  # ---- the tab
  def cluster(self):
    return self.core.cluster(self.uid)

  def connection(self):
    return connection(self.panel)

  def caption(self):
    cluster = self.cluster()
    return cluster.name if cluster is not None else None

  def elsewhere(self):
    """What a question says of the script's tab: nothing while the page shows that. It may come up over another one, once a Save is done, and
    both may have a file of that name"""
    view = self.panel.view
    return f" on {self.caption()}" if (view.in_transfers or view.shown != self.uid) and self.caption() else ""

  # ---- checking
  def check(self):
    """All checks: first those of the script, its paths and programs (shown at once), then the quota and its
    environment (the setup replayed on the login node after a fresh login: seconds), added when done. While editing:
    the edited text, saved or not"""
    if not reachable(self.panel):
      return
    self.busy("checking the script …")
    self.first_shown, self.seen, self.typed_on = False, None, False # (until the findings of this check's first part are shown)
    self.stop_live()
    text = self.current_text() if self.editing else None
    path, known, sched = self.path, self.mtime, self.scheduler
    token = self.running = object()
    def deliver(fn):
      sched.deliver(lambda: fn() if self.running is token else None)
    def progress(what):
      deliver(lambda: self.checking(what))
    def body():
      shows = {"text": self.text_read, "checked": self.checked, "environment": self.environment_checked}
      for kind, *result in sv.check_steps(path, text, known, progress):
        remote.check_cancelled()
        deliver(lambda kind=kind, result=result: shows[kind](*result))
    remote.start_worker(sched, body, "check", connection=self.connection(), name="check_worker")

  def busy(self, text):
    """A check runs: the summary says so, the entries stay (and open ones open) until its results"""
    if not self.found.entries:
      self.found.clear()
    self.found.show_summary([(text, "dim")])

  def text_read(self, text, mtime, lacks):
    """The file's text, read: shown at once (the checks follow); lacks: why that is not all of the file"""
    if self.editing: # (the editor has the user's text; the check takes the file's when it is done)
      if text != self.saved_text: # (it is another one since before Edit: then that check is of a text nobody sees)
        self.check()
      return
    if self.lacks and not self.text: # (it could not be read until now: the status says what is checked, as at first, no more why)
      self.ctx = None
    self.text, self.mtime, self.lacks = text, mtime, lacks
    if not self.explaining or self.ctx is None:
      self.show_text()

  def checking(self, what):
    """The step of the check that runs now (in the summary, and in the status until the first findings)"""
    if not self.first_shown:
      self.busy(f"checking the script: {what} …")
    else: # (the findings of the script and its paths are there: the step after them, in their note)
      unsaved = " of the edited, unsaved version" if self.unsaved() else ""
      self.found.show_summary(sv.findings_summary(self.findings, f"(checks{unsaved}; checking {what} …)", self.text, self.lacks))
    if self.ctx is None:
      self.show_status_parts([(self.path, "bold"), (f" · checking: {what} …", "dim")])

  def checked(self, found, ctx, mtime, environment_follows=False):
    text = ctx.script.text if ctx.script else "" # (none: an empty one)
    if self.editing and text != self.saved_text:
      # the edited text was checked: the file (its text, time) stays as it is
      if text != self.current_text():
        return # (typed on meanwhile: the as-you-type check follows)
      self.findings, self.ctx = found, ctx
    else:
      self.findings, self.ctx, self.mtime = found, ctx, mtime
      self.text = text
      if self.editing:
        self.saved_text = self.text
      else:
        self.show_text()
    unsaved = " of the edited, unsaved version" if self.unsaved() else ""
    self.first_shown, self.partly = True, environment_follows
    self.show_findings(f"(checks{unsaved}; the quota and the environment on the login node follow …)" if environment_follows
                       else f"(checks{unsaved})" if unsaved else "")

  def environment_checked(self, found, ctx):
    if ctx is not self.ctx or (self.editing and self.current_text() != ctx.script.text):
      return # (a newer check, or typed on meanwhile)
    self.findings, self.partly = found, False
    self.show_findings("(checks of the edited, unsaved version)" if self.unsaved() else "", self.said) # (seconds after the others)

  def show_findings(self, note, said=None):
    self.found.show_summary(sv.findings_summary(self.findings, note, self.text, self.lacks))
    self.found.show(self.findings, lines=True)
    self.mark()
    self.show_status(said)

  def mark(self):
    mark_lines(self.editor, self.findings, self.at_line)

  # ---- what it shows
  def show_status_parts(self, parts):
    self.status.clear()
    with self.status:
      show_parts(parts)

  def show_status(self, said=None):
    """The path, the summary of the findings (Explain on), while editing whether it is modified; said: what Test said"""
    self.said = said
    parts = [(self.path, "bold")]
    if said is not None:
      parts.append(said)
    else:
      if self.text or not self.lacks: # (a script that could not be read has no problems that were found, nor none)
        parts.append((f" · {sv.status_summary(self.findings)}" + (" · Explain on" if self.explaining else ""), ""))
      if self.lacks:
        parts.append((f" · {self.lacks}", "bold yellow"))
      if self.editing:
        dirty = self.current_text() != self.saved_text
        parts.append((" · editing" + (" · modified" if dirty else ""), "bold yellow" if dirty else "bold"))
        parts.append((" · Save writes it, Done stops editing", "dim")) # (the TUI's Ctrl+Z: the browser's own undo, its key not the same everywhere)
    self.show_status_parts(parts)
    self.say_unsaved()

  def show_buttons(self):
    """Save and Done while editing; Edit and Explain while not"""
    self.save_button.visible = self.done_button.visible = self.editing
    self.edit_button.visible = self.explain_button.visible = self.more["Explain"].visible = not self.editing
    self.bar.classes(**{"add" if self.editing else "remove": "slurp-editing"}) # (on a phone it stays in sight then)

  def current_text(self):
    return (self.editor.value or "") if self.editing else self.text

  def set_editor(self, text):
    """The editor's text, set here (not typed); the editor as high as the script, within the page"""
    text = text.replace("\r", "")
    self.setting = True
    try:
      self.editor.value = text
    finally:
      self.setting = False
    if self.editing: # (letters under way belong to the text before: the page says what it has once this is in it)
      self.editor.client.run_javascript(f"window.slurpSay?.({self.editor.id})")
    self.editor.style(f"height: min(60dvh, {max(text.count(chr(10)) + 3, 8) * 1.5 + 1:.1f}em)")

  def show_text(self):
    from ..checks import engine as checks
    self.set_editor(checks.explained_text(self.ctx) if self.explaining and self.ctx else self.text)
    self.mark()

  def go_to_line(self, line):
    """A finding's line: the script scrolled there, the line outlined"""
    self.at_line = line
    self.mark()
    self.editor.reveal_line(line)

  polling = False

  def poll(self):
    """Check again when the file changed (e.g. saved in an editor); while editing, said once. One at a time, only while
    the tab answers"""
    if self.ctx is None or self.polling or not (self.outer.visible and self.panel.box.visible):
      return
    if away(self.client) or not ready(self.panel):
      return
    path, was = self.path, self.mtime
    def stat():
      try:
        return sv.mtime(path)
      except (OSError, EOFError): # (the connection lost meanwhile: the next poll)
        return None
    def compare(mtime):
      self.polling = False
      if mtime is None or mtime == was or self.mtime != was or self.saving: # (it was read or saved since this was asked: the next look)
        return
      if self.editing: # (not under the user's edits: Save asks before it overwrites)
        if was is not None and not self.told_changed: # (None: it could not be asked, it may be that of the last Save)
          self.told_changed = True
          tell("the file was changed on disk while you edit it: Save asks before it overwrites, reloading this view loads it",
               "warning", self.caption(), 8)
        return
      if mtime != self.seen: # (it is not being read already)
        self.check()
        self.seen = mtime # (the text's time once its text is there: an edit that begins before that is of the old one)
    self.polling = True
    remote.in_background(self.scheduler, stat, compare, group="poll", connection=self.connection())

  def connected(self):
    """The tab can be asked now (quietly: the poll)"""
    cluster = self.cluster()
    return cluster is not None and not (cluster.destination and cluster.connection is None)

  def explain(self):
    """Explain: what Slurm makes of each #SBATCH line, written after it (again: the script as it is)"""
    if self.editing:
      return
    self.explaining = not self.explaining
    self.show_text()
    if self.ctx:
      self.show_status()

  def catalogue(self, rule_id=""):
    """The rule catalogue of the tab (at a rule): its subtab (web/catalogue.py)"""
    from .catalogue import open_catalogue
    open_catalogue(self.panel, rule_id)

  async def copy(self, f):
    from .clipboard import copy_text
    return await copy_text(f.snippet, f"the fix for {f.rule.id}", self.caption(), self.box)

  async def mute(self, f):
    """Mute … everywhere: the rule into the config (the app's), then the script checked again"""
    from .tabs import by
    await self.core.mute_rule(f.rule.id, by=by(self.panel.view), page=self.client.id) # (every other view is told)
    toast(findings.MUTED.format(f.rule.id), timeout=6000, caption=self.caption())
    self.check()

  def mute_in_script(self, f):
    """Mute … in this script: # slurp: ignore <id> in the file; while editing, in the editor (checked as typed)"""
    if self.editing:
      self.set_editor(sv.muted_text(self.current_text(), f.rule.id))
      self.typed(None)
      return
    if not reachable(self.panel):
      return
    path, rule_id = self.path, f.rule.id
    def written(ok):
      if ok:
        self.check()
    remote.in_background(self.scheduler, lambda: sv.mute_in_file(path, rule_id) or True, written, group="write",
                         connection=self.connection())

  # ---- edit: in place, checked as you type
  def edit(self):
    if self.editing or self.ctx is None:
      return
    if self.lacks: # (Save would write what is shown, the rest of the file was gone)
      tell(sv.cannot_change(self.path, self.lacks), "warning", self.caption(), 10)
      return
    self.editing, self.explaining = True, False
    self.saved_text = self.text
    self.told_changed = False
    self.set_editor(self.text)
    self.editor.client.run_javascript(FORGET % self.editor.id)
    self.editor.enable()
    self.show_buttons()
    self.show_status()

  def typed(self, _):
    """A change in the editor: the status says modified, the checks as typed follow when the typing pauses"""
    if self.setting or not self.editing:
      return
    self.typed_on, self.running = True, None # (a full check that runs is of a text that is no more: its words stayed for good over what is
    self.scheduler.cancel_group("check")     # found as you type)
    self.show_status()
    self.stop_live()
    from nicegui import ui
    with self.box:
      self.live_timer = ui.timer(sv.LIVE_DELAY, self.live_check, once=True)

  def stop_live(self):
    if self.live_timer is not None:
      self.live_timer.cancel()
      self.live_timer = None

  def live_check(self):
    """The checks of the script as typed (in a worker: the text itself at once, then its paths on the cluster; the
    files' contents and the quota are checked on Save); all of them once it is the file's again"""
    self.live_timer = None
    if not self.editing or self.ctx is None or not self.connected():
      return
    if self.current_text() == self.saved_text:
      self.check()
      return
    text, path, last, sched = self.current_text(), self.path, self.ctx, self.scheduler
    def deliver(fn):
      sched.deliver(lambda: fn() if self.editing and self.current_text() == text else None) # (typed on: a newer one follows)
    def body():
      found, ctx = sv.typed_checks(text, path, last)
      deliver(lambda: self.typed_found(found, "(as you type; checking the paths on the cluster …)"))
      found = sv.probe_typed(ctx)
      remote.check_cancelled()
      deliver(lambda: self.typed_found(found, "(as you type, with the paths on the cluster)"))
    remote.start_worker(sched, body, "live", connection=self.connection(), name="live_check")

  def typed_found(self, found, note):
    self.findings = found
    self.found.show_summary(findings.summary_parts(found, note))
    self.found.show(found, lines=True)
    self.mark()
    self.show_status()

  def unsaved(self):
    return self.editing and self.current_text() != self.saved_text

  def say_unsaved(self):
    """The page knows of the edits (told when that changes): while some are not saved the browser asks before the page goes (a
    reload, closing its tab), and a page that has lost slurp shows them (web/pages.py)"""
    edits = (self.unsaved(), self.saved_text) if self.editing else None
    if edits != self.edits_said:
      self.edits_said = edits
      path = self.path if self.editing else None
      self.editor.client.run_javascript(f"window.slurpEdited?.({self.editor.id}, {json.dumps(path)}, {json.dumps(self.unsaved())})")

  async def save(self):
    """Save: the edited text into the file (asking first if something else changed it meanwhile), then the full check. The
    button is busy until it is written: one click after another, and the poll, held a Save for a change by something else"""
    if not self.editing or not reachable(self.panel):
      return
    self.saving, self.written = True, False
    self.patience = time.monotonic() + sv.SAVE_TIME
    try:
      await self.write()
    finally:
      self.saving = False

  async def save_done(self):
    """While Save is under way: until it is done, if that is soon (Done and ✕ asked about changes that were on their way into the file) ->
    whether what was clicked follows (not if it was not written: that is said, and one stays)"""
    waits = self.saving
    while self.saving and time.monotonic() < self.patience:
      await asyncio.sleep(0.1)
    return self.written or self.saving or not waits

  async def write(self):
    text, expected, known, path = self.current_text(), self.mtime, self.saved_text, self.path
    changed = await self.work(lambda: (sv.changed_since(path, expected, known),), "save", "save")
    if changed is None: # (it could not be asked: said on the page)
      return
    if changed[0]:
      self.patience = math.inf # (no second question over this one)
      if not await confirm("The file changed on disk", f"{path}{self.elsewhere()} was changed by something else since you opened it. "
                           "Overwrite it with your version?", "Overwrite"):
        return
      self.patience = time.monotonic() + sv.SAVE_TIME
    result = await self.work(lambda: (sv.write_script(path, text),), "save", "save")
    if result is None or self.box.is_deleted: # (it failed: said on the page; the edits stay unsaved)
      return
    self.saved_text = self.text = text
    self.mtime, self.written = result[0], True
    self.told_changed = False
    tell(f"saved {os.path.basename(path)}", caption=self.caption(), timeout=3)
    self.show_status()
    self.check() # (the full check: files on the cluster, quota)

  def work(self, work, group, name):
    """work() in a worker bound to the tab -> an awaitable of its result (None: it failed, said on the page)"""
    from .job_actions import in_worker
    return in_worker(self.scheduler, self.connection(), work, group, name, exclusive=False)

  async def reload_pressed(self):
    """Reload: the script from the file again (changed outside, or to drop the edits): while editing into the editor,
    which stays editable, after asking if there are unsaved changes; then checked"""
    if self.scheduler.running("reload") and not self.unsaved(): # (the second one took what the first had read for typed)
      return
    if self.unsaved() and not await confirm("Reload from the file?", "Your unsaved changes are lost; the script is read "
                                             "from the file again.", "Reload"):
      return
    self.reload()

  def reload(self):
    if not reachable(self.panel):
      return
    path, was = self.path, (self.current_text().replace("\r", ""), self.mtime) # (the text as the editor has it)
    self.reloading = this = object()
    def loaded(result):
      if result is None or self.reloading is not this: # (it cannot be read: the error is shown; clicked again, after typing: what was
        return                                         # typed is given up, that one follows)
      if self.editing and (self.saving or (self.current_text(), self.mtime) != was): # (typed, or saved, while it was read)
        tell(sv.not_reloaded(path), "warning", self.caption(), 8)
        return
      text, mtime, lacks = result
      self.mtime, self.told_changed = mtime, False
      if self.editing and lacks: # (it is no longer one that is edited here)
        self.stop_editing()
        tell(sv.cannot_change(path, lacks), "warning", self.caption(), 10)
      if self.editing:
        self.saved_text = self.text = text
        self.set_editor(text)
        self.show_status()
      else: # (shown at once: the checks follow)
        self.text_read(text, mtime, lacks)
      self.check()
      tell(f"reloaded {os.path.basename(path)}", caption=self.caption(), timeout=3)
    remote.in_background(self.scheduler, lambda: sv.read_script(path), loaded, group="reload", name=f"reading {path}",
                         connection=self.connection())

  async def done(self):
    """Done: stop editing (asking first if there are unsaved changes)"""
    await self.leave_editing()

  async def leave_editing(self):
    """Stop editing, asking first if there are unsaved changes -> whether it stopped"""
    if not await self.save_done():
      return False
    if not self.editing:
      return True
    if self.current_text() == self.saved_text:
      self.stop_editing()
      if self.typed_on: # (typed and taken back: what was found is not of this text)
        self.check()
      return True
    where = self.elsewhere()
    if not await confirm("Unsaved changes", f"Leave {os.path.basename(self.path)}{where} without saving? Your changes are lost." if where
                         else "Leave without saving? Your changes are lost (Save writes them).", "Discard"):
      return False
    self.stop_editing()
    self.check()
    return True

  def stop_editing(self):
    self.editing = False
    self.stop_live()
    self.editor.disable()
    self.show_buttons()
    self.show_text()
    self.show_status()

  async def closing(self):
    """Its subtab is to close (✕): with unsaved changes, asked first (the TUI's request_close_view) -> whether it may"""
    if self.closes: # (clicked twice)
      return False
    self.closes = True
    try:
      return await self.save_done() and await self.may_close()
    finally:
      self.closes = False

  async def may_close(self):
    if not self.unsaved():
      return True
    if not await confirm("Unsaved changes", f"{os.path.basename(self.path)}{self.elsewhere()} has unsaved changes. Close the subtab and "
                         "lose them?", "Close"):
      return False
    self.editing = False
    self.say_unsaved()
    return True

  async def edit_outside(self):
    """Edit outside: your own editor on the file, in a shell of this browser's (its subtab); the poll checks it again
    once it is saved"""
    from .shells import open_in
    if self.unsaved():
      tell("save or revert your changes first", "warning", self.caption())
      return
    if not await self.leave_editing():
      return
    await open_in(self.panel, sv.editor_args(self.path), f"Edit · {os.path.basename(self.path)}")

  # ---- test, submit
  def test(self):
    """Test: sbatch --test-only (would Slurm accept it, and when would it start?)"""
    if self.unsaved():
      tell("save first (Save): Test uses the file", "warning", self.caption())
      return
    if not reachable(self.panel):
      return
    self.show_status_parts([("sbatch --test-only …", "dim")])
    path, caption = self.path, self.caption()
    def done(answer):
      if answer is None:
        return
      ok, said = answer
      tell(said, "information" if ok else "error", f"{sv.TEST_TITLE} · {caption}" if caption else sv.TEST_TITLE, 12)
      if not self.box.is_deleted:
        self.show_status((f" · {said}", "green" if ok else "red"))
    remote.in_background(self.results, lambda: sv.test_script(path), done, group="test", connection=self.connection())

  async def submit_pressed(self):
    """Submit…: the sbatch command to edit (after naming the errors found), its array range; then sbatch in the
    script's directory, and the tab's job list loaded again"""
    if self.unsaved():
      tell("save first (Save): Submit uses the file", "warning", self.caption())
      return
    done = self.first_shown and not self.typed_on # (else the findings are of the text before, or there are none yet)
    problems, script_array, uses_task_id, errors = sv.submit_question(self.findings if done else None, self.ctx if done else None, self.text,
                                                                      self.lacks, self.partly)
    args = await submit_dialog(self.path, problems, script_array, uses_task_id, errors)
    if not args or not reachable(self.panel):
      return
    path, uid, core, caption = self.path, self.uid, self.core, self.caption()
    res = await self.submit_work(lambda: sv.submit(path, args))
    if res is None:
      return
    message, severity = sv.submitted_text(res, args)
    tell(message, severity, caption, 12 if severity == "error" else 6)
    if severity != "error" and core.cluster(uid) is not None:
      await core.reload(uid)

  def submit_work(self, work):
    from .job_actions import in_worker
    return in_worker(self.results, self.connection(), work, "submit", "submit", exclusive=False)

  async def fixed_copy(self):
    """Fixed copy…: the fixes that are safe to make, as a diff; Write writes the copy next to the script and opens it"""
    from ..checks import fixes
    if self.ctx is None or self.ctx.script is None:
      return
    if self.lacks:
      tell(sv.cannot_copy(self.path, self.lacks), "warning", self.caption(), 10)
      return
    text = self.current_text()
    new, done = fixes.apply_fixes(text, self.findings)
    if not done:
      tell("none of the findings can be fixed automatically: see How to fix in each", caption=self.caption(), timeout=6)
      return
    target = fixes.fixed_name(self.path)
    if await fix_preview(self.path, target, text, new, done) and reachable(self.panel):
      write_fixed_copy(self.panel, target, new)


def write_fixed_copy(panel, target, text):
  """Write the copy (target, or target with a number if it exists) and open it in the script view (the TUI's
  write_fixed_copy)"""
  from ..checks import fixes
  from .files import scheduler
  cluster = panel.view.core.cluster(panel.uid)
  caption = cluster.name if cluster is not None else None
  def written(path):
    if path:
      toast(f"wrote {path}", timeout=5000, caption=caption)
      panel.open_path(path)
  remote.in_background(scheduler(panel), lambda: fixes.write_copy(target, text), written, group="write",
                       connection=connection(panel))


async def submit_dialog(path, problems, script_array="", uses_task_id=True, errors=False):
  """Submit's dialog (the TUI's SubmitScriptScreen): the sbatch command, editable, and an array range (empty: as the
  script says) that writes its --array option -> the argv to run, or None"""
  from nicegui import ui
  from .job_actions import STYLES
  def array_changed():
    args, parts = sv.submit_array(sv.command_of(command.value), path, array.value, script_array, uses_task_id)
    note.clear()
    with note:
      for text, style in parts:
        ui.label(text).classes(STYLES.get(style, "")).style("display: inline; white-space: pre-wrap")
    if args is not None and sv.command_of(command.value) != args: # (only when it changes: the user's line breaks stay)
      command.value = shlex.join(args)
  def submit():
    args, why = sv.submit_command(command.value)
    if why:
      tell(why, "error")
      return
    dialog.submit(args)
  with asking() as dialog, ui.card().classes("w-full max-w-4xl"):
    help_corner("SubmitScriptScreen")
    ui.label(f"Submit {os.path.basename(path)}").classes("text-weight-bold")
    ui.label(sv.submit_intro(path, problems))
    array = ui.input(sv.ARRAY_LABEL, value=script_array or "", placeholder=sv.ARRAY_PLACEHOLDER).props("dense").classes("w-72") \
      .tooltip(sv.ARRAY_TIP)
    note = ui.element("div").classes("w-full")
    command = command_editor(shlex.join(["sbatch", path]))
    buttons(dialog, "Submit", submit).props(f"color={'negative' if errors else 'primary'}")
  array_changed()
  array.on_value_change(lambda _: array_changed())
  return await answer_of(dialog)
