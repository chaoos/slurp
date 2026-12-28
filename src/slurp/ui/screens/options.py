"""Options (F3): the settings slurp keeps in config.json, to see and change"""

from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, SelectionList, Static
from textual.widgets.selection_list import Selection

from ... import optionsview as OV
from ...checks import engine as checks
from ...config import load_config
from ...resources import icons

ICON_CHOICES, PROGRESS_FIELDS, COPY_CHOICES = OV.ICON_CHOICES, OV.PROGRESS_FIELDS, OV.COPY_CHOICES
# (a field's widget: its id, its kind)
WIDGETS = {"theme": ("#op-theme", Select), "theme_web": ("#op-theme-web", Select), "icons": ("#op-icons", Select),
           "start_page": ("#op-start-page", Select), "terminal_scrollback": ("#op-scrollback", Input),
           "web_shell_minutes": ("#op-web-shell", Input), **{key: (f"#op-{key}", Input) for key, *_ in PROGRESS_FIELDS},
           "copy": ("#op-copy", Select), "copy_web": ("#op-copy-web", Select), "link_relay": ("#op-relay", Input)}

class OptionsScreen(ModalScreen):
  DEFAULT_CSS = """
  OptionsScreen { align: center middle; }
  #op-dialog { width: 110; max-width: 98%; height: 94%; border: thick $accent; background: $surface; padding: 0 1; }
  #op-title { text-style: bold; margin: 1 0 0 0; }
  #op-body { height: 1fr; }
  .op-section { text-style: bold underline; margin-top: 1; }
  .op-row { height: auto; margin-top: 1; }
  .op-row Label { width: 24; padding: 1 1 0 0; }
  .op-row Input, .op-row Select, .op-text { width: 1fr; }
  .op-note { color: $text-muted; height: auto; padding-left: 24; }
  #op-muted { height: 14; }
  .op-forget { margin-left: 1; }
  #op-remembered { height: auto; }
  #op-remembered Label { padding: 0 1 0 0; }
  #op-path { color: $text-muted; height: auto; margin-top: 1; }
  #op-changed { color: $warning; height: auto; margin-top: 1; display: none; }
  #op-buttons { height: auto; align-horizontal: right; margin: 1 0; }
  #op-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self):
    super().__init__()
    self.config = load_config()
    self.forget = set() # what the user asked to forget (keys of the config, or ("drive", destination))
    self.saved_keys = [] # what Save wrote (the config's keys)

  def compose(self):
    c = self.config
    app = self.app
    themes = sorted(app.available_themes)
    active = getattr(app, "view_kind", "terminal")
    v = self.shown = OV.values_of(c, themes, app.theme) # (what it shows: Save writes what differs from it)
    L = OV.LABELS
    with Vertical(id="op-dialog"):
      yield Static(icons.label("options", OV.TITLE), id="op-title")
      with VerticalScroll(id="op-body"):
        yield Static(OV.SECTIONS[0], classes="op-section")
        with Horizontal(classes="op-row"):
          yield Label(L["theme"])
          yield Select([(t, t) for t in themes], value=v["theme"], allow_blank=False, id="op-theme")
        with Horizontal(classes="op-row"):
          yield Label(L["theme_web"])
          yield Select([("as in the terminal", "")] + [(t, t) for t in themes], value=v["theme_web"], allow_blank=False, id="op-theme-web")
        yield Static(OV.theme_note(active), classes="op-note")
        with Horizontal(classes="op-row"):
          yield Label(L["icons"])
          yield Select(ICON_CHOICES, value=v["icons"], allow_blank=False, id="op-icons")
        yield Static(OV.note("icons"), classes="op-note")
        with Horizontal(classes="op-row"):
          yield Label(L["start_page"])
          yield Select(OV.START_CHOICES, value=v["start_page"], allow_blank=False, id="op-start-page")
        yield Static(OV.SECTIONS[1], classes="op-section")
        with Horizontal(classes="op-row"):
          yield Label(L["terminal_scrollback"])
          yield Input(v["terminal_scrollback"], type="integer", id="op-scrollback")
        yield Static(OV.note("terminal_scrollback"), classes="op-note")
        with Horizontal(classes="op-row"):
          yield Label(L["web_shell_minutes"])
          yield Input(v["web_shell_minutes"], type="integer", id="op-web-shell", tooltip=OV.web_shell_tip())
        yield Static(OV.note("web_shell_minutes"), classes="op-note")
        yield Static(OV.SECTIONS[2], classes="op-section")
        for key, label, unit in PROGRESS_FIELDS:
          with Horizontal(classes="op-row"):
            yield Label(label)
            yield Input(v[key], type="integer", id=f"op-{key}", tooltip=OV.progress_tip(key))
        yield Static(OV.PROGRESS_NOTE, classes="op-note")
        yield Static(id="op-progress-warning", classes="op-note")
        yield Static(OV.SECTIONS[3], classes="op-section")
        with Horizontal(classes="op-row"):
          yield Label(L["copy"])
          yield Select(COPY_CHOICES, value=v["copy"], allow_blank=False, id="op-copy")
        with Horizontal(classes="op-row"):
          yield Label(L["copy_web"])
          yield Select(COPY_CHOICES, value=v["copy_web"], allow_blank=False, id="op-copy-web")
        yield Static(OV.note("copy"), classes="op-note")
        yield Static(OV.SECTIONS[4], classes="op-section")
        with Horizontal(classes="op-row"):
          yield Label(L["link_relay"])
          yield Input(v["link_relay"], id="op-relay")
        yield Static(OV.note("link_relay"), classes="op-note")
        yield Static(OV.SECTIONS[5], classes="op-section")
        muted = set(v["checks_muted"])
        yield SelectionList(*[Selection(f"{r.id}  {r.title}", r.id, r.id in muted) for r in checks.RULES.values()],
                            id="op-muted")
        yield Static(OV.SECTIONS[6], classes="op-section")
        with Vertical(id="op-remembered"):
          yield from self.remembered_rows(c)
        yield Static(OV.note("tabs"), classes="op-note")
      yield Static(OV.stored_text(), id="op-path")
      yield Static(id="op-changed", markup=False)
      with Horizontal(id="op-buttons"):
        yield Button("Cancel", id="op-cancel", compact=True)
        yield Button("Save", id="op-save", variant="primary", compact=True)

  def remembered_rows(self, config):
    """What slurp remembers, each with its Forget (one chosen here: marked so), and the tabs of the next start"""
    entries, (tabs_label, tabs) = OV.remembered(config)
    for entry in entries:
      forgotten = entry["id"] in self.forget
      yield Horizontal(Label(icons.label(entry["icon"], entry["label"]) if entry["icon"] else entry["label"]), Static(entry["text"], classes="op-text"),
                       *([Button(OV.FORGOTTEN if forgotten else entry["button"], classes="op-forget", name=entry["id"], disabled=forgotten,
                                 compact=True)] if entry["button"] else []), classes="op-row")
    yield Horizontal(Label(tabs_label), Static(tabs, classes="op-text"), classes="op-row")

  def on_mount(self):
    self.progress_warning()

  def progress_values(self):
    """{key: the number typed} of the progress settings (None: not a number)"""
    return OV.progress_values(self.values())

  def values(self):
    """What the dialog has now, as optionsview takes it"""
    q = self.query_one
    return {**{key: q(*widget).value for key, widget in WIDGETS.items()}, "checks_muted": list(q("#op-muted", SelectionList).selected)}

  def follow(self, said):
    """Another view saved Options or muted a rule (said: what every view was told): the fields not changed here take
    the config's values now, those changed here keep theirs (the muted rules: what was checked and unchecked here, on
    the new ones); what it shows becomes what Save compares with; said in the dialog"""
    if not self.query("#op-muted"): # (not drawn yet: drawn from the config as it is then)
      self.config = load_config()
      return
    new = OV.values_of(load_config(), sorted(self.app.available_themes), self.app.theme)
    now = OV.followed(self.shown, self.values(), new)
    for key, widget in WIDGETS.items():
      field = self.query_one(*widget)
      if field.value != now[key]:
        field.value = now[key]
    muted = self.query_one("#op-muted", SelectionList)
    for rid in checks.RULES:
      if (rid in muted.selected) != (rid in now["checks_muted"]):
        (muted.select if rid in now["checks_muted"] else muted.deselect)(rid)
    self.shown = new
    config = load_config()
    self.forget &= {e["id"] for e in OV.remembered(config)[0] if e["button"]} # (forgotten meanwhile: nothing to forget)
    box = self.query_one("#op-remembered", Vertical)
    box.remove_children()
    box.mount_all(list(self.remembered_rows(config)))
    changed = self.query_one("#op-changed", Static)
    changed.update(OV.CHANGED.format(said=said))
    changed.display = True

  @on(Input.Changed, "#op-progress_tail_kib, #op-progress_tail_lines, #op-progress_pace_points")
  def progress_warning(self, event=None):
    """Said at once: values out of range, or so high that slurp gets slow"""
    said = OV.progress_warning(self.values())
    warning = self.query_one("#op-progress-warning", Static)
    warning.update(Text.assemble(*said) if said else "")
    warning.display = bool(said)

  @on(Button.Pressed, ".op-forget")
  def forget_pressed(self, event):
    event.stop()
    self.forget.add(event.button.name)
    event.button.label = OV.FORGOTTEN
    event.button.disabled = True

  @on(Button.Pressed, "#op-save")
  def save(self, event=None):
    if event is not None:
      event.stop()
    changes, errors, _warnings = OV.validate(self.values(), self.shown) # (only what was changed here: L2.3)
    if errors:
      self.notify(errors[0], severity="error")
      return
    self.saved_keys = OV.save(changes, self.forget, self.shown)
    self.dismiss(changes)

  @on(Button.Pressed, "#op-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)
