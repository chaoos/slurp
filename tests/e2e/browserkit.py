"""What the browser tests of the web UI share (test_web_*.py, web_scenarios.py): a session holder and a real browser,
each on a thread with its own event loop, for the logged-in app of a UI session (ui_scenarios.UISession), whose loop
runs Textual (with eager tasks, which aiohttp does not take).

- HolderThread: slurp's session holder (in this process, without an app in a pty: its web view only), whose socket
  the app of the session uses as its holder's (SLURP_HOLDER, its key).
- BrowserThread: Chromium, Firefox or WebKit through Playwright (headless; --headed with SLURP_HEADED=1). Its steps are
  coroutines run on its loop and awaited from the app's: run(lambda: page.goto(url)); its events too: on(page, ...).
- tunnel(): the user's ssh -L of a web link through the lab's relay, with the link's password (as the link window
  shows it).

SLURP_PHONE=1: every browser is a phone's (its size, its touch screen, its user agent) and every click is a tap in the
middle of the element, as a finger does it. context(phone=True): one such browser in an ordinary run (its clicks are the
mouse's: tap() there)."""
import asyncio
import atexit
import os
import re
import shlex
import shutil
import tempfile
import threading

from slurp.links import holder as holder_module

# Playwright looks for its browsers under $XDG_CACHE_HOME when that is set, and the UI sessions set it for slurp: the
# place they were installed to (python -m playwright install), taken before
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "ms-playwright"))


PHONE = os.environ.get("SLURP_PHONE") == "1"

# a phone's keyboard, which no browser of a test has: a page's script that says of the page what the browser says when one
# comes (it is seen less of it: the visual viewport). keyboard(px): one that high; 0: it goes
KEYBOARD = """(() => {
  const view = window.visualViewport, height = Object.getOwnPropertyDescriptor(VisualViewport.prototype, "height").get;
  let up = 0;
  window.keyboard = (px) => { up = px; view.dispatchEvent(new Event("resize")); };
  Object.defineProperty(view, "height", {get: () => height.call(view) - up, configurable: true});
})()"""


FLOW = re.compile("^flow(-narrow)?$") # (the test id of a transfer's picture: a wide page's, a phone's)

def phone_options(pw, name):
  """What a context of a phone gets: Playwright's own descriptions (their user agents follow its browsers' versions:
  Quasar looks at them), at two pixels per px (three make the traces' pictures large)"""
  if name == "firefox": # (it knows no is_mobile)
    return {"viewport": {"width": 390, "height": 844}, "has_touch": True}
  options = dict(pw.devices["iPhone 15" if name == "webkit" else "Pixel 7"])
  options.pop("default_browser_type", None)
  if name == "chromium":
    options["viewport"] = {"width": 390, "height": 844}
  return options | {"device_scale_factor": 2}

def low_screen(name):
  """A phone held sideways, for a test that pushes something (push()) -> (whether as a phone, its page's size). Only Chromium takes a finger's
  moves; the others get a desktop's low window, which is laid out as a phone too: WebKit has no wheel as a phone"""
  phone = name == "chromium"
  return phone, {"width": 844, "height": 390} if phone else {"width": 667, "height": 375}

def push(page, name, e, up):
  """A finger on e (its part in sight) moves up by so many px, down if below 0: e scrolls, or what is around it if e is at its end and lets it
  (overscroll-behavior). In WebKit the mouse's wheel does the same; Firefox's, in a test, goes on whatever e says"""
  box, height = e.bounding_box(), page.viewport_size["height"]
  x, y = box["x"] + box["width"] / 2, (max(box["y"], 0) + min(box["y"] + box["height"], height)) / 2
  if name == "chromium":
    cdp = page.context.new_cdp_session(page)
    touch = lambda kind, *at: cdp.send("Input.dispatchTouchEvent", {"type": f"touch{kind}", "touchPoints": [{"x": x, "y": to} for to in at]})
    touch("Start", y)
    for k in range(1, 11):
      touch("Move", y - up * k / 10)
    touch("End")
    cdp.detach()
  else:
    page.mouse.move(x, y)
    page.mouse.wheel(0, up)
  page.wait_for_timeout(500) # (it glides)

