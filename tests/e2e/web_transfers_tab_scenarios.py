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

LAB = {"name": "lab", "mark": "●", "style": "bold green", "remote": True}
JEDI = {"name": "jedi", "mark": "○", "style": "dim", "remote": True}
HERE = {"name": "Local", "mark": "⌂", "style": "green", "remote": False}


def flow_cases():
  """Every kind of flow transferview.flow describes -> [(what, the flow, how web/flow.py is to draw it)]: each route
  with each place it runs in, between two clusters (a relay, Globus and rclone here: with what passes the data between
  them), from this machine, with an end that is no open tab (a closed tab; of an rclone route: a store), a direct
  route with each of its logins; running (the arrows move) and not, with a bandwidth measured, being measured, none"""
  from slurp import transferview as TV
  from slurp.transfer import model as M
  cases = []
  for route in M.ROUTES:
    for runs_on in M.RUNS_ON:
      for src, dst in ((LAB, JEDI), (HERE, LAB), (None, LAB), (LAB, None)):
        for login in (("", "key", "you") if route in TV.DIRECT and src is LAB and dst is JEDI else ("",)):
          n = len(cases)
          how = {"moving": 0 if n % 2 else None, "rate": 12 * 2 ** 20 if n % 3 == 0 else None, "measuring": n % 3 == 1}
          names = [e["name"] if e is not None else "closed" for e in (src, dst)]
          cases.append((f"{route}, {runs_on}, {names[0]} → {names[1]}" + (f", {login}" if login else ""),
                        TV.flow(route, runs_on, src, dst, *names, job="9201", src_kind="s3", dst_kind="webdav", login=login, scope="/scratch/in"), how))
  return cases


async def flows_drawn(app, browser, page, cases):
  """The flows drawn in the page that is open (web/flow.py's pictures, added to it at its end), as the browser's
  Mermaid made them -> [(what Mermaid says the drawing is: "error" for one it could not read; None: none, its text)],
  in the order of the cases"""
  from playwright.async_api import expect
  async def draw():
    from nicegui import Client, ui
    from slurp.web.flow import flow_picture
    client = next(c for c in Client.instances.values() if c.id in app.webui.server.pages and c.has_socket_connection)
    with client.content, ui.column().props('data-testid="flow-cases"'):
      for _, flow, how in cases:
        flow_picture(flow, **how)
  await asyncio.to_thread(app.webui.server.call, draw(), 30)
  async def look():
    drawn = page.locator('[data-testid="flow-cases"] [data-testid="flow"] svg')
    try:
      await expect(drawn).to_have_count(len(cases), timeout=90000)
    except AssertionError:
      pass
    return await page.evaluate("""() => [...document.querySelectorAll('[data-testid="flow-cases"] [data-testid="flow"]')].map(e => {
      const svg = e.querySelector('svg'); return [svg ? svg.getAttribute('aria-roledescription') : null, svg ? svg.textContent : '']; })""")
  return await browser.run(look)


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
    cases = flow_cases()
    drawn = await flows_drawn(app, browser, page, cases)
    bad = [(what, kind, text[:80]) for (what, flow, how), (kind, text) in zip(cases, drawn)
           if kind in (None, "error") or "Syntax error" in text or not all(box["name"] in text for box in flow["boxes"])]
    check(f"every kind of flow is a picture Mermaid can read ({len(cases)}: each route where it runs, with and without what passes "
          "the data, a closed tab, a store, each login, moving or not)", len(drawn) == len(cases) and not bad, (len(drawn), bad[:6]))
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
