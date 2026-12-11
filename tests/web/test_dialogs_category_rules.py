"""Which of the rules' dialogs a click beside them closes (NiceGUI's simulated browser: the props Quasar's QDialog
gets): the list only shows and acts (a click beside it closes it, it has Close); the form of a rule, Apply now's
choices and Delete's question ask: only their buttons and Esc close them, what was typed stays"""
import pytest

from categorykit import opened, until, with_categories
from rulekit import button, click, form, listed, open_list, with_testid

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_the_rules_dialogs(check, core):
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    open_list(view)
    rules = await listed(user, core)
    check("the list (it shows and acts): a click beside it closes it", rules is not None and KEEP not in rules.props and "persistent" not in rules.props
          and button(rules, "Close") is not None, rules and rules.props)
    asks = {"New…": ("rule-form", "Cancel"), "Edit…": ("rule-form", "Cancel"), "Apply now…": ("rule-apply", "Cancel"), "Delete": ("rule-question", "No")}
    for words, (testid, closes) in asks.items():
      click(rules, words)
      await until(core, lambda testid=testid: with_testid(user, testid) is not None, 2)
      dialog = with_testid(user, testid)
      check(f"{words}: its dialog asks: a click beside it does not close it (its buttons and Esc do)", dialog is not None and dialog.props.get(KEEP) is True,
            dialog and dialog.props)
      check(f"…{closes} closes it without an answer", dialog is not None and button(dialog, closes) is not None)
      if dialog is not None:
        click(dialog, closes)
        await until(core, lambda testid=testid: with_testid(user, testid) is None, 2)
    click(rules, "New…")
    f = await form(user, core)
    f.close() # (Esc: QDialog's own)
    ok = await until(core, lambda: with_testid(user, "rule-form") is None, 2)
    check("Esc closes the form, the list stays", ok and with_testid(user, "rules") is rules)
    check("nothing was changed", not [c for c in core.calls if c[0] == "change_categories"])
  simulate(core, scenario)
