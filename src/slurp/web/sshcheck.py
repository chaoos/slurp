"""The check of an SSH connection in a browser (the TUI's SshCheckScreen; slurp/sshform.py says its texts): the check
(cluster/sshcheck.py, as the tab's login goes: what needs no login, the command before the login, the login itself,
then the verdict and the findings) runs on the machine slurp runs on in a terminal of this page (a pseudo terminal of
the web UI: slurp/shells.py's Pty, as web/transfer_login.py's), in a dialog that only its buttons close: Esc goes to
the terminal (a click beside the dialog does nothing either). It stays open when the check ended (its findings are to
be read): Again checks once more, Close closes (and ends a check that runs).

What is typed in the terminal (a passphrase, a password, a one-time code) goes to the check's pseudo terminal and
nowhere else: no log, no notification, no element's value. The command is the app's (core.ssh_check, core.tab_check):
never built here from what a page typed."""

import codecs

from . import termkeys
from .. import sshform as SF
from ..shells import Pty
from . import away
from .joblist import STYLE_CLASS
from .help import help_corner

SIZE = (100, 30) # (columns, rows of its terminal; fewer columns where its place has no room, on a phone what fits)
HIDE_CURSOR = "\x1b[?25l" # (the check ended: nothing more is typed there; the terminal's draws no cursor then either; Again's reset shows it)


class CheckTerminal:
  """The dialog: its title, the note of a page that came through Cloudflare, the state of the check, the terminal
  (check["argv"] runs in it), Again and Close. await answer(): until it is closed"""

  def __init__(self, view, check, cloudflare=False):
    from nicegui import ui
    from .hub import when_gone
    self.view, self.client, self.argv = view, view.client, list(check["argv"])
    self.pty, self.asked = None, 0 # (asked: how often it was to start; the last one counts)
    self.size = None # (the last one the page said; None: none yet)
    self.over = False # the dialog closed (what a check that ends after it says is dropped)
    self.cut = None   # the terminal that ended because the page was away (left)
    self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
    # (persistent: neither a click beside it nor Esc closes it: Esc is the terminal's; the two props say it one by one)
    with ui.dialog().props("persistent no-backdrop-dismiss no-esc-dismiss") as self.dialog, \
         ui.card().classes("gap-2").style("width: min(960px, 96vw); max-width: 96vw").props('data-testid="ssh-check"'):
      help_corner("SshCheckScreen")
      ui.label(check["title"]).classes("text-weight-bold")
      if cloudflare: # (a passphrase, a password or a code is typed here: its page came through a Cloudflare web link)
        from .tabs import cloudflare_note
        cloudflare_note()
      self.status = ui.label("").props('data-testid="ssh-check-status"')
      self.term = termkeys.terminal({"cols": SIZE[0], "rows": SIZE[1], "scrollback": 5000}, self.typed, on_resize=self.resized) \
        .classes("w-full").mark("ssh-check-terminal")
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Again", on_click=self.again).props("flat no-caps").tooltip(SF.CHECK_AGAIN_TIP)
        ui.button("Close", on_click=self.close, color="primary").props("no-caps").tooltip(SF.web_words(SF.CHECK_CLOSE_TIP))
    self.forget = when_gone(self.client, self.gone) # (its page gone: the check ends with it)
    self.stay = away.when_away(self.client, self.left)
    self.dialog.open()
    self.start()

  async def answer(self):
    from .job_actions import answer_of
    try:
      await answer_of(self.dialog)
    finally:
      self.gone()

  # ---- the check in its terminal
  def start(self):
    """At the size its terminal has in the page (a prompt written before the terminal gets another loses its middle): asked
    first, on a phone it is not SIZE"""
    from nicegui import background_tasks
    self.asked += 1
    self.pty = None
    termkeys.focus(self.term)
    self.show_status()
    background_tasks.create(self.start_at_size(self.asked), name="ssh check")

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
      self.term.write(HIDE_CURSOR)
      self.show_status()
      termkeys.rest(self.term)

  def show_status(self):
    pty = self.pty
    words, style = SF.check_status(pty is not None and pty.done, web=True)
    if pty is not None and pty.done and pty is self.cut: # (it did not get to its verdict)
      words, style = away.ENDED, "yellow"
    self.status.text = words
    self.status.classes(replace=STYLE_CLASS.get(style, ""))

  def typed(self, e):
    """Keys (Esc too), a paste, the terminal's answers: to the check, and nowhere else"""
    pty = self.pty
    if isinstance(e.data, str) and pty is not None and pty.running:
      pty.write(e.data.encode("utf-8", "replace"))

  # ---- its buttons
  def again(self):
    """Again: the check from the start, in the same terminal (one that runs is ended)"""
    if self.over:
      return
    if self.pty is not None and not self.pty.done:
      self.pty.terminate()
    self.decoder.reset()
    self.term.run_terminal_method("reset")
    self.start()

  def close(self):
    """Close: a check that runs is ended"""
    if self.over:
      return
    self.gone()
    if not self.client.is_deleted:
      with self.client:
        self.dialog.submit(None)
        self.dialog.close() # (also where nobody waits for its answer)

  def left(self):
    """The page is away for longer than a short drop: a check that runs is ended (it may ask for a password); the dialog
    stays: it says so when the page is back"""
    if self.pty is not None and not self.pty.done:
      self.cut = self.pty
      self.pty.terminate()

  def gone(self):
    """The dialog closes, or its page went: a check that still runs is ended"""
    self.over = True
    self.forget() # (the page no longer keeps it)
    self.stay()
    if self.pty is not None and not self.pty.done:
      self.pty.terminate()


async def open_check(view, check):
  """The check of a connection (check: core.ssh_check's or core.tab_check's {"what", "title", "argv"}) in a terminal
  of this page, in a dialog that only its buttons close (Again, Close), until it is closed. With "uid" in check (the
  check of a tab: its window's Check…, Test of its settings): it goes with its tab when another view closes that, a
  check that runs ended"""
  from contextlib import nullcontext
  from .tabs import closes_with_tab, through_cloudflare
  cloudflare = await through_cloudflare(view) # (what is typed in the terminal passes Cloudflare then: said over it)
  if view.client.is_deleted:
    return
  uid = check.get("uid")
  if uid is not None and uid not in view.rows: # (its tab was closed while the page was asked: no check of it)
    from .tabs import GONE, tell
    tell(GONE, "warning")
    return
  # (the page's own, not the asking dialog's: a form or a window that goes under it (its tab closed) does not take a
  # running check and its terminal with it, unended)
  area = getattr(view, "area", None)
  with area if area is not None else nullcontext():
    terminal = CheckTerminal(view, check, cloudflare)
  end = closes_with_tab(view, uid, terminal.dialog) if uid is not None else None
  try:
    await terminal.answer()
  finally:
    if end is not None:
      end()
