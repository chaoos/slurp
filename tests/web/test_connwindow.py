"""The connection window of a tab in the web UI (web/connwindow.py; NiceGUI's simulated browser): the dialog of the
header's words of the connection, drawn from the tab's snapshot (the app's own, ui/webcore_tabs.py, over the stand-in
app: fake_tabs.py) with connview's title, rows and sections: a connected tab, one without a session, a connecting one
whose login waits (the web's words), a failed one with its site's status page as a link, a disconnected one, the local
tab; the border by its level; it follows the snapshot, a row in place; the app hears that it is shown and that it is
not, in every way out; its tab closed while it is open; its buttons: SSH settings… (the form), Links… (the list),
Check…, Reconnect (it closes, the page shows the tab's login), Disconnect (it stays), and what the app refuses"""
import asyncio
import gc
import time
import types
from collections import deque
from datetime import datetime, timedelta

import pytest

from endpointkit import button, by_testid, click, dialogs, text_of, top
from tabskit import came_through, notes, opened, until, with_tabs

pytest.importorskip("nicegui")

from slurp import connview as CV  # noqa: E402

KEEP = "no-backdrop-dismiss"
TCP = {"local": "10.0.0.2:51000", "peer": "148.187.1.1:22", "pid": 4711, "state": "ESTAB", "bytes_sent": 2048.0, "bytes_received": 4096.0,
       "rtt": 12.5, "retrans": None, "lastrcv": 300.0, "lastsnd": 1.0}


def connection(state="ready", **kw):
  """A tab's SSH connection as the window's rows read it"""
  now = time.monotonic()
  fields = dict(state=state, ready=state == "ready", wanted=True, error="", exit_code=None, user="me", hostname="daint01", home="/users/me",
                groups=["csstaff", "g1"], generation=2, started_at=datetime(2026, 12, 1, 10, 0, 0), ready_at=datetime.now() - timedelta(seconds=75),
                connecting_since=now - 12, bytes_sent=2048, bytes_received=4096, commands=7, pending=[], last_answer=now - 3, latencies=[0.012, 0.02],
                latency=0.012, proc=types.SimpleNamespace(pid=4711, poll=lambda: None), control_path="/tmp/slurp/cm-daint", argv=["ssh", "-M", "daint"],
                events=deque([(datetime(2026, 12, 1, 10, 0, 1), "connected as me@daint01"), (datetime(2026, 12, 1, 10, 5, 0), "the session ended")]),
                identity="me@daint01", responding=lambda: None)
  return types.SimpleNamespace(**{**fields, **kw})

def window_of(user):
  """The connection window of the user's page, as its object (web/connwindow.py's ConnectionWindow), while it is open"""
  from slurp.web.connwindow import ConnectionWindow
  return next((o for o in gc.get_objects() if isinstance(o, ConnectionWindow) and o.client is user.client and getattr(o, "dialog", None) is not None
               and not o.dialog.is_deleted and o.dialog.value), None)

async def window(user, core, t=3):
  """The window once it is open and has drawn its rows"""
  await until(core, lambda: window_of(user) is not None and window_of(user).drawn, t)
  return window_of(user)

async def open_window(user, core, view, uid=None):
  """A click on the header's words of the connection (uid: the page shows that tab first) -> the window"""
  if uid is not None:
    view.tabs.set_value(str(uid))
    await until(core, lambda: view.shown == uid, 2)
  click(view.connection)
  return await window(user, core)

def rows_of(win):
  """The rows as the page shows them: [(label, its text)], a section's title: (title, None); a line of the login's
  output has no label"""
  from slurp.web import connwindow
  return [("" if label == connwindow.LOGIN_LINE else elements[0].text, None if box is None else text_of(box))
          for label, _parts, elements, box in win.drawn]

def row(win, label):
  return dict(rows_of(win)).get(label)

def title_of(win):
  return text_of(by_testid(win.dialog, "conn-title"))

def level_of(win):
  """(the level the card says, its border: a bar on its left)"""
  return win.card.props.get("data-level"), dict(win.card._style).get("border-left")

def shown_buttons(win):
  from nicegui import ui
  return [b.text for b in win.dialog.descendants() if isinstance(b, ui.button) and b.visible]

