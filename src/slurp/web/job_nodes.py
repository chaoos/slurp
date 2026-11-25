"""Run on the nodes of a running job (the TUI's #nodes): the command, the node, Run, the presets; the output read only."""


class NodesSection:
  """(built in its place of the job view; update() after the job or its details changed; tick() each second)"""

  def __init__(self, view):
    self.view = view

  def update(self):
    pass

  def tick(self):
    pass
