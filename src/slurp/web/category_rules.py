"""The rules of a tab's categories in a browser (the TUI's RulesScreen, RuleFormScreen and ApplyRuleScreen,
ui/screens/category_rules.py; slurp/categoryview.py says what they show): the rules with what each matches in the job
list now, New…, Edit…, Delete, On / off, Apply now… (its two choices); the form of a rule with what it matches as it
is typed. Opened by Rules… of the categories window (web/categories.py).

The rules are the tab's, kept on the cluster with its categories: every view of the tab runs them by itself at each
load of the job list (the app does). The list reads them from the app (core.category_facts: one consistent read) when
it opens, at each change of the tab's jobs and categories (the tab's topic "jobs": another view changed them, the job
list loaded) and after each change of its own; this browser's own: the rule chosen. A change goes through the app
(core.change_categories: written to the cluster as the file is NOW, kept on the machine slurp runs on while the
cluster cannot be reached), which says only to this page what it says (the terminal logs none of it). What acts on a
rule looks again first: a rule another view deleted meanwhile is said, nothing is done to it.

The list only shows and acts: a click beside it closes it too. The form, Apply now's choices and Delete's question ask:
only their buttons and Esc close them. All of them go when another view closes the tab (every browser is told who
did)."""

from . import theme
from .. import categoryview as CV
from ..cluster import categories as cat
from . import tabs as T
from .help import help_corner
from .busy import busy_click

# where the TUI's texts name its keys, the web names its controls (drafts, for Roman's OK): the terminal's On / off is
# its Space; the rest are the web's own words where the terminal has none (it shows one view only)
TOGGLE = ("On / off", "turns the rule selected off (kept, but it does nothing), or on again")
GONE_RULE = "the rule {} was deleted meanwhile (elsewhere)"
SAVE_AGAIN = "This rule was deleted meanwhile (elsewhere): Save makes it again, Cancel leaves it deleted."

LIST_WIDE = "width: min(130ch, 96vw); max-width: 96vw; max-height: 92dvh"
FORM_WIDE = "width: min(100ch, 96vw); max-width: 96vw"
FIELD = 'dense outlined stack-label spellcheck="false"'
COLORS = {"primary": "primary", "warning": "warning", "error": "negative"} # (the terminal's button variants)
CELL = '<q-td :props="props"><span v-for="p in props.value" :class="p.c" style="white-space: pre-wrap">{{ p.t }}</span></q-td>'
OPEN = set() # the pages (their client ids) whose list is open


def cells(parts):
  """Parts as a cell of the table takes them"""
  from .job_actions import STYLES
  return [{"t": text, "c": STYLES.get(style, "")} for text, style in parts if text]

def show(box, parts):
  """Parts in box, in a line (a new line where a text has one)"""
  from nicegui import ui
  from .job_actions import STYLES
  box.clear()
  with box:
    for text, style in parts:
      ui.label(text).classes(STYLES.get(style, "")).style("display: inline; white-space: pre-wrap")

def rows_of(store, pairs):
  """The rules as the table takes them (CV.rule_rows), with the title of each (its mark's name)"""
  out = []
  for row in CV.rule_rows(store, pairs):
    rule = store.rule(row["key"])
    out.append({"id": row["key"], "title": cat.rule_text(rule), "on": cells(row["on"]), "pattern": row["pattern"],
                "category": row["category"], "scope": row["scope"], "match": cells(row["match"])})
  return out


