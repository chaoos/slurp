"""The Progress of a job (the TUI's #job-progress): the bar, the progress line with its estimates, its age, Progress
file… (a path in M1) and Use stdout."""


class ProgressSection:
  """(built in its place of the job view; update() after the job or its details changed; tick() each second)"""

  def __init__(self, view):
    self.view = view

  def update(self):
    pass

  def tick(self):
    pass
