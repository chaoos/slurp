"""The warning before a web link ends, in a browser (web/linkwindow.py: warn_ending, the TUI's WebEndingScreen), in
NiceGUI's simulated browser: shown by the header's countdown (web/links.py) in a page that came through the link, a
few minutes before it takes no more logins (Not now, Its window, Extend lifetime…) or before its relay ends its
tunnel (Close, Its window: nothing to extend); what its buttons do, with Extend's refusal"""
import time

import pytest

from endpointkit import button, by_testid, click, dialogs, text_of, top
from test_link_window import KEEP, TOKEN, Browser, start
from weblinkkit import came_through, control_of, notes, opened, until, with_tabs

pytest.importorskip("nicegui")


def test_the_warning_before_a_web_link_expires(check, core):
  from test_pages import simulate
  from slurp.web import linkwindow
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    browser = Browser(user)
    control = control_of(user)
    link = core.link("web", "daint", expiry=200)
    await until(core, lambda: control.timer.visible)
    control.tick()
    await until(core, lambda: True, 0.3)
    check("a page that came through another link: no warning", not dialogs(user))
    came_through(user, server, link)
    control.tick()
    await until(core, lambda: dialogs(user))
    warning = top(user)
    check("the page that came through the ending link: the warning, a dialog that only its buttons and Esc close", warning is not None
          and warning.props.get(KEEP) is True and "persistent" not in warning.props, warning and warning.props)
    check("…the terminal's words and buttons", text_of(warning) == f"The web link {link.id} ends in 3 min\"this slurp on testhost\" ends then: a browser that is open loses slurp "
          "at once, a reload or a new browser gets nothing. Extend it to keep it usable.Not nowIts windowExtend lifetime…", text_of(warning))
    control.tick(); control.tick()
    await until(core, lambda: len(dialogs(user)) > 1, 0.4)
    check("…once", len(dialogs(user)) == 1)
    click(button(warning, "Not now"))
    await until(core, lambda: not dialogs(user))
    check("Not now: closed, nothing changed", not dialogs(user) and abs(link.expires - link.created - 200) < 1)
    # Its window
    task = start(view, linkwindow.warn_ending(view, link.id, "expiry", 170))
    await until(core, lambda: dialogs(user))
    click(button(top(user), "Its window"))
    await until(core, lambda: dialogs(user) and by_testid(top(user), "link-state") is not None)
    check("Its window: the warning closes, the link's window opens", len(dialogs(user)) == 1 and by_testid(top(user), "link-title").text == f"Link {link.id}: web · this slurp on testhost",
          len(dialogs(user)))
    click(button(top(user), "Close"))
    await until(core, task.done)
    check("…until it is closed", task.done() and task.exception() is None and not dialogs(user))
    # Extend lifetime…
    task = start(view, linkwindow.warn_ending(view, link.id, "expiry", 150))
    await until(core, lambda: dialogs(user))
    warning = top(user)
    click(button(warning, "Extend lifetime…"))
    await until(core, lambda: len(dialogs(user)) == 2)
    check("Extend lifetime…: Extend's dialog, over the warning", top(user) is not warning and text_of(top(user)).startswith(f"Extend the lifetime of link {link.id}"))
    click(button(top(user), "Cancel"))
    await until(core, lambda: len(dialogs(user)) == 1)
    check("…Cancel there: the warning stays (the link still ends)", top(user) is warning and not task.done())
    end = link.expires
    click(button(warning, "Extend lifetime…"))
    await until(core, lambda: len(dialogs(user)) == 2)
    click(button(top(user), "Extend"))
    await until(core, task.done)
    said = [m for m in notes(user) if "extended" in m]
    check("…Extend: an hour more, both dialogs closed", abs(link.expires - (end + 3600)) < 2 and not dialogs(user) and task.exception() is None, link.expires - end)
    check("…said once, by the app, with the link the page came through", said == [m for m in said if m.startswith(f"web link {link.id} (this slurp on testhost) extended from a browser "
          f"(through web link {link.id}): until ")] and len(said) == 1, said)
    await until(core, lambda: control.timer.text.startswith("⏱ 1:0"))
    check("…the header's countdown follows", control.timer.text.startswith("⏱ 1:0"), control.timer.text)
    # refused: it ended while Extend's dialog was open
    task = start(view, linkwindow.warn_ending(view, link.id, "expiry", 30))
    await until(core, lambda: dialogs(user))
    click(button(top(user), "Extend lifetime…"))
    await until(core, lambda: len(dialogs(user)) == 2)
    core.manager_links.revoke(link)
    await until(core, lambda: link.web_ended)
    click(button(top(user), "Extend"))
    await until(core, task.done)
    check("a link that ended meanwhile: Extend is refused, said to this page; the warning closes (as the terminal's)", not dialogs(user) and task.exception() is None
          and notes(user)[-1] == f"web link {link.id} cannot be extended: it ended: its URL opens nothing any more (make a new one)", notes(user)[-2:])
    await start(view, linkwindow.warn_ending(view, "nosuch", "expiry", 30))
    check("a link that is gone: no warning", not dialogs(user))
    check("neither its password nor its token in the page", browser.leaks(link.password, TOKEN) == [], browser.leaks(link.password, TOKEN))
  simulate(core, scenario)


def test_the_warning_before_a_relay_ends_its_tunnel(check, core):
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    await opened(user, server, core)
    control = control_of(user)
    link = core.link("web", "daint", relay="pinggy", expiry=None)
    came_through(user, server, link)
    link.relay_until = time.time() + 200 # (pinggy's free hour, nearly over)
    core.links_changed()
    await until(core, lambda: control.timer.visible)
    control.tick()
    await until(core, lambda: dialogs(user))
    warning = top(user)
    check("its relay ends its tunnel in a few minutes: the warning, one that asks", warning is not None and warning.props.get(KEEP) is True, warning and warning.props)
    check("…the terminal's words: a new address, nothing to extend", warning is not None
          and text_of(warning).startswith(f"The relay of the web link {link.id} ends its tunnel in 3 minThe free pinggy relay keeps a tunnel for an hour.")
          and "This cannot be extended" in text_of(warning) and text_of(warning).endswith("make a new link.CloseIts window"), warning and text_of(warning))
    check("…no Extend lifetime…", button(warning, "Extend lifetime…") is None and button(warning, "Not now") is None)
    click(button(warning, "Close"))
    await until(core, lambda: not dialogs(user))
    check("Close closes it", not dialogs(user))
  simulate(core, scenario)
