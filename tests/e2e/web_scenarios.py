"""The web UI against the lab in a real browser (Playwright): scenarios t_web_* run in the logged-in app of a UI session
(ui_scenarios.UISession), with a session holder of the test's (browserkit.HolderThread) and web links through the lab's
relay (the user's ssh -L, with the link's password). BROWSER: the browser of the test (--browser; chromium by default).
Every check that a browser shows something waits for it (Playwright's expect): no fixed pauses."""
import asyncio
import os
import signal
import urllib.error
import urllib.request

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import PHONE, PULL, BrowserThread, HolderThread, TlsEdge, tunnel
from slurp.config import update_config
from slurp.links.share import Link
from slurp.ui.screens.dialogs import ConfirmScreen
from slurp.ui.screens.links import LinkScreen, LinkSetupScreen

BROWSER = "chromium"


async def fetch(url, headers=None):
  """(status, body) of a GET without a browser (no cookies)"""
  def get():
    try:
      with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=10) as r:
        return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
      return e.code, e.read().decode(errors="replace")
    except Exception as e:
      return 0, str(e)
  return await asyncio.to_thread(get)


async def reaches(base, t=20):
  """The user's tunnel is up: the holder answers through it (403 without a token)"""
  for _ in range(int(t / 0.25)):
    if (await fetch(base + "/"))[0] == 403:
      return True
    await asyncio.sleep(0.25)
  return False


async def shows(browser, page, text, timeout=20000):
  """The page shows the text (waits for it)"""
  from playwright.async_api import expect
  async def look():
    try:
      await expect(page.get_by_text(text, exact=False).filter(visible=True).first).to_be_visible(timeout=timeout)
      return True
    except AssertionError:
      return False
  return await browser.run(look)


async def row(browser, page, name, contains, timeout=20000):
  """The tab with that name (in the header) shown, the state of its connection once it contains the text -> its text
  ("" if it does not)"""
  from playwright.async_api import expect
  async def look():
    await page.get_by_role("tab").filter(has_text=name).first.click(timeout=timeout)
    state = page.get_by_test_id("connection")
    try:
      await expect(state).to_contain_text(contains, timeout=timeout)
    except AssertionError:
      return ""
    return await state.inner_text()
  return await browser.run(look)


# (where a control is: a button when wide, an entry of a menu at a phone's size: ⋮ beside the subtabs, ☰)
TAB_ACTIONS = {"shell": "Shell on the cluster", "directory": "Open a directory…", "drive": "Map a directory…"}
HEADER_ACTIONS = {"web_view": "This slurp in your browser…", "about": "About slurp"}

async def tab_action(browser, page, action):
  """Shell on the cluster, Open a directory… or Map a directory… (TAB_ACTIONS) of the tab shown, clicked"""
  await _button_or_entry(browser, page, TAB_ACTIONS[action], "tab-actions", f"tab-action-{action}")

async def header_action(browser, page, action):
  """This slurp in your browser… or About slurp (HEADER_ACTIONS), clicked"""
  await _button_or_entry(browser, page, HEADER_ACTIONS[action], "menu", f"menu-{action}")

async def _button_or_entry(browser, page, name, menu, entry):
  async def act():
    wide = page.locator("button").and_(page.get_by_role("button", name=name, exact=True)).filter(visible=True) # (not the entry of a menu that still closes)
    dots = page.get_by_test_id(menu).filter(visible=True)
    await wide.or_(dots).first.wait_for() # (count() does not wait)
    if await wide.count():
      await wide.click()
      return
    await dots.click()
    await page.get_by_test_id(entry).filter(visible=True).click()
  await browser.run(act)

async def reload_view(browser, page):
  """Reload of the view shown: its button; at a phone's size the view is pulled down from its top"""
  async def act():
    if PHONE:
      await page.evaluate("window.scrollTo(0, 0)")
      await page.evaluate(PULL, {})
    else:
      await page.get_by_role("button", name="Reload").filter(visible=True).first.click()
  await browser.run(act)

