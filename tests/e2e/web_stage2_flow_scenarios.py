"""M5 stage 2 in one course in the web UI, in a real browser (Playwright) through the session holder, against the lab:
☰ Menu → Categories → New makes a category → two jobs of the job list put in it with Categorize… → its numbers and its
jobs (from Slurm) in the window → Rules… → a rule made with its preview → Apply now puts three more in → ☰ Menu →
Options: a setting of slurp's work (the browser shells' minutes) changed and saved, the terminal's look (its theme)
shown as the terminal's, with no field → a second browser, open all along, was told who saved Options and sees the
category with its five jobs and the minutes saved. The categories' file on the cluster, the terminal's store and
slurp's config agree at each step; a screenshot of each main state goes to the lab's out directory; the file and the
config are put back after. Run in the logged-in app of a UI session (ui_scenarios.UISession), as
web_categories_scenarios.py's."""
import asyncio
import json
import os

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from slurp.config import config_path, load_config
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, row, shows, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"
NAME = "webflow"
RUNS = [str(9010 + i) for i in range(5)] # (the lab's run10 … run14)
KEYS = ("web_shell_minutes",) # (what the course writes of the config: put back after)


def kept():
  """The lab's categories as the cluster's file has them ({} before there is one)"""
  try:
    return json.load(open(uis.CATEGORIES_FILE)).get("clusters", {}).get("lab", {})
  except (OSError, ValueError):
    return {}

def category_of(jid):
  return kept().get("jobs", {}).get(jid, {}).get("category")


