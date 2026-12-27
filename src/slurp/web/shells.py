"""A browser's own shells: the tab's shell (Shell on the cluster) and a running job's node shells, each in a pseudo
terminal of its own (slurp/shells.py: Pty) whose output goes to the page's terminal as it comes (ui.xterm: xterm.js
draws it, slurp emulates nothing here), and the page's keys and size back. They are this browser tab's: a shell started
in the TUI is not shown here, nor one of another browser, nor the reverse.

They belong to the browser tab, not to its page (a reload makes a new page): they are kept by the web link the page
came through and NiceGUI's id of the browser tab (the same across reloads, a new one in a duplicated tab). When the page
loses its connection (a reload, a closed browser tab, a locked phone) they keep running for "web_shell_minutes"
(Options), a short drop's time at least (away.RECONNECT: 0 is that), and a page of the same browser tab that comes back
meanwhile gets them back: their subtabs, what they wrote meanwhile (the latest output, from a line start, the terminal
modes set before it first), then live. An ended one keeps its screen until then. NiceGUI may keep the page itself for
longer than that (pages.py): when it is back, their subtabs say that they ended, with Start again. They end with their
subtab (✕), their tab, their web link and the web UI (slurp's end).

Everything here runs on NiceGUI's loop, and nothing waits on it (the shells' ends are polled, slurp/shells.py)."""

import asyncio
import codecs
import itertools
import re
import time

from . import away, termkeys, theme
from ..config import web_shell_seconds
from ..shells import TERMINAL_HELP_KIND, Pty, closes_when_ended, node_shell, numbered, scrollback_lines, shell_argv, shell_kind, shell_place, tab_shell
from .joblist import STYLE_CLASS
from .help import help_corner
from .toast import toast
from .clipboard import show_copied


REPLAY = 1 << 20          # bytes of a shell's latest output kept for a page that comes back (cut at a line start)
FLUSH = 0.02              # seconds a shell's output is gathered before it goes to the page (one message, not one per read)
WRITE_CHUNK = 256 * 1024  # characters per message to the page (a replay is sent in parts this size)
UNANSWERED = 256 * 1024   # bytes of output the page may be behind: then the shell is not read until it says it took them
ANSWER_WAIT = 10.0        # seconds that answer is waited for (then the shell is read again all the same)
SIZE_WAIT = 5.0           # seconds a new shell waits for its terminal's size in the page (then it starts at 80x24)
CLAIM_WAIT = 5.0          # seconds a page waits for the page before it of the same browser tab to go (a reload over a
                          # relay: the old page's socket may close only after the new one's opened)
TAB_CHECK = 2.0           # seconds between the checks that the tabs of the shells are still there
QUESTIONS = itertools.count(1)

# the terminal's private modes a replay sets first (the output that set them may be cut off): the alternate screens
# first, then cursor keys, wrapping, the cursor, the mouse, focus events, bracketed paste
MODES = re.compile(rb"\x1b\[\?([\d;]*)([hl])|\x1bc")
TRACKED = (1049, 1047, 47, 1, 7, 25, 1000, 1002, 1003, 1004, 1005, 1006, 1015, 2004)
ON_BY_DEFAULT = (7, 25)

def track_modes(modes, data):
  """The modes data sets (number -> on), into modes; a full reset (ESC c) clears them"""
  for m in MODES.finditer(data):
    if m.group(0) == b"\x1bc":
      modes.clear()
      continue
    for n in m.group(1).split(b";"):
      if n.isdigit() and int(n) in TRACKED:
        modes[int(n)] = m.group(2) == b"h"

def modes_text(modes):
  """The sequences that set those modes in a new terminal (those that are not as a new one has them)"""
  return "".join(f"\x1b[?{n}{'h' if modes[n] else 'l'}" for n in TRACKED if n in modes and modes[n] != (n in ON_BY_DEFAULT))

class Replay:
  """A shell's latest output (at most REPLAY bytes, from a line start) and the modes set before it: what a new terminal
  draws to show the shell as it is; and where in all of its output it is (for a terminal that missed only a part)"""
  def __init__(self):
    self.clear()

  def clear(self):
    self.data, self.start, self.modes = bytearray(), 0, {}

  @property
  def end(self):
    return self.start + len(self.data)

  def add(self, chunk):
    self.data += chunk
    if len(self.data) > REPLAY:
      cut = len(self.data) - REPLAY * 3 // 4
      line = self.data.find(b"\n", cut)
      cut = line + 1 if line >= 0 else cut
      track_modes(self.modes, self.data[:cut])
      del self.data[:cut]
      self.start += cut

  def since(self, offset):
    """The output from offset on (None: that is not kept any more)"""
    return bytes(self.data[offset - self.start:]) if offset >= self.start else None

  def drawn(self):
    """What draws it in a new terminal: the modes, then the output kept"""
    return modes_text(self.modes).encode() + bytes(self.data)

