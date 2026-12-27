"""The links of the web UI together, as one user's way through them, in a real browser (Playwright) through the session
holder, against the lab; the page came through a web link made in slurp's terminal. Shell on the cluster → From your
own terminal… → the setup → Create link → the link's window: Copy puts the real password and command on the browser's
clipboard, the page has neither, and what the page says of it lies over none of the window's buttons; the header's
control → the list: the link, and its session after a real ssh logged in with what was copied; Disconnect; the link's
window over the list: Extend lifetime…, Revoke; Map a directory… → Make a link… → the setup of a drive; This slurp in
your browser… → a web link made in the page, its URL copied and opened in a second browser, whose page is counted
(once, also after a reload); the first page revokes that link: the second one says that its session ended, the first
goes on; the header in a narrow window. The parts' own scenarios: web_link_setup_scenarios.py,
web_link_window_scenarios.py, web_link_list_scenarios.py. Run in the logged-in app of a UI session
(ui_scenarios.UISession), as web_scenarios.py's."""
import asyncio
import os
import re

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from slurp.config import load_config, update_config
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_link_window_scenarios import DOTS, KEEP_COPIES, KEEP_HELPER
from web_scenarios import header_action, open_page, row, shows, tab_action, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"
# whether an element is where a click on its middle lands (nothing lies over it: a notification, another dialog)
ON_TOP = """el => { const r = el.getBoundingClientRect(); const at = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
  return !!at && (el.contains(at) || at.contains(el)); }"""


