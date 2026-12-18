"""Helpers of the web tests of the rules of a tab's categories (web/category_rules.py): the list opened in a page as
Rules… of the categories window opens it, its rows, its detail, its buttons, the form's fields and preview, the dialogs
over the list."""
import asyncio

from categorykit import until
from endpointkit import by_testid, dialogs, text_of
from nicekit import emit


def open_list(view, uid=11, category=""):
  """Rules… of the categories window: the list of the tab's rules in the page (a task: it ends when the list closes)"""
  from slurp.web import category_rules
  async def run():
    with view.area:
      await category_rules.open_rules(view, uid, category)
  return asyncio.ensure_future(run())

def with_testid(user, name):
  """The open dialog with an element of that testid (None: none)"""
  return next((d for d in reversed(dialogs(user)) if by_testid(d, name) is not None), None)

async def listed(user, core, t=3):
  """Wait for the list -> its dialog"""
  await until(core, lambda: with_testid(user, "rules") is not None, t)
  return with_testid(user, "rules")

def table_of(dialog):
  from nicegui import ui
  return next(e for e in dialog.descendants() if isinstance(e, ui.table))

def rows(dialog):
  """The rows as the list shows them: (id, on, pattern, category, scope, match) with the texts of the cells"""
  plain = lambda cell: "".join(p["t"] for p in cell)
  return [(r["id"], plain(r["on"]), r["pattern"], r["category"], r["scope"], plain(r["match"])) for r in table_of(dialog).rows]

def chosen(dialog):
  return [r["id"] for r in table_of(dialog).selected]

def choose(dialog, rid):
  """A click on the rule's row"""
  table = table_of(dialog)
  emit(table, "rowClick", [{}, next(r for r in table.rows if r["id"] == rid), 0])

def double_click(dialog, rid):
  table = table_of(dialog)
  emit(table, "rowDblclick", [{}, next(r for r in table.rows if r["id"] == rid), 0])

def detail(dialog):
  return text_of(by_testid(dialog, "rules-detail"))

def button(box, words):
  """The button of box whose text ends with words (the icon in front)"""
  from nicegui import ui
  return next((b for b in box.descendants() if isinstance(b, ui.button) and b.text.endswith(words)), None)

def click(box, words):
  emit(button(box, words), "click", {})

async def form(user, core, t=3):
  """Wait for the rule form -> its dialog"""
  await until(core, lambda: with_testid(user, "rule-form") is not None, t)
  return with_testid(user, "rule-form")

def fields(dialog):
  """The form's pattern, category, scope (radio) and On (checkbox)"""
  from nicegui import ui
  inputs = [e for e in dialog.descendants() if isinstance(e, ui.input)]
  radio = next(e for e in dialog.descendants() if isinstance(e, ui.radio))
  check = next(e for e in dialog.descendants() if isinstance(e, ui.checkbox))
  return inputs[0], inputs[1], radio, check

def type_in(field, text):
  """The browser's user types into a field"""
  emit(field, f"update:{field.VALUE_PROP}", text)

def preview(dialog):
  return text_of(by_testid(dialog, "rule-preview"))

def error(dialog):
  return by_testid(dialog, "rule-error").text

def preview_classes(dialog):
  from nicegui import ui
  return [e.classes for e in by_testid(dialog, "rule-preview").descendants() if isinstance(e, ui.label)]

def changes(core):
  return [c[2] for c in core.calls if c[0] == "change_categories"]
