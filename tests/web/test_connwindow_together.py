"""The connection window with the parts around it, each as it is (web/connwindow.py with web/view.py, web/endpoints.py,
web/linklist.py, web/tabs.py; NiceGUI's simulated browser): opened by the name of a tab's row in the Endpoints while the
page shows Transfers; Links… of a window whose tab the page does not show; Disconnect from there (the tab's notice is
for the pages showing the tab); Reconnect shows the tab and its login in the page that asked; two browsers with the
window of one tab: both follow, one closes its own, the tab closed under the other. Against the app's own commands
over the stand-in app (fake_tabs.py)."""
import logging

import pytest

from endpointkit import button, by_testid, click, dialogs, text_of, to_endpoints, top
from nicekit import emit
from tabskit import came_through, notes, opened, until, view_of, with_tabs
from test_connwindow import connection, level_of, row, shown_buttons, tip, title_of, window, window_of

pytest.importorskip("nicegui")

from slurp.web import connwindow  # noqa: E402


def errors(caplog):
  """What was logged as an error or with a traceback (a handler of the page that raised: NiceGUI logs it)"""
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]


def test_from_the_endpoints_while_the_page_shows_transfers(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_tabs(core)
  daint.connection = connection()
  async def scenario(user, server):
    view = await opened(user, server, core)
    came_through(user, server, "w1")
    panel, endpoints = await to_endpoints(user, core)
    emit(endpoints.table, "open", "tab:daint")
    win = await window(user, core)
    check("the name of a tab's row in the Endpoints: the tab's connection window, as in the terminal; the page keeps showing Transfers", win is not None and win.uid == 11
          and view.in_transfers and title_of(win) == "Connection of the tab daint · ssh daint · ● healthy" and level_of(win)[0] == "good", (view.in_transfers, win and title_of(win)))
    check("…with all its buttons; Links… says that the page will show the tab", shown_buttons(win) == ["SSH settings…", "Links…", "Check…", "⇄ Reconnect", "⊘ Disconnect", "Close"]
          and tip(win, "links") == connwindow.LINKS_OTHER_TIP and tip(win, "links").endswith("(this page shows the tab then)"), tip(win, "links"))
    count = len(notes(user))
    click(win.buttons["disconnect"])
    ok = await until(core, lambda: row(win, "Status") == "not connected", 3)
    check("Disconnect from there: the app ends the session, the window stays and follows", ok and ("disconnect", 11) in core.calls and window_of(user) is win
          and view.in_transfers, (core.calls, row(win, "Status")))
    check("…the tab's notice is for the pages showing the tab: this one shows Transfers, and says nothing of its own", notes(user)[count:] == []
          and core.xfer.told[-1] == (11, "daint: disconnected from a browser (through web link w1): it stays so until Connect or Reconnect", "w1"), notes(user)[count:])
    click(win.buttons["links"])
    await until(core, lambda: len(dialogs(user)) == 2 and by_testid(top(user), "links-title") is not None, 3)
    check("Links…: the list is of the tab the page shows, so the page shows the window's tab first; the list over the window", len(dialogs(user)) == 2
          and not view.in_transfers and view.shown == 11 and by_testid(top(user), "links-title").text.startswith("Links: none."), (view.shown, text_of(top(user))[:80]))
    click(button(top(user), "Close"))
    await until(core, lambda: len(dialogs(user)) == 1 and tip(win, "links") == connwindow.LINKS_TIP, 3)
    check("…the window is there under it, of the tab the page shows now", window_of(user) is win and tip(win, "links") == connwindow.LINKS_TIP, tip(win, "links"))
    click(button(win.dialog, "Close"))
    await until(core, lambda: not dialogs(user), 3)
    panel, endpoints = await to_endpoints(user, core)
    await until(core, lambda: core.transfers()["endpoints"] is not None and view.in_transfers, 3) # (the snapshot has them again)
    emit(endpoints.table, "open", "tab:jureca")
    win = await window(user, core)
    check("back on Transfers: the window of another tab's row", win is not None and win.uid == 12 and view.in_transfers and title_of(win).endswith("· ● not connected"))
    count = len(notes(user))
    click(win.buttons["reconnect"])
    ok = await until(core, lambda: not dialogs(user) and not view.in_transfers and core.conn_viewers == {}, 3)
    said = "jureca: reconnect asked from a browser (through web link w1): its session ends, it logs in again"
    await until(core, lambda: said in notes(user), 2)
    check("Reconnect from there: the window closes, this page shows the tab and its login at once, and is told as a view showing it", ok and view.shown == 12
          and view.panels[12].asked and ("reconnect", 12) in core.calls and notes(user)[count:] == [said], (view.shown, core.calls, notes(user)[count:]))
    check("nothing raised in the page", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_two_browsers_with_the_window_of_one_tab(check, core, caplog):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_tabs(core)
  daint.connection = connection()
  async def scenario(user, server):
    view = await opened(user, server, core)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      theirs_view = view_of(other)
      came_through(user, server, "w1")
      came_through(other, server, "w2")
      click(view.connection)
      mine = await window(user, core)
      await to_endpoints(other, core) # (the other page shows Transfers: its window is opened from the Endpoints)
      emit(theirs_view.transfers_panel.endpoints.table, "open", "tab:daint")
      theirs = await window(other, core)
      check("two browsers, each with the window of the same tab: the app knows both", mine is not None and theirs is not None and mine is not theirs
            and core.conn_viewers == {(user.client.id, "connection"): 11, (other.client.id, "connection"): 11} and title_of(mine) == title_of(theirs), core.conn_viewers)
      counts = len(notes(user)), len(notes(other))
      click(theirs.buttons["disconnect"])
      ok = await until(core, lambda: row(mine, "Status") == "not connected" and row(theirs, "Status") == "not connected", 3)
      check("one disconnects the tab: both windows follow and stay", ok and window_of(user) is mine and window_of(other) is theirs and level_of(mine)[0] == "warn"
            and core.calls.count(("disconnect", 11)) == 1, (row(mine, "Status"), row(theirs, "Status")))
      said = "daint: disconnected from a browser (through web link w2): it stays so until Connect or Reconnect"
      await until(core, lambda: said in notes(user), 2)
      check("…the page showing the tab is told who did it; the one that shows Transfers is not (its window shows it)", notes(user)[counts[0]:] == [said]
            and notes(other)[counts[1]:] == [], (notes(user)[counts[0]:], notes(other)[counts[1]:]))
      daint.connection = connection("connecting")
      daint.attempts = 1
      await until(core, lambda: all((row(w, "Status") or "").startswith("connecting for") for w in (mine, theirs)), 3)
      check("the tab logs in again: both show it", all(title_of(w).endswith("· ● connecting") for w in (mine, theirs)), (title_of(mine), title_of(theirs)))
      click(button(mine.dialog, "Close"))
      await until(core, lambda: not dialogs(user) and len(core.conn_viewers) == 1, 3)
      daint.connection = connection()
      ok = await until(core, lambda: (row(theirs, "Status") or "").startswith("connected since"), 3)
      check("one closes its window: the other's is still shown and followed", ok and core.conn_viewers == {(other.client.id, "connection"): 11} and window_of(other) is theirs
            and not dialogs(user), core.conn_viewers)
      click(view.connection)
      mine = await window(user, core)
      click(mine.buttons["reconnect"])
      ok = await until(core, lambda: not dialogs(user) and ("reconnect", 11) in core.calls, 3)
      check("one reconnects the tab: its own window closes and its page shows the login; the other's window stays, its page keeps showing Transfers", ok
            and view.panels[11].asked and window_of(other) is theirs and theirs_view.in_transfers and not theirs_view.panels[11].asked, (core.calls, theirs_view.in_transfers))
      count = len(notes(other))
      await core.tab_close(11, by="w1")
      ok = await until(core, lambda: not dialogs(other) and core.conn_viewers == {}, 3)
      check("the tab is closed (by the first browser): the other's window says so and closes", ok and "daint: its tab is closed" in notes(other)[count:]
            and "tab daint closed from a browser (through web link w1)" in notes(other)[count:] and window_of(other) is None, notes(other)[count:])
      check("nothing raised in a page", errors(caplog) == [], errors(caplog))
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)


def test_a_page_that_goes_with_its_window_open(check, core):
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  daint.connection = connection()
  async def scenario(user, server):
    view = await opened(user, server, core)
    click(view.connection)
    win = await window(user, core)
    check("the window is shown", win is not None and len(core.conn_viewers) == 1)
    user.client.delete()
    server.pages.pop(user.client.id, None) # (as the server does when NiceGUI deletes the page)
    ok = await until(core, lambda: core.conn_viewers == {} and core.conn_data == {}, 3)
    check("its page is gone (the browser closed): the app builds no snapshot for it any more", ok, core.conn_viewers)
    win.draw() # (a publish that was on its way)
    check("…and what still reaches the window touches nothing", True)
  simulate(core, scenario)
