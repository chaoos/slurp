"""Options in a browser (the TUI's OptionsScreen, ui/screens/options.py; slurp/optionsview.py says what it shows and
checks): slurp's work settings to change (decision R2 of M5), the terminal's look shown as the terminal's, what slurp
remembers with Forget, Save of what was changed in the dialog (ui/webcore_options.py); and what a page does when a view
saved Options (the topic "options"): an open dialog says that it changed, the page's windows that show findings check
again when the muted rules changed (as the terminal's after its Save).

The dialog asks: only Cancel, Save and Esc close it. It shows the app's snapshot (core.options(), read when it opens);
Save sends what it has with what it showed, and the app writes only what was changed here (decision L2.3), on the
config as it is then. What the app refuses (a number out of its range, a field that is no text) is said in the dialog,
which stays with what was typed. Another view's Save while it is open: the snapshot is read again, the fields not
changed here take the new values, those changed here keep theirs, and it says so. One dialog per page."""

import logging

from . import theme
from .. import optionsview as OV
from .help import help_corner

log = logging.getLogger(__name__)

CHANGED = OV.CHANGED # (another view's Save while it is open: said as in the terminal's dialog)
# what the web says in its own way (drafts, for Roman's OK)
FILTER = "Filter: a rule's id or words of its title"
ENDING = "slurp is ending"
WIDE = "width: min(110ch, 96vw); max-width: 96vw"
FIELD = "dense outlined stack-label"
NUMBERS = ("terminal_scrollback", "web_shell_minutes", *(key for key, *_ in OV.PROGRESS_FIELDS))
OPEN = {} # the page's open dialog: client id -> OptionsDialog


