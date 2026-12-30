"""+ and ✕ of the header's tabs in the web UI, in a real browser (Playwright) through the session holder, against the
lab: a local tab added from one browser (it shows it; a second browser and slurp's terminal get the tab and keep
showing their own), ✕ of a tab (the click does not choose it; its question says who else shows the tab; a click beside
it does not close it, Esc does), Close tab while slurp's terminal shows that tab (the terminal goes back to the tab it
showed before, and so does the second browser), every view told who did it. The form of a new tab is the real one
(web/sshform.py): + opens it, the name Extra filled in and nothing else, Add: a local tab. Run in the logged-in app of
a UI session (ui_scenarios.UISession), as web_link_setup_scenarios.py's."""
import asyncio
import os

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import PHONE, BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, press_tab_close, row, shows, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"
NAME = "Extra"


async def shown_tab(browser, page, name, timeout=10000):
  """The header's tab the page shows is the one with that name (waited for)"""
  from playwright.async_api import expect
  async def look():
    try:
      await expect(page.locator('header [role="tab"][aria-selected="true"]')).to_contain_text(name, timeout=timeout)
      return True
    except AssertionError:
      return False
  return await browser.run(look)


async def t_web_tabsbar(app, pilot):
  """M5 stage 1, part B, as far as a browser's own part goes (the rest: tests/web/test_tabsbar.py, test_tabs_together.py
  with NiceGUI's simulated browser)"""
  from slurp import sshform as SF
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  lab = app.cluster
  before = list(app.clusters)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder) # (the web link the browsers come through: made in slurp's terminal)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    url = f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}"
    page, status = await open_page(browser, await browser.context(), url)
    check("a browser opens the web UI, on the lab's tab (the terminal's)", status == 200 and await shown_tab(browser, page, "lab"), status)
    page2, status = await open_page(browser, await browser.context(), url)
    check("a second browser, its own page, on the lab's tab too", status == 200 and await shown_tab(browser, page2, "lab"), status)
    tab = lambda p, name: p.locator('header [role="tab"]').filter(has_text=name)
    plus = lambda p: p.get_by_test_id("tab-add")
    check("+ after the header's tabs, a ✕ in each tab but Transfers", await visible(browser, lambda: plus(page))
          and await browser.run(lambda: page.locator('header [role="tab"]').get_by_test_id("tab-close").count()) == len(app.clusters)
          and await browser.run(lambda: tab(page, "Transfers").get_by_test_id("tab-close").count()) == 0)

    # ---- + in one browser
    await browser.run(lambda: plus(page).click())
    form = lambda: page.get_by_role("dialog").filter(has_text=SF.NEW_TITLE).filter(visible=True)
    check("+: the form of a new tab", await visible(browser, form) and await visible(browser, lambda: form().get_by_label("Name", exact=True)))
    await browser.run(lambda: form().get_by_label("Name", exact=True).fill(NAME))
    await browser.run(lambda: form().get_by_role("button", name="Add", exact=True).click())
    ok = await until(pilot, lambda: len(app.clusters) == len(before) + 1, 15)
    extra = app.clusters[-1] if ok else None
    check("Add with nothing but the name: a local tab, added by the app; the form closes; slurp's terminal keeps showing its own", ok and await absent(browser, form)
          and extra.name == NAME and not extra.destination and app.cluster is lab,
          (len(app.clusters), app.cluster.name))
    if extra is None:
      return
    told = f"tab {NAME} added from a browser (through web link {link.id}): the machine slurp runs on" # (first: it is there for some seconds)
    check("…every view hears who added it: both browsers and the terminal", await shows(browser, page, told) and await shows(browser, page2, told)
          and any(told in str(m) for _, m in uis.notes(app)), uis.notes(app)[-3:])
    check("…the browser that added it shows it", await shown_tab(browser, page, NAME) and "local" in await row(browser, page, NAME, "local"))
    check("…the second browser has the tab in its header and keeps showing its own", await visible(browser, lambda: tab(page2, NAME)) and await shown_tab(browser, page2, "lab"))

    # ---- ✕: the question
    app.select_cluster(app.clusters.index(extra)) # (the terminal shows the new tab now; before it: the lab's)
    ok = await until(pilot, lambda: app.cluster is extra, 10)
    await browser.run(lambda: tab(page2, NAME).click())
    ok = ok and await shown_tab(browser, page2, NAME)
    await browser.run(lambda: tab(page, "lab").first.click())
    ok = ok and await shown_tab(browser, page, "lab")
    check("the terminal and the second browser show the new tab, the first browser the lab's", ok)
    question = lambda p: p.get_by_role("dialog").filter(has_text=f"Close the tab {NAME}?").filter(visible=True)
    await press_tab_close(browser, page, NAME)
    check("✕ of a tab the page does not show: its question, with who else shows the tab", await visible(browser, lambda: question(page))
          and await visible(browser, lambda: question(page).get_by_text("It closes in every view: in slurp's terminal and in every browser, with the shells and subtabs each has "
                                                                         "open in it (slurp's terminal shows it now and 1 other page of the web UI shows it).")))
    if not PHONE: # (there the ✕ is only in the chosen tab)
      check("…the click did not choose the tab it closes", await shown_tab(browser, page, "lab", 2000))
    await browser.run(lambda: page.mouse.click(5, 5))
    await asyncio.sleep(0.5)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_tabsbar-{BROWSER}.png")))
    check("…a click beside the question does not close it", await visible(browser, lambda: question(page), 2000) and extra in app.clusters)
    await browser.run(lambda: page.keyboard.press("Escape"))
    check("…Esc does; the tab stays", await absent(browser, lambda: question(page)) and extra in app.clusters)
    await press_tab_close(browser, page, NAME)
    await browser.run(lambda: question(page).get_by_role("button", name="No").click())
    check("No: the tab stays", await absent(browser, lambda: question(page)) and extra in app.clusters)

    # ---- Close tab, while the terminal and the other browser show the tab
    await press_tab_close(browser, page, NAME)
    await browser.run(lambda: question(page).get_by_role("button", name="Close tab").click())
    ok = await until(pilot, lambda: extra not in app.clusters, 15)
    check("Close tab: closed by the app; slurp's terminal goes back to the tab it showed before", ok and app.clusters == before and app.cluster is lab,
          ([c.name for c in app.clusters], app.cluster.name))
    check("…the tab is gone from both browsers; the one that showed it goes back to the tab it showed before, as the terminal", await absent(browser, lambda: tab(page, NAME))
          and await absent(browser, lambda: tab(page2, NAME)) and await shown_tab(browser, page2, "lab") and await shown_tab(browser, page, "lab", 2000))
    told = f"tab {NAME} closed from a browser (through web link {link.id})"
    check("…every view hears who closed it", await shows(browser, page, told) and await shows(browser, page2, told) and any(told in str(m) for _, m in uis.notes(app)),
          uis.notes(app)[-3:])
    check("…the lab's tab still works in the browser", "● SSH" in await row(browser, page, "lab", "● SSH"))
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_tabsbar")
    browser.stop()
    for cluster in [c for c in app.clusters if c not in before]:
      app.close_cluster(cluster)
    if lab in app.clusters and app.cluster is not lab:
      app.select_cluster(app.clusters.index(lab))
    await pilot.pause(0.3)
    for l in list(app.link_manager.links): # (the tests after this one count the links)
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
