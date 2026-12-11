"""A job script in the web UI, in a real browser (Playwright) through the session holder, against the lab: the script
view (its findings, Edit typed in the page's editor and Save), Test and Submit reaching the lab's Slurm (the fake one
records sbatch: sbatch_calls) on the tab the browser shows while the TUI shows another one. Run in the logged-in app of
a UI session (ui_scenarios.UISession), as web_cancel_scenarios.py's."""
import asyncio
import gc
import os

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_scenarios import open_page, row, shows, to_job_list
from slurp.ui.screens.links import LinkSetupScreen

BROWSER = "chromium"
SCRIPT = ("#!/bin/bash\n#SBATCH --nodes=1\n#SBATCH --mem=8\n#SBATCH --time=01:00:00\nsrun /bin/true\n")


def panel_of(app, cluster):
  """The web UI's panel of that tab (the one browser's)"""
  from slurp.web.view import TabPanel
  return next((p for p in gc.get_objects() if isinstance(p, TabPanel) and p.view.core.cluster(p.uid) is cluster
               and not p.box.is_deleted), None)


async def open_in_browser(app, panel, path):
  """The path opened in that browser's panel (as a click on a file there will): on NiceGUI's loop, in its page"""
  async def go():
    with panel.view.client:
      panel.open_path(path)
  await asyncio.to_thread(app.webui.server.call, go(), 10)


async def t_web_script(app, pilot):
  """M2: the browser on the lab's tab, the TUI on a local one; a job script in the browser's script view: checked
  (R01), edited in the page and saved; Test: sbatch --test-only on the lab, when it would start; Submit with an array
  range: sbatch --array=… in the script's directory on the lab (not here: the TUI's tab), said in the browser"""
  calls = os.path.join(uis.LAB, "sbatch_calls")
  wd = os.path.join(uis.LAB, "jobs", "9001")
  path = os.path.join(wd, "web_job.sh")
  with open(path, "w") as f:
    f.write(SCRIPT)
  failed_before = len(uis.CURRENT.failed)
  lab = app.cluster
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  local = None
  try:
    await to_job_list(app, pilot)
    await until(pilot, lambda: lab.loader is None, 30)
    app.add_cluster("") # (the TUI on a local tab: work bound to the TUI's tab would run here, where no Slurm is)
    ok = await until(pilot, lambda: app.cluster is not lab and not app.cluster.destination, 10)
    local = app.cluster
    await pilot.press("W")
    ok = ok and await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20)
    h = holder.holder
    check("the TUI on a local tab; W: the web UI runs", ok and app.webui.running and h.web_ui is not None, (ok, app.webui.running))
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}")
    check("the browser opens the web UI, the lab's tab in it (logged in)", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"),
          status)
    panel = panel_of(app, lab)
    check("…its panel of the lab's tab", panel is not None)
    if panel is None:
      return
    await open_in_browser(app, panel, path)
    ok = await shows(browser, page, "R01 · line 3 · --mem=8 means 8 MB", 30000)
    check("the script opens in the browser's script view, checked on the lab: R01 for --mem=8", ok)
    check("…its subtab, named by the file", await visible(browser, lambda: page.get_by_role("tab", name="web_job.sh")))
    # Edit: typed in the page's editor, Save
    async def edit():
      await page.get_by_role("button", name="Edit", exact=False).filter(visible=True).first.click()
      content = page.locator(".cm-content").filter(visible=True).first
      await content.click()
      await page.keyboard.press("Control+End")
      await page.keyboard.type("\n# typed in the browser")
    await browser.run(edit)
    check("Edit: typed in the page, the status says modified", await shows(browser, page, "editing · modified"))
    await browser.run(lambda: page.get_by_role("button", name="Save", exact=True).click())
    check("Save: said so", await shows(browser, page, "saved web_job.sh"))
    ok = await until(pilot, lambda: "# typed in the browser" in open(path).read(), 10)
    check("…the file on the lab has it", ok, open(path).read()[-80:])
    await browser.run(lambda: page.get_by_role("button", name="Done", exact=True).click())
    # Test, Submit
    await browser.run(lambda: page.get_by_role("button", name="Test", exact=False).filter(visible=True).first.click())
    check("Test: sbatch --test-only on the lab, when it would start", await shows(browser, page,
          "Slurm accepts it; it would start at 2026-11-14 18:00:00"))
    n0 = len(open(calls).read().splitlines()) if os.path.exists(calls) else 0
    await browser.run(lambda: page.get_by_role("button", name="Submit…", exact=False).filter(visible=True).first.click())
    dialog = lambda: page.get_by_role("dialog")
    ok = await visible(browser, lambda: dialog().get_by_text("Submit web_job.sh"))
    check("Submit asks: what the checks found, where it is submitted", ok and await visible(browser, lambda: dialog().get_by_text(
      f"It is submitted in {wd}.", exact=False)))
    await browser.run(lambda: dialog().get_by_label("Array (task ids)").fill("1-4%2"))
    check("an array range: how many tasks", await visible(browser, lambda: dialog().get_by_text("an array of 4 tasks", exact=False)))
    await browser.run(lambda: dialog().get_by_role("button", name="Submit", exact=True).click())
    check("Submitted: the browser is told", await shows(browser, page, "submitted job 9100 (array 1-4%2)"))
    ok = await until(pilot, lambda: os.path.exists(calls) and len(open(calls).read().splitlines()) > n0, 10)
    last = open(calls).read().splitlines()[-1] if ok else ""
    check("sbatch --array=1-4%2 web_job.sh reached the lab's Slurm in the script's directory (the browser's tab), not this "
          "machine (the TUI's)", ok and "'--array=1-4%2'" in last and "web_job.sh" in last and f"cwd={wd}" in last
          and app.cluster is local, last)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_script-{BROWSER}.png")))
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_script")
    browser.stop()
    await to_job_list(app, pilot) # (the Web dialog closed without a link: the web view stops)
    await until(pilot, lambda: not app.webui.running and app.web_port is None, 15)
    holder.detach_app()
    holder.stop()
    if local is not None:
      app.close_cluster(local)
      await pilot.pause(0.3)
    if os.path.exists(path):
      os.unlink(path)
