"""The SSH form of the web UI, in a real browser (Playwright) through the session holder, against the lab's sshd: + in
the header → the form of a new tab: the full settings (its key found with Browse…: names of the machine slurp runs on),
a port that is none refused in the form, Test: the check in a terminal of the page, which asks for the key's passphrase
(typed there; Esc does not close it), Add: the tab logs in in the browser that asked (the passphrase again, in its
login), its job list; slurp's terminal keeps its own tab. Then its SSH settings from the Endpoints' Edit…: what applies,
a refused save (a port that is none; settings saved in slurp's terminal meanwhile), and a save that every view hears
of. The passphrase is nowhere in the page. Run in the logged-in app of a UI session (ui_scenarios.UISession), as
web_link_setup_scenarios.py's."""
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
from web_scenarios import open_page, row, shows, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"
PASSPHRASE = "pw123" # (of the lab's user key)


async def t_web_sshform(app, pilot):
  """M5 stage 1, part A, as far as a browser's own part goes (the rest: tests/web/test_sshform_page.py,
  test_sshform_site.py, test_sshform_check.py with NiceGUI's simulated browser)"""
  failed_before = len(uis.CURRENT.failed)
  port = re.search(r"Port (\d+)", open(os.path.join(uis.LAB, "ssh_config")).read())[1]
  user, userkey = getpass.getuser(), os.path.join(uis.LAB, "userkey")
  known = f"UserKnownHostsFile={os.path.join(uis.LAB, 'known_hosts')}"
  name = f"{user}@127.0.0.1:{port}"
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  added = lambda: [c for c in app.clusters if c.name == name]
  try:
    await to_job_list(app, pilot)
    tui_tab, before = app.cluster, len(app.clusters)
    link = await web_link(app, pilot, holder) # (the web link the browser comes through: made in slurp's terminal)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    if link is None:
      return
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}")
    check("the browser opens the web UI with its token, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    dialog = lambda text: page.get_by_role("dialog").filter(has_text=text).filter(visible=True)
    async def held():
      html = await page.content()
      values = await page.evaluate("() => [...document.querySelectorAll('input, textarea')].map(e => e.value).join('\\n')")
      return html + values

    # ---- + in the header: the form of a new tab
    await browser.run(lambda: page.get_by_test_id("tab-add").click())
    form = lambda: dialog(SF.NEW_TITLE)
    field = lambda label: form().get_by_label(label, exact=True)
    said = lambda: form().get_by_test_id("ssh-form-result")
    press = lambda label: browser.run(lambda: form().get_by_role("button", name=label, exact=True).click())
    check("+: the form of a new tab, as the terminal's: the name, the destination with the hint of ~/.ssh/config, the full settings folded",
          await visible(browser, form) and await visible(browser, lambda: field("Name")) and await visible(browser, lambda: field("SSH destination"))
          and await visible(browser, lambda: form().get_by_text("The best way: an entry of ~/.ssh/config"))
          and await browser.run(lambda: field("Host").filter(visible=True).count()) == 0)
    check("…From a site: none chosen, Choose…", await visible(browser, lambda: form().get_by_text(SF.NO_SITE))
          and await visible(browser, lambda: form().get_by_role("button", name="Choose…")))
    await browser.run(lambda: form().get_by_text(SF.FULL_TITLE).click())
    check("a click on the full settings unfolds them", await visible(browser, lambda: field("Host")) and await visible(browser, lambda: field("Identity files")))
    async def fill():
      await field("Host").fill("127.0.0.1")
      await field("Port").fill("no port")
      await field("User").fill(user)
      await field("Identity files").fill(os.path.join(uis.LAB, "no-such-key"))
      await form().locator("textarea").fill(known + "\nServerAliveInterval=5")
    await browser.run(fill)
    check("an identity file that is not on the machine slurp runs on: marked red, with what is wrong below it",
          await visible(browser, lambda: form().locator('[data-mark="missing"]')) and await visible(browser, lambda: form().get_by_test_id("ssh-hint-identities").get_by_text(
            "no-such-key does not exist on the machine slurp runs on")))
    # ---- Browse…: names of the machine slurp runs on
    await press("Browse…")
    files = lambda: dialog(SF.BROWSE_TITLE)
    check("Browse…: the directory of the file typed, on the machine slurp runs on: its names", await visible(browser, files)
          and await visible(browser, lambda: files().get_by_role("cell", name="userkey", exact=True)) and await visible(browser, lambda: files().get_by_role("cell", name="userkey.pub", exact=True)))
    await browser.run(lambda: files().get_by_role("cell", name="userkey", exact=True).click())
    await browser.run(lambda: files().get_by_role("button", name="Choose").click())
    check("…a click on the key, Choose: the field has it (in place of the one that is not there); its mark is gone", await absent(browser, files)
          and await browser.run(lambda: value_is(field("Identity files"), SF.short(userkey)))
          and await absent(browser, lambda: form().locator('[data-mark="missing"]')), await browser.run(lambda: field("Identity files").input_value()))
    # ---- a refused Add
    await press("Add")
    check("Add with a port that is none: refused in the form, which stays open as typed; no tab", await visible(browser, lambda: said().get_by_text("the port no port is no port number"))
          and await browser.run(lambda: field("Host").input_value()) == "127.0.0.1" and len(app.clusters) == before, len(app.clusters))
    await browser.run(lambda: field("Port").fill(port))
    # ---- Test: the check in a terminal of the page
    await press("Test")
    test = lambda: dialog(f"Check of the connection to {name}")
    rows = lambda: test().locator(".xterm-rows")
    check("Test: the check in a dialog with a terminal, as the login goes: it asks for the key's passphrase", await visible(browser, test)
          and await contains(browser, rows, "passphrase", 60000) and await visible(browser, lambda: test().get_by_test_id("ssh-check-status").get_by_text("running · answer what it asks in the terminal")))
    check("…no note of Cloudflare (the page came through an SSH web link)", await browser.run(lambda: test().get_by_test_id("cloudflare-note").count()) == 0)
    async def type_passphrase(box):
      await box().locator(".xterm").filter(visible=True).first.click()
      await page.keyboard.type(PASSPHRASE)
      await page.keyboard.press("Enter")
    await asyncio.sleep(0.8) # (after the prompt: ssh flushes what was typed before it)
    await browser.run(lambda: type_passphrase(test))
    ok = await scrolled(browser, lambda: test().locator(".xterm"), "works: the login works", 60)
    text = await browser.run(lambda: buffer(test().locator(".xterm")))
    check("the passphrase typed in the terminal: the login works, said with what was checked (above ssh's log: the terminal scrolls back)", ok
          and "1. what needs no login" in text and f"port {port} answers" in text and "slurp-check: logged in" in text and "✔ works: the login works" in text, text[-600:])
    check("…done: the dialog stays for its findings", await visible(browser, lambda: test().get_by_test_id("ssh-check-status").get_by_text("done · Again checks once more, Close closes")))
    await browser.run(lambda: test().locator(".xterm").first.click())
    await browser.run(lambda: page.keyboard.press("Escape"))
    await asyncio.sleep(0.5)
    check("…Esc does not close it (it is the terminal's)", await browser.run(lambda: test().count()) == 1)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_sshform_check-{BROWSER}.png")))
    text = await browser.run(held)
    check("…the passphrase is nowhere in the page", PASSPHRASE not in text)
    await browser.run(lambda: test().get_by_role("button", name="Close").click())
    check("Close: back in the form, as typed", await absent(browser, test) and await browser.run(lambda: field("Host").input_value()) == "127.0.0.1")
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_sshform-{BROWSER}.png")))
    # ---- Add: the tab, its login in the browser
    await press("Add")
    ok = await until(pilot, lambda: len(added()) == 1, 20)
    cluster = added()[0] if ok else None
    check("Add: the app adds the tab with those settings", ok and cluster.ssh == {"host": "127.0.0.1", "user": user, "port": port, "identities": [SF.short(userkey)],
                                                                                 "options": [known, "ServerAliveInterval=5"]}, cluster and cluster.ssh)
    if cluster is None:
      return
    check("…the form closed; slurp's terminal keeps showing its own tab", await absent(browser, form) and app.cluster is tui_tab, app.cluster.name)
    check("…said to every view, with the web link the browser came through", await shows(browser, page, f"tab {name} added from a browser (through web link {link.id})")
          and any(f"tab {name} added from a browser (through web link {link.id})" in m for _, m in uis.notes(app)), uis.notes(app)[-3:])
    login = lambda: page.locator(".xterm-rows").filter(visible=True).first
    check("…the browser that asked shows the new tab, with its login at once: it asks for the passphrase",
          await visible(browser, lambda: page.get_by_role("tab", selected=True).filter(has_text=name)) and await contains(browser, login, "passphrase", 60000))
    await asyncio.sleep(0.8)
    await browser.run(lambda: type_passphrase(lambda: page))
    ok = await until(pilot, lambda: cluster.connection is not None and cluster.connection.ready and cluster.loaded, 60)
    check("typed in the browser: the tab logs in, its job list loads", ok, (cluster.connection and cluster.connection.state, cluster.loaded))
    check("…and the browser shows it", await shows(browser, page, "run39"))

    # ---- its SSH settings: Transfers → Endpoints → Edit…
    await browser.run(lambda: page.get_by_role("tab").first.click())
    await browser.run(lambda: page.get_by_role("tab", name="Endpoints").click())
    await browser.run(lambda: page.get_by_role("row").filter(has_text=name).filter(visible=True).first.locator("td").nth(2).click()) # (its kind: its name is a link)
    async def edit():
      await page.get_by_role("button", name=re.compile("Edit…")).filter(visible=True).click()
    await browser.run(edit)
    form = lambda: dialog(SF.title(name))
    check("Edit… of the tab's row in the Endpoints: its SSH settings, the full ones unfolded and filled in; Save, no From a site", await visible(browser, form)
          and await browser.run(lambda: field("Host").input_value()) == "127.0.0.1" and await browser.run(lambda: field("Port").input_value()) == port
          and await browser.run(lambda: form().locator("textarea").input_value()) == known + "\nServerAliveInterval=5"
          and await visible(browser, lambda: form().get_by_role("button", name="Save", exact=True)) and await browser.run(lambda: form().get_by_text(SF.SITE_LABEL).count()) == 0)
    config = lambda: form().get_by_test_id("ssh-config")
    check("…what applies on the machine slurp runs on: what ssh makes of it all", await visible(browser, lambda: form().get_by_text("What applies on the machine slurp runs on"))
          and await contains(browser, config, f"{user}@127.0.0.1 port {port}", 20000))
    await browser.run(lambda: field("Port").fill("1x"))
    await press("Save")
    check("Save with a port that is none: refused in the form, which stays; the tab as it was", await visible(browser, lambda: said().get_by_text("the port 1x is no port number"))
          and cluster.ssh["port"] == port, cluster.ssh)
    await browser.run(lambda: field("Port").fill(port))
    app.apply_ssh_settings(cluster, {"ssh": dict(cluster.ssh), "pre_login": "true"}) # (saved in slurp's terminal meanwhile)
    await pilot.pause(0.3)
    await browser.run(lambda: field("Run before login").fill("echo from-the-browser"))
    await press("Save")
    check("its settings were saved in slurp's terminal since the form opened: Save is refused (changed meanwhile), the form stays with what was typed; nothing saved",
          await visible(browser, lambda: said().get_by_text(f"the SSH settings of {name} were changed meanwhile")) and cluster.pre_login == "true"
          and await browser.run(lambda: field("Run before login").input_value()) == "echo from-the-browser", cluster.pre_login)
    await press("Cancel")
    check("Cancel closes it", await absent(browser, form))
    await browser.run(edit)
    check("opened again: what slurp's terminal saved", await visible(browser, form) and await browser.run(lambda: value_is(field("Run before login"), "true")))
    async def change():
      await field("Run before login").fill("echo from-the-browser")
      await form().get_by_role("checkbox").click()
    await browser.run(change)
    await press("Save")
    ok = await until(pilot, lambda: cluster.pre_login == "echo from-the-browser" and cluster.pre_login_fallback, 20)
    check("Save: the tab takes them (the command before the login, only when the login fails without it); the form closes", ok and await absent(browser, form)
          and cluster.ssh["port"] == port, (cluster.pre_login, cluster.pre_login_fallback))
    told = f"the SSH settings of the tab {name} were changed from a browser (through web link {link.id}): Run before login: echo from-the-browser (only when the login fails without it)"
    check("…every view hears what changed, the command typed in the browser too, and who did it", await shows(browser, page, told)
          and any(told in m for _, m in uis.notes(app)), uis.notes(app)[-3:])
    from slurp.config import load_config
    tabs = load_config().get("tabs") or []
    check("…kept for the next start", any(t.get("pre_login") == "echo from-the-browser" for t in tabs), tabs)
    text = await browser.run(held)
    check("the passphrase is nowhere in the page", PASSPHRASE not in text)
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_sshform")
    browser.stop()
    for cluster in added():
      app.close_cluster(cluster)
    for l in list(app.link_manager.links): # (the tests after this one count the links)
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()


async def contains(browser, locator_fn, text, timeout=20000):
  """The element has the text, waited for"""
  from playwright.async_api import expect
  async def look():
    try:
      await expect(locator_fn().first).to_contain_text(text, timeout=timeout)
      return True
    except AssertionError:
      return False
  return await browser.run(look)

async def value_is(locator, text, timeout=10000):
  """(in the browser's thread) The field has that value, waited for"""
  from playwright.async_api import expect
  try:
    await expect(locator).to_have_value(text, timeout=timeout)
    return True
  except AssertionError:
    return False

async def buffer(locator):
  """(in the browser's thread) All the text of a terminal of the page (xterm.js), with what scrolled away"""
  return await locator.first.evaluate("""el => { const b = getElement(el.closest('[id^="ng-"]')).terminal.buffer.active;
    const out = []; for (let i = 0; i < b.length; i++) out.push(b.getLine(i).translateToString(true)); return out.join("\\n"); }""")

async def scrolled(browser, locator_fn, text, seconds=30):
  """The terminal has the text (shown, or scrolled away), waited for"""
  for _ in range(int(seconds / 0.5)):
    if text in await browser.run(lambda: buffer(locator_fn())):
      return True
    await asyncio.sleep(0.5)
  return False
