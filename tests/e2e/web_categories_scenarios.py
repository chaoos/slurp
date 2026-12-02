"""The categories window of a tab in the web UI, in a real browser (Playwright) through the session holder, against
the lab: Categories from the ☰ menu (a subtab of the page's: the tree), New makes a category, two jobs of the job list
marked and put in it with its Categorize…, the category chosen in the tree (its numbers, its jobs from Slurm, a click
chooses a row: it is marked), Rename, Delete (the terminal's question); the categories file on the cluster each time.
Run in the logged-in app of a UI session (ui_scenarios.UISession), as web_connwindow_scenarios.py's; the file is put
back after."""
import asyncio
import json
import os

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, row, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"


def kept():
  """The lab's categories as the cluster's file has them ({} before there is one)"""
  try:
    return json.load(open(uis.CATEGORIES_FILE)).get("clusters", {}).get("lab", {})
  except (OSError, ValueError):
    return {}

def category_of(jid):
  return kept().get("jobs", {}).get(jid, {}).get("category")


async def t_web_categories(app, pilot):
  """M5 stage 2's categories window, as far as a browser's own part goes (the rest: tests/web/test_categories_page.py,
  test_categories_together.py with NiceGUI's simulated browser)"""
  from slurp import categoryview as CV
  from slurp.jobactions import CATEGORIZE_PLACEHOLDER
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None and app.cluster.categories is not None, 30)
  before = open(uis.CATEGORIES_FILE).read() if os.path.exists(uis.CATEGORIES_FILE) else None
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  cluster = app.cluster
  try:
    await to_job_list(app, pilot)
    first = await web_link(app, pilot, holder)
    check("a web link made in slurp's terminal (through the lab's relay)", first is not None and first.web_token, first and first.relay_error)
    if first is None:
      return
    base = f"http://127.0.0.1:{holder.holder.web[1]}"
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, f"{base}/?token={first.web_token}")
    check("the browser opens the web UI with its token, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    window = lambda: page.get_by_test_id("categories-window").filter(visible=True)
    dialog = lambda: page.locator(".q-dialog").filter(visible=True)
    async def has(locator_fn, words, timeout=15000):
      from playwright.async_api import expect
      async def look():
        try:
          await expect(locator_fn()).to_contain_text(words, timeout=timeout)
          return True
        except AssertionError:
          return False
      return await browser.run(look)

    # ---- Categories from the menu
    await browser.run(lambda: page.get_by_test_id("menu").click())
    await browser.run(lambda: page.get_by_test_id("menu-categories").click())
    check("☰ Menu → Categories: the window in a subtab of the page's, with its tree", await visible(browser, window)
          and await visible(browser, lambda: page.get_by_role("tab").filter(has_text="◆ Categories"))
          and await has(lambda: window().get_by_test_id("categories-tree"), "all categories")
          and await has(lambda: window().get_by_test_id("categories-tree"), "not categorized"))

    # ---- New
    await browser.run(lambda: window().get_by_role("button", name="New", exact=True).click())
    name = lambda: dialog().get_by_placeholder(CV.NAME_PLACEHOLDER)
    check("New: its dialog", await visible(browser, name) and await has(dialog, "New category"))
    await browser.run(lambda: name().fill("web / runs"))
    await browser.run(lambda: dialog().get_by_role("button", name="Make it").click())
    ok = await until(pilot, lambda: "web/runs" in kept().get("categories", []), 20)
    check("Make it: the category made on the cluster (its file), shown in the tree", ok and await absent(browser, dialog)
          and await has(lambda: window().get_by_test_id("categories-tree"), "runs"), kept().get("categories"))

    # ---- two jobs put in it from the job list
    await browser.run(lambda: page.get_by_role("tab").filter(has_text="Jobs").first.click())
    for job in ("run10", "run11"):
      await browser.run(lambda job=job: page.get_by_role("row").filter(has_text=job).filter(visible=True).first.get_by_role("checkbox").click())
    await browser.run(lambda: page.get_by_role("button", name="Categorize…").filter(visible=True).first.click())
    check("the job list's Categorize… of the two marked", await has(dialog, "Categorize 2 jobs"))
    await browser.run(lambda: dialog().get_by_placeholder(CATEGORIZE_PLACEHOLDER).fill("web/runs"))
    await browser.run(lambda: dialog().get_by_role("button", name="Put in the category").click())
    ok = await until(pilot, lambda: category_of("9010") == "web/runs" and category_of("9011") == "web/runs", 20)
    check("…put in the category on the cluster", ok, kept().get("jobs"))

    # ---- its numbers and jobs
    await browser.run(lambda: page.get_by_role("tab").filter(has_text="◆ Categories").click())
    await browser.run(lambda: window().get_by_test_id("categories-tree").get_by_text("runs").first.click())
    info = lambda: window().get_by_test_id("categories-info")
    jobs = lambda: window().get_by_test_id("categories-jobs")
    check("a click on it in the tree: its numbers", await has(info, "web/runs") and await has(info, "2 jobs put in it"),
          await browser.run(lambda: info().inner_text()))
    check("…its jobs, as Slurm reports them", await has(jobs, "run10") and await has(jobs, "run11")
          and await has(info, "Node hours"), await browser.run(lambda: jobs().inner_text()))
    await browser.run(lambda: jobs().get_by_role("row").filter(has_text="run11").locator("td").nth(2).click())
    check("a click on a row chooses it: marked, the note under the table says which",
          await visible(browser, lambda: jobs().get_by_role("row").filter(has_text="run11").locator("td.bg-blue-1").first)
          and await has(lambda: window().get_by_test_id("categories-note"), "job 9011"))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_categories-{BROWSER}.png")))

    # ---- Rename, Delete
    await browser.run(lambda: window().get_by_role("button", name="Rename", exact=True).click())
    check("Rename: its dialog with the path", await has(dialog, "Rename or move web/runs"))
    await browser.run(lambda: name().fill("web/done"))
    await browser.run(lambda: dialog().get_by_role("button", name="Rename").click())
    ok = await until(pilot, lambda: "web/done" in kept().get("categories", []) and "web/runs" not in kept().get("categories", []), 20)
    check("…renamed on the cluster, with its jobs; the window shows it", ok and category_of("9010") == "web/done"
          and await has(info, "web/done"), kept().get("categories"))
    await browser.run(lambda: window().get_by_role("button", name="Delete", exact=True).click())
    check("Delete: the terminal's question", await has(dialog, "Delete the category web/done?") and await has(dialog, "Its 2 jobs go to web."))
    await browser.run(lambda: dialog().get_by_role("button", name="Delete").click())
    ok = await until(pilot, lambda: "web/done" not in kept().get("categories", []), 20)
    check("…deleted on the cluster, its jobs in the one it was in; the window shows that one", ok and category_of("9010") == "web"
          and await has(info, "web\n2 jobs put in it"), kept())
    check("slurp's terminal has the change too (one store for every view)", cluster.categories is not None and cluster.categories.category_of("9010") == "web")
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_categories")
    browser.stop()
    for l in list(app.link_manager.links):
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
    if before is None: # (the cluster's file as it was, and the app's categories read from it again)
      if os.path.exists(uis.CATEGORIES_FILE):
        os.unlink(uis.CATEGORIES_FILE)
    else:
      open(uis.CATEGORIES_FILE, "w").write(before)
    from slurp.cluster import categories as cat
    data = json.loads(before).get("clusters", {}).get("lab") if before else None
    cluster.categories = cat.Store("lab", data) if data else cat.Store("lab")
    app.populate()
