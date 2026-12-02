"""Which dialogs of Old files in scratch a click beside them closes (NiceGUI's simulated browser: the props Quasar's
QDialog gets; as test_dialogs.py): Touch's question asks, so it closes only by its buttons and Esc (Esc: as No). Quota's
(it only shows): test_dialogs_stage4a.py."""
import pytest

from categorykit import until, with_categories
from endpointkit import button, dialogs, top
from test_scratch_page import open_scratch, press, result, snap

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_touchs_question_asks(check, core):
  from test_pages import simulate
  with_categories(core)
  core.scratch_snap[11] = snap(res=result())
  async def scenario(user, server):
    window, view = await open_scratch(user, server, core)
    await until(core, lambda: window.table.rows, 2)
    press(window, window.touch_buttons["touch-all"])
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    check("Touch's question: a click beside it does not close it (its buttons and Esc do)", dialog and dialog.props.get(KEEP) is True
          and "persistent" not in dialog.props, dialog and dialog.props)
    check("…No closes it without an answer, its ? is the question's (ConfirmScreen)", button(dialog, "No") is not None
          and any(e.props.get("data-testid") == "help-ConfirmScreen" for e in dialog.descendants()))
    dialog.value = False # (Esc)
    ok = await until(core, lambda: not dialogs(user), 2)
    await until(core, lambda: False, 0.2)
    check("Esc: as No, nothing touched", ok and not [c for c in core.calls if c[0] == "scratch_touch"])
  simulate(core, scenario)

