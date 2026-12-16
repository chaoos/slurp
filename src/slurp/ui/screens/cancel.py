"""Cancelling a job or an array: the dialog asks why (a list of the usual reasons, or your own words), kept with the
job (cluster/categories.py, on the cluster) and shown in its window and in the categories window"""

import subprocess

from rich.style import Style
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, OptionList, RadioButton, RadioSet, Static
from textual.widgets.option_list import Option

from ...cancel import (BACK, DEPENDENCY_GUIDE, DETAILS, GUIDE, KEEPING, LABELS, REASONS, SEARCH, SHOWN, WHY, # noqa: F401
                      choice_id, choice_matches, chosen_parts, details_placeholder, job_choices, job_label, matching,
                      missing_reason, reason_entry, reason_hint, reason_parts, related_jobs, short_reason, submit_seconds,
                      wants) # (the reasons and their texts, the dialog's: also the web UI's)
from ...cluster.remote import in_background, run_cmd

def parts_text(parts):
  """Texts with style names as one text; a link (text, "link", target) underlined, a click opens it: "job:<id>" that
  job's window, "guides:<heading>" the guides there"""
  out = Text()
  for part in parts:
    if len(part) == 3: # (a link: a click opens it)
      text, _, target = part
      kind, _, arg = target.partition(":")
      action = f"app.open_job('{arg}')" if kind == "job" else f"app.guides('{arg}')"
      out.append(text, style=Style(underline=True) + Style.from_meta({"@click": action}))
    else:
      out.append(part[0], style=part[1] or None)
  return out

def reason_text(entry, link=True):
  """Why it was cancelled, for the job window: the reason, the details, the related job (a link), the guide (a link)"""
  return parts_text(reason_parts(entry, link)) if entry else Text("")


