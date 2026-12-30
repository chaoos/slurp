"""Open on a phone, all of it (docs/remote/phone.md): slurp itself in a terminal, as a user starts it, with a stand-in for
Tailscale (phonekit.py), and the browser of a phone. The code is taken from Copy link (what the QR code says: tests/unit/
test_qr.py), the number is typed in the terminal and in the web UI. What the phone's page says when it is not that easy is
tried without a slurp around it: a session holder in this process before the web UI."""
import asyncio
import os
import re
import sys
from contextlib import asynccontextmanager

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from browserkit import PULL, phone_options # noqa: E402
from phonekit import HOST, Place, Serve # noqa: E402

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")) # (nicekit and its fakes)

ANDROID = "Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1"
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Safari/605.1.15"


@asynccontextmanager
async def phones_of(browser_name, serve):
  """-> phone(user agent, options…) → a page of a new phone's browser, which finds the machine's name at serve"""
  from playwright.async_api import async_playwright
  try:
    await serve.start()
    options = {"args": [f"--host-resolver-rules=MAP {HOST} 127.0.0.1:{serve.port}", "--ignore-certificate-errors"]} if browser_name == "chromium" \
      else {"proxy": {"server": await serve.proxy()}}
    async with async_playwright() as pw:
      browser = await getattr(pw, browser_name).launch(**options)
      async def phone(user_agent, **more):
        context = await browser.new_context(**phone_options(pw, browser_name) | {"ignore_https_errors": True, "user_agent": user_agent} | more)
        context.set_default_timeout(20000)
        return await context.new_page()
      yield phone
      await browser.close()
  finally:
    await serve.stop()


@asynccontextmanager
async def stage(browser_name, out):
  """-> (a place for slurp, what `tailscale serve` does, phone: phones_of)"""
  place = Place()
  serve = Serve(place.behind)
  try:
    async with phones_of(browser_name, serve) as phone:
      yield place, serve, phone
  finally:
    await asyncio.to_thread(place.end)


async def let_in(term, page):
  """Open on a phone in the terminal, its link on the phone, the number typed in the terminal -> the phones' address"""
  await term.open_menu("Open on a phone")
  assert await term.sees(r"Without the camera: open https://"), term.text()
  for _ in range(5): # (its code comes a moment after the address)
    if link := await term.copied("Copy link"):
      break
  if await term.sees("If it didn't arrive", 1): # (the first copy says how that works)
    await term.send("\x1b")
  assert re.fullmatch(rf"https://{re.escape(HOST)}:\d+/phone#[\w-]{{22}}", link), link
  await page.goto(link)
  await page.locator("#in").click()
  await page.locator("#num").wait_for()
  assert await term.sees("scanned it: type its number"), term.text()
  await term.click("Number on the phone")
  await term.send(await page.locator("#num").inner_text())
  await page.wait_for_url(link.split("/phone")[0] + "/")
  await page.locator(".q-header").wait_for()
  return link.split("/phone")[0]


async def shows(where, text, seconds=15):
  """Whether that is seen there within the time"""
  try:
    await where.get_by_text(text).first.wait_for(timeout=seconds * 1000)
    return True
  except Exception:
    return False


async def ended(fn, seconds=15):
  """fn() within the time"""
  for _ in range(int(seconds * 5)):
    if fn():
      return True
    await asyncio.sleep(0.2)
  return False


def test_open_on_a_phone(check, browser_name, lab, out_dir):
  asyncio.run(open_on_a_phone(check, browser_name, out_dir))

