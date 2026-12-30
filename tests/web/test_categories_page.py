"""The categories window of a tab in a browser (web/categories.py; NiceGUI's simulated browser): opened from the ☰ menu
(also from Transfers) and from a job's category link, one subtab per path; the tree with its counts, the numbers and
the jobs of the category chosen (asked of Slurm only while shown, the old ones Slurm still knows, the jobs in no
category from the job list, the cluster that cannot be reached), New, Rename, Delete, Hide, Notes…, In the job list,
Categorize… and Take job out with marks and without, Rules…, Reload; a row opens its job or array; another view's
change; the tab closed. Against the app's own read of the tab (category_facts) over the fake core's tabs."""
import asyncio
import logging

import pytest

from categorykit import choose, opened, until, with_categories
from endpointkit import button, dialogs, field, text_of, top
from nicekit import back, disconnect, emit

pytest.importorskip("nicegui")

from slurp import categoryview as CV  # noqa: E402
from slurp.web import categories  # noqa: E402


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]


# ---- helpers (also of test_categories_together.py, test_dialogs_categories.py)
def window_of(panel, path=""):
  """The window of the panel's subtab for that path (None: not open)"""
  name = f"category {path}" if path else "categories"
  return panel.views[name][2] if name in panel.views else None

async def window(core, view, uid=11, path=""):
  """The window opened in the page (as the menu or a category link opens it) -> it, once it has read the tab"""
  with view.area:
    panel = view.show_cluster(uid)
    categories.open_categories(panel, path)
  win = window_of(panel, path)
  await until(core, lambda: win is not None and win.facts is not None, 2)
  return win

def labels(nodes):
  """The tree's labels, nested as [label, [children]]"""
  return [[n["label"], labels(n["children"])] if n["children"] else n["label"] for n in nodes]

def info(win):
  return text_of(win.info)

def keys(win):
  return [r["key"] for r in win.table.rows]

def row(win, key):
  return next((r for r in win.table.rows if r["key"] == key), None)

def cell(win, key, column):
  value = (row(win, key) or {}).get(column)
  return "".join(p["t"] for p in value) if isinstance(value, list) else value

def click_node(win, path):
  """A click on a node of the tree (path "": all of them; CV.NONE: not categorized)"""
  emit(win.tree, "update:selected", categories.node_id(path))

def click_row(win, key):
  emit(win.table, "rowClick", [{}, row(win, key), 0])

def mark(win, *keys_):
  """The user ticks the rows' checkboxes (none: unticks them all)"""
  rows = [r for r in win.table.rows if r["key"] in keys_]
  emit(win.table, "selection", {"added": bool(rows), "rows": rows or list(win.table.rows), "keys": [r["key"] for r in rows or win.table.rows]})

def jobs_asks(core):
  return [c for c in core.calls if c[0] == "category_jobs"]

def stops(core):
  return [c for c in core.calls if c[0] == "category_jobs_stop"]

def changes(core):
  return [c[2] for c in core.calls if c[0] == "change_categories"]

def said(user):
  return list(user.notify.messages)

async def press(core, win, b):
  """A click on a button of the window (its handler runs on: its dialogs are answered by the test meanwhile)"""
  emit(b, "click", {})
  await settle(core)

async def settle(core, t=0.15):
  """The page and the fake app go on a while"""
  for _ in range(int(t / 0.05)):
    core.pump()
    await asyncio.sleep(0.05)