async def t_web_links_flow(app, pilot):
  """M4: the links' parts in one page, one after the other (each part alone: its own scenario)"""
  from slurp.links import share
  failed_before = len(uis.CURRENT.failed)
  config_before = {key: load_config().get(key) for key in ("link_relay", "link_relay_web", "link_relay_custom")}
  known = os.path.join(uis.HERE, "share", "web_flow_known_hosts")
  if os.path.exists(known):
    os.unlink(known)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  client = None
  try:
    await to_job_list(app, pilot)
    first = await web_link(app, pilot, holder) # (the web link the browser comes through: made in slurp's terminal)
    check("a web link made in slurp's terminal (through the lab's relay)", first is not None and first.web_token, first and first.relay_error)
    if first is None:
      return
    h = holder.holder
    base = f"http://127.0.0.1:{h.web[1]}"
    real = BROWSER == "chromium" # (its clipboard can be read back)
    ctx = await browser.context(**({"permissions": ["clipboard-read", "clipboard-write"]} if real else {}))
    await browser.run(lambda: ctx.add_init_script(KEEP_HELPER if real else KEEP_COPIES + KEEP_HELPER))
    errors = []
    page, status = await open_page(browser, ctx, f"{base}/?token={first.web_token}")
    await browser.collect_errors(page, errors)
    check("the browser opens the web UI with the link's token, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    async def clipboard(of=None):
      return await (of or page).evaluate("navigator.clipboard.readText()" if real else "window.slurpCopied[window.slurpCopied.length - 1] || ''")
    secrets = {}
    async def traces(of=None):
      """Which of the secrets are in the page: in its elements (their text and attributes) or its fields"""
      html = await (of or page).content()
      values = " ".join(await (of or page).evaluate("() => [...document.querySelectorAll('input, textarea')].map(e => e.value)"))
      return [name for name, secret in secrets.items() if secret and (secret in html or secret in values)]
    secrets.update({"the first web link's password": first.password, "the first web link's token": first.web_token})
    dialog = lambda text, of=None: (of or page).get_by_role("dialog").filter(has_text=text).filter(visible=True)
    made = lambda kind: [l for l in app.link_manager.links if l.kind == kind and l is not first]
    control = lambda of=None: (of or page).get_by_test_id("links")
    check("the header's control says the terminal's footer's words: the web link", await visible(browser, lambda: control().filter(has_text="1 link")))

    # ---- Shell on the cluster → From your own terminal… → the setup → Create link → the link's window
    await tab_action(browser, page, "shell")
    where = lambda: dialog("From your own terminal: slurp makes a one-time link")
    await browser.run(lambda: where().get_by_role("button", name="From your own terminal…").click())
    setup = lambda: dialog("Shell from your own terminal: shell on")
    radio = lambda box, name: box().get_by_role("radio", name=re.compile(name))
    check("Shell on the cluster → From your own terminal…: the setup of a shell link", await visible(browser, setup))
    await browser.run(lambda: radio(setup, "^custom").click())
    await browser.run(lambda: setup().get_by_label("Relay host", exact=True).fill("lab-relay"))
    await browser.run(lambda: setup().get_by_label("Logins", exact=True).click())
    await browser.run(lambda: page.get_by_role("option", name="any number until it expires").click())
    await browser.run(lambda: setup().get_by_role("button", name="Create link").click())
    ok = await until(pilot, lambda: len(made("shell")) == 1, 20)
    link = made("shell")[0] if ok else None
    check("Create link: a shell link through the lab's relay, for any number of logins, made by the app", ok and link.relay == "lab-relay" and link.uses is None
          and bool(link.password), link and (link.relay, link.uses))
    if link is None:
      return
    secrets["the shell link's password"] = link.password
    # (a link's window by its title: the list's note of the row chosen says "Link <id>: …" too)
    window = lambda l=link, of=None: dialog(f"Link {l.id}: {l.kind}", of).filter(has=(of or page).get_by_test_id("link-title"))
    check("…the setup closed, the link's window is open in its place", await visible(browser, window) and await absent(browser, setup))
    ok = await until(pilot, lambda: link.ready(), 20)
    command = share.client_commands(link)[0][1] if ok else ""
    check("…its relay gets ready: the commands appear in the open window, the password as dots", ok
          and await visible(browser, lambda: window().get_by_test_id("link-command-0").get_by_text(command, exact=True))
          and await visible(browser, lambda: window().get_by_test_id("link-password").get_by_text(DOTS, exact=True)), (link.relay_state, link.relay_error))
    check("…no password is in the page", await browser.run(traces) == [], await browser.run(traces))
    await browser.run(lambda: window().get_by_test_id("link-password").get_by_role("button", name="Copy").click())
    ok = await shows(browser, page, f"copied the password of link {link.id}")
    copied = await browser.run(clipboard)
    async def uncovered(box, names):
      """The buttons of a dialog that something lies over ([]: none)"""
      return [name for name in names if not await box().get_by_role("button", name=name).evaluate(ON_TOP)]
    covered = await browser.run(lambda: uncovered(window, ["New password", "Extend lifetime…", "Revoke", "Close"]))
    check("Copy of the password: the real one on the browser's clipboard, said so", ok and copied == link.password)
    check("…what the page says of it lies over none of the window's buttons (it is said at the bottom left)", covered == [], covered)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_links_flow_window-{BROWSER}.png")))
    await browser.run(lambda: window().get_by_test_id("link-command-0").get_by_role("button", name="Copy").click())
    ok = await shows(browser, page, "copied Linux, macOS, Windows (OpenSSH)")
    check("Copy of the command: all of it on the clipboard", ok and await browser.run(clipboard) == command, command)
    check("…and still no password in the page (not in what it said either)", await browser.run(traces) == [], await browser.run(traces))
    await browser.run(lambda: window().get_by_role("button", name="Close").click())
    check("Close: the window closes; the header counts the link", await absent(browser, window) and await visible(browser, lambda: control().filter(has_text="2 links")))

    # ---- the list: the link, its session after a real ssh login with what was copied, Disconnect
    await browser.run(lambda: control().click())
    found = lambda of=None: dialog("Links: shells and drives from your own terminal, web views of this slurp", of)
    entry = lambda text, of=None: found(of).get_by_role("row").filter(has_text=text)
    check("the header's control: the list, with the link made in the page and the web link the page came through, marked and its page counted",
          await visible(browser, found) and await visible(browser, lambda: entry(link.id).first)
          and await visible(browser, lambda: entry(first.id).filter(has_text="◀ this page").filter(has_text="1 page of the web UI open").first))
    client = uis.LinkClient(uis.link_client_argv(link, known), copied)
    ok = await client.read_until(pilot, r"\(cluster\)", 30) and await until(pilot, lambda: len(link.live_sessions) == 1, 10)
    session = link.live_sessions[0] if ok else None
    check("a real ssh with the link's command and the password from the clipboard: the cluster's login shell", ok, client.out[-200:])
    if session is None:
      return
    check("…its session appears under the link in the open list; the header counts it; the browser is told",
          await visible(browser, lambda: entry(f"└ {session.id}").filter(has_text="shell open")) and await visible(browser, lambda: control().filter(has_text="1 session open"))
          and await shows(browser, page, f"shell opened through link {link.id}"))
    await browser.run(lambda: entry(f"└ {session.id}").click())
    await browser.run(lambda: found().get_by_role("button", name="Disconnect").click())
    question = lambda: dialog(f"Disconnect session {session.id}")
    check("the session chosen, Disconnect: the terminal's question, no warning (the page came through another link)",
          await visible(browser, lambda: question().get_by_text(f"End the shell of link {link.id}")) and await browser.run(lambda: question().get_by_text("may end this page").count()) == 0)
    await browser.run(lambda: question().get_by_role("button", name="Disconnect").click())
    ok = await until(pilot, lambda: session.ended is not None, 20)
    code = await client.wait(pilot, 15)
    client = None
    check("…Disconnect: the user's ssh is over; the list and the header follow", ok and code is not None
          and await visible(browser, lambda: entry(f"└ {session.id}").filter(has_text="shell ended")) and await absent(browser, lambda: control().filter(has_text="session open")), code)

    # ---- the link's window over the list: Extend lifetime…, Revoke
    await browser.run(lambda: entry(link.id).first.get_by_role("link", name=link.id).click())
    check("a click on the link's id: its window, over the list, with its login counted", await visible(browser, window)
          and await visible(browser, lambda: window().get_by_text("0 open, 1 logins so far")) and await visible(browser, found))
    end = link.expires
    await browser.run(lambda: window().get_by_role("button", name="Extend lifetime…").click())
    ask = lambda l=link: dialog(f"Extend the lifetime of link {l.id}")
    await browser.run(lambda: ask().get_by_role("button", name="Extend").click())
    ok = await until(pilot, lambda: link.expires != end, 20)
    check("Extend lifetime… → Extend: an hour more; said by the app with the web link it was done through; the window and the list stay",
          ok and abs(link.expires - (end + 3600)) < 2 and await shows(browser, page, f"extended from a browser (through web link {first.id})")
          and await absent(browser, ask) and await visible(browser, window), link.expires - end)
    await browser.run(lambda: window().get_by_role("button", name="Revoke").click())
    revoke = lambda l=link: dialog(f"Revoke link {l.id}")
    check("Revoke: its question; no warning about this page", await visible(browser, lambda: revoke().get_by_text("No more logins with it."))
          and await browser.run(lambda: revoke().get_by_text("may end this page").count()) == 0)
    await browser.run(lambda: revoke().get_by_role("button", name="Revoke").click())
    ok = await until(pilot, lambda: link.revoked, 20)
    check("…Revoke: revoked by the app; the window says so, the page goes on", ok and await visible(browser, lambda: window().get_by_text("takes no more logins: revoked"))
          and await shows(browser, page, f"revoked from a browser (through web link {first.id})"), link.revoked)
    await browser.run(lambda: window().get_by_role("button", name="Close").click())
    await absent(browser, window)
    await browser.run(lambda: found().get_by_role("button", name="Close").click())
    check("both closed", await absent(browser, found))

    # ---- Map a directory… → Make a link… → the setup of a drive
    await tab_action(browser, page, "drive")
    drive = lambda: dialog("Map a directory: lab")
    import socket
    check("Map a directory…: its window says where Mount here mounts: the machine slurp runs on", await visible(browser, drive)
          and await visible(browser, lambda: drive().get_by_text(f"On the machine slurp runs on ({socket.gethostname()})")))
    await browser.run(lambda: drive().get_by_role("button", name="Make a link…").click())
    drive_setup = lambda: dialog("Drive for your own machine: lab")
    check("Make a link…: the window closes, the setup of a drive link opens", await visible(browser, drive_setup) and await absent(browser, drive)
          and await visible(browser, lambda: drive_setup().get_by_text("Your files on the cluster as a drive (SFTP)")))
    await browser.run(lambda: drive_setup().get_by_role("button", name="Cancel").click())
    check("…Cancel: no link", await absent(browser, drive_setup) and made("drive") == [])

    # ---- This slurp in your browser… → a web link made in the page, opened in a second browser
    await header_action(browser, page, "web_view")
    web = lambda: dialog("Remote web access: this slurp on")
    check("This slurp in your browser…: the setup of a web link, with the relay the terminal's web link used",
          await visible(browser, web) and await browser.run(lambda: web().get_by_label("Relay host", exact=True).input_value()) == "lab-relay")
    await browser.run(lambda: web().get_by_role("button", name="Create link").click())
    ok = await until(pilot, lambda: len(made("web")) == 1 and made("web")[0].id in h.web_links, 30)
    second = made("web")[0] if made("web") else None
    check("Create link: a web link with a token of its own, known to the session holder", ok and second.web_token and second.web_token not in (first.web_token, h.web_token),
          second and second.relay_error)
    if second is None:
      return
    secrets.update({"the second web link's password": second.password, "the second web link's token": second.web_token})
    check("…its window is open in the setup's place", await visible(browser, lambda: window(second)) and await absent(browser, web))
    ok = await until(pilot, lambda: second.ready(), 20)
    check("…ready: the URL of the web UI with its token as dots; the terminal page in a page's words", ok
          and await visible(browser, lambda: window(second).get_by_text(f"http://localhost:8000/?token={DOTS}", exact=True))
          and await visible(browser, lambda: window(second).get_by_text("Or the terminal page: slurp's terminal in the browser"))
          and await browser.run(lambda: window(second).get_by_text("this very screen").count()) == 0, second.relay_state)
    await browser.run(lambda: window(second).get_by_test_id("link-command-1").get_by_role("button", name="Copy").click())
    ok = await shows(browser, page, "copied 2. Then open in your browser")
    url = await browser.run(clipboard)
    check("Copy of the URL: with the real token, which the page does not have", ok and url == f"http://localhost:8000/?token={second.web_token}"
          and await browser.run(traces) == [], await browser.run(traces))
    await browser.run(lambda: window(second).get_by_role("button", name="Close").click())
    await absent(browser, lambda: window(second))
    other = await browser.context()
    errors2 = []
    page2, status = await open_page(browser, other, base + url[len("http://localhost:8000"):]) # (what was copied: its path and token, at the holder)
    await browser.collect_errors(page2, errors2)
    check("a second browser opens the web UI with the URL that was copied", status == 200 and "● SSH" in await row(browser, page2, "lab", "● SSH"), status)
    ok = await until(pilot, lambda: second.id in app.webui.server.pages.values(), 10)
    check("…its page came through the new link", ok, list(app.webui.server.pages.values()))
    await browser.run(lambda: control(page2).click())
    check("…its list marks that link as its own, the first browser's link not", await visible(browser, lambda: entry(second.id, page2).filter(has_text="◀ this page").first)
          and await browser.run(lambda: entry(first.id, page2).filter(has_text="◀ this page").count()) == 0)
    await browser.run(lambda: found(page2).get_by_role("button", name="Close").click())
    await browser.run(lambda: page2.reload())
    await row(browser, page2, "lab", "● SSH")
    await pilot.pause(2.5)
    counted = app.webui.core.links()["pages"].get(second.id)
    check("a reload of that page: one page open through the link, not two (the page it was is kept for some seconds)", counted == 1, app.webui.core.links()["pages"])

    # ---- the first page revokes the link the second came through
    await browser.run(lambda: control().click())
    check("the first browser's list: the second link with its page counted", await visible(browser, lambda: entry(second.id).filter(has_text="1 page of the web UI open").first))
    await browser.run(lambda: entry(second.id).first.get_by_role("link", name=second.id).click())
    await browser.run(lambda: window(second).get_by_role("button", name="Revoke").click())
    check("Revoke of the second link, from the first page: no warning about this page (it came through another link)",
          await visible(browser, lambda: revoke(second).get_by_role("button", name="Revoke")) and await browser.run(lambda: revoke(second).get_by_text("may end this page").count()) == 0)
    await browser.run(lambda: revoke(second).get_by_role("button", name="Revoke").click())
    ok = await until(pilot, lambda: second.revoked and second.id not in h.web_links, 20)
    ended = await shows(browser, page2, "Session ended.")
    check("…Revoke: the second browser's page says that its session ended; the link's token opens nothing any more", ok and ended, (second.revoked, ended))
    ok = await until(pilot, lambda: second.id not in app.webui.server.pages.values(), 15)
    check("…the first page goes on: its window says revoked, the list is there, its own link is as it was; no error in either page", ok and app.is_running
          and await visible(browser, lambda: window(second).get_by_text("takes no more logins: revoked")) and await visible(browser, found)
          and first.open() and first.id in app.webui.server.pages.values() and errors == [] and errors2 == [], (errors, errors2))
    check("…and no secret is in either page", await browser.run(traces) == [] and await browser.run(lambda: traces(page2)) == [],
          (await browser.run(traces), await browser.run(lambda: traces(page2))))
    await browser.run(lambda: window(second).get_by_role("button", name="Close").click())
    await absent(browser, lambda: window(second))
    await browser.run(lambda: found().get_by_role("button", name="Close").click())
    await absent(browser, found)

    # ---- the header in a narrow window
    await browser.run(lambda: page.set_viewport_size({"width": 640, "height": 800}))
    async def header():
      return await page.evaluate("""() => { const w = window.innerWidth;
        const out = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.left < -1 || r.right > w + 1); };
        return {scroll: document.documentElement.scrollWidth > w + 1,
                out: [...document.querySelectorAll('header button, header .q-tab, header [data-testid]')].filter(out).map(e => e.innerText)}; }""")
    await pilot.pause(0.5)
    narrow = await browser.run(header)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_links_flow_narrow-{BROWSER}.png")))
    check("a narrow window: the header of a phone: the countdown, the control and the tabs stay inside the window", narrow == {"scroll": False, "out": []}
          and await visible(browser, control), narrow)
    await browser.run(lambda: page.get_by_test_id("menu").click())
    check("…This slurp in your browser… is in ☰", await visible(browser, lambda: page.get_by_test_id("menu-web_view"))
          and await absent(browser, lambda: page.locator("header").get_by_role("button", name="This slurp in your browser…").filter(visible=True)))
    await browser.run(lambda: page.keyboard.press("Escape"))
  finally:
    if client is not None:
      client.send("exit\r")
      await client.wait(pilot, 5)
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_links_flow")
    browser.stop()
    for l in list(app.link_manager.links): # (the tests after this one count the links)
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
    update_config(**config_before)
