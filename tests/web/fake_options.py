"""The fake core's part for Options (nicekit.FakeCore): the app's own commands (ui/webcore_options.py's OptionCommands,
as they are) over the stand-in app (fake_transfers.TransferApp, an OptionApp too): the config is the test's (its XDG
directories), read and written for real; what the app does after a view saved (the real app's options_changed: the
terminal told when a browser did it, the topic "options" to every page) is the app's own code.

A test's knobs (core.xfer is the stand-in app): core.xfer.rechecked (how often the terminal's windows checked again),
core.xfer.notes (what the terminal was told), core.xfer.published (what the app published: ("options", data)),
core.xfer.view_kind ("terminal" or "web": the kind of view that is active), core.xfer.theme, core.xfer.available_themes."""
from slurp.ui.app import Slurp
from slurp.ui.webcore_options import OptionCommands


class OptionApp:
  """The app, as the options' commands ask it (a base of fake_transfers.TransferApp: its notify and webui are that
  one's)"""
  options_changed = Slurp.options_changed # (the real app's: who is told what)

  def setup_options(self):
    self.rechecked = 0
    self.view_kind = "terminal"
    self.theme = "textual-dark"
    self.available_themes = {"textual-dark": None, "textual-light": None, "nord": None}

  def recheck_screens(self):
    self.rechecked += 1

  def follow_options(self, said):
    pass


class FakeOptionCommands(OptionCommands):
  """The app's OptionCommands over the stand-in app (self.call runs at once: fake_transfers.FakeTransferCommands)"""