class RulesList:
  """The list's dialog of one page, for one tab, until it is closed"""

  def __init__(self, view, uid, category=""):
    self.view, self.core, self.client, self.uid = view, view.core, view.client, uid
    self.category = category # (a new rule: into the category chosen in the categories window)
    self.name = view.rows.get(uid, {}).get("name", "")
    self.dialog = None
    self.facts = None       # the last read (what the list shows: never acted on after an await)
    self.reads = 0          # reads asked (only the latest one is drawn)
    self.shown_rows = self.shown_detail = None
    self.titles = {}        # the rules listed: id -> its text (one that went is said by it)
    self.mine = set()       # the rules this page deleted (not said when they go)
    self.busy = False       # a button's work runs

  async def show(self):
    from nicegui import ui
    from .chosenrow import ChosenRow
    from .job_actions import answer_of, tell
    facts = await self.read()
    if self.client.is_deleted:
      return
    if facts is None:
      tell(T.GONE, "warning")
      return
    self.name = facts["name"]
    if not facts["read"]:
      tell(CV.not_read(web=True), "warning", self.name)
      return
    with self.view.area, ui.dialog() as self.dialog, ui.card().classes("gap-2").style(LIST_WIDE).props('data-testid="rules"'):
      help_corner("RulesScreen")
      ui.label(CV.RULES_TITLE).classes("text-weight-bold").props('data-testid="rules-title"')
      ui.label(CV.RULES_NOTE).classes("text-grey-7").props('data-testid="rules-note"')
      with ui.row().classes("items-center gap-2 w-full") as self.bar: # (what acts on the rule chosen; New… on none)
        flat = "no-caps dense flat"
        label = lambda key: CV.RULE_BUTTONS[key][0]
        self.buttons = {
          "new": ui.button(label("new"), icon=theme.icon("new_script"), on_click=busy_click(self.new)).props(flat).tooltip(CV.rule_tip("new", web=True)),
          "edit": ui.button(label("edit"), icon=theme.icon("edit"), on_click=lambda: self.edit()).props(flat).tooltip(CV.rule_tip("edit", web=True)),
          "toggle": ui.button(TOGGLE[0], on_click=busy_click(self.toggle)).props(flat).tooltip(TOGGLE[1]),
          "delete": ui.button(label("delete"), on_click=busy_click(self.delete), color="negative").props(flat).tooltip(CV.rule_tip("delete", web=True)),
          "apply": ui.button(label("apply"), on_click=busy_click(self.apply), color="primary").props("no-caps dense").tooltip(CV.rule_tip("apply", web=True)),
        }
      columns = [{"name": key, "label": text, "field": key, "align": "left"} for key, text in CV.RULE_COLUMNS]
      self.table = ui.table(columns=columns, rows=[], row_key="id", pagination={"rowsPerPage": 0}) \
        .classes("w-full slurp-dialog-body").props('flat dense hide-bottom table-style="max-height: 50dvh" data-testid="rules-table"')
      theme.sortable(self.table) # (a click on a header sorts; the order slurp gives first)
      for key in ("on", "match"):
        self.table.add_slot(f"body-cell-{key}", CELL)
      self.row = ChosenRow(self.table, self.show_chosen)
      self.table.on("rowDblclick", lambda e: self.edit((e.args[1] or {}).get("id") if len(e.args) > 1 else None))
      self.detail = ui.element("div").classes("q-px-sm").props('data-testid="rules-detail"')
      with ui.row().classes("w-full justify-end slurp-dialog-buttons"):
        ui.button("Close", on_click=self.dialog.close).props("flat no-caps")
    end_jobs = self.view.hub.subscribe(self.client, self.uid, "jobs", lambda _data=None: self.later())
    end_tab = T.closes_with_tab(self.view, self.uid, self.dialog)
    self.dialog.open()
    self.draw(facts)
    try:
      await answer_of(self.dialog)
    finally:
      end_jobs()
      end_tab()

  @property
  def closed(self):
    return self.dialog is None or self.dialog.is_deleted or not self.dialog.value or self.client.is_deleted

  async def read(self):
    """What the app has of the tab's categories now (None: the tab is closed, slurp is ending)"""
    try:
      return await self.core.category_facts(self.uid)
    except RuntimeError:
      return None

  # ---- the rows
  def later(self):
    """(the tab's jobs or categories changed) Read again and draw"""
    from nicegui import background_tasks
    if not self.closed:
      background_tasks.create(self.refresh(), name="the rules read again", context=self.client)

  async def refresh(self):
    self.reads += 1
    mine = self.reads
    facts = await self.read()
    if mine == self.reads and facts is not None and not self.closed:
      self.draw(facts)

  def draw(self, facts):
    """The rows as the tab's categories have them; the rule chosen stays chosen (one another view deleted: said, the
    row in its place is chosen)"""
    from .job_actions import tell
    self.facts = facts
    self.name = facts["name"] or self.name
    rows = rows_of(facts["store"], facts["pairs"])
    if rows != self.shown_rows:
      self.table.rows = self.shown_rows = rows
    if self.table.visible != bool(rows):
      self.table.visible = bool(rows)
    chosen = self.row.id
    if chosen is not None and all(r["id"] != chosen for r in rows) and chosen not in self.mine and chosen in self.titles:
      tell(GONE_RULE.format(self.titles[chosen]), "warning", self.name)
    self.titles = {r["id"]: r["title"] for r in rows}
    self.row.follow(rows)
    self.show_chosen()

  def show_chosen(self):
    """The detail of the rule chosen under the list, and what the bar can do"""
    if self.facts is None or self.closed:
      return
    store, pairs = self.facts["store"], self.facts["pairs"]
    detail = CV.rule_detail(store, store.rule(self.row.id or ""), pairs)
    if detail != self.shown_detail:
      self.shown_detail = detail
      show(self.detail, detail)
    for key in ("edit", "toggle", "delete", "apply"):
      if self.buttons[key].enabled != bool(store.rules):
        self.buttons[key].set_enabled(bool(store.rules))

  # ---- what acts
  async def run(self, work):
    """A button's work, one at a time (a click while one runs does nothing); what it opens and says is the page's"""
    if self.busy or self.closed:
      return
    self.busy = True
    try:
      with self.view.area:
        await work()
    finally:
      self.busy = False

  async def current(self, rid=None):
    """The rule chosen (rid: that one), as the tab's categories have it NOW -> (rule, facts); rule None: none, or
    another view deleted it meanwhile (said, the list drawn again)"""
    from .job_actions import tell
    rid = rid or self.row.id
    facts = await self.read()
    if facts is None or self.closed or not rid:
      return None, facts
    rule = facts["store"].rule(rid)
    if rule is None:
      tell(GONE_RULE.format(self.titles.get(rid, rid)), "warning", self.name)
      self.titles.pop(rid, None) # (said once)
      self.draw(facts)
    return rule, facts

  async def change(self, op, what, select=None):
    """A change of the tab's categories through the app; what it says, said here; the list drawn again, select
    chosen -> the app's answer (None: the page went)"""
    from .job_actions import tell
    try:
      answer = await self.core.change_categories(self.uid, op, what)
    except RuntimeError as e: # (slurp is ending)
      answer = {"done": False, "result": None, "notices": [(str(e) or "slurp is ending", "warning", None, None)]}
    if self.client.is_deleted:
      return None
    for message, severity, title, timeout in answer["notices"]:
      tell(message, severity, title or self.name, timeout)
    if answer["done"] and select is not None:
      self.row.id = select
    if not self.closed:
      await self.refresh()
    return answer

  async def answer(self, dialog):
    """The answer of a dialog over the list (None: closed without one, or its tab was closed)"""
    from .job_actions import answer_of
    end = T.closes_with_tab(self.view, self.uid, dialog)
    try:
      return await answer_of(dialog)
    finally:
      end()

  async def new(self):
    """New…: the form, a new rule into the category chosen in the categories window"""
    async def work():
      facts = await self.read()
      if facts is None or self.closed:
        return
      form = RuleForm(self, facts, None, self.category)
      rule = await form.ask()
      if rule and not self.closed:
        await self.change(["set_rule", rule], "making a rule", rule["id"])
    await self.run(work)

  async def edit(self, rid=None):
    """Edit… (a double click on a row: that one): the form of the rule chosen; saved when it changed"""
    async def work():
      if rid is not None and rid != self.row.id and any(r["id"] == rid for r in self.table.rows):
        self.row.choose(rid)
      rule, facts = await self.current(rid)
      if rule is None:
        return
      form = RuleForm(self, facts, dict(rule))
      new = await form.ask()
      if new and (new != rule or form.again) and not self.closed:
        await self.change(["set_rule", new], "changing a rule", new["id"])
    await self.run(work)

  async def toggle(self):
    """On / off: the rule chosen off, or on again (for new jobs: those from now on)"""
    async def work():
      rule, facts = await self.current()
      if rule is not None:
        await self.change(["set_rule", CV.toggled(rule, facts["pairs"]), True], "turning a rule on or off", rule["id"]) # (deleted meanwhile: said, not made again)
    await self.run(work)

  async def delete(self):
    """Delete: the terminal's question; the jobs it put in stay"""
    async def work():
      rule, _facts = await self.current()
      if rule is None or not await self.confirm(*CV.rule_delete_question(rule)):
        return
      rule, _facts = await self.current(rule["id"]) # (looked at again: deleted meanwhile, said)
      if rule is not None:
        self.mine.add(rule["id"])
        await self.change(["drop_rule", rule["id"]], "deleting a rule")
    await self.run(work)

  async def apply(self):
    """Apply now…: nothing to do (said), or the terminal's two choices: the jobs of the job list in no category, also
    those in another one (moved); then how many were put in"""
    from .job_actions import tell
    async def work():
      rule, facts = await self.current()
      if rule is None:
        return
      count = facts["store"].rule_count(rule, facts["pairs"])
      nothing = CV.apply_nothing(rule, count)
      if nothing:
        tell(nothing, caption=cat.rule_text(rule))
        return
      how = await self.choose_apply(rule, count)
      if not how or self.closed:
        return
      rule, facts = await self.current(rule["id"])
      if rule is None:
        return
      answer = await self.change(CV.apply_op(rule, facts["pairs"], how), "applying a rule", rule["id"])
      if answer is not None and answer["done"]:
        tell(CV.applied_text(answer["result"], rule["category"]), caption=self.name)
    await self.run(work)

  # ---- the dialogs over the list (they ask: only their buttons and Esc close them)
  async def confirm(self, title, message, label):
    """A question (the TUI's ConfirmScreen): No, or the button that confirms -> whether it was confirmed"""
    from nicegui import ui
    from .job_actions import asking
    with asking() as dialog, ui.card().classes("w-full max-w-2xl").props('data-testid="rule-question"'):
      help_corner("ConfirmScreen")
      ui.label(title).classes("text-weight-bold")
      ui.label(message).style("white-space: pre-wrap")
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("No", on_click=lambda: dialog.submit(False)).props("flat no-caps")
        ui.space() # (No at the left, the action at the right)
        ui.button(label, color="negative", on_click=lambda: dialog.submit(True)).props("no-caps")
    dialog.open()
    return bool(await self.answer(dialog))

  async def choose_apply(self, rule, count):
    """Apply now's dialog (the TUI's ApplyRuleScreen) -> "none", "move", or None"""
    from nicegui import ui
    from .job_actions import asking
    path = rule["category"]
    with asking() as dialog, ui.card().classes("w-full max-w-3xl").props('data-testid="rule-apply"'):
      help_corner("ApplyRuleScreen")
      ui.label(CV.apply_title(rule)).classes("text-weight-bold")
      show(ui.element("div").props('data-testid="rule-apply-text"'), CV.apply_parts(count, path))
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: dialog.submit(None)).props("flat no-caps")
        ui.space() # (Cancel at the left, the actions at the right)
        for answer, label, variant, enabled in CV.apply_choices(count, path):
          button = ui.button(label, color=COLORS.get(variant, "primary"), on_click=lambda a=answer: dialog.submit(a)).props("no-caps")
          button.set_enabled(enabled)
    dialog.open()
    return await self.answer(dialog)