def test_opened_from_the_menu_and_a_category_link(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    choose(user, "categories")
    panel = view.panels[11]
    ok = await until(core, lambda: window_of(panel) is not None and window_of(panel).facts is not None, 2)
    check("the menu's Categories: the window of the tab shown in a subtab of its own, all of them, shown",
          ok and panel.subtabs.value == "categories" and window_of(panel).path == "", list(panel.views))
    tab = panel.views["categories"][0]
    check("…labelled as the terminal's subtab, with its symbol", tab.props.get("label") == "Categories", tab.props)
    with view.area:
      panel.show_subtab("jobs")
      panel.subtabs.set_value("jobs")
    choose(user, "categories")
    ok = await until(core, lambda: panel.subtabs.value == "categories", 2)
    check("again: the same subtab shown again, no second one", ok and [n for n in panel.views if n.startswith("categor")] == ["categories"], list(panel.views))
    with view.area:
      view.show_transfers()
    choose(user, "categories")
    ok = await until(core, lambda: not view.in_transfers and panel.subtabs.value == "categories", 2)
    check("from Transfers: the tab shown before is shown first, then the window", ok and view.shown == 11)
    win = await window(core, view, path="proj X/production")
    check("a category's path (a job's category link): a subtab of its own, at that category, beside the first",
          win is not None and win.path == "proj X/production" and panel.subtabs.value == "category proj X/production"
          and panel.views["category proj X/production"][0].props.get("label") == "category proj X/production"
          and "categories" in panel.views, list(panel.views))
    other = await window(core, view, path="CI")
    check("…another path: another subtab", other is not None and other is not win and len([n for n in panel.views if n.startswith("categor")]) == 3)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_the_job_views_category_link(check, core):
  from test_pages import simulate
  from types import SimpleNamespace
  from slurp.web.jobview import JobView
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      job = SimpleNamespace(panel=panel, jid="9001", cluster=lambda: daint) # (a job view's link, without loading the job on the stand-in connection)
      JobView.link(job, "category:proj X/production")
    ok = await until(core, lambda: window_of(panel, "proj X/production") is not None, 2)
    check("a click on a job's category: the window at its category, in a subtab", ok and panel.subtabs.value == "category proj X/production")
  simulate(core, scenario)


def test_no_categories_read_yet(check, core):
  from test_pages import simulate
  local, daint, jureca = with_categories(core)
  daint.categories = None
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      categories.open_categories(panel)
    ok = await until(core, lambda: CV.not_read(web=True) in said(user), 2)
    check("no categories read yet: said with the web's words, no subtab (as the terminal)", ok and "categories" not in panel.views, said(user))
  simulate(core, scenario)


def test_the_tree_and_the_numbers(check, core):
  from test_pages import simulate
  with_categories(core)
  core.sacct_hold = asyncio.Event()
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view)
    nodes = win.tree.props["nodes"]
    check("the tree: all categories with how many are in one, the categories with their counts (hidden said), not categorized with its count",
          labels(nodes) == [["all categories  4", ["CI", ["proj X  4", ["production  3", "tests  1  hidden"]], "not categorized  2"]]], labels(nodes))
    check("…all of them chosen at first", win.tree.props.get("selected") == categories.node_id(""))
    ok = await until(core, lambda: jobs_asks(core), 2)
    check("Slurm asked for the jobs of the category shown, with the tab's own viewer of this page",
          ok and sorted(jobs_asks(core)[0][2]) == ["8000", "9001", "9002", "9003"] and jobs_asks(core)[0][3] == (user.client.id, "categories"),
          jobs_asks(core))
    ok = await until(core, lambda: "asking Slurm … " in info(win), 2)
    check("…'asking Slurm …' while it answers, counted", ok, info(win))
    check("…the jobs not in the job list say so in their rows meanwhile", cell(win, "8000", "state") == "asking Slurm …", cell(win, "8000", "state"))
    core.sacct_hold.set()
    ok = await until(core, lambda: "asking Slurm" not in info(win) and cell(win, "8000", "name") == "old", 2)
    check("then its jobs: the old 8000 from Slurm, with its row", ok, (info(win), row(win, "8000")))
    check("the numbers as categoryview says them",
          info(win).startswith("all categories\n4 jobs put in it (with the 4 categories in it)\n1 running  ·  2 completed  ·  1 failed") and "Node hours" in info(win), info(win))
    check("the rows in the store's order, as the terminal's", keys(win) == win.store.job_ids(""), keys(win))
    check("…a job's state with its symbol", cell(win, "9002", "state").endswith("RUNNING") and cell(win, "9003", "category") == "proj X/tests",
          (cell(win, "9002", "state"), cell(win, "9003", "category")))
    click_node(win, "proj X/production")
    ok = await until(core, lambda: sorted(keys(win)) == ["8000", "9001", "9002"], 2)
    check("a click on a category: its numbers and jobs (known already: not asked again)", ok and info(win).startswith("proj X/production\n3 jobs put in it\n")
          and len(jobs_asks(core)) == 1, (keys(win), info(win), jobs_asks(core)))
    check("…its notes shown, titled, with their web address as a link", win.notes_box.visible and win.notes_title.text == "notes of production"
          and "[https://wiki.example.org/prod](<https://wiki.example.org/prod>)" in win.notes.content, win.notes.content)
    click_node(win, "proj X/tests")
    await until(core, lambda: win.path == "proj X/tests", 2)
    check("a hidden category: said, no notes", "Hidden in the job list" in info(win) and not win.notes_box.visible, info(win))
    click_node(win, CV.NONE)
    ok = await until(core, lambda: keys(win) == ["9010", "9004"], 2)
    check("not categorized: the jobs of the job list in no category (an array as one row), from the job list: Slurm not asked",
          ok and len(jobs_asks(core)) == 1 and info(win).startswith("not categorized\n2 jobs of the job list in no category"), (keys(win), info(win)))
    check("…the array's row: with its tasks, its state mixed", cell(win, "9010", "job") == "9010 (2 tasks)" and row(win, "9010")["array"], row(win, "9010"))
    click_node(win, "CI")
    ok = await until(core, lambda: win.path == "CI", 2)
    check("an empty category: what to do, in the web's words; its rule", ok and "mark jobs and categorize them (Categorize…)" in info(win)
          and "ci-[0-9]+: matches 1 of the job list  (Rules…)" in info(win), info(win))
    emit(win.tree, "update:selected", None)
    check("its node clicked again: it stays chosen", win.tree.props.get("selected") == categories.node_id("CI") and win.path == "CI")
  simulate(core, scenario)