class Shell:
  """A shell of a browser tab: its command in a pseudo terminal (a new one at Start again), its latest output, and its
  subtab in the page that has it now (if any)"""
  ids = itertools.count(1)

  def __init__(self, owner, uid, args, title, connection):
    self.id = next(Shell.ids)
    self.owner = owner # its BrowserTab
    self.uid, self.args, self.title, self.connection = uid, list(args), title, connection
    self.kind = shell_kind(args, connection)
    self.pty = None
    self.output = Replay()
    self.view = None   # its ShellView, in the page that has it
    self.size = (80, 24)
    self.timed_out = None # the terminal that ended because the shells' time was up (BrowserTab.time_up)

  @property
  def done(self):
    return self.pty is not None and self.pty.done

  @property
  def code(self):
    return self.pty.code if self.pty is not None else None

  def start(self):
    ptys = self.owner.registry.ptys
    pty = self.pty = Pty(shell_argv(self.connection, self.args), lambda data: self.wrote(pty, data), lambda code: self.ended(pty, code))
    ptys.add(pty)
    pty.start(*self.size)

  def wrote(self, pty, data):
    if pty is self.pty:
      self.output.add(data)
      if self.view is not None:
        self.view.more()

  def ended(self, pty, code):
    self.owner.registry.ptys.discard(pty)
    if pty is not self.pty:
      return
    started = getattr(pty, "started", None)
    if pty is not self.timed_out and closes_when_ended(code, None if started is None else time.monotonic() - started): # (exit, Ctrl-D: its subtab goes)
      self.owner.close(self)
    elif self.view is not None:
      self.view.show_state()
      termkeys.rest(self.view.term)

  def resize(self, cols, rows):
    size = Pty.bounded(cols, rows)
    if size is not None:
      self.size = size
      if self.pty is not None:
        self.pty.resize(*size)

  def hold(self, on):
    """Not read while its page is behind (on), read again (off)"""
    if self.pty is not None:
      self.pty.pause() if on else self.pty.resume()

  def end(self):
    if self.pty is not None:
      self.pty.terminate()

  def time_up(self):
    """It ends, its subtab stays: its page may come back (it says so then, with Start again)"""
    self.timed_out = self.pty
    self.end()

class BrowserTab:
  """The shells of one browser tab (key: the web link and NiceGUI's id of the browser tab), the page that has them now,
  and their end once their time without a page's connection is up. It stays in the registry as long as a page has it:
  what ends all shells of a web link finds them there, also one opened after the page came back"""
  def __init__(self, registry, key):
    self.registry, self.key = registry, key
    self.items = []   # its shells, in the order they were opened
    self.page = None  # the ShellPage that has them (None: their page went)
    self.timer = None # (a handle of the loop) their end, once their page lost its connection
    self.over = False # their time was up while NiceGUI still keeps their page: they ended, their subtabs are still there
    self.shown = None # the shell its page showed when it went (the next page shows it again)

  def take(self, page):
    old = self.page
    if old is not None and old is not page:
      old.lose(self)
    self.page = page
    self.back()

  def back(self):
    """A page with its connection has them: their time does not run"""
    self.over = False
    if self.timer is not None:
      self.timer.cancel()
      self.timer = None

  def wait(self):
    """Their page lost its connection: they end when their time is up (the setting, as it is now), counted from now, not
    from when NiceGUI gives the page up"""
    if self.timer is None and not self.over:
      self.timer = asyncio.get_running_loop().call_later(max(web_shell_seconds(), away.RECONNECT), self.time_up)

  def time_up(self):
    self.timer = None
    if self.page is None:
      self.end()
      return
    self.over = True
    for shell in list(self.items):
      shell.time_up()

  def left(self):
    """No page has them any more"""
    self.page = None
    if self.over or not self.items:
      self.end()
    else:
      self.wait()

  def close(self, shell):
    """A shell ends, its subtab goes"""
    shell.end()
    if shell in self.items:
      self.items.remove(shell)
    if shell.view is not None:
      shell.view.remove()
    if not self.items and self.page is None:
      self.registry.drop(self)

  def end(self):
    """All of them end (their time is up, their web link ended, the web UI stops)"""
    if self.timer is not None:
      self.timer.cancel()
      self.timer = None
    for shell in list(self.items):
      self.close(shell)
    if self.page is None:
      self.registry.drop(self)