class RuleForm:
  """The form of a rule, new or changed (the TUI's RuleFormScreen): the pattern of job names, the category, which jobs
  it takes, on or off; under it what it matches in the job list now, as it is typed. ask() -> the rule to save
  (categoryview.rule_entry's) or None. What is not a rule is said in the form, which stays open"""

  def __init__(self, rules, facts, rule=None, category=""):
    self.rules, self.facts, self.rule = rules, facts, rule
    self.category = rule["category"] if rule else category
    self.again = False # (a rule changed here was deleted meanwhile: said; the next Save makes it again)
    self.saving = False

  async def ask(self):
    from .job_actions import asking, middle
    from nicegui import ui
    r = self.rule or {}
    with asking() as self.dialog, ui.card().classes("gap-1").style(FORM_WIDE).props('data-testid="rule-form"'):
      help_corner("RuleFormScreen")
      ui.label(CV.FORM_CHANGE if self.rule else CV.FORM_NEW).classes("text-weight-bold")
      with middle():
        label, placeholder, note = CV.FORM_PATTERN
        self.pattern = ui.input(label, value=r.get("pattern", ""), placeholder=placeholder).props(FIELD + " " + theme.AUTOFOCUS).classes("w-full q-mt-sm")
        ui.label(note).classes("text-grey-7")
        label, placeholder = CV.FORM_CATEGORY
        self.path = ui.input(label, value=self.category, placeholder=placeholder).props(FIELD).classes("w-full q-mt-sm slurp-path")
        ui.label(CV.FORM_SCOPE).classes("text-weight-bold q-mt-sm")
        self.scope = ui.radio(dict(CV.SCOPE_LABELS), value=r.get("scope", "new")).props("dense")
        ui.label(CV.FORM_SCOPE_NOTE).classes("text-grey-7")
        self.on = ui.checkbox(CV.FORM_ON, value=r.get("on", True)).props("dense").classes("q-mt-sm")
        self.preview = ui.element("div").classes("w-full q-pa-sm q-mt-sm rounded-borders").style("background: rgba(127, 127, 127, 0.1)") \
          .props('data-testid="rule-preview"')
      self.error = ui.label("").classes("text-red-8").style("white-space: pre-wrap").props('data-testid="rule-error"')
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
        ui.space() # (Cancel at the left, the actions at the right)
        self.save_button = ui.button("Save", on_click=busy_click(self.save), color="primary").props("no-caps")
    for element in (self.pattern, self.path, self.scope, self.on):
      element.on_value_change(lambda _e: self.changed())
    for element in (self.pattern, self.path): # (as the terminal: Enter in them is Save)
      element.on("keydown.enter", self.save)
    self.show_preview()
    end = self.rules.view.hub.subscribe(self.rules.client, self.rules.uid, "jobs", lambda _data=None: self.later())
    self.dialog.open()
    try:
      return await self.rules.answer(self.dialog)
    finally:
      end()

  @property
  def gone(self):
    return self.dialog.is_deleted or self.rules.client.is_deleted

  def values(self):
    return (self.pattern.value or "", (self.path.value or "").strip(), self.scope.value or "new", bool(self.on.value))

  def changed(self):
    """Something typed or chosen: what was said is of what was there before; the preview follows"""
    if not self.saving:
      self.error.text = ""
      self.again = False
    self.show_preview()

  def show_preview(self):
    pattern, path, scope, _on = self.values()
    parts, _valid = CV.rule_preview(self.facts["store"], self.facts["pairs"], pattern, path, scope)
    show(self.preview, parts)

  def later(self):
    """(the tab's jobs or categories changed) The preview with them"""
    from nicegui import background_tasks
    if not self.gone:
      background_tasks.create(self.refresh(), name="a rule's preview", context=self.rules.client)

  async def refresh(self):
    facts = await self.rules.read()
    if facts is not None and not self.gone:
      self.facts = facts
      self.show_preview()

  async def save(self):
    """Save (Enter in a field): the rule, or what is wrong with it said in the form. A rule changed here that another
    view deleted meanwhile: said; the next Save makes it again"""
    if self.saving or self.gone:
      return
    pattern, path, scope, on = self.values()
    try:
      rule = CV.rule_entry(self.rule, pattern, path, scope, on, self.facts["pairs"])
    except ValueError as e:
      self.error.text = str(e)
      return
    if self.rule is not None and not self.again:
      self.saving = True
      try:
        facts = await self.rules.read()
      finally:
        self.saving = False
      if facts is None or self.gone:
        return
      self.facts = facts
      if facts["store"].rule(self.rule["id"]) is None:
        self.again = True
        self.error.text = SAVE_AGAIN
        return
    self.dialog.submit(rule)


async def open_rules(view, uid, category=""):
  """The rules of the tab's categories in a dialog, until it is closed (category: the one chosen in the categories
  window: a new rule goes into it)"""
  key = view.client.id
  if key in OPEN: # (a second click before the first one's list is there)
    return
  OPEN.add(key)
  try:
    await RulesList(view, uid, category if category != CV.NONE else "").show()
  finally:
    OPEN.discard(key)
