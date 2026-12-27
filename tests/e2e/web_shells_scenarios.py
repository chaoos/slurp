"""A browser's own shells in the web UI, in a real browser (Playwright) against the lab: scenarios t_web_shell_* run in
the logged-in app of a UI session (ui_scenarios.UISession), with a session holder of the test's
(browserkit.HolderThread) and a web link whose token the browser opens the web UI with (the holder's port on this
machine: the way to it is the web link tests' part, web_scenarios.py); t_web_shell_on_a_phone: the same in a phone's browser
(its size, a finger), in every run. BROWSER: the browser of the test (--browser).
Every check that the browser shows something waits for it (Playwright's expect): no fixed pauses."""
import asyncio
import os
import re
import shutil
from contextlib import asynccontextmanager

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import KEYBOARD, BrowserThread, HolderThread
from slurp.config import update_config
from slurp.ui.screens.links import LinkScreen, LinkSetupScreen
from web_scenarios import open_page, row, shows, tab_action, to_job_list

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


@asynccontextmanager
async def web_ui(app, pilot, label, **options):
  """The web UI in a new browser (options: BrowserThread.context's), opened with a web link's token -> (browser, its context,
  the page, the link), None: no link (said); all of it ended after it"""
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
      yield None
      return
    base = f"http://127.0.0.1:{holder.holder.web[1]}"
    ctx = await browser.context(**options)
    page, status = await open_page(browser, ctx, f"{base}/?token={link.web_token}")
    check("the browser opens the web UI with the link's token", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    yield browser, ctx, page, link
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label=label)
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


async def t_web_shell(app, pilot):
  """M1: a browser's own shell through the holder: Shell on the cluster, In slurp: the lab's login shell in the page's
  terminal (xterm.js); echo hi there shows hi; a reload of the same browser tab gets it back (its subtab, its output,
  the same process); slurp's terminal has no such shell; the web link revoked: the page says the session ended and the
  shell's process ends"""
  async with web_ui(app, pilot, "web_shell") as opened:
    if opened is None:
      return
    browser, ctx, page, link = opened
    async def open_shell():
      from playwright.async_api import expect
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
    await tab_action(browser, page, "shell")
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


