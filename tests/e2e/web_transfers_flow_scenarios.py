"""The transfers of the web UI from end to end, in a real browser (Playwright) through the session holder, against the
lab: the parts on one page, one after the other, as a user goes through them. Transfers → Endpoints (the lab's tab is
one, connected) → All transfers → New transfer in the wizard (from the lab to this machine) → Add: its subtab → Run
now there: it copies, its view follows → its runs and one run, ← Back → Edit… of its view: the wizard on it, renamed,
Save: its subtab and the list follow → the list's row, Delete: gone in the app and in the page. Each part's own
scenario looks closer: web_transfers_tab_scenarios.py, web_transfer_view_scenarios.py, web_wizard_scenarios.py,
web_endpoints_scenarios.py. Run in the logged-in app of a UI session (ui_scenarios.UISession), as theirs."""
import asyncio
import os
import re

import ui_scenarios as uis
from ui_scenarios import check, same_tree, until, xfer_tree
from browserkit import FLOW, BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import row, to_job_list
from slurp.ui.screens.links import LinkSetupScreen

BROWSER = "chromium"
NAME, RENAMED = "the whole flow", "the flow, renamed"


async def t_web_transfers_flow(app, pilot):
  src, dst = xfer_tree("webflow")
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
    part = lambda name: page.get_by_test_id(name).filter(visible=True)
    button = lambda name: page.get_by_role("button", name=name).filter(visible=True)
    entry = lambda text: page.get_by_role("row").filter(has_text=text).filter(visible=True)
    subtab = lambda name: page.get_by_role("tab", name=name)
    # ---- the Transfers tab: its endpoints, its list
    await browser.run(lambda: page.get_by_role("tab").first.click())
    await browser.run(lambda: subtab("Endpoints").click())
    check("Transfers → Endpoints: the lab's tab is an endpoint, connected; this machine too", await visible(browser, lambda: entry("ssh (cluster tab)")
          .filter(has_text="connected").first) and await visible(browser, lambda: entry("slurp's machine").first))
    await browser.run(lambda: subtab("All transfers").click())
    check("All transfers: the list, New transfer", await visible(browser, lambda: button("New transfer")))
    # ---- New transfer: the wizard, from the lab to this machine
    await browser.run(lambda: button("New transfer").click())
    wizard = lambda: page.get_by_role("dialog").filter(has_text="Transfer data")
    nxt = lambda: wizard().get_by_role("button", name="Next →")
    async def choose(name):
      await wizard().get_by_role("combobox").first.click() # (the one shown: each end's is on its step)
      await page.get_by_role("option").filter(has_text=re.compile(rf"^{name}\s")).first.click()
    check("New transfer: the wizard", await visible(browser, wizard))
    await browser.run(lambda: choose("lab"))
    check("its source's endpoint: the lab, connected (the endpoints it offers are the app's)", await visible(browser, lambda: wizard().get_by_text("ssh (cluster tab): connected").first))
    async def add_source():
      field = wizard().get_by_placeholder(re.compile("a path or a pattern"))
      await field.fill(src)
      await field.press("Enter")
    await browser.run(add_source)
    check("a source typed, Enter: added, counted on the lab", await visible(browser, lambda: wizard().get_by_text(src, exact=True))
          and await visible(browser, lambda: wizard().get_by_text("2 files · 2 folders")))
    await browser.run(lambda: nxt().click())
    await visible(browser, lambda: wizard().get_by_placeholder("the destination folder"))
    await browser.run(lambda: choose("Local"))
    await visible(browser, lambda: wizard().get_by_text("slurp's machine: connected").filter(visible=True).first)
    await browser.run(lambda: wizard().get_by_placeholder("the destination folder").fill(dst))
    check("its destination, on this machine: what goes where", await visible(browser, lambda: wizard().get_by_text(f"src  →  Local:{dst}/src")))
    await browser.run(lambda: nxt().click())
    await visible(browser, lambda: wizard().get_by_text("limit the speed to"))
    await browser.run(lambda: nxt().click())
    check("the route: checked on both ends, one recommended and chosen", await visible(browser, lambda: wizard().get_by_text("(recommended)"), 90000)
          and await browser.run(lambda: wizard().get_by_role("radio").filter(has_text="(recommended)").get_attribute("aria-checked")) == "true")
    await browser.run(lambda: nxt().click())
    await visible(browser, lambda: wizard().get_by_text("If slurp closes:"))
    await browser.run(lambda: wizard().get_by_role("textbox").filter(visible=True).first.fill(NAME))
    await browser.run(lambda: wizard().get_by_role("button", name="Add").click())
    ok = await until(pilot, lambda: any(t.id not in before for t in app.transfers.transfers), 20)
    t = next((t for t in app.transfers.transfers if t.id not in before), None)
    check("Add: the transfer is the app's, not started", ok and t is not None and (t.name, t.state, t.source["paths"], t.dest["path"]) == (NAME, "new", [src], dst),
          t and vars(t))
    if t is None:
      return
    # ---- its view, in its subtab: Run now
    check("…the wizard closed; its subtab opens with its view: not started, its endpoints, its flow drawn", await absent(browser, wizard)
          and await visible(browser, lambda: subtab(NAME)) and await visible(browser, lambda: part("transfer-status").get_by_text("NOT STARTED"))
          and await visible(browser, lambda: page.get_by_text("lab (ssh (cluster tab))").filter(visible=True).first)
          and await visible(browser, lambda: page.get_by_test_id(FLOW).filter(visible=True).locator("svg")))
    await browser.run(lambda: button("Run now").click())
    check("Run now in its view: the app runs it; the files are on this machine", await until(pilot, lambda: t.state == "done", 90)
          and same_tree(src, os.path.join(dst, "src")), (t.state, t.message, t.log[-4:]))
    check("…its view follows as it runs and ends: DONE, ran 1 time", await visible(browser, lambda: part("transfer-status").get_by_text("DONE"))
          and await visible(browser, lambda: page.get_by_role("button").filter(has_text="ran 1 time").filter(visible=True)))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_transfers_flow_done-{BROWSER}.png"), full_page=True))
    # ---- its runs, one run, back
    await browser.run(lambda: page.get_by_role("button").filter(has_text="ran 1 time").filter(visible=True).click())
    check("its runs, in the subtab: the one run, done", await visible(browser, lambda: part("runs-title"))
          and await visible(browser, lambda: entry("rsync").get_by_text("done", exact=True)))
    await browser.run(lambda: entry("rsync").first.click())
    check("a click on it: that run", await visible(browser, lambda: part("run-head").get_by_text(f"Run 1 of {NAME}")))
    await browser.run(lambda: button("← Back").click())
    await visible(browser, lambda: part("runs-title"))
    await browser.run(lambda: button("← Back").click())
    check("← Back, twice: the transfer again", await visible(browser, lambda: part("transfer-status").get_by_text("DONE")))
    # ---- Edit… of its view: the wizard on it; Save: the view, its subtab, the list
    await browser.run(lambda: button("Edit…").click())
    editing = lambda: page.get_by_role("dialog").filter(has_text="Edit the transfer")
    check("Edit… of its view: the wizard on it, with its source", await visible(browser, editing) and await visible(browser, lambda: editing().get_by_text(src, exact=True)))
    await browser.run(lambda: editing().get_by_role("button", name="5 Summary").click())
    name = lambda: editing().get_by_role("textbox").filter(visible=True).first
    await visible(browser, name)
    check("…its name on the summary", await browser.run(lambda: name().input_value()) == NAME)
    await browser.run(lambda: name().fill(RENAMED))
    await browser.run(lambda: editing().get_by_role("button", name="Save").click())
    check("Save: the app's transfer is renamed (its run and its state stay)", await until(pilot, lambda: t.name == RENAMED, 20) and t.state == "done"
          and len(t.runs) == 1, (t.name, t.state))
    check("…the wizard closed; its subtab is labelled with the new name, its view says it", await absent(browser, editing)
          and await visible(browser, lambda: subtab(RENAMED)) and await visible(browser, lambda: part("transfer-head").get_by_text(RENAMED).first))
    await browser.run(lambda: subtab("All transfers").click())
    check("…the list's row: the new name, done", await visible(browser, lambda: entry(RENAMED).filter(has_text="done").first))
    check("the terminal stayed where it was, all along", app.cluster is shown and not app.in_transfers)
    # ---- Delete, in the list
    await browser.run(lambda: entry(RENAMED).first.click())
    await browser.run(lambda: button("Delete").click())
    question = lambda: page.get_by_role("dialog").filter(has_text="Delete the transfer?")
    check("Delete of the row chosen asks first", await visible(browser, question))
    await browser.run(lambda: question().get_by_role("button", name="Delete").click())
    check("Delete: gone in the app", await until(pilot, lambda: app.transfers.get(t.id) is None, 20))
    check("…and in the page: its row and its subtab", await absent(browser, lambda: entry(RENAMED)) and await absent(browser, lambda: subtab(RENAMED)))
    check("…the files it copied stay", same_tree(src, os.path.join(dst, "src")))
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_transfers_flow")
    browser.stop()
    await to_job_list(app, pilot) # (the Web dialog closed without a link: the web view stops)
    await until(pilot, lambda: not app.webui.running and app.web_port is None, 15)
    holder.detach_app()
    holder.stop()
    for t in [t for t in app.transfers.transfers if t.id not in before]:
      await until(pilot, lambda: not t.active, 30)
      app.transfers.delete_transfer(t.id)