async def open_on_a_phone(check, browser_name, out_dir):
  async with stage(browser_name, out_dir) as (place, _serve, phone):
    async def look(page, name):
      await asyncio.sleep(0.7) # (Quasar's movements)
      await page.screenshot(path=os.path.join(out_dir, f"phones_{name}-{browser_name}.png"))
    term = place.slurp()
    assert await term.sees("Jobs", 60), term.text() + place.log()
    await asyncio.sleep(4) # (the app looks at its phones each 2 s)
    check("no phone and no link: slurp listens at no port, tailscale was asked nothing", len(place.processes()) > 1 and not place.listening()
          and not place.asked(), (place.processes(), place.listening(), place.asked()))

    iphone = await phone(IPHONE)
    base = await let_in(term, iphone)
    check("the terminal: this phone is signed in, its page is open", await term.sees("iPhone, Safari is signed in") and await term.sees("open now"),
          term.text())
    with open(os.path.join(out_dir, "phones_terminal.txt"), "w") as f:
      f.write(term.text())
    check("... at the phones' own port, passed on by tailscale serve to a port of 127.0.0.1", base == f"https://{HOST}:8500"
          and place.listening() == [f"0100007F:{place.behind():04X}"], (base, place.listening(), place.behind()))
    check("... the key is not in the page's reach", "slurp_phone" not in await iphone.evaluate("document.cookie"))

    # the web UI's own dialog, on the phone, lets in another one
    await iphone.get_by_test_id("menu").click()
    await iphone.get_by_test_id("menu-phones").click()
    dialog = iphone.get_by_test_id("phones-dialog")
    await dialog.get_by_test_id("phone-qr").locator("svg").wait_for()
    check("the phone's own dialog: it is the one of the list", await shows(dialog, "(this one)"))
    await look(iphone, "dialog_phone")
    android = await phone(ANDROID, viewport={"width": 1200, "height": 640})
    await android.goto(base + "/")
    await android.locator("#num").wait_for()
    check("a phone without a code gets a number, and nothing else", android.url == base + "/phone", android.url)
    check("... the dialogs say so", await shows(dialog, re.compile("waits without a code")) and await term.sees("waits without a code"), term.text())
    await dialog.get_by_test_id("phone-number").fill(await android.locator("#num").inner_text())
    await android.locator(".q-header").wait_for()
    check("its number, typed on the first phone: it is in", android.url == base + "/", android.url)
    await android.get_by_test_id("menu").click()
    await android.get_by_test_id("menu-phones").click()
    wide = android.get_by_test_id("phones-dialog")
    await wide.get_by_test_id("phone-qr").locator("svg").wait_for()
    await shows(wide, "(this one)")
    await look(android, "dialog_wide")
    box = await wide.get_by_role("button", name="Close").bounding_box()
    check("in a low window its list scrolls, not the dialog: Close is in view", box["y"] + box["height"] < 640, box)
    await wide.get_by_role("button", name="Close").click()

    # its shell, then it is removed on the first one
    before = set(place.processes())
    await android.get_by_role("button", name="Shell on", exact=False).first.click()
    if await shows(android, "In slurp", 3):
      await android.get_by_role("button", name="In slurp").click()
    shell = android.get_by_test_id("shell").filter(visible=True)
    await shows(shell.locator(".xterm-rows"), "$") # (its prompt: from now on a click gives it the keys)
    await shell.click()
    await android.keyboard.type("echo of-$((6*7))\n")
    check("its shell answers", await shows(shell, re.compile("of-42")), await android.locator("body").inner_text())
    pids = set(place.processes()) - before
    check("... it is a process of slurp's", bool(pids), place.processes())
    await dialog.get_by_test_id("phones-list").locator(".nicegui-row").filter(has_text="Android").get_by_role("button", name="Remove").click()
    question = iphone.get_by_test_id("phone-question")
    check("Remove asks", await shows(question, re.compile("It is signed out at once, and its shells end")), await iphone.locator("body").inner_text())
    await asyncio.sleep(3.5)
    check("... the question stays while the list is asked for again", await question.count() == 1)
    await look(iphone, "remove")
    await question.get_by_role("button", name="Remove").click()
    check("removed: its page says that it ended", await shows(android, "Session ended."))
    check("... its shell ended", await ended(lambda: not pids & set(place.processes())), place.processes())
    await android.reload()
    await android.locator("#num").wait_for()
    check("... it is not let in again", android.url == base + "/phone", android.url)
    check("... the first one goes on", await iphone.locator(".q-header").count() == 1 and not await shows(iphone, "Session ended.", 1))
    check("no error in slurp's logs", "Traceback" not in place.log(), place.log())


def test_a_page_left_open(check, browser_name, lab, out_dir):
  asyncio.run(a_page_left_open(check, browser_name, out_dir))