async def t_web_shell_on_a_phone(app, pilot):
  """A shell at a phone's size, by finger: a tap for the keyboard, Tab, ^C and Esc of the bar under the terminal, vi, a finger
  that scrolls back, the terminal over the keyboard, Android's keyboard, which changes the terminal's field and presses no key"""
  from playwright.async_api import expect
  async with web_ui(app, pilot, "web_shell_phone", phone=True) as opened:
    if opened is None:
      return
    browser, ctx, page, link = opened
    await browser.run(lambda: page.evaluate(KEYBOARD))
    await tab_action(browser, page, "shell")
    await browser.run(lambda: page.get_by_role("button", name="In slurp").tap())
    term = page.get_by_test_id("shell").filter(visible=True)
    bar = page.get_by_test_id("keys").filter(visible=True)
    has = lambda text, timeout=20000: browser.run(lambda: expect(term).to_contain_text(text, timeout=timeout))
    async def shown(text):
      try:
        await has(text)
        return True
      except AssertionError:
        return False
    async def typed(text):
      await browser.run(lambda: page.keyboard.type(text))
    async def key(name):
      await browser.run(lambda: bar.locator(f'[data-key="{name}"]').tap())
    focused = lambda: browser.run(lambda: page.evaluate("!!document.activeElement.closest('.xterm')"))
    picture = lambda name: browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_shell_phone{name}-{BROWSER}.png")))
    check("a shell on a phone: the lab's prompt", await shown("(cluster)"))
    check("…the keyboard does not come by itself (the terminal has no focus)", not await focused())
    check("…the page is not wider than the phone, the terminal and its keys are on the screen", await browser.run(lambda: page.evaluate(
      "document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.slurp-keys')].some((k) => k.offsetHeight > 0 && k.getBoundingClientRect().bottom <= innerHeight)")))
    line = await browser.run(lambda: page.get_by_text("the keys go to the shell").filter(visible=True).count())
    check("…no words of a mouse and a browser's keys over it", line == 0, line)
    await browser.run(lambda: term.tap())
    check("a tap: it takes the keys", await focused())
    await typed("touch zz-complete-me; echo made-$((6*7))\n")
    check("typed", await shown("made-42"))
    await typed("echo zz-comp")
    await key("tab")
    await typed("$((1+1))\n")
    check("Tab: the shell completes the name", await shown("zz-complete-me 2"))
    await typed("sleep 300\n")
    await asyncio.sleep(0.5)
    await key("^c")
    await typed("echo stopped-$((5*5))\n")
    check("^C: the command that runs is stopped", await shown("stopped-25"))
    await key("up")
    await typed(" again\n")
    check("↑: the line before, to edit", await shown("stopped-25 again"))
    if shutil.which("vi"): # (the lab's shell runs on this machine)
      await typed("vi zz-complete-me\n")
      await browser.run(lambda: page.wait_for_function("document.querySelector('[data-testid=shell] .xterm-rows').textContent.includes('~')", timeout=15000))
      await typed("isome text")
      check("vi: typed into it", await shown("some text"))
      await key("esc")
      await typed(":q!\n")
      await has("stopped-25 again") # (vi drops what is typed while it ends)
      await typed("echo left-$((3*3))\n")
      check("…Esc of the bar, :q!: left", await shown("left-9"))
    await picture("")
    await browser.run(lambda: page.evaluate("keyboard(380)"))
    await typed("seq 1 300\n")
    await has("300")
    box = await browser.run(lambda: bar.evaluate("(e) => { const r = e.parentElement.getBoundingClientRect(); return [r.top, r.bottom, !!document.elementFromPoint(100, 5).closest('.slurp-term')]; }"))
    check("with the keyboard: the terminal and its keys over all that is left of the page, the header too", box == [0, 844 - 380, True] or BROWSER != "chromium", box)
    await picture("-keyboard")
    if BROWSER == "chromium": # (a finger is sent through its protocol)
      touch = await browser.run(lambda: ctx.new_cdp_session(page))
      async def swipe():
        for i in range(12):
          await touch.send("Input.dispatchTouchEvent", {"type": "touchMove" if i else "touchStart", "touchPoints": [{"x": 200, "y": 60 + 25 * i}]})
          await page.wait_for_timeout(16)
        await touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
      await browser.run(swipe)
      lines = (await browser.run(lambda: term.inner_text())).split()
      check("a finger scrolls back", "300" not in lines and "270" in lines, lines[-30:])
    await browser.run(lambda: page.evaluate("keyboard(0)"))
    await browser.run(lambda: page.wait_for_function("!document.activeElement.closest('.xterm')"))
    await browser.run(lambda: term.tap())
    if BROWSER == "chromium": # (its protocol composes words: each letter, a backspace, a word that is taken back)
      async def android(kind, text="", back=0):
        async def change():
          await touch.send("Input.dispatchKeyEvent", {"type": "rawKeyDown", "windowsVirtualKeyCode": 229, "key": "Unidentified"})
          end = await page.evaluate("document.activeElement.value.length")
          if kind == "erase":
            await page.evaluate("document.execCommand('delete')")
          else:
            await touch.send("Input." + kind, {"text": text} if kind == "insertText" else {"text": text, "selectionStart": len(text), "selectionEnd": len(text),
                             **({"replacementStart": end - back, "replacementEnd": end} if back else {})})
          await touch.send("Input.dispatchKeyEvent", {"type": "keyUp", "windowsVirtualKeyCode": 229, "key": "Unidentified"})
        await browser.run(change)
      for text, back in (("e", 0), ("ecko", 0), ("ecko ", None), ("", None), ("eck", 4), ("ec", 0), ("echo", 0), ("echo ", None), ("mended", 0), ("mended-$((4*4))", None)):
        await android("erase" if not text else "insertText" if back is None else "imeSetComposition", text, back or 0)
      await typed("\n")
      check("Android's keyboard: a backspace over a space and into the word before it, which is corrected", await shown("mended-16"))
      await typed("read -r word; echo \"read-$((2*4))-$word\"\n")
      for text in ("\u314e", "\ud558", "\ud55c"): # (a syllable of Korean, each letter in the last one's place)
        await android("imeSetComposition", text)
      await android("insertText", "\ud55c")
      await typed("\n")
      check("…where the terminal itself edits the line (read): a backspace takes a whole letter", await shown("read-8-\ud55c"))
      if shutil.which("less"):
        await typed("seq 1 500 | less\n")
        await browser.run(lambda: page.wait_for_function("document.querySelector('[data-testid=shell] .xterm-rows').textContent.trim().endsWith(':')", timeout=15000))
        await android("imeSetComposition", "q")
        await has("mended-16") # (less gives the screen back)
        await android("insertText", " echo less-$((5+4))")
        await typed("\n")
        check("…q leaves less, without a space after it", await shown("less-9"))
    await typed("rm -f zz-complete-me; exit\n")
    check("exit: the shell's subtab goes", await until(pilot, lambda: not shells(app), 15), shells(app))
