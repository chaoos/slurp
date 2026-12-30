"""The tables on a phone, as far as they can be seen without a browser: the classes of their columns (web/narrow.py
row_classes), what a table with virtual scroll takes for the height of a row (row_height), that every such table has one,
the job list's folded controls, and what each view gives its table. How they look, and what a finger does with them:
tests/e2e/test_web_tables.py."""
import os
import re

import pytest

pytest.importorskip("nicegui")

from slurp.web import narrow, theme  # noqa: E402
from slurp.web.narrow import NARROW, row_classes, row_height  # noqa: E402

COLUMNS = [{"name": n, "label": l, "field": n, "align": "left"} for n, l in (("id", "Job ID"), ("name", "Name"), ("state", "State"), ("nodes", "Nodes ▲"), ("cmd", "Command"), ("time", "It's \\time"))]


def classes(columns, name):
  return next(c for c in columns if c["name"] == name)["classes"].split()


def test_the_classes_of_the_columns(check):
  new = row_classes(COLUMNS, "name", "state", more=("nodes", "cmd"), shown="id", last=("cmd",), soft=("id",), labels=("time",))
  check("a column keeps all it had (a wide page shows the table as it was)", [{k: v for k, v in c.items() if k in COLUMNS[0]} for c in new] == COLUMNS, new)
  check("…it was not changed itself", "classes" not in COLUMNS[0])
  check("title, state, what gives way", (classes(new, "name"), classes(new, "state"), classes(new, "id")) == (["slurp-row-title"], ["slurp-row-state"], ["slurp-row-soft"]))
  check("what a phone has no room for is left out", classes(new, "nodes") == ["slurp-row-more"] and classes(new, "cmd") == ["slurp-row-more", "slurp-row-last"], new)
  check("…its header stays: a tap on it sorts by it", all(not c["headerClasses"] for c in new), new)
  label = next(c for c in new if c["name"] == "time")
  check("a value with its column's name before it: a string of CSS (no quote in it, no backslash)", label["classes"] == "slurp-row-label" and label["style"] == "--label: 'Its time'", label)
  by_nodes = row_classes(COLUMNS, "name", "state", more=("nodes", "cmd"), shown="nodes", last=("cmd",))
  nodes = next(c for c in by_nodes if c["name"] == "nodes")
  check("sorted by it: shown, with its name (not the arrow of the sort)", nodes["classes"] == "slurp-row-label" and nodes["style"] == "--label: 'Nodes'", nodes)
  by_cmd = row_classes(COLUMNS, "name", "state", more=("nodes", "cmd"), shown="cmd", last=("cmd",))
  check("…one with a line of its own: the line is there also while it is empty, no name before it", classes(by_cmd, "cmd") == ["slurp-row-kept", "slurp-row-last"]
        and "style" not in by_cmd[4] and classes(by_cmd, "nodes") == ["slurp-row-more"], by_cmd)
  in_browser = row_classes(COLUMNS, "name", more=("nodes",), mark="id", wrap=("name",), lines=("time",), act="state")
  check("sorted in the browser (nobody tells by what): the header of what is left out is left out too", next(c for c in in_browser if c["name"] == "nodes")["headerClasses"] == "slurp-row-more")
  check("a mark, a title that wraps, a line, a button", [classes(in_browser, n) for n in ("id", "name", "time", "state")] == [["slurp-row-mark"], ["slurp-row-title", "slurp-row-wrap"],
        ["slurp-row-line"], ["slurp-row-act"]] and in_browser[0]["headerClasses"] == "slurp-row-mark", in_browser)
  check("set again for a table that has them: as if from the start", row_classes(in_browser, "name", "state", more=("nodes", "cmd"), shown="nodes", last=("cmd",))[3] == by_nodes[3])
  known = set(re.findall(r"slurp-row-[a-z]+", narrow.TABLES))
  used = set(re.findall(r"slurp-row-[a-z]+", " ".join(c["classes"] + " " + c["headerClasses"] for t in (new, by_nodes, by_cmd, in_browser) for c in t)))
  check("the stylesheet has a rule for each class", used <= known and theme.row_classes is row_classes, used - known)


def test_the_height_of_a_row(check, core):
  from nicegui import ui
  from categorykit import opened
  from test_pages import simulate
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      table = row_height(ui.table(columns=COLUMNS, rows=[]).props("dense virtual-scroll"), 62)
    asks = f"window.matchMedia('{NARROW}').matches ? "
    check("what a row not drawn yet is taken for: a phone's, and Quasar's own when wide", table.props[":virtual-scroll-item-size"] == asks + "62 : 28", table.props)
    check("…a phone draws two screens ahead (a finger's fling), a wide page one", all(table.props[f":virtual-scroll-slice-ratio-{side}"] == asks + "2 : 1" for side in ("before", "after")))
  simulate(core, scenario)


