"""A tab's drive on the machine slurp runs on, in a browser (the TUI's DriveScreen and the drive section of its
connection window; slurp/linkview.py says what they show): Map a directory… (the directory of the cluster from the
tab's places or typed in, where it is mounted, read only; Mount here, Unmount; Make a link…: web/linksetup.py), and
the section of the links' dialog (its state, Mount…, Unmount, Remount, Force unmount).

The drive is the app's, the same in every view: a page draws its plain data from the snapshot of the links
(core.links()["drives"]) and counts its seconds itself; what it asks (Mount here, Unmount, …) the app does on its own
loop, the cluster is asked in threads there; how a mount went is told to this browser (links.teller) and the terminal.
It mounts on the machine slurp runs on, at a path typed in a browser: the section and the window say so in their
titles (decision 4 of M4)."""

from . import theme
from .. import linkview as LV
from .help import help_corner
from .busy import busy_click

# where the TUI's texts name a key or a window of the terminal, the web names its own controls (drafts, for Roman's OK)
MOUNT_TIP = "choose the directory and where it is mounted, and mount"
STATE_SHOWN = ("in the connection window", "in the list of links (the header's ⇄)")
SECTION_TITLE = "Drive of {name} · {where}"
NOT_MOUNTED = "not mounted"

OPEN = set() # (a page's client id, the tab's uid): its window Map a directory is open or being opened


def here_text(local_reason=None):
  """The window's words about a drive on the machine slurp runs on (the terminal's, which name its connection window)"""
  return LV.drive_here_text(local_reason).replace(*STATE_SHOWN)

def drive_in(view, uid):
  """(the tab has a drive section, its drive's data or None: none yet) as the snapshot of the moment has it; the
  local tab and a tab that is gone have none"""
  drives = view.core.links()["drives"]
  return uid in drives, drives.get(uid)

async def ask(view, command, *args, **kw):
  """A command of the core for a drive (it answers "" or why not): a refusal is said in this page"""
  from .links import tell
  why = await command(*args, **kw)
  if why and not view.client.is_deleted:
    tell(why, "error")
  return not why


def drive_section(view, uid, box):
  """The drive of the tab uid in box (the links' dialog): its state and its buttons -> a function that draws it
  again (at each new snapshot, each second while it is shown)"""
  from nicegui import ui
  from . import links
  from .endpoints import show_rows
  from .scriptview import confirm
  core = view.core
  shown = {"rows": None, "title": None}

  async def mount():
    await open_drive(view, uid)

  async def unmount():
    await ask(view, core.drive_unmount, uid, links.teller(view))

  async def remount():
    await ask(view, core.drive_remount, uid, links.teller(view))

  async def force():
    there, d = drive_in(view, uid)
    if d is None:
      return
    if await confirm(*LV.force_question(d)) and not view.client.is_deleted:
      await ask(view, core.drive_unmount, uid, links.teller(view), lazy=True)

  with box:
    title = ui.label("").classes("slurp-section").props('data-testid="drive-title"')
    rows = ui.element("div").classes("w-full").props('data-testid="drive-rows"')
    with ui.row().classes("items-center gap-2"):
      flat = "no-caps dense"
      buttons = {
        "mount": ui.button("Mount…", icon=theme.icon("drive"), on_click=busy_click(mount), color="primary").props(flat).classes("q-px-sm").tooltip(MOUNT_TIP),
        "unmount": ui.button("Unmount", on_click=busy_click(unmount)).props(flat + " outline").classes("q-px-sm"),
        "remount": ui.button("Remount", on_click=busy_click(remount)).props(flat + " outline").classes("q-px-sm").tooltip(LV.DRIVE_TIPS["remount"]),
        "force": ui.button("Force unmount", on_click=busy_click(force), color="negative").props(flat + " outline").classes("q-px-sm").tooltip(LV.DRIVE_TIPS["force"]),
      }

  def redraw():
    if box.is_deleted:
      return
    there, d = drive_in(view, uid)
    if box.visible != there:
      box.visible = there
    if not there:
      return
    snapshot = core.links()
    name = view.rows.get(uid, {}).get("name", "")
    text = SECTION_TITLE.format(name=name, where=LV.drive_here_title(snapshot["host"]))
    if text != shown["title"]:
      title.text = shown["title"] = text
    # (none yet: nobody looked at this tab's drive: as not mounted)
    shown["rows"] = show_rows(rows, LV.drive_rows(d) if d is not None else [("State", LV.one(NOT_MOUNTED, "dim"))], shown["rows"])
    can = LV.drive_buttons(d) if d is not None else {"mount": True, "unmount": False, "remount": False, "force": False}
    for key, button in buttons.items():
      if button.visible != can[key]:
        button.visible = can[key]

  redraw()
  return redraw


async def open_drive(view, uid):
  """Map a directory… of the tab uid, in a dialog, until it is closed"""
  key = (view.client.id, uid)
  if key in OPEN: # (a second click while the first one's cluster is asked)
    return
  OPEN.add(key)
  try:
    answer = await drive_window(view, uid)
  finally:
    OPEN.discard(key)
  if answer == "link" and not view.client.is_deleted: # (Make a link…: the setup of a drive for the user's own machine)
    from .linksetup import open_setup
    await open_setup(view, "drive", uid)

