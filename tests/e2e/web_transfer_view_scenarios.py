"""A transfer in its subtab of the web UI, in a real browser (Playwright) through the session holder, against the lab:
what the terminal's transfer window shows, Run now from its subtab, its runs and one run with ← Back, a click on a path
that opens it in the tab of its cluster, and the login terminal's dialog (xterm.js in a dialog: the keys go to the
terminal, Esc too; only its buttons close it). Run in the logged-in app of a UI session (ui_scenarios.UISession), as
web_transfers_tab_scenarios.py's."""
import asyncio
import os
import types

import ui_scenarios as uis
from ui_scenarios import check, same_tree, until, xfer_tree
from browserkit import FLOW, BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_scenarios import row, shows, to_job_list
from slurp.ui.screens.links import LinkSetupScreen

BROWSER = "chromium"
ASKS = 'printf "Password: "; read answer; test "$answer" = secret'


async def login_dialog(app):
  """The login terminal's dialog in the page that is open, with a command that asks (on this machine) -> (it, what
  its terminal was sent by the browser)"""
  got = []
  made = []
  async def make():
    from nicegui import Client
    from slurp.web.transfer_login import LoginTerminal
    client = next(c for c in Client.instances.values() if c.id in app.webui.server.pages and c.has_socket_connection)
    with client.content:
      terminal = LoginTerminal(types.SimpleNamespace(client=client, server=app.webui.server), "Log in from lab to jedi",
                               "A terminal on lab", ["sh", "-c", ASKS])
    while terminal.pty is None: # (it starts once the page said how large its terminal is)
      await asyncio.sleep(0.05)
    write = terminal.pty.write
    terminal.pty.write = lambda data: (got.append(data), write(data))[1]
    made.append(terminal)
  await asyncio.to_thread(app.webui.server.call, make(), 30)
  return made[0], got