def test_every_long_table_says_how_high_its_rows_are(check):
  """(one that does not: the place jumps while a finger scrolls, as its rows are twice as high as Quasar takes them for)"""
  folder = os.path.dirname(narrow.__file__)
  for name in sorted(n for n in os.listdir(folder) if n.endswith(".py")):
    text = open(os.path.join(folder, name), encoding="utf-8").read()
    long = len(re.findall(r"[ '\"]virtual-scroll hide-bottom", text))
    if long:
      check(f"{name}: each table with virtual scroll", text.count("theme.row_height(") == long, (long, text.count("theme.row_height(")))
    rows, lined = text.count("slurp-rows"), text.count("theme.row_classes(")
    if name not in ("narrow.py", "theme.py") and (rows or lined):
      check(f"{name}: rows of two lines, and their columns' classes", rows == 1 and lined == 1, (rows, lined))


def test_the_job_list(check, core):
  from nicegui import ui
  from test_joblist import lab_tab, simulate, the_table, until
  cluster = lab_tab()
  core.rows[1] = dict(core.rows[1], in_tui=True)
  core.clusters[11] = cluster
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("4 queued")
    table = the_table(user)
    shown = lambda name: "slurp-row-more" not in classes(table.columns, name)
    check("a job: its nodes, start, end and command are left out", [n for n in ("jobid", "nodes", "time", "start", "end", "checks", "err", "cmd") if not shown(n)] == ["nodes", "start", "end", "cmd"],
          table.columns)
    names = {c["name"] for c in table.columns}
    given = {"name": "slurp-row-title", "state": "slurp-row-state", "time": "slurp-row-tail"}
    check("…its title, its state, a time whose limit gives way", given.keys() <= names and all(c in classes(table.columns, n) for n, c in given.items()), table.columns)
    from nicekit import emit
    emit(table, "sort", "nodes")
    check("sorted by Nodes: they show", shown("nodes") and not shown("start"))
    high = table.props[":virtual-scroll-item-size"]
    emit(table, "sort", "cmd")
    check("sorted by Command: it shows, on a line more", shown("cmd") and not shown("nodes") and table.props[":virtual-scroll-item-size"] != high, table.props)
    fold = next(e for e in user.find(ui.button).elements if e.props.get("data-testid") == "jobs-fold")
    controls = fold.parent_slot.parent
    coloured = lambda: fold.props.get("color") == "primary"
    check("what says which jobs are listed is behind a button, a phone's only, with a name for a screen reader", "slurp-narrow" in fold.classes
          and fold.props.get("aria-label") == "which jobs are listed" and str(fold.props.get("aria-expanded")).lower() == "false" and "slurp-open" not in controls.classes, fold.props)
    emit(fold, "click", {})
    check("a tap unfolds it, another folds it", "slurp-open" in controls.classes and fold.props.get("aria-expanded") == "true")
    emit(fold, "click", {})
    check("…", "slurp-open" not in controls.classes and fold.props.get("aria-expanded") == "false")
    check("it is not coloured: the jobs are the usual ones", not coloured(), fold.props)
    for what, change, back in (("the jobs of all accounts", {"scope": "all"}, {"scope": "me"}), ("another time", {"since_value": "1w"}, {"since_value": "1d"})):
      for name, value in change.items():
        setattr(cluster, name, value)
      server.push(11, "jobs")
      check(f"{what}: coloured (folded, nothing else says it)", await until(coloured), fold.props)
      for name, value in back.items():
        setattr(cluster, name, value)
      server.push(11, "jobs")
      check("…as usual again: not", await until(lambda: not coloured()), fold.props)
    group = next(e for e in user.find(ui.switch).elements if e.text == "group arrays")
    group.value = False
    check("arrays not grouped: coloured", await until(coloured), fold.props)
    group.value = True
    check("…", await until(lambda: not coloured()), fold.props)
  simulate(core, scenario)


def test_old_files_in_scratch(check, core):
  from categorykit import until, with_categories
  from test_pages import simulate
  from test_scratch_page import click_row, marked, open_scratch, push, result, snap
  with_categories(core)
  core.scratch_snap[11] = snap(state="searching", running=True)
  async def scenario(user, server):
    window, _view = await open_scratch(user, server, core)
    out = lambda: [c["name"] for c in window.table.columns if "slurp-row-more" in c["classes"]]
    push(core, 11, res=result(), seq=2)
    await until(core, lambda: window.table.rows, 2)
    click_row(window, "old1.dat")
    check("a file: the time searched by, not the other one", out() == ["mtime"], window.table.columns)
    check("…its columns still sort, but for the mark, and have the marks", [c["name"] for c in window.table.columns if not c.get("sortable")] == ["mark"] and marked(window) == ["old1.dat"])
    push(core, 11, res=result(by="mtime"), by="mtime", seq=3)
    await until(core, lambda: out() == ["atime"], 2)
    check("searched by the last modification: that one", out() == ["atime"], window.table.columns)
  simulate(core, scenario)
