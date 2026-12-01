"""The endpoints of the web UI, in a real browser (Playwright) through the session holder, against the lab: the
Endpoints subtab (the app's tabs as endpoints), New endpoint… (SSH cannot be chosen: in slurp's terminal), a WebDAV
endpoint added with a password typed in the browser (it is in the keyring, and nowhere in the page after), its window
(the secret only as there), Edit… (its field empty), a URL with a password refused, the Globus login over the Globus
form (its page a link that opens a new tab which does not get at this one), Delete. The keyring is one in memory for
the scenario's time (the lab's sessions use the user's own, which may be locked). Run in the logged-in app of a UI
session (ui_scenarios.UISession), as web_scenarios.py's."""
import asyncio
import os
import re

import ui_scenarios as uis
from ui_scenarios import check, until
from browserkit import BrowserThread, HolderThread
from web_cancel_scenarios import visible
from web_scenarios import row, shows, to_job_list
from slurp.ui.screens.links import LinkSetupScreen

BROWSER = "chromium"
PASSWORD = "a-password typed in the browser"
CLIENT = "01234567-89ab-cdef-0123-456789abcdef"


def memory_keyring():
  from keyring.backend import KeyringBackend

  class Memory(KeyringBackend):
    """A keyring in memory, for the scenario"""
    priority = 1

    def __init__(self):
      super().__init__()
      self.secrets = {}

    def get_password(self, service, username):
      return self.secrets.get((service, username))

    def set_password(self, service, username, password):
      self.secrets[(service, username)] = password

    def delete_password(self, service, username):
      self.secrets.pop((service, username), None)
  return Memory()


async def absent(browser, locator_fn, timeout=20000):
  """The element is gone (a dialog that closed, a row deleted), waited for"""
  from playwright.async_api import expect
  async def look():
    try:
      await expect(locator_fn()).to_have_count(0, timeout=timeout)
      return True
    except AssertionError:
      return False
  return await browser.run(look)


