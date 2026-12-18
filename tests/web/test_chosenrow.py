"""The row chosen of a table in the web UI (web/chosenrow.py: the list of transfers, the endpoints): marked with a
radio mark (not a checkbox), chosen by a click on the row or on its mark, kept by its id while the rows change, the
row in its place when it goes."""
import pytest

from nicekit import emit

pytest.importorskip("nicegui")


def test_the_row_chosen(check, core):
  from nicegui import ui
  from test_pages import simulate
  from slurp.web.chosenrow import ChosenRow
  async def scenario(user, server):
    await user.open("/")
    rows = [{"id": name, "title": name.upper()} for name in ("a", "b", "c", "d")]
    said = []
    with user.client.content:
      table = ui.table(columns=[{"name": "title", "label": "Name", "field": "title"}], rows=[], row_key="id")
    row = ChosenRow(table, lambda: said.append(row.id))
    check("its mark: Quasar's selection of one row, drawn as a radio mark (no checkbox)", table.selection == "single"
          and "<q-radio" in table.slots["body-selection"].template and "checkbox" not in table.slots["body-selection"].template,
          table.slots.get("body-selection"))
    check("no rows: none chosen", row.follow([]) is None and table.selected == [] and row.row() is None)
    table.rows = rows
    check("at the start: the first row", row.follow(rows) == "a" and table.selected == [rows[0]] and row.row() == rows[0], table.selected)
    emit(table, "rowClick", [{}, rows[2], 2])
    check("a click anywhere on a row chooses it; the list is told", row.id == "c" and table.selected == [rows[2]] and said == ["c"], (row.id, said))
    table.selected = [rows[1]]
    emit(table, "selection", {"added": True, "rows": [rows[1]], "keys": ["b"]})
    check("…its mark too", row.id == "b" and table.selected == [rows[1]] and said == ["c", "b"], (row.id, said))
    emit(table, "selection", {"added": False, "rows": [rows[1]], "keys": ["b"]})
    check("…unticked: it stays (one is always chosen)", row.id == "b" and table.selected == [rows[1]], table.selected)
    table.rows = rows = [rows[3], rows[2], {"id": "b", "title": "renamed"}, rows[0]]
    sent = table.selected
    check("sorted, renamed: the row chosen stays by its id, its mark follows the row's new content",
          row.follow(rows) == "b" and table.selected == [rows[2]] and row.index == 2, table.selected)
    sent = table.selected
    row.follow(rows)
    check("nothing changed: its mark is not sent again", table.selected is sent)
    table.rows = rows = [rows[0], rows[1], rows[3]]
    check("the row chosen is gone: the row in its place", row.follow(rows) == "a" and table.selected == [rows[2]], row.id)
    table.rows = rows = rows[:2]
    check("…it was the last: the last", row.follow(rows) == "c", row.id)
    row.id = "d" # (the list chooses one itself: a transfer just added)
    check("the list sets it: chosen", row.follow(rows) == "d" and table.selected == [rows[0]] and said == ["c", "b", "b"], (row.id, said))
  simulate(core, scenario)
