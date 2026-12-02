"""A tab's whole course in the web UI, in a real browser (Playwright) through the session holder, against the lab: +
in the header → the SSH form → a tab to the lab's sshd added (full settings) → its login in the page (the lab's
passphrase typed there) → connected, its job list → its connection window → SSH settings… changed and saved over it →
Disconnect (the window stays) → Reconnect (the login in the page again) → a second browser has had the tab in its
header and the notices of every view all along, ✕ closes the tab there → the first page, which showed it, moves on to
the tab it showed before and is told who closed it. slurp's terminal keeps its own tab and hears it all; the app
agrees at each step. A screenshot of each main state goes to the lab's out directory. Run in the logged-in app of a
UI session (ui_scenarios.UISession), as web_link_setup_scenarios.py's."""
import asyncio
import getpass
import os
import re

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from slurp import sshform as SF
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, shows, to_job_list
from web_shells_scenarios import web_link
from web_sshform_scenarios import contains
from web_tabsbar_scenarios import shown_tab

BROWSER = "chromium"
PASSPHRASE = "pw123" # (of the lab's user key)
NAME = "flow"


async def t_web_tabs_flow(app, pilot):
  """M5 stage 1's parts in one course, as a user of the web UI goes through them (each part's own: test_web_sshform.py,
  test_web_tabsbar.py, test_web_connwindow.py; together with NiceGUI's simulated browser: tests/web/test_tabs_seams.py)"""
  failed_before = len(uis.CURRENT.failed)
  port = re.search(r"Port (\d+)", open(os.path.join(uis.LAB, "ssh_config")).read())[1]
  user, userkey = getpass.getuser(), os.path.join(uis.LAB, "userkey")
  known = f"UserKnownHostsFile={os.path.join(uis.LAB, 'known_hosts')}"
  await until(pilot, lambda: app.cluster.loader is None, 30)
  lab, before = app.cluster, list(app.clusters)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  added = lambda: [c for c in app.clusters if c.name == NAME]
  shot = lambda p, state: browser.run(lambda: p.screenshot(path=os.path.join(uis.OUT, f"web_tabs_flow_{state}-{BROWSER}.png")))
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder) # (the web link the browsers come through: made in slurp's terminal)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    url = f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}"
    page, status = await open_page(browser, await browser.context(), url)
    page2, status2 = await open_page(browser, await browser.context(), url)
    check("two browsers open the web UI, each on the lab's tab (the terminal's)", status == status2 == 200 and await shown_tab(browser, page, "lab")
          and await shown_tab(browser, page2, "lab"), (status, status2))
    dialog = lambda p, text: p.get_by_role("dialog").filter(has_text=text).filter(visible=True)
    tab = lambda p, name: p.locator('header [role="tab"]').filter(has_text=name)
    login = lambda: page.locator(".xterm-rows").filter(visible=True).first
    async def type_passphrase():
      await page.locator(".xterm").filter(visible=True).first.click()
      await page.keyboard.type(PASSPHRASE)
      await page.keyboard.press("Enter")

    # ---- + → the form → Add
    await browser.run(lambda: page.get_by_test_id("tab-add").click())
    form = lambda: dialog(page, SF.NEW_TITLE)
    field = lambda label: form().get_by_label(label, exact=True)
    check("+: the form of a new tab", await visible(browser, form))
    await browser.run(lambda: form().get_by_text(SF.FULL_TITLE).click())
    async def fill():
      await field("Name").fill(NAME)
      await field("Host").fill("127.0.0.1")
      await field("Port").fill(port)
      await field("User").fill(user)
      await field("Identity files").fill(userkey)
      await form().locator("textarea").fill(known)
    await browser.run(fill)
    await shot(page, "form")
    await browser.run(lambda: form().get_by_role("button", name="Add", exact=True).click())
    ok = await until(pilot, lambda: len(added()) == 1, 20)
    flow = added()[0] if ok else None
    check("Add: the app adds the tab with the settings typed; the form closes; slurp's terminal keeps showing its own tab", ok and await absent(browser, form)
          and flow.ssh == {"name": NAME, "host": "127.0.0.1", "user": user, "port": port, "identities": [userkey], "options": [known]} and app.cluster is lab,
          flow and flow.ssh)
    if flow is None:
      return
    told = f"tab {NAME} added from a browser (through web link {link.id})"
    check("…every view hears who added it: both browsers and slurp's terminal", await shows(browser, page, told) and await shows(browser, page2, told)
          and any(told in m for _, m in uis.notes(app)), uis.notes(app)[-3:])
    check("…the second browser has it in its header and keeps showing the lab's tab", await visible(browser, lambda: tab(page2, NAME)) and await shown_tab(browser, page2, "lab"))

    # ---- its login in the page that asked → connected
    check("the page that added it shows the tab, its login at once: it asks for the key's passphrase", await shown_tab(browser, page, NAME)
          and await contains(browser, login, "passphrase", 60000))
    await shot(page, "login")
    await asyncio.sleep(0.8) # (after the prompt: ssh flushes what was typed before it)
    await browser.run(type_passphrase)
    ok = await until(pilot, lambda: flow.connection is not None and flow.connection.ready and flow.loaded, 60)
    check("typed in the browser: the tab logs in, its job list loads, in the page too", ok and await shows(browser, page, "run39"),
          (flow.connection and flow.connection.state, flow.loaded))
    await shot(page, "connected")

    # ---- its connection window → SSH settings… → Save
    window = lambda: page.get_by_test_id("conn-window").filter(visible=True)
    rows = lambda: window().get_by_test_id("conn-rows")
    await browser.run(lambda: page.get_by_test_id("connection").click())
    check("a click on the header's words: the connection window of the tab, healthy, its rows the real session's", await visible(browser, window)
          and await contains(browser, lambda: window().get_by_test_id("conn-title"), f"Connection of the tab {NAME} · ssh {flow.destination} · ● healthy")
          and await contains(browser, rows, f"{flow.connection.user} on {flow.connection.hostname}"))
    await shot(page, "window")
    await browser.run(lambda: window().get_by_role("button", name="SSH settings…").click())
    form = lambda: dialog(page, SF.title(NAME))
    check("SSH settings…: the form of the tab's settings over the window, filled in", await visible(browser, form) and await visible(browser, window)
          and await browser.run(lambda: field("Port").input_value()) == port)
    async def change():
      await field("Run before login").fill("echo flow-before")
      await form().get_by_role("checkbox").click()
    await browser.run(change)
    await shot(page, "settings")
    await browser.run(lambda: form().get_by_role("button", name="Save", exact=True).click())
    ok = await until(pilot, lambda: flow.pre_login == "echo flow-before" and flow.pre_login_fallback, 20)
    check("Save: the app keeps the command before the login (only when the login fails without it); the form goes, the window stays and shows it", ok
          and await absent(browser, form) and await visible(browser, window) and await contains(browser, rows, "echo flow-before"), (flow.pre_login, flow.pre_login_fallback))
    told = (f"the SSH settings of the tab {NAME} were changed from a browser (through web link {link.id}): Run before login: echo flow-before "
            "(only when the login fails without it)")
    check("…every view hears what changed and who did it, the command too: both browsers and slurp's terminal", await shows(browser, page, told)
          and await shows(browser, page2, told) and any(told in m for _, m in uis.notes(app)), uis.notes(app)[-3:])

    # ---- Disconnect → Reconnect
    await browser.run(lambda: window().get_by_role("button", name="Disconnect").click())
    ok = await until(pilot, lambda: flow.connection.state == "closed" and not flow.connection.wanted, 15)
    check("Disconnect: the app ends the tab's session; the window stays and says so", ok and await contains(browser, lambda: window().get_by_test_id("conn-title"), "● disconnected"),
          flow.connection.state)
    said = f"{NAME}: disconnected from a browser (through web link {link.id})"
    check("…told to the views showing the tab, who did it: this page, and slurp's terminal (a browser did it)", await shows(browser, page, said)
          and any(said in m for _, m in uis.notes(app)), uis.notes(app)[-3:])
    check("…not to the second browser, which shows another tab", await browser.run(lambda: page2.get_by_text(said).count()) == 0)
    await shot(page, "disconnected")
    await browser.run(lambda: window().get_by_role("button", name="Reconnect").click())
    check("Reconnect: the window closes, the tab's login is in the page again, asking for the passphrase", await absent(browser, window)
          and await shown_tab(browser, page, NAME) and await contains(browser, login, "passphrase", 30000))
    said = f"reconnect asked from a browser (through web link {link.id})"
    check("…told to the views showing the tab", await shows(browser, page, said) and any(said in m for _, m in uis.notes(app)), uis.notes(app)[-3:])
    await asyncio.sleep(0.8)
    await browser.run(type_passphrase)
    ok = await until(pilot, lambda: flow.connection is not None and flow.connection.ready, 40)
    check("typed in the browser: the tab is logged in again; slurp's terminal still shows its own tab", ok and app.cluster is lab,
          (flow.connection and flow.connection.state, app.cluster.name))
    await shot(page, "reconnected")

    # ---- the second browser closes it
    await browser.run(lambda: tab(page2, NAME).get_by_test_id("tab-close").click())
    question = lambda: dialog(page2, f"Close the tab {NAME}?")
    check("✕ of the tab in the second browser: the terminal's question, which says that another page shows the tab", await visible(browser, question)
          and await visible(browser, lambda: question().get_by_text("1 other page of the web UI shows it")))
    await shot(page2, "close-question")
    await browser.run(lambda: question().get_by_role("button", name="Close tab").click())
    ok = await until(pilot, lambda: flow not in app.clusters, 15)
    check("Close tab: the app closes it; its session ends; slurp's terminal keeps the lab's tab", ok and app.clusters == before and app.cluster is lab
          and (flow.connection is None or not flow.connection.wanted), [c.name for c in app.clusters])
    told = f"tab {NAME} closed from a browser (through web link {link.id})"
    check("…the first page, which showed it, moves on to the tab it showed before, and hears who closed it", await absent(browser, lambda: tab(page, NAME))
          and await shown_tab(browser, page, "lab") and await shows(browser, page, told), told)
    check("…the second browser and slurp's terminal hear it too", await shows(browser, page2, told) and any(told in m for _, m in uis.notes(app)), uis.notes(app)[-3:])
    await shot(page, "closed")
    check("…the passphrase is nowhere in either page", PASSPHRASE not in await browser.run(page.content) and PASSPHRASE not in await browser.run(page2.content))
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_tabs_flow")
    browser.stop()
    for cluster in added():
      app.close_cluster(cluster)
    if lab in app.clusters and app.cluster is not lab:
      app.select_cluster(app.clusters.index(lab))
    await pilot.pause(0.3)
    for l in list(app.link_manager.links): # (the tests after this one count the links)
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
