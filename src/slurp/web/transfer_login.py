"""Your login of a direct route, in a browser (the TUI's TransferLoginScreen and open_login): a terminal on the cluster
that runs rsync, which logs in to the other one (a password, a code; slurp keeps nothing of it); the connection stays
open there. The terminal is this browser's own (a pseudo terminal of the web UI: slurp/shells.py's Pty, as a browser's
shells, with the connection of that cluster's tab), in a dialog that only its buttons close: Esc goes to the terminal
(a click beside the dialog does nothing either)."""

import codecs

from . import termkeys
from .. import transferview as TV
from ..shells import Pty, shell_argv
from . import away
from .joblist import STYLE_CLASS
from .help import help_corner

# where the TUI's texts name its keys, the web names its controls (drafts, for Roman's OK)
RUNNING = "logging in · answer what it asks in the terminal · Close ends it" # (the TUI's: … (it has the keys) · Ctrl-] closes)
CLOSE_TIP = ("close", "end the login and close") # (the TUI's: close (Ctrl-] while it runs); here: once it ended, while it runs)
AGAIN_TIP = "log in once more"
SIZE = (100, 28) # (columns, rows of its terminal; fewer columns where its place has no room, on a phone what fits)
CLOSES_AFTER = 1.2 # seconds "✓ connected" shows before the dialog closes itself


class LoginTerminal:
  """The dialog: its title and note, the state of the login, the terminal (argv runs in it), Again and Close.
  await answer() -> whether it logged in (the command ended with 0)"""

  def __init__(self, view, title, note, argv, cloudflare=False):
    from nicegui import ui
    self.view, self.client, self.argv = view, view.client, list(argv)
    self.pty, self.asked = None, 0 # (asked: how often it was to start; the last one counts)
    self.size = None # (the last one the page said; None: none yet)
    self.over = False    # the dialog closed (what a command that ends after it says is dropped)
    self.cut = None      # the terminal that ended because the page was away (left)
    self.closing = None  # (a handle of the loop) it closes itself then: logged in
    self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
    # (persistent: neither a click beside it nor Esc closes it: Esc is the terminal's; the two props say it one by one)
    with ui.dialog().props("persistent no-backdrop-dismiss no-esc-dismiss") as self.dialog, \
         ui.card().classes("gap-2").style("width: min(960px, 96vw); max-width: 96vw"): # (as wide as its terminal's 100 columns)
      help_corner("TransferLoginScreen")
      ui.label(title).classes("text-weight-bold")
      ui.label(note).classes("text-grey-7")
      if cloudflare: # (a password or a one-time code is typed here: its page came through a Cloudflare web link)
        from .endpoint_forms import cloudflare_note
        cloudflare_note()
      self.status = ui.label("").props('data-testid="login-status"')
      self.term = termkeys.terminal({"cols": SIZE[0], "rows": SIZE[1], "scrollback": 1000}, self.typed, on_resize=self.resized) \
        .classes("w-full").mark("transfer-login")
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Again", on_click=self.again).props("flat no-caps").tooltip(AGAIN_TIP)
        with ui.button("Close", on_click=self.close, color="primary").props("no-caps"):
          self.close_tip = ui.tooltip(CLOSE_TIP[1])
    from .hub import when_gone
    self.forget = when_gone(self.client, self.gone) # (its page gone: the login ends with it)
    self.stay = away.when_away(self.client, self.left)
    self.dialog.open()
    self.start()

  async def answer(self):
    from .job_actions import answer_of
    try:
      return bool(await answer_of(self.dialog))
    finally:
      self.gone()

  # ---- the command in its terminal
  def start(self):
    """At the size its terminal has in the page (a prompt written before the terminal gets another loses its middle): asked
    first, on a phone it is not SIZE"""
    from nicegui import background_tasks
    self.asked += 1
    self.pty = None
    termkeys.focus(self.term)
    self.show_status()
    background_tasks.create(self.start_at_size(self.asked), name="transfer login")

  async def start_at_size(self, asked):
    size = await termkeys.fitted(self.term, *SIZE)
    if self.over or self.client.is_deleted or asked != self.asked: # (closed meanwhile, or Again: that one starts it)
      return
    ptys = self.view.server.shells.ptys # (the web UI's: a command still running when it stops is killed)
    pty = self.pty = Pty(self.argv, lambda data: self.wrote(pty, data), lambda code: self.ended(pty, code))
    ptys.add(pty)
    pty.start(*(self.size or size))

  def resized(self, e):
    """Its place in the page got another size (a phone turned, its keyboard came)"""
    self.size = Pty.bounded(e.cols, e.rows) or self.size
    if self.size is not None and self.pty is not None:
      self.pty.resize(*self.size)

  def wrote(self, pty, data):
    if pty is not self.pty or self.over or self.client.is_deleted:
      return
    text = self.decoder.decode(data)
    if text:
      with self.client:
        self.term.write(text)

  def ended(self, pty, code):
    self.view.server.shells.ptys.discard(pty)
    if pty is not self.pty or self.over or self.client.is_deleted:
      return
    with self.client:
      self.show_status()
      termkeys.rest(self.term)
    if code == 0 and self.closing is None: # (open: back to where it was asked, after a moment to see it)
      import asyncio
      self.closing = asyncio.get_running_loop().call_later(CLOSES_AFTER, self.finish, True)

  def show_status(self):
    pty = self.pty
    done = pty is not None and pty.done
    words, style = TV.login_status(done, pty.code if done else None, RUNNING)
    if done and pty.code != 0 and pty is self.cut:
      words, style = away.ENDED, "yellow"
    self.status.text = words
    self.status.classes(replace=STYLE_CLASS.get(style, ""))
    self.close_tip.text = CLOSE_TIP[0 if done else 1]

  def typed(self, e):
    """Keys (Esc too), a paste, the terminal's answers: to the command"""
    pty = self.pty
    if isinstance(e.data, str) and pty is not None and pty.running:
      pty.write(e.data.encode("utf-8", "replace"))

  # ---- its buttons
  def again(self):
    """Again: the login once more, in the same terminal (one that runs is ended)"""
    if self.over:
      return
    if self.closing is not None:
      self.closing.cancel()
      self.closing = None
    if self.pty is not None and not self.pty.done:
      self.pty.terminate()
    self.decoder.reset()
    self.term.run_terminal_method("reset")
    self.start()

  def close(self):
    """Close: a login that runs is ended; logged in only if it had ended with 0"""
    pty = self.pty
    self.finish(bool(pty is not None and pty.done and pty.code == 0))

  def finish(self, ok):
    if self.over:
      return
    self.gone()
    if not self.client.is_deleted:
      with self.client:
        self.dialog.submit(ok)
        self.dialog.close() # (also where nobody waits for its answer)

  def left(self):
    """The page is away for longer than a short drop: a login that runs is ended (it asks for a password); the dialog
    stays: it says so when the page is back"""
    if self.pty is not None and not self.pty.done:
      self.cut = self.pty
      self.pty.terminate()

  def gone(self):
    """The dialog closes, or its page went: a command that still runs is ended"""
    self.over = True
    self.forget() # (the page no longer keeps it)
    self.stay()
    if self.closing is not None:
      self.closing.cancel()
      self.closing = None
    if self.pty is not None and not self.pty.done:
      self.pty.terminate()