async def a_page_left_open(check, browser_name, out_dir):
  """A phone away for a while (locked): the same page goes on. slurp is quit and started again, the phone's page stays open: it
  comes back by itself, at the same address, whether it was told or had no connection. Another slurp of the machine lets the
  phones in once the first one ended"""
  async with stage(browser_name, out_dir) as (place, serve, phone):
    term = place.slurp()
    assert await term.sees("Jobs", 60), term.text() + place.log()
    page = await phone(IPHONE)
    base = await let_in(term, page)
    await term.send("\x1b")
    second = await page.context.new_page() # (another tab of the phone's browser)
    await second.goto(base + "/")
    async def is_back(page=page, seconds=60):
      """A page of the new slurp's, without a hand laid on it (an ended page has no header)"""
      try:
        await page.wait_for_function("window.before !== true && !!document.querySelector('.q-header') && window.socket?.connected", timeout=seconds * 1000)
        return page.url == base + "/"
      except Exception:
        return False
    await page.evaluate("window.before = true")
    serve.set("off")
    await asyncio.sleep(17) # (longer than NiceGUI's own 15 s; the 5 minutes: tests/web/test_away.py)
    serve.set("on")
    try:
      await page.wait_for_function("window.socket?.connected && !document.body.classList.contains('slurp-down')", timeout=30000)
    except Exception:
      pass
    await asyncio.sleep(6) # (a page that waits for slurp asks for it each 5 s: this one does not)
    check("away for a while, and back: the same page goes on", await page.evaluate("window.before === true && window.socket.connected"), place.log())
    check("what it would say after a minute without slurp is for a phone", "Is Tailscale switched on on this phone?" in await page.evaluate("window.slurpGone"))
    asked = []
    page.on("request", lambda r: asked.append(r.url) if r.url == base + "/" else None)
    await second.evaluate("window.before = true")

    check("slurp is quit", await term.quit(), term.text())
    check("the page was told", await shows(page, "Session ended."), await page.locator("body").inner_text())
    box = await page.get_by_role("button", name="Restart").bounding_box()
    check("... its button is high enough for a finger", box and box["height"] >= 44, box)
    check("... and says that it waits", await shows(page, "This page comes back by itself when slurp runs again."), await page.locator("body").inner_text())
    await page.screenshot(path=os.path.join(out_dir, f"phones_waits-{browser_name}.png"))
    check("slurp ended: nothing listens any more", await ended(lambda: not place.listening() and place.behind() is None),
          (place.listening(), place.processes()))
    check("it asks for slurp again and again, and says so once", await ended(lambda: len(asked) > 2) and await page.locator("#slurp-waits").count() == 1, asked)
    term = place.slurp()
    check("slurp started again: the page comes back by itself", await is_back(), (page.url, await page.locator("body").inner_text(), place.log()))
    check("... the phone's other tab too", await is_back(second), (second.url, await second.locator("body").inner_text()))
    await second.close()

    await page.evaluate("window.before = true")
    serve.set("off") # (the phone is asleep, or its Tailscale is off)
    check("without a connection: the page says so", await shows(page, "slurp not reachable · reconnecting…"))
    check("slurp is quit meanwhile", await term.quit(), term.text())
    term = place.slurp()
    check("... and started again: its way in is there by itself", await ended(lambda: place.behind() is not None, 60), place.log())
    serve.set("on")
    check("the connection is back: so is the page", await is_back(), (page.url, await page.locator("body").inner_text(), place.log()))

    await page.evaluate("window.before = true")
    other = place.slurp("--new")
    assert await other.sees("Jobs", 60), other.text() + place.log()
    await other.open_menu("Open on a phone")
    check("a second slurp says that the first one has the phones", await other.sees("another slurp on this machine lets the phones in"), other.text())
    check("... and who is signed in", await other.sees("iPhone, Safari  since"), other.text())
    check("the first one is quit", await term.quit(), term.text())
    check("the second one takes over", await other.sees(re.escape("open " + base) + r"\b"), other.text() + place.log())
    check("... at the same address: the page is there, of the other slurp", await is_back(), (page.url, await page.locator("body").inner_text(), place.log()))
    await other.click("Remove")
    assert await other.sees(r"No +Remove"), other.text()
    await other.click(r"No +(Remove)")
    check("removed in the terminal: the page ends", await shows(page, "Session ended."), other.text())
    await asyncio.sleep(6)
    text = await page.locator("body").inner_text()
    check("... and does not wait for slurp", "Session ended." in text and "comes back" not in text, text)
    check("no error in slurp's logs", "Traceback" not in place.log(), place.log())


def test_as_an_app(check, browser_name, lab, out_dir):
  asyncio.run(as_an_app(check, browser_name, out_dir))

