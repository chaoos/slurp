"""An array in a browser (a subtab of the tab's panel): the TUI's array window, its tasks by state, cancelling all of it
or its pending tasks, a task opened."""


class ArrayView:
  def __init__(self, panel, array_id, box):
    from nicegui import ui
    self.panel, self.array_id = panel, array_id
    with box:
      self.box = ui.column().classes("w-full gap-2")
    with self.box:
      ui.label(f"array {array_id}")
