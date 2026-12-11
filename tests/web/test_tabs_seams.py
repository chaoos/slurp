"""The parts of M5's stage 1 together, each the real one (NiceGUI's simulated browsers, the app's own tab commands over
the stand-in app: fake_tabs.py): + → the SSH form → Add → the page shows the new tab; ✕ → the close question → closed,
in two browsers; the connection window → SSH settings… → the form over it → Save → the window follows, → Check… → the
check's dialog, → Links… → M4's list; the Endpoints (M3): New endpoint… → SSH → the form, a tab's Edit… → its form; a
tab closed by another browser while this one has its window, its form and its check open: all of them end, nothing
raises; "changed meanwhile" with two forms; a passphrase typed in the check's terminal and in the tab's login is in
no element, no message sent to the page, no notification, no log, nothing the app says."""
import json
import logging

import pytest

from endpointkit import button, by_testid, choose, click, closed, dialogs, field, opened, text_of, to_endpoints, top, type_in
from nicekit import emit
from tabskit import came_through, notes, ssh_home, until, with_tabs
from tabskit import opened as page
from test_connwindow import connection, row, title_of, window_of
from test_pages import core_typed
from test_sshform_check import ASKS, checks, terminal  # noqa: F401 (checks: a fixture)
from test_sshform_page import everything
from test_tabs_together import second_browser
from test_tabsbar import errors, press_close, question
from test_transfer_login import typed, written  # noqa: F401 (written: a fixture)

pytest.importorskip("nicegui")

from slurp import sshform as SF  # noqa: E402

SECRET = "hunter2-passphrase"


def form_in(user):
  """The SSH form open in the page (its dialog), None: none"""
  found = [d for d in dialogs(user) if by_testid(d, "ssh-form") is not None]
  return found[-1] if found else None

def check_in(user):
  """The check's dialog open in the page, None: none"""
  found = [d for d in dialogs(user) if by_testid(d, "ssh-check") is not None]
  return found[-1] if found else None

def result(dialog):
  return by_testid(dialog, "ssh-form-result").text

async def window(user, core, view, uid):
  """The connection window of the tab (the page shows it, a click on the header's words) -> its object"""
  view.tabs.set_value(str(uid))
  await until(core, lambda: view.shown == uid, 2)
  click(view.connection)
  await until(core, lambda: window_of(user) is not None and window_of(user).drawn, 3)
  return window_of(user)

def recorded(user):
  """What is sent to the page from now on (NiceGUI's messages: element updates, notifications, scripts) -> the list"""
  sent = []
  outbox = user.client.outbox
  emit_message = outbox._emit
  async def record(message):
    sent.append(json.dumps(message, default=str, ensure_ascii=False))
    await emit_message(message)
  outbox._emit = record
  return sent


def test_add_and_close_with_the_real_parts_in_two_browsers(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate, tab_labels
  caplog.set_level(logging.WARNING)
  ssh_home(tmp_path, monkeypatch)
  with_tabs(core)
  core.rows[1] = dict(core.rows[1], in_tui=True)
  async def scenario(user, server):
    view = await page(user, server, core)
    other = second_browser()
    try:
      await other.open("/")
      from tabskit import view_of
      theirs = view_of(other)
      came_through(user, server, "w1")
      came_through(other, server, "w2")
      click(next(b for b in view.tabs.parent_slot.parent.descendants() if getattr(b, "props", {}).get("data-testid") == "tab-add"))
      form = await opened(user, core)
      check("+: the real form of a new tab", form is form_in(user) and text_of(form).startswith(SF.NEW_TITLE) and button(form, "Add") is not None, text_of(form)[:60])
      type_in(field(form, "SSH destination"), "eiger")
      click(button(form, "Add"))
      await until(core, lambda: view.shown not in (10, 11, 12) and not dialogs(user) and len(theirs.rows) == 4, 3)
      uid = view.shown
      told = "tab eiger added from a browser (through web link w1): ssh eiger"
      check("Add: the form goes, this page shows the new tab with its login (it asked); the terminal keeps its tab", dialogs(user) == [] and view.rows[uid]["name"] == "eiger"
            and view.panels[uid].asked and ("add_cluster", "eiger", False) in core.calls and ("connect", uid) in core.calls, (view.shown, core.calls))
      check("…the other browser has the tab in its header and keeps showing its own; both hear who added it", theirs.shown == 11 and tab_labels(other)[-1] == "eiger ○"
            and notes(user)[-1] == told and notes(other)[-1] == told, (theirs.shown, tab_labels(other), notes(other)))
      press_close(theirs, uid)
      asked = await question(other, core)
      check("✕ in the other browser: the real close question, which says that another browser shows the tab", asked is not None
            and text_of(asked).startswith("Close the tab eiger?") and "browser" in text_of(asked), text_of(asked) if asked else None)
      click(button(asked, "Close tab"))
      await until(core, lambda: uid not in view.rows and uid not in theirs.rows, 3)
      told = "tab eiger closed from a browser (through web link w2)"
      check("Close tab: gone in both; this page goes back to the tab it showed before; both hear who closed it", ("close_cluster", uid) in core.calls
            and view.shown == 11 and theirs.shown == 11 and notes(user)[-1] == told and notes(other)[-1] == told and tab_labels(user) == tab_labels(other) == ["Local", "daint ●", "jureca ○"],
            (view.shown, notes(user)[-1:], tab_labels(user)))
      check("nothing raised", errors(caplog) == [], errors(caplog))
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)


