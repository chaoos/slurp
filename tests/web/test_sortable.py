"""Every table of the web UI sorts by a click on a header (theme.sortable: the order slurp gives first, then up, down,
back; theme.SORT_JS compares what the cells say); those that sort as the terminal does (the job list, a directory, an
array's tasks, the transfers) keep their own sort."""
import re
from pathlib import Path

from slurp.web import theme

WEB = Path(theme.__file__).parent
OWN_SORT = {"joblist.py", "dirview.py", "arrayview.py", "transferlist.py"} # (their header click: the terminal's sort)
NO_HEADER = {"sshbrowse.py"} # (one column, no header: folders first, as it lists them)


def test_sortable_marks_the_columns_with_a_label(check):
  class Table:
    def __init__(self):
      self.columns = [{"name": "mark", "label": "✓"}, {"name": "", "label": ""}, {"name": "name", "label": "Name"},
                      {"name": "size", "label": "Size"}]
      self.given = ""
    def props(self, text):
      self.given += text
      return self
  t = theme.sortable(Table(), skip=("mark",))
  check("the columns with a label sort, but those skipped and those without one",
        [c.get("sortable", False) for c in t.columns] == [False, False, True, True], t.columns)
  check("…by the page's comparison (SORT_JS)", ":sort-method=" in t.given and "window.slurpSort" in t.given, t.given)
  check("the comparison is in every page's head", "window.slurpSort" in theme.head())


def test_every_table_sorts(check):
  for path in sorted(WEB.glob("*.py")):
    text = path.read_text()
    tables = len(re.findall(r"ui\.table\(", text))
    if not tables or path.name in OWN_SORT | NO_HEADER:
      continue
    check(f"{path.name}: its tables sort by a click on a header", len(re.findall(r"theme\.sortable\(", text)) >= tables)
  for name in OWN_SORT:
    check(f"{name}: its own sort (the terminal's)", '"sort"' in (WEB / name).read_text())
