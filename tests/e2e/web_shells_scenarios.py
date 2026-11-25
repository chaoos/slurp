"""A browser's own shells in the web UI, in a real browser (Playwright) against the lab: scenarios t_web_shell_* run in
the logged-in app of a UI session (ui_scenarios.UISession), with a session holder of the test's
(browserkit.HolderThread) and a web link whose token the browser opens the web UI with (the holder's port on this
machine: the way to it is the web link tests' part, web_scenarios.py). BROWSER: the browser of the test (--browser).
Every check that the browser shows something waits for it (Playwright's expect): no fixed pauses."""
import asyncio
import os
import re

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from slurp.config import update_config
from slurp.ui.screens.links import LinkScreen, LinkSetupScreen
from web_scenarios import open_page, row, shows, to_job_list

BROWSER = "chromium"


def shells(app):
  """The browsers' shells of the app's web UI"""
  return [s for tab in list(app.webui.server.shells.tabs.values()) for s in list(tab.items)] if app.webui.server else []


async def web_link(app, pilot, holder):
  """W, a web link through the lab's relay -> the link (None: none)"""
  await pilot.press("W")
  if not await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20):
    return None
  scr = app.screen
  scr.query_one("#setup-relay-custom").value = True
  scr.query_one("#setup-relay").value = "lab-relay"
  await pilot.pause(0.2)
  await pilot.click("#setup-create")
  if not await until(pilot, lambda: isinstance(app.screen, LinkScreen), 15):
    return None
  link = app.screen.link
  ok = await until(pilot, lambda: link.ready() and link.id in holder.holder.web_links, 20)
  await pilot.press("escape")
  await pilot.pause(0.3)
  return link if ok else None


async def t_web_shell(app, pilot):
  """M1: a browser's own shell through the holder: Shell on the cluster, In slurp: the lab's login shell in the page's
  terminal (xterm.js); echo hi there shows hi; a reload of the same browser tab gets it back (its subtab, its output,
  the same process); slurp's terminal has no such shell; the web link revoked: the page says the session ended and the
  shell's process ends"""
  import linkkit
  linkkit.configure(uis.HERE)
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start) # (first: as in web_scenarios.t_web_link)
  holder = HolderThread().start()
  holder.attach_app()
  try:
    await until(pilot, lambda: app.cluster.loader is None, 30)
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder)
    check("a web link (W, through the lab's relay), its own token", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    base = f"http://127.0.0.1:{holder.holder.web[1]}"
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, f"{base}/?token={link.web_token}")
    check("the browser opens the web UI with the link's token", status == 200 and "healthy" in await row(browser, page, "lab", "healthy"), status)
    async def open_shell():
      from playwright.async_api import expect
      await page.get_by_role("button", name="Shell on the cluster").filter(visible=True).click()
      await expect(page.get_by_text(re.compile(r"^Shell on \S*lab$"))).to_be_visible(timeout=10000) # (asked where, as the TUI)
      await page.get_by_role("button", name="In slurp").click()
      term = page.get_by_test_id("shell").filter(visible=True)
      try:
        await expect(term).to_contain_text("(cluster)", timeout=30000) # (the lab's prompt)
      except AssertionError:
        return False
      await term.click()
      await page.keyboard.type("echo hi")
      await page.keyboard.press("Enter")
      await page.keyboard.type("echo hi-$((6*7))")
      await page.keyboard.press("Enter")
      try:
        await expect(term).to_contain_text("hi-42", timeout=20000)
      except AssertionError:
        return False
      return True
    ok = await browser.run(open_shell)
    check("Shell on the cluster, In slurp: the lab's shell in the page's terminal; echo hi there shows hi", ok)
    lines = await browser.run(lambda: page.get_by_test_id("shell").filter(visible=True).inner_text())
    check("…a line of its own: hi", "hi" in [line.strip() for line in lines.splitlines()], lines[-300:])
    tab = await browser.run(lambda: page.get_by_role("tab", name="shell on").first.inner_text())
    check("…in a subtab of this browser's, beside the job list", "shell on" in tab and "lab" in tab, tab)
    found = shells(app)
    proc = found[0].pty.proc if found and found[0].pty else None
    check("…its own process in the app (one shell), over the tab's connection (ssh -S, -tt)", len(found) == 1 and proc is not None
          and proc.poll() is None and found[0].pty.argv[:2] == ["ssh", "-S"] and "-tt" in found[0].pty.argv, found and found[0].pty.argv)
    check("slurp's terminal has no such shell (a browser's are its own)", not any(v.kind == "shell" for c in app.clusters for v in c.view.views))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_shell-{BROWSER}.png")))
    await browser.run(lambda: page.reload())
    async def back():
      from playwright.async_api import expect
      term = page.get_by_test_id("shell").filter(visible=True)
      try:
        await expect(term).to_contain_text("hi-42", timeout=20000)
      except AssertionError:
        return False
      await term.click()
      await page.keyboard.type("echo back-$((5*11))")
      await page.keyboard.press("Enter")
      try:
        await expect(term).to_contain_text("back-55", timeout=20000)
      except AssertionError:
        return False
      return True
    ok = await browser.run(back)
    check("a reload of the same browser tab gets it back: its subtab shown, its output, then live again", ok)
    check("…the same shell, the same process", shells(app) == found and proc.poll() is None, shells(app))
    app.link_manager.revoke(link)
    ended = await shows(browser, page, "Session ended.")
    ok = await until(pilot, lambda: proc.poll() is not None and not shells(app), 15)
    check("Revoke: the page says the session ended, and the shell that came through the link ends (its process too)", ended and ok,
          (ended, proc.poll(), shells(app)))
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_shell")
    browser.stop()
    for l in [l for l in app.link_manager.links if l.kind == "web"]: # (the tests after this one count the links)
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
    update_config(link_relay_web=None, link_relay_custom=None)