class CancelScreen(ModalScreen[dict | None]):
  """Cancel? and why: dismissed with {"reason": {…} or None} (cancel it, with the reason or none) or None (do not
  cancel)"""
  DEFAULT_CSS = """
  CancelScreen { align: center middle; }
  #cr-dialog { width: 110; max-width: 95%; height: auto; max-height: 95%; border: thick $error; background: $surface; padding: 1 2; }
  #cr-title { text-style: bold; height: auto; }
  #cr-message { height: auto; margin-bottom: 1; }
  #cr-body { height: auto; max-height: 26; }
  #cr-why { text-style: bold; height: auto; }
  #cr-reasons { height: auto; width: 1fr; border: none; padding: 0; }
  #cr-hint { height: auto; color: $text-muted; margin: 1 0 0 0; }
  #cr-hint.-empty { display: none; }
  #cr-related { margin: 1 0 0 0; width: 1fr; height: auto; }
  #cr-related-list { height: auto; max-height: 8; }
  #cr-related-chosen { height: auto; }
  #cr-guide { margin: 1 0 0 0; }
  #cr-details { margin: 1 0 0 0; }
  #cr-error { color: $error; height: auto; }
  #cr-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #cr-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "back", "Do not cancel")]

  SHOWN = SHOWN # jobs listed at most (the search narrows them down)

  def __init__(self, title, message, ok_label, related=()):
    super().__init__()
    self.title_text, self.message, self.ok_label = title, message, ok_label
    # (the jobs to choose from for a reason that names one: [(job, alike)], see job_choices; plain jobs: all alike)
    self.related = [r if isinstance(r, tuple) else (r, True) for r in related]
    self.reason = None # (the key chosen; None: not said)
    self.related_jid = "" # (the job chosen)

  @property
  def dialog_message(self): # (as ConfirmScreen)
    return self.message

  def compose(self) -> ComposeResult:
    with Vertical(id="cr-dialog"):
      yield Static(self.title_text, id="cr-title", markup=False)
      yield Static(self.message, id="cr-message", markup=False)
      with VerticalScroll(id="cr-body"):
        yield Static(WHY, id="cr-why")
        with RadioSet(id="cr-reasons"):
          for key, label, _, _ in REASONS:
            yield RadioButton(label, name=key)
        yield Static(id="cr-hint", classes="-empty", markup=False)
        with Vertical(id="cr-related"):
          yield Input(id="cr-related-search", placeholder=SEARCH)
          yield OptionList(id="cr-related-list", compact=True)
          yield Static(id="cr-related-chosen")
        yield Button(GUIDE, id="cr-guide", compact=True)
        yield Input(id="cr-details", placeholder=DETAILS)
      yield Static(id="cr-error")
      with Horizontal(id="cr-buttons"):
        yield Button(BACK, id="cr-back", compact=True)
        yield Button(self.ok_label, id="cr-ok", variant="error", compact=True)

  def on_mount(self):
    self.show_jobs()
    self.show_choice()
    self.query_one("#cr-reasons", RadioSet).focus()

  def show_jobs(self):
    """The jobs that match the search (the likely ones first: marked ★)"""
    found = matching(self.related, self.query_one("#cr-related-search", Input).value)
    box = self.query_one("#cr-related-list", OptionList)
    box.clear_options()
    box.add_options([Option(Text.assemble(("★ " if alike else "  ", "yellow"), job_label(j)), id=choice_id(j))
                     for j, alike in found[:self.SHOWN]])
    if found:
      box.highlighted = 0
    self.show_chosen(len(found))

  def show_chosen(self, found=None):
    self.query_one("#cr-related-chosen", Static).update(parts_text(chosen_parts(self.related, self.related_jid, found)))

  @on(Input.Changed, "#cr-related-search")
  def search_changed(self, event):
    event.stop()
    self.show_jobs()

  @on(Input.Submitted, "#cr-related-search")
  def search_submitted(self, event):
    event.stop()
    box = self.query_one("#cr-related-list", OptionList)
    if box.highlighted is not None and box.option_count:
      self.related_jid = box.get_option_at_index(box.highlighted).id
      self.show_chosen()

  @on(OptionList.OptionSelected, "#cr-related-list")
  def job_chosen(self, event):
    event.stop()
    self.related_jid = event.option.id
    self.show_chosen()

  def show_choice(self):
    text = reason_hint(self.reason)
    hint = self.query_one("#cr-hint", Static)
    hint.update(text)
    hint.set_class(not text, "-empty")
    self.query_one("#cr-related").display = wants(self.reason) == "job" and bool(self.related)
    self.query_one("#cr-guide", Button).display = self.reason == "dependency"
    self.query_one("#cr-details", Input).placeholder = details_placeholder(self.reason)

  @on(RadioSet.Changed, "#cr-reasons")
  def reason_changed(self, event):
    event.stop()
    self.reason = event.pressed.name
    self.query_one("#cr-error", Static).update("")
    self.show_choice()

  @on(Button.Pressed, "#cr-guide")
  def guide(self, event):
    event.stop()
    self.app.action_guides(DEPENDENCY_GUIDE)

  def answer(self):
    """The reason as kept, None if none was said"""
    return reason_entry(self.reason, self.query_one("#cr-details", Input).value, self.related_jid, bool(self.related))

  @on(Button.Pressed, "#cr-ok")
  @on(Input.Submitted, "#cr-details")
  def ok(self, event):
    event.stop()
    error = missing_reason(self.reason, self.query_one("#cr-details", Input).value)
    if error:
      self.query_one("#cr-error", Static).update(error)
      self.query_one("#cr-details", Input).focus()
      return
    self.dismiss({"reason": self.answer()})

  @on(Button.Pressed, "#cr-back")
  def action_back(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)


def keep_reason(app, cluster, jid, reason, what="", after=None):
  """After the cancel worked: the reason with the job (on the cluster, see change_categories); then after() (the
  window shows it)"""
  if not reason:
    return
  from .categories import change_categories
  entry = dict(reason, **({"what": what} if what else {}))
  def kept(store, result):
    if after is not None:
      after()
    if app.main is not None:
      app.call_later(app.populate)
  change_categories(app, cluster, ["cancel_reason", jid, entry], kept, KEEPING)

def cancel_and_keep(app, cluster, plan, reason, answered, kept=None):
  """Cancel as planned (slurp/cancel.py: a job, a step, an array or its pending tasks) on the tab's cluster: scancel in a worker
  of the app, then answered(result) (None: it failed, its error is told), then why it was cancelled is kept with the
  job (keep_reason; then kept()). The app receives scancel's answer, not the window that asked: the reason is kept also
  when that window is gone by then. app: the app, or what stands in for it for a browser (ui/webcore_cancel.py: what
  it says goes to that browser)."""
  args, env = plan["args"], plan["env"]
  def work():
    if plan["kind"] == "array":
      return run_cmd(args, timeout=60, env=env, retry=False)
    try: # (as the job window's: a command that cannot be run is an answer too)
      return run_cmd(args, timeout=60, env=env, retry=False)
    except (OSError, subprocess.TimeoutExpired) as e:
      return subprocess.CompletedProcess(args, -1, "", str(e))
  def done(res):
    try:
      answered(res)
    finally:
      if res is not None and res.returncode == 0:
        keep_reason(app, cluster, plan["id"], reason, plan["keep_what"], after=kept)
  in_background(app, work, done, group=plan["group"], name=plan["name"], connection=cluster.connection if cluster.destination else None)