# a finger from the middle of the screen, or (x, y), that rests there for so many ms, none, goes by so many px, 200 down, and is lifted, or ends as said
# (anew: what is under it is drawn anew meanwhile): a view that is pulled down loads again (slurp/web/pull.py). page.evaluate(PULL, {…}) of either API, in
# every browser: its events are the page's own making
PULL = """async (how) => {
  const {x, y, by, ends, fingers, rest, anew} = {x: innerWidth / 2, y: innerHeight / 2, by: [0, 200], ends: "touchend", fingers: 1, rest: 0, ...how};
  const on = document.elementFromPoint(x, y);
  const say = (type, part) => {
    const at = [...Array(fingers).keys()].map((n) => ({identifier: n, target: on, clientX: x + 40 * n + by[0] * part, clientY: y + by[1] * part}));
    on.dispatchEvent(Object.assign(new Event(type, {bubbles: true, cancelable: true}), {touches: type === ends ? [] : at, targetTouches: type === ends ? [] : at, changedTouches: at}));
  };
  say("touchstart", 0);
  if (rest) await new Promise((done) => setTimeout(done, rest));
  for (let k = 1; k <= 10; k++) {
    say("touchmove", k / 10);
    await new Promise((done) => setTimeout(done, 10));
    if (anew && k === 3) on.replaceWith(on.cloneNode(true)); // (its events go on, but no longer to the page)
  }
  say(ends, 1);
}"""

def finger(page, name, x, y, by=(0, 200), ends="touchend"):
  """The same with Chromium's own touches, which also scroll what lets them (sync API); in the other browsers PULL"""
  if name != "chromium":
    page.evaluate(PULL, {"x": x, "y": y, "by": by, "ends": ends})
    return
  cdp = page.context.new_cdp_session(page)
  touch = lambda kind, *at: cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x + by[0] * part, "y": y + by[1] * part} for part in at]})
  touch("touchStart", 0)
  for k in range(1, 11):
    touch("touchMove", k / 10)
    page.wait_for_timeout(10)
  touch("touchEnd" if ends == "touchend" else "touchCancel")
  cdp.detach()

# a tap that opens a tooltip empties the selection (Quasar), and a browser that is driven is given the focus again with each
# touch: it then shows the caret of the field in focus, i.e. scrolls to it. If that one is out of sight, the page moved between
# the finger's down and up, and the tap was of nothing (no phone does that): the caret of a field in focus stays
KEEP_CARET = """(() => {
  const empty = Selection.prototype.empty;
  Selection.prototype.empty = function() { if (!document.activeElement?.matches("input, textarea")) empty.call(this); };
})()"""

# what slurp says lets a tap through for its first half second (slurp/web/narrow.py): a tap at its end would go to the notice, no longer to what it was for
SAID = "() => !document.getAnimations().some((a) => a.animationName === 'slurp-said')"

def clicks_are_taps():
  """Locator.click of the async API taps (once per process), but a right or a double click"""
  from playwright.async_api import Locator
  if getattr(Locator, "slurp_click", None) is not None:
    return
  Locator.slurp_click = click = Locator.click
  async def tapped(self, **options):
    if options.get("button", "left") != "left" or options.get("click_count", 1) != 1:
      return await click(self, **options)
    known = ("force", "modifiers", "no_wait_after", "position", "timeout", "trial")
    await self.page.wait_for_function(SAID)
    await self.tap(**{name: value for name, value in options.items() if name in known})
  Locator.click = tapped


