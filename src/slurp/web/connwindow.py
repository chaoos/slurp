"""The connection window of a tab in a browser (the TUI's ConnectionScreen without its links and drive, which are the
Links list: web/linklist.py; slurp/connview.py says what it shows): the state of the tab's SSH session and the course
of a (re)connect, who is logged in, what ssh makes of the destination, traffic, heartbeat, the ssh process and its TCP
connection, the login's last output, the events; SSH settings… (web/sshform.py), Links… (web/linklist.py), Check…,
Reconnect, Disconnect (web/tabs.py). Opened by a click on the header's words of the connection, and by the name of a
tab's row in the Endpoints.

It draws the tab's snapshot (core.connection(uid): made on the app's side each second while a page shows the window,
ui/webcore_tabs.py) and nothing of its own: the title and its level (the window's border), the rows, the buttons that
fit. Again at each new snapshot (the tab's topic "connection"), a row in place where the rows are the same ones: the
browser keeps where the window is scrolled to and what has the focus. What a button does is the app's command by the
tab's uid; what it did the app says to the views showing the tab: the page says only what was refused.

The window only shows and acts: a click beside it closes it too (it asks nothing: Disconnect does not ask in the
terminal either). It goes when another view closes its tab (every browser is told who did: the window says nothing
more). What its buttons open (the SSH form, the check, the list of links) is no part of it: the form and the check of
the tab go with the tab themselves, the list is of the tab the page shows then.

A page that came through a Cloudflare web link is told so at the login's last lines (they are what the tab's shared
login shows, where the same is said)."""

from . import theme
from .. import connview as CV
from . import tabs as T
from .joblist import STYLE_CLASS
from .help import help_corner

# where the TUI's texts name its keys or its windows, the web names its own, and what is of the machine slurp runs on
# is titled so (drafts, for Roman's OK)
MACHINE_NOTE = ("What ssh makes of the destination, the ssh process and its TCP connection are those of the machine slurp "
                "runs on.") # (the TUI's window says nothing: its terminal is on that machine)
SECTIONS = {"SSH process": "SSH process on the machine slurp runs on"} # (a section's title in the TUI -> here)
LINKS_TIP = "the links and the drive of this tab: its shells and directories for your own terminal, the web links" # (the TUI's window has them in it)
LINKS_OTHER_TIP = LINKS_TIP + " (this page shows the tab then)" # (the window of a tab the page does not show: from the Endpoints)
# (the login's last lines are shown to any page that opens the window: in one that came through a Cloudflare web link
# said there, as over the login itself: decision L1.10 of M5)
LOGIN_CLOUDFLARE = ("This page came through a Cloudflare web link: Cloudflare carries the login's output shown here, and can "
                    "read it (it ends the HTTPS). An SSH web link, or slurp's terminal, passes it only between this browser "
                    "and slurp.")
LOGIN_SECTION = "Login output" # (connview's title of that section)
LOGIN_LINE = "\0login" # (the label of a row of that section here: a line of code, as the cluster printed it)
ENDING = "slurp is ending"

BORDER = {"good": "var(--s-ok)", "warn": "var(--s-warn)", "bad": "var(--s-err)"} # (the TUI's $success, $warning, $error border)
WIDE = "width: min(110ch, 96vw); max-width: 96vw; max-height: 92dvh"
OPEN = set() # the pages (their client ids) whose window is open


def link_url(part):
  """The URL of a part that is a link ((text, "link", url) with a web address), else None"""
  if len(part) > 2 and part[1] == "link" and str(part[2]).startswith(("https://", "http://")):
    return part[2]
  return None

def show_parts(box, parts):
  """connview's parts in box, in a line (a new line where a text has one); a link opens a new browser tab"""
  from nicegui import ui
  box.clear()
  with box:
    for part in parts:
      url = link_url(part)
      if url is not None:
        ui.link(part[0], url, new_tab=True).props('rel="noopener noreferrer"').style("overflow-wrap: anywhere")
      else:
        ui.label(part[0]).classes(STYLE_CLASS.get(part[1], "")).style("display: inline; white-space: pre-wrap")

def show_value(box, label, parts):
  """A row's value in its box. The course of a connect (Status) has its first part's weight throughout, as the
  terminal's: bold while it connects, is connected or failed, not while there is none ("not connected")"""
  bold = label == "Status" and bool(parts) and "bold" in parts[0][1]
  box.classes(add="text-weight-bold") if bold else box.classes(remove="text-weight-bold")
  show_parts(box, parts)