class ShellPage:
  """A page's side of its browser tab's shells: it finds them once its socket is up (only then the browser tab's id is
  known), shows each in the panel of its tab (made now, or when the tab is first shown), and lets go of them when it
  goes"""
  def __init__(self, registry, view):
    self.registry, self.view, self.client = registry, view, view.client
    self.tab = None # its BrowserTab
    self.ready = asyncio.Event() # (set once it has it)
    self.views = {} # shell id -> its ShellView on this page
    self.client.on_connect(self.connected)
    self.client.on_disconnect(self.disconnected)
    self.client.on_delete(self.deleted)
    if self.client.has_socket_connection: # (made after its socket came up: a page that had no tab at first)
      from nicegui import background_tasks
      background_tasks.create(self.connected(), name="shells of a page", context=self.client)

  @property
  def live(self):
    return not self.client.is_deleted and self.client.has_socket_connection

  async def connected(self):
    """Its socket is up: the shells of its browser tab, unless another page of that browser tab is there and has
    some (then shells of its own); after a short drop, the same page goes on (what came meanwhile)"""
    from .server import socket_header
    if self.tab is not None:
      if self.tab.page is self:
        self.tab.back()
        for view in list(self.views.values()):
          view.resume()
      return
    client = self.client
    link, tab_id = self.registry.server.pages.get(client.id), client.tab_id
    if link is None or tab_id is None or socket_header(client, b"x-slurp-link") != link:
      return # (a socket of another web link: the page loads again, WebServer.page_opened)
    key = (link, tab_id)
    tab = self.registry.tabs.get(key)
    if tab is not None and tab.page not in (None, self) and tab.page.live and tab.items:
      loop = asyncio.get_running_loop()
      deadline = loop.time() + CLAIM_WAIT
      while tab.page is not None and tab.page.live and loop.time() < deadline:
        await asyncio.sleep(0.1)
      if tab.page is not None and tab.page.live:
        key = (link, tab_id, client.id)
    if client.is_deleted:
      return
    self.claim(key)

  def claim(self, key):
    tab = self.registry.tabs.get(key)
    if tab is None:
      tab = self.registry.tabs[key] = BrowserTab(self.registry, key)
    shown, tab.shown = tab.shown, None
    tab.take(self)
    self.tab = tab
    self.ready.set()
    with self.client:
      for panel in list(self.view.panels.values()):
        self.show_shells(panel)
      self.show_again(shown)

  async def claimed(self):
    """Its browser tab's shells, once it has them (a new shell joins them) -> whether it has them"""
    try:
      await asyncio.wait_for(self.ready.wait(), CLAIM_WAIT + 3)
    except TimeoutError:
      pass
    if self.tab is None and self.ready.is_set() and self.live: # (another page of its browser tab took them: its own)
      self.claim((self.registry.server.pages.get(self.client.id, ""), self.client.tab_id, self.client.id))
    return self.tab is not None

  def show_shells(self, panel):
    """The shells of the panel's tab, each in a subtab of the panel (those not shown yet), as they are"""
    if self.tab is None:
      return
    for shell in list(self.tab.items):
      if shell.uid == panel.uid and shell.id not in self.views:
        self.attach(shell, panel).draw()

  def attach(self, shell, panel, select=False):
    if shell.view is not None:
      shell.view.remove()
    view = self.views[shell.id] = ShellView(self, shell, panel)
    shell.view = view
    if select:
      panel.subtabs.set_value(view.name)
    else:
      view.box.visible = panel.subtabs.value == view.name
    return view

  def show_again(self, shell_id):
    """After a reload: the shell the page before showed, shown again (its tab, its subtab)"""
    shell = next((s for s in self.tab.items if s.id == shell_id), None)
    view = self.view
    if shell is None or shell.uid not in view.rows:
      return
    if view.shown != shell.uid:
      view.tabs.set_value(str(shell.uid)) # (its panel is made: the shells of the tab come into it)
    panel = view.panels.get(shell.uid)
    if panel is not None and f"shell {shell.id}" in panel.views:
      panel.subtabs.set_value(f"shell {shell.id}")

  def shown_shell(self):
    """The shell this page shows now (None: none)"""
    panel = self.view.panels.get(self.view.shown)
    value = panel.subtabs.value if panel is not None else None
    view = next((v for v in self.views.values() if v.name == value and v.panel is panel), None)
    return view.shell.id if view is not None else None

  def disconnected(self):
    """Its socket dropped (a reload, a closed browser tab; or a drop it comes back from): nothing is sent to it
    meanwhile, and its shells' time runs"""
    if self.client.has_socket_connection: # (it is back already, with a new one: the old one was found dead only now)
      return
    if self.tab is not None and self.tab.page is self:
      self.tab.shown = self.shown_shell()
      for view in self.views.values():
        view.pause()
      self.tab.wait()

  def deleted(self):
    """The page went for good: its shells run on for the rest of their time, unless another page of the browser tab has
    them"""
    self.registry.pages.pop(self.client.id, None)
    for view in list(self.views.values()):
      view.gone()
    self.views.clear()
    tab, self.tab = self.tab, None
    if tab is not None and tab.page is self:
      tab.left()

  def lose(self, tab):
    """Another page of the browser tab took its shells: their subtabs go from this one"""
    for view in list(self.views.values()):
      view.remove()
    self.views.clear()
    if self.tab is tab:
      self.tab = None

class BrowserShells:
  """The browser shells of the web UI (of a WebServer): by browser tab, and the pages that show them"""
  def __init__(self, server):
    self.server = server
    self.tabs = {}    # (web link, tab id[, client id]) -> BrowserTab
    self.pages = {}   # NiceGUI client id -> ShellPage
    self.ptys = set() # the pseudo terminals whose commands have not ended
    self.checking = None # (a handle of the loop) the next check that the tabs of the shells are still there

  def page_of(self, view):
    page = self.pages.get(view.client.id)
    if page is None:
      page = self.pages[view.client.id] = ShellPage(self, view)
    return page

  def drop(self, tab):
    if self.tabs.get(tab.key) is tab:
      del self.tabs[tab.key]

  def watch_tabs(self):
    if self.checking is None:
      self.checking = asyncio.get_running_loop().call_later(TAB_CHECK, self.check_tabs)

  def check_tabs(self):
    """A shell whose tab closed ends with it (also while no page has it)"""
    self.checking = None
    core = self.server.core
    for tab in list(self.tabs.values()):
      for shell in list(tab.items):
        if core.cluster(shell.uid) is None:
          tab.close(shell)
    if any(tab.items for tab in self.tabs.values()):
      self.watch_tabs()

  def end(self, link=None):
    """The shells that came through a web link end (None: all of them): it ended, or the web UI stops"""
    for tab in [t for t in self.tabs.values() if link is None or t.key[0] == link]:
      tab.end()

  def reap(self):
    """(once the web UI's loop ended, from any thread) The commands still running are killed"""
    if self.checking is not None:
      self.checking = None
    for pty in list(self.ptys):
      pty.reap()
    self.ptys.clear()
    self.tabs.clear()
    self.pages.clear()


