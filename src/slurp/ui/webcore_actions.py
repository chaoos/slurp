"""The app's side of the web UI, for a job's actions: Restart, Run array, Notes, Categorize (also from the job list): commands of WebCore (ui/webui.py), each an async method that runs
its work on Textual's loop through self.call(...) where it changes the app's shared state."""


class ActionCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""
