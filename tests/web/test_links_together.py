"""The links' parts of the web UI together, each as it is (no stand-in for another part), in NiceGUI's simulated
browser: Shell on the cluster → From your own terminal… → the setup (web/linksetup.py) → Create link → the link's
window (web/linkwindow.py) with Copy; the header's control → the list (web/linklist.py) with the link, its session and
the tab's drive, a link's window over the list, Disconnect, Extend, Revoke; a link made in slurp's terminal that
appears in an open list; Map a directory… (web/drive.py) → Make a link… → the setup of a drive → its window → Set up
the helper…; This slurp in your browser… → a web link → its window; the warning before it ends → Extend; a setup
closed while the app makes the link; two browsers, one revoking the link the other came through. Neither a password
nor a token is anywhere in a page or in what is sent to it, except in a Copy on its way to the clipboard and the
helper's link on its way to the helper. Against the app's own commands over a real ShareManager whose links start
nothing (fake_links.py)."""
import asyncio
import logging

import pytest

from endpointkit import button, by_testid, click, closed, dialogs, text_of, top
from nicekit import emit
from test_link_list import Conn, cells, choose, list_of, rows_of
from test_link_window import Browser, commands_of, copy_of, state_of
from weblinkkit import came_through, control_of, notes, opened, until, with_tabs

pytest.importorskip("nicegui")
pytest.importorskip("asyncssh")

from slurp import linkview as LV  # noqa: E402


def page_button(view, uid, text):
  """A button of a tab's panel (beside its subtabs) whose label ends with text"""
  from nicegui import ui
  return next(e for e in view.panels[uid].box.descendants() if isinstance(e, ui.button) and (e.text or "").endswith(text))

async def dialog_with(user, core, testid, n=1, t=3):
  """The dialog on top once n are open and it has an element with that test id -> it (None: not)"""
  await until(core, lambda: len(dialogs(user)) >= n and by_testid(top(user), testid) is not None, t)
  found = top(user)
  return found if found is not None and by_testid(found, testid) is not None else None

def made(core, before):
  """The links the app has now that it had not before"""
  return [l for l in core.manager_links.links if l not in before]

def errors(caplog):
  """What was logged as an error or with a traceback (a handler of the page that raised: NiceGUI logs it)"""
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]