def text_dialog(title, text, note, parent):
  """A text to copy by hand (the screen of a terminal), read only, in a dialog made in parent (a box no reload clears);
  gone when it is closed. Plain text"""
  from nicegui import ui
  with parent:
    with ui.dialog() as dialog, ui.card().classes("w-full max-w-5xl"):
      with ui.row().classes("items-center w-full no-wrap slurp-dialog-top"):
        ui.label(title).classes("font-bold")
        ui.space()
        ui.button("✕", on_click=dialog.close).props("flat dense")
      ui.label(note).classes("text-grey-7")
      ui.label(text).classes("w-full q-pa-sm bg-grey-2 rounded-borders slurp-dialog-body slurp-pre") \
        .style("font-family: monospace; max-height: 70dvh; overflow: auto")
  dialog.on_value_change(lambda e: e.value or dialog.is_deleted or dialog.delete())
  dialog.open()
  return dialog


class ShellView:
  """A shell's subtab in a page: its state, Start again, Help, and its terminal"""
  def __init__(self, page, shell, panel):
    from nicegui import ui
    self.page, self.shell, self.panel = page, shell, panel
    self.name = f"shell {shell.id}"
    self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
    self.sent = 0           # the shell's output up to here went to this terminal
    self.live = True        # (its page's socket is up)
    self.flushing = None    # (a handle of the loop) the output gathered goes then
    self.taken = 0          # the shell's output up to here the page said it took (or had before)
    self.asking = 0         # the question that waits for that answer (0: none)
    self.removed = False
    with panel.subtabs:
      with ui.tab(name=self.name, label=self.label(), icon=theme.icon("shell")) as self.tab:
        if len(shell.title) > 40:
          ui.tooltip(shell.title)
        ui.button(icon="close").props('flat dense round size=xs aria-label="close"').on("click.stop", self.close).tooltip("close the subtab") # (.stop: not chosen)
    with panel.area:
      self.box = ui.column().classes("w-full gap-1")
    with self.box:
      with ui.row().classes("items-center w-full no-wrap gap-2"):
        with ui.element("div"): # (one text; on a phone without the second part, which is about a mouse and a browser's keys)
          self.status = ui.label("").style("display: inline")
          self.how = ui.label("").style("display: inline")
        ui.space()
        self.again = ui.button("Start again", icon=theme.icon("restart"), on_click=self.start_again).props("no-caps dense")
        ui.button("Help", icon=theme.icon("about"), on_click=self.help).props('no-caps dense flat data-testid="help-TerminalScreen"') \
          .tooltip("copy, paste, keys, closing") # (the ? of a shell: its own help, as the terminal's ? of a shell)
      # (all its handlers now: one added after the page has the terminal makes the page draw it anew, empty)
      self.term = termkeys.terminal({"scrollback": scrollback_lines()}, self.typed, copy=(COPY_SCREEN, self.bar_copied), on_resize=self.resized) \
        .classes("w-full slurp-shell").props('data-testid="shell"').mark("shell")
      self.term.on("binary", self.typed_binary)
    panel.views[self.name] = (self.tab, self.box, self)
    self.show_state()

  def label(self):
    return self.shell.title[:40] + (" (ended)" if self.shell.done else "") # (its icon: the subtab's)

  def show_state(self):
    if self.removed or self.box.is_deleted:
      return
    shell = self.shell
    if shell.done:
      text = f"{shell.title} · ended (exit code {shell.code}) · Start again: a new one · ✕ of the subtab: close"
    else:
      text = shell.title
    self.how.text = "" if shell.done else (" · the keys go to the shell, but the browser's own (Ctrl+W closes the browser tab) · ✕ of the subtab "
                                           "closes it · ⓘ: copy, paste")
    self.status.text = text
    self.status.classes(replace=STYLE_CLASS["yellow" if shell.done else "bold"])
    self.how.classes(replace=STYLE_CLASS["bold"] + " slurp-wide")
    self.again.visible = shell.done
    if self.tab.label != self.label():
      self.tab.label = self.label()

  # ---- the terminal in the page
  def watch(self, size=False):
    """The terminal fitted to its place whenever that changes (its subtab or tab shown, the window resized) and
    focused when it comes into view; size: and its size now (to be awaited)"""
    script = WATCH.replace("SIZE", SIZE if size else "return null;").replace("ID", str(self.term.id)) # (SIZE has an ID in it)
    return self.term.client.run_javascript(script, timeout=SIZE_WAIT)

  async def measure(self):
    """Its size in the page (None: no answer)"""
    try:
      size = await self.watch(size=True)
    except Exception: # (TimeoutError: no answer in time)
      return None
    return Pty.bounded(*size) if isinstance(size, list) and len(size) == 2 else None

  def draw(self):
    """The shell as it is (into a terminal that is new, or was reset): its latest output, then what comes"""
    self.watch()
    self.decoder.reset()
    output = self.shell.output
    self.sent, self.taken = output.end, output.start # (what it draws: not taken yet)
    data = output.drawn()
    if data:
      self.send(data)

  def more(self):
    """The shell wrote: sent soon (what comes meanwhile goes along). A flood (yes, cat of a big file) goes as fast as
    the page takes it: once the page is that much behind, the shell is not read until it says it took it (it would
    fill the page's messages and the browser's memory)"""
    if not self.live or self.removed:
      return
    if self.flushing is None:
      self.flushing = asyncio.get_running_loop().call_later(FLUSH, self.flush)
    if self.shell.output.end - self.taken >= UNANSWERED:
      self.shell.hold(True)

  def flush(self):
    self.flushing = None
    if not self.live or self.removed:
      return
    if self.term.is_deleted: # (its panel went: the tab closed)
      self.gone()
      return
    data = self.shell.output.since(self.sent)
    if data is None: # (it missed more than is kept: drawn anew)
      self.term.run_terminal_method("reset")
      self.draw()
      return
    self.sent = self.shell.output.end
    self.send(data)

  def send(self, data):
    """Output to the terminal, as text (bytes go as a list of numbers, three and a half times as long)"""
    text = self.decoder.decode(data)
    for i in range(0, len(text), WRITE_CHUNK):
      self.term.write(text[i:i + WRITE_CHUNK])
    if self.sent - self.taken >= UNANSWERED and not self.asking:
      self.ask()

  def ask(self):
    """The page is to say that it took what was sent (an answer comes after all of it: the page takes its messages in
    order)"""
    from nicegui import background_tasks
    self.asking = question = next(QUESTIONS)
    background_tasks.create(self.answered(question, self.sent), name="shell output")

  async def answered(self, question, upto):
    """The page took the output up to there (or did not say so in time: then it is not waited for any longer)"""
    try:
      await self.term.run_method("getRows", timeout=ANSWER_WAIT)
    except Exception:
      pass
    if self.asking == question:
      self.asking, self.taken = 0, max(self.taken, upto)
      self.shell.hold(False)
      if self.live and self.sent - self.taken >= UNANSWERED:
        self.ask()

  def pause(self):
    """Its page's socket dropped: nothing is sent meanwhile (it would wait in the page's messages), the shell is read on"""
    self.live = False
    if self.flushing is not None:
      self.flushing.cancel()
      self.flushing = None
    self.asking = 0
    if self.shell.view is self:
      self.shell.hold(False)

  def resume(self):
    """Its page's socket is back (the same page): what the shell wrote meanwhile"""
    self.live = True
    self.flush()

  def gone(self):
    """Its page went (or its panel): the shell is shown nowhere"""
    self.removed, self.live = True, False
    if self.flushing is not None:
      self.flushing.cancel()
      self.flushing = None
    self.asking = 0
    if self.shell.view is self:
      self.shell.view = None
      self.shell.hold(False)

  def remove(self):
    """Its subtab goes (the shell closed, or another page of the browser tab has it now)"""
    if self.page.views.get(self.shell.id) is self:
      del self.page.views[self.shell.id]
    self.gone()
    if self.box.is_deleted: # (its panel went: the tab closed)
      if self.panel.views.get(self.name, (None, None, None))[2] is self:
        del self.panel.views[self.name]
      return
    self.term.client.run_javascript(GONE.replace("ID", str(self.term.id))) # (xterm.js's terminal: disposed)
    self.panel.close_view(self.name)

  # ---- from the browser
  def typed(self, e):
    """Keys, a paste, the terminal's answers to the program's questions: to the shell (in order: no awaiting here)"""
    pty = self.shell.pty
    if isinstance(e.data, str) and pty is not None and pty.running:
      pty.write(e.data.encode("utf-8", "replace"))

  def typed_binary(self, e):
    """What xterm.js sends as bytes (some mouse reports)"""
    pty = self.shell.pty
    if isinstance(e.args, str) and pty is not None and pty.running:
      pty.write(e.args.encode("latin-1", "ignore"))

  def resized(self, e):
    """The terminal's size in the page changed (fitted to its place): the shell's (bounded: sizes from a browser
    are anything)"""
    self.shell.resize(e.cols, e.rows)

  def close(self):
    """✕ of its subtab: the shell ends (no question, as in the TUI)"""
    tab = self.page.tab
    if tab is not None and self.shell in tab.items:
      tab.close(self.shell)
    else:
      self.remove()

  async def start_again(self):
    """An ended shell: a new one in its place (the old one's state is gone)"""
    shell = self.shell
    if not shell.done or self.removed:
      return
    cluster = self.page.registry.server.core.cluster(shell.uid)
    if cluster is None:
      return
    connection = cluster.connection if cluster.destination else None
    if cluster.destination and (connection is None or not connection.ready):
      toast("log in first", type="warning")
      return
    shell.connection = connection
    self.term.run_terminal_method("reset")
    shell.output.clear()
    self.decoder.reset()
    self.sent = self.taken = self.asking = 0
    shell.start()
    self.show_state()

  async def help(self):
    """How to copy and paste, the keys, closing (the TUI's terminal help, for a browser), and Copy the screen"""
    from nicegui import ui
    with ui.dialog() as dialog, ui.card().classes("w-full max-w-4xl"):
      ui.markdown(help_text(self.shell)).classes("w-full slurp-dialog-body").style("max-height: 70dvh; overflow: auto")
      with ui.row().classes("w-full justify-end slurp-dialog-buttons"):
        ui.button("Copy the screen", icon=theme.icon("copy")).props("no-caps") \
          .on("click", lambda e: self.screen_copied(e, dialog), js_handler=COPY_SCREEN.replace("ID", str(self.term.id)))
        ui.button("Close", on_click=lambda: dialog.submit(None)).props("flat no-caps")
    by_hand = await dialog # (the screen's text, when the browser did not let the page copy it)
    if not dialog.is_deleted:
      dialog.delete()
    if by_hand is not None and not self.box.is_deleted: # (after the help's dialog is gone: not in it)
      self.copy_by_hand(by_hand)

  def screen_copied(self, e, dialog):
    """Copy the screen: the browser copied it, or the screen is empty, or it could not (the text to copy by hand)"""
    args = e.args[0] if isinstance(e.args, list) and len(e.args) == 1 else e.args
    result = args.get("result") if isinstance(args, dict) else None
    if result == "empty":
      toast("the screen is empty", type="warning")
      return
    if result == "copied": # (the help stays: its button's check mark says it)
      show_copied(e.sender)
      toast("copied the screen of the terminal")
      return
    failed = result == "failed" and isinstance(args.get("text"), str)
    dialog.submit(args["text"] if failed else None) # (help shows it, once its dialog is gone)

  def bar_copied(self, result):
    """Copy of the terminal's own keys (web/termkeys.py), as Copy the screen of its help"""
    if result.get("result") == "failed" and isinstance(result.get("text"), str):
      self.copy_by_hand(result["text"])
    elif result.get("result") in ("copied", "empty"):
      toast(*(("copied the screen of the terminal",) if result["result"] == "copied" else ("the screen is empty", "warning")))

  def copy_by_hand(self, text):
    text_dialog("Copy the screen of the terminal", text, "your browser did not let slurp copy it: select it here and copy it", self.box)

