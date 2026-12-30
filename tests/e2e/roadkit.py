"""A page of the web UI in a real browser, through a real holder, over a way that can be cut, slowed down, or swallow what goes
over it (Road); for test_web_away.py and test_web_typed.py (the fixture way: conftest.py). No cluster: the app's side is the
one of tests/web (nicekit.FakeCore). A headless browser always shows its page, so the page is told that it is hidden (HIDE)."""
import asyncio
import json
import os
import sys
import time

from browserkit import BrowserThread

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")) # (nicekit and its fakes)

HIDE = """(() => {
  window.hiddenNow = false;
  const real = Object.getOwnPropertyDescriptor(Document.prototype, "visibilityState").get; // (hidden as the page goes)
  const state = () => window.hiddenNow ? "hidden" : real.call(document);
  Object.defineProperty(document, "visibilityState", {configurable: true, get: state});
  Object.defineProperty(document, "hidden", {configurable: true, get: () => state() === "hidden"});
  window.hide = yes => { window.hiddenNow = yes; document.dispatchEvent(new Event("visibilitychange")); };
})()"""

def silent(*events):
  """The browser does not say these (iOS leaves beforeunload out, by which NiceGUI notes that the page was closed; no browser
  says anything when it throws a page away)"""
  return """(() => {
  const add = window.addEventListener, none = %s;
  window.addEventListener = function (kind, ...rest) { if (!none.includes(kind)) add.call(this, kind, ...rest); };
  for (const kind of none) Object.defineProperty(window, "on" + kind, {set: () => {}, get: () => null});
})()""" % json.dumps(events)

def pointer(kind):
  """What the browser is pointed with: "coarse" (a finger), "fine" (a mouse), whatever its screen is"""
  return """(() => {
  const real = window.matchMedia;
  window.matchMedia = q => { const m = /^\\(pointer: (\\w+)\\)$/.exec(q); return m ? {matches: m[1] === %s} : real.call(window, q); };
})()""" % json.dumps(kind)


class Road:
  """The way from the browser to the holder: "open"; "closed" (every connection ends at once); "sockets closed" (the
  page's address answers, its socket does not come through); "swallows" (connections are taken, and nothing comes
  through, also of those there were: they stay dead when it is open again); "held" (nothing comes through before it is another one:
  then all of it does). delay: seconds that all takes, each way; hangs(line): whether a request, by its first line, is one whose
  connection swallows all from then on"""
  def __init__(self, target):
    self.target, self.mode = target, "open"
    self.open, self.dead, self.sockets = set(), set(), 0 # (sockets: how many were tried)
    self.delay, self.free = 0.0, asyncio.Event() # (free: not held)
    self.free.set()
    self.hangs = lambda line: False

  async def start(self):
    self.server = await asyncio.start_server(self.passed_on, "127.0.0.1", 0)
    self.port = self.server.sockets[0].getsockname()[1]
    return self

  def set(self, mode):
    self.mode = mode
    (self.free.clear if mode == "held" else self.free.set)()
    if mode == "swallows":
      self.dead |= self.open
    elif mode not in ("open", "held"):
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
      if self.mode == "swallows" or self.hangs(first.split(b"\r\n", 1)[0]):
        self.dead.add(writer)
      up_reader, up = await asyncio.open_connection("127.0.0.1", self.target)
      await self.free.wait()
      if writer not in self.dead:
        up.write(first)
      def then(fn, *args): # (in the order they came)
        if self.delay:
          asyncio.get_running_loop().call_later(self.delay, fn, *args)
        else:
          fn(*args)
      async def pipe(source, sink):
        try:
          while data := await source.read(65536):
            if source is reader and self.hangs(data.split(b"\r\n", 1)[0]):
              self.dead.add(writer)
            await self.free.wait()
            if writer not in self.dead:
              then(sink.write, data)
              await sink.drain()
        except (OSError, asyncio.CancelledError):
          pass
        finally:
          if writer not in self.dead:
            then(sink.close)
      await asyncio.gather(pipe(reader, up), pipe(up_reader, writer))
      await asyncio.sleep(self.delay)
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


def run_way(browser_name, out, monkeypatch, check, scenario, times=None):
  """scenario(way) with a Way of its own; times: what the page's script waits for, in place of its own (ms)"""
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