def test_the_window_and_what_it_opens(check, core, monkeypatch, tmp_path, written, checks, caplog):  # noqa: F811
  from slurp.web import connwindow
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  ssh_home(tmp_path, monkeypatch)
  local, daint, jureca = with_tabs(core)
  daint.connection = connection() # (a session the window shows: its process, its course)
  async def scenario(user, server):
    view = await page(user, server, core)
    came_through(user, server, "w1")
    win = await window(user, core, view, 11)
    check("the connection window of daint, no command before its login", win is not None and row(win, "Before the login") is None, title_of(win))
    click(button(win.dialog, "SSH settings…"))
    form = await opened(user, core, 2)
    check("SSH settings…: the real form of the tab's settings, over the window", form is form_in(user) and text_of(form).startswith(SF.title("daint"))
          and button(form, "Save") is not None and win.dialog.value and len(dialogs(user)) == 2, text_of(form)[:60])
    type_in(field(form, SF.PRE_LOGIN[0]), "echo hi")
    click(button(form, "Save"))
    await until(core, lambda: form_in(user) is None and row(win, "Before the login") is not None, 3)
    check("Save: the form goes, the window follows (the command before the login is in it); every view hears it, with the command",
          form_in(user) is None and window_of(user) is win and row(win, "Before the login").startswith("echo hi") and daint.pre_login == "echo hi"
          and notes(user)[-1].startswith("the SSH settings of the tab daint were changed from a browser (through web link w1)") and "echo hi" in notes(user)[-1],
          (row(win, "Before the login"), notes(user)[-1:]))
    click(button(win.dialog, "Check…"))
    await until(core, lambda: check_in(user) is not None and "Enter passphrase: " in typed(written), 5)
    dialog = check_in(user)
    check("Check…: the real check's dialog, its command in its terminal (the tab's settings, the command before the login too)", dialog is not None
          and checks[0][-1] == ("daint", None, "echo hi", False) and window_of(user) is win, checks[0])
    click(button(dialog, "Close"))
    await until(core, lambda: check_in(user) is None, 3)
    click(button(win.dialog, "Links…"))
    await until(core, lambda: by_testid(top(user), "links-title") is not None, 3)
    links = top(user)
    check("Links…: M4's list, its own dialog over the window, of the tab (its drive first)", links is not None and links is not win.dialog
          and text_of(links).startswith("Drive of daint") and window_of(user) is win,
          text_of(links)[:80] if links else None)
    click(button(links, "Close"))
    await until(core, lambda: by_testid(top(user) or win.dialog, "links-title") is None, 3)
    click(button(win.dialog, "Close"))
    await until(core, lambda: not dialogs(user) and core.conn_viewers == {} and user.client.id not in connwindow.OPEN, 3)
    check("Close: nothing is open, the app follows no window", not dialogs(user) and core.conn_viewers == {}, core.conn_viewers)
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_the_endpoints_reach_the_real_form(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  ssh_home(tmp_path, monkeypatch)
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    panel, endpoints = await to_endpoints(user, core)
    click(next(b for b in endpoints.box.descendants() if getattr(b, "text", "").endswith("New endpoint…")))
    await until(core, lambda: top(user) is not None and button(top(user), "Next") is not None, 3)
    click(button(top(user), "Next")) # (SSH is chosen at first)
    await until(core, lambda: form_in(user) is not None, 3)
    form = form_in(user)
    check("New endpoint… → SSH → Next: the real form of a new tab", form is not None and text_of(form).startswith(SF.NEW_TITLE) and button(form, "Add") is not None,
          text_of(form)[:60] if form else None)
    click(button(form, "Cancel"))
    await closed(user, core)
    check("…Cancel: no tab, the page stays in Transfers", not dialogs(user) and view.in_transfers and len(view.rows) == 3 and not any(c[0] == "add_cluster" for c in core.calls))
    choose(endpoints, "daint")
    await until(core, lambda: endpoints.row is not None and endpoints.row.id == "tab:daint", 2)
    click(endpoints.buttons["edit"])
    await until(core, lambda: form_in(user) is not None, 3)
    form = form_in(user)
    check("a tab's row, Edit…: the real form of its SSH settings", form is not None and text_of(form).startswith(SF.title("daint")) and button(form, "Save") is not None,
          text_of(form)[:60] if form else None)
    click(button(form, "Cancel"))
    await closed(user, core)
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_a_tab_closed_under_its_window_its_form_and_its_check(check, core, monkeypatch, tmp_path, written, checks, caplog):  # noqa: F811
  """This browser has daint's connection window open, its SSH settings over it (something typed), the check of them
  over that (it waits for a passphrase); another browser closes daint"""
  from slurp.web import connwindow
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  ssh_home(tmp_path, monkeypatch)
  local, daint, jureca = with_tabs(core)
  daint.connection = connection() # (a session the window shows: its process, its course)
  async def scenario(user, server):
    view = await page(user, server, core)
    other = second_browser()
    try:
      await other.open("/")
      from tabskit import view_of
      theirs = view_of(other)
      came_through(other, server, "w2")
      win = await window(user, core, view, 11)
      click(button(win.dialog, "SSH settings…"))
      form = await opened(user, core, 2)
      type_in(field(form, SF.PRE_LOGIN[0]), "echo never")
      click(button(form, "Test"))
      await until(core, lambda: check_in(user) is not None and "Enter passphrase: " in typed(written), 5)
      dialog = check_in(user)
      ptys = list(server.shells.ptys)
      check("the window, the form and the check of daint open in this page, the check runs", len(dialogs(user)) == 3 and dialog is not None and len(ptys) == 1
            and ptys[0].running and core.conn_viewers == {(user.client.id, "connection"): 11}, (len(dialogs(user)), core.conn_viewers))
      count = len(notes(user))
      press_close(theirs, 11)
      click(button(await question(other, core), "Close tab"))
      ok = await until(core, lambda: 11 not in view.rows and not dialogs(user) and core.conn_viewers == {} and all(p.done for p in ptys), 5)
      check("the other browser closes daint: the window, the form and the check go, the check's command ended, the app follows no window", ok
            and window_of(user) is None and form.is_deleted and dialog.is_deleted and all(p.done for p in ptys) and not server.shells.ptys,
            (len(dialogs(user)), core.conn_viewers, [p.done for p in ptys]))
      check("…nothing saved; this page hears who closed the tab, once, and nothing more", daint_saved(core) is False
            and notes(user)[count:] == ["tab daint closed from a browser (through web link w2)"], notes(user)[count:])
      check("…the page, which showed no other tab, shows the one now in daint's place, as the terminal; nothing is left waiting", view.shown == 12
            and user.client.id not in connwindow.OPEN, view.shown)
      check("nothing raised or was logged as an error, in either page", errors(caplog) == [], errors(caplog))
    finally:
      await other.http_client.aclose()
  def daint_saved(core):
    return any("echo never" in message for _name, message, *_ in core.xfer.said)
  simulate(core, scenario)


def test_changed_meanwhile_with_two_forms(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  ssh_home(tmp_path, monkeypatch)
  local, daint, jureca = with_tabs(core)
  daint.connection = connection() # (a session the window shows: its process, its course)
  async def scenario(user, server):
    view = await page(user, server, core)
    other = second_browser()
    try:
      await other.open("/")
      from tabskit import view_of
      theirs = view_of(other)
      mine_win = await window(user, core, view, 11)
      click(button(mine_win.dialog, "SSH settings…"))
      mine = await opened(user, core, 2)
      their_win = await window(other, core, theirs, 11)
      click(button(their_win.dialog, "SSH settings…"))
      theirs_form = await opened(other, core, 2)
      type_in(field(theirs_form, SF.PRE_LOGIN[0]), "echo theirs")
      click(button(theirs_form, "Save"))
      await until(core, lambda: form_in(other) is None and daint.pre_login == "echo theirs", 3)
      type_in(field(mine, SF.PRE_LOGIN[0]), "echo mine")
      click(button(mine, "Save"))
      await until(core, lambda: "meanwhile" in result(mine), 3)
      check("two forms of daint: the other saved first; this Save is refused (changed meanwhile), the form stays with what was typed, nothing saved",
            result(mine) == SF.CHANGED_MEANWHILE.format(name="daint") and form_in(user) is mine and field(mine, SF.PRE_LOGIN[0]).value == "echo mine"
            and daint.pre_login == "echo theirs", (result(mine), daint.pre_login))
      check("…both windows follow the saved settings", (row(mine_win, "Before the login") or "").startswith("echo theirs")
            and (row(their_win, "Before the login") or "").startswith("echo theirs"), (row(mine_win, "Before the login"), row(their_win, "Before the login")))
      check("nothing raised", errors(caplog) == [], errors(caplog))
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)


def test_no_typed_secret_anywhere(check, core, monkeypatch, tmp_path, written, checks, caplog):  # noqa: F811
  """A passphrase typed in the check's terminal (Check… of the tab's window) and in the tab's login (a tab added from
  this browser): it goes to their pseudo terminals and nowhere else"""
  from nicegui import ui
  from test_pages import simulate
  caplog.set_level(logging.DEBUG)
  ssh_home(tmp_path, monkeypatch)
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    came_through(user, server, "w1")
    sent = recorded(user)
    click(next(b for b in view.tabs.parent_slot.parent.descendants() if getattr(b, "props", {}).get("data-testid") == "tab-add"))
    form = await opened(user, core)
    type_in(field(form, "SSH destination"), "eiger")
    click(button(form, "Add"))
    await until(core, lambda: view.shown not in (10, 11, 12) and not dialogs(user), 3)
    uid = view.shown
    # ---- the tab's login, in this browser (it asked)
    core.login = {"session": 7, "snapshot": b"\x1b[2J(eiger) Enter passphrase: ", "size": (80, 24), "done": False, "code": None, "title": "SSH login: eiger"}
    at = next(i for i, r in enumerate(core.rows) if r["id"] == uid)
    core.rows[at] = dict(core.rows[at], state="connecting", wanted=True, needs_login=False, login={"session": 7, "done": False, "code": None, "may_need_user": False})
    server.push(None, "tabs", core.tabs())
    await until(core, lambda: any(isinstance(e, ui.xterm) for e in view.panels[uid].box.descendants()) and "(eiger) Enter passphrase: " in typed(written), 3)
    login = next(e for e in view.panels[uid].box.descendants() if isinstance(e, ui.xterm))
    await core_typed(login, SECRET + "\r")
    await until(core, lambda: ("login_write", uid, (SECRET + "\r").encode()) in core.calls, 3)
    check("typed in the tab's login: to the login (the app's pseudo terminal)", ("login_write", uid, (SECRET + "\r").encode()) in core.calls)
    # ---- the check of the tab: Check… of its window
    del written[:]
    click(view.connection)
    await until(core, lambda: window_of(user) is not None and window_of(user).drawn, 3)
    click(button(window_of(user).dialog, "Check…"))
    await until(core, lambda: check_in(user) is not None and "Enter passphrase: " in typed(written), 5)
    emit(terminal(check_in(user)), "data", SECRET + "\r")
    await until(core, lambda: "verdict-42" in typed(written), 5)
    check("typed in the check's terminal: to the check (which got it)", f"got {len(SECRET)} characters" in typed(written), typed(written)[-200:])
    click(button(check_in(user), "Close"))
    await until(core, lambda: check_in(user) is None, 3)
    snapshot = repr(core.connection(uid)) + repr(core.tabs())
    places = {"an element's text, value or props": everything(user), "a message sent to the page": "\n".join(sent), "a notification": "\n".join(notes(user)),
              "what the terminal's xterm was sent": typed(written), "the log": caplog.text, "what the app said of the tab": repr(core.xfer.said) + repr(core.xfer.told)
              + repr(core.xfer.notes), "a snapshot": snapshot}
    check("the passphrase is nowhere: " + ", ".join(places), not [where for where, text in places.items() if SECRET in text],
          [where for where, text in places.items() if SECRET in text])
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)
