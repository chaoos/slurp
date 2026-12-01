"""A link's window in a browser (the TUI's LinkScreen, ExtendScreen, WebEndingScreen and HelperSetupScreen;
slurp/linkview.py says what they show): its state, the commands for the user's own machine with Copy, the slurp
helper (Open on my computer, Copy helper link, Set up the helper…), New password, Extend lifetime…, Revoke; the
warning before a web link ends.

It draws the link's masked copy of the app's snapshot (web/links.py: find), each second (the texts count time) and at
each new snapshot: its password and the token of its URL are dots (decision 3 of M4). Only a Copy (links.copy) and Open
on my computer (links.helper_url) ask the app for the real text, which goes to the browser's clipboard or to the slurp
helper and into no element, no tooltip and no notification. What a button does is the app's command (it takes the
link's id, never a copy); what it did is said to every view by the app: the page says only what was refused.

The window and the helper's setup only show: a click beside them closes them too. Extend's dialog, Revoke's question
and the ending warning ask: only their buttons and Esc close them."""

import itertools
import json
import time

from .. import linkview as LV
from ..links import share
from . import links
from .joblist import STYLE_CLASS

# where the TUI's texts name its keys, its windows or "this view", the web names its own (drafts, for Roman's OK)
HELPER_NOTE = ("It {does}. Open on my computer hands the link to this browser, which starts the helper on the computer "
               "the browser runs on. Nothing happens? Then the helper is not set up there: Set up the helper… (once), or "
               "Copy helper link and open it there by hand: Win+R on Windows, xdg-open 'link' on Linux.")
THIS_PAGE = "  ◀ this page came through this link" # (the TUI's: ◀ one is this view (the browser you are using))
REVOKE_THIS_PAGE = ("This page came through this link: revoking it may end this page, and every other page that came "
                    "through it. You get back to slurp only in its terminal or through another web link.")
CLOSE_TIP = "the link stays (the header's ⇄: the list of links)" # (the TUI's: … (see the connection window))
DOWNLOAD_TIP = "{name}: this browser downloads it" # (the TUI's: …, in the browser that shows slurp now)
NOT_THERE = "that is not there (any more)"
# (a web link's terminal page: the TUI's words say "this very screen" and "as long as this one is" of its own terminal)
WEB_TEXTS = {share.TERMINAL_PAGE[0]: "Or the terminal page: slurp's terminal in the browser",
             share.TERMINAL_PAGE[1]: "one view of slurp's terminal is active at a time: as long as the terminal itself is, the browser shows "
                                     "a lock screen with Take over; a click on it (and Yes) makes the browser the active view"}

# the helper's link is opened in a frame nobody sees: a browser without the helper shows nothing, and the page stays
# (a browser that does not know slurp:// would put the link, with a web link's token, into its address bar, or an
# error page in slurp's place); the link is in no attribute of the page
OPEN = """const old = document.getElementById("slurp-helper-frame"); if (old) old.remove();
const f = document.createElement("iframe"); f.id = "slurp-helper-frame"; f.style.display = "none";
f.setAttribute("aria-hidden", "true"); document.body.appendChild(f);
try { f.contentWindow.location.href = %s; return true; } catch (e) { return false; }"""

WIDE = "width: min(110ch, 96vw); max-width: 96vw; max-height: 92vh"
COMMAND = "white-space: pre-wrap; overflow-wrap: anywhere; font-family: monospace; min-width: 0"
windows = itertools.count(1) # (a window's name as a viewer of the links: one page may show a link twice)


def now():
  """The clock the window's texts are counted with"""
  return time.time()

def helper_note(link):
  return HELPER_NOTE.format(does=LV.HELPER_DOES[link.kind])

def gone(view):
  """The page is gone (its link revoked, its browser closed): nothing of it is touched any more"""
  return view.client.is_deleted


