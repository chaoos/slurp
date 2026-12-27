"""A link's window of the web UI, in a real browser (Playwright) through the session holder, against the lab: the page
came through a web link made in slurp's terminal (W, the lab's relay), with the link's own token. The header's
countdown opens the link's window: its password and the token of its URL are dots in the page, Copy puts the real ones
on the browser's clipboard and nowhere in the page; Open on my computer hands the helper's link, with the token, to
the browser in a frame nobody sees; Extend lifetime… moves the link's end, in the app and in the holder; Revoke warns that this may end this
page, and ends it ("Session ended.") while the app goes on. Run in the logged-in app of a UI session
(ui_scenarios.UISession), as web_scenarios.py's."""
import asyncio
import os
import re

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from slurp.config import update_config
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, row, shows, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"
DOTS = "••••••••"
# (Firefox and WebKit give a page no clipboard to read back: what the page writes is kept for the test instead)
KEEP_COPIES = """window.slurpCopied = [];
if (navigator.clipboard) {
  navigator.clipboard.writeText = (text) => { window.slurpCopied.push(text); return Promise.resolve(); };
  navigator.clipboard.write = async ([item]) => { window.slurpCopied.push(await (await item.getType("text/plain")).text()); }; // (begun in the click)
}"""
# The helper's link is not really opened: the frame the page opens it in hands it to the test instead. (A browser
# asks its user whether to open a slurp:// link, with a window of its own that a headless browser cannot answer and
# that keeps the clicks after it from the page; and on a machine with the slurp helper the test would start it.)
KEEP_HELPER = """window.slurpOpened = [];
(() => { const real = Object.getOwnPropertyDescriptor(HTMLIFrameElement.prototype, "contentWindow");
  Object.defineProperty(HTMLIFrameElement.prototype, "contentWindow", {configurable: true, get() {
    if (this.id !== "slurp-helper-frame") return real.get.call(this);
    return {location: {set href(url) { window.slurpOpened.push(url); }}}; }}); })();"""


