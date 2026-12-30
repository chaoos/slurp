"""Choosing a file of a tab in a browser (the TUI's FilePickScreen, ui/screens/files.py; slurp/files.py says what it
shows): a dialog with the directory's listing (a click: into a directory, or on a file: the file under the cursor), Up,
the path to type, Reload, a filter of the file names, the end of the file under the cursor (and what describe(path,
tail) says of it), Choose and Cancel. Listed and read with the tab's connection, on threads (web/workers.py)."""

import os

from . import pull, theme
from .. import files
from ..cluster import listing as lister, remote
from .joblist import STYLE_CLASS
from .help import help_corner

STYLES = {**STYLE_CLASS, "bold blue": "text-blue-8 text-weight-bold"}
CELL = ('<q-td :props="props" :class="[props.row[props.col.name + \'_c\'], props.row.key === props.col.sel ? \'bg-blue-1\' : \'\']">'
        '{{ props.value }}</q-td>')

# where the TUI's texts name its keys, the web names its controls (drafts, for Roman's OK)
HINT = " · a click: into a directory, or on a file (its end below); Choose takes it" # (the TUI's: Enter or a click: …)
UP_TIP = "the directory above"                       # (the TUI's: … (Backspace))
RELOAD_TIP = "list the directory shown again"        # (the TUI's: … (r))


def describe_text(said):
  """What describe said (a text, or [(text, style)]) as parts"""
  if said is None:
    return []
  return list(said) if isinstance(said, list) else [(str(said), "")]


