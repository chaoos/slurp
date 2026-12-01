"""The links and their sessions in a browser (the links part of the TUI's connection window; slurp/linkview.py says
what it shows): a dialog with the drive of the tab shown (web/drive.py: its section) and the table of the tab's links
and the web links with their sessions and health; a link's row opens its window (web/linkwindow.py), a session's
asks to disconnect it.

The links are the app's, the same in every view: the rows are drawn from the masked copies of the snapshot
(core.links(): a password and a token are dots there), again at each new snapshot and each second (the durations are
counted here); this browser's own: the row chosen. A click chooses a row (the terminal's cursor; web/chosenrow.py, as
the endpoints): the note under the table says what it is, the bar above acts on it (Open: the link's window, also a
click on its id; Disconnect: the session chosen, after the terminal's question). The dialog only shows and acts: a
click beside it closes it too. The Transfers tab is no tab of a cluster: there it lists the web links, without a
drive."""

import time

from .. import linkview as LV
from .joblist import parts, symbol

# where the TUI's texts name its keys or a click, the web names its controls or says nothing (drafts, for Roman's OK)
TITLE = LV.LINKS_TITLE.replace(" (click one)", "")
WEB_TITLE = "Links: web views of this slurp (a tab's list has its shells and drives too)"
NO_LINKS = "Links: none. Shell on the cluster → From your own terminal…, Map a directory… or This slurp in your browser… makes one."
NO_WEB_LINKS = "Links: no web link. This slurp in your browser… makes one."
SESSION_HINT = "click: disconnect" # (the terminal's last cell of an open session: the web's bar has Disconnect)
TIPS = {"open": "the link's window: its commands, Copy, Extend, New password, Revoke (also: a click on its id)",
        "disconnect": "end the session chosen"}
# decision 8: the page knows the link it came through, not its session
THIS_VIEW = (" ◀ this view", "bold green") # (linkview.link_table's mark of a Cloudflare link, for an SSH web link too)
PAGE_LINK = "this page came through this link"
MAY_END_PAGE = ("This page came through this link: disconnecting this session may end this page (if it is the session "
                "of the browser you are using). The page then loses slurp until you log in through a web link again "
                "(this one, if it takes more logins) or use slurp's terminal.")
ENDED = "that session has ended already"

COLUMNS = [(f"c{i}", label) for i, label in enumerate(LV.LINK_COLUMNS)]
# the first cell: a link's id opens its window; a session's is indented under its link
LINK_CELL = ('<q-td :props="props"><template v-if="props.row.kind === \'link\'">'
             '<a role="link" tabindex="0" class="cursor-pointer text-primary text-weight-bold" style="text-decoration: underline" '
             '@click.stop="$parent.$parent.$emit(\'open\', props.row.link)" '
             '@keydown.enter.stop="$parent.$parent.$emit(\'open\', props.row.link)">{{ props.row.link }}</a>'
             '<span v-for="p in props.value.slice(1)" :class="p.c">{{ p.t }}</span></template>'
             '<template v-else><span v-for="p in props.value" :class="p.c" style="white-space: pre">{{ p.t }}</span></template></q-td>')
CELL = '<q-td :props="props"><span v-for="p in props.value" :class="p.c" style="white-space: pre-wrap">{{ p.t }}</span></q-td>'

OPEN = set() # the pages (their client ids) whose list is open


def shown_links(view, uid, now=None):
  """The links the list of the tab uid shows, as the snapshot of the moment has them (None: no tab, the Transfers
  tab: the web links)"""
  links = view.core.links()["links"]
  name = view.rows.get(uid, {}).get("name") if uid is not None else None
  if name is None:
    return LV.shown_links([l for l in links if l.kind == "web"], None, now)
  return LV.shown_links(links, name, now)

