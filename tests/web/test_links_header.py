"""Links and drives in a browser, the foundation of M4 (web/links.py, the stubs of its parts, web/download.py's bytes,
web/clipboard.py's secret): the header says what the terminal's footer says of the links of the tab shown and its
drive, the countdown to the web link that ends first with the warning in the pages that came through it, what every
browser hears, a Copy that shows nothing, the helper's file as a download. Against the app's own commands over a real
ShareManager whose links start nothing (fake_links.py)."""
import re
import time

import pytest

from nicekit import emit
from weblinkkit import came_through, control_of, notes, opened, until, with_tabs

pytest.importorskip("nicegui")


def test_the_header_says_the_footers_words(check, core):
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    control = control_of(user)
    check("no link: the control is there all the same", control.button.text == "⇄ Links" and not control.timer.visible, control.button.text)
    shell = core.link("shell", "daint")
    await until(core, lambda: control.button.text == "⇄ 1 link")
    check("a link of the tab shown (daint): as the terminal's footer", control.button.text == "⇄ 1 link", control.button.text)
    core.session(shell)
    await until(core, lambda: "session" in control.button.text)
    check("…its session", control.button.text == "⇄ 1 link, 1 session open", control.button.text)
    view.tabs.set_value("10")
    await until(core, lambda: control.button.text == "⇄ Links")
    check("another tab (Local): not its link", control.button.text == "⇄ Links", control.button.text)
    web = core.link("web", "daint", cloudflare=True, expiry=None)
    await until(core, lambda: control.button.text == "⇄ 1 link")
    check("a web link: on every tab (this whole slurp)", control.button.text == "⇄ 1 link", control.button.text)
    view.tabs.set_value("transfers")
    await until(core, lambda: True, 0.2)
    check("the Transfers tab: the web links", control.button.text == "⇄ 1 link", control.button.text)
    view.tabs.set_value("11")
    await until(core, lambda: control.button.text.startswith("⇄ 2 links"))
    check("daint again: both, the session", control.button.text == "⇄ 2 links, 1 session open", control.button.text)
    drive = core.xfer.drive_of(daint)
    await drive.mount("/home/me/mnt/daint", False)
    await until(core, lambda: "⛁" in control.button.text)
    check("its drive, mounted on the machine slurp runs on", control.button.text == "⇄ 2 links, 1 session open  ⛁ /home/me/mnt/daint", control.button.text)
    drive.state = "broken"
    await until(core, lambda: "not answering" in control.button.text)
    check("…one that does not answer: said, in red", control.button.text.endswith("⛁ /home/me/mnt/daint (not answering)") and "text-red-3" in control.button.classes,
          (control.button.text, control.button.classes))
    core.manager_links.revoke(shell); core.manager_links.revoke(web)
    core.end(shell.sessions[0])
    drive.state = "unmounted"
    await until(core, lambda: control.button.text == "⇄ Links")
    check("revoked, ended, unmounted: nothing open", control.button.text == "⇄ Links" and "text-red-3" not in control.button.classes, control.button.text)
    snapshot = core.links()
    check("the snapshot: masked copies, nothing live, no password and no token anywhere in it",
          [l.id for l in snapshot["links"]] == [shell.id, web.id] and all(l.password in ("", "••••••••") and l.web_token in ("", "••••••••") for l in snapshot["links"])
          and shell.password not in repr([vars(l) for l in snapshot["links"]]) and "SECRET-TOKEN" not in repr([vars(l) for l in snapshot["links"]])
          and snapshot["links"][0] is not shell and snapshot["links"][0].task is None, snapshot["links"])
  simulate(core, scenario)


