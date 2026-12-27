"""A page that was away, in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser
firefox --browser webkit before a release): through a real holder to the real web UI, over a way that can be cut (Road):
nothing answers, or everything is swallowed (a phone between two networks). A headless browser always shows its page, so
the page is told that it is hidden (HIDE).

What pages.py's script uses of NiceGUI and socket.io is tried here, each at least once: an update that changes it is
noticed. No cluster: the app's side is the one of tests/web (nicekit.FakeCore)."""
import asyncio
import os
import sys
import time

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from browserkit import PHONE, BrowserThread # noqa: E402

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")) # (nicekit and its fakes)

NOTICE = "slurp is not reachable from here"
HIDE = """(() => {
  window.hiddenNow = false;
  const real = Object.getOwnPropertyDescriptor(Document.prototype, "visibilityState").get; // (hidden as the page goes)
  const state = () => window.hiddenNow ? "hidden" : real.call(document);
  Object.defineProperty(document, "visibilityState", {configurable: true, get: state});
  Object.defineProperty(document, "hidden", {configurable: true, get: () => state() === "hidden"});
  window.hide = yes => { window.hiddenNow = yes; document.dispatchEvent(new Event("visibilitychange")); };
})()"""
# (iOS leaves beforeunload out, by which NiceGUI notes that the page was closed)
NO_BEFOREUNLOAD = """(() => {
  const add = window.addEventListener;
  window.addEventListener = function (kind, ...rest) { if (kind !== "beforeunload") add.call(this, kind, ...rest); };
  Object.defineProperty(window, "onbeforeunload", {set: () => {}, get: () => null});
})()"""


class Road:
  """The way from the browser to the holder: "open"; "closed" (every connection ends at once); "sockets closed" (the
  page's address answers, its socket does not come through); "swallows" (connections are taken, and nothing comes
  through, also of those there were: they stay dead when it is open again)"""
  def __init__(self, target):
    self.target, self.mode = target, "open"
    self.open, self.dead, self.sockets = set(), set(), 0 # (sockets: how many were tried)

  async def start(self):
    self.server = await asyncio.start_server(self.passed_on, "127.0.0.1", 0)
    self.port = self.server.sockets[0].getsockname()[1]
    return self

  def set(self, mode):
    self.mode = mode
    if mode == "swallows":
      self.dead |= self.open
    elif mode != "open":
      for writer in list(self.open):
        writer.close()

  async def passed_on(self, reader, writer):
    self.open.add(writer)
    up = None
    try:
      first = await reader.read(65536)
      is_socket = b"/_nicegui_ws/" in first.split(b"\r\n", 1)[0]
      self.sockets += is_socket
      if self.mode == "closed" or (self.mode == "sockets closed" and is_socket):
        return
      if self.mode == "swallows":
        self.dead.add(writer)
      up_reader, up = await asyncio.open_connection("127.0.0.1", self.target)
      if writer not in self.dead:
        up.write(first)
      async def pipe(source, sink):
        try:
          while data := await source.read(65536):
            if writer not in self.dead:
              sink.write(data)
              await sink.drain()
        except (OSError, asyncio.CancelledError):
          pass
        finally:
          if writer not in self.dead:
            sink.close()
      await asyncio.gather(pipe(reader, up), pipe(up_reader, writer))
    except OSError:
      pass
    finally:
      self.open.discard(writer)
      for w in (writer, up):
        if w is not None:
          w.close()

  async def stop(self):
    self.server.close()
    for writer in list(self.open):
      writer.close()


