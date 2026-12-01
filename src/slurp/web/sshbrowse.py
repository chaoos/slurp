"""Browse… of the SSH form in a browser (the TUI's file picker of the machine slurp runs on, without its preview): an
identity file (a private key) of the machine slurp runs on to choose, in a dialog over the form. It lists NAMES only
(core.ssh_browse: sshform.browse_listing; hidden files too: keys live in ~/.ssh): nothing of a file is opened, read or
shown, on either side. A click on a directory goes into it, ↑ Up to the one above, a click on a file chooses it and
Choose takes it: the identity files' field with it (core.ssh_browse_chosen)."""

from .. import sshform as SF

CELL = ('<q-td :props="props" :class="[props.row.dir ? \'text-blue-8 text-weight-bold\' : \'\', '
        'props.row.name === props.row.sel ? \'bg-blue-1\' : \'\']">{{ props.value }}</q-td>')
# where the TUI's texts name its keys, the web names its controls (drafts, for Roman's OK)
HINT = "a click: into a directory, or on a file; Choose takes it" # (the TUI's: Enter or a click: into a directory, or choose the file)
UP_TIP = "the directory above"                                    # (the TUI's: … (Backspace))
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
      ui.label(SF.BROWSE_TITLE).classes("text-weight-bold")
      with ui.row().classes("items-center w-full no-wrap gap-2"):
        self.up_button = ui.button("↑ Up", on_click=self.up).props("no-caps dense flat").tooltip(UP_TIP)
        self.path = ui.label("").props('data-testid="ssh-browse-path"').style("font-family: monospace; word-break: break-all")
      self.table = ui.table(columns=[{"name": "shown", "label": "Name", "field": "shown", "align": "left"}], rows=[], row_key="name",
                            pagination={"rowsPerPage": 0}) \
        .classes("w-full").props('flat dense virtual-scroll hide-bottom hide-header table-style="height: 50vh"')
      self.status = ui.label("").classes("text-grey-7").props('data-testid="ssh-browse-status"')
      with ui.row().classes("w-full justify-end gap-2"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
        self.ok = ui.button("Choose", on_click=self.choose, color="primary").props("no-caps")
    self.table.add_slot("body-cell", CELL)
    self.table.on("rowClick", lambda e: self.clicked(e.args[1]["name"]) if len(e.args) > 1 and e.args[1] else None, [[], ["name"], None])

  def show(self, listing):
    """A directory as listed: its names (directories first), the field's last file chosen if it is in it"""
    import os
    self.listing = listing
    current = listing.get("current") or ""
    names = [name for name, is_dir in listing["entries"] if not is_dir]
    self.selected = os.path.basename(current) if current and os.path.dirname(current) == listing["path"] and os.path.basename(current) in names else ""
    self.path.text = listing["shown"]
    self.up_button.set_enabled(listing["parent"] is not None)
    self.table.rows = [{"name": name, "shown": name + ("/" if is_dir else ""), "dir": is_dir, "sel": self.selected} for name, is_dir in listing["entries"]]
    self.say("")

  def say(self, why):
    """The line below the list: what could not be listed (red), else how many there are and what a click does"""
    listing = self.listing
    self.ok.set_enabled(bool(self.selected) and not self.busy)
    if why:
      self.status.text = why
      self.status.classes(replace="text-red-8")
      return
    files = sum(not is_dir for _name, is_dir in listing["entries"])
    self.status.text = (f"{listing['shown']}: {files} file{'' if files == 1 else 's'}"
                        + (" · " + CUT.format(n=len(listing["entries"])) if listing["more"] else "") + " · " + HINT)
    self.status.classes(replace="text-amber-9" if listing["more"] else "text-grey-7")

  async def go(self, path):
    """Another directory, listed by the app; one that cannot be listed: said, the list stays"""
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
      self.show(listing)

  async def up(self):
    await self.go(self.listing["parent"])

  async def clicked(self, name):
    import os
    entry = next((e for e in self.listing["entries"] if e[0] == name), None)
    if entry is None or self.busy:
      return
    if entry[1]:
      await self.go(os.path.join(self.listing["path"], name))
      return
    self.selected = name
    self.table.rows = [dict(row, sel=name) for row in self.table.rows]
    self.say("")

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