class OptionsDialog:
  """The dialog of one page: ask() -> whether it was saved. snapshot: core.options()'s"""

  def __init__(self, view, snapshot):
    self.view, self.core, self.client = view, view.core, view.client
    self.snapshot = snapshot
    self.shown = dict(snapshot["values"]) # (what it showed: Save writes what differs from it)
    self.forget = set()  # what was chosen with Forget (ids of snapshot["remembered"])
    self.saving = False
    self.missed = None   # an "options" of another view that came while it saved: followed after
    self.asked = 0       # reads of the snapshot after a change (the latest counts)
    self.applying = False # another view's values are put in
    self.dialog = None

  async def ask(self):
    from .job_actions import answer_of
    self.build()
    self.dialog.open()
    return bool(await answer_of(self.dialog))

  @property
  def closed(self):
    return self.dialog is None or self.dialog.is_deleted or not self.dialog.value or self.client.is_deleted

  # ---- what it shows
  def build(self):
    from nicegui import ui
    from .job_actions import asking
    s, v = self.snapshot, self.shown
    self.fields, self.looks, self.rules = {}, {}, {}
    def section(i):
      ui.label(OV.SECTIONS[i]).classes("slurp-section q-mt-md")
    def note(text):
      ui.label(text).classes("text-grey-7 text-caption")
    def look(key):
      with ui.row().classes("w-full items-baseline gap-2").props(f'data-testid="options-look-{key}"'):
        ui.label(OV.label(key, web=True)).classes("text-grey-8")
        self.looks[key] = ui.label(s["look_text"].get(key, "")).classes("text-weight-medium")
        ui.label(f"({OV.LOOK_NOTE})").classes("text-grey-6 text-italic")
    def field(key, tip=None, wide=False):
      f = ui.input(OV.label(key, web=True), value=v[key]).props(FIELD + f' spellcheck="false" data-testid="options-{key}"'
                                                                + (' inputmode="numeric"' if key in NUMBERS else ""))
      f.style("width: 100%" if wide else "width: min(34rem, 100%)")
      if tip:
        f.tooltip(tip)
      self.fields[key] = f
      f.on_value_change(lambda _e: self.typed())
      return f
    with asking() as self.dialog, ui.card().classes("gap-1").style(WIDE).props('data-testid="options-dialog"'):
      help_corner("OptionsScreen")
      ui.label(OV.TITLE).classes("text-weight-bold")
      self.changed_line = ui.label("").classes("text-amber-9").props('data-testid="options-changed"')
      self.changed_line.visible = False
      with ui.column().classes("w-full gap-1 slurp-dialog-body").style("max-height: 70dvh; overflow-y: auto; flex-wrap: nowrap"): # (the buttons stay in view)
        section(0)
        look("theme")
        look("theme_web")
        note(OV.note("theme", web=True))
        look("icons")
        note(OV.note("icons", web=True))
        self.fields["web_theme"] = ui.select({value: text for text, value in OV.WEB_THEME_CHOICES}, value=v["web_theme"],
                                             label=OV.label("web_theme", web=True)).props(FIELD + ' data-testid="options-web_theme"') \
          .style("width: min(34rem, 100%)")
        self.fields["web_theme"].on_value_change(lambda _e: self.typed())
        note(OV.note("web_theme", web=True))
        self.fields["start_page"] = ui.select({value: text for text, value in OV.START_CHOICES}, value=v["start_page"],
                                              label=OV.label("start_page", web=True)).props(FIELD + ' data-testid="options-start_page"') \
          .style("width: min(34rem, 100%)")
        self.fields["start_page"].on_value_change(lambda _e: self.typed())
        section(1)
        field("terminal_scrollback")
        note(OV.note("terminal_scrollback", web=True))
        field("web_shell_minutes", OV.web_shell_tip())
        note(OV.note("web_shell_minutes", web=True))
        section(2)
        for key, *_ in OV.PROGRESS_FIELDS:
          field(key, OV.progress_tip(key)).on_value_change(lambda _e: self.progress_warning())
        note(OV.PROGRESS_NOTE.replace("job window", "job view"))
        self.warning = ui.element("div").classes("w-full").props('data-testid="options-progress-warning"')
        section(3)
        look("copy")
        look("copy_web")
        note(OV.note("copy", web=True))
        section(4)
        field("link_relay", wide=True)
        note(OV.note("link_relay", web=True))
        section(5)
        self.filter = ui.input(placeholder=FILTER, on_change=lambda _e: self.filtered()) \
          .props('dense outlined clearable spellcheck="false" data-testid="options-filter"').style("width: min(34rem, 100%)")
        muted = set(v["checks_muted"])
        with ui.column().classes("w-full gap-0 q-pa-xs rounded-borders").style("height: 14rem; flex-shrink: 0; overflow-y: auto; flex-wrap: nowrap; border: 1px solid var(--s-line)") \
            .props('data-testid="options-rules"'):
          for rid, title in s["rules"]:
            self.rules[rid] = ui.checkbox(f"{rid}  {title}", value=rid in muted).props(f'dense data-testid="options-rule-{rid}"') \
              .classes("slurp-pre")
        section(6)
        self.remembered = ui.column().classes("w-full gap-1").props('data-testid="options-remembered"')
        self.draw_remembered()
        note(OV.note("tabs", web=True))
      self.path = ui.label(s["path"]).classes("text-grey-7 text-caption").props('data-testid="options-path"')
      self.result = ui.label("").classes("text-red-8").style("white-space: pre-wrap").props('data-testid="options-result"')
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props('flat no-caps data-testid="options-cancel"')
        ui.space() # (Cancel at the left, the actions at the right)
        self.save_button = ui.button("Save", on_click=self.save, color="primary").props('no-caps data-testid="options-save"')
    self.progress_warning()

  def draw_remembered(self):
    """What slurp remembers, each with Forget (chosen: "forgotten (on Save)"), and the tabs of the next start"""
    from nicegui import ui
    self.remembered.clear()
    with self.remembered:
      for entry in self.snapshot["remembered"]:
        with ui.row().classes("w-full items-center gap-2").props(f'data-testid="options-entry-{entry["id"]}"'):
          with ui.row().classes("items-center gap-1 no-wrap"):
            if entry["icon"]:
              ui.icon(theme.icon(entry["icon"])).classes("text-grey-8")
            ui.label(entry["label"]).classes("text-grey-8")
          ui.label(entry["text"]).style("overflow-wrap: anywhere")
          if entry["button"]:
            gone = entry["id"] in self.forget
            button = ui.button(OV.FORGOTTEN if gone else entry["button"]).props(f'flat dense no-caps data-testid="options-forget-{entry["id"]}"')
            button.on_click(lambda _e, i=entry["id"], b=button: self.forgotten(i, b))
            button.set_enabled(not gone)
      label, text = self.snapshot["tabs"]
      with ui.row().classes("w-full items-center gap-2").props('data-testid="options-tabs"'):
        ui.label(label).classes("text-grey-8")
        ui.label(text)

  def forgotten(self, item, button):
    """Forget (Forget all): on Save, as the terminal's"""
    self.forget.add(item)
    button.text = OV.FORGOTTEN
    button.disable()

  def progress_warning(self):
    """Said at once as typed: values out of range, or so high that slurp gets slow"""
    from .job_actions import show_parts
    said = [(text.replace("job window", "job view"), style) for text, style in OV.progress_warning(self.values())]
    show_parts(self.warning, said)
    self.warning.visible = bool(said)

  def filtered(self):
    """The muted rules' list: those whose id or title has the words typed"""
    words = (self.filter.value or "").lower().split()
    for box in self.rules.values():
      box.visible = all(w in box.text.lower() for w in words)

  def values(self):
    """What the dialog has now, as optionsview takes it (the terminal's look as it showed it)"""
    out = {key: self.shown[key] for key in OV.LOOK}
    out.update({key: field.value if field.value is not None else "" for key, field in self.fields.items()})
    out["checks_muted"] = sorted(rid for rid, box in self.rules.items() if box.value)
    return out

  def say(self, words):
    """The line over the buttons: what was refused"""
    self.result.text = words

  def typed(self):
    """A field changed: what was refused is of what was there before (not when it follows another view)"""
    if not self.applying:
      self.say("")

  # ---- Save
  async def save(self):
    """Save: what was changed here (the app's command: it looks again, writes only that); refused: said here, the
    dialog stays as it is typed. Closed (Esc) while it was saved: saved all the same, said on the page"""
    from .tabs import by, tell
    if self.saving or self.closed:
      return
    self.saving = True
    self.save_button.disable()
    self.say("")
    try:
      answer = await self.core.options_save(self.values(), self.shown, sorted(self.forget), by=by(self.view), page=self.client.id)
    except RuntimeError as e:
      answer = {"error": str(e) or ENDING}
    finally:
      self.saving = False
      if not self.client.is_deleted and not self.save_button.is_deleted:
        self.save_button.enable()
    if self.client.is_deleted:
      return
    if "errors" in answer or "error" in answer:
      if self.closed: # (nothing written: nothing to say)
        return
      self.say(answer["errors"][0] if answer.get("errors") else answer.get("error") or ENDING)
      missed, self.missed = self.missed, None
      if missed is not None:
        await self.follow(missed)
      return
    if not self.closed:
      self.dialog.submit(True)
    with self.client: # (the page's: the dialog may be gone)
      tell(OV.SAVED, timeout=3)
    if "checks_muted" in answer.get("saved", ()):
      recheck(self.view) # (as the terminal's after its Save: the other pages check theirs when told)

  # ---- another view's change
  async def follow(self, data):
    """Another view saved Options or muted a rule: the snapshot again; the fields not changed here take its values,
    those changed here keep theirs (the muted rules: what was checked and unchecked here, on the new ones); what it
    showed becomes the new values (Save compares with them); said"""
    self.asked += 1
    asked = self.asked
    try:
      snapshot = await self.core.options()
    except RuntimeError:
      return
    if asked != self.asked or self.closed:
      return
    if self.saving: # (Save was clicked meanwhile: followed after it)
      self.missed = data
      return
    old, new, now = self.shown, snapshot["values"], self.values()
    self.applying = True
    try:
      for key, field in self.fields.items():
        if now[key] == old[key] and new[key] != old[key]:
          field.value = new[key]
    finally:
      self.applying = False
    before, mine = set(old["checks_muted"]), set(now["checks_muted"])
    muted = (set(new["checks_muted"]) | (mine - before)) - (before - mine)
    for rid, box in self.rules.items():
      if box.value != (rid in muted):
        box.value = rid in muted
    for key, label in self.looks.items():
      label.text = snapshot["look_text"].get(key, "")
    self.snapshot, self.shown = snapshot, dict(new)
    there = {e["id"] for e in snapshot["remembered"] if e["button"]}
    self.forget &= there # (gone meanwhile: nothing to forget)
    self.draw_remembered()
    self.path.text = snapshot["path"]
    self.progress_warning()
    self.changed_line.text = CHANGED.format(said=data.get("said_web") or data.get("said")
                                             or OV.saved_text(data.get("keys") or [], data.get("by"), web=True))
    self.changed_line.visible = True