# (run in the page) the terminal fitted whenever its place changes size (its subtab or tab shown: after xterm.js
# measured its font, which it does when it comes into view), focused when it comes into view (not on a touch screen);
# where it begins on the page is said to the stylesheet (on a phone its height follows from that: web/narrow.py), but
# not while it is over the keyboard; SIZE: its size now
WATCH = """(() => {
  const c = getElement(ID);
  if (!c || !c.terminal) return null;
  const shells = window.slurpShells = window.slurpShells || {};
  if (!shells[ID]) {
    let shown = false;
    const frame = c.$el.parentElement;
    const fit = c.terminal.slurpFit = () => {
      if (!c.$el) return; // (its subtab was closed meanwhile)
      if (getComputedStyle(frame).position !== "fixed")
        frame.style.setProperty("--slurp-term-top", Math.round(c.$el.getBoundingClientRect().top + window.scrollY) + "px");
      window.slurpKeys.dress(c);
      try { c.fit(); } catch (e) {}
    };
    const watch = new ResizeObserver(() => {
      const visible = c.$el.offsetWidth > 0 && c.$el.offsetHeight > 0;
      if (visible) requestAnimationFrame(fit);
      if (visible && !shown) window.slurpKeys.focus(ID);
      shown = visible;
    });
    watch.observe(c.$el);
    shells[ID] = {terminal: c.terminal, watch: watch, fit: fit};
  }
  SIZE
})()"""
SIZE = "shells[ID].fit(); return [c.terminal.cols, c.terminal.rows]; /* slurp: the size of a shell */"
GONE = """(() => {
  const s = (window.slurpShells || {})[ID];
  if (s) { s.watch.disconnect(); s.terminal.dispose(); delete window.slurpShells[ID]; }
})()"""
# (a click on Copy the screen, in the page: the browser's clipboard takes text only from a click) what is seen of the
# terminal (also scrolled back), its lines without the blanks at their ends, without the empty lines at its end. A line that
# is wider than the terminal goes on in the next row (isWrapped): it is one line here, with the blanks where a row ends. Of
# one that begins above the screen, or goes on below it: what is seen. A row keeps that mark when a full-screen program
# (vim after a jump) draws another line there: in such a one a row whose end is free does not go on
COPY_SCREEN = """(e) => {
  const s = (window.slurpShells || {})[ID];
  if (!s) { emit({result: "empty"}); return; }
  const b = s.terminal.buffer.active, cols = s.terminal.cols, lines = []; // (cols: a full-screen program's rows stay as long as they once were)
  for (let i = 0, on = false; i < s.terminal.rows; i++) {
    const line = b.getLine(b.viewportY + i), next = b.getLine(b.viewportY + i + 1), goes = on; // (goes: on from the row before)
    if (!line) break;
    const last = line.getCell(cols - 1), free = next?.isWrapped && !last.getChars() && last.getWidth() > 0; // (width 0: a wide letter's second half)
    const wide = free && next.getCell(0).getWidth() === 2; // (its last cell: a wide letter had no room)
    on = next?.isWrapped && (!free || wide || b.type === "normal");
    let end = cols - (wide ? 1 : 0);
    while (!on && end && !line.getCell(end - 1).getChars()) end--; // (to the last cell that was written)
    const row = line.translateToString(false, 0, end);
    if (goes) lines[lines.length - 1] += row;
    else lines.push(row);
  }
  const text = lines.join("\\n").replace(/\\n+$/, "");
  if (!text) { emit({result: "empty"}); return; }
  if (!navigator.clipboard) { emit({result: "failed", text: text}); return; }
  navigator.clipboard.writeText(text).then(() => emit({result: "copied"}), () => emit({result: "failed", text: text}));
}"""

