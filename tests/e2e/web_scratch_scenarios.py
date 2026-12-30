"""Quota and Old files in scratch in the web UI, in a real browser (Playwright) through the session holder, against
the lab: ☰ Menu → Quota: the lab's quotas (50 % of the space, 60 % of the files, a bar each); ☰ Menu → Old files in
scratch in two browsers: ONE search of the lab's $SCRATCH (the second joins the first's result: no new find on the
lab), the files oldest first with their levels; Search with a find that runs until it is stopped, Abort in one browser:
the find is killed on the lab, the other browser says who aborted it; the real find again, a file marked by a click,
Touch selected with the terminal's question: only that file's access time changes on the lab, both browsers are told
who did it, slurp's log has who. The lab's files and processes are checked, not only the pages; a screenshot of each
main state goes to the lab's out directory. Run in the logged-in app of a UI session (ui_scenarios.UISession), as
web_newjob_scenarios.py's; the lab's scratch files are put back after."""
import asyncio
import os
import time

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, row, shows, to_job_list
from web_shells_scenarios import web_link
from web_stage4_lab import alive, old_files, slow_find

BROWSER = "chromium"
DAY = 86400


def log_text():
  try:
    return open(os.path.join(uis.OUT, "slurp.log")).read()
  except OSError:
    return ""


