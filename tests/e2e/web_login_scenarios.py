"""The web UI against the lab in a real browser (Playwright): a tab connected from the browser, with its shared login
typed in the browser's terminal (the lab's passphrase), then its job list; two browsers and the TUI on three tabs at
once, each acting on its own (a reload in a browser loads the tab that browser shows, never the TUI's: the CURRENT
pitfall). No web link here: the web view's first token opens the page while no link has one of its own."""
import asyncio

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import PHONE, BrowserThread, HolderThread
from web_scenarios import open_page, shows, to_job_list
from slurp.state import ClusterSession
from slurp.ui.screens.links import LinkSetupScreen

BROWSER = "chromium"


async def t_web_login_and_views(app, pilot):
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  lab2 = None
  try:
    await to_job_list(app, pilot)
    tui_tab = app.cluster
    await pilot.press("W")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen) and app.webui.running, 20)
    h = holder.holder
    check("W: the web view and the web UI run", ok and h.web is not None, (ok, h.web))
    base = f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}"
    lab2 = ClusterSession("lab2", "lab") # (a tab of the lab not connected yet; the TUI keeps showing its own)
    app.clusters.append(lab2)
    app.refresh_cluster_tabs()
    one = await browser.context()
    page, status = await open_page(browser, one, base)
    check("the browser opens the web UI (the web view's first token: no link has one yet)", status == 200 and await shows(browser, page, "Local"), status)
    async def connect():
      from playwright.async_api import expect
      await page.get_by_role("tab").filter(has_text="lab2").first.click()
      await expect(page.get_by_text("Not connected to lab").first).to_be_visible(timeout=15000)
      await page.get_by_role("button", name="Connect").first.click()
      rows = page.locator(".xterm-rows").filter(visible=True).first
      try:
        await expect(rows).to_contain_text("passphrase", timeout=30000)
      except AssertionError:
        return False
      return True
    asked = await browser.run(connect)
    check("Connect in the browser: the tab's login shows in the browser's terminal, asking for the lab's passphrase", asked)
    check("…the TUI keeps showing its own tab, not this login (a browser's Connect does not take its pane)",
          app.cluster is tui_tab and app.shell is not lab2.login_terminal, (app.cluster.name, app.shell))
    focused = await browser.run(lambda: page.evaluate("() => !!document.activeElement && !!document.activeElement.closest('.xterm')"))
    if PHONE:
      check("…on a phone its terminal does not take the focus by itself (the keyboard would cover the page): by a tap", not focused)
      await browser.run(lambda: page.locator(".xterm").filter(visible=True).first.tap())
    else:
      check("…its terminal has the focus at once: the passphrase is typed without a click into it", focused)
    async def type_passphrase():
      await page.keyboard.type("pw123")
      await page.keyboard.press("Enter")
    await asyncio.sleep(0.8) # (after the prompt: ssh flushes what was typed before it)
    await browser.run(type_passphrase)
    ok = await until(pilot, lambda: lab2.connection is not None and lab2.connection.ready and lab2.loaded, 40)
    check("typed in the browser: the tab logs in, its job list loads (the app's own load, as after the TUI's login)", ok,
          (lab2.connection and lab2.connection.state, lab2.loaded))
    check("…and the browser shows it", await shows(browser, page, "run39"))
    await browser.run(lambda: page.screenshot(path=f"{uis.OUT}/web_login-{BROWSER}.png"))
    # two browsers and the TUI on three tabs: each acts on its own
    two = await browser.context()
    page2, status = await open_page(browser, two, base)
    async def show_local():
      await page2.get_by_role("tab").filter(has_text="Local").first.click()
    await browser.run(show_local)
    lab_loads, local_loads = tui_tab.load_started, app.clusters[0].load_started
    async def reload_shown():
      await page.get_by_role("button", name="Reload").filter(visible=True).first.click()
    started = lab2.load_started
    await browser.run(reload_shown)
    ok = await until(pilot, lambda: lab2.load_started != started and lab2.loader is None, 30)
    check("a Reload in the first browser loads the tab it shows (lab2): not the TUI's tab, not the other browser's",
          ok and tui_tab.load_started == lab_loads and app.clusters[0].load_started == local_loads,
          (lab2.load_started != started, tui_tab.load_started == lab_loads, app.clusters[0].load_started == local_loads))
    async def reload_local():
      await page2.get_by_role("button", name="Reload").filter(visible=True).first.click()
    started = app.clusters[0].load_started
    await browser.run(reload_local)
    ok = await until(pilot, lambda: app.clusters[0].load_started != started and app.clusters[0].loader is None, 30)
    check("…one in the second browser loads its tab (Local)", ok and tui_tab.load_started == lab_loads)
    check("…the TUI still shows its own tab", app.cluster is tui_tab)
    # Disconnect: the login this browser showed (it logged in there) does not come back, ended
    app.disconnect(lab2, tell=True)
    await until(pilot, lambda: lab2.login_terminal is None or lab2.login_terminal.done, 10)
    await asyncio.sleep(2.5) # (the pages' rows: each second)
    async def login_card_shown():
      return await page.locator(".xterm").filter(visible=True).count() > 0
    check("Disconnect: the browser that logged in does not show the ended login again", not await browser.run(login_card_shown))
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_login")
    browser.stop()
    if lab2 is not None and lab2 in app.clusters:
      app.close_cluster(lab2)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
