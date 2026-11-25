"""The app's side of the web UI, for a browser's own shells: the tab's shell, a job's node shells: commands of WebCore (ui/webui.py), each an async method that runs
its work on Textual's loop through self.call(...) where it changes the app's shared state."""


class ShellCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""