def test_asked_only_while_shown(check, core):
  from test_pages import simulate
  with_categories(core)
  core.sacct_hold = asyncio.Event()
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view)
    panel = view.panels[11]
    await until(core, lambda: jobs_asks(core), 2)
    with view.area:
      panel.subtabs.set_value("jobs")
    ok = await until(core, lambda: stops(core), 2)
    check("its subtab hidden: the ask stopped", ok and stops(core)[-1] == ("category_jobs_stop", (user.client.id, "categories")))
    core.sacct_hold.set()
    await settle(core, 0.2)
    check("…what it answered (aborted) is not taken: nothing marked asked", not win.asked and not win.fetching, win.asked)
    count = len(jobs_asks(core))
    core.server.push(11, "jobs")
    await settle(core, 0.2)
    check("hidden: a change of the tab's jobs asks nothing", len(jobs_asks(core)) == count)
    with view.area:
      panel.subtabs.set_value("categories")
    ok = await until(core, lambda: len(jobs_asks(core)) == count + 1 and win.asked, 2)
    check("shown again: asked again, then known", ok and cell(win, "8000", "name") == "old", jobs_asks(core))
    with view.area:
      view.show_cluster(10)
    ok = await until(core, lambda: len(stops(core)) == 2, 2)
    check("another tab shown: stopped", ok)
    with view.area:
      view.show_cluster(11)
      view.show_transfers()
    ok = await until(core, lambda: len(stops(core)) == 3, 2)
    check("Transfers shown: stopped", ok)
    with view.area:
      view.show_cluster(11)
      panel.close_view("categories")
    ok = await until(core, lambda: len(stops(core)) == 4, 2)
    check("closed: stopped, and gone", ok and "categories" not in panel.views)
    count = len(jobs_asks(core))
    core.server.push(11, "jobs")
    await settle(core, 0.2)
    check("…it hears the tab no more", len(jobs_asks(core)) == count)
  simulate(core, scenario)


def test_asked_when_its_page_is_back(check, core):
  """A page that is away (a locked phone) asks the cluster nothing: jobs that come into the category shown meanwhile, by a
  rule or in the terminal, are asked for once it is back"""
  from test_pages import simulate
  _, daint, _ = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view)
    await until(core, lambda: win.asked and not win.fetching, 2)
    n = len(jobs_asks(core))
    was = disconnect(user.client)
    for i in range(3):
      daint.categories.assign([str(9100 + i)], "CI", {str(9100 + i): f"ci-{i}"})
      core.server.push(11, "jobs")
      await until(core, lambda: str(9100 + i) in win.ids(), 2)
    await until(core, lambda: False, 1.3)
    check("away: nothing is asked", win.shown and len(jobs_asks(core)) == n, jobs_asks(core)[n:])
    await back(user.client, was)
    await until(core, lambda: len(jobs_asks(core)) > n and not win.fetching, 3)
    check("back: asked, once for all that came", [c[2] for c in jobs_asks(core)[n:]] == [["9100", "9101", "9102"]], jobs_asks(core)[n:])
  simulate(core, scenario)