async def t_web_link_window(app, pilot):
  """M4, part C: a link's window in a real browser, as far as a browser's own part goes (the rest:
  tests/web/test_link_window.py, test_link_ending.py, test_helper_setup.py with NiceGUI's simulated browser)"""
  import linkkit
  linkkit.configure(uis.HERE)
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  try:
    await until(pilot, lambda: app.cluster.loader is None, 30)
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder)
    check("a web link made in slurp's terminal (W, through the lab's relay), its own token", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    h = holder.holder
    base = f"http://127.0.0.1:{h.web[1]}"
    real = BROWSER == "chromium" # (its clipboard can be read back)
    ctx = await browser.context(**({"permissions": ["clipboard-read", "clipboard-write"]} if real else {}))
    await browser.run(lambda: ctx.add_init_script(KEEP_HELPER if real else KEEP_COPIES + KEEP_HELPER))
    errors = []
    page, status = await open_page(browser, ctx, f"{base}/?token={link.web_token}")
    await browser.collect_errors(page, errors)
    check("the browser opens the web UI with the link's token: the page came through that link", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH")
          and link.id in app.webui.server.pages.values(), (status, app.webui.server.pages))
    async def clipboard():
      return await page.evaluate("navigator.clipboard.readText()" if real else "window.slurpCopied[window.slurpCopied.length - 1] || ''")
    async def traces():
      """Where the link's password and its token are in the page: its elements (their text and attributes), its fields"""
      html = await page.content()
      values = " ".join(await page.evaluate("() => [...document.querySelectorAll('input, textarea')].map(e => e.value)"))
      return [name for name, secret in (("password", link.password), ("token", link.web_token)) if secret in html or secret in values]
    dialog = lambda text: page.get_by_role("dialog").filter(has_text=text).filter(visible=True)
    window = lambda: dialog(f"Link {link.id}: web")
    # the header's countdown: the link's window
    timer = lambda: page.get_by_test_id("web-timer")
    check("the header counts down to the web link's end", await visible(browser, timer) and re.match(r"⏱ \d+:\d\d", await browser.run(lambda: timer().inner_text())) is not None)
    await browser.run(lambda: timer().click())
    check("a click on it: the link's window", await visible(browser, window)
          and await visible(browser, lambda: window().get_by_text("◀ this page came through this link")))
    check("…its commands, the password and the token of its URL as dots", await visible(browser, lambda: window().get_by_text(f"http://localhost:8000/?token={DOTS}", exact=True))
          and await visible(browser, lambda: window().get_by_test_id("link-password").get_by_text(DOTS, exact=True)))
    check("…neither the password nor the token is in the page", await browser.run(traces) == [], await browser.run(traces))
    # Copy: the real ones, to the clipboard only
    await browser.run(lambda: window().get_by_test_id("link-password").get_by_role("button", name="Copy").click())
    ok = await shows(browser, page, f"copied the password of link {link.id}")
    check("Copy of the password: the real one is on the browser's clipboard, said so", ok and await browser.run(clipboard) == link.password)
    await browser.run(lambda: window().get_by_test_id("link-command-1").get_by_role("button", name="Copy").click())
    ok = await shows(browser, page, "copied 2. Then open in your browser")
    check("Copy of the URL: with its real token", ok and await browser.run(clipboard) == f"http://localhost:8000/?token={link.web_token}")
    check("…and still neither is in the page (not in the notifications either)", await browser.run(traces) == [], await browser.run(traces))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_link_window-{BROWSER}.png")))
    # Open on my computer (the frame hands the link to the test: KEEP_HELPER)
    await browser.run(lambda: window().get_by_role("button", name="Open on my computer").click())
    ok = await shows(browser, page, "Your browser hands the link to the slurp helper")
    async def frame():
      return await page.evaluate("() => { const f = document.getElementById('slurp-helper-frame'); return [f ? f.getAttribute('src') : 'none', f ? getComputedStyle(f).display : '', window.slurpOpened]; }")
    src, display, opened = await browser.run(frame)
    check("Open on my computer: the page opens the helper's link itself, in a frame nobody sees, and says what happens next", ok and display == "none" and len(opened) == 1
          and opened[0].startswith("slurp://web?") and f"id={link.id}" in opened[0], (display, len(opened)))
    check("…the link carries the web link's token to the helper, not its password; it is in no attribute of the page, the token still nowhere in it",
          len(opened) == 1 and f"tok={link.web_token}" in opened[0] and link.password not in opened[0] and src is None and await browser.run(traces) == [], src is None)
    check("…the page stays as it is (its window, its address), no error", await visible(browser, window) and page.url.startswith(base) and errors == [], (page.url, errors))
    # Extend lifetime…
    end = link.expires
    await browser.run(lambda: window().get_by_role("button", name="Extend lifetime…").click())
    ask = lambda: dialog(f"Extend the lifetime of link {link.id}")
    # (with the day when it ends after midnight: a run after 23:00)
    check("Extend lifetime…: its dialog, with until when", await visible(browser, ask) and await visible(browser, lambda: ask().get_by_text(re.compile(r"now until (?:\w{3} \d\d \w{3} )?\d\d:\d\d"))))
    await browser.run(lambda: ask().get_by_role("button", name="Extend").click())
    ok = await until(pilot, lambda: link.expires != end, 20)
    check("Extend: the link lives an hour longer", ok and abs(link.expires - (end + 3600)) < 2, link.expires - end)
    ok = await until(pilot, lambda: (h.web_links.get(link.id) or {}).get("expires") == link.expires, 20)
    check("…the holder's end of it moves too (it would end the link itself at the old one)", ok, (h.web_links.get(link.id), link.expires))
    check("…said in the page by the app, with the link it was done through; the dialog closed, the window stays",
          await shows(browser, page, f"extended from a browser (through web link {link.id})") and await absent(browser, ask) and await visible(browser, window))
    # Revoke of the link the page came through
    await browser.run(lambda: window().get_by_role("button", name="Revoke").click())
    question = lambda: dialog(f"Revoke link {link.id}")
    check("Revoke: its question warns that this may end this page", await visible(browser, lambda: question().get_by_text("This page came through this link: revoking it may end this page")))
    await browser.run(lambda: question().get_by_role("button", name="Revoke").click())
    ended = await shows(browser, page, "Session ended.")
    ok = await until(pilot, lambda: link.revoked and link.id not in h.web_links, 20)
    check("…Revoke: the page says that its session ended; the link is revoked, its token opens nothing any more", ended and ok, (ended, link.revoked, list(h.web_links)))
    ok = await until(pilot, lambda: not app.webui.server or link.id not in app.webui.server.pages.values(), 15)
    check("…the app goes on (it did not wait for the page it ended), the page is gone from the web UI", ok and app.is_running and errors == [], errors)
    status = await browser.run(lambda: page.goto(f"{base}/?token={link.web_token}"))
    check("…a reload gets nothing", status is None or status.status in (403, 404, 502, 503), status and status.status)
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_link_window")
    browser.stop()
    for l in [l for l in app.link_manager.links if l.kind == "web"]: # (the tests after this one count the links)
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
    update_config(link_relay_web=None, link_relay_custom=None)
