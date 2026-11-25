"""The Transfers tab of the web UI, in a real browser (Playwright) through the session holder, against the lab: the tab
first in the header, the list with a transfer of the app's (the JavaScript of its table), the transfer opened by its
name, the picture of how its data flows drawn by Mermaid (NiceGUI's own code, through the holder: nothing from
another site), Run now from the browser. Run in the logged-in app of a UI session (ui_scenarios.UISession), as
web_scenarios.py's."""
import asyncio
import os

import ui_scenarios as uis
from ui_scenarios import check, same_tree, until, xfer_tree
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_scenarios import row, shows, to_job_list
from slurp.ui.screens.links import LinkSetupScreen

BROWSER = "chromium"


async def t_web_transfers_tab(app, pilot):
  """M3's foundation: a transfer made in the app (the lab → this machine, the relay) shows in the browser's Transfers
  tab; its name opens it, with its flow as a picture; Run now of the bar runs it (the files are there, the terminal
  stays where it was, the browser says done)"""
  from urllib.parse import urlsplit
  from slurp.transfer import endpoints as E, model as M
  src, dst = xfer_tree("webtab")
  lab = next(c for c in app.clusters if c.destination)
  local = next(c for c in app.clusters if not c.destination)
  ref = lambda c, **more: {"endpoint": E.tab_id(c), "name": c.name, "tab": M.tab_ref(c), **more}
  t = M.Transfer(M.new_id(), "web tab", ref(lab, paths=[src]), ref(local, path=dst), route="relay", runs_on="slurp",
                 plan={"routes": {"relay": {"ok": True}}})
  failed_before = len(uis.CURRENT.failed)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  try:
    await until(pilot, lambda: app.cluster.loader is None, 30)
    await to_job_list(app, pilot)
    app.transfers.add(t)
    shown, mode = app.cluster, app.current_mode
    await pilot.press("W")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20)
    h = holder.holder
    check("W: the web UI runs", ok and app.webui.running and h.web_ui is not None, (ok, app.webui.running))
    ctx = await browser.context()
    page = await browser.run(lambda: ctx.new_page())
    hosts = set()
    page.on("request", lambda request: hosts.add(urlsplit(request.url).netloc))
    response = await browser.run(lambda: page.goto(f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}")) # (the web view's token)
    check("the browser opens the web UI on the lab's tab (logged in)", response is not None and response.status == 200
          and "● SSH" in await row(browser, page, "lab", "● SSH"))
    first = await browser.run(lambda: page.get_by_role("tab").first.inner_text())
    check("the Transfers tab is the first in the header", "Transfers" in first, first)
    await browser.run(lambda: page.get_by_role("tab").first.click())
    entry = lambda: page.get_by_role("row").filter(has_text="web tab").filter(visible=True)
    check("a click on it: the list, with the transfer made in the app (its ends, its route, not started)",
          await visible(browser, entry) and await visible(browser, lambda: entry().get_by_text("rsync · relay · in slurp"))
          and await visible(browser, lambda: entry().get_by_text("not started")))
    state = await browser.run(lambda: page.get_by_test_id("connection").inner_text())
    check("…the header's words: Transfers", state.strip() == "Transfers", state)
    check("…its note under the list (the row chosen: the first)", await shows(browser, page, f"lab:{src}"))
    await browser.run(lambda: entry().get_by_role("link", name="web tab").click())
    check("its name: its subtab", await visible(browser, lambda: page.get_by_role("tab", name="web tab")))
    picture = lambda: page.get_by_test_id("flow").filter(visible=True).locator("svg")
    ok = await visible(browser, picture)
    drawn = await browser.run(lambda: picture().text_content()) if ok else ""
    check("how its data flows, as a picture drawn in the page (Mermaid): the boxes of its ends, what runs there, the arrow's words",
          ok and all(text in drawn for text in ("lab", "Local", "rsync (sends)", "rsync server (receives)", "over slurp's SSH")), drawn[-400:])
    check("…everything the page loaded came through the holder (no other site: Mermaid is NiceGUI's own code)",
          hosts == {f"127.0.0.1:{h.web[1]}"}, hosts)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_transfers_tab-{BROWSER}.png")))
    await browser.run(lambda: page.get_by_role("tab", name="All transfers").click())
    await browser.run(lambda: page.get_by_role("button", name="Run now").filter(visible=True).click())
    check("Run now of the bar (the row chosen): the app runs it through the relay, done", await until(pilot, lambda: t.state == "done", 90),
          (t.state, t.message, t.log[-4:]))
    check("…the files are on this machine", same_tree(src, os.path.join(dst, "src")))
    check("…the browser's list says so, and the browser was told (what nobody caused: every browser)",
          await visible(browser, lambda: entry().get_by_text("done").first) and await shows(browser, page, "done"))
    check("…the terminal stayed where it was", app.cluster is shown and app.current_mode == mode and not app.in_transfers,
          (app.cluster.name, app.current_mode))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_transfers_list-{BROWSER}.png")))
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_transfers_tab")
    browser.stop()
    await to_job_list(app, pilot) # (the Web dialog closed without a link: the web view stops)
    await until(pilot, lambda: not app.webui.running and app.web_port is None, 15)
    holder.detach_app()
    holder.stop()
    if app.transfers.get(t.id) is not None:
      await until(pilot, lambda: not t.active, 30)
      app.transfers.delete_transfer(t.id)