def tip(win, name):
  """The tooltip of a button of the window (None: none)"""
  from nicegui import ui
  element = win.buttons[name]
  return next((t.text for t in win.dialog.descendants() if isinstance(t, ui.tooltip)
               and (t.props.get("target") == f"#{element.html_id}" or t.parent_slot.parent is element)), None)

def classes(box):
  """The classes of the texts in a row's box"""
  from nicegui import ui
  return [" ".join(e.classes) for e in box.descendants() if isinstance(e, ui.label)]


def test_the_window_of_a_connected_tab(check, core):
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  daint.connection = connection()
  core.tcp_answer = [TCP]
  async def scenario(user, server):
    view = await opened(user, server, core)
    click(view.connection)
    click(view.connection) # (a double click)
    win = await window(user, core)
    check("a click on the header's words of the connection: the window of the tab shown, once", win is not None and win.uid == 11 and len(dialogs(user)) == 1, dialogs(user))
    check("its title: the tab, its destination, its health in its colour", title_of(win) == "Connection of the tab daint · ssh daint · ● healthy"
          and classes(by_testid(win.dialog, "conn-title"))[-1] == "text-green-8 text-weight-bold", (title_of(win), classes(by_testid(win.dialog, "conn-title"))))
    check("its border by the level: good", level_of(win) == ("good", "4px solid var(--s-ok)"), level_of(win))
    check("the app hears that this page shows it", core.conn_viewers == {(user.client.id, "connection"): 11}, core.conn_viewers)
    await until(core, lambda: row(win, "Destination") == "daint → me@daint.alps.cscs.ch:22" and (row(win, "TCP") or "").startswith("10.0.0.2"), 3)
    rows = rows_of(win)
    check("the terminal's rows and sections, in its order", [label for label, _ in rows] == [
      "Status", "Logged in as", "Groups", "Session", "Destination", "Command channel", "Traffic", "Waiting", "Heartbeat",
      "SSH process on the machine slurp runs on", "Process", "Control socket", "Command", "TCP", "Events", "10:05:00", "10:00:01"], [label for label, _ in rows])
    texts = dict(rows)
    check("…the session: connected since when, who is logged in, the groups", texts["Status"].startswith("connected since ") and texts["Status"].endswith("(1 min 15 s)")
          and texts["Logged in as"] == "me on daint01 (home /users/me)" and texts["Groups"] == "csstaff, g1" and texts["Session"] == "number 2, started 10:00:00", texts)
    check("…the course of the connect is bold throughout, in its colour", "text-weight-bold" in win.drawn[0][3].classes
          and classes(win.drawn[0][3]) == ["text-green-8 text-weight-bold"], classes(win.drawn[0][3]))
    check("…what ssh makes of the destination (ssh -G, asked by the app, a moment later)", texts["Destination"] == "daint → me@daint.alps.cscs.ch:22")
    check("…the command channel", texts["Traffic"] == "2.0 kB sent, 4.1 kB received, 7 commands (all sessions)" and texts["Waiting"].startswith("0 commands, last answer 3 s ago")
          and texts["Heartbeat"].startswith("round trip 20 ms (average 16 ms, max 20 ms of 2)"), texts)
    check("…the ssh process of the machine slurp runs on, titled so: its pid, control socket, command line, TCP connection", texts["Process"] == "pid 4711, running"
          and texts["Control socket"] == "/tmp/slurp/cm-daint" and texts["Command"] == "ssh -M daint"
          and texts["TCP"] == "10.0.0.2:51000 → 148.187.1.1:22 (ESTAB)\n2.0 kB sent, 4.1 kB received (the whole connection, shells included)\nrtt 12.5 ms, last data received 0.3 s ago"
          and texts["SSH process on the machine slurp runs on"] is None, texts)
    events = {label: classes(box) for label, _parts, _elements, box in win.drawn if box is not None}
    check("…the events, the newest first, an end red, a login green", texts["10:05:00"] == "the session ended" and events["10:05:00"] == ["text-red-8"]
          and texts["10:00:01"] == "connected as me@daint01" and events["10:00:01"] == ["text-green-8"], events)
    note = by_testid(win.dialog, "conn-note")
    check("whose ssh it is: said under the title", note.visible and note.text == "What ssh makes of the destination, the ssh process and its TCP connection are "
          "those of the machine slurp runs on.", note.text)
    check("its buttons: SSH settings…, Links…, Check…, Reconnect, Disconnect, Close", shown_buttons(win) == [
      "SSH settings…", "Links…", "Check…", "Reconnect", "Disconnect", "Close"], shown_buttons(win))
    check("…with the terminal's tooltips, Reconnect's without its key", tip(win, "check") == CV.CHECK_TIP and tip(win, "reconnect") == "end the session and log in again"
          and tip(win, "settings") == CV.SETTINGS_TIP and tip(win, "links").startswith("the links and the drive of this tab")
          and not tip(win, "links").endswith("then)") and tip(win, "disconnect") is None, {name: tip(win, name) for name in win.buttons})
    check("it only shows and acts: a click beside it closes it too", KEEP not in win.dialog.props and "persistent" not in win.dialog.props, win.dialog.props)
    check("nothing of it names the terminal's keys or pane", "(R)" not in text_of(win.dialog) and "pane" not in text_of(win.dialog) and "this machine" not in text_of(win.dialog))
    click(button(win.dialog, "Close"))
    ok = await until(core, lambda: not dialogs(user) and core.conn_viewers == {}, 3)
    check("Close: gone, and the app hears that no page shows it (no snapshot is built any more)", ok and core.connection(11) is None, (dialogs(user), core.conn_viewers))
    win = await open_window(user, core, view)
    win.dialog.close() # (a click beside it, Esc)
    ok = await until(core, lambda: not dialogs(user) and core.conn_viewers == {}, 3)
    check("closed by a click beside it: the same", ok and window_of(user) is None, core.conn_viewers)
  simulate(core, scenario)