def test_a_shell_link_from_the_tab_to_its_window_and_the_list(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    browser = Browser(user)
    control = control_of(user)
    # ---- Shell on the cluster → From your own terminal… → the setup → Create link → the link's window
    click(page_button(view, 11, "Shell on the cluster"))
    await until(core, lambda: top(user) is not None and button(top(user), "From your own terminal…") is not None, 3)
    click(button(top(user), "From your own terminal…"))
    setup = await dialog_with(user, core, "link-setup")
    check("Shell on the cluster → From your own terminal…: the setup of a link to the tab's shell", setup is not None and len(dialogs(user)) == 1
          and text_of(setup).startswith("Shell from your own terminal: shell on user@daint"), setup and text_of(setup)[:80])
    click(button(setup, "Create link"))
    window = await dialog_with(user, core, "link-state")
    links = made(core, [])
    link = links[0] if links else None
    check("Create link: one link, made by the app; the setup closed, the link's window is open in its place", len(links) == 1 and window is not None and len(dialogs(user)) == 1
          and by_testid(window, "link-title").text == f"Link {link.id}: shell · shell on user@daint", (len(links), window and text_of(window)[:80]))
    check("…said once, by the app, to this browser and the terminal", [m for m in notes(user) if "made from a browser" in m] ==
          [m for m in notes(user) if m.startswith(f"link {link.id} (shell on user@daint) made from a browser: until ")] and sum("made from a browser" in m for m in notes(user)) == 1
          and any("made from a browser" in n[0] for n in core.xfer.notes), notes(user))
    check("…its relay is not ready yet: the commands are still to come; the password as dots", text_of(by_testid(window, "link-commands")) == LV.COMMANDS_WAIT
          and state_of(window)["Password"] == LV.MASK and state_of(window)["Relay"].startswith("connecting to the relay"), state_of(window))
    core.ready(link)
    await until(core, lambda: "link-command-0" in commands_of(window))
    check("the relay ready: the commands appear in the open window", list(commands_of(window))[:2] == ["link-password", "link-command-0"]
          and commands_of(window)["link-command-0"][1].startswith("ssh -J "), list(commands_of(window)))
    click(copy_of(window, "link-password"))
    await until(core, lambda: browser.copied)
    click(copy_of(window, "link-command-0"))
    await until(core, lambda: len(browser.copied) == 2)
    check("Copy: the real password and the command on the clipboard, each said, neither shown", browser.copied == [link.password, commands_of(window)["link-command-0"][1]]
          and f"copied the password of link {link.id} (the browser's clipboard)" in notes(user) and browser.leaks(link.password) == [], notes(user)[-2:])
    click(button(window, "Close"))
    await closed(user, core)
    await until(core, lambda: not core.link_viewers)
    check("Close: the link stays; the header says the terminal's footer's words", link.open() and control.button.text == "⇄ 1 link" and not core.link_viewers,
          (control.button.text, core.link_viewers))
    # ---- the header's control → the list; a link's window over it
    click(control.button)
    await until(core, lambda: list_of(user) is not None and list_of(user).dialog.value and list_of(user).table.rows, 3)
    found = list_of(user)
    check("the header's control: the list with the link made here and the tab's drive", found is not None and list(rows_of(found)) == [f"link|{link.id}"]
          and by_testid(found.dialog, "drive-title").text.startswith("Drive of daint · On the machine slurp runs on"), found and list(rows_of(found)))
    session = core.session(link, term="xterm", size=(120, 40))
    session.conn = Conn()
    await until(core, lambda: len(found.table.rows) == 2)
    check("a login with the link's command: its session under it; the header counts it; said in this browser (it shows the link's tab)",
          list(rows_of(found)) == [f"link|{link.id}", f"session|{link.id}|{session.id}"] and control.button.text == "⇄ 1 link, 1 session open"
          and f"shell opened through link {link.id} (shell on user@daint)" in notes(user), (list(rows_of(found)), control.button.text))
    emit(found.table, "open", link.id) # (a click on the link's id)
    window = await dialog_with(user, core, "link-state", 2)
    check("a click on the link's id: its window, over the list, with its session counted", window is not None and dialogs(user) == [found.dialog, window]
          and state_of(window)["Sessions"] == "1 open, 1 logins so far" and "this page" not in text_of(window), window and state_of(window))
    check("…a link for one login that is used: it takes no more; New password is gone, Revoke stays", state_of(window)["Logins"].startswith("takes no more logins")
          and button(window, "New password") is None and button(window, "⌧ Revoke").enabled, state_of(window)["Logins"])
    click(button(window, "Close"))
    await closed(user, core, 1)
    await until(core, lambda: len(core.link_viewers) == 1)
    check("…Close: back at the list, which is still followed", top(user) is found.dialog and list(core.link_viewers) == [(user.client.id, "links")], list(core.link_viewers))
    # ---- Disconnect of its session
    choose(found, f"session|{link.id}|{session.id}")
    click(found.buttons["disconnect"])
    await until(core, lambda: len(dialogs(user)) == 2)
    check("Disconnect of the session chosen: the terminal's question", text_of(top(user)).startswith(f"Disconnect session {session.id}End the shell of link {link.id}")
          and "this page" not in text_of(top(user)), text_of(top(user)))
    click(button(top(user), "Disconnect"))
    await until(core, lambda: session.conn.closed)
    core.end(session)
    await until(core, lambda: "ended" in cells(rows_of(found)[f"session|{link.id}|{session.id}"])[2])
    check("…Disconnect: the app closes it; the list and the header follow", session.conn.closed and len(dialogs(user)) == 1 and control.button.text == "⇄ Links"
          and cells(rows_of(found)[f"session|{link.id}|{session.id}"])[2].startswith("shell ended"), (control.button.text, cells(rows_of(found)[f"session|{link.id}|{session.id}"])))
    # ---- a link made in slurp's terminal while the list is open
    other = core.link("shell", "daint", uses=None)
    await until(core, lambda: f"link|{other.id}" in rows_of(found))
    check("a link made in slurp's terminal: it appears in the open list, and this browser hears who made it", f"link|{other.id}" in rows_of(found)
          and any(m.startswith(f"link {other.id} (shell on daint) made in slurp's terminal: until ") for m in notes(user)) and control.button.text == "⇄ 1 link",
          (list(rows_of(found)), notes(user)[-1:]))
    # ---- its window from the list: New password, Extend lifetime…, Revoke
    choose(found, f"link|{other.id}")
    click(found.buttons["open"])
    window = await dialog_with(user, core, "link-state", 2)
    old = other.password
    click(button(window, "New password"))
    await until(core, lambda: other.password != old)
    click(copy_of(window, "link-password"))
    await until(core, lambda: len(browser.copied) == 3)
    check("New password in its window: the app's new one, which a Copy then has; the page shows dots as before", other.password != old and browser.copied[2] == other.password
          and state_of(window)["Password"] == LV.MASK and any("got a new password from a browser" in m for m in notes(user)), notes(user)[-2:])
    end = other.expires
    click(button(window, "Extend lifetime…"))
    await until(core, lambda: len(dialogs(user)) == 3)
    ask = top(user)
    check("Extend lifetime…: its dialog, over the window over the list", text_of(ask).startswith(f"Extend the lifetime of link {other.id}") and "now until " in text_of(ask), text_of(ask))
    click(button(ask, "Extend"))
    await until(core, lambda: other.expires != end)
    await closed(user, core, 2)
    check("…Extend: an hour more; its dialog closed, the window and the list stay and follow", abs(other.expires - (end + 3600)) < 2 and dialogs(user) == [found.dialog, window]
          and any(m.startswith(f"link {other.id} (shell on daint) extended from a browser: until ") for m in notes(user))
          and "1:59:" in state_of(window)["Valid"] and "1:59:" in cells(rows_of(found)[f"link|{other.id}"])[4], (state_of(window)["Valid"], cells(rows_of(found)[f"link|{other.id}"])[4]))
    click(button(window, "⌧ Revoke"))
    await until(core, lambda: len(dialogs(user)) == 3)
    click(button(top(user), "Revoke"))
    await until(core, lambda: other.revoked)
    await until(core, lambda: "revoked" in state_of(window)["Logins"])
    check("Revoke: revoked by the app, said; the window stays and says so, nothing more to revoke or extend", other.revoked and dialogs(user) == [found.dialog, window]
          and state_of(window)["Logins"] == "takes no more logins: revoked" and not button(window, "⌧ Revoke").enabled and button(window, "Extend lifetime…") is None
          and any(m == f"link {other.id} (shell on daint) revoked from a browser" for m in notes(user)) and control.button.text == "⇄ Links", (state_of(window)["Logins"], notes(user)[-1:]))
    click(button(window, "Close"))
    await closed(user, core, 1)
    click(button(found.dialog, "Close"))
    await closed(user, core)
    await until(core, lambda: not core.link_viewers)
    check("all closed: the app follows nothing for this page any more", not dialogs(user) and not core.link_viewers, list(core.link_viewers))
    secrets = (link.password, other.password, old)
    check("neither password is anywhere in the page, in what was sent to it, or in what it was told (only in the Copies)", browser.leaks(*secrets) == []
          and len(browser.copied) == 3, browser.leaks(*secrets))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_a_drive_from_map_a_directory_to_its_link_and_the_helper(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    browser = Browser(user)
    click(page_button(view, 11, "Map a directory…"))
    window = await dialog_with(user, core, "drive-window-title")
    check("Map a directory… beside Shell: the window of the tab's drive; it says where Mount here mounts, and offers a link for the user's own machine",
          window is not None and by_testid(window, "drive-window-title").text.endswith("Map a directory: daint")
          and f"On the machine slurp runs on ({core.links()['host']})" in text_of(window) and LV.DRIVE_OWN_TITLE in text_of(window)
          and "connection window" not in text_of(window), window and text_of(window)[:200])
    click(button(window, "Make a link…"))
    setup = await dialog_with(user, core, "link-setup")
    check("Make a link…: the window closed, then the setup of a drive link for the tab", setup is not None and dialogs(user) == [setup]
          and text_of(setup).startswith("Drive for your own machine: daint /users/me") and "It starts in /users/me." in text_of(setup), setup and text_of(setup)[:120])
    await until(core, lambda: not any(v[1].startswith("drive") for v in core.link_viewers))
    check("…the drive's window is followed by the app no more", not core.link_viewers, list(core.link_viewers))
    click(button(setup, "Create link"))
    window = await dialog_with(user, core, "link-state")
    links = made(core, [])
    link = links[0] if links else None
    check("Create link: a drive link of the tab, for any number of logins; its window", len(links) == 1 and link.kind == "drive" and link.tab == "daint" and link.uses is None
          and link.path == "/users/me" and window is not None and by_testid(window, "link-title").text == f"Link {link.id}: drive · daint /users/me", links)
    core.ready(link)
    await until(core, lambda: by_testid(window, "link-helper") is not None)
    helper = by_testid(window, "link-helper")
    check("ready: the helper's box, in a page's words (Open on my computer hands the link to this browser)", helper is not None
          and "It maps a folder" in text_of(helper) and "hands the link to this browser" in text_of(helper) and "slurp's web view" not in text_of(helper), helper and text_of(helper))
    click(button(window, "Open on my computer"))
    await until(core, lambda: browser.helper)
    said = by_testid(window, "link-helper-said")
    check("Open on my computer: the page opens the helper's link itself; said in the window", len(browser.helper) == 1 and browser.helper[0].startswith("slurp://drive?")
          and link.password not in browser.helper[0] and said.visible and said.text == LV.HELPER_OPENED, said.text)
    click(button(window, "Set up the helper…"))
    await until(core, lambda: len(dialogs(user)) == 2)
    help_ = top(user)
    words = " ".join(e.content for e in help_.descendants() if hasattr(e, "content") and isinstance(e.content, str))
    check("Set up the helper…: its setup, over the link's window, in a page's words (slurp is open in the browser; no \"from a terminal\")",
          text_of(help_).startswith(LV.HELPER_SETUP_TITLE) and "**Download the setup**: run" in words and "when slurp is open in your browser" not in words
          and "From a terminal (not" not in words and "Where the browser does not open it: **Copy helper link**" in words and "SHA256:" in words, words[:300])
    click(button(help_, "Download the setup"))
    response = await user.download.next(timeout=3)
    check("…Download the setup: the setup file, as a download of this browser", response.status_code == 200 and len(response.content) > 1000
          and 'filename="slurp-helper-setup.cmd"' in response.headers["content-disposition"], dict(response.headers))
    click(button(help_, "Close"))
    await closed(user, core, 1)
    check("…Close: back at the link's window", top(user) is window)
    click(button(window, "Close"))
    await closed(user, core)
    check("the link's password is nowhere in the page or in what was sent to it", browser.leaks(link.password) == [], browser.leaks(link.password))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_a_web_link_from_the_header_its_window_the_warning_and_extend(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  async def scenario(user, server):
    await opened(user, server, core)
    browser = Browser(user)
    control = control_of(user)
    click(control.web)
    setup = await dialog_with(user, core, "link-setup")
    check("This slurp in your browser…: the setup of a web link; the web view is kept while it is open", setup is not None
          and text_of(setup).startswith("Remote web access: this slurp on") and core.xfer.web_setup_pages == {user.client.id}, core.xfer.web_setup_pages)
    click(button(setup, "Create link"))
    window = await dialog_with(user, core, "link-state")
    links = made(core, [])
    link = links[0] if links else None
    token = core.xfer.tokens.get(link.id) if link is not None else None
    check("Create link: a web link with a token of its own (the session holder's); the setup closed, its window is open; the web view is kept by the link now",
          len(links) == 1 and link.kind == "web" and token and link.web_token == token and window is not None and dialogs(user) == [window]
          and by_testid(window, "link-title").text.startswith(f"Link {link.id}: web · this slurp on") and not core.xfer.web_setup_pages, (links, core.xfer.web_setup_pages))
    check("…a web link from a browser: a warning to every view", any(m.startswith(f"web link {link.id} (this slurp on ") and "made from a browser" in m for m in notes(user)), notes(user))
    core.ready(link)
    await until(core, lambda: "link-command-2" in commands_of(window))
    commands = commands_of(window)
    check("ready: the tunnel, the URL of the web UI and of the terminal page, their token as dots, in a page's words", commands["link-command-1"][1] == f"http://localhost:8000/?token={LV.MASK}"
          and commands["link-command-2"][:2] == ["Or the terminal page: slurp's terminal in the browser", f"http://localhost:8000/terminal?token={LV.MASK}"]
          and "It asks for the password (above)" in commands["link-command-0"][2] and "beside slurp's terminal" in commands["link-command-1"][2]
          and not any(old in text_of(window) for old in ("this terminal", "this very screen", "this one is", "this view")), commands)
    click(copy_of(window, "link-command-2"))
    await until(core, lambda: browser.copied)
    check("Copy of the terminal page's URL: with the real token; what it is called is the page's wording too (not \"this very screen\")",
          browser.copied == [f"http://localhost:8000/terminal?token={token}"] and notes(user)[-1] == "copied Or the terminal page: slurp's terminal in the browser (the browser's clipboard)",
          notes(user)[-1:])
    await until(core, lambda: control.timer.visible)
    check("the header counts down to its end", control.timer.visible and control.timer.text.startswith("⏱ 59:"), control.timer.text)
    # ---- the page came through it: said in its window; the warning before it ends → Extend
    came_through(user, server, link)
    await until(core, lambda: "this page" in state_of(window)["Sessions"])
    check("the link this page came through: said in its window", state_of(window)["Sessions"].endswith("  ◀ this page came through this link"), state_of(window)["Sessions"])
    link.created -= 3600 - 200 # (its hour is nearly over)
    core.links_changed()
    await until(core, lambda: len(dialogs(user)) == 2)
    warning = top(user)
    check("a few minutes before it ends: the warning, in the page that came through it, over the window that is open", warning is not window
          and text_of(warning).startswith(f"The web link {link.id} ends in 3 min") and button(warning, "Extend lifetime…") is not None, text_of(warning)[:80])
    end = link.expires
    click(button(warning, "Extend lifetime…"))
    await until(core, lambda: len(dialogs(user)) == 3)
    click(button(top(user), "Extend"))
    await until(core, lambda: link.expires != end)
    await closed(user, core, 1)
    check("…Extend lifetime… → Extend: an hour more; the warning and Extend's dialog closed, the window stays and follows",
          abs(link.expires - (end + 3600)) < 2 and dialogs(user) == [window] and "1:0" in state_of(window)["Valid"]
          and sum("extended from a browser" in m for m in notes(user)) == 1, (state_of(window)["Valid"], notes(user)[-1:]))
    await until(core, lambda: control.timer.text.startswith("⏱ 1:0"))
    check("…the header's countdown follows, unmarked", control.timer.text.startswith("⏱ 1:0") and "text-yellow-4" not in control.timer.classes, control.timer.text)
    click(button(window, "Close"))
    await closed(user, core)
    check("neither its password nor its token is anywhere in the page or in what was sent to it (only in the Copy)", browser.leaks(link.password, token) == [],
          browser.leaks(link.password, token))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_a_setup_closed_while_the_app_makes_the_link(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    gate, asked, real = asyncio.Event(), [], core.link_create
    async def slow(*args, **kw):
      asked.append(args)
      await gate.wait()
      return await real(*args, **kw)
    core.link_create = slow
    click(page_button(view, 11, "Shell on the cluster"))
    await until(core, lambda: top(user) is not None and button(top(user), "From your own terminal…") is not None, 3)
    click(button(top(user), "From your own terminal…"))
    setup = await dialog_with(user, core, "link-setup")
    click(button(setup, "Create link"))
    await until(core, lambda: bool(asked), 2)
    check("Create link while the app is busy: said in the setup, the button cannot be clicked twice", by_testid(setup, "link-setup-result").text == "creating the link…"
          and not button(setup, "Create link").enabled)
    click(button(setup, "Cancel"))
    await closed(user, core)
    check("Cancel meanwhile: the setup closes, no link yet", not dialogs(user) and not core.manager_links.links)
    gate.set()
    window = await dialog_with(user, core, "link-state")
    links = made(core, [])
    check("the link the app made all the same is not lost from sight: its window opens in the page, as after Create link", len(links) == 1 and window is not None
          and by_testid(window, "link-title").text == f"Link {links[0].id}: shell · shell on user@daint" and window.client is user.client, links)
    core.link_create = real
    click(button(window, "Close"))
    await closed(user, core)
    await until(core, lambda: not core.link_viewers)
    check("…Close: nothing of it stays with the app", not core.link_viewers and errors(caplog) == [], (list(core.link_viewers), errors(caplog)))
  simulate(core, scenario)


def test_two_browsers(check, core, caplog):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  async def scenario(user, server):
    await opened(user, server, core)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      first, second = core.link("web", "daint", expiry=None), core.link("web", "daint", expiry=None)
      own = core.session(first, kind="web")
      own.conn = Conn()
      core.session(second, kind="web").conn = Conn()
      came_through(user, server, first)
      came_through(other, server, second)
      browsers = Browser(user), Browser(other)
      for u in (user, other):
        click(control_of(u).button)
      await until(core, lambda: all(list_of(u) is not None and len(list_of(u).table.rows) == 4 for u in (user, other)))
      mine, theirs = list_of(user), list_of(other)
      marks = lambda found: [cells(r)[0] for r in found.table.rows if r["kind"] == "link"]  # noqa: E731
      check("two browsers, each through a web link of its own: each list marks the link its page came through, in the same words",
            marks(mine) == [f"{first.id} ◀ this page", second.id] and marks(theirs) == [first.id, f"{second.id} ◀ this page"], (marks(mine), marks(theirs)))
      await until(core, lambda: "1 page of the web UI open" in cells(rows_of(mine)[f"link|{second.id}"])[7])
      check("…the pages of the web UI open through each: counted, in both", all(cells(rows_of(found)[f"link|{l.id}"])[7].endswith(" · 1 page of the web UI open")
                                                                              for found in (mine, theirs) for l in (first, second)), cells(rows_of(mine)[f"link|{first.id}"])[7])
      # one makes a link: the other's open list has it, and hears who made it
      shell = core.link("shell", "daint", by=first.id)
      await until(core, lambda: f"link|{shell.id}" in rows_of(theirs) and f"link|{shell.id}" in rows_of(mine))
      said = f"link {shell.id} (shell on daint) made from a browser (through web link {first.id}): until "
      check("a link made from one browser: in the open list of both, and both hear through which web link it was made", f"link|{shell.id}" in rows_of(theirs)
            and all(any(m.startswith(said) for m in notes(u)) for u in (user, other)), notes(other))
      # Disconnect of a session of the link the page came through: warned
      choose(mine, f"session|{first.id}|{own.id}")
      check("a session of the link the page came through: its note says that Disconnect may end this page", text_of(mine.note).endswith(f"{LV.THIS_PAGE}: Disconnect may end this page"),
            text_of(mine.note))
      click(mine.buttons["disconnect"])
      await until(core, lambda: len(dialogs(user)) == 2)
      check("…Disconnect: the question warns, in the page's words", LV.DISCONNECT_THIS_PAGE in text_of(top(user)) and "this very view" not in text_of(top(user)), text_of(top(user)))
      click(button(top(user), "No"))
      await closed(user, core, 1)
      # the first revokes the link the second came through, from its window over the list
      emit(mine.table, "open", second.id)
      window = await dialog_with(user, core, "link-state", 2)
      click(button(window, "⌧ Revoke"))
      await until(core, lambda: len(dialogs(user)) == 3)
      check("Revoke of the other browser's link: its sessions end; no warning about this page (it came through another link)",
            text_of(top(user)).startswith(f"Revoke link {second.id}No more logins with it, and its 1 open session end.") and "this page" not in text_of(top(user)), text_of(top(user)))
      # (the app ends a web link's pages when it is revoked: WebUI.end_link → WebServer.end_link, which deletes them; the
      # fake app's end tells them only, so the server's own end of that link's pages follows here)
      click(button(top(user), "Revoke"))
      await until(core, lambda: second.revoked)
      await server._end_pages(second.id, None, delete=True)
      await until(core, lambda: other.client.is_deleted and not any(v[0] == other.client.id for v in core.link_viewers))
      check("…Revoke: the link is revoked, its pages were told; the other browser's page is gone, and nothing of it stays with the app or the server",
            second.revoked and core.xfer.ended == [second.id] and other.client.is_deleted and other.client.id not in server.pages
            and not any(v[0] == other.client.id for v in core.link_viewers), (core.xfer.ended, list(core.link_viewers)))
      await until(core, lambda: "revoked" in state_of(window)["Logins"])
      check("…the first browser goes on: its window and its list say that the link is revoked, its own link is as it was", dialogs(user) == [mine.dialog, window]
            and state_of(window)["Logins"] == "takes no more logins: revoked" and first.open() and not user.client.is_deleted
            and marks(mine)[0] == f"{first.id} ◀ this page", state_of(window)["Logins"])
      check("…both heard it while they were there, with the web link it was done through", all(any(
        m == f"web link {second.id} (this slurp on testhost) revoked from a browser (through web link {first.id})" for m in notes(u)) for u in (user, other)), notes(user)[-1:])
      click(button(window, "Close"))
      await closed(user, core, 1)
      click(button(mine.dialog, "Close"))
      await closed(user, core)
      await until(core, lambda: not core.link_viewers)
      secrets = (first.password, second.password, shell.password, "SECRET-TOKEN")
      check("no password and no token in either page, or in what was sent to them", [b.leaks(*secrets) for b in browsers] == [[], []], [b.leaks(*secrets) for b in browsers])
      check("nothing raised, in neither page (the one that was ended had its list open)", errors(caplog) == [] and not core.link_viewers, errors(caplog))
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)


def test_the_page_count_is_of_pages_with_a_socket(check, core):
  """A page whose socket dropped (loaded again, its browser tab closed) is kept by NiceGUI for some seconds: it is not
  counted as open through its link meanwhile (web/server.py: away)"""
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    await opened(user, server, core)
    web = core.link("web", "daint", expiry=None)
    came_through(user, server, web)
    count = lambda: core.links()["pages"]  # noqa: E731
    core.links_update(dict(server.pages), set(server.away))
    check("a page open through a web link: counted", count() == {web.id: 1} and server.away == set(), (count(), server.away))
    before = set(server.pages)
    got = await user.http_client.get("/", headers={"x-slurp-link": web.id}) # (curl, a prefetch: the page, never its socket)
    fetched = set(server.pages) - before
    core.links_update(dict(server.pages), set(server.away))
    check("a page that was fetched and never connected its socket is not an open page (NiceGUI keeps its client for a while)",
          got.status_code == 200 and len(fetched) == 1 and server.pages[next(iter(fetched))] == web.id and fetched <= server.away and count() == {web.id: 1},
          (got.status_code, len(fetched), count()))
    server.away -= fetched
    for page in fetched:
      del server.pages[page]
    user.client.handle_disconnect(next(iter(user.client._socket_to_document_id), ""))
    check("its socket dropped: the server knows", server.away == {user.client.id}, server.away)
    core.links_update(dict(server.pages), set(server.away))
    check("…not counted while NiceGUI keeps it (a page loaded again is one page, not two)", count() == {} and user.client.id in server.pages, count())
  simulate(core, scenario)