async def t_web_transfer_view(app, pilot):
  """A transfer made in the app (the lab → this machine, the relay), opened in the browser: its view, Run now, its
  runs, a path in the lab's tab; the login terminal's dialog"""
  from slurp.transfer import endpoints as E, model as M
  src, dst = xfer_tree("webview")
  lab = next(c for c in app.clusters if c.destination)
  local = next(c for c in app.clusters if not c.destination)
  ref = lambda c, **more: {"endpoint": E.tab_id(c), "name": c.name, "tab": M.tab_ref(c), **more}
  t = M.Transfer(M.new_id(), "web view", ref(lab, paths=[src]), ref(local, path=dst), route="relay", runs_on="slurp",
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
    response = await browser.run(lambda: page.goto(f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}"))
    check("the browser opens the web UI on the lab's tab (logged in)", response is not None and response.status == 200
          and "● SSH" in await row(browser, page, "lab", "● SSH"))
    await browser.run(lambda: page.get_by_role("tab").first.click())
    await browser.run(lambda: page.get_by_role("link", name="web view").click())
    part = lambda name: page.get_by_test_id(name).filter(visible=True)
    button = lambda name: page.get_by_role("button", name=name).filter(visible=True)
    check("its subtab: its state in big", await visible(browser, lambda: part("transfer-status").get_by_text("NOT STARTED"))
          and await visible(browser, lambda: part("transfer-status").get_by_text("Run now starts it")))
    check("…the cards of its endpoints, as they are now (the details came with the subtab shown)",
          await shows(browser, page, "lab (ssh (cluster tab))") and await shows(browser, page, "Local (slurp's machine)")
          and await visible(browser, lambda: page.get_by_text("Source", exact=True).filter(visible=True).first))
    check("…its flow as a picture, the route under it", await visible(browser, lambda: page.get_by_test_id(FLOW).filter(visible=True).locator("svg"))
          and await visible(browser, lambda: part("transfer-route").get_by_text(M.ROUTES["relay"])))
    check("…in sync? and its buttons: Run now, no Pause, no Continue", await visible(browser, lambda: part("transfer-sync").get_by_text("in sync?"))
          and await visible(browser, lambda: button("Run now")) and await browser.run(lambda: button("Pause").count()) == 0
          and await browser.run(lambda: button("Continue").count()) == 0)
    check("…Runs: never ran yet, disabled", await browser.run(lambda: button("never ran yet").is_disabled()))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_transfer_view-{BROWSER}.png"), full_page=True))
    await browser.run(lambda: button("Run now").click())
    check("Run now of its subtab: the app runs it through the relay, done", await until(pilot, lambda: t.state == "done", 90),
          (t.state, t.message, t.log[-4:]))
    check("…the files are on this machine", same_tree(src, os.path.join(dst, "src")))
    check("…its subtab follows: DONE, in sync as of the run, its log", await visible(browser, lambda: part("transfer-status").get_by_text("DONE"))
          and await visible(browser, lambda: part("transfer-sync").get_by_text("in sync", exact=False).first)
          and await shows(browser, page, "run started"))
    # ---- its runs, one run, back
    runs = lambda: page.get_by_role("button").filter(has_text="ran 1 time").filter(visible=True)
    check("…Runs: ran 1 time", await visible(browser, runs))
    await browser.run(lambda: runs().click())
    check("a click on it: the list of its runs in the subtab, its details gone", await visible(browser, lambda: part("runs-title").get_by_text("a click: the details of a run"))
          and await browser.run(lambda: part("transfer-status").count()) == 0)
    entry = lambda: page.get_by_role("row").filter(has_text="rsync · relay · in slurp").filter(visible=True)
    check("…the run: how it ended, its route", await visible(browser, lambda: entry().get_by_text("done", exact=True)))
    await browser.run(lambda: entry().click())
    check("a click on the run: its details", await visible(browser, lambda: part("run-head").get_by_text("Run 1 of web view"))
          and await shows(browser, page, "rsync's statistics") and await shows(browser, page, "files copied"))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_transfer_run-{BROWSER}.png"), full_page=True))
    await browser.run(lambda: button("← Back").click())
    check("← Back: the list of its runs", await visible(browser, lambda: part("runs-title")))
    await browser.run(lambda: button("← Back").click())
    check("← Back: the transfer", await visible(browser, lambda: part("transfer-status").get_by_text("DONE")))
    # ---- a path: in the tab of its cluster
    await browser.run(lambda: page.get_by_text(src, exact=True).filter(visible=True).first.click())
    check("a click on its source's path: this browser shows the lab's tab, the folder in a directory view",
          await visible(browser, lambda: page.get_by_test_id("dir-status").filter(visible=True))
          and "● SSH" in await browser.run(lambda: page.get_by_test_id("connection").inner_text())
          and await visible(browser, lambda: page.get_by_role("row").filter(has_text="b.txt").filter(visible=True).first))
    check("…the terminal stayed where it was", app.cluster is shown and app.current_mode == mode and not app.in_transfers,
          (app.cluster.name, app.current_mode))
    # ---- the login terminal's dialog: xterm.js in a dialog
    terminal, got = await login_dialog(app)
    dialog = lambda: page.get_by_role("dialog").filter(has_text="Log in from lab to jedi")
    check("the login terminal: a dialog with a terminal, the login runs", await visible(browser, dialog)
          and await visible(browser, lambda: dialog().get_by_test_id("login-status").get_by_text("logging in"))
          and await visible(browser, lambda: dialog().locator(".xterm")))
    await browser.run(lambda: dialog().locator(".xterm").click())
    await browser.run(lambda: page.keyboard.press("Escape"))
    ok = await until(pilot, lambda: b"\x1b" in got, 10)
    check("Esc goes to the terminal; the dialog stays open", ok and await browser.run(lambda: dialog().is_visible()) and not terminal.over, got)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_transfer_login-{BROWSER}.png")))
    await browser.run(lambda: page.mouse.click(5, 5))
    await pilot.pause(0.5)
    check("a click beside it: it stays open", await browser.run(lambda: dialog().is_visible()) and not terminal.over)
    await browser.run(lambda: dialog().locator(".xterm").click()) # (the click beside it took the keys: back to the terminal)
    await browser.run(lambda: page.keyboard.press("Backspace"))
    await browser.run(lambda: page.keyboard.type("secret"))
    await browser.run(lambda: page.keyboard.press("Enter"))
    check("the keys go to the login: answered, connected", await visible(browser, lambda: dialog().get_by_text("✓ connected"), 10000)
          or terminal.over, (got, terminal.pty.code))
    ok = await until(pilot, lambda: terminal.over, 10)
    async def closed():
      from playwright.async_api import expect
      try:
        await expect(dialog()).to_be_hidden(timeout=10000)
        return True
      except AssertionError:
        return False
    check("…and the dialog closes itself", ok and terminal.pty.code == 0 and await browser.run(closed), (terminal.over, terminal.pty.code))
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_transfer_view")
    browser.stop()
    await to_job_list(app, pilot) # (the Web dialog closed without a link: the web view stops)
    await until(pilot, lambda: not app.webui.running and app.web_port is None, 15)
    holder.detach_app()
    holder.stop()
    if app.transfers.get(t.id) is not None:
      await until(pilot, lambda: not t.active, 30)
      app.transfers.delete_transfer(t.id)
