"""Every dialog of the web UI is a sheet on a phone (web/narrow.py: DIALOGS), as far as its code tells: its card has a row of
buttons, or its ✕ in its first row, by the class the stylesheet knows them by; without it a phone shows a card in the
middle, as high as what is in it, its buttons below the screen. And no field takes the focus by itself under a finger. How
they look: tests/e2e/test_web_dialogs.py."""
import ast
import glob
import os
import re

import pytest

pytest.importorskip("nicegui")

from slurp.web import narrow, theme  # noqa: E402

WEB = os.path.dirname(os.path.abspath(theme.__file__))
ROWS = {"slurp-dialog-buttons", "slurp-dialog-top"} # (the class of the row of buttons, of a first row with the ✕)
SMALL = {"busy.py"} # (a spinner while something opens: a small card in the middle, nothing to tap)


def sources():
  for path in sorted(glob.glob(os.path.join(WEB, "*.py"))):
    with open(path) as f:
      yield os.path.basename(path), f.read()

def called(node):
  """The name a call calls ("dialog" of ui.dialog(), "asking" of asking()), None: no call"""
  return getattr(node.func, "attr", getattr(node.func, "id", None)) if isinstance(node, ast.Call) else None

def dialogs_of(tree):
  """The dialogs a module makes: [(line, the statements of its with, where its card is made; None: there is none)]. Made in
  the with of its card (with asking() as dialog, ui.card(): …), or before it (dialog = ui.dialog(); with dialog, ui.card(): …)"""
  parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
  found = []
  for call in ast.walk(tree):
    if not (called(call) == "asking" or called(call) == "dialog" and ast.unparse(call.func) == "ui.dialog"):
      continue
    node, names = call, set()
    while not isinstance(node, ast.stmt):
      node = parents[node]
    if isinstance(node, ast.Return): # (asking() itself: the dialogs are where it is called)
      continue
    if isinstance(node, ast.Assign):
      names = {ast.unparse(target) for target in node.targets}
      while not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        node = parents[node]
    withs = [w for w in ast.walk(node) if isinstance(w, ast.With) and any(called(c) == "card" for item in w.items for c in ast.walk(item.context_expr))
             and (not names or any(ast.unparse(item.context_expr) in names for item in w.items))]
    found.append((call.lineno, withs[0].body if withs else None))
  return sorted(found, key=lambda one: one[0])

def is_sheet(body):
  """Among the statements of a dialog's card: a row of the class, or the shared one (job_actions.buttons)"""
  inside = [node for statement in body for node in ast.walk(statement)]
  words = {word for node in inside if isinstance(node, ast.Constant) and isinstance(node.value, str) for word in node.value.split()}
  return bool(ROWS & words) or any(called(node) == "buttons" for node in inside)


def test_every_dialog_has_its_row(check):
  count = 0
  for name, text in sources():
    for line, body in dialogs_of(ast.parse(text)):
      count += 1
      if name in SMALL:
        continue
      check(f"{name}:{line}: a dialog has its card and in it a row of buttons (slurp-dialog-buttons), or its ✕ at the top (slurp-dialog-top)",
            body is not None and is_sheet(body))
  check("the dialogs were found", count > 50, count)


def test_what_is_no_sheet_is_found(check):
  """(the test above sees one that forgot it)"""
  one = lambda text: [body is not None and is_sheet(body) for _, body in dialogs_of(ast.parse(text))]
  check("made in its with: without, with, by the shared row", (
    one('with asking() as d, ui.card():\n  ui.button("Close")'), one('with ui.dialog() as d, ui.card():\n  with ui.row().classes("w-full slurp-dialog-buttons"):\n    pass'),
    one('with asking() as d, ui.card():\n  go = buttons(d, "Next", ok)')) == ([False], [True], [True]))
  before = 'def f(self):\n  self.d = ui.dialog().props("persistent")\n  with self.d, ui.card():\n    with ui.row().classes("%s"):\n      pass'
  check("made before its with", (one(before % "gap-2"), one(before % "slurp-dialog-buttons")) == ([False], [True]))
  check("its class in another dialog of the module does not count", one(before % "slurp-dialog-buttons" + '\n  with asking() as e, ui.card():\n    pass') == [True, False])


def test_no_field_takes_the_focus_under_a_finger(check):
  """The keyboard would come with the dialog, over half of it: a field with the cursor in it from the start says so by
  theme.AUTOFOCUS, which asks the browser whether a finger points there"""
  from nicegui.props import Props
  plain = [f"{name}:{number}" for name, text in sources() for number, line in enumerate(text.split("\n"), 1)
           if re.search(r"""["' ]autofocus\b""", line)]
  check("no field has it unconditionally", plain == [], plain)
  check("the fields that have it", sum(text.count("theme.AUTOFOCUS") for _, text in sources()) >= 14)
  check("…it is one prop, beside others", Props.parse(f"dense {theme.AUTOFOCUS} clearable") == {
    "dense": True, ":autofocus": "!matchMedia('(pointer: coarse)').matches", "clearable": True}, Props.parse(f"dense {theme.AUTOFOCUS} clearable"))


def test_what_scrolls_in_a_dialog(check):
  """job_actions.middle(): a part of a dialog on a phone, nothing on a wide page (its fields are the card's then)"""
  style = narrow.css()
  wide = "".join(part for part in style.split("@media ") if part.startswith(narrow.WIDE))
  rule = re.search(r"\.slurp-contents\b[^{}]*\{([^{}]*)\}", wide)
  check("a wide page: what is in it is in the card itself", rule is not None and rule[1].strip() == "display: contents;", wide)
  check("the sheets are in a phone's part only", narrow.DIALOGS in style.split(f"@media {narrow.NARROW} {{")[1] and style.count(narrow.DIALOGS) == 1)