def test_it_follows_the_tab_through_its_states(check, core, monkeypatch):
  from nicegui import ui
  from test_pages import simulate
  pages = {"jureca": "https://status.example.org"}
  monkeypatch.setattr("slurp.sites.status_page", lambda name, destination: pages.get(name))
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await open_window(user, core, view, 12)
    await until(core, lambda: row(win, "Destination") == "jureca → me@daint.alps.cscs.ch:22", 3)
    check("a tab without a session: not connected, the border warns", title_of(win) == "Connection of the tab jureca · ssh jureca · ● not connected"
          and level_of(win) == ("warn", "4px solid var(--s-warn)") and rows_of(win) == [("Status", "not connected"), ("Destination", "jureca → me@daint.alps.cscs.ch:22")],
          (title_of(win), level_of(win), rows_of(win)))
    check("…the course of a connect is not bold while there is none, as in the terminal", "text-weight-bold" not in win.drawn[0][3].classes
          and classes(win.drawn[0][3]) == ["text-grey-6"], (win.drawn[0][3].classes, classes(win.drawn[0][3])))
    check("…its buttons are the terminal's all the same", shown_buttons(win) == ["SSH settings…", "Links…", "Check…", "Reconnect", "Disconnect", "Close"], shown_buttons(win))
    status, grid, scroll = win.drawn[0][3], win.grid, win.grid.parent_slot.parent
    # ---- it logs in: the snapshot is the app's, each second
    jureca.connection = connection("connecting", events=deque())
    jureca.attempts = 1
    await until(core, lambda: (row(win, "Status") or "").startswith("connecting for"), 3)
    check("connecting: for how long, which attempt; the title and the border follow", row(win, "Status") == "connecting for 12 s (attempt 1)"
          and title_of(win).endswith("· ● connecting") and level_of(win)[0] == "warn", (row(win, "Status"), title_of(win)))
    check("…bold throughout now, what follows in its own colour", "text-weight-bold" in win.drawn[0][3].classes, win.drawn[0][3].classes)
    check("…drawn in place: the row's own elements, the grid and what scrolls it are the same ones", win.drawn[0][3] is status and not status.is_deleted and win.grid is grid
          and not scroll.is_deleted)
    jureca.login_terminal = types.SimpleNamespace(vt=types.SimpleNamespace(display=["me@jureca's password:   ", "   "]))
    await until(core, lambda: "the login may wait" in (row(win, "Status") or ""), 3)
    check("its login printed something: it may wait for input, in a page's words (the tab's login, not the terminal's pane)", row(win, "Status")
          == "connecting for 12 s (attempt 1) · the login may wait for input: answer it in the tab's login (close this window)", row(win, "Status"))
    labels = [label for label, _ in rows_of(win)]
    check("…the login's last output, as the terminal shows it", labels[labels.index("Login output"):labels.index("Events")] == ["Login output", ""]
          and ("", "me@jureca's password:") in rows_of(win), rows_of(win))
    from slurp.web import connwindow, theme
    lines = [box for label, _parts, _elements, box in win.drawn if label == connwindow.LOGIN_LINE]
    check("…as code: one block across the window, in a font of equal widths (theme: slurp-login-line)", len(lines) == 1
          and "slurp-login-line" in lines[0].classes and ".slurp-login-line { grid-column: 1 / -1; font-family: monospace" in theme.CSS, [b.classes for b in lines])
    jureca.attempts = 2
    await until(core, lambda: "status page" in (row(win, "Status") or ""), 3)
    links = [e for e in win.drawn[0][3].descendants() if isinstance(e, ui.link)]
    check("a second attempt: the cluster may be down, its site's status page as a link that opens a new browser tab", row(win, "Status").endswith(
      "\nThe cluster may be down or in maintenance: check its status page https://status.example.org (a click opens it)") and len(links) == 1
          and links[0].props.get("href") == "https://status.example.org" and links[0].props.get("target") == "_blank" and links[0].text == "https://status.example.org",
          (row(win, "Status"), [l.props for l in links]))
    pages["jureca"] = "javascript:alert(1)"
    await until(core, lambda: "javascript" in (row(win, "Status") or ""), 3)
    check("…what is no web address is text, not a link", not [e for e in win.drawn[0][3].descendants() if isinstance(e, ui.link)] and "javascript:alert(1)" in row(win, "Status"))
    pages["jureca"] = "https://status.example.org"
    # ---- connected
    jureca.connection = connection(events=deque([(datetime(2026, 12, 1, 10, 0, 1), "connected as me@daint01")]))
    jureca.attempts, jureca.login_terminal = 0, None
    await until(core, lambda: (row(win, "Status") or "").startswith("connected since"), 3)
    check("connected: healthy, the border good, no login output any more", title_of(win).endswith("· ● healthy") and level_of(win) == ("good", "4px solid var(--s-ok)")
          and "Login output" not in dict(rows_of(win)) and row(win, "10:00:01") == "connected as me@daint01", (title_of(win), rows_of(win)))
    before = {label: box for label, _parts, _elements, box in win.drawn}
    jureca.connection.events.append((datetime(2026, 12, 1, 11, 0, 0), "heartbeat: no answer for 30 s"))
    jureca.connection.bytes_sent = 4096
    await until(core, lambda: row(win, "11:00:00") is not None, 3)
    labels = [label for label, _ in rows_of(win)]
    now = {label: box for label, _parts, _elements, box in win.drawn}
    check("an event came: it is the first of the events; the rows above keep their elements, their values follow", labels[labels.index("Events"):] == ["Events", "11:00:00", "10:00:01"]
          and all(now[label] is before[label] and (box is None or not box.is_deleted) for label, box in before.items() if label not in ("Events", "10:00:01"))
          and row(win, "Traffic").startswith("4.1 kB sent") and before["10:00:01"].is_deleted, (labels, row(win, "Traffic")))
    jureca.connection.responding = lambda: 45.0
    await until(core, lambda: "no answer" in (row(win, "Status") or ""), 3)
    check("no answer to the heartbeat: bad", row(win, "Status").startswith("connected, but no answer to the heartbeat for 45 s") and level_of(win) == ("bad", "4px solid var(--s-err)")
          and title_of(win).endswith("· ● no answer for 45 s") and classes(win.drawn[0][3]) == ["text-red-8 text-weight-bold"], (row(win, "Status"), level_of(win)))
    # ---- lost, reconnecting
    jureca.connection = connection("broken", error="Connection refused", exit_code=255)
    jureca.attempts, jureca.broken_at = 3, time.monotonic()
    await until(core, lambda: (row(win, "Status") or "").startswith("failed"), 3)
    check("lost: why, the next attempt counted down, the status page; bad", row(win, "Status").startswith("failed: Connection refused (ssh exit code 255) · next attempt in ")
          and "check its status page https://status.example.org" in row(win, "Status") and title_of(win).endswith("· ● connection lost") and level_of(win)[0] == "bad"
          and row(win, "Session") == "number 2, started 10:00:00, reconnect attempts 3", (row(win, "Status"), title_of(win)))
    jureca.broken_at = time.monotonic() - 100
    await until(core, lambda: "· reconnecting" in (row(win, "Status") or ""), 3)
    check("…the wait is over: reconnecting", "· reconnecting" in row(win, "Status"), row(win, "Status"))
    jureca.connection = connection("closed", wanted=False)
    await until(core, lambda: (row(win, "Status") or "").startswith("disconnected"), 3)
    check("disconnected: Reconnect logs in again", row(win, "Status") == "disconnected (closed) · Reconnect logs in again" and title_of(win).endswith("· ● disconnected")
          and level_of(win)[0] == "bad", (row(win, "Status"), title_of(win)))
    # ---- renamed, with full settings and a command before the login
    jureca.name, jureca.pre_login, jureca.ssh = "JSC", "jsc-key sign", {"host": "jureca.fz-juelich.de", "user": "me1", "port": "", "jump": "", "identities": [], "options": [], "name": "JSC"}
    await until(core, lambda: title_of(win).startswith("Connection of the tab JSC"), 3)
    check("its settings changed (another view saved them): the title and the rows follow, in a page's words", row(win, "Before the login")
          == "jsc-key sign  (runs in the login's terminal before every login)" and row(win, "SSH settings") == "-l me1 jureca",
          (title_of(win), row(win, "Before the login"), row(win, "SSH settings")))
  simulate(core, scenario)