class Way:
  """A holder with a web link, the web UI behind it, the road to it, and a browser's page"""
  def __init__(self, front, road, browser, token):
    self.front, self.road, self.browser, self.token = front, road, browser, token
    self.url = f"http://127.0.0.1:{road.port}/?token={token}"

  async def open(self, *scripts, **options):
    ctx = await self.browser.context(**options)
    async def make():
      page = await ctx.new_page()
      for script in (HIDE, *scripts):
        await page.add_init_script(script)
      await page.goto(self.url)
      return page
    self.page = await self.browser.run(make)
    assert await self.until("window.socket && window.socket.connected && window.did_handshake")
    await self.js("window.mark = 'this page'") # (gone once the page was loaded anew)
    return self.page

  async def js(self, code):
    """(TimeoutError: no answer; a page that loads anew over a connection that is dead)"""
    return await asyncio.wait_for(self.browser.run(lambda: self.page.evaluate(code)), 20)

  async def until(self, code, t=10):
    """Whether the expression becomes true in the page within t seconds (also while it is loaded anew)"""
    end = time.monotonic() + t
    while time.monotonic() < end:
      try:
        if await self.js(f"!!({code})"):
          return True
      except Exception: # (between two pages)
        pass
      await asyncio.sleep(0.05)
    return False

  async def connects(self, code):
    """How many ms after the code the page is connected (9 s at most)"""
    return await self.js("""(async () => { const t = performance.now(); %s;
      while (!window.socket.connected && performance.now() - t < 9000) await new Promise(r => setTimeout(r, 20));
      return performance.now() - t; })()""" % code)

  async def same(self):
    return await self.js("window.mark") == "this page"

  async def news(self, name):
    """The tab's new name, as the app publishes it (what the page shows of it says whether it gets slurp's messages)"""
    self.front.server.core.rows[1]["name"] = name
    self.front.server.push(None, "tabs", self.front.server.core.tabs())

  async def shows(self, text, t=5):
    return await self.until(f"document.body.innerText.includes({text!r})", t)

  async def picture(self, name):
    path = os.path.join(self.browser.out, f"{name}-{self.browser.name}.png")
    await self.browser.run(lambda: self.page.screenshot(path=path))


@pytest.fixture
def way(browser_name, out_dir, tmp_path, monkeypatch, check):
  """run(scenario, times={…}): scenario(way), a Way; times: what the page's script waits for, in place of its own (ms)"""
  for name in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
    monkeypatch.setenv(name, str(tmp_path / name.lower()))
  out = os.path.join(out_dir, "web_away")
  os.makedirs(out, exist_ok=True)

  def run(scenario, times=None):
    from nicekit import with_front
    from slurp.web import pages
    script = pages.GONE_SCRIPT
    for old, new in (times or {}).items():
      assert script.count(old) == 1, old
      script = script.replace(old, new)
    monkeypatch.setattr(pages, "GONE_SCRIPT", script)
    async def against(front):
      token = (await front.command("web_link", link="L1"))["token"]
      road = await Road(front.port).start()
      browser = BrowserThread(browser_name, out).start()
      try:
        await scenario(Way(front, road, browser, token))
      finally:
        await browser.finish(keep=bool(check.failed), label=scenario.__name__, check=check)
        browser.stop()
        await road.stop()
    with_front(against)
  return run


def test_a_drop_in_view(way, check):
  async def drop_in_view(w):
    await w.open()
    w.road.set("closed")
    check("the connection went: said within seconds, over the dimmed page", await w.until("document.body.classList.contains('slurp-down')", 5))
    top, bottom, height = await w.js("(() => { const r = document.getElementById('slurp-down').getBoundingClientRect(); return [r.top, innerHeight - r.bottom, r.height]; })()")
    check("…in one line, also on a phone", height < 40, height)
    check("…at the bottom; on a phone at the top: there the buttons of a dialog are at the bottom", 0 < (top if PHONE else bottom) < 20, (top, bottom))
    await w.picture("dimmed")
    await w.news("renamed")
    w.road.set("open")
    check("it is back: said", await w.shows("slurp is reachable again", 12))
    check("…the same page, with what came meanwhile", await w.same() and await w.shows("renamed") and not await w.js("document.body.classList.contains('slurp-down')"))
  way(drop_in_view)