class HolderThread:
  """A session holder on a thread of its own, its socket in a short directory of its own"""
  def __init__(self):
    self.folder = tempfile.mkdtemp(prefix="slurp-h-")
    atexit.register(shutil.rmtree, self.folder, ignore_errors=True)
    self.path = os.path.join(self.folder, "h.sock")
    self.loop = self.holder = self.server = None

  def start(self):
    ready = threading.Event()
    def run():
      self.loop = asyncio.new_event_loop()
      asyncio.set_event_loop(self.loop)
      self.holder = holder_module.Holder(self.path, [])
      self.holder.master = os.openpty()[0] # (no app in a pty: the terminal page's views get nothing from it)
      self.server = self.loop.run_until_complete(asyncio.start_unix_server(self.holder.serve_socket, path=self.path))
      ready.set()
      self.loop.run_forever()
    self.thread = threading.Thread(target=run, name="test-holder", daemon=True)
    self.thread.start()
    if not ready.wait(20):
      raise RuntimeError("the holder did not start")
    return self

  def attach_app(self):
    """The app of this process: its holder is this one (its socket, the key the holder gave it)"""
    os.environ["SLURP_HOLDER"], os.environ["SLURP_HOLDER_KEY"] = self.path, self.holder.key
    holder_module._channel = None
    holder_module.take_key()

  def detach_app(self):
    os.environ.pop("SLURP_HOLDER", None)
    os.environ.pop("SLURP_HOLDER_KEY", None)
    if holder_module._channel is not None:
      holder_module._channel.close()
    holder_module._channel, holder_module._key = None, None

  async def call(self, coro_fn):
    """Run coro_fn() on the holder's loop, from another loop"""
    return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(coro_fn(), self.loop))

  def stop(self):
    async def end():
      async with self.holder.web_lock:
        await self.holder.web_stop()
      self.server.close()
    try:
      asyncio.run_coroutine_threadsafe(end(), self.loop).result(30)
    finally:
      self.loop.call_soon_threadsafe(self.loop.stop)
      self.thread.join(10)


class BrowserThread:
  """A browser through Playwright on a thread of its own. Every context records a trace; finish() keeps them when a
  check failed (playwright show-trace), next to the session's screenshots, and checks that no script of a page failed.
  resolve: host names this browser finds at 127.0.0.1 (a Cloudflare address in the lab; not in WebKit)."""
  def __init__(self, name, out, resolve=()):
    self.name, self.out = name, out
    self.contexts = []
    self.errors = [] # what the scripts of its pages threw
    self.options = {}
    if resolve and name == "chromium":
      self.options["args"] = ["--host-resolver-rules=" + ",".join(f"MAP {h} 127.0.0.1" for h in resolve)]
    elif resolve and name == "firefox":
      self.options["firefox_user_prefs"] = {"network.dns.localDomains": ",".join(resolve)}
    elif resolve:
      raise ValueError(f"{name} cannot map a host name to this machine")

  def start(self):
    if PHONE:
      clicks_are_taps()
    ready = threading.Event()
    failed = []
    def run():
      self.loop = asyncio.new_event_loop()
      asyncio.set_event_loop(self.loop)
      async def launch():
        from playwright.async_api import async_playwright
        self.pw = await async_playwright().start()
        headed = os.environ.get("SLURP_HEADED") == "1"
        self.browser = await getattr(self.pw, self.name).launch(headless=not headed, slow_mo=500 if headed else 0, **self.options)
      try:
        self.loop.run_until_complete(launch())
      except BaseException as e:
        failed.append(e)
        if getattr(self, "pw", None) is not None: # (Playwright's driver started, the browser not: the driver ends too)
          try:
            self.loop.run_until_complete(self.pw.stop())
          except BaseException:
            pass
        ready.set()
        return
      ready.set()
      self.loop.run_forever()
    self.thread = threading.Thread(target=run, name=f"test-{self.name}", daemon=True)
    self.thread.start()
    ready.wait(60)
    if failed:
      raise RuntimeError(f"{self.name} did not start (python -m playwright install {self.name}): {failed[0]}")
    return self

  async def run(self, coro_fn):
    """coro_fn() on the browser's loop (Playwright's objects belong to it) -> its result"""
    async def step():
      return await coro_fn()
    return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(step(), self.loop))

  async def on(self, target, event, handler):
    """target.on(event, handler) on the browser's loop: a page's subscription is a message to Playwright's driver, and
    from another thread its answer could come before Playwright had noted the message (then 'Cannot find command to
    respond', raised at the next step)"""
    async def subscribe():
      target.on(event, handler)
    await self.run(subscribe)

  @staticmethod
  def failed_script(error, errors):
    """What a page's script threw into errors, but the browser's notice that a ResizeObserver's notifications waited for
    the next frame ('ResizeObserver loop completed with undelivered notifications'): the spec's, not an error of the page
    (WebKit reports it as one)"""
    if not error.startswith("ResizeObserver loop"):
      errors.append(error)

  async def collect_errors(self, page, errors):
    """The page's errors into errors (all pages' are in self.errors)"""
    await self.on(page, "pageerror", lambda e: self.failed_script(str(e), errors))

  async def context(self, phone=False, **options):
    """A new browser (its own cookies): a context of this browser, its trace recorded; phone: a phone's (as each with
    SLURP_PHONE=1)"""
    if PHONE or phone:
      options = phone_options(self.pw, self.name) | options
    async def make():
      ctx = await self.browser.new_context(**options)
      ctx.set_default_timeout(20000)
      ctx.on("weberror", lambda e: self.failed_script(e.error.stack or str(e.error), self.errors))
      if PHONE or phone:
        await ctx.add_init_script(KEEP_CARET)
      await ctx.tracing.start(screenshots=True, snapshots=True, sources=False)
      return ctx
    ctx = await self.run(make)
    self.contexts.append(ctx)
    return ctx

  async def finish(self, keep, label, check=None):
    """No script of its pages failed (check: the test's, else the UI session's). The contexts closed, their traces kept
    (keep: a check failed) as <out>/<label>-<n>.zip"""
    if check is None:
      from ui_scenarios import check
    keep = not check("no script of the page failed", not self.errors, self.errors) or keep
    for i, ctx in enumerate(self.contexts):
      path = os.path.join(self.out, f"{label}-{self.name}-{i}.zip") if keep else None
      async def end(ctx=ctx, path=path):
        try:
          await ctx.tracing.stop(path=path)
        finally:
          await ctx.close()
      try:
        await self.run(end)
      except Exception:
        pass
    self.contexts = []

  def stop(self):
    async def end():
      await self.browser.close()
      await self.pw.stop()
    try:
      asyncio.run_coroutine_threadsafe(end(), self.loop).result(30)
    except Exception:
      pass
    finally:
      self.loop.call_soon_threadsafe(self.loop.stop)
      self.thread.join(10)


