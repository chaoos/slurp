"""Core dumps: what they are from, and GDB"""

import os
import shlex

from rich.table import Table
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static


from ... import coreview
from ...coreview import inspect_core_file # noqa: F401 (also the TUI's name)
from ...cluster.remote import cluster_work
from ...cluster.paths import is_core_dump
from ..widgets import crumb_title
from .base import SplitScreen
from .files import register_file_view

class GdbCommandScreen(ModalScreen[list[str] | None]):
  """Edit the command that will be run interactively in the terminal pane."""
  DEFAULT_CSS = """
  GdbCommandScreen { align: center middle; }
  #gdb-dialog { width: 100; max-width: 95%; height: auto; border: thick $accent; background: $surface; padding: 1 2; }
  #gdb-title { text-style: bold; margin-bottom: 1; }
  #gdb-command { width: 1fr; }
  #gdb-help { height: auto; margin-top: 1; color: $text-muted; }
  #gdb-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #gdb-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, default_args):
    super().__init__()
    self.default_command = shlex.join(default_args)

  def compose(self) -> ComposeResult:
    with Vertical(id="gdb-dialog"):
      yield Static(coreview.GDB_TITLE, id="gdb-title")
      yield Label(coreview.GDB_LABEL, id="gdb-command-label")
      yield Input(self.default_command, id="gdb-command")
      yield Static(coreview.GDB_HELP, id="gdb-help")
      with Horizontal(id="gdb-buttons"):
        yield Button("Cancel", id="gdb-cancel", compact=True)
        yield Button("Run in terminal", id="gdb-run", variant="primary", compact=True)

  def on_mount(self):
    command = self.query_one("#gdb-command", Input)
    command.focus()
    command.cursor_position = len(command.value)

  @on(Button.Pressed, "#gdb-cancel")
  def cancel_pressed(self, event):
    event.stop()
    self.dismiss(None)

  @on(Button.Pressed, "#gdb-run")
  @on(Input.Submitted, "#gdb-command")
  def run_pressed(self, event):
    event.stop()
    args, why = coreview.gdb_command(self.query_one("#gdb-command", Input).value)
    if why:
      self.notify(why[0], severity=why[1])
      return
    self.dismiss(args)

  def action_cancel(self):
    self.dismiss(None)


class CoreScreen(SplitScreen):
  """Overview for an ELF core dump, with an editable GDB command launcher."""
  icon_name = "core" # (of its subtab)
  SHOW_BACK = True
  BINDINGS = [Binding("escape", "back", "Back")]

  def __init__(self, crumbs, path, bases=(), env=None):
    super().__init__()
    self.path = path
    self.crumbs = [*crumbs, os.path.basename(path)]
    self.bases, self.env = list(bases), env
    self.process_info = {}
    self.metadata_error = coreview.READING
    self.stat = None        # (size, mtime) or the error, read in the background
    self.exe_exists = False

  def compose_left(self) -> ComposeResult:
    with VerticalScroll(id="core-overview"):
      yield Static(id="core-info")
      yield Button("Open with GDB", id="open-gdb", variant="primary", compact=True)

  def on_mount(self):
    self.sub_title = crumb_title(self.crumbs)
    self.show_info()
    self.inspect_metadata()

  def show_info(self):
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold")
    grid.add_column()
    for label, value in coreview.info_rows(self.path, self.stat, self.process_info, self.metadata_error):
      grid.add_row(label, value)
    self.query_one("#core-info", Static).update(grid)

  @cluster_work("core-metadata")
  def inspect_metadata(self):
    self.app.call_from_thread(self.metadata_loaded, *coreview.inspect(self.path))

  def metadata_loaded(self, info, error, stat, exe_exists):
    if not self.is_mounted:
      return
    self.process_info, self.metadata_error, self.stat, self.exe_exists = info, error, stat, exe_exists
    self.show_info()

  def gdb_args(self):
    return coreview.gdb_args(self.path, self.process_info, self.exe_exists)

  @on(Button.Pressed, "#open-gdb")
  def open_gdb(self, event):
    event.stop()
    title = coreview.gdb_title(self.path)
    self.app.push_screen(GdbCommandScreen(self.gdb_args()),
                         lambda args: self.app.open_shell(args, title, focus=True) if args is not None else None)

  def action_back(self):
    self.pop_back()


def open_core_view(app, crumbs, path, bases=(), env=None):
  """(runs in a worker)"""
  return lambda: app.open_window(CoreScreen(crumbs, path, bases=bases, env=env))
register_file_view("ELF core dump", is_core_dump, open_core_view)