def test_back_in_view(way, check):
  """A phone unlocked, another app left: it connects at once, not at socket.io's next try (up to 7 s apart), quietly"""
  async def back_in_view(w):
    await w.open()
    await w.js("""(() => { window.toasts = []; const say = Quasar.Notify.create;
      Quasar.Notify.create = o => { toasts.push(o.message); return say(o); }; })()""")
    await w.js("hide(true)")
    w.road.set("closed")
    await w.until("!window.socket.connected")
    await w.news("while away")
    await asyncio.sleep(9) # (its tries are seconds apart by now)
    check("away: nothing is said on a page nobody looks at", not await w.js("document.body.classList.contains('slurp-down')"))
    w.road.set("open")
    tries = w.road.sockets
    took = await w.connects("hide(false)")
    check("in view again: connected at once", took < 2500 and w.road.sockets == tries + 1, (took, w.road.sockets - tries))
    check("…the same page, with what came meanwhile", await w.shows("while away") and await w.same())
    await asyncio.sleep(1.5)
    check("…and no toast each time", await w.js("window.toasts") == [], await w.js("window.toasts"))
    await w.js("window.socket.io.reconnectionDelayMax(60000), window.socket.io.reconnectionDelay(60000), 0") # (none of its own meanwhile)
    for what, event in (("there is a network again", "new Event('online')"),
                        ("the browser shows the page as it kept it (Back)", "new PageTransitionEvent('pageshow', {persisted: true})")):
      w.road.set("closed")
      await w.until("!window.socket.connected")
      w.road.set("open")
      took = await w.connects(f"window.dispatchEvent({event})")
      check(f"{what}: connected at once too", took < 2500 and await w.same(), took)
  way(back_in_view)


def test_a_connection_that_died_unnoticed(way, check):
  """The page thinks it is connected (nothing said that it is not), slurp too: found by the silence, on its return"""
  async def died_unnoticed(w):
    await w.open()
    check("the page says now and then which messages it has (slurp keeps those after them)", await w.until("window.ackedMessageId > 1", 12))
    await w.js("hide(true)")
    w.road.set("swallows")
    await w.news("into the void")
    await asyncio.sleep(3.5)
    w.road.set("open")
    check("away over a network's change: the page still thinks it is connected", await w.js("window.socket.connected"))
    await w.js("hide(false)")
    check("in view again: a new connection, the same page; what was sent into the dead one comes again", await w.shows("into the void")
          and await w.same() and w.road.sockets == 2, w.road.sockets)
    w.road.set("closed")
    await w.until("!window.socket.connected")
    await asyncio.sleep(1)
    w.road.set("open")
    ok = await w.until("window.socket.connected", 12)
    check("…a drop after that: it reconnects by itself, as before", ok and await w.same())
    # a computer that slept with its page in view: no event says so
    before = w.road.sockets
    await w.js("(() => { const now = Date.now; Date.now = () => now.call(Date) + 3600000; })()")
    await asyncio.sleep(3)
    check("an hour's sleep: a new connection, no notice that slurp was not reachable for an hour", w.road.sockets == before + 1 and await w.same()
          and await w.js("window.socket.connected") and not await w.js(f"document.body.innerText.includes({NOTICE!r})"), w.road.sockets - before)
  way(died_unnoticed, {"SILENT = 20000": "SILENT = 3000"})


def test_a_network_that_swallows_everything(way, check):
  """NiceGUI loads the page anew when a try takes 20 s: here the browser would show its own error page, for good"""
  async def swallowed(w):
    await w.open()
    check("socket.io's own limit of a try is off", await w.until("window.socket.io.timeout() === false", 3))
    w.road.set("closed")
    await w.until("!window.socket.connected")
    w.road.set("swallows")
    before = w.road.sockets
    await asyncio.sleep(12)
    check("a try that hangs is given up for a new one", w.road.sockets - before >= 2, w.road.sockets - before)
    w.road.set("open")
    check("…so it is back soon after the network is, the same page", await w.until("window.socket.connected", 8) and await w.same())
  way(swallowed, {"SILENT = 20000": "SILENT = 3000"})