async def drive_window(view, uid):
  """The window Map a directory (the TUI's DriveScreen) -> "link": Make a link…, None: closed"""
  from nicegui import ui
  from . import links
  from .job_actions import answer_of, asking, show_parts
  from .links import tell
  core, client = view.core, view.client
  from .busy import opening
  data, closed = await opening(view, core.drive_window(uid)) # (the tab's sftp-server, folders and places: asked in a thread of the app's)
  if client.is_deleted or closed:
    return None
  if "error" in data:
    tell(data["error"], "warning")
    return None
  viewer = (client.id, f"drive {uid}")
  reason, home = data["local_reason"], data["home"]
  places = [(label, path) for label, path in data["places"] if path]
  first = data["drive"]
  shown = {"state": None}
  by_program = [False] # (the list set by what was typed: no choice of the user, the path stays as typed)

  def current():
    """The drive as it is now (the local tab's is in no snapshot: as the window got it)"""
    return core.links()["drives"].get(uid) or first

  def match_place():
    value = LV.place_of(remote.value, places, home)
    if place.value != value:
      by_program[0] = True
      try:
        place.value = value
      finally:
        by_program[0] = False

  def place_chosen(e):
    if by_program[0]:
      return
    if e.value == LV.OTHER_PLACE:
      remote.run_method("focus")
    elif e.value:
      remote.value = e.value

  def draw():
    if dialog.is_deleted:
      return
    d = current()
    text = LV.drive_state_text(d)
    if text != shown["state"]:
      shown["state"] = text
      show_parts(state, text)
    ours = LV.drive_ours(d)
    if unmount.visible != ours:
      unmount.visible, mount.visible = ours, not ours
    for field in (place, remote, path, keep): # (what is mounted: changed after Unmount)
      if field.enabled != (not ours and not reason):
        field.set_enabled(not ours and not reason)

  async def mount_here():
    where = (path.value or "").strip()
    if not where:
      tell(LV.NO_PATH, "error")
      return
    mount.disable() # (the cluster is asked whether it is a directory: a moment)
    try:
      await ask(view, core.drive_mount, uid, where, bool(read_only.value), remote.value or "~", links.teller(view),
                keep=bool(keep.value))
    finally:
      if not dialog.is_deleted:
        mount.enable()

  async def unmount_it():
    await ask(view, core.drive_unmount, uid, links.teller(view))

  end = end_tab = timer = None
  try:
    await core.links_shown(viewer, uid) # (its state follows the app while the window is open)
    if client.is_deleted:
      return None
    with asking() as dialog, ui.card().style("width: min(96ch, 96vw); max-width: 96vw"):
      help_corner("DriveScreen")
      ui.label(LV.drive_title(data["name"])).classes("text-weight-bold").props('data-testid="drive-window-title"')
      ui.label(LV.drive_here_title(data["host"])).classes("slurp-section")
      ui.label(here_text(reason)).style("white-space: pre-wrap")
      options = {**{p: label for label, p in places}, LV.OTHER_PLACE: LV.OTHER_PLACE}
      start = first["remote"] or home
      with ui.grid(columns="max-content 1fr").classes("w-full items-center gap-x-4 gap-y-1"):
        ui.label("Directory")
        with ui.row().classes("w-full items-center no-wrap gap-2 slurp-wrap"):
          place = ui.select(options, value=LV.place_of(start, places, home), on_change=place_chosen).props("dense outlined") \
            .style("min-width: min(14rem, 100%)").tooltip(LV.DRIVE_FIELD_TIPS["place"])
          remote = ui.input(value=start, on_change=lambda e: match_place()).props('dense outlined data-testid="drive-remote"') \
            .classes("col-grow slurp-path").tooltip(LV.DRIVE_FIELD_TIPS["remote"])
        ui.label("Mount at")
        path = ui.input(value=first["path"]).props('dense outlined data-testid="drive-path"').classes("w-full slurp-path").tooltip(LV.DRIVE_FIELD_TIPS["path"])
        ui.label("Read only")
        read_only = ui.switch(value=bool(first["read_only"]))
        ui.label("")
        with ui.column().classes("gap-0"):
          keep = ui.checkbox(LV.DRIVE_KEEP_LABEL, value=first.get("keep", True) is not False).props('dense data-testid="drive-keep"')
          ui.label(LV.DRIVE_KEEP_TEXT).classes("text-caption").style("opacity: 0.75; padding-left: 1.75rem")
      state = ui.element("div").props('data-testid="drive-state"')
      with ui.row().classes("w-full justify-end gap-2"):
        unmount = ui.button("Unmount", on_click=busy_click(unmount_it), color="negative").props("no-caps")
        mount = ui.button("Mount here", on_click=busy_click(mount_here), color="primary").props("no-caps")
      unmount.visible = False
      if reason:
        read_only.disable()
        keep.disable()
        mount.disable()
      ui.label(LV.DRIVE_OWN_TITLE).classes("slurp-section")
      ui.label(LV.DRIVE_OWN_TEXT).style("white-space: pre-wrap")
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Close", on_click=lambda: dialog.submit(None)).props("flat no-caps")
        link = ui.button("Make a link…", on_click=lambda: dialog.submit("link")).props("no-caps outline")
        if data["can_link"]:
          link.disable()
          link.tooltip(data["can_link"])
      timer = ui.timer(1.0, draw) # (the seconds of a mount that connects, of the next attempt)
    end = links.subscribe(view, draw)
    from .tabs import closes_with_tab
    end_tab = closes_with_tab(view, uid, dialog) # (its tab closed by another view: the window goes with it)
    draw()
    return await answer_of(dialog)
  finally:
    for ended in (end, end_tab):
      if ended is not None:
        ended()
    if timer is not None:
      timer.cancel()
    await core.links_unshown(viewer)
