"""The row chosen of a table in a browser (the terminal's cursor), for the lists whose bar acts on one row: the list of
transfers and the endpoints (one way for both). A click anywhere on a row chooses it; it is highlighted and marked with
a radio mark (not a checkbox: the job list's checkboxes mark several). One is always chosen while there are rows: the
first at the start; kept by its id while the rows are sorted or change; gone: the row in its place."""

# (Quasar's cell of a row's selection, drawn as a radio mark: the keyboard chooses with it too)
MARK = ('<q-radio dense size="xs" :model-value="props.selected" :val="true" @update:model-value="props.selected = true" '
        ':aria-label="\'select \' + (props.row.title || props.row.id)"/>')


class ChosenRow:
  """The row chosen of a ui.table whose rows have "id" (its row_key). id: the one chosen (None: no rows); the list sets
  it to choose one itself (then follow). changed(): the user chose another (a click on a row, its mark): the list draws
  what follows it (its note, its bar)"""

  def __init__(self, table, changed=None):
    self.table, self.changed = table, changed
    self.id = None  # the id of the row chosen
    self.index = 0  # …and where it was (it is gone: the row there)
    table.selection = "single"
    table.add_slot("body-selection", MARK)
    table.on_select(lambda e: self.choose(next((r["id"] for r in table.selected), None)))
    table.on("rowClick", lambda e: self.choose((e.args[1] or {}).get("id") if len(e.args) > 1 else None))

  def follow(self, rows):
    """The rows as the table shows them now (after table.rows is set): the one chosen stays by its id, the first at the
    start, the row in its place when it is gone; marked in the table (sent only when it changed) -> its id"""
    ids = [r["id"] for r in rows]
    if self.id not in ids:
      self.id = ids[min(self.index, len(ids) - 1)] if ids else None
    self.index = ids.index(self.id) if self.id in ids else 0
    selected = [r for r in rows if r["id"] == self.id]
    if self.table.selected != selected:
      self.table.selected = selected
    return self.id

  def row(self):
    """The row chosen, as the table has it (None: no rows)"""
    return next((r for r in self.table.rows if r["id"] == self.id), None)

  def choose(self, rid):
    """The user chose a row (None: its mark unticked: it stays, one is always chosen)"""
    if rid is not None:
      self.id = rid
    self.follow(self.table.rows)
    if self.changed is not None:
      self.changed()
