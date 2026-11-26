"""Which of the transfer wizard's dialogs a click beside them closes (as tests/web/test_dialogs.py: the props Quasar's
QDialog gets): none of them. The wizard and the path picker ask (what was typed or marked would be lost): only their
buttons and Esc close them; the tab's login over the wizard is a terminal: only its buttons (Esc is the login's)"""
import pytest

from transferkit import to_transfers, until, view_of
from wizardkit import button, opened, tabs

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_the_wizards_dialogs_stay_open_on_a_click_beside(check, core, tmp_path, monkeypatch):
  import gc
  from test_pages import simulate
  monkeypatch.setenv("HOME", str(tmp_path))
  tabs(core)
  async def scenario(user, server):
    from nicegui import background_tasks, ui
    from slurp.web.pathpick import PathPicker, pick_paths
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    w = await opened(user, core, [])
    check("the wizard: a click beside it does not close it (its buttons and Esc do)", w.dialog.props.get(KEEP) is True and "persistent" not in w.dialog.props
          and "no-esc-dismiss" not in w.dialog.props, w.dialog.props)
    check("…with a button that closes it without an answer", button(w.dialog, "Cancel") is not None)
    end = next(e for e in panel.snapshot()["endpoints"] if e["id"] == "local")
    view = view_of(user)
    for multi in (True, False):
      background_tasks.create(pick_paths(view, end, str(tmp_path), multi), name="pick", context=view.client)
      found = []
      await until(core, lambda: found.extend(o for o in gc.get_objects() if isinstance(o, PathPicker) and o.multi is multi and o.dialog.value) or found, 3)
      picker = found[0]
      what = "the sources" if multi else "the destination"
      check(f"the path picker ({what}): a click beside it does not close it", picker.dialog.props.get(KEEP) is True and "persistent" not in picker.dialog.props, picker.dialog.props)
      check("…with Cancel", any(isinstance(b, ui.button) and b.text == "Cancel" for b in picker.dialog.descendants()))
      picker.dialog.submit(None)
  simulate(core, scenario)