async def to_contents(browser, page):
  """At a phone's size what one chose (a guide, a rule, an item of an HDF5 file) takes the place of the list it is in: back
  to that (Contents). A wide page has both beside each other"""
  if PHONE:
    await browser.run(lambda: page.get_by_role("button", name="Contents", exact=True).filter(visible=True).click())

async def press_tab_close(browser, page, name):
  """✕ of a tab of the header: at a phone's size only the chosen tab has it, so it is chosen first"""
  tab = page.locator('header [role="tab"]').filter(has_text=name)
  if PHONE:
    await browser.run(lambda: tab.click())
  await browser.run(lambda: tab.get_by_test_id("tab-close").click())


async def to_job_list(app, pilot):
  """Close the dialogs on top (e.g. "the web link ends in …"): a scenario starts and ends at the job list"""
  from textual.screen import ModalScreen
  for _ in range(10):
    if not isinstance(app.screen, ModalScreen):
      return
    app.pop_screen()
    await pilot.pause(0.2)


async def open_page(browser, ctx, url):
  """A new tab of that browser at the URL -> (the page, the status of its load)"""
  page = await browser.run(lambda: ctx.new_page())
  response = await browser.run(lambda: page.goto(url))
  return page, response.status if response else 0


async def t_web_link(app, pilot):
  """M0: W starts the web UI with the web view; a web link through the lab's relay: the user's ssh -L with the link's
  password; the browser opens the web UI only with the link's own token, and it shows the tabs and their connections;
  a reload without the token is refused; /terminal is the terminal page; two browsers at once; a revoked link and an
  expired one end their open pages (they say so) and their token opens nothing any more, also when the holder is
  reached another way"""
  import linkkit
  linkkit.configure(uis.HERE)
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  # the browser first: one that does not start leaves nothing to undo (and the app's first load is done: a worker
  # still delivering to the app as its test ends keeps the test's process from exiting)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  tunnels = []
  try:
    await until(pilot, lambda: app.cluster.loader is None, 30)
    await to_job_list(app, pilot)
    await pilot.press("W")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20)
    h = holder.holder
    check("W: the web view starts, and the web UI is registered with the holder", ok and app.webui.running and h.web_ui is not None,
          (ok, app.webui.running, h.web_ui))
    scr = app.screen
    intro = str(scr.query_one("#setup-web-intro").render()) if ok else ""
    check("the Web dialog says: the URL opens the web UI, /terminal the terminal page (Take over)",
          "web UI" in intro and "/terminal" in intro and "Take over" in intro, intro)
    app.save_screenshot(filename="web_dialog.svg", path=uis.OUT)
    scr.query_one("#setup-relay-custom").value = True
    scr.query_one("#setup-relay").value = "lab-relay"
    await pilot.pause(0.2)
    await pilot.click("#setup-create")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkScreen), 15)
    link = app.screen.link if ok else None
    ok = ok and await until(pilot, lambda: link.ready(), 20)
    check("a web link through the lab's relay, with a token of its own (not the web view's)",
          ok and link.web_token and link.web_token != h.web_token and link.id in h.web_links, link and (link.relay_state, link.relay_error))
    await until(pilot, lambda: len(app.screen.query(".lv-command-text")) >= 3, 10)
    texts = [str(w.render()) for w in app.screen.query(".lv-command-text")]
    check("its window: the URL with its token (the web UI), and the terminal page's at /terminal",
          any(f"/?token={link.web_token}" in t for t in texts) and any(f"/terminal?token={link.web_token}" in t for t in texts), texts)
    await pilot.pause(0.5) # (the commands came in just now: drawn, for the screenshot)
    app.save_screenshot(filename="web_link_window.svg", path=uis.OUT)
    await pilot.press("escape")
    await pilot.pause(0.3)

    local = linkkit.free_port()
    tunnels.append(tunnel(link, local, linkkit.KNOWN))
    base = f"http://localhost:{local}"
    check("the user's tunnel reaches the holder; without the token: refused", await reaches(base))

    one = await browser.context()
    page, status = await open_page(browser, one, f"{base}/?token={link.web_token}")
    check("the browser opens the web UI with the link's token", status == 200 and await shows(browser, page, "Local"), status)
    local_row = await row(browser, page, "Local", "local")
    lab = await row(browser, page, "lab", "● SSH")
    check("it shows the app's tabs and the state of their connections, as the TUI's footer: local, the lab logged in (● SSH …)",
          "● SSH" in lab and local_row.strip() == "local", (lab, local_row))
    # M1: the tab's job list, the TUI's (its rows, its status line); sorted in this browser by a click on a header
    ok = await shows(browser, page, "run39")
    status = await browser.run(lambda: page.get_by_test_id("status").filter(visible=True).inner_text())
    check("the lab's job list in the browser, as the TUI's: its jobs, its status line", ok and "queued (" in status and "updated" in status,
          status)
    async def sort_by_name():
      from playwright.async_api import expect
      await page.get_by_role("columnheader").filter(has_text="Name").first.click()
      try:
        await expect(page.get_by_role("columnheader").filter(has_text="Name ▲")).to_be_visible(timeout=10000)
      except AssertionError:
        return False
      return True
    check("a click on a header sorts the list by it (marked ▲)", await browser.run(sort_by_name))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_ui-{BROWSER}.png")))
    other = await browser.context()
    page2, status = await open_page(browser, other, f"{base}/?token={link.web_token}")
    check("a second browser at the same time, its own page", status == 200 and "● SSH" in await row(browser, page2, "lab", "● SSH"))
    response = await browser.run(lambda: page2.goto(f"{base}/"))
    body = await browser.run(lambda: page2.content())
    check("a reload without the token: refused (the browser's ticket does not open the page)", response.status == 403 and "token" in body,
          response.status)
    page3, status = await open_page(browser, other, f"{base}/terminal?token={link.web_token}")
    ok = await until(pilot, lambda: any(v.kind == "web" for v in h.views), 15)
    check("/terminal: the terminal page, a view of the holder as the web view was", status == 200 and ok, (status, [v.label for v in h.views]))
    await browser.run(lambda: page2.goto(f"{base}/?token={link.web_token}"))
    check("(the second browser's page again)", await shows(browser, page2, "Local"))
    for _ in range(100): # (both pages' sockets up)
      if await asyncio.to_thread(app.webui.browsers) == 2:
        break
      await asyncio.sleep(0.1)
    await pilot.press("q")
    ok = await until(pilot, lambda: isinstance(app.screen, ConfirmScreen), 10)
    message = str(app.screen.query_one("#confirm-message").render()) if ok else ""
    check("Quit asks, counting the web UI's browser tabs (they end too)", "The web UI is open in 2 browser tabs" in message, message)
    if ok:
      await pilot.click("#confirm-no")
      await pilot.pause(0.3)

    # a second link, to end by its time limit (and so that the web view goes on after the first one's Revoke)
    second = Link("web", "this slurp (ends soon)", app.cluster.name, lambda: [], relay="lab-relay", uses=None, expiry=45,
                  web_port=app.web_port, web_token="")
    token, why = await asyncio.to_thread(app.webui.link_token, second)
    second.web_token = token or ""
    app.link_manager.create(second)
    ok = await until(pilot, lambda: second.ready(), 20)
    check("a second web link, its own token", ok and token and token != link.web_token, why)

    app.link_manager.revoke(link)
    ended = await shows(browser, page, "Session ended.")
    check("Revoke: the open web UI says the session ended (it does not stay, trying to reconnect)", ended)
    ok = await until(pilot, lambda: app.webui.server.told[1] >= 1, 10)
    check("…it was told before the link's token went (it answered): not a race with the end of its socket", ok, app.webui.server.told)
    check("…and it stays so (the notice for a page that lost slurp unannounced leaves it alone)",
          await browser.run(lambda: page.evaluate("window.slurpEnded === true")))
    check("an ended web link cannot be extended (its token is gone)", app.link_manager.extend(link, 3600) is False)
    window = LinkScreen(link)
    app.push_screen(window) # (the second link's "ends soon" may come on top of it: the window itself is looked at)
    ok = await until(pilot, lambda: window.is_mounted and window.query("#lv-state") and not window.query_one("#lv-extend").display, 10)
    check("…its window offers no Extend", ok)
    await to_job_list(app, pilot)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_ended-{BROWSER}.png")))
    status, _ = await fetch(f"http://127.0.0.1:{h.web[1]}/?token={link.web_token}")
    check("…and the link's token opens nothing any more, also when the holder is reached another way", status == 403, status)
    check("…the terminal page that came through it is gone", await until(pilot, lambda: not any(v.kind == "web" for v in h.views), 10))
    check("…its tunnel (the user's ssh) ended", tunnels[0].wait(10) is not None)

    local2 = linkkit.free_port()
    tunnels.append(tunnel(second, local2, linkkit.KNOWN))
    base2 = f"http://localhost:{local2}"
    check("the second link's tunnel", await reaches(base2))
    page4, status = await open_page(browser, one, f"{base2}/?token={second.web_token}")
    check("the second link opens the web UI", status == 200 and await shows(browser, page4, "Local"))
    ok = await until(pilot, lambda: second.expired(), 60)
    ended = await shows(browser, page4, "Session ended.")
    check("its time limit: the open web UI says the session ended", ok and ended)
    for _ in range(50): # (its pages are told first, then its token goes)
      status, _ = await fetch(f"http://127.0.0.1:{h.web[1]}/?token={second.web_token}") if h.web else (0, "")
      if status in (403, 0):
        break
      await pilot.pause(0.1)
    check("…its token opens nothing any more (or the web view stopped, no web link being left)", status in (403, 0), status)
    ok = await until(pilot, lambda: app.web_port is None and h.web is None and not app.webui.running, 15)
    check("no web link left: the web view and the web UI stop", ok, (app.web_port, h.web, app.webui.running))
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_link")
    browser.stop()
    for t in tunnels:
      try:
        os.kill(t.pid, signal.SIGTERM)
      except ProcessLookupError:
        pass
    for l in [l for l in app.link_manager.links if l.kind == "web"]: # (the tests after this one count the links)
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
    update_config(link_relay_web=None, link_relay_custom=None)