def tunnel(link, local, known):
  """The user's ssh -L of a web link (its command in the link window, at another local port), with its password"""
  from linkkit import client_env, Term
  from slurp.links import share as sh
  command = sh.client_commands(link)[0][1].replace("8000:", f"{local}:", 1)
  argv = shlex.split(command)
  argv = [argv[0], "-o", f"UserKnownHostsFile={known}", "-o", "StrictHostKeyChecking=accept-new", "-o",
          "ExitOnForwardFailure=yes", *argv[1:]]
  return Term(argv, client_env(link.password))


class TlsEdge:
  """Cloudflare's edge, as far as the lab goes: HTTPS for a link's address (a certificate of its own) at a local port,
  relayed as it is to the holder (cloudflared's part). Run it on the holder's loop: holder.call(edge.start)."""
  def __init__(self, host, target):
    self.host, self.target = host, target
    self.port, self.server = 0, None

  def certificate(self):
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, self.host)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(self.host)]), critical=False).sign(key, hashes.SHA256()))
    folder = tempfile.mkdtemp(prefix="slurp-edge-")
    certfile, keyfile = os.path.join(folder, "cert.pem"), os.path.join(folder, "key.pem")
    open(certfile, "wb").write(cert.public_bytes(serialization.Encoding.PEM))
    open(keyfile, "wb").write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption()))
    return certfile, keyfile

  async def start(self):
    import ssl
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    files = self.certificate()
    context.load_cert_chain(*files)
    shutil.rmtree(os.path.dirname(files[0]))
    self.server = await asyncio.start_server(self.relay, "127.0.0.1", 0, ssl=context)
    self.port = self.server.sockets[0].getsockname()[1]
    return self.port

  async def relay(self, reader, writer):
    try:
      up_reader, up_writer = await asyncio.open_connection("127.0.0.1", self.target)
    except OSError:
      writer.close()
      return
    await self.pipes(reader, writer, up_reader, up_writer)

  @staticmethod
  async def pipes(reader, writer, up_reader, up_writer):
    async def pipe(a, b):
      try:
        while data := await a.read(65536):
          b.write(data)
          await b.drain()
      except Exception:
        pass
      finally:
        b.close()
    await asyncio.gather(pipe(reader, up_writer), pipe(up_reader, writer))

  async def stop(self):
    if self.server is not None:
      self.server.close()
