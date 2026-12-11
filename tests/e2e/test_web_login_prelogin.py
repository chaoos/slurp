"""A tab whose SSH settings run a command before the login only when a login without it fails (pre_login_fallback),
connected from a browser against the lab: the plain login fails (the lab's key is not offered), the app logs in again
with the command; the browser's login shows the one, then the other, drawn anew once each, never hidden between
(it drew the login hundreds of times a second, then hid it for a second: web/view.py TabPanel.refresh)"""
import asyncio

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import ui_scenarios as uis # noqa: E402
from ui_scenarios import check, until # noqa: E402
from browserkit import BrowserThread, HolderThread # noqa: E402
from web_scenarios import open_page, shows, to_job_list # noqa: E402
from slurp.state import ClusterSession # noqa: E402
from slurp.ui.screens.links import LinkSetupScreen # noqa: E402
from slurp.web import login as L # noqa: E402


async def t_prelogin(app, pilot):
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread("chromium", uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  kinds = []
  show = L.LoginView.show
  def counted(self, kind, data):
    kinds.append(kind)
    return show(self, kind, data)
  L.LoginView.show = counted
  lab2 = None
  try:
    await to_job_list(app, pilot)
    await pilot.press("W")
    await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen) and app.webui.running, 20)
    h = holder.holder
    lab2 = ClusterSession("lab2", "lab")
    lab2.pre_login, lab2.pre_login_fallback = "echo signing the key; sleep 1", True
    app.clusters.append(lab2)
    app.refresh_cluster_tabs()
    page, status = await open_page(browser, await browser.context(), f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}")
    await shows(browser, page, "Local")
    async def connect():
      from playwright.async_api import expect
      await page.get_by_role("tab").filter(has_text="lab2").first.click()
      await expect(page.get_by_text("Not connected to lab").first).to_be_visible(timeout=15000)
      await page.evaluate("""() => { window.seen = []; setInterval(() => {
        const v = [...document.querySelectorAll('.xterm')].some(e => e.offsetParent !== null);
        if (!window.seen.length || window.seen[window.seen.length - 1] !== v) window.seen.push(v); }, 20); }""")
      await page.get_by_role("button", name="Connect").first.click()
    await browser.run(connect)
    ok = await until(pilot, lambda: lab2.connection is not None and lab2.connection.state == "connecting" and lab2.login_terminal is not None
                     and lab2.login_terminal.vt is not None and any("signing the key" in line for line in lab2.login_terminal.vt.display), 20)
    await asyncio.sleep(3)
    check("the login without the command failed, the one with it runs", ok, lab2.connection and lab2.connection.state)
    seen = await browser.run(lambda: page.evaluate("() => window.seen"))
    check("the browser's login: shown at Connect and from then on, not hidden between the two logins", seen == [False, True], seen)
    resets = kinds.count("reset")
    check("…each login drawn anew once or so, not hundreds of times", 1 <= resets <= 6, resets)
  finally:
    L.LoginView.show = show
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_login_prelogin")
    browser.stop()
    if lab2 is not None and lab2 in app.clusters:
      app.close_cluster(lab2)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None


def test_web_login_prelogin(ui, check):
  ui(t_prelogin, check)
