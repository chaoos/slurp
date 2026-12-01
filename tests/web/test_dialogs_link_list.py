"""Which of the dialogs of the links' list and the drive a click beside them closes (NiceGUI's simulated browser: the
props Quasar's QDialog gets): those that ask (Disconnect's and Force unmount's questions, the window Map a directory
with its fields) close only by their buttons and Esc, and what was typed stays; the list of links only shows and
acts: a click beside it closes it too"""
import pytest

from endpointkit import button, by_testid, click, dialogs, text_of, top
from nicekit import emit
from test_link_list import open_list
from weblinkkit import opened, until, with_tabs

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_the_links_dialogs_that_ask_stay_open_on_a_click_beside(check, core):
  from nicegui import ui
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    await opened(user, server, core)
    shell = core.link("shell", "daint")
    session = core.session(shell)
    drive = core.xfer.drive_of(daint)
    await drive.mount("/home/me/mnt/daint", False)
    found = await open_list(user, core)
    await until(core, lambda: len(found.table.rows) == 2 and button(found.drive_box, "Force unmount") is not None, 3)
    check("the list of links (it shows and acts): a click beside it closes it", KEEP not in found.dialog.props and "persistent" not in found.dialog.props
          and button(found.dialog, "Close") is not None, found.dialog.props)
    async def asks(what, open_it, words, closes):
      open_it()
      await until(core, lambda: len(dialogs(user)) == 2 and words in text_of(top(user)), 3)
      dialog = top(user)
      check(f"{what}: its dialog opens, over the list", len(dialogs(user)) == 2 and dialog is not found.dialog and words in text_of(dialog), text_of(dialog)[:200])
      check(f"{what}: a click beside it does not close it (its buttons and Esc do)", dialog.props.get(KEEP) is True and "persistent" not in dialog.props, dialog.props)
      check(f"{what}: …with a button that closes it without an answer", button(dialog, closes) is not None, [b.text for b in dialog.descendants() if isinstance(b, ui.button)])
      return dialog
    async def close(dialog, closes):
      click(button(dialog, closes))
      await until(core, lambda: len(dialogs(user)) == 1, 3)
    emit(found.table, "rowClick", [{}, found.table.rows[1], 0])
    await close(await asks("Disconnect", lambda: click(found.buttons["disconnect"]), f"Disconnect session {session.id}", "No"), "No")
    await close(await asks("Force unmount", lambda: click(button(found.drive_box, "Force unmount")), "even if files are in use there?", "No"), "No")
    click(button(found.drive_box, "Unmount"))
    await until(core, lambda: button(found.drive_box, "⏏ Mount…") is not None, 3)
    window = await asks("Mount… (the window Map a directory)", lambda: click(button(found.drive_box, "⏏ Mount…")), "Map a directory: daint", "Close")
    path = by_testid(window, "drive-path")
    emit(path, "update:value", "/home/me/mnt/typed")
    found.draw()
    await until(core, lambda: False, 0.2)
    check("…what was typed stays while the page goes on drawing", path.value == "/home/me/mnt/typed" and window.value, path.value)
    await close(window, "Close")
    check("the list is still there under them", found.dialog.value and drive.calls == [("mount", "/home/me/mnt/daint", False, "", None), ("unmount", False)], drive.calls)
  simulate(core, scenario)
