"""The connection window of a tab in the web UI, in a real browser (Playwright) through the session holder, against
the lab: a click on the header's words of the connection → the window of the lab's tab (connected: its title and
border, the rows of its real session, ssh -G's answer, the ssh process and its TCP connection on the machine slurp
runs on); it stays where it was scrolled to while it follows; Disconnect (the window stays and says so, every view
showing the tab is told who did it); Reconnect (the window closes, the login is in the page's terminal: the lab's
passphrase typed there logs the tab in again); the local tab's window, closed by Esc. Run in the logged-in app of a UI
session (ui_scenarios.UISession), as web_link_setup_scenarios.py's."""
import asyncio
import os

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, row, shows, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"


async def t_web_connection_window(app, pilot):
  """M5 stage 1's connection window, as far as a browser's own part goes (the rest: tests/web/test_connwindow.py,
  test_connwindow_together.py with NiceGUI's simulated browser)"""
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  cluster = app.cluster
  try:
    await to_job_list(app, pilot)
    first = await web_link(app, pilot, holder) # (the web link the browser comes through: made in slurp's terminal)
    check("a web link made in slurp's terminal (through the lab's relay)", first is not None and first.web_token, first and first.relay_error)
    if first is None:
      return
    base = f"http://127.0.0.1:{holder.holder.web[1]}"
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, f"{base}/?token={first.web_token}")
    check("the browser opens the web UI with its token, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    window = lambda: page.get_by_test_id("conn-window").filter(visible=True)
    rows = lambda: window().get_by_test_id("conn-rows")
    text = lambda locator_fn: browser.run(lambda: locator_fn().inner_text())
    async def has(locator_fn, words, timeout=15000):
      from playwright.async_api import expect
      async def look():
        try:
          await expect(locator_fn()).to_contain_text(words, timeout=timeout)
          return True
        except AssertionError:
          return False
      return await browser.run(look)

    # ---- the window of the connected tab
    await browser.run(lambda: page.get_by_test_id("connection").click())
    c = cluster.connection
    check("a click on the header's words of the connection: the window of the lab's tab, healthy", await visible(browser, window)
          and await has(lambda: window().get_by_test_id("conn-title"), f"Connection of the tab {cluster.name} · ssh {cluster.destination} · ● healthy"),
          await text(lambda: window().get_by_test_id("conn-title")))
    border = await browser.run(lambda: window().evaluate("e => getComputedStyle(e).borderLeftColor + ' ' + getComputedStyle(e).borderLeftWidth"))
    check("…its border says it: good", await browser.run(lambda: window().get_attribute("data-level")) == "good" and border == "rgb(29, 122, 62) 4px", border)
    ok = await has(rows, f"{cluster.destination} → ") and await has(rows, "(ESTAB)")
    shown = await text(rows)
    check("its rows are the real session's: who is logged in, what ssh makes of the destination (ssh -G, a moment later)", ok
          and f"{c.user} on {c.hostname}" in shown and "connected since " in shown and f"number {c.generation}" in shown, shown)
    check("…the ssh process of the machine slurp runs on, titled so: its pid, its control socket, its command line, its TCP connection",
          "ssh process on the machine slurp runs on" in shown.lower() and f"pid {c.proc.pid}, running" in shown and c.control_path in shown
          and "(the whole connection, shells included)" in shown, shown)
    titles = shown.lower() # (the sections' titles: upper case, by the page's style)
    check("…the command channel and the events", "command channel" in titles and "commands (all sessions)" in shown and "events" in titles and "connected as" in shown, shown)
    check("…whose ssh it is, under the title", await visible(browser, lambda: window().get_by_test_id("conn-note").get_by_text("those of the machine slurp runs on")))
    check("…with the terminal's buttons, and SSH settings… and Links…", all([await visible(browser, lambda name=name: window().get_by_role("button", name=name), 5000)
          for name in ("SSH settings…", "Links…", "Check…", "Reconnect", "Disconnect", "Close")]))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_connwindow-{BROWSER}.png")))
    scroller = lambda: window().locator(".q-scrollarea__container")
    await browser.run(lambda: scroller().evaluate("e => { e.scrollTop = 120; }"))
    before = await text(lambda: rows().get_by_text("last answer").first)
    await asyncio.sleep(3.5) # (the snapshot is a new one each second: "last answer 3 s ago", the traffic)
    top = await browser.run(lambda: scroller().evaluate("e => e.scrollTop"))
    check("it follows where it was scrolled to (a row is drawn in place)", top > 0 and await visible(browser, window, 2000), (top, before))

    # ---- Disconnect: the window stays and follows
    await browser.run(lambda: window().get_by_role("button", name="Disconnect").click())
    ok = await until(pilot, lambda: cluster.connection.state == "closed" and not cluster.connection.wanted, 15)
    check("Disconnect: the app ends the tab's session", ok, cluster.connection.state)
    check("…the window stays and says so, its border bad", await has(rows, "disconnected (closed) · Reconnect logs in again")
          and await has(lambda: window().get_by_test_id("conn-title"), "● disconnected")
          and await browser.run(lambda: window().get_attribute("data-level")) == "bad", await text(lambda: window().get_by_test_id("conn-title")))
    said = f"disconnected from a browser (through web link {first.id})"
    check("…the views showing the tab are told who did it: this page and slurp's terminal", await shows(browser, page, said)
          and any(said in m for _, m in uis.notes(app)), uis.notes(app)[-3:])

    # ---- Reconnect: the window closes, the login is in the page
    await browser.run(lambda: window().get_by_role("button", name="Reconnect").click())
    check("Reconnect: the window closes", await absent(browser, window))
    login = lambda: page.locator(".xterm-rows").filter(visible=True).first
    check("…the tab's login is in the page's terminal, asking for the lab's passphrase", await has(login, "passphrase", 30000))
    check("…told to the views showing the tab", await shows(browser, page, f"reconnect asked from a browser (through web link {first.id})"))
    async def type_passphrase():
      await page.locator(".xterm").filter(visible=True).first.click()
      await page.keyboard.type("pw123")
      await page.keyboard.press("Enter")
    await asyncio.sleep(0.8) # (after the prompt: ssh flushes what was typed before it)
    await browser.run(type_passphrase)
    ok = await until(pilot, lambda: cluster.connection is not None and cluster.connection.ready, 40)
    check("typed in the browser: the tab is logged in again", ok and "● SSH" in await row(browser, page, "lab", "● SSH"), cluster.connection and cluster.connection.state)
    await browser.run(lambda: page.get_by_test_id("connection").click())
    check("its window again: connected, a new session", await visible(browser, window) and await has(rows, f"number {cluster.connection.generation}")
          and await has(lambda: window().get_by_test_id("conn-title"), "● healthy"), await text(rows))
    await browser.run(lambda: window().get_by_role("button", name="Close").click())
    check("Close closes it", await absent(browser, window))

    # ---- the local tab
    await browser.run(lambda: page.get_by_role("tab").filter(has_text="Local").first.click())
    await browser.run(lambda: page.get_by_test_id("connection").click())
    check("the local tab's window: one row, no Reconnect, no SSH settings…", await visible(browser, window) and await has(rows, "commands run directly, no SSH")
          and await absent(browser, lambda: window().get_by_role("button", name="Reconnect").filter(visible=True), 3000)
          and await absent(browser, lambda: window().get_by_role("button", name="SSH settings…").filter(visible=True), 3000), await text(rows))
    await browser.run(lambda: page.keyboard.press("Escape"))
    check("…Esc closes it (it asks nothing)", await absent(browser, window))
    ok = await until(pilot, lambda: app.webui.core.conn_viewers == {}, 10)
    check("no window is shown any more: the app builds no snapshot", ok and app.webui.core.conn_data == {}, app.webui.core.conn_viewers)
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_connwindow")
    browser.stop()
    for l in list(app.link_manager.links):
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