async def t_web_endpoints(app, pilot):
  """M3's endpoints, as far as a browser's own part goes (the rest: tests/web/test_endpoints.py, test_endpoint_forms.py,
  test_globus_login.py with NiceGUI's simulated browser)"""
  import keyring
  from urllib.parse import urlsplit
  from slurp.transfer import secrets as S
  failed_before = len(uis.CURRENT.failed)
  before, ring = keyring.get_keyring(), memory_keyring()
  keyring.set_keyring(ring)
  client_before = os.environ.get("SLURP_GLOBUS_CLIENT_ID")
  os.environ["SLURP_GLOBUS_CLIENT_ID"] = CLIENT
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  store = app.transfers.endpoint_store
  made = lambda: next((d for d in store.defs if d.name == "e2e dav"), None)
  try:
    await until(pilot, lambda: app.cluster.loader is None, 30)
    await to_job_list(app, pilot)
    await pilot.press("W")
    ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen), 20)
    h = holder.holder
    check("W: the web UI runs", ok and app.webui.running and h.web_ui is not None, (ok, app.webui.running))
    ctx = await browser.context()
    page = await browser.run(lambda: ctx.new_page())
    hosts = set()
    page.on("request", lambda request: hosts.add(urlsplit(request.url).netloc))
    response = await browser.run(lambda: page.goto(f"http://127.0.0.1:{h.web[1]}/?token={h.web_token}"))
    check("the browser opens the web UI on the lab's tab (logged in)", response is not None and response.status == 200
          and "● SSH" in await row(browser, page, "lab", "● SSH"))
    await browser.run(lambda: page.get_by_role("tab").first.click())
    await browser.run(lambda: page.get_by_role("tab", name="Endpoints").click())
    entry = lambda name: page.get_by_role("row").filter(has_text=name).filter(visible=True)
    check("Transfers → Endpoints: the app's tabs as endpoints (the lab's: connected), this machine first",
          await visible(browser, lambda: entry("ssh (cluster tab)").filter(has_text="connected").first) and await visible(browser, lambda: entry("slurp's machine").first))
    check("…the note of the row chosen (the first: this machine)", await shows(browser, page, "· slurp's machine · slurp's machine ·"))
    dialog = lambda text: page.get_by_role("dialog").filter(has_text=text).filter(visible=True)
    # New endpoint… → WebDAV
    await browser.run(lambda: page.get_by_role("button", name="New endpoint…").click())
    kinds = lambda: dialog("This machine and the cluster tabs are endpoints already.")
    check("New endpoint…: which kind", await visible(browser, kinds))
    ssh = await browser.run(lambda: kinds().get_by_role("radio", name=re.compile("SSH: a cluster")).get_attribute("aria-disabled"))
    check("…SSH cannot be chosen: a tab is added in slurp's terminal", ssh == "true" and await visible(browser, lambda: kinds().get_by_text("in slurp's terminal: its + adds a tab")), ssh)
    await browser.run(lambda: kinds().get_by_role("radio", name=re.compile("WebDAV")).click())
    await browser.run(lambda: kinds().get_by_role("button", name="Next").click())
    form = lambda: dialog("A new WebDAV endpoint")
    check("Next: the form of a WebDAV endpoint; the keyring is the one of the machine slurp runs on; no Cloudflare note (the page came through none)",
          await visible(browser, form) and await visible(browser, lambda: form().get_by_text("in the keyring of the machine slurp runs on"))
          and await browser.run(lambda: form().get_by_test_id("cloudflare-note").count()) == 0)
    async def fill():
      await form().get_by_label("Name", exact=True).fill("e2e dav")
      await form().get_by_label("URL", exact=True).fill("http://me:pw@127.0.0.1:9/dav")
      await form().get_by_label("User", exact=True).fill("me")
      await form().get_by_label("Password", exact=True).press_sequentially(PASSWORD)
      kind = await form().get_by_label("Password", exact=True).get_attribute("type")
      await form().get_by_role("button", name="Add").click()
      return kind
    kind = await browser.run(fill)
    check("…the password's field is a password field", kind == "password", kind)
    check("a URL with a user and a password in it is refused (they have their own fields); the form stays open, nothing is saved",
          await visible(browser, lambda: form().get_by_text("the URL names a user or a password")) and made() is None and not ring.secrets, ring.secrets.keys())
    async def add():
      await form().get_by_label("URL", exact=True).fill("http://127.0.0.1:9/dav")
      await form().get_by_role("button", name="Add").click()
    await browser.run(add)
    ok = await until(pilot, lambda: made() is not None, 20)
    d = made()
    check("Add: saved by the app: its settings in the store, its password in the keyring (of the machine slurp runs on) only",
          ok and d.kind == "webdav" and d.settings.get("url") == "http://127.0.0.1:9/dav" and d.secrets == ["password"]
          and S.get(S.user(d.id, "password")) == PASSWORD and PASSWORD not in open(store.path).read(), d)
    check("…the form closed; it is in the list", await absent(browser, form) and await visible(browser, lambda: entry("e2e dav").first))
    async def traces():
      html = await page.content()
      values = await page.evaluate("() => [...document.querySelectorAll('input, textarea')].map(e => e.value)")
      return PASSWORD in html, PASSWORD in values
    check("…the password is nowhere in the page any more (not in its elements, not in a field)", await browser.run(traces) == (False, False))
    # its window
    await browser.run(lambda: entry("e2e dav").get_by_role("link", name="e2e dav").click())
    window = lambda: dialog("Endpoint e2e dav")
    check("its name: its window: its address, its secret only as there (never its value)", await visible(browser, window)
          and await visible(browser, lambda: window().get_by_text("http://127.0.0.1:9/dav/").first) and await visible(browser, lambda: window().get_by_text("✓").first)
          and await visible(browser, lambda: window().get_by_text("(in the keyring)")))
    check("…what reaches it: rclone on this machine, with its version (asked by the app)", await visible(browser, lambda: window().get_by_text(re.compile(r"rclone \d+\.\d+\.\d+ on the machine slurp runs on"))))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_endpoint_window-{BROWSER}.png")))
    await browser.run(lambda: window().get_by_role("button", name="Close").click())
    check("…Close closes it", await absent(browser, window))
    # Edit…
    await browser.run(lambda: page.get_by_role("button", name="Edit…").filter(visible=True).click())
    edit = lambda: dialog("The WebDAV endpoint e2e dav")
    async def edited():
      field = edit().get_by_label("Password", exact=True)
      return await field.input_value(), await field.get_attribute("placeholder"), await edit().get_by_label("URL", exact=True).input_value()
    ok = await visible(browser, edit)
    check("Edit… (the row chosen: the one just added): its settings; its password is not there, only that the keyring has it",
          ok and await browser.run(edited) == ("", "(in the keyring: empty keeps it)", "http://127.0.0.1:9/dav"))
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_endpoint_form-{BROWSER}.png")))
    await browser.run(lambda: edit().get_by_role("button", name="Cancel").click())
    await absent(browser, edit)
    # the Globus login, over the Globus form
    await browser.run(lambda: page.get_by_role("button", name="New endpoint…").click())
    await browser.run(lambda: kinds().get_by_role("radio", name="Globus collection").click())
    await browser.run(lambda: kinds().get_by_role("button", name="Next").click())
    globus = lambda: dialog("A new Globus endpoint")
    check("New endpoint… → Globus collection: its form; not logged in", await visible(browser, globus)
          and await visible(browser, lambda: globus().get_by_text("not logged in to Globus")))
    await browser.run(lambda: globus().get_by_role("button", name="Log in to Globus").click())
    login = lambda: dialog("Open Globus's login page")
    link = lambda: login().get_by_role("link", name="Open the login page")
    ok = await visible(browser, link)
    async def attributes():
      return await link().get_attribute("href"), await link().get_attribute("target"), await link().get_attribute("rel")
    href, target, rel = await browser.run(attributes) if ok else ("", "", "")
    check("Log in to Globus: the login's dialog over the form; Globus's login page is a link of this page",
          ok and href.startswith("https://auth.globus.org/v2/oauth2/authorize?") and CLIENT in href and target == "_blank" and rel == "noopener noreferrer", (href, target, rel))
    async def follow():
      await ctx.route(re.compile(r"^https://auth\.globus\.org/"), lambda route: route.fulfill(status=200, content_type="text/html", body="<p>Globus (stood in for)</p>"))
      async with page.expect_popup() as opened:
        await link().click()
      popup = await opened.value
      await popup.wait_for_load_state()
      found = popup.url, await popup.evaluate("() => window.opener === null")
      await popup.close()
      return found
    there, alone = await browser.run(follow) if ok else ("", False)
    check("…a click opens it in a new tab of this browser, which does not get at slurp's page", there.startswith("https://auth.globus.org/v2/oauth2/authorize?") and alone, (there, alone))
    check("…said in the dialog", await visible(browser, lambda: login().get_by_text("opened in a new browser tab")))
    code = await browser.run(lambda: login().get_by_placeholder("the code Globus shows after the login").get_attribute("type"))
    check("…the code's field is a password field", code == "password", code)
    await browser.run(lambda: page.screenshot(path=os.path.join(uis.OUT, f"web_globus_login-{BROWSER}.png")))
    await browser.run(lambda: login().get_by_role("button", name="Cancel").click())
    check("Cancel of the login: the form is still there", await absent(browser, login) and await visible(browser, globus))
    await browser.run(lambda: globus().get_by_role("button", name="Cancel").click())
    await absent(browser, globus)
    # Delete
    await browser.run(lambda: entry("e2e dav").get_by_text("WebDAV").click())
    await browser.run(lambda: page.get_by_role("button", name="Delete").filter(visible=True).click())
    question = lambda: dialog("Delete the endpoint?")
    check("Delete of the row chosen: its question", await visible(browser, lambda: question().get_by_text("e2e dav: its settings and its secrets in the keyring go away.")))
    await browser.run(lambda: question().get_by_role("button", name="Delete").click())
    ok = await until(pilot, lambda: made() is None, 20)
    check("…Delete: gone from the store and the list, its password from the keyring", ok and await absent(browser, lambda: entry("e2e dav")) and not ring.secrets,
          ring.secrets.keys())
    check("…everything the page loaded came through the holder (no other site)", hosts == {f"127.0.0.1:{h.web[1]}"}, hosts)
  finally:
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label="web_endpoints")
    browser.stop()
    await to_job_list(app, pilot) # (the Web dialog closed without a link: the web view stops)
    await until(pilot, lambda: not app.webui.running and app.web_port is None, 15)
    holder.detach_app()
    holder.stop()
    for d in [d for d in store.defs if d.name == "e2e dav"]:
      store.remove(d.id)
    app.transfers.changed(None)
    keyring.set_keyring(before)
    S.forget()
    if client_before is None:
      os.environ.pop("SLURP_GLOBUS_CLIENT_ID", None)
    else:
      os.environ["SLURP_GLOBUS_CLIENT_ID"] = client_before
