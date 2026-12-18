"""Rules of the categories (see cluster/categories.py): the window that lists them, with how many jobs of the job list
each matches (Apply now puts them in), and the form that makes or changes one, which shows its matches as it is typed"""

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, DataTable, Input, RadioButton, RadioSet, Static

from ... import categoryview as CV
from ...cluster import categories as cat
from ...resources import icons

SCOPE_LABELS, SCOPE_SHORT, job_pairs, newest = CV.SCOPE_LABELS, CV.SCOPE_SHORT, CV.job_pairs, CV.newest

def count_text(count, category):
  """"12 jobs of the job list: 8 in CI already, 3 in no category, 1 in another" """
  return Text.assemble(*CV.count_parts(count, category))

class RuleFormScreen(ModalScreen[dict | None]):
  """A rule, new or changed: the pattern of job names, the category, what it takes, on or off; under it what it
  matches in the job list now. Dismissed with the rule (as categories.rule_entry takes it) or None"""
  DEFAULT_CSS = """
  RuleFormScreen { align: center middle; }
  #rf-dialog { width: 96; max-width: 96%; height: auto; max-height: 95%; border: thick $accent; background: $surface; padding: 1 2; }
  #rf-title { text-style: bold; margin-bottom: 1; }
  .rf-label { height: auto; margin-top: 1; text-style: bold; }
  .rf-note { height: auto; color: $text-muted; }
  #rf-scope { width: 100%; height: auto; }
  #rf-preview { height: auto; margin-top: 1; padding: 0 1; background: $boost; }
  #rf-error { height: auto; color: $error; }
  #rf-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #rf-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel"), Binding("ctrl+s", "save", "Save", priority=True)]

  def __init__(self, store, pairs, rule=None, category=""):
    super().__init__()
    self.store, self.pairs, self.rule = store, pairs, rule
    self.category = rule["category"] if rule else category

  def compose(self) -> ComposeResult:
    r = self.rule or {}
    with Vertical(id="rf-dialog"):
      yield Static(CV.FORM_CHANGE if self.rule else CV.FORM_NEW, id="rf-title", markup=False)
      label, placeholder, note = CV.FORM_PATTERN
      yield Static(label, classes="rf-label")
      yield Input(r.get("pattern", ""), id="rf-pattern", placeholder=placeholder)
      yield Static(note, classes="rf-note", markup=False)
      label, placeholder = CV.FORM_CATEGORY
      yield Static(label, classes="rf-label")
      yield Input(self.category, id="rf-category", placeholder=placeholder)
      yield Static(CV.FORM_SCOPE, classes="rf-label")
      with RadioSet(id="rf-scope"):
        for key, label in SCOPE_LABELS.items():
          yield RadioButton(label, value=key == r.get("scope", "new"), id=f"rf-scope-{key}")
      yield Static(CV.FORM_SCOPE_NOTE, classes="rf-note", markup=False)
      yield Checkbox(CV.FORM_ON, r.get("on", True), id="rf-on")
      yield Static(id="rf-preview")
      yield Static(id="rf-error")
      with Horizontal(id="rf-buttons"):
        yield Button("Cancel", id="rf-cancel", compact=True)
        yield Button("Save", id="rf-ok", variant="primary", compact=True)

  def on_mount(self):
    self.query_one("#rf-pattern", Input).focus()
    self.preview()

  def scope(self):
    pressed = self.query_one("#rf-scope", RadioSet).pressed_button
    return pressed.id.removeprefix("rf-scope-") if pressed is not None else "new"

  def entry(self):
    """The rule of the form (ValueError: what is wrong). Its "after": kept if it stays the same rule; a new or
    changed one starts again (new jobs: those above the newest of the job list; else all of them)"""
    return CV.rule_entry(self.rule, self.query_one("#rf-pattern", Input).value, self.query_one("#rf-category", Input).value,
                         self.scope(), self.query_one("#rf-on", Checkbox).value, self.pairs)

  @on(Input.Changed)
  @on(RadioSet.Changed)
  @on(Checkbox.Changed)
  def preview(self, event=None):
    self.query_one("#rf-error", Static).update("")
    parts, _ = CV.rule_preview(self.store, self.pairs, self.query_one("#rf-pattern", Input).value,
                               self.query_one("#rf-category", Input).value, self.scope())
    self.query_one("#rf-preview", Static).update(Text.assemble(*parts))

  @on(Button.Pressed, "#rf-ok")
  @on(Input.Submitted)
  def action_save(self, event=None):
    if event is not None:
      event.stop()
    try:
      rule = self.entry()
    except ValueError as e:
      self.query_one("#rf-error", Static).update(str(e))
      return
    self.dismiss(rule)

  @on(Button.Pressed, "#rf-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)

class ApplyRuleScreen(ModalScreen[str | None]):
  """Apply a rule now to the jobs of the job list: the ones in no category, or also those in another one.
  Dismissed with "none", "move" or None"""
  DEFAULT_CSS = """
  ApplyRuleScreen { align: center middle; }
  #ar-dialog { width: 84; max-width: 95%; height: auto; border: thick $accent; background: $surface; padding: 1 2; }
  #ar-title { text-style: bold; margin-bottom: 1; }
  #ar-text { height: auto; margin-bottom: 1; }
  #ar-buttons { height: auto; align-horizontal: right; }
  #ar-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, rule, count):
    super().__init__()
    self.rule, self.count = rule, count

  def compose(self) -> ComposeResult:
    c, path = self.count, self.rule["category"]
    with Vertical(id="ar-dialog"):
      yield Static(CV.apply_title(self.rule), id="ar-title", markup=False)
      yield Static(Text.assemble(*CV.apply_parts(c, path)), id="ar-text")
      with Horizontal(id="ar-buttons"):
        yield Button("Cancel", id="ar-cancel", compact=True)
        for answer, label, variant, enabled in CV.apply_choices(c, path):
          yield Button(label, id=f"ar-{answer}", variant=variant, compact=True, disabled=not enabled)

  @on(Button.Pressed, "#ar-none")
  def none(self, event):
    event.stop()
    self.dismiss("none")

  @on(Button.Pressed, "#ar-move")
  def move(self, event):
    event.stop()
    self.dismiss("move")

  @on(Button.Pressed, "#ar-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)

class RulesScreen(ModalScreen):
  """The rules of the categories of the tab's cluster: what each matches in the job list now; New, Edit, Delete,
  Apply now"""
  DEFAULT_CSS = """
  RulesScreen { align: center middle; }
  #ru-dialog { width: 120; max-width: 98%; height: auto; max-height: 90%; border: thick $accent; background: $surface; padding: 1 2; }
  #ru-title { text-style: bold; }
  #ru-note { height: auto; color: $text-muted; margin-bottom: 1; }
  #ru-table { height: auto; max-height: 16; }
  #ru-detail { height: auto; margin-top: 1; }
  #ru-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #ru-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close"), Binding("n", "new", "New rule"), Binding("e", "edit", "Edit"),
              Binding("delete", "delete", "Delete"), Binding("a", "apply", "Apply now"), Binding("space", "toggle", "On / off")]

  def __init__(self, category=""):
    super().__init__()
    self.category = category # (a new rule: into the category selected in the categories window)

  @property
  def cluster(self):
    return self.app.cluster

  @property
  def store(self):
    return CV.store_of(self.cluster)

  def compose(self) -> ComposeResult:
    with Vertical(id="ru-dialog"):
      yield Static(CV.RULES_TITLE, id="ru-title")
      yield Static(CV.RULES_NOTE, id="ru-note", markup=False)
      yield DataTable(id="ru-table", cursor_type="row", zebra_stripes=True)
      yield Static(id="ru-detail")
      with Horizontal(id="ru-buttons"):
        yield Button(icons.label("new_script", "New…"), id="ru-new", compact=True, tooltip=CV.rule_tip("new"))
        yield Button(icons.label("edit", "Edit…"), id="ru-edit", compact=True, tooltip=CV.rule_tip("edit"))
        yield Button("Delete", id="ru-delete", variant="error", compact=True, tooltip=CV.rule_tip("delete"))
        yield Button("Apply now…", id="ru-apply", variant="primary", compact=True, tooltip=CV.rule_tip("apply"))
        yield Button("Close", id="ru-close", compact=True)

  def on_mount(self):
    table = self.query_one("#ru-table", DataTable)
    for key, label in CV.RULE_COLUMNS:
      table.add_column(label, key=key)
    self.show()
    table.focus()

  def show(self, select=None):
    table = self.query_one("#ru-table", DataTable)
    current = select or self.selected()
    table.clear()
    store, pairs = self.store, job_pairs(self.cluster)
    for row in CV.rule_rows(store, pairs):
      table.add_row(Text.assemble(*row["on"]), row["pattern"], row["category"], row["scope"], Text.assemble(*row["match"]), key=row["key"])
    if current is not None and store.rule(current) is not None:
      table.move_cursor(row=table.get_row_index(current))
    for b in ("#ru-edit", "#ru-delete", "#ru-apply"):
      self.query_one(b, Button).disabled = not store.rules
    self.show_detail()

  def selected(self):
    table = self.query_one("#ru-table", DataTable)
    if not table.row_count:
      return None
    return str(table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value)

  @on(DataTable.RowHighlighted, "#ru-table")
  def show_detail(self, event=None):
    rule = self.store.rule(self.selected() or "")
    self.query_one("#ru-detail", Static).update(Text.assemble(*CV.rule_detail(self.store, rule, job_pairs(self.cluster))))

  def change(self, op, what, select=None, said=None):
    from .categories import change_categories
    def done(store, result):
      self.show(select)
      if said:
        self.notify(said(result), title=self.cluster.name)
      if self.app.main is not None:
        self.app.call_later(self.app.populate) # (the job list's column)
    change_categories(self.app, self.cluster, op, done, what)

  @on(Button.Pressed, "#ru-new")
  def action_new(self, event=None):
    def saved(rule):
      if rule:
        self.change(["set_rule", rule], "making a rule", rule["id"])
    self.app.push_screen(RuleFormScreen(self.store, job_pairs(self.cluster), category=self.category), saved)

  @on(Button.Pressed, "#ru-edit")
  @on(DataTable.RowSelected, "#ru-table")
  def action_edit(self, event=None):
    rule = self.store.rule(self.selected() or "")
    if rule is None:
      return
    def saved(new):
      if new and new != rule:
        self.change(["set_rule", new], "changing a rule", new["id"])
    self.app.push_screen(RuleFormScreen(self.store, job_pairs(self.cluster), rule=dict(rule)), saved)

  def action_toggle(self):
    rule = self.store.rule(self.selected() or "")
    if rule is None:
      return
    new = CV.toggled(rule, job_pairs(self.cluster)) # (on again, for new jobs: those from now on)
    self.change(["set_rule", new, True], "turning a rule on or off", rule["id"]) # (deleted meanwhile: said, not made again)

  @on(Button.Pressed, "#ru-delete")
  def action_delete(self, event=None):
    rule = self.store.rule(self.selected() or "")
    if rule is None:
      return
    from .dialogs import ConfirmScreen
    def done(yes):
      if yes:
        self.change(["drop_rule", rule["id"]], "deleting a rule")
    self.app.push_screen(ConfirmScreen(*CV.rule_delete_question(rule)), done)

  @on(Button.Pressed, "#ru-apply")
  def action_apply(self, event=None):
    rule = self.store.rule(self.selected() or "")
    if rule is None:
      return
    pairs = job_pairs(self.cluster)
    count = self.store.rule_count(rule, pairs)
    nothing = CV.apply_nothing(rule, count)
    if nothing:
      self.notify(nothing, title=cat.rule_text(rule))
      return
    def chosen(how):
      if how:
        self.change(CV.apply_op(rule, pairs, how), "applying a rule", rule["id"], said=lambda jids: CV.applied_text(jids, rule["category"]))
    self.app.push_screen(ApplyRuleScreen(rule, count), chosen)

  @on(Button.Pressed, "#ru-close")
  def action_close(self, event=None):
    self.dismiss()
