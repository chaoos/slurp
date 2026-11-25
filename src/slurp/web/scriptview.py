"""A batch script in a browser (a subtab of the tab's panel): the TUI's script view (ui/screens/script.py;
slurp/scriptview.py decides what it checks, runs and says). The script with the findings of the checks, as they come
(its text, then the script, its paths and programs, then the quota and its environment), its lines marked by them;
Check, Explain, Edit in place (checked as you type), Save, Done, Reload, Edit outside (in a shell of this browser's),
Test, Fixed copy…, Submit…, Rule catalogue. Remote work runs in workers bound to the tab's connection (never the TUI's
tab); a change of the file is seen by itself and checked again.

Unsaved edits: Done, Reload and closing the subtab ask first, as the TUI's Esc, Reload and closing do; leaving the page
(a reload, closing the browser's tab) asks the browser's own question, as quitting the TUI asks."""

import os
import shlex

from .. import findings
from .. import scriptview as sv
from ..cluster import remote
from .files import connection, reachable
from .findings_list import FindingsList, fix_preview, mark_lines, show_parts
from .job_actions import answer_of, asking, buttons, command_editor, sym, tell

STATUS = "q-px-xs"
# (the browser asks before a page with unsaved edits goes: a reload, closing its tab; its own words)
UNSAVED_JS = """(() => { const u = window.slurpUnsaved = window.slurpUnsaved || new Set();
  if (!window.slurpUnsavedAsks) { window.slurpUnsavedAsks = true;
    window.addEventListener('beforeunload', (e) => { if (u.size) { e.preventDefault(); e.returnValue = ''; } }); }
  if (%s) u.add(%s); else u.delete(%s); })()"""