# the TUI's terminal help (ui/screens/shell.py), for a shell in a browser: xterm.js's scrolling, selection and paste;
# no key of slurp's (the subtabs are clicked); the keys a browser keeps for itself
HELP_COMMON = """
## Scrolling back

The mouse wheel scrolls through the lines that went off the top of the screen (the history), `Shift+PgUp` and
`Shift+PgDn` by a page; typing goes back to the bottom. The history keeps the last {lines} lines (☰ Menu → Options:
the scrollback of shells, `"terminal_scrollback"` in slurp's config.json, 0: none); `clear` empties it. In
full-screen programs (less, vim, htop) the wheel sends arrow keys to them instead.

## Copying out of the terminal

- **Drag with the mouse** to select, then copy it with your browser: right-click on it and Copy (`Cmd+C` on a Mac).
- **Copy the screen** below: everything visible in this terminal, as text.
- `Ctrl+C` does **not** copy: it goes to the shell and interrupts the running command.

## Pasting into the terminal

- Your browser's paste: right-click and Paste (`Cmd+V` on a Mac).
- A plain `Ctrl+V` goes to the shell as a key (in bash it inserts the next key literally); it does not paste.
- Pasted lines can run as commands: a shell with bracketed paste (bash 5.1 or newer, zsh) waits for your Enter;
  older shells run every line that ends with a newline right away.

## Keys

| Key | What it does |
|---|---|
| All keys | go to the program in the terminal, including `Ctrl+C`, `Ctrl+D`, `Ctrl+Z`, `Ctrl+P`, `Esc`; not those your browser keeps for itself: `Ctrl+W` closes the browser tab, `Ctrl+T` opens one |
| `Shift+PgUp` / `Shift+PgDn` | scroll the history (not sent to the program) |
| `Ctrl+D` or `exit` | ends the shell and closes its subtab; one whose ssh lost the connection, or that failed at once, stays to read why, and **Start again** starts a new one |

## On a phone or tablet

Tap the terminal for the keyboard. The keys under it: Esc, Tab, Ctrl (for the next key), the arrows. A finger scrolls the
history. Copy copies the screen, Paste pastes.
"""