class LinkWindow:
  """The window of one link in one page, until it is closed"""

  def __init__(self, view, link_id):
    self.view, self.core, self.link_id = view, view.core, link_id
    self.viewer = (view.client.id, f"link window {next(windows)}")
    self.shown_rows = self.shown_commands = self.shown_title = None
    self.dialog = self.timer = self.end = None

  def link(self):
    """The link's masked copy of the moment (None: gone)"""
    return links.find(self.view, self.link_id)

  async def show(self):
    from nicegui import ui
    from .job_actions import answer_of, show_parts, sym, tell
    if self.link() is None:
      tell(links.GONE, "warning")
      return
    try:
      await self.core.links_shown(self.viewer) # (its sessions and their traffic are followed while it is shown)
      cloudflare = await links.through_cloudflare(self.view)
      link = self.link()
      if gone(self.view):
        return
      if link is None:
        tell(links.GONE, "warning")
        return
      with ui.dialog() as self.dialog, ui.card().classes("gap-2").style(WIDE):
        self.title = ui.label("").classes("text-weight-bold").props('data-testid="link-title"')
        with ui.scroll_area().style("height: min(66vh, 46rem)"), ui.column().classes("w-full gap-2"):
          self.state = ui.element("div").classes("w-full").props('data-testid="link-state"')
          if share.is_public(link.relay):
            box = ui.element("div").classes("w-full q-pa-sm rounded-borders").style("border: 1px solid #ff8f00").props('data-testid="link-warning"')
            show_parts(box, LV.warning_text(link.relay, link.kind))
          if cloudflare: # (what a Copy hands out passes Cloudflare's servers)
            ui.label(LV.CLOUDFLARE_COPY).classes("text-amber-9").props('data-testid="cloudflare-note"')
          self.commands = ui.column().classes("w-full gap-2").props('data-testid="link-commands"')
        with ui.row().classes("w-full justify-end gap-2"):
          self.password = ui.button("New password", on_click=self.new_password).props("no-caps flat").tooltip(LV.TIPS["password"])
          self.password.visible = False
          self.extend = ui.button("Extend lifetime…", on_click=self.extend_it).props("no-caps flat").tooltip(LV.TIPS["extend"])
          self.revoke = ui.button(sym("revoke", "Revoke"), on_click=self.revoke_it, color="negative").props("no-caps flat").tooltip(LV.TIPS["revoke"])
          ui.button("Close", on_click=self.dialog.close, color="primary").props("no-caps").tooltip(CLOSE_TIP)
        self.timer = ui.timer(1.0, self.draw) # (its times are counted here: nothing is published for them)
      self.end = links.subscribe(self.view, self.draw)
      self.dialog.open()
      self.draw()
      await answer_of(self.dialog)
    finally:
      if self.end is not None:
        self.end()
      if self.timer is not None:
        self.timer.cancel()
      await self.core.links_unshown(self.viewer)

  @property
  def closed(self):
    """It is closed, or closing (its dialog said so and is deleted in a moment), or its page is gone"""
    return self.dialog is None or self.dialog.is_deleted or not self.dialog.value or gone(self.view)

  def draw(self):
    """(each second, and at each new snapshot) The link as it is now"""
    from .endpoints import show_rows
    from .job_actions import tell
    if self.closed:
      return
    link = self.link()
    if link is None: # (gone meanwhile)
      tell(links.GONE, "warning")
      self.dialog.close()
      return
    snapshot = self.core.links()
    title = LV.link_title(link)
    if title != self.shown_title:
      self.title.text = self.shown_title = title
    here = links.this_view(self.view, link)
    rows = LV.link_rows(link, this_view=here and link.cloudflare and link.ready(), now=now(), host_key=snapshot["host_key"])
    if here and not link.cloudflare: # (the page knows its link, not its session: decision 8)
      rows = [(label, [*items, (THIS_PAGE, "bold")] if label == "Sessions" else items) for label, items in rows]
    self.shown_rows = show_rows(self.state, rows, self.shown_rows)
    self.password.visible = link.auth == "password" and link.open()
    self.extend.visible = LV.can_extend(link)
    if self.revoke.enabled == link.finished:
      self.revoke.set_enabled(not link.finished)
    key = LV.commands_key(link) # (a new password does not change a masked copy: nothing to draw again)
    if key != self.shown_commands:
      self.shown_commands = key
      self.draw_commands(link, snapshot["web_ui"])

  def draw_commands(self, link, web_ui):
    """What is copied to the user's own machine, once the relay is ready (an own relay gives its port only then)"""
    from nicegui import ui
    from .job_actions import sym
    self.commands.clear()
    with self.commands:
      if not link.ready():
        ui.label(LV.COMMANDS_WAIT).classes(STYLE_CLASS["yellow"])
        return
      if LV.helper_possible(link):
        with ui.column().classes("w-full gap-1 q-pa-sm rounded-borders").style("border: 1px solid #1976d2").props('data-testid="link-helper"'):
          ui.label(LV.HELPER_TITLE).classes("text-weight-bold")
          ui.label(helper_note(link)).classes("text-grey-7")
          with ui.row().classes("gap-2"):
            ui.button("Open on my computer", on_click=self.open_helper, color="primary").props("no-caps dense").classes("q-px-sm")
            ui.button(sym("copy", "Copy helper link"), on_click=lambda: self.copy("helper")).props("no-caps dense outline").classes("q-px-sm")
            ui.button("Set up the helper…", on_click=self.set_up_helper).props("no-caps dense outline").classes("q-px-sm")
          # (what happens next is said here, not in a notification: it would lie over the window's buttons)
          self.helper_said = ui.label("").classes("text-green-8").props('data-testid="link-helper-said"')
          self.helper_said.visible = False
      for what, title, shown, note in LV.link_commands(link, web_ui, web=True):
        title, note = WEB_TEXTS.get(title, title), WEB_TEXTS.get(note, note)
        with ui.column().classes("w-full gap-0").props(f'data-testid="link-{what.replace(" ", "-")}"'):
          ui.label(title).classes("text-weight-bold")
          with ui.row().classes("w-full items-start no-wrap gap-2"):
            ui.label(shown).classes("grow bg-grey-2 q-px-sm").style(COMMAND)
            ui.button(sym("copy", "Copy"), on_click=lambda what=what: self.copy(what)).props("no-caps dense outline no-wrap").classes("q-px-sm").style("flex-shrink: 0")
          if what != "password":
            ui.label(note).classes("text-grey-7")

  # ---- the buttons
  async def copy(self, what):
    await links.copy(self.view, self.link_id, what, parent=self.dialog)

  async def open_helper(self):
    """Open on my computer: the page opens the helper's link itself (decision 11); it is shown nowhere"""
    from nicegui import ui
    from .job_actions import tell
    url = await links.helper_url(self.view, self.link_id)
    if self.closed:
      return
    if url is None:
      tell(links.GONE if self.link() is None else NOT_THERE, "warning")
      return
    try:
      await ui.run_javascript(OPEN % json.dumps(url), timeout=5)
    except TimeoutError: # (the browser did not answer: it may have opened it all the same)
      pass
    if not self.closed and not self.helper_said.is_deleted:
      self.helper_said.text, self.helper_said.visible = LV.HELPER_OPENED, True

  async def set_up_helper(self):
    with self.dialog: # (not where its button is: the commands are drawn anew when the relay changes, and what was opened there goes with them)
      await helper_setup(self.view)

  async def new_password(self):
    from .job_actions import tell
    ok, why = await self.core.link_new_password(self.link_id, by=links.page_link(self.view))
    if not ok and not gone(self.view):
      tell(why, "warning")

  async def extend_it(self):
    await extend(self.view, self.link_id)

  async def revoke_it(self):
    await revoke(self.view, self.link_id)


