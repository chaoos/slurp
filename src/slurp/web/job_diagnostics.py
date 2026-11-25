"""The Diagnostics of a job (the TUI's #memory-controls and #memory-watch): Query runtime diagnostics…, the CPU and
GPU memory texts, the shared memory watch (its repeat, its status line) and its CPU and GPU plots, also after the job
ended."""


class DiagnosticsSection:
  """(built in its place of the job view; update() after the job or its details changed; tick() each second)"""

  def __init__(self, view):
    self.view = view

  def update(self):
    pass

  def tick(self):
    pass