HELP_CLOSE = """
## Closing

`✕` next to the name of the subtab.

When it closes, the shell and everything running in it gets a hangup and ends: unsaved files in an editor are
lost and running commands stop. The same happens when you close the tab, quit slurp, its web link ends, or the tab's
SSH connection is lost.

## Good to know

- **It keeps running in the background**: switching subtabs or tabs does not stop it, and neither does leaving the
  page (a reload, the browser tab closed, a locked phone): {kept}
- **It is this browser tab's**: slurp's terminal and other browsers have shells of their own.
- **The history is limited** (see Scrolling back) and lost when the shell ends: for long output use `less`
  (`command | less`), write it to a file, or run `tmux` / `screen` in the shell.
- **For work that must survive** slurp, a lost connection or closing: start it in `tmux` / `screen` on the
  cluster (and attach again later) or submit it as a job with `sbatch`.
- The terminal is drawn by your browser (xterm.js): bash, vim, less, htop and the like work, with colors; its size
  follows the window.
"""

def help_text(shell):
  """The help of a browser's shell (Markdown): what it is (the TUI's words), scrolling, copying, pasting, keys, closing"""
  seconds = max(web_shell_seconds(), away.RECONNECT)
  time = f"{seconds:g} seconds" if seconds < 60 else f"{seconds / 60:g} minute{'s' if seconds != 60 else ''}"
  kept = (f"it runs on for {time}, and the same browser tab gets it back meanwhile (☰ Menu → Options: "
          "Browser shells).")
  return (f"# {shell.title}\n" + TERMINAL_HELP_KIND.get(shell.kind, "") + HELP_COMMON.replace("{lines}", str(scrollback_lines()))
          + HELP_CLOSE.replace("{kept}", kept))

# ---- opening (from the tab's panel: TabPanel.open_shell, open_node_shell)
OWN_TERMINAL = "From your own terminal…"

def registry(panel):
  return panel.view.server.shells

def panel_made(panel):
  """A tab's panel of a page: the page's shells of that tab come into it (now, or once its socket is up)"""
  page = registry(panel).page_of(panel.view)
  if page.tab is not None:
    page.show_shells(panel)