def test_only_time_in_view_counts(way, check):
  async def in_view(w):
    page = await w.open()
    w.road.set("closed")
    await w.until("!window.socket.connected")
    await w.js("hide(true)")
    await asyncio.sleep(6)
    await w.js("hide(false)")
    await asyncio.sleep(1.2)
    gone = f"document.body.innerText.includes({NOTICE!r})"
    check("in view again after minutes: not at once \"not reachable\" over the whole page", not await w.js(gone))
    check("…but once it was in view for a minute", await w.until(gone, 8))
    for scheme in ("light", "dark"):
      await w.js(f"document.body.className = document.body.className.replace(/body--(light|dark)/g, 'body--{scheme}')")
      await w.picture(f"notice-{scheme}")
      box, body = await w.js("[getComputedStyle(document.getElementById('slurp-gone')).backgroundColor, getComputedStyle(document.body).backgroundColor]")
      check(f"…its ground is the page's ({scheme})", box == body, (box, body))
    w.road.set("open")
    check("slurp answers again: the notice goes, the same page", await w.until(f"window.socket.connected && !({gone})", 12) and await w.same()
          and page is w.page)
  way(in_view, {"now - since > 60000": "now - since > 4000"})


def test_it_goes_on_asking_whether_its_page_is_there(way, check, monkeypatch):
  """Asked in the first moment of a drop the answer is yes, and NiceGUI asks no more: a page whose ticket ended after that
  stayed dimmed for good"""
  from slurp.links import holder
  monkeypatch.setattr(holder, "WEB_GRACE", 4.0)
  async def asks_again(w):
    await w.open()
    w.road.set("sockets closed")
    await w.until("!window.socket.connected")
    await asyncio.sleep(3)
    check("NiceGUI asked at once: the page is still there, nothing is loaded", await w.same())
    check("then its ticket ended: loaded anew by itself", await w.until("window.mark === undefined && window.socket", 15))
    w.road.set("open")
    check("…with its address, and it goes on", await w.until("window.socket && window.socket.connected", 15) and await w.js("location.href") == w.url,
          await w.js("location.href"))
  way(asks_again, {"LOOK = 15000": "LOOK = 3000"})


def test_a_page_left_open_while_slurp_starts_again(way, check):
  async def started_again(w):
    await w.open()
    server, holder = w.front.server, w.front.holder
    def ended():
      server.end_link("L1")
      holder.web_ui_tickets.clear() # (the holder of the slurp before: this one does not know its tickets)
    await asyncio.to_thread(ended)
    check("slurp ends: the page says so", await w.shows("Session ended."))
    await w.js("hide(true)")
    await asyncio.sleep(1)
    check("…and stays so while nobody looks at it", await w.same())
    await w.js("hide(false)")
    ok = await w.until("window.mark === undefined && window.socket && window.socket.connected", 12)
    check("in view again, slurp is there with the same link: the page is loaded anew by itself", ok and await w.shows("daint"))
    await w.js("window.mark = 'this page'")
    await asyncio.to_thread(server.end_link, "L1")
    await w.front.command("web_unlink", link="L1")
    await w.shows("Session ended.")
    await w.js("hide(true)")
    await w.js("hide(false)")
    await asyncio.sleep(1.5)
    check("…its link ended: it stays as it is, no bare refusal in its place", await w.same() and await w.shows("Session ended."))
  way(started_again)


def test_a_reload_that_was_not_announced(way, check):
  """iOS leaves beforeunload out: the page loaded anew must still be known as the same browser tab's (its shells)"""
  async def not_announced(w):
    page = await w.open(NO_BEFOREUNLOAD)
    tab = await w.js("sessionStorage.__nicegui_tab_id")
    check("in view: the page is open", tab and await w.js("sessionStorage.__nicegui_tab_closed") == "false")
    await w.browser.run(page.reload)
    ok = await w.until("window.mark === undefined && window.socket && window.socket.connected")
    check("a reload: the same browser tab", ok and await w.js("sessionStorage.__nicegui_tab_id") == tab, await w.js("sessionStorage.__nicegui_tab_id"))
    await w.js("hide(true)")
    check("out of view (a phone may throw the page away now): noted as closed", await w.js("sessionStorage.__nicegui_tab_closed") == "true")
    await w.js("hide(false)")
    check("…in view again: open", await w.js("sessionStorage.__nicegui_tab_closed") == "false")
    clients = list(w.front.server.browser_tabs.values())
    check("…slurp sees one browser tab", len(set(clients)) == 1, clients)
  way(not_announced)
