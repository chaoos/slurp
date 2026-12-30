"""An HDF5 file in the web UI, in a real browser (Playwright) through the session holder, against the lab: a directory of
the lab's opened in the browser, the HDF5 file in it clicked: its view in a subtab (the file read over the lab tab's SSH
session, in slurp's process), the tree (a group expanded: its members listed then, h5tree.js's own loading), the
300 × 60 dataset paged (Rows ↓ shows rows 200–299), a string named notes.md rendered, the external link opening its
file in a subtab of its own; the subtabs closed: the files closed in the app (WebCore.h5_files empty). A screenshot of
each main state goes to the lab's out directory. Run in the logged-in app of a UI session (ui_scenarios.UISession), as
web_newjob_scenarios.py's."""
import asyncio
import os
import shutil
import time

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, row, shows, tab_action, to_contents, to_job_list
from web_shells_scenarios import web_link
from web_stage4_lab import h5_file

BROWSER = "chromium"


async def t_web_h5(app, pilot):
  """The HDF5 view as a user of the web UI goes through it (simulated: tests/web/test_h5view_page.py)"""
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  where = os.path.join(uis.LAB, "jobs", f"webh5{int(time.time())}") # (a directory of its own: the file and its link's)
  path = h5_file(os.path.join(where, "data.h5"))
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  shot = lambda p, state: browser.run(lambda: p.screenshot(path=os.path.join(uis.OUT, f"web_h5_{state}-{BROWSER}.png"), animations="disabled"))
  core = app.webui.core
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    page, status = await open_page(browser, await browser.context(), f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}")
    check("the browser opens the web UI, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)

    # ---- the directory, the file clicked
    await tab_action(browser, page, "directory")
    dialog = lambda: page.get_by_role("dialog")
    await browser.run(lambda: dialog().get_by_placeholder("or a path", exact=False).fill(where))
    await browser.run(lambda: dialog().get_by_role("button", name="Open", exact=True).click())
    entry = lambda name: page.get_by_role("row").filter(has_text=name).filter(visible=True)
    check("the lab's directory in the browser, the HDF5 file in it", await visible(browser, lambda: entry("data.h5")))
    await browser.run(lambda: entry("data.h5").first.click())
    tree = lambda: page.locator(".q-tree").filter(visible=True)
    node = lambda text: tree().locator(".q-tree__node-header").filter(has_text=text).first
    check("a click on it: its view in a subtab of its own", await visible(browser, lambda: page.get_by_role("tab", name="data.h5"))
          and await visible(browser, lambda: node("results/")))
    check("…its line: read over the lab tab's SSH session", await shows(browser, page, f"{path}  ") and await shows(browser, page, "read over SSH:"))
    check("…the tree: the file's members as the terminal labels them, the root shown", await visible(browser, lambda: node("one  scalar int64"))
          and await visible(browser, lambda: node("other  ⇢ other.h5:/x")) and await shows(browser, page, "group with 4 members"))
    check("…in the app: the file open for this page, read over SSH", await until(pilot, lambda: len(core.h5_files) == 1, 10)
          and next(iter(core.h5_files.values())).fobj is not None, list(core.h5_files.values()))
    await browser.run(lambda: node("results/").locator(".q-tree__arrow").click())
    check("a group expanded: its members listed then (only its)", await visible(browser, lambda: node("big  300×60 int64"))
          and await visible(browser, lambda: node("table  10")))
    await shot(page, "tree")

    # ---- the 300 × 60 dataset, paged
    await browser.run(lambda: node("big  300×60 int64").click())
    check("the dataset clicked: its description and its first page", await shows(browser, page, "dataset  300 × 60  int64")
          and await shows(browser, page, "rows 0–199 (200 of 300, Rows ↑ ↓: page) · columns 0–49 (50 of 60, Cols ← →: page)"))
    table = lambda: page.locator(".q-table__container").filter(visible=True)
    check("…200 rows of 50 columns at most (and the row numbers)", await browser.run(lambda: table().locator("thead th").count()) == 51
          and await visible(browser, lambda: table().get_by_role("cell", name="49", exact=True).first))
    await shot(page, "page")
    await browser.run(lambda: page.get_by_role("button", name="Rows ↓").filter(visible=True).click())
    check("Rows ↓: rows 200–299", await shows(browser, page, "rows 200–299 (100 of 300, Rows ↑ ↓: page)"))
    first = table().get_by_role("row").filter(has=page.get_by_role("cell", name="200", exact=True))
    check("…the table starts at row 200", await visible(browser, lambda: first.get_by_role("cell", name=str(200 * 60), exact=True))
          and await absent(browser, lambda: table().get_by_role("cell", name="199", exact=True)))
    last = table().get_by_role("row").filter(has=page.get_by_role("cell", name="299", exact=True))
    async def to_the_end(): # (again until the last row is there: the virtual scroll measures the rows it draws, and the
      for _ in range(20): # table grows meanwhile; one jump to its height of then can stop short, on a slow runner)
        await browser.run(lambda: table().locator(".q-table__middle").evaluate("e => e.scrollTop = e.scrollHeight"))
        if await visible(browser, lambda: last.get_by_role("cell", name=str(299 * 60), exact=True), timeout=1000):
          return True
      return False
    check("…and ends at row 299 (the lab's file's values: its first cell 299 × 60)", await to_the_end())
    check("…not past the end: Rows ↓ off", await browser.run(lambda: page.get_by_role("button", name="Rows ↓").filter(visible=True).is_disabled()))
    await shot(page, "rows-200")

    # ---- notes.md, the external link
    await to_contents(browser, page)
    await browser.run(lambda: node("notes.md").click())
    check("a string named notes.md: rendered", await visible(browser, lambda: page.get_by_role("heading", name="Run notes")))
    await to_contents(browser, page)
    await browser.run(lambda: node("other  ⇢").click())
    check("the external link clicked: its file in a subtab of its own, at the link's target", await visible(browser, lambda: page.get_by_role("tab", name="other.h5"))
          and await shows(browser, page, "dataset  5  int64"))
    check("…two files open for the page in the app", await until(pilot, lambda: len(core.h5_files) == 2, 10), list(core.h5_files))
    await shot(page, "link")

    # ---- the subtabs closed: the files too
    for name in ("other.h5", "data.h5"):
      await browser.run(lambda name=name: page.get_by_role("tab", name=name).get_by_role("button", name="close").click())
      check(f"✕ of {name}'s subtab: it goes", await absent(browser, lambda name=name: page.get_by_role("tab", name=name)))
    check("…the files closed in the app", await until(pilot, lambda: not core.h5_files, 10), list(core.h5_files))
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_h5")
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
