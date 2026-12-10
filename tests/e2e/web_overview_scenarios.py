"""A tab's overview, Health and Quota in the web UI, in a real browser (Playwright) through the session holder, against
the lab: the overview subtab of the lab's tab (the lab's start_page is the job list) with what the cluster is (SSH,
Slurm 23.11.4, 20 nodes in 2 partitions), its health (degraded: the lab's down, drained and not responding nodes) and
Jobs with the counts of the lab's job list; Reload asks the lab's Slurm again (its record of the calls); Health with
the lab's sections (occupancy, partitions, the reservation maint1) and its border's level; Quota with the lab's lfs
quota (50% of the space, 60% of the files); Jobs' ✕ and the overview's Jobs. A screenshot of each main state goes to
the lab's out directory. Run in the logged-in app of a UI session (ui_scenarios.UISession), as the other
web_*_scenarios.py."""
import asyncio
import os

import ui_scenarios as uis
from ui_scenarios import check, slurm_calls, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import table_filled, open_page, row, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"


async def t_web_overview(app, pilot):
  """M5 stage 4's overview, Health and Quota, as far as a browser's own part goes (the rest: tests/web/
  test_overview_page.py, test_health_page.py, test_quota_page.py with NiceGUI's simulated browser)"""
  from slurp import overviewview as OV
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None and app.cluster.loaded, 30)
  lab = app.cluster
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  shot = lambda p, state: browser.run(lambda: p.screenshot(path=os.path.join(uis.OUT, f"web_overview_{state}-{BROWSER}.png"), animations="disabled"))
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    page, status = await open_page(browser, await browser.context(), f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}")
    check("the browser opens the web UI, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    card = lambda: page.get_by_test_id("overview").filter(visible=True)
    dialog = lambda: page.locator(".q-dialog").filter(visible=True)
    async def has(locator_fn, words, timeout=30000):
      from playwright.async_api import expect
      async def look():
        try:
          await expect(locator_fn()).to_contain_text(words, timeout=timeout)
          return True
        except AssertionError:
          return False
      return await browser.run(look)
    text = lambda locator_fn: browser.run(lambda: locator_fn().inner_text())

    # ---- the overview subtab
    check("the lab's start_page: the job list first, the overview beside it", await visible(browser, lambda: page.get_by_test_id("subtab-jobs"))
          and await visible(browser, lambda: page.get_by_test_id("subtab-overview")))
    await browser.run(lambda: page.get_by_test_id("subtab-overview").click())
    check("the overview: the lab's tab, SSH", await visible(browser, card) and await has(lambda: card().get_by_test_id("overview-name"), "lab")
          and await has(lambda: card().get_by_test_id("overview-about"), "SSH lab"))
    check("…its health once the lab's Slurm answered: degraded (a down, a drained and a not responding node)",
          await has(lambda: card().get_by_test_id("overview-health"), "● degraded: 3 of 20 nodes not usable"),
          await text(lambda: card().get_by_test_id("overview-health")))
    check("…what it is: Slurm, nodes in partitions", await has(lambda: card().get_by_test_id("overview-about"), "Slurm 23.11.4 · 20 nodes in 2 partitions (normal, debug)"),
          await text(lambda: card().get_by_test_id("overview-about")))
    jobs = f"{OV.jobs_text(lab)}"
    check("…Jobs with the counts of the lab's job list (the app's), Quota, Health, Disconnect, SSH settings…", "running" in jobs
          and await has(lambda: card().get_by_test_id("overview-jobs"), jobs) and await visible(browser, lambda: card().get_by_test_id("overview-quota"))
          and await visible(browser, lambda: card().get_by_test_id("overview-info")) and await visible(browser, lambda: card().get_by_test_id("overview-disconnect"))
          and await visible(browser, lambda: card().get_by_test_id("overview-config")), (jobs, await text(lambda: card().get_by_test_id("overview-jobs"))))
    await shot(page, "overview")
    open(os.path.join(uis.LAB, "slurm_calls"), "w").close()
    await browser.run(lambda: card().get_by_test_id("overview-reload").click())
    ok = await until(pilot, lambda: any(c.startswith("sinfo") for c in slurm_calls()), 30)
    check("Reload: the lab's Slurm asked again (its record of the calls)", ok, slurm_calls())
    await until(pilot, lambda: not OV.data(lab).get("loading"), 30)

    # ---- Health
    await browser.run(lambda: card().get_by_test_id("overview-info").click())
    window = lambda: page.get_by_test_id("health-window").filter(visible=True)
    check("Health: its dialog, the lab's sections", await visible(browser, window) and await has(window, "Health of lab · ● degraded")
          and await has(window, "Occupancy") and await has(window, "20 in total") and await has(window, "Partitions")
          and await has(window, "normal*") and await has(window, "maint1"), await text(window))
    check("…its border: degraded (the terminal's $warning)", await browser.run(lambda: window().get_attribute("data-level")) == "warn")
    await shot(page, "health")
    await browser.run(lambda: window().get_by_role("button", name="Close").click())
    check("…Close", await absent(browser, dialog))

    # ---- Quota
    await browser.run(lambda: card().get_by_test_id("overview-quota").click())
    window = lambda: page.get_by_test_id("quota-window").filter(visible=True)
    check("Quota: its dialog, the lab's lfs quota: 50% of the space, 60% of the files", await visible(browser, window)
          and await has(window, "50.0 GiB") and await has(window, "100.0 GiB (soft 80.0 GiB)") and await has(window, "50%")
          and await has(window, "60%") and await has(window, "1,000,000"), await text(window))
    await shot(page, "quota")
    await browser.run(lambda: window().get_by_role("button", name="Close").click())
    check("…Close", await absent(browser, dialog))

    # ---- Jobs' ✕, the overview's Jobs
    await browser.run(lambda: page.get_by_test_id("subtab-jobs").click())
    await browser.run(lambda: page.get_by_test_id("close-jobs").click())
    check("Jobs' ✕: the subtab goes, the overview is shown", await absent(browser, lambda: page.get_by_test_id("subtab-jobs").filter(visible=True))
          and await visible(browser, card))
    await browser.run(lambda: card().get_by_test_id("overview-jobs").click())
    check("…the overview's Jobs opens it again", await visible(browser, lambda: page.get_by_test_id("subtab-jobs"))
          and await visible(browser, lambda: page.get_by_role("row").filter(has_text="run10").first))
    got = await table_filled(browser, page)
    check("…its rows fill the table to its bottom (not a dozen and a scrollbar for all of them)", got["filled"], got)
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_overview")
    browser.stop()
    for l in list(app.link_manager.links):
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
