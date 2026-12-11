"""Which of the connection window's dialogs a click beside them closes (NiceGUI's simulated browser: the props
Quasar's QDialog gets): the window only shows and acts, and asks nothing (Disconnect does not ask, as in the
terminal): a click beside it closes it too, and it has a Close; the list of links it opens is a dialog of its own of
the same kind, over it"""
import pytest

from endpointkit import button, by_testid, click, dialogs, top
from tabskit import opened, until, with_tabs
from test_connwindow import connection, row, window, window_of

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_the_connection_window_shows_and_asks_nothing(check, core):
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  daint.connection = connection()
  async def scenario(user, server):
    view = await opened(user, server, core)
    click(view.connection)
    win = await window(user, core)
    check("the connection window (it shows and acts): a click beside it closes it", win is not None and KEEP not in win.dialog.props and "persistent" not in win.dialog.props
          and button(win.dialog, "Close") is not None, win and win.dialog.props)
    click(win.buttons["disconnect"])
    ok = await until(core, lambda: row(win, "Status") == "not connected", 3)
    check("Disconnect asks nothing, as in the terminal: no dialog over the window", ok and dialogs(user) == [win.dialog], dialogs(user))
    click(win.buttons["links"])
    await until(core, lambda: len(dialogs(user)) == 2 and by_testid(top(user), "links-title") is not None, 3)
    found = top(user)
    check("Links…: the list, a dialog of its own over the window, which a click beside it closes too", len(dialogs(user)) == 2 and found is not win.dialog
          and KEEP not in found.props and "persistent" not in found.props and button(found, "Close") is not None, found.props)
    found.close() # (a click beside the list)
    await until(core, lambda: len(dialogs(user)) == 1, 3)
    check("…the window is still there under it", window_of(user) is win and win.dialog.value)
  simulate(core, scenario)