async def confirm(title, message, label, color="negative"):
  """A question (the TUI's ConfirmScreen): No, or the button that confirms -> whether it was confirmed"""
  from nicegui import ui
  with asking() as dialog, ui.card().classes("w-full max-w-2xl"):
    ui.label(title).classes("text-weight-bold")
    ui.label(message).style("white-space: pre-wrap")
    with ui.row().classes("w-full justify-end gap-2"):
      ui.button("No", on_click=lambda: dialog.submit(False)).props("flat no-caps")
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
    self.ctx = None         # the last check's context
    self.findings = []
    self.explaining = False
    self.mtime = None
    self.editing = False
    self.saved_text = ""    # the text as it is in the file (while editing)
    self.first_shown = False
    self.told_changed = False
    self.at_line = None     # the line a finding went to (outlined)
    self.running = None     # the check that runs (its results; an older one's are dropped)
    self.live_timer = None
    self.setting = False    # the editor's text is set here, not typed
    self.rules = None
    self.unsaved_said = False
    self.outer = box
    with box:
      self.box = ui.column().classes("w-full gap-2")
    self.scheduler = PageScheduler(self.client, self.box)
    self.results = PageScheduler(self.client) # (what Submit and Test answer: said also once the subtab is closed)
    with self.box:
      with ui.row().classes("items-center gap-2 w-full") as self.bar:
        def button(label, on_click, tooltip=None, **kw):
          b = ui.button(label, on_click=on_click, **kw).props("no-caps dense")
          return b.tooltip(tooltip) if tooltip else b
        button(sym("check", "Check"), self.check,
               "all checks: the script, its paths, programs and quota on the cluster, then its environment (its module loads "
               "and sources replayed after a fresh login, the programs' libraries)")
        self.explain_button = button(sym("explain", "Explain"), self.explain, "what Slurm makes of each #SBATCH line")
        self.edit_button = button(sym("edit", "Edit"), self.edit, "edit it here, checked as you type; Save writes it")
        self.save_button = button("Save", self.save, "write it to the file and check it fully", color="positive")
        self.done_button = button("Done", self.done, "stop editing")
        button(sym("reload", "Reload"), self.reload_pressed,
               "read the script from the file again (while editing: into the editor, after asking if there are unsaved "
               "changes)")
        button("Edit outside", self.edit_outside,
               "open it in your own editor ($VISUAL / $EDITOR), in a shell of this browser's; checked again when saved")
        button(sym("test", "Test"), self.test, "sbatch --test-only: would Slurm accept it, and when would it start?")
        button("Fixed copy…", self.fixed_copy, "the fixes that are safe to make, in a copy of the script")
        button(sym("submit", "Submit…"), self.submit_pressed, color="primary")
        button("Rule catalogue", lambda: self.catalogue(""))
      self.status = ui.element("div").classes(f"w-full {STATUS}")
      self.editor = ui.codemirror("", language="Shell", on_change=self.typed).classes("w-full")
      self.editor.disable()
      self.found = FindingsList(self.catalogue, self.copy, self.mute, self.go_to_line, self.mute_in_script)
      ui.timer(sv.POLL, self.poll) # (in its box: it ends with the subtab)
    self.show_buttons()
    self.show_status_parts([(path, "bold"), (" · checking …", "dim")])
    guard_closing(panel)
    self.check()

  # ---- the tab (as the job view's: the Catalogue asks these)
  def cluster(self):
    return self.core.cluster(self.uid)

  def connection(self):
    return connection(self.panel)

  def caption(self):
    cluster = self.cluster()
    return cluster.name if cluster is not None else None

  # ---- checking
  def check(self):
    """All checks: first those of the script, its paths and programs (shown at once), then the quota and its
    environment (the setup replayed on the login node after a fresh login: seconds), added when done. While editing:
    the edited text, saved or not"""
    if not reachable(self.panel):
      return
    self.busy("checking the script …")
    self.first_shown = False # (until the findings of this check's first part are shown)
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

  def text_read(self, text):
    """The file's text, read: shown at once (the checks follow)"""
    if self.editing:
      return # (the editor has the user's text; the check takes the file's when it is done)
    self.text = text
    if not self.explaining or self.ctx is None:
      self.show_text()

  def checking(self, what):
    """The step of the check that runs now (in the summary, and in the status until the first findings)"""
    if not self.first_shown:
      self.busy(f"checking the script: {what} …")
    else: # (the findings of the script and its paths are there: the step after them, in their note)
      unsaved = " of the edited, unsaved version" if self.unsaved() else ""
      self.found.show_summary(findings.summary_parts(self.findings, f"(checks{unsaved}; checking {what} …)"))
    if self.ctx is None:
      self.show_status_parts([(self.path, "bold"), (f" · checking: {what} …", "dim")])

  def checked(self, found, ctx, mtime, environment_follows=False):
    if self.editing and ctx.script is not None and ctx.script.text != self.saved_text:
      # the edited text was checked: the file (its text, time) stays as it is
      if ctx.script.text != self.current_text():
        return # (typed on meanwhile: the as-you-type check follows)
      self.findings, self.ctx = found, ctx
    else:
      self.findings, self.ctx, self.mtime = found, ctx, mtime
      self.text = ctx.script.text if ctx.script else ""
      if self.editing:
        self.saved_text = self.text
      else:
        self.show_text()
    unsaved = " of the edited, unsaved version" if self.unsaved() else ""
    self.first_shown = True
    self.show_findings(f"(checks{unsaved}; the quota and the environment on the login node follow …)" if environment_follows
                       else f"(checks{unsaved})" if unsaved else "")

  def environment_checked(self, found, ctx):
    if ctx is not self.ctx or (self.editing and self.current_text() != ctx.script.text):
      return # (a newer check, or typed on meanwhile)
    self.findings = found
    self.show_findings("(checks of the edited, unsaved version)" if self.unsaved() else "")

  def show_findings(self, note):
    self.found.show_summary(findings.summary_parts(self.findings, note))
    self.found.show(self.findings, lines=True)
    self.mark()
    self.show_status()

  def mark(self):
    mark_lines(self.editor, self.findings, self.at_line)

  # ---- what it shows
  def show_status_parts(self, parts):
    self.status.clear()
    with self.status:
      show_parts(parts)

  def show_status(self, said=None):
    """The path, the summary of the findings (Explain on), while editing whether it is modified; said: what Test said"""
    parts = [(self.path, "bold")]
    if said is not None:
      parts.append(said)
    else:
      parts.append((f" · {sv.status_summary(self.findings)}" + (" · Explain on" if self.explaining else ""), ""))
      if self.editing:
        dirty = self.current_text() != self.saved_text
        parts.append((" · editing" + (" · modified" if dirty else ""), "bold yellow" if dirty else "bold"))
        parts.append((" · Save writes it, Done stops editing, Ctrl+Z undoes", "dim"))
    self.show_status_parts(parts)
    self.say_unsaved()

  def show_buttons(self):
    """Save and Done while editing; Edit and Explain while not"""
    self.save_button.visible = self.done_button.visible = self.editing
    self.edit_button.visible = self.explain_button.visible = not self.editing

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
    self.editor.style(f"height: min(60vh, {max(text.count(chr(10)) + 3, 8) * 1.5 + 1:.1f}em)")

  def show_text(self):
    from ..checks import engine as checks
    self.set_editor(checks.explained_text(self.ctx) if self.explaining and self.ctx else self.text)
    self.mark()

  def go_to_line(self, line):
    """A finding's line: the script scrolled there, the line outlined"""
    self.at_line = line
    self.mark()
    self.editor.reveal_line(line)

  def poll(self):
    """Check again when the file changed (e.g. saved in an editor); while editing, said once"""
    if self.mtime is None or not (self.outer.visible and self.panel.box.visible) or not self.connected():
      return
    path = self.path
    def compare(mtime):
      if mtime is None or mtime == self.mtime:
        return
      if self.editing: # (not under the user's edits: Save asks before it overwrites)
        if not self.told_changed:
          self.told_changed = True
          tell("the file was changed on disk while you edit it: Save asks before it overwrites, Reload loads it",
               "warning", self.caption(), 8)
        return
      self.mtime = mtime
      self.check()
    remote.in_background(self.scheduler, lambda: sv.mtime(path), compare, group="poll", connection=self.connection())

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
      self.checked(self.findings, self.ctx, self.mtime)

  def catalogue(self, rule_id=""):
    """The rule catalogue (at a rule): the job view's dialog, made once"""
    from .job_checks import Catalogue
    if self.rules is None or self.rules.dialog.is_deleted:
      with self.bar:
        self.rules = Catalogue(self)
    self.rules.open(rule_id)

  async def copy(self, f):
    from .clipboard import copy_text
    await copy_text(f.snippet, f"the fix for {f.rule.id}", self.caption(), self.box)

  async def mute(self, f):
    """Mute … everywhere: the rule into the config (the app's), then the script checked again"""
    from nicegui import ui
    await self.core.mute_rule(f.rule.id)
    ui.notify(findings.MUTED.format(f.rule.id), timeout=6000, caption=self.caption())
    self.check()

  def mute_in_script(self, f):
    """Mute … in this script: # slurp: ignore <id> in the script; while editing, in the editor (checked as typed)"""
    text = sv.muted_text(self.current_text(), f.rule.id)
    if self.editing:
      self.set_editor(text)
      self.typed(None)
      return
    if not reachable(self.panel):
      return
    path = self.path
    def written(ok):
      if ok:
        self.check()
    remote.in_background(self.scheduler, lambda: sv.write_script(path, text) or True, written, group="write",
                         connection=self.connection())

  # ---- edit: in place, checked as you type
  def edit(self):
    if self.editing or self.ctx is None:
      return
    self.editing, self.explaining = True, False
    self.saved_text = self.text
    self.told_changed = False
    self.set_editor(self.text)
    self.editor.enable()
    self.show_buttons()
    self.show_status()

  def typed(self, _):
    """A change in the editor: the status says modified, the checks as typed follow when the typing pauses"""
    if self.setting or not self.editing:
      return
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
    files' contents and the quota are checked on Save)"""
    self.live_timer = None
    if not self.editing or self.ctx is None or not self.connected():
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
    """The browser asks before the page goes while there are unsaved edits (told when that changes)"""
    from nicegui import ui
    unsaved = self.unsaved()
    if unsaved != self.unsaved_said:
      self.unsaved_said = unsaved
      key = repr(str(id(self)))
      ui.run_javascript(UNSAVED_JS % ("true" if unsaved else "false", key, key))

  async def save(self):
    """Save: the edited text into the file (asking first if something else changed it meanwhile), then the full check"""
    if not self.editing or not reachable(self.panel):
      return
    text, expected, path = self.current_text(), self.mtime, self.path
    mtime = await self.work(lambda: sv.mtime(path), "save", "saving")
    if expected is not None and mtime is not None and mtime != expected:
      if not await confirm("The file changed on disk", f"{path} was changed by something else since you opened it. "
                           "Overwrite it with your version?", "Overwrite"):
        return
    self.write(text)

  def write(self, text):
    path = self.path
    def written(mtime):
      self.saved_text = self.text = text
      self.mtime = mtime
      self.told_changed = False
      tell(f"saved {os.path.basename(path)}", caption=self.caption(), timeout=3)
      self.show_status()
      self.check() # (the full check: files on the cluster, quota)
    remote.in_background(self.scheduler, lambda: sv.write_script(path, text), written, group="save",
                         connection=self.connection())

  def work(self, work, group, name):
    """work() in a worker bound to the tab -> an awaitable of its result (None: it failed, said on the page)"""
    from .job_actions import in_worker
    return in_worker(self.scheduler, self.connection(), work, group, name, exclusive=False)

  async def reload_pressed(self):
    """Reload: the script from the file again (changed outside, or to drop the edits): while editing into the editor,
    which stays editable, after asking if there are unsaved changes; then checked"""
    if self.unsaved() and not await confirm("Reload from the file?", "Your unsaved changes are lost; the script is read "
                                             "from the file again.", "Reload"):
      return
    self.reload()

  def reload(self):
    if not reachable(self.panel):
      return
    path = self.path
    def loaded(result):
      if result is None: # (it cannot be read: the error is shown)
        return
      text, mtime = result
      self.mtime, self.told_changed = mtime, False
      if self.editing:
        self.saved_text = self.text = text
        self.set_editor(text)
        self.show_status()
      else: # (shown at once: the checks follow)
        self.text_read(text)
      self.check()
      tell(f"reloaded {os.path.basename(path)}", caption=self.caption(), timeout=3)
    remote.in_background(self.scheduler, lambda: sv.read_script(path), loaded, group="reload", name=f"reading {path}",
                         connection=self.connection())

  async def done(self):
    """Done: stop editing (asking first if there are unsaved changes)"""
    await self.leave_editing()

  async def leave_editing(self):
    """Stop editing, asking first if there are unsaved changes -> whether it stopped"""
    if not self.editing:
      return True
    if self.current_text() == self.saved_text:
      self.stop_editing()
      return True
    if not await confirm("Unsaved changes", "Leave without saving? Your changes are lost (Save writes them).", "Discard"):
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
    if not self.unsaved():
      return True
    if not await confirm("Unsaved changes", f"{os.path.basename(self.path)} has unsaved changes. Close the subtab and lose "
                         "them?", "Close"):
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
    if self.editing:
      self.stop_editing()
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
    problems, script_array, uses_task_id, errors = sv.submit_question(self.findings, self.ctx, self.text)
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
  from nicegui import ui
  from ..checks import fixes
  from .files import scheduler
  cluster = panel.view.core.cluster(panel.uid)
  caption = cluster.name if cluster is not None else None
  def written(path):
    if path:
      ui.notify(f"wrote {path}", timeout=5000, caption=caption)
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
    ui.label(f"Submit {os.path.basename(path)}").classes("text-weight-bold")
    ui.label(sv.submit_intro(path, problems))
    array = ui.input(sv.ARRAY_LABEL, value=script_array, placeholder=sv.ARRAY_PLACEHOLDER).props("dense").classes("w-72") \
      .tooltip(sv.ARRAY_TIP)
    note = ui.element("div").classes("w-full")
    command = command_editor(shlex.join(["sbatch", path]))
    buttons(dialog, "Submit", submit).props(f"color={'negative' if errors else 'primary'}")
  array_changed()
  array.on_value_change(lambda _: array_changed())
  return await answer_of(dialog)


def guard_closing(panel):
  """The panel's subtabs ask their view before they close (✕): a view with closing() (a coroutine -> whether it may)
  decides; the others close at once"""
  if getattr(panel, "closing_guarded", False):
    return
  panel.closing_guarded = True
  close = panel.close_view # (the panel's own)
  def close_view(name):
    from nicegui import background_tasks
    view = panel.views.get(name, (None, None, None))[2]
    if getattr(view, "closing", None) is None:
      close(name)
      return
    async def ask():
      if await view.closing():
        close(name)
    background_tasks.create(ask(), name="closing a subtab", context=panel.view.client)
  panel.close_view = close_view
