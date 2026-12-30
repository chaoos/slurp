"""M5 stage 4's documents in the web UI, in a real browser (Playwright) through the session holder, against the lab:
☰ Menu → Guides: the lab tab's guides in a subtab, with the lab's partitions (its facts asked on the lab), the contents
beside them; a rule's link (kept by the browser's sanitizer) → the rule catalogue of the tab in its subtab, at that
rule, the rule's part scrolled into sight; the search with a single match; ☰ Menu → Rule catalogue; ? slurp: About with
the host name of the machine slurp runs on, a web address of it opens a new browser tab while slurp's page stays;
the ? of the job list: its help in the web's words. Screenshots of each main state go to the lab's out directory. Run
in the logged-in app of a UI session (ui_scenarios.UISession), as web_newjob_scenarios.py's."""
import asyncio
import os
import socket

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import PHONE, BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import header_action, open_page, row, shows, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"


async def t_web_documents(app, pilot):
  """The guides, the catalogue, About and a view's help as a user of the web UI reads them (simulated:
  tests/web/test_guides_page.py, test_catalogue_page.py, test_about_page.py, test_help_texts.py)"""
  from slurp import helptexts
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  shot = lambda p, state: browser.run(lambda: p.screenshot(path=os.path.join(uis.OUT, f"web_documents_{state}-{BROWSER}.png"), animations="disabled"))
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    url = f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}"
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, url)
    check("the browser opens the web UI, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    async def choose(action):
      await browser.run(lambda: page.get_by_test_id("menu").click())
      await browser.run(lambda: page.get_by_test_id(f"menu-{action}").click())
    dialog = lambda: page.get_by_role("dialog").filter(visible=True)

    # ---- ☰ Menu → Guides
    await choose("guides")
    if PHONE: # (its contents come first there)
      await browser.run(lambda: page.get_by_text("NUMA placement", exact=True).filter(visible=True).first.click())
    check("☰ Menu → Guides: the lab tab's guides in a subtab of its own", await visible(browser, lambda: page.get_by_role("tab", name="Guides"))
          and await shows(browser, page, "How to use lab well"))
    check("…with the lab's partitions (its facts, asked on the lab)", await shows(browser, page, "normal (default)"))
    check("…the contents beside them", await visible(browser, lambda: page.get_by_text("NUMA placement", exact=True).filter(visible=True).first))
    await shot(page, "guides")
    url_before = await browser.run(lambda: asyncio.sleep(0, page.url))
    await browser.run(lambda: page.locator('a[href="#rule:B01"]').filter(visible=True).first.click())
    check("a rule's link (the browser kept it): the rule catalogue of the tab at that rule, the page stays",
          await visible(browser, lambda: page.get_by_role("tab", name="Rule catalogue")) and await shows(browser, page, "Rule catalogue › B01")
          and await browser.run(lambda: asyncio.sleep(0, page.url)) == url_before)
    async def in_sight():
      from playwright.async_api import expect
      try:
        await expect(page.locator("h3").filter(has_text="B01").filter(visible=True).first).to_be_in_viewport(timeout=10000)
        return True
      except AssertionError:
        return False
    check("…its part scrolled into sight", await browser.run(in_sight))
    await shot(page, "catalogue")

    # ---- the search
    search = lambda: page.locator('[data-testid="rules-search"] input, input[data-testid="rules-search"]').filter(visible=True).first
    await browser.run(lambda: search().fill("R07"))
    check("the search: a single match, shown", await shows(browser, page, "1 of ") and await visible(browser, lambda: page.locator("h3").filter(has_text="R07").first)
          and await absent(browser, lambda: page.locator("h3").filter(has_text="B01").filter(visible=True)))
    await browser.run(lambda: search().fill(""))
    check("…cleared: all of them again", await visible(browser, lambda: page.locator("h3").filter(has_text="B01").filter(visible=True).first))

    # ---- ☰ Menu → Rule catalogue (shown again)
    await browser.run(lambda: page.get_by_role("tab", name="Jobs").first.click())
    await choose("rule_catalogue")
    check("☰ Menu → Rule catalogue: its subtab shown again, the same one", await shows(browser, page, "Rule catalogue")
          and await browser.run(lambda: page.get_by_role("tab", name="Rule catalogue").count()) == 1)

    # ---- ? slurp: About
    await header_action(browser, page, "about")
    host = socket.getfqdn()
    check("? slurp: About, with the host name of the machine slurp runs on", await visible(browser, lambda: page.get_by_test_id("about-dialog"))
          and await shows(browser, page, host) and await shows(browser, page, "the web UI, in a browser"), host)
    await shot(page, "about")
    async def new_tab():
      async with ctx.expect_page(timeout=10000) as opened:
        await dialog().get_by_role("link", name="CHANGELOG.md").click()
      tab = await opened.value
      out = tab.url
      await tab.close()
      return out
    try:
      opened = await browser.run(new_tab)
    except Exception as e: # (no new tab)
      opened = repr(e)
    check("…a web address in it: a new browser tab; slurp's page stays", "CHANGELOG" in opened
          and await browser.run(lambda: asyncio.sleep(0, page.url)) == url_before, opened)
    await browser.run(lambda: dialog().get_by_role("button", name="Close").click())
    check("…Close", await absent(browser, lambda: page.get_by_test_id("about-dialog").filter(visible=True)))

    # ---- the ? of the job list
    await browser.run(lambda: page.get_by_role("tab", name="Jobs").first.click())
    await browser.run(lambda: page.get_by_test_id("help-MainScreen").filter(visible=True).first.click())
    check("the job list's ?: its help in the web's words, not the terminal's", await visible(browser, lambda: page.get_by_test_id("help-dialog-MainScreen"))
          and await shows(browser, page, "Only problems shows only the jobs with problems")
          and await absent(browser, lambda: page.get_by_text(helptexts.NOT_REWORDED[:40], exact=False)))
    await shot(page, "help")
    await browser.run(lambda: dialog().get_by_role("button", name="Close").click())
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_documents")
    browser.stop()
    for l in list(app.link_manager.links):
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
    await to_job_list(app, pilot)
