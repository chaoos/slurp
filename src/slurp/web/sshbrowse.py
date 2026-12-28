"""Browse… of the SSH form in a browser (the TUI's file picker of the machine slurp runs on, without its preview): an
identity file (a private key) of the machine slurp runs on to choose, in a dialog over the form. It lists NAMES only
(core.ssh_browse: sshform.browse_listing; hidden files too: keys live in ~/.ssh): nothing of a file is opened, read or
shown, on either side. A click on a directory goes into it, ↑ Up to the one above, the path typed goes there (a
directory, or a file: its directory, the file chosen), Reload lists the directory again, the filter shows the files
whose name matches (directories stay, to go on); a click on a file chooses it and Choose takes it: the identity files'
field with it (core.ssh_browse_chosen)."""

from . import pull, theme
from .. import files, sshform as SF
from .help import help_corner

CELL = ('<q-td :props="props" :class="[props.row.dir ? \'text-blue-8 text-weight-bold\' : \'\', '
        'props.row.name === props.col.sel ? \'bg-blue-1\' : \'\']">{{ props.value }}</q-td>')
# where the TUI's texts name its keys, the web names its controls (drafts, for Roman's OK)
HINT = "a click: into a directory, or on a file; Choose takes it" # (the TUI's: Enter or a click: into a directory, or choose the file)
UP_TIP = "the directory above"                                    # (the TUI's: … (Backspace))
RELOAD_TIP = "list the directory shown again"                     # (the TUI's: … (r))
PATH_TIP = "a directory or a file: Enter goes there (~: your home on the machine slurp runs on)" # (the TUI's: … (~: your home))
FILTER = "filter the files: a part of the name, or a pattern: id_*, *.pem" # (the TUI's: … run_123*.log, step_??.out, *.[oe]*)
CUT = "only the first {n} entries are listed"                     # (the web's own: the terminal lists them all)
LISTING = "listing…"