CF_HOST = "fake-words-here.trycloudflare.com"

async def t_web_cloudflare_link(app, pilot):
  """M0, Cloudflare as far as the lab goes: a web link through Cloudflare (a fake cloudflared gives the address; a TLS
  relay stands in for Cloudflare's edge, the browser finds the address at this machine). The web UI over HTTPS with the
  link's token, its ticket only for HTTPS (__Host-, Secure); Revoke ends the open page, and the address opens nothing
  any more although the edge still leads to the holder (the token is gone, not only the tunnel)"""
  import slurp.links.cloudflare as cf
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT, resolve=[CF_HOST]).start) # (first: as in t_web_link)
  fake = os.path.join(uis.OUT, "fake-cloudflared-web")
  open(fake, "w").write(f"""#!/bin/sh
[ "$1" = "--version" ] && {{ echo "cloudflared version 2099.1.0 (fake)"; exit 0; }}
echo "2099-01-01T00:00:00Z INF |  https://{CF_HOST}  |" >&2
sleep 0.5
echo "2099-01-01T00:00:01Z INF Registered tunnel connection connIndex=0 location=zrh" >&2
exec sleep 300
""")
  os.chmod(fake, 0o755)
  update_config(cloudflared=fake)
  resolves = cf.resolves
  cf.resolves = lambda host: True # (the fake name is in no DNS)
  holder = HolderThread().start()
  holder.attach_app()
  edge = None
  try:
    await until(pilot, lambda: app.cluster.loader is None, 30)
    await to_job_list(app, pilot)
    await pilot.press("W")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20)
    h = holder.holder
    check("W: the Web dialog", ok, app.screen)
    app.screen.query_one("#setup-relay-cloudflare").value = True
    await pilot.pause(0.3)
    await pilot.click("#setup-create")
    ok = ok and await until(pilot, lambda: isinstance(app.screen, LinkScreen), 15)
    link = app.screen.link if ok else None
    ok = ok and await until(pilot, lambda: link.ready() and h.web_links.get(link.id, {}).get("host") == CF_HOST, 20)
    check("a web link through Cloudflare: its address, its own token, both known to the holder", ok and link.web_token != h.web_token,
          link and (link.relay_state, link.public_host, h.web_links))
    await pilot.press("escape")
    await pilot.pause(0.3)
    edge = TlsEdge(CF_HOST, h.web[1])
    port = await holder.call(edge.start)
    base = f"https://{CF_HOST}:{port}"
    ctx = await browser.context(ignore_https_errors=True)
    page, status = await open_page(browser, ctx, f"{base}/?token={link.web_token}")
    check("over HTTPS, at the link's address: the web UI", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    cookies = await browser.run(lambda: ctx.cookies())
    ticket = [c for c in cookies if c["name"].startswith("__Host-slurp_web")]
    check("…its ticket for HTTPS only (__Host-: no other address can set it; Secure, HttpOnly, SameSite=Strict)",
          ticket and ticket[0]["secure"] and ticket[0]["httpOnly"] and ticket[0]["sameSite"] == "Strict", cookies)
    other, status = await open_page(browser, ctx, f"https://{CF_HOST}:{port}/")
    check("…without the token: refused", status == 403)
    app.link_manager.revoke(link)
    check("Revoke: the open web UI says the session ended", await shows(browser, page, "Session ended."))
    status, _ = await fetch(f"http://127.0.0.1:{h.web[1]}/?token={link.web_token}", headers={"Host": CF_HOST}) if h.web else (0, "")
    response = await browser.run(lambda: other.goto(f"{base}/?token={link.web_token}"))
    check("…the address opens nothing any more, although the edge still leads to the holder (the token is gone)",
          (response is None or response.status in (403, 421)) and status in (0, 403, 421), (response and response.status, status))
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_cloudflare")
    browser.stop()
    if edge is not None:
      await holder.call(edge.stop)
    cf.resolves = resolves
    for l in [l for l in app.link_manager.links if l.kind == "web"]:
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
    update_config(cloudflared=None, link_relay_web=None)


FILLED = """() => {
  const m = [...document.querySelectorAll('.q-table__middle')].find(e => e.offsetParent !== null);
  if (!m) return null;
  const r = m.getBoundingClientRect(), at = document.elementFromPoint(r.left + r.width / 2, Math.min(r.bottom, window.innerHeight) - 8);
  const tbody = at && at.closest('tbody'); // (a job's row: not in the virtual scroll's spacers around them, tbodys of their own)
  return {rows: m.querySelectorAll('tbody.q-virtual-scroll__content tr').length, scroll: m.scrollHeight, client: m.clientHeight,
          row_at_bottom: !!(tbody && tbody.classList.contains('q-virtual-scroll__content') && at.closest('tr'))};
}"""

async def table_filled(browser, page, seconds=3):
  """The job table shown fills its height with rows (its virtual scroll measured where it is), or has fewer than
  that -> {"filled", "rows": rendered, "scroll", "client", "row_at_bottom"}; it waits up to seconds for it"""
  import asyncio
  async def look():
    got = None
    for _ in range(int(seconds / 0.1)):
      got = await page.evaluate(FILLED)
      if got and (got["row_at_bottom"] or got["scroll"] <= got["client"]):
        return dict(got, filled=True)
      await asyncio.sleep(0.1)
    return dict(got or {}, filled=False)
  return await browser.run(look)
