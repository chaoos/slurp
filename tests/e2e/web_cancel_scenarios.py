"""Cancelling in the web UI, in a real browser (Playwright) through the session holder, against the lab: the array view
(the JavaScript of its table and its ids), Cancel pending tasks and its "why?", scancel reaching the lab's Slurm
(the fake one records it: scancel_calls) on the tab the browser shows while the TUI shows another one, why kept with
the array. Run in the logged-in app of a UI session (ui_scenarios.UISession), as web_scenarios.py's."""
import asyncio
import os

import ui_scenarios as uis
from ui_scenarios import arrays, check, reload, until
from browserkit import BrowserThread, HolderThread
from web_scenarios import open_page, row, shows, to_job_list
from slurp.ui.screens.links import LinkSetupScreen

BROWSER = "chromium"


async def visible(browser, locator_fn, timeout=20000):
  """The element (locator_fn(): a Playwright locator) is shown, waited for"""
  from playwright.async_api import expect
  async def look():
    try:
      await expect(locator_fn()).to_be_visible(timeout=timeout)
      return True
    except AssertionError:
      return False
  return await browser.run(look)


async def t_web_cancel(app, pilot):
  """M1: the browser on the lab's tab, the TUI on a local one; the array view of 9600; its pending tasks cancelled
  with why: scancel --state=PENDING 9600 on the lab (not here: the TUI's tab), why kept with the array and shown"""
  calls = os.path.join(uis.LAB, "scancel_calls")
  if os.path.exists(calls):
    os.unlink(calls)
  failed_before = len(uis.CURRENT.failed)
  lab = app.cluster
  arrays(True)
  await reload(app, pilot)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  local = None
  try:
    await to_job_list(app, pilot)
    app.add_cluster("") # (the TUI on a local tab: a cancel bound to the TUI's tab would run here, where no Slurm is)
    ok = await until(pilot, lambda: app.cluster is not lab and not app.cluster.destination, 10)
    local = app.cluster
    await pilot.press("W")
    ok = ok and await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20)
    h = holder.holder
    check("the TUI on a local tab; W: the web UI runs", ok and app.webui.running and h.web_ui is not None, (ok, app.webui.running))
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}") # (the web view's token)
    check("the browser opens the web UI", status == 200 and await shows(browser, page, "Local"), status)
    check("…the lab's tab in it (logged in)", "● SSH" in await row(browser, page, "lab", "● SSH"))
    ok = await shows(browser, page, "9600_[1-150] 150 tasks")
    await browser.run(lambda: page.get_by_role("row").filter(has_text="9600_[1-150]").get_by_text("9600-arr").first.click())
    ok = ok and await shows(browser, page, "150: 1-150")
    check("a click on the array's row: the array view (its information as the TUI's)", ok and await shows(browser, page, "100 completed"))
    await browser.run(lambda: page.get_by_role("tab", name="Tasks").click())
    await browser.run(lambda: page.get_by_role("columnheader").filter(has_text="Task").first.click())
    check("its tasks: a click on a header sorts them (the other way round, marked)",
          await visible(browser, lambda: page.get_by_role("columnheader").filter(has_text="Task ▼")))
    await browser.run(lambda: page.get_by_role("cell", name="9600_150", exact=True).click())
    check("a click on a task: its job view, in a subtab of its own", await shows(browser, page, "9600_150  9600-arr"))
    await browser.run(lambda: page.get_by_role("tab", name="array 9600").click())
    await browser.run(lambda: page.get_by_role("tab", name="By state").click())
    await browser.run(lambda: page.get_by_text("134", exact=True).first.click())
    check("by state: a click on an id opens that task", await shows(browser, page, "9600_134  9600-arr"))
    await browser.run(lambda: page.get_by_role("tab", name="array 9600").click())

    await browser.run(lambda: page.get_by_role("button", name="Cancel pending tasks").click())
    dialog = lambda: page.get_by_role("dialog")
    ok = await visible(browser, lambda: dialog().get_by_text("Cancel the pending tasks?"))
    check("Cancel pending tasks asks first: what, and the command", ok
          and await visible(browser, lambda: dialog().get_by_text("10 tasks (141-150)", exact=False))
          and await visible(browser, lambda: dialog().get_by_text("scancel --state=PENDING 9600", exact=False)))
    await browser.run(lambda: dialog().get_by_text("Wrong resources asked for", exact=False).first.click())
    await browser.run(lambda: dialog().get_by_placeholder("details (optional)").fill("array too small"))
    async def beside():
      await page.mouse.click(5, 5) # (on the backdrop, beside the dialog)
      await page.wait_for_timeout(800) # (a dialog that closes is gone by then)
      shown = await dialog().is_visible()
      return shown and await dialog().get_by_placeholder("details (optional)").input_value()
    typed = await browser.run(beside)
    check("a click beside the dialog leaves it open (only its buttons and Esc close it), what was typed kept",
          typed == "array too small", typed)
    await browser.run(lambda: dialog().get_by_role("button", name="Cancel pending").click())
    check("…cancelled: the browser is told", await shows(browser, page, "cancelled the pending tasks of job 9600"))
    ok = await until(pilot, lambda: os.path.exists(calls), 10)
    check("scancel --state=PENDING 9600 reached the lab's Slurm (the browser's tab), not this machine (the TUI's)",
          ok and open(calls).read().strip() == "--state=PENDING 9600" and app.cluster is local, open(calls).read() if ok else None)
    ok = await until(pilot, lambda: (lab.categories.cancel_reason_of("9600") or {}).get("text") == "array too small", 10)
    check("why is kept with the array (on the lab): the reason, the details, which tasks", ok
          and lab.categories.cancel_reason_of("9600").get("what") == "the pending tasks", lab.categories.cancel_reason_of("9600") if ok else None)
    check("…and the array view shows it", await shows(browser, page, "Cancelled because")
          and await shows(browser, page, "Wrong resources asked for (nodes, tasks, memory, time, GPUs, array range): array too small"))

    # one step of a running task (a real click on the button in its row)
    os.unlink(calls)
    await browser.run(lambda: page.get_by_role("tab", name="By state").click())
    await browser.run(lambda: page.get_by_text("7", exact=True).first.click())
    ok = await shows(browser, page, "9600_7  9600-arr")
    step = lambda: page.get_by_role("button", name="Cancel step 0")
    ok = ok and await visible(browser, step)
    await browser.run(lambda: step().click())
    ok = ok and await visible(browser, lambda: dialog().get_by_text("scancel 9600007.0", exact=False))
    check("Cancel in a step's row asks, with the command (the task's own number)", ok)
    await browser.run(lambda: dialog().get_by_role("button", name="Cancel step").click())
    ok = await shows(browser, page, "Cancellation requested for step 9600_7.0")
    check("…scancel of that step alone, on the lab", ok and open(calls).read().strip() == "9600007.0", os.path.exists(calls) and open(calls).read())
    check("…nothing of it in the TUI", not any("9600" in str(m) for _, m in uis.notes(app)), uis.notes(app)[-3:])
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_cancel-{BROWSER}.png")))
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_cancel")
    browser.stop()
    await to_job_list(app, pilot) # (the Web dialog closed without a link: the web view stops)
    await until(pilot, lambda: not app.webui.running and app.web_port is None, 15)
    holder.detach_app()
    holder.stop()
    if local is not None:
      app.close_cluster(local)
      await pilot.pause(0.3)
    if lab.categories is not None and lab.categories.cancel_reason_of("9600"):
      from slurp.ui.screens.categories import change_categories
      undone = []
      change_categories(app, lab, ["cancel_reason", "9600", None], lambda st, r: undone.append(1))
      await until(pilot, lambda: undone, 10)
    arrays(False)
    await reload(app, pilot)
