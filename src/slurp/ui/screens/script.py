"""The script view: a batch script with the findings of the checks, Explain, Edit (in place, checked
as you type), Test, Submit"""

import os
import subprocess

from rich.text import Text
from textual import on
from textual.app import SuspendNotSupported
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Static, TextArea
from ...resources import icons
from textual.worker import get_current_worker

from ... import scriptview
from ...checks import engine as checks
from ...cluster.remote import cluster_work, conn, in_background, scheduler_of
from .base import SplitScreen
from ..widgets import crumb_title
from .dialogs import ConfirmScreen
from .files import register_file_view
from ...files import is_job_script # noqa: F401 (also the TUI's name)
from .checks import FindingsView
from ..workers import look

def open_job_script(app, crumbs, path, bases=(), env=None):
  """(runs in a worker)"""
  return lambda: app.open_window(ScriptScreen([*crumbs, os.path.basename(path)], path))

BREAKS = "\v\f\x1c\x1d\x1e\x85\u2028\u2029" # what the editor (Textual's TextArea) makes line breaks of

class ScriptScreen(SplitScreen):
  icon_name = "script" # (of its subtab)
  SHOW_BACK = True
  BINDINGS = [
    Binding("escape", "back", "Back", priority=True), # (also from the editor, which would keep Esc)
    Binding("r", "recheck", "Check"),
    Binding("x", "explain", "Explain"),
    Binding("e", "edit", "Edit"),
    Binding("ctrl+s", "save", "Save", priority=True),
    Binding("ctrl+r", "reload", "Reload", priority=True),
  ]
  DEFAULT_CSS = """
  #script-bar { height: auto; }
  #script-bar Button { margin-right: 1; }
  #script-status { height: auto; padding: 0 1; }
  #script-text { height: 1fr; }
  #script-findings { height: 45%; border-top: solid $panel-lighten-2; padding: 0 1; }
  ScriptScreen.-editing #script-text { border: round $accent; }
  ScriptScreen #sc-save, ScriptScreen #sc-done { display: none; }
  ScriptScreen.-editing #sc-save, ScriptScreen.-editing #sc-done { display: block; }
  ScriptScreen.-editing #sc-edit, ScriptScreen.-editing #sc-explain { display: none; }
  """
  LIVE_DELAY = scriptview.LIVE_DELAY # seconds after the last change until the script is checked as typed

  def __init__(self, crumbs, path):
    super().__init__()
    self.crumbs, self.path = crumbs, path
    self.text = ""
    self.lacks = ""        # why that is not all that is in the file (it is not edited then, nor copied)
    self.ctx = None
    self.findings = []
    self.explaining = False
    self.partly = False    # the findings are not of all checks: their last part follows
    self.typed_on = False  # typed since the last full check began: another follows (once the text is the file's again, at Done, after Save)
    self.mtime = None      # the text's time
    self.seen = None       # the file's, when the check that runs, or ran last, is the poll's
    self.editing = False
    self.saved_text = ""   # the text as it is in the file (while editing)
    self.known_text = ""   # the editor's as it was put there, or typed, or as the last full check has it: a change to it is none
    self.live_timer = None
    self.first_shown = False
    self.saving = False    # Save is under way: the file may have its new time, which is not known here yet (another Save, and the poll,
                           # held that for a change by something else)
    self.save_again = False # Save was pressed once more meanwhile
    self.leaving = None    # what follows once it is done (after_save): Done, or the ✕ of the subtab, was pressed meanwhile
    self.reloading = None  # the Reload that runs (an older one's text is dropped)

  def compose_left(self):
    with Horizontal(id="script-bar"):
      yield Button(icons.label("check", "Check"), id="sc-check", compact=True,
                   tooltip="all checks: the script, its paths, programs and quota on the cluster, then its environment "
                           "(its module loads and sources replayed after a fresh login, the programs' libraries) (r)")
      yield Button(icons.label("explain", "Explain"), id="sc-explain", compact=True, tooltip="what Slurm makes of each #SBATCH line (x)")
      yield Button(icons.label("edit", "Edit"), id="sc-edit", compact=True, tooltip="edit it here, checked as you type; Ctrl+S saves (e)")
      yield Button("Save", id="sc-save", compact=True, variant="success", tooltip="write it to the file and check it fully (Ctrl+S)")
      yield Button("Done", id="sc-done", compact=True, tooltip="stop editing (Esc)")
      yield Button(icons.label("reload", "Reload"), id="sc-reload", compact=True,
                   tooltip="read the script from the file again (while editing: into the editor, after asking if "
                           "there are unsaved changes) (Ctrl+R)")
      yield Button("Edit outside", id="sc-edit-outside", compact=True,
                   tooltip="open it in your own editor ($VISUAL / $EDITOR, in the terminal); checked again when saved")
      yield Button(icons.label("test", "Test"), id="sc-test", compact=True, tooltip="sbatch --test-only: would Slurm accept it, and when would it start?")
      yield Button("Fixed copy…", id="sc-fix", compact=True, tooltip="the fixes that are safe to make, in a copy of the script")
      yield Button(icons.label("submit", "Submit…"), id="sc-submit", compact=True, variant="primary")
      yield Button("Rule catalogue", id="sc-catalogue", compact=True)
    yield Static(Text("checking …", style="dim"), id="script-status")
    yield TextArea(id="script-text", read_only=True, show_line_numbers=True, soft_wrap=False, language="bash",
                   tab_behavior="indent")
    with VerticalScroll(id="script-findings"):
      yield FindingsView(id="sc-findings", line_buttons=True)

  def on_mount(self):
    self.sub_title = crumb_title(self.crumbs)
    self.check()
    self.set_interval(scriptview.POLL, look(self, self.poll))

  # ---- checking
  def check(self):
    """All checks: first those of the script, its paths and the quota (shown at once), then its environment (the setup
    replayed on the login node after a fresh login: seconds), added when done"""
    self.query_one("#sc-findings", FindingsView).busy(Text("checking the script …", style="dim"))
    self.first_shown, self.seen, self.typed_on = False, None, False # (until the findings of this check's first phase are shown)
    if self.live_timer is not None: # (this check covers what the as-you-type one would)
      self.live_timer.stop()
      self.live_timer = None
    self.check_worker(self.current_text() if self.editing else None)
    if self.editing: # (a click on Check does not end the typing)
      self.known_text = self.current_text()
      self.query_one("#script-text", TextArea).focus()

  @cluster_work("check")
  def check_worker(self, text=None):
    """text: the edited version (while editing: checked as it is, saved or not), else the file. The file's text is
    shown as soon as it is read; then the checks of the script and its paths; then the quota and its environment
    (each step said while it runs: on a slow cluster one may take long, the text is there meanwhile)"""
    worker = get_current_worker()
    def progress(what):
      if not worker.is_cancelled:
        self.app.call_from_thread(self.checking, what)
    shows = {"text": self.text_read, "checked": self.checked, "environment": self.environment_checked}
    for kind, *result in scriptview.check_steps(self.path, text, self.mtime, progress):
      if worker.is_cancelled:
        return
      self.app.call_from_thread(shows[kind], *result)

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

  def show_findings(self, note):
    view = self.query_one("#sc-findings", FindingsView)
    view.show(self.findings, scriptview.findings_note(note, self.lacks))
    if self.lacks and not self.text: # (it could not be read: it has no problems, nor none)
      view.busy(Text(self.lacks, style="bold yellow"))

  def checking(self, what):
    """The step of the check that runs now (said under the findings, and in the status until the first findings)"""
    if not self.first_shown:
      self.query_one("#sc-findings", FindingsView).busy(Text(f"checking the script: {what} …", style="dim"))
    else: # (the findings of the script and its paths are there: the step after them, in their note)
      unsaved = " of the edited, unsaved version" if self.unsaved() else ""
      self.show_findings(f"(checks{unsaved}; checking {what} …)")
    if self.ctx is None:
      self.query_one("#script-status", Static).update(Text.assemble((self.path, "bold"), (f" · checking: {what} …", "dim")))

  def environment_checked(self, findings, ctx):
    if ctx is not self.ctx or (self.editing and self.current_text() != ctx.script.text):
      return # (a newer check, or typed on meanwhile)
    self.findings, self.partly = findings, False
    self.show_findings("(checks of the edited, unsaved version)" if self.unsaved() else "")
    self.show_status()

  def checked(self, findings, ctx, mtime, environment_follows=False):
    text = ctx.script.text if ctx.script else "" # (none: an empty one)
    if self.editing and text != self.saved_text:
      # the edited text was checked: the file (its text, time) stays as it is
      if text != self.current_text():
        return # (typed on meanwhile: the as-you-type check follows)
      self.findings, self.ctx = findings, ctx
    else:
      self.findings, self.ctx, self.mtime = findings, ctx, mtime
      self.text = text
      if self.editing:
        self.saved_text = self.text
      else:
        self.show_text()
    unsaved = " of the edited, unsaved version" if self.unsaved() else ""
    self.first_shown, self.partly = True, environment_follows
    self.show_findings(f"(checks{unsaved}; the quota and the environment on the login node follow …)" if environment_follows
                       else f"(checks{unsaved})" if unsaved else "")
    self.show_status()

  def show_status(self):
    findings = self.findings
    status = Text(self.path, style="bold")
    if self.text or not self.lacks: # (a script that could not be read has no problems that were found, nor none)
      status.append(f" · {scriptview.status_summary(findings)}" + (" · Explain on" if self.explaining else ""))
    if self.lacks:
      status.append(f" · {self.lacks}", style="bold yellow")
    if self.editing:
      dirty = self.current_text() != self.saved_text
      status.append(" · editing" + (" · modified" if dirty else ""), style="bold yellow" if dirty else "bold")
      status.append(" · Ctrl+S saves, Esc stops editing, Ctrl+Z undoes", style="dim")
    self.query_one("#script-status", Static).update(status)

  def current_text(self):
    return self.query_one("#script-text", TextArea).text if self.editing else self.text

  def show_text(self):
    area = self.query_one("#script-text", TextArea)
    text = checks.explained_text(self.ctx) if self.explaining and self.ctx else self.text
    pos = area.cursor_location
    area.load_text(text.replace("\r", ""))
    try:
      area.cursor_location = pos
    except Exception:
      pass

  def go_to_line(self, line):
    area = self.query_one("#script-text", TextArea)
    from textual.widgets.text_area import Selection
    row = max(line - 1, 0)
    length = len(area.document.get_line(row)) if row < area.document.line_count else 0
    area.selection = Selection((row, 0), (row, length))
    area.scroll_cursor_visible(center=True)
    area.focus()

  polling = False

  def poll(self):
    """Check again when the file changed (e.g. saved in an editor). One look at a time: on a tab that logs in again each waited for that, in
    a thread of its own, until all threads of slurp's did"""
    if self.ctx is None or self.polling:
      return
    was = self.mtime
    def stat():
      return scriptview.mtime(self.path)
    def compare(mtime):
      self.polling = False
      if self.mtime != was or self.saving: # (it was read or saved since this was asked: the next look)
        return
      if mtime is not None and mtime != was:
        if self.editing: # (not under the user's edits: Save asks before it overwrites)
          if was is not None and not getattr(self, "told_changed", False): # (None: it could not be asked, it may be that of the last Save)
            self.told_changed = True
            self.notify("the file was changed on disk while you edit it: Save asks before it overwrites, Reload loads it",
                        severity="warning", timeout=8)
          return
        if mtime != self.seen: # (it is not being read already)
          self.check()
          self.seen = mtime # (the text's time once its text is there: an edit that begins before that is of the old one)
    self.polling = True
    in_background(self, stat, compare, group="poll")

  def action_recheck(self):
    self.check()

  @on(Button.Pressed, "#sc-check")
  def check_pressed(self, event):
    event.stop()
    self.check()

  @on(Button.Pressed, "#sc-explain")
  def action_explain(self, event=None):
    if self.editing:
      return
    self.explaining = not self.explaining
    self.show_text()
    if self.ctx:
      self.show_status()

  @on(Button.Pressed, "#sc-catalogue")
  def catalogue_pressed(self, event):
    event.stop()
    self.app.action_rule_catalogue("")

  # ---- edit: in place, checked as you type
  def not_editable(self, text, lacks):
    """Why a script is not edited here ("": it is): Save would write only what is shown of it, or line breaks in the middle of
    a line (the rest of a comment was a command then)"""
    lacks = lacks or ("it has characters that the editor here would make line breaks of (a form feed, U+2028 …)" if any(c in text for c in BREAKS) else "")
    return lacks and scriptview.cannot_change(self.path, lacks)

  @on(Button.Pressed, "#sc-edit")
  def action_edit(self, event=None):
    if self.editing or self.ctx is None:
      return
    if why := self.not_editable(self.text, self.lacks):
      self.notify(why, severity="warning", timeout=10)
      return
    self.editing, self.explaining = True, False
    self.saved_text, self.known_text = self.text, self.text.replace("\r", "")
    self.told_changed = False
    area = self.query_one("#script-text", TextArea)
    pos = area.cursor_location
    area.load_text(self.text.replace("\r", ""))
    try:
      area.cursor_location = pos
    except Exception:
      pass
    area.read_only = False
    self.add_class("-editing")
    area.focus()
    self.show_status()

  @on(TextArea.Changed, "#script-text")
  def text_changed(self, event):
    if not self.editing or self.current_text() == self.known_text: # (Edit and Reload put it there, or a check has it already)
      return
    self.known_text, self.typed_on = self.current_text(), True
    self.app.workers.cancel_group(self, "check") # (a full check that runs is of a text that is no more: its words stayed for good over
    scheduler_of(self).cancel_group("check")     # what is found as you type)
    self.show_status()
    if self.live_timer is not None:
      self.live_timer.stop()
    self.live_timer = self.set_timer(self.LIVE_DELAY, self.live_check)

  def typed_since(self):
    """Typed since the last full check began. The editor says so in a message of its own, which may come after Esc: what was typed, checked
    and taken back was shown as the file's then"""
    return self.typed_on or self.editing and self.current_text() != self.known_text

  def live_check(self):
    """The checks of the script as typed: the text itself (files on the cluster and the quota are checked on Save); all of them once it is
    the file's again"""
    self.live_timer = None
    if not self.editing or self.ctx is None:
      return
    text = self.current_text()
    if text == self.saved_text:
      self.check()
      return
    self.findings, ctx = scriptview.typed_checks(text, self.path, self.ctx)
    self.query_one("#sc-findings", FindingsView).show(self.findings, "(as you type; checking the paths on the cluster …)")
    self.show_status()
    self.probe_worker(text, ctx)

  @cluster_work("live-probe")
  def probe_worker(self, text, ctx):
    """The paths, directories and programs of the script as typed, on the cluster (one round trip)"""
    findings = scriptview.probe_typed(ctx)
    if not get_current_worker().is_cancelled:
      self.app.call_from_thread(self.probed, text, findings)

  def probed(self, text, findings):
    if not self.editing or self.current_text() != text: # (typed on meanwhile: a newer check follows)
      return
    self.findings = findings
    self.query_one("#sc-findings", FindingsView).show(findings, "(as you type, with the paths on the cluster)")
    self.show_status()

  @on(Button.Pressed, "#sc-save")
  def action_save(self, event=None):
    """One at a time: pressed again meanwhile, what was typed since is saved after it"""
    if not self.editing:
      return
    self.save_again = self.saving
    if not self.saving:
      self.save()

  def save(self):
    text, expected, known = self.current_text(), self.mtime, self.saved_text
    def look():
      return (scriptview.changed_since(self.path, expected, known),) # (None: it failed, said)
    def compare(result):
      if result is None:
        self.saving = False
        self.leave_now(False)
      elif result[0]:
        self.saving, then, tab = False, self.leaving, self.app.tab_of(self)
        self.leave_now(False) # (no second question over this one)
        def answer(ok):
          if ok:
            self.write(text)
            if then is not None:
              self.after_save(then)
        self.app.push_screen(ConfirmScreen("The file changed on disk", f"{self.path}{self.app.elsewhere(tab)} was changed by something "
                                           "else since you opened it. Overwrite it with your version?", "Overwrite"), answer)
      else:
        self.write(text)
    self.saving = True
    in_background(self, look, compare, group="save")

  def write(self, text):
    def work():
      return (scriptview.write_script(self.path, text),) # (None: it failed, said; the edits stay unsaved)
    def written(result):
      self.saving = False
      if result is None:
        self.leave_now(False)
        return
      self.saved_text = self.text = text
      self.mtime = result[0]
      self.told_changed = False
      self.notify(f"saved {os.path.basename(self.path)}", timeout=3)
      self.show_status()
      self.check() # (the full check: files on the cluster, quota)
      if self.save_again and self.unsaved():
        self.save_again = False
        self.save()
      else:
        self.leave_now()
    self.saving = True
    in_background(self, work, written, group="save")

  @on(Button.Pressed, "#sc-reload")
  def action_reload(self, event=None):
    """The script from the file again (changed outside, or to drop the edits): while editing into the editor, which
    stays editable, after asking if there are unsaved changes; then checked"""
    if event is not None:
      event.stop()
    if not self.unsaved():
      if self.reloading is None: # (the second one took what the first had read for typed)
        self.reload()
      return
    self.app.push_screen(ConfirmScreen("Reload from the file?", "Your unsaved changes are lost; the script is read "
                                       "from the file again.", "Reload"), lambda ok: self.reload() if ok else None)

  def reload(self):
    was = self.current_text().replace("\r", ""), self.mtime # (the text as the editor has it)
    self.reloading = this = object()
    def read():
      return scriptview.read_script(self.path)
    def loaded(result):
      if self.reloading is not this: # (pressed again, after typing: what was typed is given up, that one follows)
        return
      self.reloading = None
      if result is None: # (it cannot be read: the error is shown)
        return
      if self.editing and (self.saving or (self.current_text(), self.mtime) != was): # (typed, or saved, while it was read)
        self.notify(scriptview.not_reloaded(self.path), severity="warning", timeout=8)
        return
      text, mtime, lacks = result
      self.mtime, self.told_changed = mtime, False
      if self.editing and (why := self.not_editable(text, lacks)): # (it is no longer one that is edited here)
        self.stop_editing()
        self.notify(why, severity="warning", timeout=10)
      if self.editing:
        self.saved_text = self.text = text
        self.known_text = text.replace("\r", "")
        area = self.query_one("#script-text", TextArea)
        pos = area.cursor_location
        area.load_text(text.replace("\r", ""))
        try:
          area.cursor_location = pos
        except Exception:
          pass
        area.focus()
      else: # (shown at once: the checks follow)
        self.text_read(text, mtime, lacks)
      self.check()
      self.notify(f"reloaded {os.path.basename(self.path)}", timeout=3)
    in_background(self, read, loaded, group="reload", name=f"reading {self.path}")

  @on(Button.Pressed, "#sc-done")
  def done_pressed(self, event):
    event.stop()
    self.leave_editing(lambda: None)

  def leave_editing(self, then, wait=True):
    """Stop editing (asking first if there are unsaved changes), then run then()"""
    if not self.editing:
      then()
      return
    if self.saving and wait:
      self.after_save(lambda: self.leave_editing(then, wait=False))
      return
    if self.current_text() == self.saved_text:
      typed = self.typed_since()
      self.stop_editing()
      if typed: # (and taken back: what was found is not of this text)
        self.check()
      then()
      return
    def answer(ok):
      if ok:
        self.stop_editing()
        self.check()
        then()
    where = self.app.elsewhere(self.app.tab_of(self))
    self.app.push_screen(ConfirmScreen("Unsaved changes", f"Leave {os.path.basename(self.path)}{where} without saving? Your changes are lost."
                                       if where else "Leave without saving? Your changes are lost (Ctrl+S saves).", "Discard"), answer)

  def after_save(self, then):
    """then() once the Save that is under way is done, at the latest in SAVE_TIME (it asks about changes that are on their way into the
    file). It does not follow if Save fails: that is said, and one stays"""
    if self.leaving is None:
      self.leave_timer = self.set_timer(scriptview.SAVE_TIME, self.leave_now)
    self.leaving = then

  def leave_now(self, go=True):
    then, self.leaving = self.leaving, None
    if then is not None:
      self.leave_timer.stop()
      if go:
        then()

  def stop_editing(self):
    self.editing = False
    if self.live_timer is not None:
      self.live_timer.stop()
      self.live_timer = None
    area = self.query_one("#script-text", TextArea)
    area.read_only = True
    self.remove_class("-editing")
    self.show_text()
    self.show_status()

  @on(Button.Pressed, "#sc-edit-outside")
  def edit_outside(self, event=None):
    if self.editing and self.current_text() != self.saved_text:
      self.notify("save or revert your changes first", severity="warning")
      return
    if self.editing:
      self.stop_editing()
    args = scriptview.editor_args(self.path)
    try:
      with self.app.suspend():
        subprocess.run(conn().command_argv(args, interactive=True) if conn() else args)
    except SuspendNotSupported:
      self.notify("cannot suspend the terminal here (in the browser): use Edit, or edit the file elsewhere; it is "
                  "checked again when saved", severity="warning")
    self.check()

  def unsaved(self):
    return self.editing and self.current_text() != self.saved_text

  # ---- test, submit
  @on(Button.Pressed, "#sc-test")
  def test_pressed(self, event):
    event.stop()
    if self.unsaved():
      self.notify("save first (Ctrl+S): Test uses the file", severity="warning")
      return
    self.query_one("#script-status", Static).update(Text("sbatch --test-only …", style="dim"))
    def test():
      return scriptview.test_script(self.path)
    def done(answer):
      ok, msg = answer
      self.notify(msg, title=scriptview.TEST_TITLE, severity="information" if ok else "error", timeout=12)
      status = Text(self.path, style="bold")
      status.append(f" · {msg}", style="green" if ok else "red")
      self.query_one("#script-status", Static).update(status)
    in_background(self, test, done, group="test")

  @on(Button.Pressed, "#sc-submit")
  def submit_pressed(self, event):
    event.stop()
    if self.unsaved():
      self.notify("save first (Ctrl+S): Submit uses the file", severity="warning")
      return
    done = self.first_shown and not self.typed_since() # (else the findings are of the text before, or there are none yet)
    problems, script_array, uses_task_id, errors = scriptview.submit_question(self.findings if done else None, self.ctx if done else None, self.text,
                                                                              self.lacks, self.partly)
    from .dialogs import SubmitScriptScreen
    self.app.push_screen(SubmitScriptScreen(self.path, problems, script_array, uses_task_id, errors=errors),
                         lambda args: self.submit(args) if args else None)

  def submit(self, args=None):
    """Run the sbatch command (the dialog's, edited or not) in the script's directory"""
    cluster = self.app.cluster
    args = args or ["sbatch", self.path]
    def run():
      return scriptview.submit(self.path, args)
    def done(res):
      message, severity = scriptview.submitted_text(res, args)
      if severity == "error":
        self.notify(message, severity="error", timeout=12)
        return
      self.notify(message, timeout=6)
      if cluster is self.app.cluster:
        self.app.reload_cluster(cluster)
    in_background(self, run, done, group="submit")

  def recheck(self):
    self.check()

  def mute_in_script(self, rule_id):
    """# slurp: ignore <id> after the #! line (or added to an existing ignore comment), in the file; while editing, in
    the editor"""
    if self.editing:
      text = scriptview.muted_text(self.current_text(), rule_id)
      area = self.query_one("#script-text", TextArea)
      pos = area.cursor_location
      area.load_text(text)
      try:
        area.cursor_location = (pos[0] + 1, pos[1]) if text.count("\n") > self.saved_text.count("\n") else pos
      except Exception:
        pass
      return
    def write():
      scriptview.mute_in_file(self.path, rule_id)
      return True
    in_background(self, write, lambda ok: self.check() if ok else None, group="write")

  @on(Button.Pressed, "#sc-fix")
  def fix_pressed(self, event):
    event.stop()
    if self.ctx is None or self.ctx.script is None:
      return
    if self.lacks:
      self.notify(scriptview.cannot_copy(self.path, self.lacks), severity="warning", timeout=10)
      return
    from ...checks.fixes import apply_fixes, fixed_name
    from .checks import FixPreviewScreen
    new, done = apply_fixes(self.current_text(), self.findings)
    if not done:
      self.notify("none of the findings can be fixed automatically: see How to fix in each", timeout=6)
      return
    target = fixed_name(self.path)
    def answer(ok):
      if ok:
        write_fixed_copy(self, target, new)
    self.app.push_screen(FixPreviewScreen(self.path, target, self.current_text(), new, done), answer)

  def action_back(self):
    """Esc: while editing, stop editing (asking about unsaved changes); else back"""
    if self.editing:
      self.leave_editing(lambda: None)
      return
    self.pop_back()

def write_fixed_copy(screen, target, text):
  """Write the copy (target, or target with a number if it exists) and open it in the script view"""
  from ...checks.fixes import write_copy
  def write():
    return write_copy(target, text)
  def written(path):
    if path:
      screen.notify(f"wrote {path}", timeout=5)
      from .files import open_path
      open_path(screen.app, ["Jobs"], path)
  in_background(screen, write, written, group="write")

register_file_view("Job script", is_job_script, open_job_script)
