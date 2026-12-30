"""An ELF core dump in a browser (a subtab of the tab's panel): the TUI's core view (ui/screens/core.py;
slurp/coreview.py decides what it reads and says): what the core is from (gdb --batch's info proc, in a worker with
the tab's connection), its size and date, and Open with GDB: the command, editable, then GDB in a shell of this
browser's (a subtab of its own, where the TUI runs it in its terminal pane)."""

from . import pull, theme
from .. import coreview
from ..cluster import remote
from .files import connection, reachable
from .job_actions import answer_of, asking, tell
from .help import help_button, help_corner


async def gdb_dialog(default_args):
  """The GDB command (the TUI's GdbCommandScreen), editable -> its argv, or None"""
  import shlex
  from nicegui import ui
  def run():
    args, why = coreview.gdb_command(command.value)
    if why:
      tell(*why)
      return
    dialog.submit(args)
  with asking() as dialog, ui.card().classes("w-full max-w-4xl"):
    help_corner("GdbCommandScreen")
    ui.label(coreview.GDB_TITLE).classes("text-weight-bold")
    command = ui.input(coreview.GDB_LABEL, value=shlex.join(default_args)).props(theme.AUTOFOCUS).classes("w-full")
    command.on("keydown.enter", run)
    ui.label(coreview.GDB_HELP).classes("text-grey-7")
    with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
      ui.button("Cancel", on_click=lambda: dialog.submit(None)).props("flat no-caps")
      ui.space() # (Cancel at the left, the actions at the right)
      ui.button("Run in a shell", on_click=run).props("no-caps")
  return await answer_of(dialog)


class CoreView:
  """An ELF core dump in one browser"""

  def __init__(self, panel, box, path, crumbs=(), bases=(), env=None, **how):
    from nicegui import ui
    from .workers import PageScheduler
    self.panel, self.path = panel, path
    self.bases, self.env = list(bases), env
    self.process_info = {}
    self.metadata_error = coreview.READING
    self.stat = None        # (size, mtime) or the error, read in the background
    self.exe_exists = False
    with box:
      self.box = ui.column().classes("w-full gap-2")
    self.scheduler = PageScheduler(panel.view.client, self.box)
    with self.box:
      self.info = ui.grid(columns="auto 1fr").classes("gap-x-6 gap-y-0 items-baseline")
      ui.button("Open with GDB", on_click=self.open_gdb).props("no-caps dense")
      help_button("CoreScreen")
      pull.without_button(self.inspect, lambda: self.scheduler.running("core-metadata"))
    self.show_info()
    self.inspect()

  def show_info(self):
    from nicegui import ui
    self.info.clear()
    with self.info:
      for label, value in coreview.info_rows(self.path, self.stat, self.process_info, self.metadata_error):
        ui.label(label).classes("text-weight-bold")
        ui.label(str(value)).style("white-space: pre-wrap; word-break: break-all")

  def inspect(self):
    """What the core is from, its size and date (gdb --batch, with the tab's connection)"""
    if not reachable(self.panel):
      return
    path = self.path
    def loaded(result):
      if result is None: # (it failed: said so)
        return
      self.process_info, self.metadata_error, self.stat, self.exe_exists = result
      self.show_info()
    remote.in_background(self.scheduler, lambda: coreview.inspect(path), loaded, group="core-metadata",
                         name="inspect_metadata", connection=connection(self.panel))

  async def open_gdb(self):
    """Open with GDB: the command (editable), then GDB in a shell of this browser's"""
    from .shells import open_in
    args = await gdb_dialog(coreview.gdb_args(self.path, self.process_info, self.exe_exists))
    if args is not None and not self.box.is_deleted:
      await open_in(self.panel, args, coreview.gdb_title(self.path))