class ConnectionWindow:
  """The window of one tab in one page, until it is closed"""

  def __init__(self, view, uid):
    self.view, self.core, self.client, self.uid = view, view.core, view.client, uid
    self.viewer = (self.client.id, "connection")
    self.name = view.rows.get(uid, {}).get("name", "")
    self.dialog = None
    self.drawn = []   # the rows in the grid: (label, parts, its elements, the box of its value)
    self.shown_title = self.shown_level = self.shown_buttons = self.shown_other = None
    self.busy = False # a command of a button runs
    self.cloudflare = False # the page came through a Cloudflare web link

  async def show(self):
    """The dialog, until it is closed"""
    from nicegui import ui
    from .job_actions import answer_of
    end = timer = None
    try:
      try:
        snapshot = await self.core.connection_shown(self.viewer, self.uid) # (built each second from now on)
      except RuntimeError: # (slurp is ending)
        return
      if self.client.is_deleted:
        return
      if snapshot is None:
        T.tell(T.GONE, "warning")
        return
      self.name = snapshot["name"]
      self.cloudflare = await T.through_cloudflare(self.view)
      if self.client.is_deleted:
        return
      with ui.dialog() as self.dialog, ui.card().classes("gap-2").style(WIDE).props('data-testid="conn-window"') as self.card:
        help_corner("ConnectionScreen")
        self.title = ui.element("div").classes("text-weight-bold").props('data-testid="conn-title"')
        self.note = ui.label(MACHINE_NOTE).classes("text-grey-7 text-caption").props('data-testid="conn-note"')
        with ui.scroll_area().classes("slurp-dialog-body slurp-dialog-fill").style("height: min(66dvh, 46rem)"):
          self.grid = ui.grid(columns="max-content 1fr").classes("gap-x-4 gap-y-0 w-full").props('data-testid="conn-rows"')
        with ui.row().classes("w-full items-center gap-2 slurp-dialog-buttons"):
          flat = "no-caps flat"
          self.buttons = {
            "settings": ui.button("SSH settings…", on_click=self.settings).props(flat).tooltip(CV.SETTINGS_TIP),
            "links": ui.button("Links…", on_click=self.links).props(flat),
          }
          with self.buttons["links"]:
            self.links_tip = ui.tooltip(LINKS_TIP)
          ui.space()
          self.buttons.update({
            "check": ui.button("Check…", on_click=self.check).props(flat).tooltip(CV.CHECK_TIP),
            "reconnect": ui.button("Reconnect", icon=theme.icon("reconnect"), on_click=self.reconnect, color="primary").props("no-caps")
              .tooltip(CV.web_words(CV.RECONNECT_TIP)),
            "disconnect": ui.button("Disconnect", icon=theme.icon("disconnect"), on_click=self.disconnect, color="negative").props(flat),
          })
          ui.button("Close", on_click=self.dialog.close).props(flat).classes("slurp-last")
        timer = ui.timer(1.0, self.draw) # (a tab that went while the snapshot's topic was not heard; the tab the page shows)
      end = T.subscribe_connection(self.view, self.uid, self.draw)
      self.dialog.open()
      self.draw()
      await answer_of(self.dialog)
    finally:
      if end is not None:
        end()
      if timer is not None:
        timer.cancel()
      try:
        await self.core.connection_unshown(self.viewer)
      except RuntimeError: # (slurp is ending: nothing is built any more)
        pass

  @property
  def closed(self):
    """It is closed, or closing (its dialog said so and is deleted in a moment), or its page is gone"""
    return self.dialog is None or self.dialog.is_deleted or not self.dialog.value or self.client.is_deleted

  # ---- the snapshot, drawn
  def draw(self):
    """(at each new snapshot, and each second) The tab's connection as it is now"""
    if self.closed:
      return
    snapshot = self.core.connection(self.uid)
    if snapshot is None:
      if self.uid not in self.view.rows: # (its tab was closed; None while its row is there: the row goes in a moment)
        self.dialog.close() # (every browser is told who closed the tab: nothing more is said, as of every dialog of a tab)
      return
    self.name = snapshot["name"]
    if snapshot["title"] != self.shown_title:
      self.shown_title = snapshot["title"]
      show_parts(self.title, snapshot["title"])
    if snapshot["level"] != self.shown_level:
      self.shown_level = snapshot["level"]
      self.card.style(f"border-left: 4px solid {BORDER.get(snapshot['level'], BORDER['warn'])}")
      self.card.props(f'data-level="{snapshot["level"]}"')
    if self.note.visible != (not snapshot["local"]):
      self.note.visible = not snapshot["local"]
    fit = {**snapshot["buttons"], "links": True}
    if fit != self.shown_buttons:
      self.shown_buttons = fit
      for name, button in self.buttons.items():
        button.visible = bool(fit.get(name))
    other = self.view.in_transfers or self.view.shown != self.uid
    if other != self.shown_other:
      self.shown_other = other
      self.links_tip.text = LINKS_OTHER_TIP if other else LINKS_TIP
    self.draw_rows(snapshot["rows"])

  def draw_rows(self, rows):
    """The rows: one that is the same row as before (its place and label) keeps its elements, its value drawn again
    when it differs; from the first that is another one (an event came: they grow at the top) they are made anew"""
    from nicegui import ui
    rows, login = list(rows), False
    for i, (label, parts) in enumerate(rows): # (the login's lines: code, in a font of equal widths, as the terminal's)
      if parts is None:
        login = label == LOGIN_SECTION
      elif login:
        rows[i] = (LOGIN_LINE, parts)
    same = 0
    for (label, parts), old in zip(rows, self.drawn):
      if label != old[0] or (parts is None) != (old[1] is None):
        break
      same += 1
    for i in range(same):
      label, parts = rows[i]
      old = self.drawn[i]
      if parts != old[1]:
        show_value(old[3], label, parts)
        self.drawn[i] = (label, parts, old[2], old[3])
    for _label, _parts, elements, _box in self.drawn[same:]:
      for element in elements:
        element.delete()
    del self.drawn[same:]
    with self.grid:
      for label, parts in rows[same:]:
        if parts is None: # (a section's title, with a gap above)
          title = ui.label(SECTIONS.get(label, label)).classes("slurp-section q-mt-md").style("grid-column: 1 / -1")
          made = [title]
          if label == LOGIN_SECTION and self.cloudflare:
            made.append(ui.label(LOGIN_CLOUDFLARE).classes("text-amber-9").style("grid-column: 1 / -1").props('data-testid="cloudflare-note"'))
          self.drawn.append((label, None, made, None))
          continue
        if label == LOGIN_LINE:
          box = ui.element("div").classes("slurp-login-line").props('data-testid="login-line"')
          show_value(box, label, parts)
          self.drawn.append((label, parts, [box], box))
          continue
        name = ui.label(label).classes("text-weight-bold").style("white-space: nowrap")
        box = ui.element("div").style("min-width: 0; overflow-wrap: anywhere")
        show_value(box, label, parts)
        self.drawn.append((label, parts, [name, box], box))

  # ---- the buttons
  async def run(self, work):
    """A button's command, one at a time (a second click while it runs does nothing)"""
    if self.busy or self.closed:
      return
    self.busy = True
    acting = [self.buttons[name] for name in ("reconnect", "disconnect")]
    for button in acting:
      button.disable()
    try:
      with self.view.area: # (what it opens or shows is the page's, not this window's: it stays when the window goes)
        await work()
    finally:
      self.busy = False
      if not self.client.is_deleted:
        for button in acting:
          if not button.is_deleted:
            button.enable()

  def refused(self, why):
    """What the app refused, said (a tab that is closed: the window goes, every browser is told who closed it)"""
    if why and not self.client.is_deleted and (why != T.GONE or self.uid in self.view.rows):
      T.tell(f"{self.name}: {why}" if self.name and not why.startswith(self.name) else why, "warning")

  async def reconnect(self):
    """Reconnect: the window closes, the page shows the tab and its login (decision L1.7 of M5)"""
    async def work():
      why = await T.reconnect(self.view, self.uid)
      if why:
        self.refused(why)
      elif not self.closed:
        self.dialog.close()
    await self.run(work)

  async def disconnect(self):
    """Disconnect: the window stays and follows (the terminal's does not ask either)"""
    async def work():
      self.refused(await T.disconnect(self.view, self.uid))
    await self.run(work)

  async def check(self):
    """Check…: the check of the tab's connection as it is set up, in a terminal of this page, over the window"""
    async def work():
      try:
        await T.check_tab(self.view, self.uid)
      except RuntimeError:
        self.refused(ENDING)
    await self.open(work)

  async def settings(self):
    """SSH settings…: the tab's form (the window follows what is saved)"""
    async def work():
      from .sshform import edit_settings
      await edit_settings(self.view, self.uid)
    await self.open(work)

  async def links(self):
    """Links…: the list of this tab's links and its drive (decision L1.6: a dialog of its own). The list is of the
    tab the page shows: a window of another tab (opened from the Endpoints) shows its tab in the page first"""
    async def work():
      from .linklist import open_links
      if self.view.in_transfers or self.view.shown != self.uid:
        if self.view.show_cluster(self.uid) is None:
          return
      await open_links(self.view)
    await self.open(work)

  async def open(self, work):
    """A dialog of a button, over the window: made in the page (it is not the window's: it stays, and ends its own
    way, when the window goes with its tab)"""
    if self.closed:
      return
    if self.uid not in self.view.rows:
      self.draw()
      return
    with self.view.area:
      await work()


async def open_connection(view, uid):
  """The connection window of the tab with that uid, in a dialog, until it is closed (a tab that is closed: said)"""
  if uid not in view.rows:
    T.tell(T.GONE, "warning")
    return
  key = view.client.id
  if key in OPEN: # (a second click before the first one's window is there)
    return
  OPEN.add(key)
  try:
    await ConnectionWindow(view, uid).show()
  finally:
    OPEN.discard(key)
