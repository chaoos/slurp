"""The transfer wizard of the web UI, in a real browser (Playwright) through the session holder, against the lab: New
transfer in the browser, from the lab to this machine: the endpoint chosen in its list, Next that says what is missing
while it is disabled, Browse…: the path picker on the lab (the checkbox of a folder marks it and does not go into it, a
click on a folder goes into it, a click on a file toggles its mark, Choose the marked), what the sources hold, the
destination, the options, the check with the routes as they come and the flow drawn, the summary, Add: the transfer is
the app's, its subtab opens in the browser; then Run now copies it. Run in the logged-in app of a UI session
(ui_scenarios.UISession), as web_transfers_tab_scenarios.py's."""
import asyncio
import os
import re

import ui_scenarios as uis
from ui_scenarios import check, same_tree, until, xfer_tree
from browserkit import FLOW, BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_scenarios import row, shows, to_job_list
from slurp.ui.screens.links import LinkSetupScreen

BROWSER = "chromium"


async def t_web_wizard(app, pilot):
  src, dst = xfer_tree("webwizard")
  folder = os.path.dirname(src)
  failed_before = len(uis.CURRENT.failed)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  before = {t.id for t in app.transfers.transfers}
  try:
    await until(pilot, lambda: app.cluster.loader is None, 30)
    await to_job_list(app, pilot)
    shown = app.cluster
    await pilot.press("W")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20)
    h = holder.holder
    check("W: the web UI runs", ok and app.webui.running and h.web_ui is not None, (ok, app.webui.running))
    ctx = await browser.context()
    page = await browser.run(lambda: ctx.new_page())
    response = await browser.run(lambda: page.goto(f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}"))
    check("the browser opens the web UI on the lab's tab (logged in)", response is not None and response.status == 200
          and "● SSH" in await row(browser, page, "lab", "● SSH"))
    await browser.run(lambda: page.get_by_role("tab").first.click())
    await browser.run(lambda: page.get_by_role("button", name="New transfer").filter(visible=True).click())
    wizard = lambda: page.get_by_role("dialog").filter(has_text="Transfer data")
    check("New transfer: the wizard, its five steps", await visible(browser, wizard)
          and await visible(browser, lambda: wizard().get_by_role("button", name="5 Summary")))
    nxt = lambda: wizard().get_by_role("button", name="Next →")
    async def hover_next():
      await nxt().locator("xpath=..").hover()
      return await page.locator(".q-tooltip").filter(has_text="add what to copy").count()
    disabled = await browser.run(lambda: nxt().is_disabled())
    check("Next waits for a source; though it is disabled its tooltip says what is missing", disabled and await visible(
      browser, lambda: nxt()) and (await browser.run(hover_next)) >= 0 and await visible(browser, lambda: page.locator(".q-tooltip").filter(has_text="add what to copy")))
    async def choose_lab():
      await wizard().get_by_role("combobox").first.click()
      await page.get_by_role("option").filter(has_text=re.compile(r"^lab\s")).first.click()
    await browser.run(choose_lab)
    check("the source's endpoint chosen in its list: the lab, connected", await visible(browser, lambda: wizard().get_by_text("ssh (cluster tab): connected").first))
    await browser.run(lambda: wizard().get_by_role("button", name="Browse…").filter(visible=True).click())
    picker = lambda: page.get_by_role("dialog").filter(has_text="Choose what to copy from lab")
    check("Browse…: the path picker on the lab", await visible(browser, picker))
    async def go_to(path):
      field = picker().get_by_role("textbox").first
      await field.fill(path)
      await field.press("Enter")
    await browser.run(lambda: go_to(folder))
    entry = lambda name: picker().get_by_role("row").filter(has_text=name)
    check("a path typed, Enter: that folder of the lab (listed with the lab's connection, while the browser shows Transfers)",
          await visible(browser, lambda: entry("src/")) and await visible(browser, lambda: picker().get_by_text(f"{folder} · 0 marked")))
    await browser.run(lambda: entry("src/").get_by_role("checkbox").click())
    check("the checkbox of a folder marks it, and does not go into it", await visible(browser, lambda: picker().get_by_text(f"{folder} · 1 marked"))
          and await visible(browser, lambda: entry("src/")))
    await browser.run(lambda: entry("src/").get_by_text("src/").click())
    check("a click on a folder goes into it (the marks of the folder left are gone)", await visible(browser, lambda: entry("b.txt"))
          and await visible(browser, lambda: picker().get_by_text(f"{src} · 0 marked")))
    await browser.run(lambda: entry("b.txt").get_by_text("b.txt").click())
    check("a click on a file marks it", await visible(browser, lambda: picker().get_by_text(f"{src} · 1 marked")))
    ticked = await browser.run(lambda: entry("b.txt").get_by_role("checkbox").get_attribute("aria-checked"))
    await browser.run(lambda: entry("b.txt").get_by_role("checkbox").click())
    check("…its checkbox shows it, and takes the mark again (once: the click is the checkbox's alone)", ticked == "true"
          and await visible(browser, lambda: picker().get_by_text(f"{src} · 0 marked")), ticked)
    await browser.run(lambda: picker().get_by_role("button", name="↑ Up").click())
    await visible(browser, lambda: entry("src/"))
    await browser.run(lambda: entry("src/").get_by_role("checkbox").click())
    await browser.run(lambda: picker().get_by_role("button", name="Choose the marked").click())
    check("Choose the marked: the source in the wizard, with what it holds (counted on the lab)", await visible(browser, lambda: wizard().get_by_text(src, exact=True))
          and await visible(browser, lambda: wizard().get_by_text("2 files · 2 folders")))
    await browser.run(lambda: nxt().click())
    await visible(browser, lambda: wizard().get_by_placeholder("the destination folder"))
    async def choose_local():
      await wizard().get_by_role("combobox").first.click() # (the one shown: the source's is on its step)
      await page.get_by_role("option").filter(has_text=re.compile(r"^Local\s")).first.click()
    await browser.run(choose_local)
    check("the destination's endpoint: this machine", await visible(browser, lambda: wizard().get_by_text("slurp's machine: connected").filter(visible=True).first))
    await browser.run(lambda: wizard().get_by_placeholder("the destination folder").fill(dst))
    check("the destination (this machine): what goes where", await visible(browser, lambda: wizard().get_by_text(f"src  →  Local:{dst}/src")))
    await browser.run(lambda: nxt().click())
    check("the options", await visible(browser, lambda: wizard().get_by_text("limit the speed to")))
    await browser.run(lambda: nxt().click())
    best = lambda: wizard().get_by_role("radio").filter(has_text="(recommended)")
    check("the route: the check on both ends, its steps and the routes as they come; the same filesystem passed and is recommended (the lab is this "
          "machine's own disk), the relay passed too",
          await visible(browser, lambda: wizard().get_by_text("(recommended)"), 90000) and await visible(browser, lambda: wizard().get_by_text("to copy (of"))
          and await visible(browser, lambda: best().filter(has_text="✓ same filesystem"))
          and await visible(browser, lambda: wizard().get_by_role("radio").filter(has_text="✓ relay through slurp")))
    chosen = await browser.run(lambda: best().get_attribute("aria-checked"))
    check("…and chosen; its flow drawn", chosen == "true"
          and await visible(browser, lambda: wizard().get_by_test_id(FLOW).filter(visible=True).locator("svg")), chosen)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_wizard_route-{BROWSER}.png")))
    await browser.run(lambda: nxt().click())
    check("the summary: what happens if slurp closes", await visible(browser, lambda: wizard().get_by_text("If slurp closes:")))
    await browser.run(lambda: wizard().get_by_role("textbox").filter(visible=True).first.fill("from the browser"))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_wizard_summary-{BROWSER}.png")))
    await browser.run(lambda: wizard().get_by_role("button", name="Add").click())
    ok = await until(pilot, lambda: any(t.id not in before for t in app.transfers.transfers), 20)
    t = next((t for t in app.transfers.transfers if t.id not in before), None)
    check("Add: the transfer is the app's: from the lab to this machine, the route chosen, not started", ok and t is not None
          and (t.name, t.state, t.route, t.runs_on, t.source["paths"], t.dest["path"]) == ("from the browser", "new", "same-fs", "detached", [src], dst)
          and t.source["endpoint"].startswith("tab:") and t.dest["endpoint"] == "local", t and vars(t))
    check("…the wizard closed, its subtab opens in the browser", await visible(browser, lambda: page.get_by_role("tab", name="from the browser"))
          and await browser.run(lambda: wizard().count()) == 0)
    check("…the terminal stayed where it was", app.cluster is shown and not app.in_transfers)
    if t is not None:
      await browser.run(lambda: page.get_by_role("tab", name="All transfers").click())
      await browser.run(lambda: page.get_by_role("row").filter(has_text="from the browser").filter(visible=True).first.locator("td").nth(2).click()) # (From: the name is a link)
      await browser.run(lambda: page.get_by_role("button", name="Run now").filter(visible=True).click())
      check("Run now: it copies what the wizard set up", await until(pilot, lambda: t.state == "done", 90) and same_tree(src, os.path.join(dst, "src")),
            (t.state, t.message))
    assert await shows(browser, page, "from the browser")
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_wizard")
    browser.stop()
    await to_job_list(app, pilot) # (the Web dialog closed without a link: the web view stops)
    await until(pilot, lambda: not app.webui.running and app.web_port is None, 15)
    holder.detach_app()
    holder.stop()
    for t in [t for t in app.transfers.transfers if t.id not in before]:
      await until(pilot, lambda: not t.active, 30)
      app.transfers.delete_transfer(t.id)
