"""The dialogs of the categories window (web/categories.py; NiceGUI's simulated browser): each asks (a name typed, a
question, the notes, the category picked), so a click beside it does not close it, only its buttons and Esc (as the
TUI's NameScreen, ConfirmScreen, NotesScreen, CategorizeScreen); what was typed stays."""
import pytest

from categorykit import opened, until, with_categories
from endpointkit import dialogs, top
from test_categories_page import press, window

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_the_windows_dialogs_ask(check, core):
  from nicegui import ui
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    await until(core, lambda: win.asked, 2)
    for name, b in (("New", win.new), ("Rename", win.rename), ("Delete", win.delete), ("Notes…", win.notes_edit), ("Categorize…", win.categorize)):
      await press(core, win, b)
      ok = await until(core, lambda: dialogs(user), 2)
      dialog = top(user)
      check(f"{name}: its dialog opens", ok and dialog is not None)
      if dialog is None:
        continue
      check(f"{name}: a click beside it does not close it (its buttons and Esc do)", dialog.props.get(KEEP) is True and "persistent" not in dialog.props,
            dialog.props)
      closes = [e.text for e in dialog.descendants() if isinstance(e, ui.button)]
      check(f"{name}: …with a button that closes it without an answer", "Cancel" in closes or "No" in closes, closes)
      dialog.close() # (Esc: Quasar closes it)
      ok = await until(core, lambda: not dialogs(user), 2)
      check(f"{name}: Esc closes it, nothing done", ok and not [c for c in core.calls if c[0] == "change_categories"])
  simulate(core, scenario)