async def log_in(view, transfer):
  """Your login of the transfer (its id, or the wizard's draft: a Transfer of the page's), in a terminal in a dialog
  -> whether it logged in. view: the BrowserView"""
  from .job_actions import tell
  core = view.core
  entry = core.transfers()["transfers"].get(transfer) if isinstance(transfer, str) else None
  name = entry["t"].name if entry is not None else getattr(transfer, "name", None) or None
  try:
    parts = await core.transfer_login_parts(transfer)
  except RuntimeError: # (slurp is ending)
    return False
  if "error" in parts:
    tell(parts["error"], parts["severity"], name)
    return False
  cluster = core.cluster(parts["uid"])
  connection = cluster.connection if cluster is not None and cluster.destination else None
  if cluster is None or cluster.destination and (connection is None or not connection.ready): # (its tab closed, or lost, meanwhile)
    tell(f"connect {parts['cluster']} first", "warning", name)
    return False
  from .endpoint_forms import through_cloudflare
  cloudflare = await through_cloudflare(view) # (what is typed in the terminal passes Cloudflare then: said, as the forms do)
  if view.client.is_deleted:
    return False
  dialog = LoginTerminal(view, TV.login_title(parts["cluster"], parts["other"]), TV.login_note(parts["cluster"], parts["other"]),
                         shell_argv(connection, parts["command"]), cloudflare)
  ok = await dialog.answer()
  try:
    await core.transfer_login_done(transfer, ok) # (your login is looked at anew; logged in: in the transfer's log)
  except RuntimeError:
    pass
  return ok