async def open_link(view, link_id):
  """The window of the link with that id, in a dialog, until it is closed (one that is gone: said)"""
  await LinkWindow(view, link_id).show()


async def revoke(view, link_id):
  """Revoke: asked first (of the link the page came through: that this may end this page), then the app revokes it ->
  whether it did. The page may be gone then: nothing of it is touched after"""
  from nicegui import ui
  from .job_actions import answer_of, asking, show_parts, tell
  link = links.find(view, link_id)
  if link is None:
    tell(links.GONE, "warning")
    return False
  title, message, label = LV.revoke_question(link)
  if links.this_view(view, link):
    message = [*message, ("\n\n" + REVOKE_THIS_PAGE, "bold red")]
  with asking() as dialog, ui.card().classes("w-full max-w-2xl"):
    ui.label(title).classes("text-weight-bold")
    show_parts(ui.element("div").props('data-testid="revoke-text"'), message)
    with ui.row().classes("w-full justify-end gap-2"):
      ui.button("No", on_click=lambda: dialog.submit(False)).props("flat no-caps")
      ui.button(label, color="negative", on_click=lambda: dialog.submit(True)).props("no-caps")
  if not await answer_of(dialog) or gone(view):
    return False
  ok, why = await view.core.link_revoke(link_id, by=links.page_link(view))
  if gone(view): # (its own link: the page said "Session ended." and is no more)
    return ok
  if not ok:
    tell(why, "warning")
  return ok


