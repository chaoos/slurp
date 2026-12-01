"""The list of links and the drive of the web UI, in a real browser (Playwright) through the session holder, against
the lab: a shell link made in slurp's terminal (the lab's relay) with the session of a real ssh; the header's control
says the terminal's footer's words, a click opens the list (the tab's drive, titled with where it mounts, the link's
row and its session's); the session's row chosen, Disconnect, its question: the user's ssh ends; Mount… → the window
Map a directory: a directory of the lab mounted by a real sshfs on the machine slurp runs on (read only, as
test_ui_drive.py's), said in the browser that asked, shown in the list and the header; Unmount from the browser. Run
in the logged-in app of a UI session (ui_scenarios.UISession), as web_scenarios.py's."""
import asyncio
import os
import shutil
import subprocess

import ui_scenarios as uis
from ui_scenarios import LinkClient, check, link_client_argv, menu, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import row, shows, to_job_list
from slurp.config import load_config, update_config
from slurp.ui.screens.links import LinkScreen, LinkSetupScreen, ShellChoiceScreen

BROWSER = "chromium"


async def t_web_link_list(app, pilot):
  """M4's list and drive, as far as a browser's own part goes (the rest: tests/web/test_link_list.py, test_web_drive.py
  with NiceGUI's simulated browser)"""
  from slurp.links import mounts
  failed_before = len(uis.CURRENT.failed)
  config_before = {key: load_config().get(key) for key in ("link_relay", "drive_mounts")}
  known = os.path.join(uis.HERE, "share", "web_list_known_hosts")
  if os.path.exists(known):
    os.unlink(known)
  mnt = os.path.join(uis.HERE, "share", "webdrivemnt")
  subprocess.run(["fusermount", "-u", mnt], capture_output=True)
  shutil.rmtree(mnt, ignore_errors=True)
  cluster = app.cluster
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  link = client = None
  try:
    await until(pilot, lambda: app.cluster.loader is None, 30)
    await to_job_list(app, pilot)
    app.show_view(None); await pilot.pause(0.2)
    # a shell link made in slurp's terminal, through the lab's relay; the user's ssh logs in
    await menu(app, pilot, "cluster_shell")
    await until(pilot, lambda: isinstance(app.screen, ShellChoiceScreen), 10)
    await pilot.click("#choice-own")
    await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 10)
    scr = app.screen
    scr.query_one("#setup-relay-custom").value = True
    scr.query_one("#setup-relay").value = "lab-relay"; await pilot.pause(0.3)
    await pilot.click("#setup-create")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkScreen) and app.screen.link.ready(), 30)
    link = app.screen.link if ok else None
    check("in slurp's terminal: a shell link through the lab's relay, ready", ok, getattr(link, "relay_state", None))
    client = LinkClient(link_client_argv(link, known), link.password)
    ok = await client.read_until(pilot, r"\(cluster\)", 30) and await until(pilot, lambda: len(link.live_sessions) == 1, 10)
    session = link.live_sessions[0] if ok else None
    check("…the user's ssh logs in: its session", ok, client.out[-200:])
    await to_job_list(app, pilot)
    await pilot.press("W")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20)
    h = holder.holder
    check("W: the web UI runs", ok and app.webui.running and h.web_ui is not None, (ok, app.webui.running))
    ctx = await browser.context()
    page = await browser.run(lambda: ctx.new_page())
    response = await browser.run(lambda: page.goto(f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}"))
    check("the browser opens the web UI on the lab's tab (logged in)", response is not None and response.status == 200
          and "● SSH" in await row(browser, page, "lab", "● SSH"))
    control = lambda: page.get_by_test_id("links")
    dialog = lambda text: page.get_by_role("dialog").filter(has_text=text).filter(visible=True)
    words = await browser.run(lambda: control().inner_text()) if await visible(browser, lambda: control().filter(has_text="1 session open")) else ""
    check("the header says what the terminal's footer says of the tab's links", "⇄ 1 link, 1 session open" in words, words)
    # the list
    await browser.run(lambda: control().click())
    found = lambda: dialog("Links: shells and drives from your own terminal, web views of this slurp")
    entry = lambda text: found().get_by_role("row").filter(has_text=text)
    check("a click on it: the list, with the link made in the terminal and its session under it",
          await visible(browser, found) and await visible(browser, lambda: entry(link.id).first)
          and await visible(browser, lambda: entry(f"└ {session.id}").filter(has_text="shell open")), link.id)
    import socket
    check("…the tab's drive first, titled with where it mounts: the machine slurp runs on; not mounted: Mount…",
          await visible(browser, lambda: found().get_by_text(f"Drive of lab · On the machine slurp runs on ({socket.gethostname()})"))
          and await visible(browser, lambda: found().get_by_role("button", name="Mount…")) and await visible(browser, lambda: found().get_by_text("not mounted (path")))
    check("…the first row (the link) is the one chosen: its note; Disconnect cannot be clicked",
          await visible(browser, lambda: found().get_by_test_id("links-note").get_by_text(f"Link {link.id}: shell"))
          and await browser.run(lambda: found().get_by_role("button", name="Disconnect").is_disabled()))
    async def secrets():
      html = await page.content()
      return link.password in html
    check("…the link's password is nowhere in the page", not await browser.run(secrets))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_link_list-{BROWSER}.png")))
    # Disconnect of the session
    await browser.run(lambda: entry(f"└ {session.id}").click())
    check("a click on the session's row chooses it: its note, Disconnect can be clicked",
          await visible(browser, lambda: found().get_by_test_id("links-note").get_by_text(f"Session {session.id} of link {link.id}"))
          and await browser.run(lambda: found().get_by_role("button", name="Disconnect").is_enabled()))
    await browser.run(lambda: found().get_by_role("button", name="Disconnect").click())
    question = lambda: dialog(f"Disconnect session {session.id}")
    check("Disconnect: the terminal's question; no warning (the page did not come through this link)",
          await visible(browser, lambda: question().get_by_text(f"End the shell of link {link.id}"))
          and await browser.run(lambda: question().get_by_text("may end this page").count()) == 0)
    await browser.run(lambda: question().get_by_role("button", name="Disconnect").click())
    ok = await until(pilot, lambda: session.ended is not None, 20)
    code = await client.wait(pilot, 15)
    check("…Disconnect: the app ends the session, the user's ssh is over", ok and code is not None, (session.ended, code))
    check("…the list follows: the session ended, Disconnect cannot be clicked any more; the header too",
          await absent(browser, question) and await visible(browser, lambda: entry(f"└ {session.id}").filter(has_text="shell ended"))
          and await browser.run(lambda: found().get_by_role("button", name="Disconnect").is_disabled())
          and await absent(browser, lambda: control().filter(has_text="session open")))
    # the drive: mounted from the browser, on the machine slurp runs on
    if mounts.available() is not None:
      check(f"(no drive in this lab: {mounts.available()}: Mount… was not tried)", True)
      return
    home = cluster.connection.home
    await browser.run(lambda: found().get_by_role("button", name="Mount…").click())
    window = lambda: dialog("Map a directory: lab")
    check("Mount…: the window Map a directory, over the list; it says where it mounts",
          await visible(browser, window) and await visible(browser, lambda: window().get_by_text(f"On the machine slurp runs on ({socket.gethostname()})"))
          and await visible(browser, lambda: window().get_by_text("On your own machine")))
    async def typed():
      remote = await window().get_by_test_id("drive-remote").input_value()
      await window().get_by_test_id("drive-path").fill(mnt)
      await window().get_by_role("switch").click()
      return remote
    remote = await browser.run(typed)
    check("…the directory: the login directory of the cluster at first", remote == home, (remote, home))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_drive_window-{BROWSER}.png")))
    await browser.run(lambda: window().get_by_role("button", name="Mount here").click())
    ok = await until(pilot, lambda: cluster.drive is not None and cluster.drive.state == "mounted", 30)
    drive = cluster.drive
    listing = await asyncio.get_running_loop().run_in_executor(None, lambda: sorted(os.listdir(mnt)) if ok else [])
    check("Mount here: a real sshfs through the tab's session: the login directory at the path typed in the browser, read only",
          ok and listing == sorted(os.listdir(home)) and drive.read_only and os.path.ismount(mnt),
          (drive.state if drive else None, drive.error if drive else None, drive.messages if drive else None))
    check("…how it went is told to the browser that asked", await shows(browser, page, f"drive mounted at {mnt}"))
    check("…the window: its state, Unmount in place of Mount here, the path not to change",
          await visible(browser, lambda: window().get_by_test_id("drive-state").get_by_text(f"mounted at {mnt}"))
          and await visible(browser, lambda: window().get_by_role("button", name="Unmount"))
          and await browser.run(lambda: window().get_by_role("button", name="Mount here").count()) == 0
          and await browser.run(lambda: window().get_by_test_id("drive-path").is_disabled()))
    await browser.run(lambda: window().get_by_role("button", name="Close").click())
    check("Close: the list under it shows the drive: where its files come from, Unmount, Remount, Force unmount; the header names it",
          await absent(browser, window) and await visible(browser, lambda: found().get_by_test_id("drive-rows").get_by_text(f"lab:{home}"))
          and await visible(browser, lambda: found().get_by_role("button", name="Remount")) and await visible(browser, lambda: found().get_by_role("button", name="Force unmount"))
          and await browser.run(lambda: found().get_by_role("button", name="Mount…").count()) == 0
          and await visible(browser, lambda: control().filter(has_text=f"⛁ {mnt}")))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_link_list_drive-{BROWSER}.png")))
    await browser.run(lambda: found().get_by_role("button", name="Unmount", exact=True).click())
    ok = await until(pilot, lambda: drive.state == "unmounted" and drive.proc is None, 20)
    check("Unmount in the browser: unmounted, sshfs ended; said in the browser, Mount… again",
          ok and not os.path.ismount(mnt) and await shows(browser, page, f"drive at {mnt} unmounted")
          and await visible(browser, lambda: found().get_by_role("button", name="Mount…")), drive.state)
    await browser.run(lambda: found().get_by_role("button", name="Close").click())
    check("Close closes the list", await absent(browser, found))
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_link_list")
    browser.stop()
    if cluster.drive is not None and cluster.drive.state != "unmounted":
      app.unmount_drive(cluster)
      await until(pilot, lambda: cluster.drive.state == "unmounted", 15)
    subprocess.run(["fusermount", "-u", mnt], capture_output=True)
    if link is not None:
      app.link_manager.revoke(link)
    await to_job_list(app, pilot) # (the Web dialog closed without a link: the web view stops)
    await until(pilot, lambda: not app.webui.running and app.web_port is None, 15)
    holder.detach_app()
    holder.stop()
    update_config(**config_before)