async def t_web_scratch(app, pilot):
  """Quota and the scratch search as users of the web UI go through them (simulated: tests/web/test_quota_page.py,
  test_scratch_page.py, test_scratch_together.py)"""
  from slurp import storageview as SV
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  lab = app.cluster
  d = old_files()
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  shot = lambda p, state: browser.run(lambda: p.screenshot(path=os.path.join(uis.OUT, f"web_scratch_{state}-{BROWSER}.png"), animations="disabled"))
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    url = f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}"
    page, status = await open_page(browser, await browser.context(), url)
    page2, status2 = await open_page(browser, await browser.context(), url)
    check("two browsers open the web UI, on the lab's tab", status == status2 == 200 and "● SSH" in await row(browser, page, "lab", "● SSH")
          and "● SSH" in await row(browser, page2, "lab", "● SSH"), (status, status2))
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

    # ---- ☰ Menu → Quota
    quota = lambda: page.get_by_test_id("quota-window").filter(visible=True)
    await choose(page, "quota")
    check("☰ Menu → Quota: its dialog, the lab's quotas asked", await visible(browser, quota) and await has(quota, "as of"))
    check("…50 % of the space, 60 % of the files, a bar each", await has(quota, "100.0 GiB (soft 80.0 GiB)") and await has(quota, "50%")
          and await has(quota, "60%") and await browser.run(lambda: quota().get_by_test_id("quota-bar").count()) >= 2)
    await shot(page, "quota")
    await browser.run(lambda: quota().get_by_role("button", name="Close").click())
    check("…Close", await absent(browser, quota))

    # ---- ☰ Menu → Old files in scratch, in two browsers
    view = lambda p: p.get_by_test_id("scratch-view").filter(visible=True)
    status_of = lambda p: view(p).get_by_test_id("scratch-status")
    await choose(page, "scratch")
    check("☰ Menu → Old files in scratch: a subtab of the page's", await visible(browser, lambda: view(page))
          and await visible(browser, lambda: page.get_by_role("tab").filter(has_text="old files in scratch")))
    check("…$SCRATCH of the lab searched: its files, the oldest first, 2 older than 30 days", await has(lambda: status_of(page), "4 files")
          and await has(lambda: status_of(page), "2 not used for more than 30 days"))
    files = lambda: view(page).get_by_test_id("scratch-files")
    await visible(browser, lambda: files().get_by_text("new.dat")) # (its rows are drawn a moment after the line that counts them)
    paths = await browser.run(lambda: files().locator("tbody tr td:last-child").all_inner_texts())
    check("…in the table", [os.path.basename(p) for p in paths if p] == ["old1.dat", "old2.dat", "near.dat", "new.dat"], paths)
    directory = await browser.run(lambda: view(page).locator('input[data-testid="scratch-dir"], [data-testid="scratch-dir"] input').first.input_value())
    check("…its directory in the field", directory == d, directory)
    search = app.scratch_searches[lab.uid]
    result = search.result
    await shot(page, "result")
    await choose(page2, "scratch")
    check("the second browser: the same result at once", await has(lambda: status_of(page2), "4 files")
          and await has(lambda: view(page2).get_by_test_id("scratch-files"), "old1.dat"))
    check("…it joined the search: no new find on the lab", app.scratch_searches[lab.uid] is search and search.result is result
          and search.worker is None and len(search.viewers) == 2, len(search.viewers))

    # ---- Abort of a find that runs until it is stopped
    with slow_find() as pids:
      await browser.run(lambda: view(page).get_by_test_id("scratch-search").click())
      ok = await until(pilot, lambda: os.path.exists(pids), 20)
      pid = int(open(pids).read().split()[0]) if ok else 0
      check("Search: the find runs on the lab, both browsers say so", ok and alive(pid) and await has(lambda: status_of(page2), "searching the files")
            and await has(lambda: view(page2).get_by_test_id("scratch-search"), "Abort"))
      await browser.run(lambda: view(page).get_by_test_id("scratch-search").click())
      check("Abort in the first: the find is killed on the lab", await until(pilot, lambda: not alive(pid), 20), pid)
      check("…the other browser says who aborted it", await has(lambda: status_of(page2), "search aborted from a browser (through web link"))
      check("…the first its own words", await has(lambda: status_of(page), SV.ABORTED)
            and "from a browser" not in await browser.run(lambda: status_of(page).inner_text()))
      check("…logged with who", "aborted from a browser (through web link" in log_text())
      await shot(page2, "aborted")

    # ---- the real find again; Touch selected
    await browser.run(lambda: view(page2).get_by_test_id("scratch-search").click())
    check("Search again from the other browser: the result in both", await has(lambda: status_of(page), "4 files")
          and await has(lambda: status_of(page2), "4 files"))
    await until(pilot, lambda: app.scratch_searches[lab.uid].worker is None, 20)
    now = time.time()
    await browser.run(lambda: view(page).get_by_test_id("scratch-files").get_by_text("old1.dat").click())
    check("a click marks the row (a check icon in its first cell)", await visible(browser, lambda: view(page).get_by_test_id("scratch-files")
          .locator("tbody tr").filter(has_text="old1.dat").locator("td").first.locator(".q-icon")))
    await browser.run(lambda: view(page).get_by_test_id("touch-selected").click())
    question = lambda: page.get_by_role("dialog").filter(has_text="Touch files?").filter(visible=True)
    check("Touch selected: the terminal's question, with the site's policy", await visible(browser, question) and await has(question, "usage policy"))
    await shot(page, "touch")
    await browser.run(lambda: question().get_by_role("button", name="Touch", exact=True).click())
    old1, old2 = os.path.join(d, "old1.dat"), os.path.join(d, "old2.dat")
    ok = await until(pilot, lambda: os.stat(old1).st_atime > now - 60, 20)
    check("…only that file's access time is now on the lab, its modification time stays", ok and os.stat(old1).st_mtime < now - 80 * DAY
          and os.stat(old2).st_atime < now - 40 * DAY)
    check("…both browsers are told who did it", await shows(browser, page2, "touched 1 file from a browser (through web link")
          and await shows(browser, page, "touched 1 file from a browser (through web link"))
    check("…slurp's log has who", any("touched 1 file" in line and "through web link" in line for line in log_text().splitlines()))
    check("…the search runs again: the touched file is no longer the oldest", await until(pilot, lambda: app.scratch_searches[lab.uid].result is not None
          and app.scratch_searches[lab.uid].result["files"][0]["path"] != old1, 30))
    await shot(page, "touched")
    for p in (page, page2):
      await browser.run(lambda p=p: p.get_by_role("tab").filter(has_text="old files in scratch").locator("button").click())
    check("both subtabs closed: the search is gone", await until(pilot, lambda: lab.uid not in (app.scratch_searches or {}), 10)
          and await absent(browser, lambda: view(page)))
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_scratch")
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
    old_files()
