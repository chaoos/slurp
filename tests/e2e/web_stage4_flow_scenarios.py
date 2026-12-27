"""M5's stage 4 in one go in the web UI, in a real browser (Playwright) through the session holder, against the lab: a
tab starts on its overview (start_page: the overview) with the lab's health; Health; Quota with the lab's lfs quota;
Jobs closed and opened again from the overview; ☰ Menu → Guides, a rule's link to the catalogue, its search; About with
the host name of the machine slurp runs on; the files: an HDF5 file of the lab, its dataset paged; ☰ Menu → Old files in
scratch, a second browser joins the same search and shows the same rows; the ? of a view with the web's text. A
screenshot of each main state goes to the lab's out directory. Run in the logged-in app of a UI session
(ui_scenarios.UISession), as the parts' web_*_scenarios.py."""
import asyncio
import os
import shutil
import socket
import time

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import PHONE, BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import header_action, open_page, row, shows, tab_action, to_job_list
from web_shells_scenarios import web_link
from web_stage4_lab import h5_file, old_files

BROWSER = "chromium"


async def t_web_stage4_flow(app, pilot):
  """Stage 4's views one after the other, as a user of the web UI goes through them (each in detail: the parts'
  scenarios, tests/web/test_stage4_seams.py)"""
  from slurp import helptexts_web
  from slurp.config import update_config
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None and app.cluster.loaded, 30)
  lab = app.cluster
  old_files()
  where = os.path.join(uis.LAB, "jobs", f"webflow{int(time.time())}")
  h5_file(os.path.join(where, "data.h5"))
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  shot = lambda p, state: browser.run(lambda: p.screenshot(path=os.path.join(uis.OUT, f"web_stage4_flow_{state}-{BROWSER}.png"), animations="disabled"))
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    update_config(start_page=None) # (Options' At the start a tab shows: the overview; the lab's scenarios start on Jobs)
    url = f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}"
    page, status = await open_page(browser, await browser.context(), url)
    check("the browser opens the web UI, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    async def choose(p, action):
      await browser.run(lambda: p.get_by_test_id("menu").click())
      await browser.run(lambda: p.get_by_test_id(f"menu-{action}").click())
    async def has(locator_fn, words, timeout=30000):
      from playwright.async_api import expect
      async def look():
        try:
          await expect(locator_fn()).to_contain_text(words, timeout=timeout)
          return True
        except AssertionError:
          return False
      return await browser.run(look)
    dialog = lambda: page.get_by_role("dialog").filter(visible=True)
    card = lambda: page.get_by_test_id("overview").filter(visible=True)

    # ---- the overview first, Health, Quota
    check("start_page the overview: the tab starts on it, Jobs not open", await visible(browser, card)
          and await absent(browser, lambda: page.get_by_test_id("subtab-jobs").filter(visible=True)))
    check("…the lab's health (degraded) and what it is", await has(lambda: card().get_by_test_id("overview-health"), "● degraded")
          and await has(lambda: card().get_by_test_id("overview-about"), "Slurm 23.11.4"))
    await shot(page, "overview")
    await browser.run(lambda: card().get_by_test_id("overview-info").click())
    window = lambda: page.get_by_test_id("health-window").filter(visible=True)
    check("Health: the lab's sections", await visible(browser, window) and await has(window, "Health of lab · ● degraded") and await has(window, "maint1"))
    await shot(page, "health")
    await browser.run(lambda: window().get_by_role("button", name="Close").click())
    check("…Close", await absent(browser, window))
    await browser.run(lambda: card().get_by_test_id("overview-quota").click())
    window = lambda: page.get_by_test_id("quota-window").filter(visible=True)
    check("Quota: the lab's lfs quota", await visible(browser, window) and await has(window, "50%") and await has(window, "60%"))
    await shot(page, "quota")
    await browser.run(lambda: window().get_by_role("button", name="Close").click())
    check("…Close", await absent(browser, window))

    # ---- Jobs opened, closed, opened again
    await browser.run(lambda: card().get_by_test_id("overview-jobs").click())
    await visible(browser, lambda: page.get_by_test_id("subtab-jobs"))
    await shot(page, "jobs")
    check("the overview's Jobs: the job list", await visible(browser, lambda: page.get_by_test_id("subtab-jobs"))
          and await visible(browser, lambda: page.get_by_role("row").filter(has_text="COMPLETED (0:0)").first))
    await browser.run(lambda: page.get_by_test_id("close-jobs").click())
    check("Jobs' ✕: back on the overview", await absent(browser, lambda: page.get_by_test_id("subtab-jobs").filter(visible=True)) and await visible(browser, card))
    await choose(page, "job_list")
    check("☰ Menu → Job list: Jobs again", await visible(browser, lambda: page.get_by_role("row").filter(has_text="COMPLETED (0:0)").first))

    # ---- the guides, a rule's link, the catalogue's search
    await choose(page, "guides")
    if PHONE: # (its contents come first there)
      await browser.run(lambda: page.get_by_text("NUMA placement", exact=True).filter(visible=True).first.click())
    check("☰ Menu → Guides: the lab's guides", await visible(browser, lambda: page.get_by_role("tab", name="Guides"))
          and await shows(browser, page, "How to use lab well"))
    await shot(page, "guides")
    await browser.run(lambda: page.locator('a[href="#rule:B01"]').filter(visible=True).first.click())
    check("a rule's link: the catalogue at that rule", await visible(browser, lambda: page.get_by_role("tab", name="Rule catalogue"))
          and await shows(browser, page, "Rule catalogue › B01"))
    search = lambda: page.locator('[data-testid="rules-search"] input, input[data-testid="rules-search"]').filter(visible=True).first
    await browser.run(lambda: search().fill("R07"))
    check("…its search: a single match", await shows(browser, page, "1 of ") and await visible(browser, lambda: page.locator("h3").filter(has_text="R07").first))
    await shot(page, "catalogue")

    # ---- About
    await header_action(browser, page, "about")
    check("? slurp: About, with the host name of the machine slurp runs on", await visible(browser, lambda: page.get_by_test_id("about-dialog"))
          and await shows(browser, page, socket.getfqdn()))
    await shot(page, "about")
    await browser.run(lambda: dialog().get_by_role("button", name="Close").click())
    check("…Close", await absent(browser, lambda: page.get_by_test_id("about-dialog").filter(visible=True)))

    # ---- the files: an HDF5 file, paged
    await browser.run(lambda: page.get_by_role("tab", name="Jobs").first.click())
    await tab_action(browser, page, "directory")
    await browser.run(lambda: dialog().get_by_placeholder("or a path", exact=False).fill(where))
    await browser.run(lambda: dialog().get_by_role("button", name="Open", exact=True).click())
    entry = lambda name: page.get_by_role("row").filter(has_text=name).filter(visible=True)
    await browser.run(lambda: entry("data.h5").first.click())
    tree = lambda: page.locator(".q-tree").filter(visible=True)
    node = lambda text: tree().locator(".q-tree__node-header").filter(has_text=text).first
    check("the files: the lab's HDF5 file in its view", await visible(browser, lambda: page.get_by_role("tab", name="data.h5"))
          and await visible(browser, lambda: node("results/")))
    await browser.run(lambda: node("results/").locator(".q-tree__arrow").click())
    await browser.run(lambda: node("big  300×60 int64").click())
    check("…its dataset: the first page", await shows(browser, page, "rows 0–199 (200 of 300"))
    await browser.run(lambda: page.get_by_role("button", name="Rows ↓").filter(visible=True).click())
    check("…Rows ↓: rows 200–299", await shows(browser, page, "rows 200–299 (100 of 300"))
    await shot(page, "hdf5")

    # ---- Old files in scratch, in two browsers
    view = lambda p: p.get_by_test_id("scratch-view").filter(visible=True)
    status_of = lambda p: view(p).get_by_test_id("scratch-status")
    await choose(page, "scratch")
    check("☰ Menu → Old files in scratch: the lab's $SCRATCH searched", await visible(browser, lambda: view(page)) and await has(lambda: status_of(page), "4 files"))
    page2, status2 = await open_page(browser, await browser.context(), url)
    check("a second browser opens the web UI", status2 == 200 and "● SSH" in await row(browser, page2, "lab", "● SSH"), status2)
    search_ = app.scratch_searches[lab.uid]
    await choose(page2, "scratch")
    check("…its Old files in scratch: the same rows at once", await has(lambda: status_of(page2), "4 files")
          and await has(lambda: view(page2).get_by_test_id("scratch-files"), "old1.dat"))
    rows = lambda p: browser.run(lambda: view(p).get_by_test_id("scratch-files").locator("tbody tr td:last-child").all_inner_texts())
    check("…the same files in the same order; it joined the one search (no new find)", await rows(page) == await rows(page2)
          and app.scratch_searches[lab.uid] is search_ and len(search_.viewers) == 2, (await rows(page2), len(search_.viewers)))
    await shot(page2, "scratch")

    # ---- the ? of a view
    await browser.run(lambda: view(page).get_by_test_id("help-ScratchScreen").click())
    title = helptexts_web.WEB_HELP["ScratchScreen"][0]
    check("the ? of Old files in scratch: its help in the web's words", await visible(browser, lambda: page.get_by_test_id("help-dialog-ScratchScreen"))
          and await has(lambda: page.get_by_test_id("help-dialog-ScratchScreen"), title) and await has(lambda: page.get_by_test_id("help-dialog-ScratchScreen"), "Select all"))
    await shot(page, "help")
    await browser.run(lambda: dialog().get_by_role("button", name="Close").click())
    check("…Close", await absent(browser, lambda: page.get_by_test_id("help-dialog-ScratchScreen").filter(visible=True)))
  finally:
    update_config(start_page="jobs")
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_stage4_flow")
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
    shutil.rmtree(where, ignore_errors=True)
    old_files()