def test_the_local_tab(check, core):
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await open_window(user, core, view, 10)
    rows = rows_of(win)
    check("the local tab: one row", title_of(win) == "Connection of the tab Local · ● local" and len(rows) == 1 and rows[0][0] == "Machine"
          and rows[0][1].startswith("local (") and rows[0][1].endswith("), commands run directly, no SSH"), (title_of(win), rows))
    check("…no Check…, Reconnect, Disconnect, SSH settings… (it has no SSH connection): the list of links, and Close", shown_buttons(win) == ["Links…", "Close"]
          and level_of(win)[0] == "good" and not by_testid(win.dialog, "conn-note").visible, shown_buttons(win))
  simulate(core, scenario)


def test_the_buttons(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.web import sshform
  local, daint, jureca = with_tabs(core)
  daint.connection = connection()
  async def scenario(user, server):
    view = await opened(user, server, core)
    came_through(user, server, "w1")
    win = await open_window(user, core, view)
    calls, waits = [], []
    async def edit_settings(v, uid):
      calls.append(("settings", v, uid))
      return False
    async def open_check(v, check):
      calls.append(("check", v, check))
    monkeypatch.setattr(sshform, "edit_settings", edit_settings)
    monkeypatch.setattr(sshform, "open_check", open_check)
    click(win.buttons["settings"])
    await until(core, lambda: calls, 2)
    check("SSH settings…: the tab's form (part A's), the window stays", calls == [("settings", view, 11)] and window_of(user) is win, calls)
    click(win.buttons["check"])
    await until(core, lambda: len(calls) == 2, 2)
    check("Check…: the check of the tab's connection as it is set up (the app's command line), in a terminal of this page; the window stays", calls[1][:2] == ("check", view)
          and calls[1][2]["what"] == "daint" and calls[1][2]["title"] == "Check of the connection to daint" and "slurp.cluster.sshcheck" in calls[1][2]["argv"]
          and window_of(user) is win, calls[1:])
    click(win.buttons["links"])
    await until(core, lambda: len(dialogs(user)) == 2 and by_testid(top(user), "links-title") is not None, 3)
    check("Links…: the list of the tab's links and its drive, a dialog of its own over the window", len(dialogs(user)) == 2 and top(user) is not win.dialog
          and by_testid(top(user), "links-title") is not None and view.shown == 11, [text_of(d)[:60] for d in dialogs(user)])
    click(button(top(user), "Close"))
    await until(core, lambda: len(dialogs(user)) == 1, 3)
    check("…closed: the window is there as it was", window_of(user) is win and core.conn_viewers == {(user.client.id, "connection"): 11}, core.conn_viewers)
    # ---- what the app refuses
    real_reconnect, real_disconnect = core.tab_reconnect, core.tab_disconnect
    async def refuses(uid, by=""):
      return "the lab is closed"
    async def ending(uid, by=""):
      raise RuntimeError("no loop")
    monkeypatch.setattr(core, "tab_reconnect", refuses)
    click(win.buttons["reconnect"])
    await until(core, lambda: any("the lab is closed" in m for m in notes(user)), 2)
    check("Reconnect refused: said with the tab's name, the window stays", notes(user)[-1] == "daint: the lab is closed" and window_of(user) is win
          and not view.panels[11].asked and win.buttons["reconnect"].enabled, notes(user))
    monkeypatch.setattr(core, "tab_disconnect", ending)
    click(win.buttons["disconnect"])
    await until(core, lambda: any("slurp is ending" in m for m in notes(user)), 2)
    check("slurp is ending: said", notes(user)[-1] == "daint: slurp is ending" and window_of(user) is win, notes(user))
    monkeypatch.setattr(core, "tab_reconnect", real_reconnect)
    # ---- Disconnect: the window stays and follows
    async def slow(uid, by=""):
      waits.append(uid)
      await asyncio.sleep(0.2)
      return await real_disconnect(uid, by=by)
    monkeypatch.setattr(core, "tab_disconnect", slow)
    count = len(notes(user))
    click(win.buttons["disconnect"])
    click(win.buttons["disconnect"]) # (a double click)
    ok = await until(core, lambda: row(win, "Status") == "not connected", 3)
    check("Disconnect: the app ends the session, once; the window stays and shows it", ok and core.calls.count(("disconnect", 11)) == 1 and waits == [11]
          and window_of(user) is win and title_of(win).endswith("· ● not connected") and level_of(win)[0] == "warn", (core.calls, waits, rows_of(win)))
    said = "daint: disconnected from a browser (through web link w1): it stays so until Connect or Reconnect"
    check("…who did it is the web link the page came through; the app tells the views showing the tab, the page says nothing of its own", core.xfer.told[-1] == (11, said, "w1")
          and notes(user)[count:] == [said], notes(user)[count:])
    click(win.buttons["disconnect"])
    await until(core, lambda: notes(user)[-1] == "daint is not connected", 2)
    check("…again: refused by the app, said", notes(user)[-1] == "daint is not connected" and core.calls.count(("disconnect", 11)) == 1, notes(user))
    # ---- Reconnect: the window closes, the page shows the tab and its login
    view.tabs.set_value("10")
    await until(core, lambda: view.shown == 10, 2)
    count = len(notes(user))
    click(win.buttons["reconnect"])
    ok = await until(core, lambda: not dialogs(user) and core.conn_viewers == {}, 3)
    check("Reconnect: the app logs in again; the window closes (the app hears it), the page shows the tab, its login at once", ok and ("reconnect", 11) in core.calls
          and view.shown == 11 and view.panels[11].asked and window_of(user) is None, (core.calls, view.shown, dialogs(user)))
    said = "daint: reconnect asked from a browser (through web link w1): its session ends, it logs in again"
    await until(core, lambda: said in notes(user), 2)
    check("…told by the app to the views showing the tab, with who asked", core.xfer.told[-1] == (11, said, "w1") and notes(user)[count:] == [said], notes(user)[count:])
  simulate(core, scenario)


def test_its_tab_is_closed_meanwhile(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.web import connwindow, sshform
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await open_window(user, core, view, 12)
    forms = []
    async def edit_settings(v, uid): # (a form of the tab, open over the window: its own dialog)
      from nicegui import ui
      with ui.dialog() as form, ui.card():
        ui.label("the form")
      forms.append(form)
      form.open()
      await form
    monkeypatch.setattr(sshform, "edit_settings", edit_settings)
    click(win.buttons["settings"])
    await until(core, lambda: len(dialogs(user)) == 2, 2)
    await core.tab_close(12, by="")
    ok = await until(core, lambda: window_of(user) is None and win.dialog.is_deleted and core.conn_viewers == {}, 3)
    check("its tab closed while the window is open: it closes, the app hears that no page shows it; said is who closed the tab, once, and nothing more",
          ok and notes(user)[-1] == "tab jureca closed from a browser" and notes(user).count("tab jureca closed from a browser") == 1
          and not any("its tab is closed" in n for n in notes(user)) and 12 not in view.rows, notes(user))
    check("…what a button of it opened is not its own: it stays, to end its own way", forms and not forms[0].is_deleted and forms[0].value and dialogs(user) == forms, dialogs(user))
    forms[0].close()
    await until(core, lambda: not dialogs(user), 2)
    with view.area:
      await connwindow.open_connection(view, 12)
    check("the window of a tab that is closed: said, nothing opens", notes(user)[-1] == "its tab is closed" and not dialogs(user) and core.conn_viewers == {}, notes(user))
    # (closed between the click and the app's answer)
    real = core.connection_shown
    async def shown(viewer, uid):
      await core.tab_close(uid, by="")
      return await real(viewer, uid)
    monkeypatch.setattr(core, "connection_shown", shown)
    count = len(notes(user))
    with view.area:
      await connwindow.open_connection(view, 11)
    check("…closed while the window was being opened: said, nothing opens, nothing stays shown", "its tab is closed" in notes(user)[count:] and not dialogs(user)
          and core.conn_viewers == {} and connwindow.OPEN == set(), (notes(user)[count:], core.conn_viewers))
    # (a button of a window whose tab just went)
    monkeypatch.setattr(core, "connection_shown", real)
    win = await open_window(user, core, view, 10)
    check("the page shows another tab, its window opens", win is not None and win.uid == 10)
  simulate(core, scenario)


def test_slurp_ends(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.web import connwindow
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    async def ending(*args, **kw):
      raise RuntimeError("no loop")
    monkeypatch.setattr(core, "connection_shown", ending)
    monkeypatch.setattr(core, "connection_unshown", ending)
    with view.area:
      await connwindow.open_connection(view, 11)
    check("slurp is ending as the window opens: nothing opens, nothing raises", not dialogs(user) and connwindow.OPEN == set())
  simulate(core, scenario)


def test_the_login_output_in_a_page_that_came_through_cloudflare(check, core):
  """The login's last lines are shown to any page that opens the window: in one that came through a Cloudflare web
  link, said there, as over the tab's shared login (decision L1.10 of M5)"""
  from nicegui import ui
  from test_pages import simulate
  from slurp.web import connwindow
  local, daint, jureca = with_tabs(core)
  jureca.connection = connection("connecting", events=deque())
  jureca.attempts = 1
  jureca.login_terminal = types.SimpleNamespace(vt=types.SimpleNamespace(display=["me@jureca's password:   ", "   "]))
  core.cloudflare = frozenset({"w9"})
  def note_of(win):
    return [e.text for e in win.dialog.descendants() if isinstance(e, ui.label) and e.props.get("data-testid") == "cloudflare-note"]
  async def scenario(user, server):
    view = await opened(user, server, core)
    came_through(user, server, "w1")
    win = await open_window(user, core, view, 12)
    await until(core, lambda: "Login output" in dict(rows_of(win)), 3)
    check("a page that came through an SSH web link: the login's output, no note", ("", "me@jureca's password:") in rows_of(win) and note_of(win) == [], note_of(win))
    win.dialog.close()
    await until(core, lambda: window_of(user) is None and user.client.id not in connwindow.OPEN, 2)
    came_through(user, server, "w9")
    win = await open_window(user, core, view)
    await until(core, lambda: "Login output" in dict(rows_of(win)), 3)
    labels = [e.text for e in win.grid.descendants() if isinstance(e, ui.label)]
    at = labels.index("Login output") if "Login output" in labels else -1
    check("through a Cloudflare web link: the note right under the section's title, above its lines", note_of(win) == [connwindow.LOGIN_CLOUDFLARE] and at >= 0
          and labels[at + 1] == connwindow.LOGIN_CLOUDFLARE and "me@jureca's password:" in labels[at + 2:], labels)
    jureca.connection = connection(events=deque([(datetime(2026, 12, 1, 10, 0, 1), "connected as me@daint01")]))
    jureca.attempts, jureca.login_terminal = 0, None
    await until(core, lambda: "Login output" not in dict(rows_of(win)), 3)
    check("…connected: no login output, no note", note_of(win) == [], note_of(win))
  simulate(core, scenario)
