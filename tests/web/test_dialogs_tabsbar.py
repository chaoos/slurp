"""Which of the dialogs of the header's + and ✕ a click beside them closes (NiceGUI's simulated browser: the props
Quasar's QDialog gets): the close question of a tab asks, so it closes only by its buttons and Esc (the form of a new
tab is part A's: test_dialogs_sshform.py)."""
import pytest

from endpointkit import button, click, dialogs, top
from tabskit import opened, until, with_tabs
from test_tabsbar import press_close, question

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_the_close_question_stays_open_on_a_click_beside(check, core):
  from nicegui import ui
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    for uid, name in ((11, "a cluster's tab"), (10, "the local tab")):
      press_close(view, uid)
      dialog = await question(user, core)
      check(f"✕ of {name}: its question opens", dialog is not None and len(dialogs(user)) == 1)
      check(f"✕ of {name}: a click beside it does not close it (its buttons and Esc do)", dialog.props.get(KEEP) is True and "persistent" not in dialog.props
            and "no-esc-dismiss" not in dialog.props, dialog.props)
      closes = [b.text for b in dialog.descendants() if isinstance(b, ui.button)]
      check(f"✕ of {name}: …with a button that closes it without closing the tab, and the one that closes it", closes == ["No", "Close tab"], closes)
      click(button(dialog, "No"))
      await until(core, lambda: top(user) is None, 2)
      check(f"✕ of {name}: No: the question is gone, the tab stays", top(user) is None and dialog.is_deleted and uid in view.rows)
  simulate(core, scenario)