class Browse:
  """The dialog of one choice: ask() -> the identity files' field with the file chosen, None: cancelled"""

  def __init__(self, view, field):
    self.view, self.core, self.field = view, view.core, field if isinstance(field, str) else ""
    self.listing, self.selected, self.busy = None, "", False

  async def ask(self):
    from .job_actions import answer_of
    from .tabs import tell
    try:
      listing = await self.core.ssh_browse(None, self.field)
    except RuntimeError as e: # (slurp is ending)
      listing = {"error": str(e)}
    if self.view.client.is_deleted:
      return None
    if "error" in listing:
      tell(listing["error"], "warning")
      return None
    self.build()
    self.show(listing)
    self.dialog.open()
    return await answer_of(self.dialog)

  def build(self):
    from nicegui import ui
    from .job_actions import asking
    with asking() as self.dialog, ui.card().classes("w-full max-w-3xl").props('data-testid="ssh-browse"'):
      help_corner("FilePickScreen")
      ui.label(SF.BROWSE_TITLE).classes("text-weight-bold")
      with ui.row().classes("items-center w-full no-wrap gap-2 slurp-path-bar"):
        self.up_button = ui.button("↑ Up", on_click=self.up).props("no-caps dense flat").tooltip(UP_TIP)
        self.path = ui.input(value="").props('dense data-testid="ssh-browse-path"').classes("col-grow slurp-path").tooltip(PATH_TIP)
        self.path.on("keydown.enter", self.path_submitted)
        reload = ui.button("Reload", icon=theme.icon("reload"), on_click=self.reload).props("no-caps dense flat aria-label=Reload").classes("slurp-icon").tooltip(RELOAD_TIP)
        pull.reloads(reload, self.reload, lambda: self.busy)
      self.filter = ui.input(placeholder=FILTER, on_change=lambda: self.populate()).props('dense clearable data-testid="ssh-browse-filter"').classes("w-full")
      self.table = ui.table(columns=[{"name": "shown", "label": "Name", "field": "shown", "align": "left"}], rows=[], row_key="name",
                            pagination={"rowsPerPage": 0}) \
        .classes("w-full slurp-dialog-body slurp-dialog-fill").props('flat dense virtual-scroll hide-bottom hide-header table-style="height: 50dvh"')
      theme.row_height(self.table, 40)
      self.status = ui.label("").classes("text-grey-7").props('data-testid="ssh-browse-status"')
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
        ui.space() # (Cancel at the left, the actions at the right)
        self.ok = ui.button("Choose", on_click=self.choose, color="primary").props("no-caps")
    self.table.add_slot("body-cell", CELL)
    self.table.on("rowClick", lambda e: self.clicked(e.args[1]["name"]) if len(e.args) > 1 and e.args[1] else None, [[], ["name"], None])

  def show(self, listing, keep=""):
    """A directory as listed: its names (directories first), the file typed in the path, or keep (Reload: the one
    chosen, if it is still there), else the field's last file chosen if it is in it"""
    import os
    self.listing = listing
    current = listing.get("current") or ""
    names = [name for name, is_dir in listing["entries"] if not is_dir]
    marked = listing.get("select") or keep or (os.path.basename(current) if current and os.path.dirname(current) == listing["path"] else "")
    self.selected = marked if marked in names else ""
    self.path.value = listing["shown"]
    self.up_button.set_enabled(listing["parent"] is not None)
    self.populate()

  def shown(self):
    """The entries the filter lets through: the directories, the files whose name matches"""
    text = (self.filter.value or "").strip()
    entries = [{"name": name, "dir": is_dir} for name, is_dir in self.listing["entries"]]
    return [(e["name"], e["dir"]) for e in files.pick_shown(entries, text)] if text else list(self.listing["entries"])

  def populate(self):
    """The list as filtered (a file chosen that the filter hides is chosen no more)"""
    if self.listing is None:
      return
    shown = self.shown()
    if self.selected not in [name for name, is_dir in shown if not is_dir]:
      self.selected = ""
    self.mark_chosen()
    self.table.rows = [{"name": name, "shown": name + ("/" if is_dir else ""), "dir": is_dir} for name, is_dir in shown]
    self.say("")

  def say(self, why):
    """The line below the list: what could not be listed (red), else how many there are and what a click does"""
    listing = self.listing
    self.ok.set_enabled(bool(self.selected) and not self.busy)
    if why:
      self.status.text = why
      self.status.classes(replace="text-red-8")
      return
    count = sum(not is_dir for _name, is_dir in listing["entries"])
    text = (self.filter.value or "").strip()
    if text: # (the terminal's words: … of … files match …)
      matched = sum(not is_dir for _name, is_dir in self.shown())
      counted = f"{matched} of {count} files match {text}"
    else:
      counted = f"{count} file{'' if count == 1 else 's'}"
    self.status.text = (f"{listing['shown']}: {counted}" + (" · " + CUT.format(n=len(listing["entries"])) if listing["more"] else "") + " · " + HINT)
    self.status.classes(replace="text-amber-9" if listing["more"] else "text-grey-7")

  async def go(self, path, keep=""):
    """Another directory (or a file typed: its directory, the file chosen), listed by the app; one that cannot be
    listed: said, the list stays"""
    if self.busy or path is None:
      return
    self.busy = True
    self.status.text = LISTING
    self.status.classes(replace="text-grey-7")
    try:
      listing = await self.core.ssh_browse(path, self.field)
    except RuntimeError as e:
      listing = {"error": str(e)}
    finally:
      self.busy = False
    if self.dialog.is_deleted:
      return
    if "error" in listing:
      self.say(listing["error"])
    else:
      self.show(listing, keep)

  async def up(self):
    await self.go(self.listing["parent"])

  async def path_submitted(self):
    """Enter in the path: there (~ and a relative path: in the home of the machine slurp runs on)"""
    text = (self.path.value or "").strip()
    if text:
      await self.go(text)

  async def reload(self):
    """The directory shown, listed again (new files, ones gone); the file chosen stays chosen if it is still there"""
    await self.go(self.listing["path"], keep=self.selected)

  async def clicked(self, name):
    import os
    entry = next((e for e in self.listing["entries"] if e[0] == name), None)
    if entry is None or self.busy:
      return
    if entry[1]:
      await self.go(os.path.join(self.listing["path"], name))
      return
    self.selected = name
    self.mark_chosen()
    self.say("")

  def mark_chosen(self):
    """The row chosen marked: the columns carry its name (a click sends the column, not every row again)"""
    if any(c.get("sel") != self.selected for c in self.table.columns):
      self.table.columns = [dict(c, sel=self.selected) for c in self.table.columns]

  async def choose(self):
    """Choose: the field with the file chosen (it replaces the field's last file if that is not there, else it is
    added: the app says which)"""
    import os
    if not self.selected or self.busy:
      return
    self.busy = True
    self.ok.disable()
    try:
      text = await self.core.ssh_browse_chosen(self.field, os.path.join(self.listing["path"], self.selected))
    except RuntimeError as e:
      text = None
      why = str(e)
    finally:
      self.busy = False
    if self.dialog.is_deleted:
      return
    if text is None:
      self.say(why)
    else:
      self.dialog.submit(text)


async def browse(view, field):
  """Browse…: an identity file of the machine slurp runs on to choose (names only: core.ssh_browse), for the identity
  files' field as typed -> the field's new text (core.ssh_browse_chosen), None: cancelled"""
  return await Browse(view, field).ask()