async def as_an_app(check, browser_name, out_dir):
  """The service worker: it answers slurp's own two pages only, no file, no download, no socket; while slurp cannot be reached
  its page is there, says why, and slurp comes by itself; another version of it takes over"""
  from slurp.links import phoneapp
  async with stage(browser_name, out_dir) as (place, serve, phone):
    term = place.slurp()
    assert await term.sees("Jobs", 60), term.text() + place.log()
    page = await phone(IPHONE)
    await let_in(term, page)
    await term.send("\x1b")
    await page.wait_for_function("navigator.serviceWorker.controller !== null")
    answered = [] # (the path of what the worker answered)
    page.on("response", lambda r: answered.append(r.url.split(f"{HOST}:8500")[1]) if r.from_service_worker else None)
    async def is_there(seconds=30):
      try:
        await page.wait_for_function("!!document.querySelector('.q-header') && window.socket?.connected", timeout=seconds * 1000)
        return True
      except Exception:
        return False
    await page.reload()
    check("slurp, through the worker", await is_there() and answered == ["/"], answered)
    with open(place.dir + "/result.txt", "w") as f:
      f.write("42\n")
    await page.get_by_test_id("tab-actions").filter(visible=True).click()
    await page.get_by_test_id("tab-action-directory").filter(visible=True).click()
    field = page.locator(".q-dialog input").first
    await field.fill(place.dir)
    await field.press("Enter")
    row = page.locator("tr").filter(has_text="result.txt")
    await row.first.wait_for()
    async with page.expect_download() as got:
      await row.first.get_by_role("button", name="Download").click()
    check("a file is downloaded beside it", open(await (await got.value).path()).read() == "42\n" and answered == ["/"], answered)
    asks = await page.evaluate("fetch('/', {headers: {'NiceGUI-Check': 'x'}, redirect: 'manual'}).then(r => r.status)")
    other = await page.context.new_page()
    there = await other.goto(f"https://{HOST}:8500/slurp-app-180.png")
    check("what the page asks for, and another address: not through the worker", (asks, there.status, there.from_service_worker, answered)
          == (204, 200, False, ["/"]), (asks, there.status, there.from_service_worker, answered))
    await other.close()
    colour = lambda: page.evaluate("[...document.querySelectorAll('meta[name=theme-color]')].map(m => m.content)")
    light = await colour()
    await page.evaluate("Quasar.Dark.set(true)")
    await asyncio.sleep(0.3)
    check("the bar over the page follows slurp's own light and dark", set(light) == {"#fff"} and set(await colour()) == {"#1f1f22"}, (light, await colour()))

    icon = await phone(IPHONE) # (its window has cookies of its own)
    await icon.goto(f"https://{HOST}:8500/")
    await icon.locator("#num").wait_for()
    await icon.wait_for_function("navigator.serviceWorker.controller !== null")
    serve.set("off")
    await page.reload()
    check("no way there: the worker's page says what to look at", await shows(page, "slurp is not reachable")
          and await shows(page, "Is Tailscale switched on on this phone?"), await page.locator("body").inner_text())
    await page.screenshot(path=os.path.join(out_dir, f"phones_not_reachable-{browser_name}.png"))
    await page.evaluate(PULL, {})
    check("... pulled down it tries again, as Try again does, and says so", await shows(page, "No answer yet. Trying again by itself"), await page.locator("body").inner_text())
    await icon.goto(f"https://{HOST}:8500/")
    check("... also on a phone that showed its number only", await shows(icon, "slurp is not reachable"), await icon.locator("body").inner_text())
    serve.set("on")
    check("the way is there again: slurp comes by itself", await is_there(), await page.locator("body").inner_text())
    check("... and a number there", await shows(icon, "The number of this phone"), await icon.locator("body").inner_text())
    await icon.close()
    serve.set("silent")
    await page.reload()
    check("a way on which nothing ever answers: so too, after some seconds", await shows(page, "slurp is not reachable"),
          await page.locator("body").inner_text())
    async with page.expect_request("**/slurp.webmanifest"): # (it looks by itself)
      pass
    await page.get_by_role("button", name="Try again").click()
    check("Try again while it looks by itself: it says what became of it", await shows(page, "No answer yet. Trying again by itself…", 8),
          await page.locator("body").inner_text())
    for status in (421, 503, 504, 502): # (no way in yet; its web UI starts; Tailscale waits for it; nothing is behind it yet)
      serve.set(status)
      await page.reload()
      check(f"answered with {status}: it says so at once", await shows(page, "Your computer answers, but slurp is not ready yet", 2),
            await page.locator("body").inner_text())
    await page.evaluate("window.same = true")
    await page.get_by_role("button", name="Try again").click()
    check("Try again: said that it is not there yet, by the same page", await shows(page, "No answer yet. Trying again by itself…", 3)
          and await page.evaluate("window.same === true"), await page.locator("body").inner_text())
    serve.set("on")
    check("... it is: slurp comes by itself", await is_there(), await page.locator("body").inner_text())
    check("slurp is quit", await term.quit(), term.text())
    await shows(page, "Session ended.")
    await page.reload()
    check("loaded anew while slurp does not run: the page says so", await shows(page, "Is the computer awake, with slurp running?"),
          await page.locator("body").inner_text())
    term = place.slurp()
    check("slurp is started: it comes by itself", await is_there(60), await page.locator("body").inner_text())

    serve.own["/slurp-worker.js"] = phoneapp.WORKER.replace("slurp is not reachable", "the second version")
    for _ in range(3): # (a browser looks for a new one with a page it opens, a moment after it)
      await page.reload()
      assert await is_there(), await page.locator("body").inner_text()
      await asyncio.sleep(2)
      serve.set("off")
      await page.reload()
      if new := await shows(page, "the second version", 5):
        break
      serve.set("on")
    check("another version of the worker takes over", new, await page.locator("body").inner_text())
    check("no error in slurp's logs", "Traceback" not in place.log(), place.log())