async def ask_where(title, nodes=None, node=None, missing="", panel=None):
  """Where a shell opens (the TUI's ShellChoiceScreen): in slurp (a subtab of this page), or from the user's own
  terminal (a link: missing: why none can be made here, the links' snapshot's "can_link"); with nodes (a job's), also on
  which one -> "slurp" or "own" (with nodes: (where, node)), None: cancelled (also: the tab of panel, whose shell it asks
  for, was closed meanwhile)"""
  from nicegui import ui
  from .. import linkview as LV
  from .job_actions import asking
  nodes = list(nodes) if nodes else None
  chosen = {"node": node if node in (nodes or []) else (nodes or [None])[0]}
  with asking() as dialog, ui.card().classes("q-pa-md"):
    help_corner("ShellChoiceScreen")
    ui.label(title).classes("text-weight-bold")
    if nodes:
      ui.label(f"The node ({len(nodes)} of the job):")
      ui.radio(nodes, value=chosen["node"], on_change=lambda e: chosen.update(node=e.value)).classes("slurp-dialog-body").mark("shell-node")
    ui.label(LV.shell_choice_text(missing or None)).style("white-space: pre-wrap")
    with ui.row().classes("w-full justify-end slurp-dialog-buttons"):
      ui.button("Cancel", on_click=lambda: dialog.submit(None)).props("flat no-caps")
      ui.space() # (Cancel at the left, the actions at the right)
      own = ui.button(OWN_TERMINAL, on_click=lambda: dialog.submit("own")).props("flat no-caps")
      if missing:
        own.disable()
        own.tooltip(missing)
      ui.button("In slurp", on_click=lambda: dialog.submit("slurp")).props("no-caps")
  from .tabs import closes_with_tab
  end = closes_with_tab(panel.view, panel.uid, dialog) if panel is not None else None
  try:
    where = await dialog
  finally:
    if end is not None:
      end()
  if not dialog.is_deleted:
    dialog.delete()
  if where is None:
    return None
  return (where, chosen["node"]) if nodes else where

def can_link(panel):
  """"" if a link can be made here, else why not (the links' snapshot: asyncssh on the machine slurp runs on)"""
  return panel.view.core.links()["can_link"]

async def open_in(panel, args, title):
  """A shell of this browser tab on the panel's tab, in a subtab of its own (shown), started at the size of its
  terminal in the page -> the Shell (None: not opened)"""
  cluster = panel.view.core.cluster(panel.uid)
  if cluster is None:
    return None
  connection = cluster.connection if cluster.destination else None # (the tab this page shows: never the TUI's)
  if cluster.destination and (connection is None or not connection.ready):
    toast("log in first", type="warning")
    return None
  shells = registry(panel)
  page = shells.page_of(panel.view)
  if not await page.claimed():
    return None
  tab = page.tab
  shell = Shell(tab, panel.uid, args, numbered(title, [s.title for s in tab.items if s.uid == panel.uid]), connection)
  tab.items.append(shell)
  view = page.attach(shell, panel, select=True)
  shells.watch_tabs()
  size = await view.measure()
  if shell not in tab.items or view.removed: # (closed meanwhile, or its page went)
    if shell in tab.items:
      tab.close(shell)
    return None
  shell.size = size or shell.size
  shell.start()
  return shell

async def open_tab_shell(panel):
  """Shell on the cluster: asked where, then the tab's shell (its login shell over the tab's connection, or one on
  this machine) in slurp -> the Shell; or, from the user's own terminal, the setup of a link to it (web/linksetup.py)
  -> None"""
  cluster = panel.view.core.cluster(panel.uid)
  if cluster is None:
    return None
  args, title = tab_shell(cluster)
  where = await ask_where(f"Shell on {shell_place(cluster)}", missing=can_link(panel), panel=panel)
  if where == "own":
    from .linksetup import open_setup
    await open_setup(panel.view, "shell", panel.uid)
    return None
  if where != "slurp":
    return None
  return await open_in(panel, args, title)

async def open_node_shell(panel, job):
  """Shell… of a running job's view (job: the job, or its JobView): on which of its nodes (the one chosen in Run on the
  nodes first, else the first) and where, then a shell there, as an extra step of the job, in slurp -> the Shell; or,
  from the user's own terminal, the setup of a link to it -> None"""
  view = job if hasattr(job, "details") else None
  if view is not None:
    job = view.job
  elif job is not None:
    entry = panel.views.get(f"job {job.jid}")
    view = entry[2] if entry else None
  if job is None:
    return None
  if not job.running:
    toast("the job is not running", type="negative")
    return None
  nodes = list((view.details.get("nodes") if view is not None else None) or [])
  if not nodes:
    toast("the nodes of the job are not known yet, try again in a moment", type="warning")
    return None
  picked = getattr(getattr(getattr(view, "nodes", None), "node", None), "value", None) # (Run on the nodes' node)
  result = await ask_where(f"Shell on a node of job {job.jid}", nodes, picked if picked in nodes else nodes[0], missing=can_link(panel), panel=panel)
  if result and result[0] == "own":
    from .linksetup import open_setup
    await open_setup(panel.view, "shell", panel.uid, job=job.jid, node=result[1])
    return None
  if not result or result[0] != "slurp":
    return None
  args, title = node_shell(job, result[1])
  return await open_in(panel, args, title)
