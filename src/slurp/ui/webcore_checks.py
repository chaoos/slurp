"""The app's side of the web UI, for the Checks of a job: running them, Placement, Fixed copy, What changed: commands of WebCore (ui/webui.py), each an async method that runs
its work on Textual's loop through self.call(...) where it changes the app's shared state."""


class CheckCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""
