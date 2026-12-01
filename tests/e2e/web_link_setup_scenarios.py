"""The setup of a link in the web UI, in a real browser (Playwright) through the session holder, against the lab: Shell
on the cluster → From your own terminal… → the setup (its relay rows, the box that follows them, typing a choice into
the custom field) → Create link: a shell link through the lab's relay, which a real ssh (the user's terminal) logs in
with; This slurp in your browser… of the header → a web link made in the browser, with a token of its own that opens
the web UI in another browser. Neither the password nor the token is in the page. Run in the logged-in app of a UI
session (ui_scenarios.UISession), as web_shells_scenarios.py's."""
import asyncio
import os
import re

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from slurp.config import load_config, update_config
from web_cancel_scenarios import visible
from web_endpoints_scenarios import absent
from web_scenarios import open_page, row, shows, to_job_list
from web_shells_scenarios import web_link

BROWSER = "chromium"


async def t_web_link_setup(app, pilot):
  """M4's setup of a link, as far as a browser's own part goes (the rest: tests/web/test_link_setup.py,
  test_link_setup_web.py with NiceGUI's simulated browser)"""
  failed_before = len(uis.CURRENT.failed)
  known = os.path.join(uis.HERE, "share", "web_setup_known_hosts")
  if os.path.exists(known):
    os.unlink(known)
  await until(pilot, lambda: app.cluster.loader is None, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  client = None
  try:
    await to_job_list(app, pilot)
    first = await web_link(app, pilot, holder) # (the web link the browser comes through: made in slurp's terminal)
    check("a web link made in slurp's terminal (through the lab's relay)", first is not None and first.web_token, first and first.relay_error)
    if first is None:
      return
    h = holder.holder
    base = f"http://127.0.0.1:{h.web[1]}"
    ctx = await browser.context()
    page, status = await open_page(browser, ctx, f"{base}/?token={first.web_token}")
    check("the browser opens the web UI with its token, on the lab's tab", status == 200 and "● SSH" in await row(browser, page, "lab", "● SSH"), status)
    dialog = lambda text: page.get_by_role("dialog").filter(has_text=text).filter(visible=True)
    made = lambda kind: [l for l in app.link_manager.links if l.kind == kind and l is not first]
    async def close_window(link):
      """The window of the link made (web/linkwindow.py), open in the setup's place after Create link: closed by its
      Close -> whether it was there"""
      window = dialog(f"Link {link.id}: {link.kind}")
      try:
        await window.first.wait_for(state="visible", timeout=10000)
      except Exception:
        return False
      await window.get_by_role("button", name="Close").click()
      await window.first.wait_for(state="hidden", timeout=5000)
      return True

    # ---- a shell from the user's own terminal
    await browser.run(lambda: page.get_by_role("button", name="Shell on the cluster").filter(visible=True).click())
    where = lambda: dialog("From your own terminal: slurp makes a one-time link")
    check("Shell on the cluster asks where: In slurp, or From your own terminal…", await visible(browser, where)
          and await browser.run(lambda: where().get_by_role("button", name="From your own terminal…").is_enabled()))
    await browser.run(lambda: where().get_by_role("button", name="From your own terminal…").click())
    setup = lambda: dialog("Shell from your own terminal: shell on")
    box = lambda: setup().get_by_test_id("link-setup-warning")
    radio = lambda name: setup().get_by_role("radio", name=re.compile(name))
    check("From your own terminal…: the setup of a link to the lab's shell; ssh-j.com chosen, what a public relay means in its box",
          await visible(browser, setup) and await browser.run(lambda: radio("^ssh-j.com").get_attribute("aria-checked")) == "true"
          and await visible(browser, lambda: box().get_by_text("a PUBLIC relay run by a third party")))
    check("…a third party's: the box says so by its border", await browser.run(lambda: box().get_attribute("data-public")) == "yes")
    await browser.run(lambda: radio("^direct").click())
    check("direct: Host and Port, the box says what direct needs (the machine slurp runs on)",
          await visible(browser, lambda: setup().get_by_label("Host", exact=True)) and await visible(browser, lambda: setup().get_by_label("Port", exact=True))
          and await visible(browser, lambda: box().get_by_text("Direct, no relay: your machine connects to")))
    await browser.run(lambda: setup().get_by_label("Port", exact=True).fill("no port"))
    await browser.run(lambda: setup().get_by_role("button", name="Create link").click())
    check("a port that is none: refused in the dialog, which stays open; no link",
          await visible(browser, lambda: setup().get_by_test_id("link-setup-result").get_by_text("the port no port is not a number")) and made("shell") == [])
    await browser.run(lambda: setup().get_by_label("Port", exact=True).fill(""))
    await browser.run(lambda: radio("^custom").click())
    relay = lambda: setup().get_by_label("Relay host", exact=True)
    check("custom: its field, and no field of direct", await visible(browser, relay) and await absent(browser, lambda: setup().get_by_label("Port", exact=True).filter(visible=True), 5000))
    await browser.run(lambda: relay().fill("serveo.net"))
    async def checked(name):
      from playwright.async_api import expect
      try:
        await expect(radio(name)).to_have_attribute("aria-checked", "true", timeout=10000)
        return True
      except AssertionError:
        return False
    check("typing serveo.net into it picks that choice", await browser.run(lambda: checked("^serveo.net")) and await visible(browser, lambda: box().get_by_text("serveo.net: a PUBLIC relay")))
    await browser.run(lambda: radio("^custom").click())
    await browser.run(lambda: relay().fill("lab-relay"))
    check("an own relay (the lab's): no third party", await visible(browser, lambda: box().get_by_text("Relay lab-relay: a plain OpenSSH jump host"))
          and await browser.run(lambda: box().get_attribute("data-public")) == "no")
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_link_setup-{BROWSER}.png")))
    await browser.run(lambda: setup().get_by_role("button", name="Create link").click())
    ok = await until(pilot, lambda: len(made("shell")) == 1, 20)
    link = made("shell")[0] if ok else None
    check("Create link: a shell link of the lab's tab through the lab's relay, once, with a password, made by the app",
          ok and link.tab == app.cluster.name and link.relay == "lab-relay" and link.uses == 1 and link.auth == "password" and bool(link.password),
          link and (link.tab, link.relay, link.uses, link.auth))
    if link is None:
      return
    check("…the setup closed", await absent(browser, setup))
    check("…said to every view, with the web link the browser came through", await shows(browser, page, f"made from a browser (through web link {first.id})")
          and any(f"link {link.id} " in m and f"made from a browser (through web link {first.id})" in m for _, m in uis.notes(app)), uis.notes(app)[-3:])
    check("…the relay is slurp's setting now (the terminal's next setup starts with it)", load_config().get("link_relay") == "lab-relay", load_config().get("link_relay"))
    check("…the link's window is open in the setup's place; Close closes it", await browser.run(lambda: close_window(link)))
    ok = await until(pilot, lambda: link.ready(), 20)
    check("…its relay gets ready", ok, (link.relay_state, link.relay_error))
    client = uis.LinkClient(uis.link_client_argv(link, known), link.password)
    ok = await client.read_until(pilot, r"\(cluster\)", 30)
    check("a real ssh with the link's command and password gets the login shell of the cluster", ok, client.out[-200:])
    client.send("echo $((6*7))\r")
    ok = await client.read_until(pilot, r"42\r\n", 10)
    check("…and runs commands there", ok and len(link.live_sessions) == 1, client.out[-120:])
    client.send("exit\r")
    code = await client.wait(pilot, 10)
    client = None
    check("…exit ends it; a link for one login takes no more", code is not None and await until(pilot, lambda: not link.live_sessions and not link.open(), 10), code)

    # ---- a web link, from the browser
    await browser.run(lambda: page.get_by_role("button", name="This slurp in your browser…").click())
    web = lambda: dialog("Remote web access: this slurp on")
    check("This slurp in your browser… (the header): the setup of a web link, in a browser's words",
          await visible(browser, web) and await visible(browser, lambda: web().get_by_test_id("link-setup-intro").get_by_text("slurp's web UI, as this page"))
          and await browser.run(lambda: web().get_by_text("this terminal").count()) == 0)
    wradio = lambda name: web().get_by_role("radio", name=re.compile(name))
    check("…it starts with the relay the terminal's web link used (slurp's setting), and offers Cloudflare",
          await browser.run(lambda: wradio("^custom").get_attribute("aria-checked")) == "true"
          and await browser.run(lambda: web().get_by_label("Relay host", exact=True).input_value()) == "lab-relay"
          and await browser.run(lambda: wradio("^Cloudflare").count()) == 1)
    await browser.run(lambda: web().get_by_role("button", name="Create link").click())
    ok = await until(pilot, lambda: len(made("web")) == 1 and made("web")[0].id in h.web_links, 30)
    second = made("web")[0] if made("web") else None
    check("Create link: a web link with a token of its own, known to the session holder", ok and second.web_token and second.web_token not in (first.web_token, h.web_token)
          and second.relay == "lab-relay", second and (second.relay, second.relay_error))
    if second is None:
      return
    check("…the setup closed; the web view runs on", await absent(browser, web) and app.webui.running)
    check("…said to every view as a web link made from a browser", await shows(browser, page, f"web link {second.id}")
          and any(f"web link {second.id} " in m and f"made from a browser (through web link {first.id})" in m for _, m in uis.notes(app)), uis.notes(app)[-3:])
    check("…its window is open in the setup's place; Close closes it", await browser.run(lambda: close_window(second)))
    async def held():
      html = await page.content()
      values = await page.evaluate("() => [...document.querySelectorAll('input, textarea')].map(e => e.value).join('\\n')")
      return html + values
    text = await browser.run(held)
    check("neither link's password nor the web link's token is in the page", link.password not in text and second.web_token not in text
          and (not second.password or second.password not in text))
    other = await browser.context()
    page2, status = await open_page(browser, other, f"{base}/?token={second.web_token}")
    check("another browser opens the web UI with the new link's token", status == 200 and "● SSH" in await row(browser, page2, "lab", "● SSH"), status)
    ok = await until(pilot, lambda: second.id in app.webui.server.pages.values(), 10)
    check("…its page came through that link", ok, list(app.webui.server.pages.values()))
  finally:
    if client is not None:
      client.send("exit\r")
      await client.wait(pilot, 5)
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_link_setup")
    browser.stop()
    for l in list(app.link_manager.links): # (the tests after this one count the links)
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()
    update_config(link_relay=None, link_relay_web=None, link_relay_custom=None)