async def t_web_stage2_flow(app, pilot):
  """M5 stage 2's parts in one course, as a user of the web UI goes through them (each part's own: test_web_categories.py,
  test_web_category_rules.py, test_web_options.py; together with NiceGUI's simulated browser:
  tests/web/test_stage2_seams.py)"""
  from slurp import categoryview as CV
  from slurp.jobactions import CATEGORIZE_PLACEHOLDER
  from slurp.ui.screens.categories import change_categories
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None and app.cluster.categories is not None, 30)
  cluster = app.cluster
  before = open(uis.CATEGORIES_FILE).read() if os.path.exists(uis.CATEGORIES_FILE) else None
  config = dict(load_config())
  done = []
  change_categories(app, cluster, ["unassign", RUNS], lambda st, r: done.append(r)) # (from no category: whatever a scenario before did)
  await until(pilot, lambda: done, 10)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  shot = lambda p, state: browser.run(lambda: p.screenshot(path=os.path.join(uis.OUT, f"web_stage2_flow_{state}-{BROWSER}.png"),
                                                          animations="disabled")) # (a dialog as it is once open, not while it fades in)
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder) # (the web link the browsers come through: made in slurp's terminal)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    url = f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}"
    page, status = await open_page(browser, await browser.context(), url)
    page2, status2 = await open_page(browser, await browser.context(), url)
    check("two browsers open the web UI, each on the lab's tab", status == status2 == 200 and "● SSH" in await row(browser, page, "lab", "● SSH")
          and "● SSH" in await row(browser, page2, "lab", "● SSH"), (status, status2))
    window = lambda p=page: p.get_by_test_id("categories-window").filter(visible=True)
    dialog = lambda: page.locator(".q-dialog").filter(visible=True)
    tree = lambda p=page: window(p).get_by_test_id("categories-tree")
    info = lambda p=page: window(p).get_by_test_id("categories-info")
    jobs = lambda: window().get_by_test_id("categories-jobs")
    rules = lambda: page.get_by_test_id("rules").filter(visible=True)
    form = lambda: page.get_by_test_id("rule-form").filter(visible=True)
    options = lambda p=page: p.get_by_test_id("options-dialog").filter(visible=True)
    minutes = lambda p=page: options(p).locator('input[data-testid="options-web_shell_minutes"], [data-testid="options-web_shell_minutes"] input').first
    async def has(locator_fn, words, timeout=15000):
      from playwright.async_api import expect
      async def look():
        try:
          await expect(locator_fn()).to_contain_text(words, timeout=timeout)
          return True
        except AssertionError:
          return False
      return await browser.run(look)
    async def choose(p, action):
      await browser.run(lambda: p.get_by_test_id("menu").click())
      await browser.run(lambda: p.get_by_test_id(f"menu-{action}").click())

    # ---- ☰ Menu → Categories, New
    await choose(page, "categories")
    check("☰ Menu → Categories: the window in a subtab of the page's, with its tree", await visible(browser, window)
          and await has(tree, "all categories") and await has(tree, "not categorized"))
    await browser.run(lambda: window().get_by_role("button", name="New", exact=True).click())
    await browser.run(lambda: dialog().get_by_placeholder(CV.NAME_PLACEHOLDER).fill(NAME))
    await browser.run(lambda: dialog().get_by_role("button", name="Make it").click())
    ok = await until(pilot, lambda: NAME in kept().get("categories", []), 20)
    check("New → Make it: the category made in the cluster's file, in the tree", ok and await absent(browser, dialog) and await has(tree, NAME),
          kept().get("categories"))

    # ---- two jobs of the job list put in it with Categorize…
    await browser.run(lambda: page.get_by_role("tab").filter(has_text="Jobs").first.click())
    for name in ("run10", "run11"):
      await browser.run(lambda name=name: page.get_by_role("row").filter(has_text=name).filter(visible=True).first.get_by_role("checkbox").click())
    await browser.run(lambda: page.get_by_role("button", name="Categorize…").filter(visible=True).first.click())
    check("the job list's Categorize… of the two marked", await has(dialog, "Categorize 2 jobs"))
    await browser.run(lambda: dialog().get_by_placeholder(CATEGORIZE_PLACEHOLDER).fill(NAME))
    await browser.run(lambda: dialog().get_by_role("button", name="Put in the category").click())
    ok = await until(pilot, lambda: category_of("9010") == NAME and category_of("9011") == NAME, 20)
    check("…put in on the cluster", ok, kept().get("jobs"))

    # ---- its numbers and jobs in the window
    await browser.run(lambda: page.get_by_role("tab").filter(has_text="◆ Categories").click())
    await browser.run(lambda: tree().get_by_text(NAME).first.click())
    check("the category chosen: its numbers, its jobs as Slurm reports them", await has(info, NAME) and await has(info, "2 jobs put in it")
          and await has(info, "Node hours") and await has(jobs, "run10") and await has(jobs, "run11"),
          await browser.run(lambda: info().inner_text()))
    await shot(page, "category")

    # ---- Rules… → New… → Save → Apply now…
    await browser.run(lambda: window().get_by_role("button", name="Rules…").click())
    check("Rules…: the rules of the lab's tab", await visible(browser, rules) and await has(rules, "Rules of the categories"))
    await browser.run(lambda: rules().get_by_role("button", name="New…").click())
    check("New…: the form, into the category chosen in the window", await visible(browser, form)
          and await browser.run(lambda: form().get_by_label("go into the category").input_value()) == NAME)
    async def fill():
      await form().get_by_label("Job names that match").fill("run1[2-4]")
      await form().get_by_text("Jobs in no category: those of the job list now, and the new ones").click()
    await browser.run(fill)
    check("…its preview as typed: what it matches of the lab's job list", await has(lambda: form().get_by_test_id("rule-preview"),
          "matches 3 jobs of the job list: 3 in no category"), await browser.run(lambda: form().get_by_test_id("rule-preview").inner_text()))
    await shot(page, "rule")
    rules_before = len(kept().get("rules", []))
    await browser.run(lambda: form().get_by_role("button", name="Save").click())
    ok = await until(pilot, lambda: len(kept().get("rules", [])) == rules_before + 1, 15)
    rule = kept()["rules"][-1] if ok else {}
    check("Save: the rule in the cluster's file", ok and rule["pattern"] == "run1[2-4]" and rule["category"] == NAME and await absent(browser, form),
          kept().get("rules"))
    async def apply():
      await rules().get_by_role("row").filter(has_text="run1[2-4]").first.click()
      await rules().get_by_role("button", name="Apply now…").click()
    await browser.run(apply)
    applying = lambda: page.get_by_test_id("rule-apply").filter(visible=True)
    check("Apply now…: the terminal's dialog", await visible(browser, applying) and await has(applying, f"Apply run1[2-4] → {NAME} now"))
    await browser.run(lambda: applying().get_by_role("button", name=f"Put the 3 in no category in {NAME}").click())
    ok = await until(pilot, lambda: all(category_of(j) == NAME for j in RUNS), 15)
    check("…the lab's three matching jobs put in, in the file; said on the page", ok and await shows(browser, page, f"3 jobs put in {NAME}"),
          {j: category_of(j) for j in RUNS})
    check("…the terminal's store has them too", all(cluster.categories.category_of(j) == NAME for j in RUNS))
    await browser.run(lambda: rules().get_by_role("button", name="Close").click())
    check("Close: the window under it follows, with the five and the rule", await absent(browser, rules) and await has(info, "5 jobs put in it")
          and await has(info, "run1[2-4]: matches 3 of the job list") and await has(jobs, "run14"), await browser.run(lambda: info().inner_text()))
    await shot(page, "applied")

    # ---- ☰ Menu → Options
    await choose(page, "options")
    check("☰ Menu → Options: the dialog", await visible(browser, options))
    look = await browser.run(lambda: options().get_by_test_id("options-look-theme").inner_text())
    check("the terminal's look: its theme shown as the terminal's, no field for it", "(the terminal's: set in slurp's terminal)" in look
          and await browser.run(lambda: options().get_by_test_id("options-look-theme").locator("input").count()) == 0, look)
    saved = "13" if str(config.get("web_shell_minutes", 5)) != "13" else "14"
    await browser.run(lambda: minutes().fill(saved))
    await shot(page, "options")
    await browser.run(lambda: options().get_by_test_id("options-save").click())
    ok = await until(pilot, lambda: str(load_config().get("web_shell_minutes")) == saved, 10)
    check("Save: the browser shells' minutes written into slurp's config, the dialog closed", ok and await absent(browser, options)
          and await shows(browser, page, "options saved"), load_config().get("web_shell_minutes"))
    said = f"options saved from a browser (through web link {link.id}): Browser shells: kept after their page goes (minutes)"
    ok = await until(pilot, lambda: any(said in m for _, m in uis.notes(app)), 10)
    check("…said in slurp's terminal, with who did it", ok, uis.notes(app)[-3:])

    # ---- the second browser
    check("the second browser, open all along, was told who saved Options", await shows(browser, page2, said))
    await choose(page2, "categories")
    await browser.run(lambda: tree(page2).get_by_text(NAME).first.click())
    check("…its categories window has the category with its five jobs and the rule", await has(lambda: info(page2), "5 jobs put in it")
          and await has(lambda: info(page2), "run1[2-4]"), await browser.run(lambda: info(page2).inner_text()))
    await choose(page2, "options")
    check("…its Options show the minutes saved", await visible(browser, lambda: options(page2))
          and await browser.run(lambda: minutes(page2).input_value()) == saved)
    await shot(page2, "second")
    await browser.run(lambda: page2.keyboard.press("Escape"))
    check("Esc closes it", await absent(browser, lambda: options(page2)))
  finally:
    cfg = load_config()
    for k in KEYS:
      if k in config:
        cfg[k] = config[k]
      else:
        cfg.pop(k, None)
    with open(config_path(), "w") as f:
      f.write(json.dumps(cfg))
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_stage2_flow")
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
      with open(uis.CATEGORIES_FILE, "w") as f:
        f.write(before)
    from slurp.cluster import categories as cat
    data = json.loads(before).get("clusters", {}).get("lab") if before else None
    cluster.categories = cat.Store("lab", data) if data else cat.Store("lab")
    app.populate()