class FilePicker:
  """The dialog of one choice (its answer: the path, None: cancelled)"""

  def __init__(self, panel, title, start, describe=None, chosen=""):
    from nicegui import ui
    from .job_actions import asking
    from .workers import PageScheduler
    self.panel, self.describe, self.chosen = panel, describe, chosen
    self.path, self.entries, self.selected, self.previewed = start or "/", [], "", None
    with asking() as self.dialog, ui.card().classes("w-full max-w-5xl").style("height: 85dvh"):
      help_corner("FilePickScreen")
      ui.label(title).classes("text-weight-bold")
      with ui.row().classes("items-center w-full no-wrap gap-2 slurp-path-bar"):
        ui.button("↑ Up", on_click=self.up).props("no-caps dense flat").tooltip(UP_TIP)
        self.path_field = ui.input(value=self.path).props("dense").classes("col-grow slurp-path") \
          .tooltip("a directory or a file: Enter goes there (~: your home)")
        self.path_field.on("keydown.enter", self.path_submitted)
        reload = ui.button("Reload", icon=theme.icon("reload"), on_click=self.reload).props("no-caps dense flat aria-label=Reload").classes("slurp-icon").tooltip(RELOAD_TIP)
        pull.reloads(reload, self.reload, lambda: self.scheduler.running("fp-list"))
      self.filter = ui.input(placeholder="filter the files: a part of the name, or a pattern: run_123*.log, step_??.out, *.[oe]*",
                             on_change=lambda: self.populate()).props("dense clearable").classes("w-full")
      self.table = ui.table(columns=[{"name": k, "label": label, "field": k, "align": "left"}
                                     for k, label in (("name", "Name"), ("size", "Size"), ("mtime", "Modified"))],
                            rows=[], row_key="key", pagination={"rowsPerPage": 0}) \
        .classes("w-full col-grow slurp-dialog-body slurp-dialog-fill").props('flat dense virtual-scroll hide-bottom table-style="max-height: calc(85dvh - 330px)"')
      theme.sortable(self.table) # (a click on a header sorts; the order slurp gives first)
      theme.row_height(self.table, 40)
      self.status = ui.label("").classes("text-grey-7").props('data-testid="file-pick-status"')
      self.preview = ui.column().classes("w-full gap-0 q-pa-xs rounded-borders slurp-dialog-note").style("border: 1px solid var(--s-line); height: 9.5em; overflow: hidden")
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
        ui.space() # (Cancel at the left, the actions at the right)
        self.ok = ui.button("Choose", on_click=self.choose).props("no-caps")
    self.table.add_slot("body-cell", CELL)
    self.table.on("rowClick", lambda e: self.clicked(e.args[1]["key"]) if len(e.args) > 1 and e.args[1] else None, [[], ["key"], None])
    self.scheduler = PageScheduler(panel.view.client, self.dialog)
    self.show_preview()

  def connection(self):
    from .files import connection
    return connection(self.panel)

  async def answer(self):
    from .job_actions import answer_of
    self.go(self.path)
    return await answer_of(self.dialog)

  def go(self, path, select=""):
    """List a directory (in the background); a file: its directory, the file under the cursor; select: the entry to
    put the cursor on"""
    self.status.text = f"listing {path} …"
    self.status.classes(replace="text-grey-7")
    def work():
      try:
        kind = remote.fs_kind(path)
        if kind == "file":
          where = os.path.dirname(path) or "/"
          return where, lister.listing(where, files.DIR_LIMIT)[1], os.path.basename(path)
        if not kind:
          raise OSError(f"{path}: no such directory")
        return path, lister.listing(path, files.DIR_LIMIT)[1], select
      except OSError as e:
        return None, None, str(e)
    def listed(result):
      if result is None or self.dialog.is_deleted:
        return
      where, entries, select = result
      if where is None: # (it stays where it was)
        self.status.text = select
        self.status.classes(replace="text-red-8")
        return
      self.path, self.entries = where, entries
      self.path_field.value = self.path
      chosen = os.path.basename(self.chosen) if os.path.dirname(self.chosen) == self.path else ""
      self.selected = select or chosen
      self.populate()
    remote.in_background(self.scheduler, work, listed, group="fp-list", name=f"listing {path}", connection=self.connection())

  def populate(self):
    import humanize
    text = (self.filter.value or "").strip()
    shown = files.pick_shown(self.entries, text)
    rows = [{"key": "..", "name": "..", "name_c": "text-weight-bold", "size": "", "mtime": "", "_first": True}] if self.path != "/" else []
    for e in shown:
      rows.append({"key": e["name"], "name": e["name"] + ("/" if e["dir"] else ""), "_group": 0 if e["dir"] else 1, # (sorted: folders first)
                   "name_c": STYLES["bold blue"] if e["dir"] else "" if lister.can_read(e) else STYLES["dim"],
                   "size": "" if e["dir"] else humanize.naturalsize(e["size"] or 0), "mtime": files.pick_mtime(e)})
    if self.selected not in [e["name"] for e in shown if not e["dir"]]:
      self.selected = ""
    self.mark_chosen()
    self.table.rows = rows
    self.status.text = files.pick_status(self.path, shown, self.entries, text, hint=HINT)
    self.status.classes(replace="text-grey-7")
    self.show_preview()

  def current(self):
    """The file under the cursor (None: none)"""
    return next((e for e in self.entries if e["name"] == self.selected and not e["dir"]), None) if self.selected else None

  def clicked(self, name):
    if name == "..":
      self.up()
      return
    entry = next((e for e in self.entries if e["name"] == name), None)
    if entry is None:
      return
    if entry["dir"]: # (the filter stays: the same kind of files there)
      self.go(os.path.join(self.path, name))
    else:
      self.selected = name
      self.mark_chosen()
      self.show_preview()

  def mark_chosen(self):
    """The row chosen marked: the columns carry its key (a click sends the few columns, not every row again)"""
    if any(c.get("sel") != self.selected for c in self.table.columns):
      self.table.columns = [dict(c, sel=self.selected) for c in self.table.columns]

  def show_preview(self):
    """The end of the file under the cursor (in the background), and what describe says of it"""
    entry = self.current()
    self.ok.enabled = entry is not None
    if entry is None:
      self.previewed = None
      self.show([])
      return
    path = os.path.join(self.path, entry["name"])
    if path == self.previewed:
      return
    self.previewed = path
    self.show([("reading its end …", "dim")])
    describe, size = self.describe, entry["size"] or 0
    def work():
      try:
        tail = remote.fs_read(path, max(0, size - files.PREVIEW_BYTES), files.PREVIEW_BYTES).decode("utf-8", errors="replace")
      except OSError as e:
        return None, [(f"cannot read it: {e}", "yellow")]
      return tail, describe_text(describe(path, tail) if describe else None)
    def got(result):
      if result is None or self.previewed != path or self.dialog.is_deleted:
        return
      tail, said = result
      if tail is None:
        self.show(said)
        return
      self.show(said, files.preview_lines(tail))
    remote.in_background(self.scheduler, work, got, group="fp-preview", name=f"reading {path}", connection=self.connection())

  def show(self, said, lines=None):
    from nicegui import ui
    self.preview.clear()
    with self.preview:
      if said:
        with ui.row().classes("gap-0"):
          for t, s in said:
            ui.label(t).classes(STYLES.get(s, "")).style("white-space: pre")
      if lines is not None:
        ui.label("\n".join(lines) or "(empty)").classes("text-grey-7").style("white-space: pre; font-family: monospace")

  def path_submitted(self):
    text = (self.path_field.value or "").strip()
    if text:
      cluster = self.panel.view.core.cluster(self.panel.uid)
      home = files.home_of(cluster) if cluster is not None else ""
      self.go(files.expand_path(text, home or "/"))

  def up(self):
    if self.path != "/":
      self.go(os.path.dirname(self.path.rstrip("/")) or "/")

  def reload(self):
    """The directory shown, listed again (new files, ones gone); the cursor stays on its file if it is still there"""
    self.previewed = None # (the file under the cursor: read again too, it may have grown)
    self.go(self.path, select=self.selected)

  def choose(self):
    entry = self.current()
    if entry is not None:
      self.dialog.submit(os.path.join(self.path, entry["name"]))


async def pick_file(panel, title, start, describe=None, chosen="", parent=None):
  """Choose a file of the panel's tab in a dialog (made in parent: it goes with it) -> its path, None: cancelled (or
  the tab cannot be reached, said so). describe(path, tail) -> what to add about the file under the cursor (a text, or
  [(text, style)]), in a worker."""
  from contextlib import nullcontext
  from .files import reachable
  if not reachable(panel):
    return None
  with parent if parent is not None else nullcontext():
    picker = FilePicker(panel, title, start, describe, chosen)
  return await picker.answer()