async def ask_extend(view, link_id):
  """Extend's dialog, then the app extends the link -> True: extended, False: refused (said), None: not asked for"""
  from nicegui import ui
  from .job_actions import answer_of, asking, buttons, show_parts, tell
  link = links.find(view, link_id)
  if link is None:
    tell(links.GONE, "warning")
    return False
  with asking() as dialog, ui.card().classes("w-full max-w-xl"):
    ui.label(LV.extend_title(link)).classes("text-weight-bold")
    choice = ui.select({seconds: label for label, seconds in LV.EXTEND_CHOICES}, value=3600, label="Longer by").props("outlined dense options-dense").classes("w-full")
    until = ui.element("div").props('data-testid="extend-until"')
    def show_until():
      found = links.find(view, link_id) # (as it is now: it may have been extended, or have ended, meanwhile)
      if found is not None and not dialog.is_deleted:
        show_parts(until, LV.extend_text(found, choice.value, now()))
    choice.on_value_change(show_until)
    show_until()
    buttons(dialog, "Extend", lambda: dialog.submit(choice.value)).props("color=primary")
  seconds = await answer_of(dialog)
  if not seconds or gone(view):
    return None
  ok, said = await view.core.link_extend(link_id, seconds, by=links.page_link(view))
  if not ok and not gone(view):
    tell(said, "warning", timeout=8)
  return ok

async def extend(view, link_id):
  """Extend lifetime…: how much longer, asked in a dialog, then the link is extended -> whether it was"""
  return bool(await ask_extend(view, link_id))


async def warn_ending(view, link_id, what, left):
  """The web link the page came through ends in a few minutes (what "expiry": it can be extended; "relay": its relay
  ends its tunnel, nothing to extend): the warning's dialog (web/links.py calls it once per end)"""
  from nicegui import ui
  from .job_actions import answer_of, asking
  link = links.find(view, link_id)
  if link is None or gone(view):
    return
  texts = LV.ending_texts(link, what, left)
  with asking() as dialog, ui.card().classes("w-full max-w-2xl").style("border-left: 6px solid #ff8f00"):
    ui.label(texts["title"]).classes("text-weight-bold")
    ui.label(texts["text"]).style("white-space: pre-wrap")
    with ui.row().classes("w-full justify-end gap-2"):
      ui.button(texts["close"], on_click=lambda: dialog.submit(None)).props("flat no-caps")
      ui.button(texts["window"], on_click=lambda: dialog.submit("window")).props("flat no-caps")
      if texts["extend"]:
        async def longer():
          if await ask_extend(view, link_id) is not None and not dialog.is_deleted: # (extended, or refused: said)
            dialog.submit(None)
        ui.button(texts["extend"], on_click=longer, color="primary").props("no-caps")
  if await answer_of(dialog) == "window" and not gone(view):
    await open_link(view, link_id)


async def helper_setup(view):
  """Set up the helper…: how, for Windows and Linux, the setup command to copy, the setup file to download"""
  from nicegui import ui
  from .clipboard import copy_text
  from .download import save
  from .job_actions import answer_of, sym, tell
  core = view.core
  setups = {system: await core.helper_setup(system) for system in ("Windows", "Linux")}
  if gone(view):
    return
  async def copy(setup):
    await copy_text(setup["command"], setup["copied"], parent=dialog)
  async def download(system, setup):
    name, data = await core.helper_file(system)
    if gone(view) or dialog.is_deleted:
      return
    save(view, name, data) # (bytes of slurp's, to the browser that asked)
    tell(setup["downloading"], timeout=10)
  with ui.dialog() as dialog, ui.card().classes("gap-2").style(WIDE):
    ui.label(LV.HELPER_SETUP_TITLE).classes("text-weight-bold")
    with ui.tabs(value="Windows").props("dense no-caps align=left") as tabs:
      for system in setups:
        ui.tab(system)
    with ui.tab_panels(tabs, value="Windows", animated=False).classes("w-full"):
      for system, setup in setups.items():
        with ui.tab_panel(system).classes("q-pa-none"):
          with ui.scroll_area().style("height: min(58vh, 40rem)"):
            ui.markdown(setup["text"]).classes("w-full")
          with ui.row().classes("w-full justify-end gap-2 q-mt-sm"):
            ui.button(sym("copy", "Copy the setup command"), on_click=lambda setup=setup: copy(setup)).props("no-caps outline") \
              .tooltip(f"to paste into {setup['where']}")
            ui.button("Download the setup", on_click=lambda system=system, setup=setup: download(system, setup), color="primary").props("no-caps") \
              .tooltip(DOWNLOAD_TIP.format(name=setup["name"]))
    with ui.row().classes("w-full justify-end"):
      ui.button("Close", on_click=dialog.close).props("no-caps flat")
  await answer_of(dialog)