def browser_rows(view, links, now=None):
  """The terminal's rows of links and sessions (linkview.link_table) as the table takes them"""
  from ..transferview import with_icons
  from .links import this_view
  out, by_id = [], {link.id: link for link in links}
  for key, cells in LV.link_table(links, now, this_view_link=lambda link: this_view(view, link), pages=view.core.links()["pages"]):
    kind, link_id, session_id = LV.row_of(key)
    if kind == "link" and not by_id[link_id].cloudflare and this_view(view, by_id[link_id]):
      # (the terminal marks the session of an SSH web link; a page knows its link, not its session: decision 8)
      cells = [[*cells[0], THIS_VIEW], *cells[1:]]
    row = {"id": key, "kind": kind, "link": link_id, "session": session_id,
           "title": f"link {link_id}" if kind == "link" else f"session {session_id} of link {link_id}"}
    for (name, _), cell in zip(COLUMNS, cells):
      row[name] = parts(with_icons([p for p in cell if p[0] != SESSION_HINT], symbol))
    out.append(row)
  return out


class LinkList:
  """The list's dialog of one page, for the tab it shows when it opens"""

  def __init__(self, view):
    self.view, self.core, self.client = view, view.core, view.client
    self.uid = None if view.in_transfers else view.shown # (the Transfers tab: no tab's links, no drive)
    self.viewer = (self.client.id, "links")
    self.shown_rows = self.shown_note = self.shown_title = None
    self.now = time.time # (the clock the durations are counted with)

  async def show(self):
    """The dialog, until it is closed"""
    from nicegui import ui
    from . import links
    from .chosenrow import ChosenRow
    from .drive import drive_section
    from .job_actions import answer_of, sym
    end = timer = None
    try:
      await self.core.links_shown(self.viewer, self.uid) # (the tab's drive gets its state; traffic follows each second)
      if self.client.is_deleted:
        return
      with ui.dialog() as self.dialog, ui.card().style("width: min(150ch, 96vw); max-width: 96vw; max-height: 92vh"):
        self.drive_box = ui.column().classes("w-full gap-1")
        self.draw_drive = drive_section(self.view, self.uid, self.drive_box) if self.uid is not None else None
        if self.draw_drive is None:
          self.drive_box.visible = False
        self.title = ui.label("").classes("text-weight-bold").props('data-testid="links-title"')
        with ui.row().classes("items-center gap-2 w-full") as self.bar: # (what acts on the row chosen)
          flat = "no-caps dense flat"
          self.buttons = {
            "open": ui.button("Open", on_click=lambda: self.open(self.row.id)).props(flat).tooltip(TIPS["open"]),
            "disconnect": ui.button(sym("disconnect", "Disconnect"), on_click=self.disconnect, color="negative").props(flat).tooltip(TIPS["disconnect"]),
          }
        columns = [{"name": name, "label": label, "field": name, "align": "left"} for name, label in COLUMNS]
        self.table = ui.table(columns=columns, rows=[], row_key="id", pagination={"rowsPerPage": 0}) \
          .classes("w-full").props('flat dense hide-bottom table-style="max-height: 50vh"')
        self.table.add_slot(f"body-cell-{COLUMNS[0][0]}", LINK_CELL)
        for name, _ in COLUMNS[1:]:
          self.table.add_slot(f"body-cell-{name}", CELL)
        self.table.on("open", lambda e: self.open(f"link|{e.args}"))
        self.row = ChosenRow(self.table, self.show_chosen)
        self.note = ui.element("div").classes("q-px-sm").props('data-testid="links-note"')
        with ui.row().classes("w-full justify-end"):
          ui.button("Close", on_click=self.dialog.close).props("flat no-caps")
        timer = ui.timer(1.0, self.draw) # (durations, how long a link is valid: counted here)
      end = links.subscribe(self.view, self.draw)
      self.draw()
      self.dialog.open()
      await answer_of(self.dialog)
    finally:
      if end is not None:
        end()
      if timer is not None:
        timer.cancel()
      await self.core.links_unshown(self.viewer)

  # ---- the rows
  def draw(self):
    """The drive and the table from the snapshot of the moment. The rows are sent to the browser only when they
    changed, by their keys: it keeps where the table is scrolled to and what has the focus"""
    if self.dialog.is_deleted:
      return
    if self.draw_drive is not None:
      self.draw_drive()
    now = self.now()
    found = shown_links(self.view, self.uid, now)
    web_only = self.uid is None or self.uid not in self.view.rows
    title = (WEB_TITLE if web_only else TITLE) if found else (NO_WEB_LINKS if web_only else NO_LINKS)
    if title != self.shown_title:
      self.title.text = self.shown_title = title
    rows = browser_rows(self.view, found, now)
    if rows != self.shown_rows:
      self.table.rows = self.shown_rows = rows
    for element in (self.table, self.bar):
      if element.visible != bool(rows):
        element.visible = bool(rows)
    self.row.follow(rows)
    self.show_chosen()

  def chosen(self):
    """(kind, the link's masked copy, its session) of the row chosen, as they are now (None each: no row, gone)"""
    from .links import find
    if self.row.id is None:
      return None, None, None
    kind, link_id, session_id = LV.row_of(self.row.id)
    link = find(self.view, link_id)
    session = next((s for s in link.sessions if s.id == session_id), None) if link is not None and session_id else None
    return kind, link, session

  def show_chosen(self):
    """The note of the row chosen, and what the bar can do with it"""
    from .job_actions import show_parts
    from .links import this_view
    kind, link, session = self.chosen()
    note = []
    if link is not None:
      own = this_view(self.view, link)
      if kind == "link":
        note = [(LV.link_title(link), "bold"), *([(f" · {PAGE_LINK}", "bold green")] if own else [])]
      elif session is not None:
        live = session.ended is None
        note = [(f"Session {session.id} of link {link.id} ({link.title})" + ("" if live else " · ended"), "bold" if live else "dim"),
                *([(f" · {PAGE_LINK}: Disconnect may end this page", "bold red")] if own and live else [])]
    if note != self.shown_note:
      self.shown_note = note
      show_parts(self.note, note)
    can = {"open": link is not None, "disconnect": kind == "session" and session is not None and session.ended is None}
    for name, button in self.buttons.items():
      if button.enabled != can[name]:
        button.set_enabled(can[name])

  # ---- what acts on the row chosen
  async def open(self, key):
    """Open, or a click on a link's id: the window of the link (of a session's row: of its link), over this list"""
    from .job_actions import tell
    from .links import GONE, find
    if key is None:
      return
    link_id = LV.row_of(key)[1]
    if any(r["id"] == f"link|{link_id}" for r in self.table.rows) and LV.row_of(self.row.id or "|")[1] != link_id:
      self.row.choose(f"link|{link_id}") # (a click on an id chooses its row too)
    if find(self.view, link_id) is None:
      tell(GONE, "warning")
      return
    from .linkwindow import open_link
    await open_link(self.view, link_id)

  async def disconnect(self):
    """Disconnect of the session chosen: the terminal's question (on the link this page came through: that it may end
    this page), then the app; what it refuses is said here"""
    from .job_actions import tell
    from .links import GONE, this_view
    kind, link, session = self.chosen()
    if kind != "session":
      return
    if link is None:
      tell(GONE, "warning")
      return
    if session is None or session.ended is not None:
      tell(ENDED, "warning")
      return
    title, message, label = LV.disconnect_question(session)
    if this_view(self.view, link):
      message = [*message, ("\n\n" + MAY_END_PAGE, "bold red")]
    if not await question(title, message, label):
      return
    ok, why = await self.core.session_disconnect(link.id, session.id)
    if self.client.is_deleted: # (it was this page's session)
      return
    if not ok:
      tell(why, "warning")


async def question(title, message, label):
  """A question whose message is parts (the TUI's ConfirmScreen with a Text): No, or the button that confirms ->
  whether it was confirmed"""
  from nicegui import ui
  from .job_actions import answer_of, asking, show_parts
  with asking() as dialog, ui.card().classes("w-full max-w-2xl"):
    ui.label(title).classes("text-weight-bold")
    show_parts(ui.element("div"), message)
    with ui.row().classes("w-full justify-end gap-2"):
      ui.button("No", on_click=lambda: dialog.submit(False)).props("flat no-caps")
      ui.button(label, color="negative", on_click=lambda: dialog.submit(True)).props("no-caps")
  return bool(await answer_of(dialog))

async def open_links(view):
  """The list of links and sessions of the tab the view shows (Transfers: the web links), with that tab's drive, in a
  dialog, until it is closed"""
  key = view.client.id
  if key in OPEN:
    return
  OPEN.add(key)
  try:
    await LinkList(view).show()
  finally:
    OPEN.discard(key)