def test_offline(check, core):
  from test_pages import simulate
  local, daint, jureca = with_categories(core)
  daint.connection = None
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    await settle(core, 0.2)
    check("the cluster cannot be reached: Slurm not asked", not jobs_asks(core), jobs_asks(core))
    check("…the terminal's words, with the web's control", "the cluster cannot be reached: the numbers are of the jobs kept with the job list; "
          "the others when it is back (reload this view)" in info(win), info(win))
    check("…the jobs of the job list shown, the old one: cluster not reachable", cell(win, "9001", "name") == "prod-1"
          and cell(win, "8000", "state") == "cluster not reachable", (cell(win, "9001", "name"), cell(win, "8000", "state")))
    await press(core, win, win.reload)
    ok = await until(core, lambda: CV.RELOAD_OFFLINE in said(user), 2)
    check("Reload: the terminal's words, nothing read", ok and ("categories_reload", 11) in core.calls, said(user))
    kept = "the cluster cannot be reached: the change is kept on the machine slurp runs on and written to the cluster with the next load"
    core.category_answer = {"done": True, "result": "offline/new", "notices": [(kept, "warning", "", 8)]}
    await press(core, win, win.new)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    field(dialog, CV.NAME_PLACEHOLDER).value = "offline/new"
    emit(button(dialog, "Make it"), "click", {})
    ok = await until(core, lambda: kept in said(user), 2)
    check("a change while it cannot be reached: what the app says (kept on the machine slurp runs on), titled with the tab", ok
          and changes(core)[-1] == ["add", "offline/new"], said(user))
  simulate(core, scenario)


