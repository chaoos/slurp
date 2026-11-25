"""The Checks of a job (the TUI's #checks-bar and FindingsView, ui/screens/job.py and ui/screens/checks.py): Check,
Placement, Fixed copy…, What changed, the summary line and one entry per finding; and, the owner's addition, the
checked script read only with line numbers, each finding's line marked and reachable."""


class ChecksSection:
  """(built in its place of the job view; update() after the job or its details changed; tick() each second)"""

  def __init__(self, view):
    self.view = view

  def update(self):
    pass

  def tick(self):
    pass