def test_what_the_phone_shows(check, browser_name, lab, out_dir, tmp_path, monkeypatch):
  from nicekit import with_front
  monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path)) # (the session holder is in this process: never the user's own phones)
  with_front(lambda front: what_the_phone_shows(check, browser_name, out_dir, front, monkeypatch))

async def what_the_phone_shows(check, browser_name, out_dir, front, monkeypatch):
  """The page that lets a phone in (links/phonepage.py): nothing is used up by looking at it; loaded again, or without a
  connection for a while, it goes on with its number; why it is not signed in, and what helps; another code scanned in the
  same tab; one that is signed in already, also by a link on another site"""
  serve, home = Serve(lambda: front.port), f"https://{HOST}:8500"
  said = lambda page: page.locator("main").inner_text()
  number = lambda page: page.locator("#num").inner_text()
  async def scan(page):
    """A new code, scanned by this phone; in the tab it was in before, only what is behind the # is new: a browser does not load that"""
    code = await front.command("web_phone_code")
    await page.goto(f"{home}/phone#{code['code']}")
    return code["code"], code["ref"]
  async def is_in(page):
    try:
      await page.wait_for_url(home + "/")
      await page.locator(".q-header").wait_for()
      return True
    except Exception:
      return False
  async with phones_of(browser_name, serve) as phone:
    await front.command("web_link", link="PH", host=HOST, port=8500, phones=True)
    page, other = await phone(IPHONE), await phone(ANDROID)
    code, ref = await scan(page)
    check("looked at: it asks first, and says what a yes means; the code is not used up", await shows(page, "Open slurp on this phone?")
          and "Whoever has this phone can then do what you can" in await said(page)
          and (await front.command("web_phones", code=ref))["code"] == {"state": "waiting"}, await said(page))
    serve.set("off")
    await page.locator("#in").click()
    check("tapped without a connection: said, and to be tapped again", await shows(page, "No answer from slurp on your computer: is Tailscale on here")
          and await page.locator("#in").is_enabled(), await said(page))
    serve.set("on")
    await page.locator("#in").click()
    check("tapped: its number, and where to type it", await shows(page, "Type this number on the computer")
          and re.fullmatch(r"\d{4}", first := await number(page)), await said(page))
    await page.screenshot(path=os.path.join(out_dir, f"phones_number-{browser_name}.png"))
    await page.reload()
    check("loaded again: the same number", await shows(page, "The number of this phone") and await number(page) == first, await said(page))
    await other.goto(f"{home}/phone#{code}")
    await other.locator("#in").click()
    check("another phone with the same code: why not, and what helps", await shows(other, "This code was used already, by this phone or another. "
          "Show a new code on the computer and scan that.") and "Not signed in" in await said(other)
          and not await other.locator("#in").is_visible(), await said(other))
    await other.screenshot(path=os.path.join(out_dir, f"phones_not_signed_in-{browser_name}.png"))
    serve.set("silent")
    check("the connection is lost, nothing says it: said after some seconds", await shows(page, "No answer from slurp on your computer: is Tailscale on here"),
          await said(page))
    serve.set("on")
    check("... it is back: it goes on, with its number", await shows(page, "Type this number on the computer")
          and await number(page) == first, await said(page))
    await scan(page)
    check("another code scanned meanwhile: asked anew", await shows(page, "Open slurp on this phone?")
          and not await page.locator("#num").is_visible(), await said(page))
    await page.locator("#in").click()
    await page.locator("#num").wait_for()
    check("... it has a number of its own", await number(page) != first, first)
    for _ in range(3):
      await front.command("web_phone_number", number="x")
    check("three wrong numbers: it is over, its number is gone", await shows(page, "A wrong number was typed too often. "
          "Show a new code on the computer and scan that.") and not await page.locator("#num").is_visible(), await said(page))
    await page.reload()
    check("... loaded again: it asks, without the old number", await shows(page, "Open slurp on this phone?")
          and not await page.locator("#num").is_visible(), await said(page))

    await scan(page)
    check("a new code: asked anew", await shows(page, "Open slurp on this phone?"), await said(page))
    await page.locator("#in").click()
    await page.locator("#num").wait_for()
    await front.command("web_phone_number", number=await number(page))
    check("its number typed: slurp", await is_in(page), page.url)

    await other.goto(home + "/")
    await other.locator("#num").wait_for()
    first = await number(other)
    for w in front.holder.phones.waits.values():
      w["until"] = 0
    check("a phone without a code, whose time is over: said, and a new number for a tap", await shows(other, "Its time is over."), await said(other))
    with monkeypatch.context() as patch:
      patch.setattr("slurp.links.phones.BARE_MOST", 0)
      await other.get_by_role("button", name="Show a new number").click()
      check("... but none while too many wait: said", await shows(other, "Too many devices wait to be let in. Try again in 2 minutes, or scan a QR code."),
            await said(other))
    await other.get_by_role("button", name="Show a new number").click()
    await other.locator("#num").wait_for()
    check("... there it is", await number(other) != first, first)

    await page.goto(home + "/phone")
    check("signed in already: slurp, without a number", await is_in(page), page.url)
    asked = []
    page.on("request", lambda r: asked.append(r.url.removeprefix(home)))
    await page.context.route("http://mail.example/**", lambda r: r.fulfill(body=f'<a href="{home}/">slurp</a>', content_type="text/html"))
    await page.goto("http://mail.example/")
    await page.locator("a").click()
    check("by a link on another site, for which a browser keeps the key back: slurp all the same", await is_in(page)
          and "/phone/in" in asked, (page.url, asked))
    phones = (await front.command("web_phones"))["phones"]
    check("no phone but the first was let in", [p["name"] for p in phones] == ["iPhone, Safari"], phones)

    # what only its page knows of a phone
    for agent, has, name in ((IPHONE, "standalone: {value: true}", "iPhone, Home Screen"), (MAC, "maxTouchPoints: {value: 5}", "iPad, Safari")):
      one = await phone(agent)
      await one.add_init_script(f"Object.defineProperties(navigator, {{{has}}})")
      await one.goto(home + "/")
      await one.locator("#num").wait_for()
      waiting = (await front.command("web_phones"))["waiting"]
      check(f"its name for who types its number: {name}", name in waiting, waiting)
    mac = await phone(MAC, has_touch=False)
    await mac.goto(home + "/")
    await mac.locator("#num").wait_for()
    waiting = (await front.command("web_phones"))["waiting"]
    await front.command("web_phone_number", number=await number(mac))
    check("a computer can be let in too, under its name", "Mac, Safari" in waiting and await is_in(mac), (waiting, mac.url))
    workers = [await one.evaluate("navigator.serviceWorker.getRegistrations().then(r => r.length)") for one in (page, mac)]
    check("slurp is an app on the phone only", workers == [1, 0], workers)
    cursor = []
    for one in (page, mac):
      await one.get_by_test_id("menu").click()
      await one.get_by_test_id("menu-phones").click()
      field = one.get_by_test_id("phones-dialog").get_by_test_id("phone-number")
      await field.wait_for()
      await asyncio.sleep(0.5)
      cursor.append(await field.evaluate("e => e === document.activeElement"))
    check("the dialog: the cursor is in its field; not on a phone, whose keyboard would cover the list", cursor == [False, True], cursor)