def test_new_rename_delete(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    check("the side's buttons with their tooltips without the terminal's keys", [win.new.text, win.rename.text, win.delete.text] == ["New", "Rename", "Delete"])
    await press(core, win, win.new)
    await until(core, lambda: dialogs(user), 2)
    dialog = top(user)
    texts = text_of(dialog)
    path = field(dialog, CV.NAME_PLACEHOLDER)
    check("New: in the category shown", "New category in proj X/production" in texts and path.value == "proj X/production/"
          and "a/b: b in the category a (made too, if it is new)" in texts, texts)
    path.value = " / "
    emit(button(dialog, "Make it"), "click", {})
    await until(core, lambda: "give the category a name" in text_of(dialog), 2)
    check("…a name that is not one: said in red, the dialog stays", "give the category a name (a/b: b in the category a)" in text_of(dialog)
          and dialogs(user) == [dialog])
    path.value = "proj X / production / runs 2 "
    emit(path, "keydown.enter", {})
    ok = await until(core, lambda: changes(core) and win.path == "proj X/production/runs 2", 2)
    check("…Enter: made through the app (normalized), the tree follows, the new one chosen", ok and changes(core)[-1] == ["add", "proj X/production/runs 2"]
          and "runs 2" in str(win.tree.props["nodes"]) and win.tree.props["selected"] == categories.node_id("proj X/production/runs 2"),
          (changes(core), win.path))
    await press(core, win, win.rename)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    path = field(dialog, CV.NAME_PLACEHOLDER)
    check("Rename: its dialog with the path", "Rename or move proj X/production/runs 2" in text_of(dialog) and path.value == "proj X/production/runs 2")
    emit(button(dialog, "Rename"), "click", {})
    await until(core, lambda: not dialogs(user), 2)
    check("…the same name: nothing", changes(core)[-1] == ["add", "proj X/production/runs 2"])
    await press(core, win, win.rename)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    field(dialog, CV.NAME_PLACEHOLDER).value = "archive/runs"
    emit(button(dialog, "Rename"), "click", {})
    ok = await until(core, lambda: win.path == "archive/runs", 2)
    check("…another: renamed (moved) through the app, the new one chosen", ok and changes(core)[-1] == ["rename", "proj X/production/runs 2", "archive/runs"]
          and daint.categories.paths >= {"archive", "archive/runs"}, changes(core)[-1])
    await press(core, win, win.delete)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    check("Delete: the terminal's question", "Delete the category archive/runs?" in text_of(dialog) and "It has no jobs." in text_of(dialog), text_of(dialog))
    emit(button(dialog, "No"), "click", {})
    await until(core, lambda: not dialogs(user), 2)
    check("…No: nothing", changes(core)[-1][0] == "rename")
    await press(core, win, win.delete)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    emit(button(dialog, "Delete"), "click", {})
    ok = await until(core, lambda: win.path == "archive", 2)
    check("…Delete: gone, the one it was in chosen", ok and changes(core)[-1] == ["delete", "archive/runs"] and "archive/runs" not in daint.categories.paths)
    click_node(win, "")
    await until(core, lambda: win.path == "", 2)
    for b in (win.rename, win.delete):
      await press(core, win, b)
    check("Rename, Delete on all of them: 'select a category in the tree first' (as the terminal)", said(user).count(CV.SELECT_FIRST) == 2 and not dialogs(user), said(user))
    click_node(win, CV.NONE)
    await until(core, lambda: win.path == CV.NONE, 2)
    await press(core, win, win.new)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    check("New on not categorized: at the top", "New category" == text_of(dialog)[:12] and field(dialog, CV.NAME_PLACEHOLDER).value == "", text_of(dialog))
    emit(button(dialog, "Cancel"), "click", {})
    await until(core, lambda: not dialogs(user), 2)
    check("…Cancel: nothing", changes(core)[-1][0] == "delete")
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_hide(check, core):
  from test_pages import simulate
  local, daint, jureca = with_categories(core)
  daint.categories.add("proj X/tests/sub")
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    check("a category shown: Hide …, enabled", win.hide.text == "Hide jobs in this category in the job list" and win.hide.enabled
          and win.hide.props.get("color") == "primary", (win.hide.text, win.hide.props))
    await press(core, win, win.hide)
    ok = await until(core, lambda: "the 2 jobs of proj X/production in the job list: hidden (the status line counts them)" in said(user), 2)
    check("…Hide: through the app, said once done with the store as it is then", ok and changes(core)[-1] == ["hide", "proj X/production", True, True]
          and "proj X/production" in daint.categories.hidden, said(user))
    ok = await until(core, lambda: win.hide.text == "Show jobs in this category in the job list", 2)
    check("…the button says Show, marked", ok and win.hide.props.get("color") == "warning" and "Hidden in the job list" in info(win))
    await press(core, win, win.hide)
    ok = await until(core, lambda: "the 2 jobs of proj X/production in the job list: shown again" in said(user), 2)
    check("Show: shown again", ok and changes(core)[-1] == ["hide", "proj X/production", False, True], said(user))
    click_node(win, "proj X/tests/sub")
    ok = await until(core, lambda: win.path == "proj X/tests/sub", 2)
    check("in a hidden one: 'Hidden with …', disabled", ok and win.hide.text == "Hidden with proj X/tests" and not win.hide.enabled, win.hide.text)
    click_node(win, "")
    await until(core, lambda: win.path == "", 2)
    check("all of them: disabled", not win.hide.enabled)
    with view.area:
      await win.hide_pressed()
    check("…and if pressed all the same: 'select a category in the tree first'", CV.SELECT_FIRST in said(user))
  simulate(core, scenario)


def test_notes(check, core, monkeypatch, tmp_path):
  from nicegui import ui
  from test_pages import simulate
  from slurp.cluster import categories as cat
  from slurp.web import pager
  local, daint, jureca = with_categories(core)
  (tmp_path / "runs").mkdir()
  local.categories = cat.Store("local")
  local.categories.note("mine", f"see {tmp_path}/runs and https://example.org")
  opened_paths = []
  monkeypatch.setattr(pager, "open_resolved", lambda panel, word, crumbs, bases, env, quiet=True: opened_paths.append((panel.uid, word, crumbs, quiet)))
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    check("Notes… of a category: enabled", win.notes_edit.enabled)
    await press(core, win, win.notes_edit)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    editor = next(e for e in dialog.descendants() if isinstance(e, ui.textarea))
    check("its dialog: the notes as they are, where they are shown", "Notes of proj X/production" in text_of(dialog)
          and "Shown in the categories view." in text_of(dialog) and editor.value.startswith("## Production"), text_of(dialog))
    editor.value = editor.value + "\n\n  "
    emit(button(dialog, "Save"), "click", {})
    await until(core, lambda: not dialogs(user), 2)
    await settle(core)
    check("…saved unchanged (but for blanks): nothing written", not changes(core), changes(core))
    await press(core, win, win.notes_edit)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    next(e for e in dialog.descendants() if isinstance(e, ui.textarea)).value = "the **new** notes"
    emit(button(dialog, "Save"), "click", {})
    ok = await until(core, lambda: "the **new** notes" in win.notes.content, 2)
    check("…changed: written through the app, shown", ok and changes(core)[-1] == ["note", "proj X/production", "the **new** notes", True] and win.notes_box.visible)
    await press(core, win, win.notes_edit)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    next(e for e in dialog.descendants() if isinstance(e, ui.textarea)).value = ""
    emit(button(dialog, "Save"), "click", {})
    ok = await until(core, lambda: not win.notes_box.visible, 2)
    check("…emptied: none, the box hidden", ok and changes(core)[-1] == ["note", "proj X/production", "", True])
    click_node(win, CV.NONE)
    await until(core, lambda: win.path == CV.NONE, 2)
    check("not categorized: Notes… disabled", not win.notes_edit.enabled)
    with view.area:
      await win.notes_pressed()
    check("…and if pressed all the same: 'select a category in the tree first'", CV.SELECT_FIRST in said(user))
    mine = await window(core, view, uid=10, path="mine")
    ok = await until(core, lambda: f"](<{tmp_path}/runs>)" in mine.notes.content, 3)
    check("notes with a path that exists (looked up in a worker, on the tab's machine): a link", ok and "[https://example.org](<https://example.org>)" in mine.notes.content,
          mine.notes.content)
    emit(mine.notes, "click", f"{tmp_path}/runs")
    check("…a click on it: opened in slurp (the browser opens a web address itself)", opened_paths == [(10, f"{tmp_path}/runs", ["Jobs", "Categories"], False)], opened_paths)
    emit(mine.notes, "click", "https://example.org")
    check("…a web address: not by slurp", len(opened_paths) == 1)
  simulate(core, scenario)


def test_in_the_job_list_and_rules(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.web import category_rules
  with_categories(core)
  rules = []
  async def open_rules(view, uid, category=""):
    rules.append((view, uid, category))
  monkeypatch.setattr(category_rules, "open_rules", open_rules)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    panel = view.panels[11]
    await press(core, win, win.in_list)
    check("In the job list: the Jobs subtab, filtered to the category", panel.subtabs.value == "jobs" and panel.jobs.filter_input.value == "cat:proj X/production"
          and sorted(r["key"] for r in panel.jobs.table.rows) == ["9001", "9002"], panel.jobs.filter_input.value)
    with view.area:
      panel.subtabs.set_value("category proj X/production")
    click_node(win, "")
    await until(core, lambda: win.path == "", 2)
    await press(core, win, win.in_list)
    check("…all of them: 'select a category in the tree first'", CV.SELECT_FIRST in said(user) and panel.subtabs.value == "category proj X/production")
    click_node(win, CV.NONE)
    await until(core, lambda: win.path == CV.NONE, 2)
    await press(core, win, win.in_list)
    check("…not categorized: cat:-", panel.jobs.filter_input.value == "cat:-")
    with view.area:
      panel.subtabs.set_value("category proj X/production")
    await press(core, win, win.rules)
    ok = await until(core, lambda: rules, 2)
    check("Rules… on not categorized: the rules' dialog (web/category_rules.py), no category for a new one", ok and rules[-1] == (view, 11, ""), rules)
    click_node(win, "CI")
    await until(core, lambda: win.path == "CI", 2)
    await press(core, win, win.rules)
    ok = await until(core, lambda: len(rules) == 2, 2)
    check("…on a category: a new rule goes into it", ok and rules[-1] == (view, 11, "CI"), rules)
  simulate(core, scenario)


def test_categorize_and_take_out(check, core):
  from test_pages import simulate
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    await until(core, lambda: win.asked, 2)
    first = keys(win)[0]
    check("no marks: the buttons say they act on the job chosen (the first at first)", win.categorize.text == "Categorize…"
          and win.take_out.text == "Take job out" and win.chosen == first and win.table.columns[0]["sel"] == first, (win.chosen, keys(win)))
    check("…the note under the table says which", text_of(win.note).startswith(f"job {first}"), text_of(win.note))
    click_row(win, "9002")
    check("a click on a row chooses it (marked: the columns carry its key)", win.chosen == "9002" and all(c["sel"] == "9002" for c in win.table.columns)
          and text_of(win.note) == "job 9002 · prod-2", text_of(win.note))
    mark(win, "9001", "8000")
    check("marks: the buttons say how many", win.categorize.text == "Categorize 2 jobs…" and win.take_out.text == "Take 2 jobs out", win.categorize.text)
    await press(core, win, win.categorize)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    check("Categorize…: the dialog for the marked jobs, in the order shown", "Categorize 2 jobs" in text_of(dialog), text_of(dialog))
    path = field(dialog, "a category of the tree, or a new name (a/b: b in the category a)") or next(
      e for e in dialog.descendants() if getattr(e, "props", {}).get("placeholder", "").startswith("a category"))
    path.value = "CI"
    emit(button(dialog, "Put in the category"), "click", {})
    ok = await until(core, lambda: changes(core) and "2 jobs put in CI" in said(user), 2)
    order = [k for k in keys(win) if k in ("9001", "8000")] # (before they left)
    check("…put in it through the app, said", ok and changes(core)[-1][:3] == ["assign", changes(core)[-1][1], "CI"]
          and sorted(changes(core)[-1][1]) == ["8000", "9001"], changes(core))
    ok = await until(core, lambda: keys(win) == ["9002"], 2)
    check("…the window follows; the marks are gone", ok and not win.marked and win.categorize.text == "Categorize…", (keys(win), order))
    await press(core, win, win.take_out)
    ok = await until(core, lambda: changes(core)[-1] == ["unassign", ["9002"]], 2)
    check("Take job out without marks: the one chosen, through the app", ok, changes(core)[-1])
    ok = await until(core, lambda: keys(win) == [] and "No jobs in it yet" in info(win), 2)
    check("…gone from it", ok, keys(win))
    check("…the note: no jobs here", text_of(win.note) == categories.NOTE_NONE)
    await press(core, win, win.take_out)
    await press(core, win, win.categorize)
    check("…nothing chosen: nothing", changes(core)[-1] == ["unassign", ["9002"]] and not dialogs(user))
    click_node(win, "CI")
    ok = await until(core, lambda: sorted(keys(win)) == ["8000", "9001"], 2)
    mark(win, "8000", "9001")
    await press(core, win, win.take_out)
    ok = await until(core, lambda: changes(core)[-1][0] == "unassign" and sorted(changes(core)[-1][1]) == ["8000", "9001"] and not keys(win), 2)
    check("Take 2 jobs out: the marked ones", ok and not win.marked, changes(core)[-1])
    click_node(win, CV.NONE)
    ok = await until(core, lambda: "9010" in keys(win), 2)
    check("not categorized: Take job out disabled (nothing to take out)", ok and not win.take_out.enabled)
    click_row(win, "9010")
    await press(core, win, win.categorize)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    check("…Categorize… of an array's row: the whole array", "9010 (array)" in text_of(dialog), text_of(dialog))
    emit(button(dialog, "Cancel"), "click", {})
    await until(core, lambda: not dialogs(user), 2)
    mark(win)
    check("marks taken off (the header's checkbox): none", not win.marked and win.categorize.text == "Categorize…")
  simulate(core, scenario)


def test_a_row_opens_its_job(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.web import jobview, view as views
  with_categories(core)
  opened_ = []
  monkeypatch.setattr(views.TabPanel, "open_job", lambda panel, jid: opened_.append(("job", jid)))
  monkeypatch.setattr(views.TabPanel, "open_array", lambda panel, aid: opened_.append(("array", aid)))
  monkeypatch.setattr(jobview, "open_asked_job", lambda panel, jid, title=None: opened_.append(("asked", jid)))
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    await until(core, lambda: win.asked, 2)
    emit(win.table, "open", "9001")
    check("a job's id: its view (one of the job list)", opened_ == [("job", "9001")] and win.chosen == "9001", opened_)
    emit(win.table, "rowDblclick", [{}, row(win, "9002"), 1])
    check("a double click on a row: its job", opened_[-1] == ("job", "9002"), opened_)
    emit(win.table, "open", "8000")
    check("an old job, not in the job list: Slurm is asked for it (jobview.open_asked_job)", opened_[-1] == ("asked", "8000"), opened_)
    click_node(win, CV.NONE)
    await until(core, lambda: "9010" in keys(win), 2)
    emit(win.table, "open", "9010")
    check("an array's row: the array's view", opened_[-1] == ("array", "9010"), opened_)
  simulate(core, scenario)


def test_reload(check, core):
  from test_pages import simulate
  from slurp.cluster import categories as cat
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    await until(core, lambda: win.asked, 2)
    count = len(jobs_asks(core))
    kept = cat.Store("daint", daint.categories.to_data())
    kept.add("from another slurp")
    core.categories_file[11] = kept
    check("the reload button: the terminal's, with its symbol", win.reload.text == "Reload")
    await press(core, win, win.reload)
    ok = await until(core, lambda: "from another slurp" in str(win.tree.props["nodes"]) and len(jobs_asks(core)) == count + 1, 2)
    check("Reload: the categories read again from the cluster (another slurp's change there), Slurm asked again", ok
          and ("categories_reload", 11) in core.calls, jobs_asks(core))
  simulate(core, scenario)


def test_another_views_change_and_look_again(check, core):
  from test_pages import simulate
  from nicegui import ui
  from slurp.cluster import categories as cat
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    store = cat.Store("daint", daint.categories.to_data())
    store.add("by another view")
    daint.categories = store
    core.server.push(11, "jobs")
    ok = await until(core, lambda: "by another view" in str(win.tree.props["nodes"]), 2)
    check("another view's change (the tab's jobs pushed): the tree follows", ok)
    await press(core, win, win.notes_edit)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    store = cat.Store("daint", daint.categories.to_data())
    store.delete("proj X/production") # (another view, meanwhile: its push not here yet)
    daint.categories = store
    next(e for e in dialog.descendants() if isinstance(e, ui.textarea)).value = "new"
    emit(button(dialog, "Save"), "click", {})
    gone = categories.GONE.format("proj X/production")
    ok = await until(core, lambda: gone in said(user), 2)
    check("notes of a category another view deleted meanwhile: not written (it would be made again), said", ok and not changes(core), said(user))
    check("…the window shows the one it was in", win.path == "proj X" and "production" not in str(win.tree.props["nodes"]), win.path)
    store = cat.Store("daint", daint.categories.to_data())
    store.rename("proj X", "proj Y")
    daint.categories = store
    await press(core, win, win.rename)
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    field(dialog, CV.NAME_PLACEHOLDER).value = "proj Z"
    emit(button(dialog, "Rename"), "click", {})
    ok = await until(core, lambda: said(user).count(categories.GONE.format("proj X")) == 1, 2)
    check("Rename of one another view renamed meanwhile: said, nothing changed", ok and not changes(core), said(user))
    check("…the window follows", win.path == "" and "proj Y" in str(win.tree.props["nodes"]), win.path)
  simulate(core, scenario)


def test_what_slurm_could_not_say(check, core):
  from test_pages import simulate
  with_categories(core)
  async def failed(uid, ids, viewer):
    core.calls.append(("category_jobs", uid, list(ids), viewer))
    return {"found": None, "notices": [("loading the jobs of the categories failed: sacct: error", "error", "daint", 10)]}
  core.category_jobs = failed
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    ok = await until(core, lambda: "loading the jobs of the categories failed: sacct: error" in said(user), 2)
    check("Slurm failed: what the app says, here", ok, said(user))
    ok = await until(core, lambda: cell(win, "8000", "state") == "not known to Slurm", 2)
    check("…as the terminal: they count as asked (not asked again at once)", ok and len(jobs_asks(core)) == 1
          and "3 no longer known to Slurm" in info(win), (len(jobs_asks(core)), info(win)))
  simulate(core, scenario)


def test_the_tab_closed(check, core):
  from test_pages import simulate
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="proj X/production")
    await press(core, win, win.delete)
    await until(core, lambda: dialogs(user), 2)
    core.clusters.pop(11)
    core.rows[:] = [r for r in core.rows if r["id"] != 11]
    core.server.push(None, "tabs", core.tabs())
    ok = await until(core, lambda: 11 not in view.panels and not dialogs(user), 2)
    check("the tab closed while its window asks: the panel goes, its question with it, unanswered", ok and not changes(core))
    ok = await until(core, lambda: stops(core), 2)
    check("…what it asked of Slurm stops", ok and stops(core)[-1][1] == (user.client.id, "category proj X/production"))
  simulate(core, scenario)


def test_a_category_of_thousands(check, core):
  from test_pages import simulate
  from categorykit import job
  local, daint, jureca = with_categories(core)
  ids = [str(100000 + i) for i in range(3000)]
  daint.categories.assign(ids, "big", {})
  core.sacct.update({jid: [job(jid, f"r{jid}")] for jid in ids})
  async def scenario(user, server):
    view = await opened(user, server, core)
    win = await window(core, view, path="big")
    ok = await until(core, lambda: win.asked and len(keys(win)) == 3000 and cell(win, "100000", "name") == "r100000", 5)
    check("3000 jobs: asked in one go (the app asks Slurm in chunks), all rows, the table draws those in sight", ok
          and win.table.props.get("virtual-scroll") is True and len(jobs_asks(core)) == 1, (len(keys(win)), jobs_asks(core)[-1:][:1]))
    check("…their numbers", info(win).startswith("big\n3000 jobs put in it\n3000 completed"), info(win)[:60])
  simulate(core, scenario)
