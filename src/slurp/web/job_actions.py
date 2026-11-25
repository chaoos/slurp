"""The action bar of a job (the TUI's #job-actions, ui/screens/job.py): Cancel job, Restart job, Run array, Array,
Shell…, Notes…, and Categorize… (the TUI has only the key c: the web needs a control), each shown or enabled by the
job's state as the TUI's show_job decides. Their dialogs are NiceGUI dialogs."""


class ActionsBar:
  """(built in its place of the job view; update() after the job or its details changed; tick() each second)"""

  def __init__(self, view):
    self.view = view

  def update(self):
    pass

  def tick(self):
    pass
