"""A tab's login in a browser: the shared one (cluster.login_terminal belongs to the tab's connection, not to a view;
an automatic reconnect starts one with no view asking, and it may ask for 2FA). The browser shows it at its size and
never resizes it (the TUI's pane does), first its screen as it is, then its output as it comes; a new login (Log in
again, a reconnect) is drawn anew. The browser's keys go to it, without xterm.js's own answers to terminal queries:
the login's screen in the app answers those already (a second answer would reach ssh as typed input)."""

import codecs
import re
from .busy import busy_click

# xterm.js's answers: device attributes (\e[?…c, \e[>…c), the cursor position (\e[r;cR), colours (OSC 10/11 rgb:…)
ANSWERS = re.compile(r"\x1b\[[?>][\d;]*c|\x1b\[\d+;\d+R|\x1b\]\d+;rgb:[0-9a-fA-F/]+(?:\x07|\x1b\\)")

# (focused once it is shown: its card may become visible in the same update; a few frames, until xterm.js is there)
FOCUS = """(() => {
  let tries = 0;
  const go = () => {
    const c = getElement(ID), t = c && c.terminal, el = document.getElementById("ng-ID");
    if (t && el && el.offsetParent !== null) { t.focus(); return; }
    if (++tries < 60) requestAnimationFrame(go);
  };
  go();
})()"""


class LoginView:
  """One browser's view of a tab's login (core: the app's WebCore, hub: the pages' subscriptions)"""

  def __init__(self, core, hub, client, uid, on_change=None, cloudflare=None):
    """cloudflare: a coroutine function -> whether the page came through a Cloudflare web link (asked when a login is
    first shown: what is typed in it passes Cloudflare then, said over the terminal); None: not asked"""
    from nicegui import background_tasks, core as nicegui, ui # (NiceGUI is imported by server.import_nicegui first)
    from .hub import when_gone
    self.core, self.client, self.uid, self.on_change, self.cloudflare = core, client, uid, on_change, cloudflare
    self.loop = nicegui.loop
    self.session = None  # the login it shows (its id), None: none
    self.done, self.code = False, None
    self.over = False    # end() was called: it shows nothing more
    self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
    with ui.card().classes("w-full q-pa-sm") as self.card:
      with ui.row().classes("items-center w-full no-wrap"):
        self.title = ui.label("").classes("font-bold")
        self.state = ui.label("").classes("text-grey-7")
        ui.space()
        self.again = ui.button("Log in again", on_click=busy_click(self.log_in_again)).props("flat dense no-caps")
        self.again.visible = False
        ui.button("✕", on_click=busy_click(self.give_up)).props("flat dense").tooltip("close the login: this gives up the connection")
      from .tabs import cloudflare_note # (a passphrase, a password, a one-time code is typed below: decision L1.10 of M5)
      self.note = cloudflare_note()
      self.note.visible = False
      self.term = ui.xterm({"cols": 100, "rows": 30, "scrollback": 1000}, on_data=self.typed)
    self.unsubscribe = hub.subscribe(client, uid, "login", self.login_event)
    # (its page gone: the app no longer sends it the login's output; until end(), which says so itself)
    self.forget = when_gone(client, lambda: background_tasks.create(self.core.login_unview(self.sink), name="login view gone"))

  # ---- from the app (the sink is called on Textual's loop: hand it over to NiceGUI's)
  def sink(self, kind, data):
    try:
      self.loop.call_soon_threadsafe(self.show, kind, data)
    except RuntimeError: # (NiceGUI's loop ended)
      pass

  async def end(self):
    """It is no longer shown (a dialog that closes; its page stays): it hears no more of the tab's logins, and the
    app no longer sends it the login's output"""
    self.over, self.on_change = True, None
    self.unsubscribe()
    self.forget() # (the page no longer keeps it, nor tells the app again when it goes)
    try:
      await self.core.login_unview(self.sink)
    except RuntimeError: # (slurp is ending)
      pass

  def show(self, kind, data):
    if self.client.is_deleted or self.over:
      return
    with self.client:
      if kind == "data":
        text = self.decoder.decode(data)
        if text:
          self.term.write(text)
      elif kind == "size":
        self.term.run_terminal_method("resize", *data)
      elif kind == "ended":
        self.done, self.code = True, data
        self.ended()
      elif kind == "reset":
        self.draw(data)

  def login_event(self, event):
    """A new login of the tab (drawn anew), or none any more"""
    from nicegui import background_tasks
    kind, _ = event
    if kind == "new":
      background_tasks.create(self.attach(), name="login view")
    elif kind == "gone":
      self.session = None
      if self.on_change is not None:
        self.on_change()

  async def attach(self):
    """Show the tab's login as it is now, and follow it -> whether there is one (the app's sink draws it: "reset",
    ahead of its output that follows)"""
    if self.over:
      return False
    if self.cloudflare is not None: # (once: a page's link does not change)
      ask, self.cloudflare = self.cloudflare, None
      self.note.visible = bool(await ask())
      if self.client.is_deleted or self.over:
        return False
    got = await self.core.login_view(self.uid, self.sink)
    if self.client.is_deleted:
      return False
    if self.over: # (ended while the app was asked: its tap goes again)
      await self.core.login_unview(self.sink)
      return False
    if got is None:
      self.session = None
      return False
    return True

  def draw(self, got):
    """A login as it is now (its snapshot, size, end): drawn anew"""
    self.session, self.done, self.code = got["session"], got["done"], got["code"]
    self.decoder.reset()
    self.title.text = got["title"]
    cols, rows = got["size"] or (100, 30)
    self.term.run_terminal_method("reset")
    self.term.run_terminal_method("resize", cols, rows)
    self.term.write(got["snapshot"].decode(errors="replace"))
    self.ended() if self.done else self.running()
    if not self.done:
      self.focus()

  def focus(self):
    """The keys go to the login at once (its passphrase, its code), without a click into it: once the browser shows it
    (its card was just made visible)"""
    self.client.run_javascript(FOCUS.replace("ID", str(self.term.id)))
    if self.on_change is not None:
      self.on_change()

  def running(self):
    self.state.text = ""
    self.again.visible = False

  def ended(self):
    self.state.text = f"ended (exit code {self.code})" if self.code is not None else "ended"
    self.again.visible = True

  # ---- from the browser
  async def typed(self, e):
    data = ANSWERS.sub("", e.data)
    if data and self.session is not None and not self.done:
      await self.core.login_write(self.uid, data.encode())

  async def log_in_again(self):
    await self.core.login_again(self.uid)

  async def give_up(self):
    await self.core.login_close(self.uid)