def recheck(view):
  """The muted rules changed: the page's open views that show findings check again (its job views, its scripts), as
  the terminal's windows after its Save"""
  from .jobview import JobView
  from .scriptview import ScriptView
  for panel in list(view.panels.values()):
    for _tab, _box, shown in list(panel.views.values()):
      try:
        if isinstance(shown, JobView):
          shown.checks.run()
        elif isinstance(shown, ScriptView):
          shown.check()
      except Exception:
        log.exception("the web UI: a view's check after the muted rules changed failed")


async def open_options(view):
  """Options in a dialog, until it is closed"""
  from .tabs import tell
  key = view.client.id
  if key in OPEN: # (a second click before the first one's dialog is there)
    return
  OPEN[key] = None
  try:
    try:
      snapshot = await view.core.options()
    except RuntimeError as e: # (slurp is ending)
      if not view.client.is_deleted:
        tell(str(e) or ENDING, "warning")
      return
    if view.client.is_deleted:
      return
    dialog = OPEN[key] = OptionsDialog(view, snapshot)
    with view.area: # (the page's: it is no tab's)
      await dialog.ask()
  finally:
    OPEN.pop(key, None)

def options_changed(view, data):
  """A view saved Options or muted a rule (the topic "options": {"keys", "by", "said", "page"}): what this page shows
  follows (in the page's context)"""
  from nicegui import background_tasks
  own = data.get("page") == view.client.id
  dialog = OPEN.get(view.client.id)
  if dialog is not None and not dialog.closed:
    if dialog.saving:
      if not own: # (its own Save: it closes)
        dialog.missed = data
    else:
      background_tasks.create(dialog.follow(data), name="options changed meanwhile")
  if "checks_muted" in (data.get("keys") or ()) and not own: # (the page that did it checked its own)
    recheck(view)
  if "web_theme" in (data.get("keys") or ()): # (every page, the one that saved it too)
    background_tasks.create(view.look_changed(), name="the web UI's look changed")
