"""The job list of a page whose tab shows its overview first (Options: At the start a tab shows, the default): its
rows came while it was hidden; opened (the overview's Jobs), it shows all of them as far as the table reaches, not a
dozen under a scrollbar for all of them until a scroll (web/theme.py VIRTUAL_JS: every such table of a page, measured again as it comes into view). Against the lab, in a real browser."""
import asyncio

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import ui_scenarios as uis # noqa: E402
from ui_scenarios import check, until # noqa: E402
from browserkit import BrowserThread, HolderThread # noqa: E402
from web_scenarios import open_page, table_filled, to_job_list # noqa: E402
from slurp.ui.screens.links import LinkSetupScreen # noqa: E402


async def t_first_shown(app, pilot):
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None and app.cluster.loaded, 30)
  browser = await asyncio.to_thread(BrowserThread("chromium", uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  start_page = app.start_page
  app.start_page = lambda: "overview"
  try:
    await to_job_list(app, pilot)
    await pilot.press("W")
    await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen) and app.webui.running, 20)
    h = holder.holder
    page, status = await open_page(browser, await browser.context(), f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}")
    await browser.run(lambda: page.set_viewport_size({"width": 1400, "height": 1300})) # (a tall screen: more rows fit than the dozen)
    async def open_jobs():
      from playwright.async_api import expect
      await page.get_by_role("tab").filter(has_text=app.cluster.name).first.click()
      jobs = page.get_by_test_id("overview-jobs").filter(visible=True).first
      await expect(jobs).to_be_visible(timeout=20000)
      await jobs.click()
      await expect(page.locator(".q-table__middle").filter(visible=True).first).to_be_visible(timeout=10000)
    await browser.run(open_jobs)
    got = await table_filled(browser, page)
    check(f"the overview first, then its Jobs: the {len(app.cluster.jobs)} jobs fill the table to its bottom", got["filled"], got)
  finally:
    app.start_page = start_page
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_joblist_first_shown")
    browser.stop()
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None


def test_web_joblist_first_shown(ui, check):
  ui(t_first_shown, check)
