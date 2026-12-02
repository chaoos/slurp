"""The rules of the categories in the web UI, in a real browser (Playwright) through the session holder, against the
lab: ☰ Menu → Categories → Rules… of the lab's tab; a rule made in the page (its preview as it is typed: what it
matches of the lab's job list), kept in the categories' file on the cluster; Apply now puts the lab's matching jobs in
its category (the file again); the terminal's store follows. The file is put back as it was. Run in the logged-in app
of a UI session (ui_scenarios.UISession), as web_connwindow_scenarios.py's."""
import asyncio
import inspect
import json
import os

import ui_scenarios as uis
from ui_scenarios import check, reload, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, row, shows, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"
RUNS = [str(9010 + i) for i in range(5)] # (the lab's run10 … run14)


def stand_in_for_the_window():
  """While the categories window is the foundation's stub (M5 stage 2, part A: built beside this part), the menu's
  Categories opens the rules of the tab at once, as its Rules… does -> the function that puts it back (None: the
  window is there, its Rules… is clicked)"""
  from slurp.web import categories
  if "not_there" not in inspect.getsource(categories.open_categories):
    return None
  real = categories.open_categories
  def open_categories(panel, path=""):
    from nicegui import background_tasks
    from slurp.web.category_rules import open_rules
    background_tasks.create(open_rules(panel.view, panel.uid, path), name="the rules", context=panel.view.client)
  categories.open_categories = open_categories
  def back():
    categories.open_categories = real
  return back

def file_of_lab():
  """The lab's categories as the file on the cluster has them"""
  data = json.load(open(uis.CATEGORIES_FILE)) if os.path.exists(uis.CATEGORIES_FILE) else {}
  return data.get("clusters", {}).get("lab", {})


async def t_web_category_rules(app, pilot):
  """M5 stage 2's rules, as far as a browser's own part goes (the rest: tests/web/test_category_rules_page.py with
  NiceGUI's simulated browser)"""
  from slurp.ui.screens.categories import change_categories
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  kept = open(uis.CATEGORIES_FILE).read() if os.path.exists(uis.CATEGORIES_FILE) else None
  cluster = app.cluster
  async def change(op):
    done = []
    change_categories(app, cluster, op, lambda st, r: done.append(r))
    await until(pilot, lambda: done, 10)
  await change(["unassign", RUNS]) # (from no category: whatever a scenario before did)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  back = stand_in_for_the_window()
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    base = f"http://127.0.0.1:{holder.holder.web[1]}"
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, f"{base}/?token={link.web_token}")
    check("the browser opens the web UI with its token, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    rules = lambda: page.get_by_test_id("rules").filter(visible=True)
    form = lambda: page.get_by_test_id("rule-form").filter(visible=True)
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

    # ---- the list: ☰ Menu → Categories → Rules…
    async def to_rules():
      await page.get_by_test_id("menu").click()
      await page.get_by_test_id("menu-categories").click()
      if back is None: # (the categories window: its Rules…)
        await page.get_by_role("button", name="Rules…").filter(visible=True).first.click()
    await browser.run(to_rules)
    check("☰ Menu → Categories → Rules…: the rules of the lab's tab", await visible(browser, rules)
          and await has(rules, "Rules of the categories") and await has(rules, "when the job list loads"), await text(rules) if await visible(browser, rules, 2000) else "")
    before = file_of_lab().get("rules", [])

    # ---- New…: the form, its preview as it is typed
    await browser.run(lambda: rules().get_by_role("button", name="New…").click())
    check("New…: the form", await visible(browser, form))
    field = lambda label: form().get_by_label(label)
    await browser.run(lambda: field("Job names that match").fill("run1[0-4"))
    check("a pattern that is no regular expression: said in its preview", await has(lambda: form().get_by_test_id("rule-preview"), "not a regular expression"))
    async def fill():
      await field("Job names that match").fill("run1[0-4]")
      await field("go into the category").fill("webauto/runs")
      await form().get_by_text("Jobs in no category: those of the job list now, and the new ones").click()
    await browser.run(fill)
    ok = await has(lambda: form().get_by_test_id("rule-preview"), "matches 5 jobs of the job list: 5 in no category")
    check("…as typed: what it matches of the lab's job list, examples, what it takes", ok
          and await has(lambda: form().get_by_test_id("rule-preview"), "e.g. run10, run11")
          and await has(lambda: form().get_by_test_id("rule-preview"), "it takes the 5 in no category, when the job list loads next"),
          await text(lambda: form().get_by_test_id("rule-preview")))
    await browser.run(lambda: form().get_by_role("button", name="Save").click())
    ok = await until(pilot, lambda: len(file_of_lab().get("rules", [])) == len(before) + 1, 15)
    rule = file_of_lab()["rules"][-1] if ok else {}
    check("Save: the rule in the categories' file on the cluster, the form closed", ok and rule["pattern"] == "run1[0-4]" and rule["category"] == "webauto/runs"
          and rule["scope"] == "uncategorized" and rule["on"] and await absent(browser, form), file_of_lab().get("rules"))
    check("…the terminal's store has it too", ok and cluster.categories.rule(rule["id"]) is not None)
    check("…the list shows it, with what it matches now", await has(rules, "run1[0-4]") and await has(rules, "webauto/runs")
          and await has(rules, "5 (5 not in it)"), await text(rules))

    # ---- Apply now…: the jobs of the job list in no category
    async def choose_it():
      await rules().get_by_role("row").filter(has_text="run1[0-4]").first.click()
      await rules().get_by_role("button", name="Apply now…").click()
    await browser.run(choose_it)
    apply = lambda: page.get_by_test_id("rule-apply").filter(visible=True)
    check("Apply now…: the terminal's dialog", await visible(browser, apply) and await has(apply, "Apply run1[0-4] → webauto/runs now")
          and await has(apply, "matches 5 jobs of the job list: 5 in no category"), await text(apply) if await visible(browser, apply, 2000) else "")
    await browser.run(lambda: apply().get_by_role("button", name="Put the 5 in no category in webauto/runs").click())
    ok = await until(pilot, lambda: all(file_of_lab().get("jobs", {}).get(j, {}).get("category") == "webauto/runs" for j in RUNS), 15)
    check("…the lab's 5 matching jobs put in, in the file on the cluster", ok, {j: file_of_lab().get("jobs", {}).get(j) for j in RUNS})
    check("…said on the page, with how many", await shows(browser, page, "5 jobs put in webauto/runs"))
    check("…the terminal's store and the list follow", all(cluster.categories.category_of(j) == "webauto/runs" for j in RUNS)
          and await has(rules, "matches 5 jobs of the job list: 5 in webauto/runs already"), await text(rules))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_category_rules-{BROWSER}.png")))
    await browser.run(lambda: rules().get_by_role("button", name="Close").click())
    check("Close closes the list", await absent(browser, rules))
  finally:
    if back is not None:
      back()
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_category_rules")
    browser.stop()
    for l in list(app.link_manager.links):
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
    if kept is None: # (the categories' file as it was: the terminal's scenarios share the lab)
      if os.path.exists(uis.CATEGORIES_FILE):
        os.unlink(uis.CATEGORIES_FILE)
    else:
      with open(uis.CATEGORIES_FILE, "w") as f:
        f.write(kept)
    await reload(app, pilot)
