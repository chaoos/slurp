"""A grid of label and value rows drawn again only where a row changed (the job's and the array's information): a
row is two elements of the grid, its label and its value; a row that changed is made again in its place, the others
stay (no clear() of the whole grid each time, e.g. each second while an array's tasks are asked)."""


class RowGrid:
  """The rows of a ui.grid of two columns: show(rows) with draw(label, value), which makes the row's two elements in
  the grid (in that order) where it is called"""

  def __init__(self, grid):
    self.grid = grid
    self.rows = None  # what is shown: [(label, value)]
    self.made = []    # per row: its elements

  def show(self, rows, draw):
    rows = list(rows)
    if self.rows is not None and len(rows) == len(self.rows) and not self.grid.is_deleted:
      for i, (old, new) in enumerate(zip(self.rows, rows)):
        if old != new:
          self.redraw(i, new, draw)
      self.rows = rows
      return
    self.grid.clear()
    self.made = []
    for label, value in rows:
      self.made.append(self.draw_one(label, value, draw))
    self.rows = rows

  def draw_one(self, label, value, draw):
    before = list(self.grid.default_slot.children)
    with self.grid:
      draw(label, value)
    return [e for e in self.grid.default_slot.children if e not in before]

  def redraw(self, i, row, draw):
    """Row i made again in its place"""
    for element in self.made[i]:
      element.delete()
    at = sum(len(m) for m in self.made[:i])
    made = self.draw_one(*row, draw)
    for k, element in enumerate(made):
      element.move(self.grid, target_index=at + k)
    self.made[i] = made