def test_the_countdown_and_the_warning(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.web import linkwindow
  with_tabs(core)
  warned, opened_windows = [], []
  async def warn_ending(view, link_id, what, left):
    warned.append((view.client.id, link_id, what, round(left / 60)))
  async def open_link(view, link_id):
    opened_windows.append(link_id)
  monkeypatch.setattr(linkwindow, "warn_ending", warn_ending)
  monkeypatch.setattr(linkwindow, "open_link", open_link)
  async def scenario(user, server):
    await opened(user, server, core)
    control = control_of(user)
    far = core.link("web", "daint", expiry=7200)
    await until(core, lambda: control.timer.visible)
    check("a web link with an end: the countdown, counted in the page", control.timer.visible and re.fullmatch(r"⏱ 1:59:5\d", control.timer.text) is not None, control.timer.text)
    emit(control.timer, "click", {})
    await until(core, lambda: opened_windows == [far.id])
    check("a click on it: that link's window", opened_windows == [far.id], opened_windows)
    soon = core.link("web", "daint", expiry=200)
    await until(core, lambda: control.timer.text.startswith("⏱ 3:"))
    control.tick()
    check("the one that ends first; its last minutes: marked", control.timer.text.startswith("⏱ 3:1") and "text-yellow-4" in control.timer.classes, control.timer.text)
    check("…no warning in a page that came through another link", warned == [], warned)
    came_through(user, server, soon)
    control.tick()
    await until(core, lambda: bool(warned))
    control.tick()
    await until(core, lambda: len(warned) > 1, 0.3)
    check("the page that came through it is warned, once", warned == [(user.client.id, soon.id, "expiry", 3)], warned)
    published = len(core.xfer.published)
    before = control.timer.text
    control.now = lambda: time.time() + 5 # (five seconds later)
    control.tick()
    check("the countdown goes on by itself: nothing is published for it", control.timer.text != before and len(core.xfer.published) == published, control.timer.text)
    control.now = time.time
    ok, said = await core.link_extend(soon.id, 3600, by=soon.id)
    await until(core, lambda: control.timer.text.startswith("⏱ 1:0"))
    check("extended: the countdown follows, the mark goes", ok and control.timer.text.startswith("⏱ 1:0") and "text-yellow-4" not in control.timer.classes, (said, control.timer.text))
    core.manager_links.revoke(soon); core.manager_links.revoke(far)
    await until(core, lambda: not control.timer.visible)
    check("no web link ends any more: no countdown", not control.timer.visible)
  simulate(core, scenario)


def test_a_page_is_warned_for_its_own_link(check, core, monkeypatch):
  """Two web links that end shortly after each other: the page that came through the second is warned at ITS time
  (it was warned only once the first was gone: seconds before its own end, in place of minutes)"""
  from test_pages import simulate
  from slurp.web import linkwindow
  with_tabs(core)
  warned = []
  async def warn_ending(view, link_id, what, left):
    warned.append((link_id, what, round(left / 10)))
  monkeypatch.setattr(linkwindow, "warn_ending", warn_ending)
  async def scenario(user, server):
    await opened(user, server, core)
    control = control_of(user)
    first, second = core.link("web", "daint", expiry=200), core.link("web", "daint", expiry=220)
    came_through(user, server, second)
    await until(core, lambda: control.timer.visible and bool(warned))
    check("the countdown is to the one that ends first, as the terminal's", control.timer.text.startswith("⏱ 3:1"), control.timer.text)
    check("the page that came through the one that ends 20 s later is warned now, for its own link and its own time", warned == [(second.id, "expiry", 22)], warned)
    control.tick()
    await until(core, lambda: len(warned) > 1, 0.3)
    check("…once", len(warned) == 1, warned)
    came_through(user, server, first)
    control.tick()
    await until(core, lambda: len(warned) > 1)
    check("a page that came through the first: for that one", warned[1:] == [(first.id, "expiry", 20)], warned)
    far = core.link("web", "daint", expiry=7200)
    came_through(user, server, far)
    control.tick(); control.tick()
    await until(core, lambda: len(warned) > 2, 0.3)
    check("a page whose own link ends in hours: no warning, though the countdown is in its last minutes",
          len(warned) == 2 and "text-yellow-4" in control.timer.classes, warned)
    came_through(user, server, "")
    control.tick()
    check("a page that came through none: none", len(warned) == 2, warned)
  simulate(core, scenario)


def test_what_every_browser_hears(check, core):
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    await opened(user, server, core)
    view = control_of(user).view
    view.tabs.set_value("10") # (it shows Local: a link of daint is none of its tab's)
    shell = core.link("shell", "daint", by="abcd1234")
    await until(core, lambda: any("made from a browser" in m for m in notes(user)))
    check("a link made from a browser: every browser hears it, whatever it shows, and the terminal",
          any(m.startswith(f"link {shell.id} (shell on daint) made from a browser (through web link abcd1234): until ") for m in notes(user))
          and any("made from a browser" in n[0] for n in core.xfer.notes), (notes(user), core.xfer.notes))
    told = len(core.xfer.notes)
    core.manager_links.new_password(shell) # (in slurp's terminal)
    await until(core, lambda: any("new password in slurp's terminal" in m for m in notes(user)))
    check("…one changed in the terminal: the browsers hear it, the terminal is not told what it did itself",
          any(m == f"link {shell.id} (shell on daint) got a new password in slurp's terminal: the old one stops working" for m in notes(user))
          and len(core.xfer.notes) == told, notes(user))
    check("…never its password", not any(shell.password in m for m in notes(user)) and not any(shell.password in n[0] for n in core.xfer.notes))
    before = len(notes(user))
    core.session(shell)
    await until(core, lambda: True, 0.3)
    check("a login through a shell link of another tab: not in this browser (it shows Local)", len(notes(user)) == before, notes(user)[before:])
    web = core.link("web", "daint", cloudflare=True)
    core.manager_links.events("relay", web, None, "no route")
    web.relay_state = "broken"
    core.manager_links.events("relay", web, None, "no route")
    await until(core, lambda: any("relay lost" in m for m in notes(user)))
    check("what a web link says goes to every browser (decision 10)", any(m == f"link {web.id} (this slurp on testhost): relay lost: no route" for m in notes(user)), notes(user))
    for link, by in ((shell, None), (web, web.id)):
      core.manager_links.revoke(link, by=by)
    await until(core, lambda: sum("revoked" in m for m in notes(user)) == 2)
    check("revoked: said, with who did it", any(m == f"link {shell.id} (shell on daint) revoked in slurp's terminal" for m in notes(user))
          and any(m == f"web link {web.id} (this slurp on testhost) revoked from a browser (through web link {web.id})" for m in notes(user)), notes(user))
    check("…the web link's pages were told first (the app's end of a web link)", core.xfer.ended == [web.id], core.xfer.ended)
  simulate(core, scenario)


def test_copy_shows_nothing(check, core):
  from test_pages import simulate
  from nicegui import ui
  from slurp.web import links
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    shell, web = core.link("shell", "daint"), core.link("web", "daint", cloudflare=True)
    copied = []
    def clipboard(match):
      copied.append(match.group(0))
      return True
    user.javascript_rules[re.compile(r".*navigator\.clipboard.*", re.S)] = clipboard
    with view.area: # (as a click's handler: in the page)
      ok = await links.copy(view, shell.id, "password")
      check("Copy of a link's password: the app's real text to the clipboard, said so", ok and len(copied) == 1 and shell.password in copied[0]
            and f"copied the password of link {shell.id} (the browser's clipboard)" in notes(user), notes(user))
      ok = await links.copy(view, web.id, "address")
      check("…a Cloudflare link's address, with its token", ok and "token=SECRET-TOKEN" in copied[-1] and f"words-{web.id}.trycloudflare.com" in copied[-1])
      ok = await links.copy(view, shell.id, "command 0")
      check("…a command", ok and "ssh -J" in copied[-1] and "copied Linux, macOS, Windows (OpenSSH) (the browser's clipboard)" in notes(user), notes(user))
      def shown():
        return " ".join(str(getattr(e, "text", "") or "") + str(getattr(e, "value", "") or "") + str(e.props) for e in user.client.elements.values())
      check("nothing of it is in the page", shell.password not in shown() and "SECRET-TOKEN" not in shown() and not any(shell.password in m or "SECRET-TOKEN" in m for m in notes(user)))
      user.javascript_rules[re.compile(r".*navigator\.clipboard.*", re.S)] = lambda m: False # (a page not served over https)
      dialogs = sum(isinstance(e, ui.dialog) for e in user.client.elements.values())
      ok = await links.copy(view, shell.id, "password")
      check("a browser that gives the page no clipboard: said, and not shown (no dialog with the text)", not ok
            and sum(isinstance(e, ui.dialog) for e in user.client.elements.values()) == dialogs and shell.password not in shown()
            and any(m.startswith(f"the password of link {shell.id}: not copied. This browser does not let the page") for m in notes(user)), notes(user)[-1:])
      check("one that is gone, a thing it has not: said", not await links.copy(view, "nosuch", "password") and not await links.copy(view, shell.id, "address")
            and notes(user)[-2:] == ["that link is gone", "that is not there (any more)"], notes(user)[-2:])
      check("the helper's link, for Open on my computer: the app's, with the web link's token only for that link", (await links.helper_url(view, shell.id)).startswith("slurp://shell?")
            and await links.helper_url(view, web.id) is None)
      came_through(user, server, web)
      check("the link a page came through (per link), and whether Cloudflare carries it", links.page_link(view) == web.id and links.this_view(view, links.find(view, web.id))
            and not links.this_view(view, links.find(view, shell.id)))
  simulate(core, scenario)


def test_the_entries(check, core):
  """The header's control and countdown, This slurp in your browser… and a tab's Map a directory… open the parts as
  they are (web/linklist.py, linkwindow.py, linksetup.py, drive.py; each has its own tests, and test_links_together.py
  runs them together)"""
  from test_pages import simulate
  from nicegui import ui
  from endpointkit import button, by_testid, click, closed, dialogs, text_of, top
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    control = control_of(user)
    shell = core.link("shell", "daint")
    await until(core, lambda: control.button.text == "⇄ 1 link")
    emit(control.button, "click", {})
    await until(core, lambda: len(dialogs(user)) == 1)
    found = top(user)
    table = next((e for e in found.descendants() if isinstance(e, ui.table)), None) if found is not None else None
    check("a click on the header's words: the list of links and sessions, with the link of the tab shown and that tab's drive",
          table is not None and [r["id"] for r in table.rows] == [f"link|{shell.id}"] and by_testid(found, "links-title").text.startswith("Links: shells and drives from your own terminal")
          and by_testid(found, "drive-title").text == f"Drive of daint · On the machine slurp runs on ({core.links()['host']})", found and text_of(found)[:200])
    click(button(found, "Close"))
    check("…Close closes it; the app hears that nobody looks any more", await closed(user, core) and await until(core, lambda: not core.link_viewers), core.link_viewers)
    mapper = next((e for e in view.panels[11].box.descendants() if isinstance(e, ui.button) and "Map a directory…" in (e.text or "")), None)
    check("the entries: This slurp in your browser… in the header, Map a directory… beside Shell on a tab", control.web.visible and mapper is not None)
    emit(control.web, "click", {})
    await until(core, lambda: len(dialogs(user)) == 1)
    setup = top(user)
    check("This slurp in your browser…: the setup of a web link, which keeps the web view while it is open",
          setup is not None and text_of(setup).startswith("Remote web access: this slurp on") and by_testid(setup, "link-setup-intro") is not None
          and button(setup, "Create link") is not None and core.xfer.web_setup_pages == {user.client.id}, core.xfer.web_setup_pages)
    click(button(setup, "Cancel"))
    check("…Cancel: no link, and the web view is not kept for it any more", await closed(user, core) and await until(core, lambda: not core.xfer.web_setup_pages)
          and [l.id for l in core.manager_links.links] == [shell.id], core.xfer.web_setup_pages)
    emit(mapper, "click", {})
    await until(core, lambda: len(dialogs(user)) == 1)
    window = top(user)
    check("Map a directory…: the window of that tab's drive, which says where it mounts", window is not None
          and by_testid(window, "drive-window-title").text.endswith("Map a directory: daint") and f"On the machine slurp runs on ({core.links()['host']})" in text_of(window)
          and button(window, "Mount here") is not None and button(window, "Make a link…") is not None, window and text_of(window)[:200])
    click(button(window, "Close"))
    await closed(user, core)
    web = core.link("web", "daint", expiry=7200)
    await until(core, lambda: control.timer.visible)
    emit(control.timer, "click", {})
    await until(core, lambda: len(dialogs(user)) == 1)
    window = top(user)
    check("a click on the countdown: the window of the web link that ends first, its password as dots", window is not None
          and by_testid(window, "link-title").text == f"Link {web.id}: web · this slurp on testhost" and web.password not in text_of(window)
          and "••••••••" in text_of(window) and button(window, "Extend lifetime…") is not None, window and text_of(window)[:200])
    click(button(window, "Close"))
    check("…Close closes it", await closed(user, core))
  simulate(core, scenario)


def test_the_helpers_file_as_a_download(check, core):
  from test_pages import simulate
  from slurp.web import download
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area: # (as a click's handler: in the page)
      name, data = await core.helper_file("Linux")
      download.save(view, name, data)
      response = await user.download.next(timeout=3)
      check("the helper's setup: bytes of slurp's, to the browser that asked, under its name", response.status_code == 200 and response.content == data
            and name == "slurp-helper-setup.sh" and f'filename="{name}"' in response.headers["content-disposition"]
            and response.headers["cache-control"] == "no-store", (response.status_code, dict(response.headers)))
      url = download.offer_bytes(server, user.client, name, data)
      check("its key: once", (await user.http_client.get(url)).status_code == 200 and (await user.http_client.get(url)).status_code == 404)
      setup = await core.helper_setup("Windows")
      check("what the setup's dialog says: the text with this slurp's host key, the command to copy", setup["name"] == "slurp-helper-setup.cmd"
            and "{fingerprint}" not in setup["text"] and "SHA256:" in setup["text"] and setup["command"] and setup["where"] == "PowerShell", {k: v[:40] for k, v in setup.items()})
  simulate(core, scenario)
