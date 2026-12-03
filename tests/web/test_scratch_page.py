"""Old files in scratch in a browser (web/scratch.py; NiceGUI's simulated browser): the subtab of a tab from the ☰
menu (one per tab; a tab not logged in: "log in first", as the terminal), the tab's one search joined (core.scratch_view
with the page's viewer) and followed (the topic "scratch"), the result's rows coloured by age, the days and the exclude
regex (a bad one said), marks by a click and Select all, the status, Search / Abort (with who and the page), another
view's Abort said with who did it, the three touches with the terminal's question and the paths each touches, a
refusal said, the search changed while the question was open; the subtab, the tab and the page gone: the search left
(core.scratch_unview), the question closed unanswered, nothing logged as an error."""
import logging
import time
from datetime import datetime

import pytest

from categorykit import choose, opened, until, with_categories
from endpointkit import button, dialogs, text_of, top, type_in
from nicekit import emit
from tabskit import came_through, notes

pytest.importorskip("nicegui")

from slurp import storageview as SV  # noqa: E402
from slurp.web import scratch  # noqa: E402

DAY = 86400
DIR = "/scratch/me"


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

def result(files=(("old1.dat", 90), ("old2.dat", 45), ("near.dat", 27), ("keep/kept.dat", 80), ("new.dat", 2)), by="atime",
           directory=DIR, error="", total=None):
  """A search's result (cluster/storage.py's oldest_files, with "seconds"): files (name, age in days), oldest first"""
  now = time.time()
  listed = sorted(({"atime": now - d * DAY, "mtime": now - d * DAY - 3600, "size": 1000, "path": f"{directory}/{n}"} for n, d in files),
                  key=lambda f: f[by])
  return {"files": listed, "total": total or (len(listed), 1000 * len(listed)), "by": by, "directory": directory,
          "time": datetime.now(), "error": error, "seconds": 3.0}

def snap(uid=11, state="done", res=None, running=False, seq=1, directory=DIR, by="atime", status=None, own=None, aborted=None,
         touching=False):
  """The tab's search as the app publishes it (ui/webcore_storage.py's scratch_snapshot)"""
  status = status or ((SV.searching(directory), "yellow") if state == "searching" else (SV.LOOKING, "") if state == "dir" else ("", ""))
  return {"uid": uid, "directory": directory, "by": by, "state": state, "running": running, "touching": touching, "seq": seq,
          "status": status, "own_status": own or status, "aborted": aborted, "result": res}

async def open_scratch(user, server, core, uid=11):
  """The page open, the tab shown, ☰ Menu → Old files in scratch -> (its view, the page's view)"""
  view = await opened(user, server, core)
  with view.area:
    view.show_cluster(uid)
  choose(user, "scratch")
  await until(core, lambda: uid in view.panels and scratch.NAME in view.panels[uid].views, 2)
  panel = view.panels.get(uid)
  window = panel.views[scratch.NAME][2] if panel is not None and scratch.NAME in panel.views else None
  if window is not None:
    await until(core, lambda: window.snap is not None or not core.scratch_snap.get(uid), 2)
  return window, view

def paths(window):
  return [r["path"].rsplit("/", 1)[1] if "/keep/" not in r["path"] else "keep/kept.dat" for r in window.table.rows]

def levels(window):
  return {p: r["level"] for p, r in zip(paths(window), window.table.rows)}

def click_row(window, name):
  row = next(r for r in window.table.rows if r["path"].endswith("/" + name))
  emit(window.table, "rowClick", [{}, row, 0])

def marked(window):
  marks = next(c for c in window.table.columns if c["name"] == "mark").get("marks") or [] # (the column carries the keys marked)
  return [p for p, r in zip(paths(window), window.table.rows) if r["key"] in marks]

def press(window, b):
  emit(b, "click", {})

def calls(core, name):
  return [c for c in core.calls if c[0] == name]

def push(core, uid, **kw):
  core.scratch_snap[uid] = snap(uid, **kw)
  core.push_scratch(uid)


def test_the_subtab(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  core.scratch_snap[11] = snap(state="searching", running=True)
  async def scenario(user, server):
    window, view = await open_scratch(user, server, core)
    panel = view.panels[11]
    check("☰ Menu → Old files in scratch: a subtab of the tab, with the terminal's icon and words", window is not None
          and panel.subtabs.value == scratch.NAME and panel.views[scratch.NAME][0].props.get("label") == "old files in scratch",
          panel.views.keys())
    check("…it joins the tab's search with the page's viewer", calls(core, "scratch_view") == [("scratch_view", 11, (user.client.id, "scratch 11"))],
          calls(core, "scratch_view"))
    check("…the search that runs: its directory in the field, Abort, its words in yellow", window.directory.value == DIR
          and window.search.text == "Abort" and window.status.text == SV.searching(DIR) and "text-amber-9" in window.status.classes,
          (window.directory.value, window.search.text, window.status.text))
    check("…the terminal's controls", [window.by.options, window.days_field.value, window.directory.props.get("placeholder"),
          window.exclude_field.props.get("placeholder")] == [{"atime": "last access", "mtime": "last modification"}, "30", "$SCRATCH",
          SV.EXCLUDE_PLACEHOLDER] and [b.text for b in window.touch_buttons.values()] == list(SV.TOUCH_BUTTONS.values())
          and window.select_all.text == "Select all", [b.text for b in window.touch_buttons.values()])
    check("…its columns", [c["label"] for c in window.table.columns] == [label for _, label in SV.COLUMNS])
    check("…its ? (ScratchScreen)", any(e.props.get("data-testid") == "help-ScratchScreen" for e in window.box.descendants()))
    with view.area:
      view.show_cluster(10)
      view.show_cluster(11)
    choose(user, "scratch")
    await until(core, lambda: False, 0.3)
    check("again: the one subtab shown, the search not joined twice", list(panel.views).count(scratch.NAME) == 1
          and len(calls(core, "scratch_view")) == 1)
    with view.area:
      view.show_cluster(12)
    choose(user, "scratch")
    ok = await until(core, lambda: "log in first" in notes(user), 2)
    check("a tab not logged in: \"log in first\", as the terminal, no subtab", ok and scratch.NAME not in view.panels[12].views, notes(user))
    core.scratch_snap[10] = snap(10, state="idle", directory="", status=(SV.NO_SCRATCH, ""))
    with view.area:
      view.show_cluster(10)
    choose(user, "scratch")
    ok = await until(core, lambda: 10 in view.panels and scratch.NAME in view.panels[10].views
                     and view.panels[10].views[scratch.NAME][2].snap is not None, 2)
    local = view.panels[10].views[scratch.NAME][2] if ok else None
    check("the local tab: its own subtab; $SCRATCH not set: the terminal's words, the field empty", ok and local.status.text == SV.NO_SCRATCH.replace("press Search", "click Search")
          and not local.directory.value and local.search.text == "Search", local and local.status.text)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_the_result(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  core.scratch_snap[11] = snap(state="searching", running=True)
  async def scenario(user, server):
    window, view = await open_scratch(user, server, core)
    push(core, 11, res=result(), seq=2)
    await until(core, lambda: window.table.rows, 2)
    check("the result: the files oldest first", paths(window) == ["old1.dat", "keep/kept.dat", "old2.dat", "near.dat", "new.dat"], paths(window))
    check("…older than 30 days red, in the last fifth yellow (the terminal's levels)", levels(window) == {"old1.dat": "red",
          "keep/kept.dat": "red", "old2.dat": "red", "near.dat": "yellow", "new.dat": ""}, levels(window))
    check("…the age and the path coloured so (the row's class)", [r["c"] for r in window.table.rows] == ["text-red-8"] * 3 + ["text-amber-9", ""])
    first = window.table.rows[0]
    check("…the terminal's cells", first["age"] == "90 d" and first["size"] == "1.0 kB" and "mark" not in first and len(first["atime"]) == 16, first)
    status = window.status.text
    check("…the status: the count, red and yellow, bold red while some are old", status.startswith(f"5 files (5.0 kB) of the user in {DIR}, all listed")
          and "3 not used for more than 30 days (red)" in status and "1 close to it (yellow)" in status and "text-red-8" in window.status.classes
          and "Search" == window.search.text, status)
    type_in(window.days_field, "100")
    emit(window.days_field, "keydown.enter", {})
    check("older than 100 days (Enter): nothing red, the 90 days old yellow", levels(window) == {"old1.dat": "yellow", "keep/kept.dat": "yellow",
          "old2.dat": "", "near.dat": "", "new.dat": ""} and "0 not used for more than 100 days" in window.status.text, levels(window))
    type_in(window.days_field, "30")
    emit(window.days_field, "keydown.enter", {})
    click_row(window, "old1.dat")
    click_row(window, "keep/kept.dat")
    check("a click marks a row (✓), the page's own", marked(window) == ["old1.dat", "keep/kept.dat"] and window.selected == {0, 1}, marked(window))
    click_row(window, "old1.dat")
    check("…a second click unmarks it", marked(window) == ["keep/kept.dat"])
    type_in(window.exclude_field, "/keep/")
    emit(window.exclude_field, "keydown.enter", {})
    check("the exclude regex (Enter): the files it matches left out, their marks too, said in the status", "keep/kept.dat" not in paths(window)
          and not window.selected and "1 of them excluded" in window.status.text, (paths(window), window.status.text))
    press(window, window.select_all)
    check("Select all: every file listed marked", marked(window) == ["old1.dat", "old2.dat", "near.dat", "new.dat"], marked(window))
    press(window, window.select_all)
    check("…again: none", marked(window) == [])
    type_in(window.exclude_field, "(")
    emit(window.exclude_field, "keydown.enter", {})
    ok = await until(core, lambda: any(n.startswith("invalid exclude regex") for n in notes(user)), 2)
    check("a bad regex: said, nothing left out", ok and len(window.table.rows) == 5, notes(user))
    type_in(window.exclude_field, "")
    emit(window.exclude_field, "keydown.enter", {})
    click_row(window, "near.dat")
    push(core, 11, res=result(by="mtime"), seq=3, by="mtime")
    ok = await until(core, lambda: window.result is core.scratch_snap[11]["result"], 2)
    check("a new result (another view's search): the marks go, as the terminal; its time chosen in the field", ok and not window.selected
          and marked(window) == [] and window.by.value == "mtime", window.by.value)
    check("…and no new search for it", not calls(core, "scratch_search"))
    check("…by modification: the status says so", "not changed for more than 30 days" in window.status.text, window.status.text)
    push(core, 11, res=result(error="find: permission denied"), seq=4)
    ok = await until(core, lambda: window.status.text.startswith("search failed"), 2)
    check("a failed search: said in red, no rows", ok and window.status.text == "search failed: find: permission denied"
          and "text-red-8" in window.status.classes and not window.table.rows, window.status.text)
    push(core, 11, res=result(error="x"), seq=2)
    await until(core, lambda: False, 0.2)
    check("an older snapshot that comes late: not shown", window.status.text == "search failed: find: permission denied")
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_search_and_abort(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  core.scratch_snap[11] = snap(res=result())
  async def scenario(user, server):
    window, view = await open_scratch(user, server, core)
    came_through(user, server, "w1")
    await until(core, lambda: window.table.rows, 2)
    window.directory.value = "/scratch/other"
    press(window, window.search)
    ok = await until(core, lambda: calls(core, "scratch_search"), 2)
    check("Search: the tab's search in the directory typed, by the time chosen", ok and calls(core, "scratch_search")
          == [("scratch_search", 11, "/scratch/other", "atime")], calls(core, "scratch_search"))
    window.by.value = "mtime"
    ok = await until(core, lambda: len(calls(core, "scratch_search")) == 2, 2)
    check("another time chosen while the result is by the other: searched again (as the terminal)", ok
          and calls(core, "scratch_search")[-1] == ("scratch_search", 11, "/scratch/other", "mtime"), calls(core, "scratch_search"))
    push(core, 11, state="searching", running=True, res=window.result, seq=2, directory="/scratch/other", by="mtime")
    ok = await until(core, lambda: window.search.text == "Abort", 2)
    check("the search runs: Abort, its words; the result shown stays", ok and window.status.text == SV.searching("/scratch/other")
          and len(window.table.rows) == 5)
    window.directory.value = ""
    press(window, window.search)
    ok = await until(core, lambda: calls(core, "scratch_abort"), 2)
    check("Abort: for the tab, with who (the page's web link) and the page", ok and calls(core, "scratch_abort")
          == [("scratch_abort", 11, "w1", user.client.id)], calls(core, "scratch_abort"))
    push(core, 11, state="aborted", res=window.result, seq=3, directory="/scratch/other", by="mtime",
         status=(f"{SV.ABORTED} from a browser (through web link w1)", "yellow"), own=(SV.ABORTED, "yellow"),
         aborted={"by": "w1", "page": user.client.id})
    ok = await until(core, lambda: window.search.text == "Search", 2)
    check("…aborted by this page: its own words", ok and window.status.text == SV.ABORTED, window.status.text)
    check("…the directory of the search not put again into the field the user emptied", window.directory.value == "")
    push(core, 11, state="aborted", res=window.result, seq=4, directory="/scratch/other", by="mtime",
         status=(f"{SV.ABORTED} from a browser (through web link w2)", "yellow"), own=(SV.ABORTED, "yellow"),
         aborted={"by": "w2", "page": "another page"})
    ok = await until(core, lambda: "w2" in window.status.text, 2)
    check("aborted by another page: who did it", ok and window.status.text == "search aborted from a browser (through web link w2)", window.status.text)
    push(core, 11, state="aborted", res=window.result, seq=5, directory="/scratch/other", by="mtime",
         status=(f"{SV.ABORTED} in slurp's terminal", "yellow"), own=(SV.ABORTED, "yellow"), aborted={"by": None, "page": None})
    ok = await until(core, lambda: "terminal" in window.status.text, 2)
    check("…in slurp's terminal: said so", ok and window.status.text == "search aborted in slurp's terminal", window.status.text)
    push(core, 11, state="searching", running=True, res=window.result, seq=6, directory="/scratch/third", by="atime")
    ok = await until(core, lambda: window.directory.value == "/scratch/third", 2)
    check("another view's new search: its directory and time in the fields", ok and window.by.value == "atime", window.by.value)
    check("…and no search of this page's for it", len(calls(core, "scratch_search")) == 2, calls(core, "scratch_search"))
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_touch(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  core.scratch_snap[11] = snap(state="searching", running=True)
  async def scenario(user, server):
    window, view = await open_scratch(user, server, core)
    came_through(user, server, "w1")
    press(window, window.touch_buttons["touch-listed"])
    ok = await until(core, lambda: SV.SEARCH_FIRST in notes(user), 2)
    check("Touch without a result: \"search first\"", ok and not dialogs(user), notes(user))
    push(core, 11, res=result(), seq=2)
    await until(core, lambda: window.table.rows, 2)
    press(window, window.touch_buttons["touch-selected"])
    ok = await until(core, lambda: SV.SELECT_FIRST[1] in notes(user), 2)
    check("Touch selected without marks: the web's words (a click; Select all)", ok and not dialogs(user), notes(user))
    click_row(window, "old1.dat")
    click_row(window, "near.dat")
    press(window, window.touch_buttons["touch-selected"])
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    text = text_of(dialog) if dialog else ""
    check("Touch selected: the terminal's question, with the site's policy", dialog and "Touch files?" in text
          and "Touch 2 files: set their access time to now" in text and "usage policy" in text and button(dialog, "Touch") is not None
          and button(dialog, "No") is not None, text)
    press(window, button(dialog, "No"))
    await until(core, lambda: not dialogs(user), 2)
    check("…No: nothing touched", not calls(core, "scratch_touch"))
    press(window, window.touch_buttons["touch-selected"])
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    press(window, button(dialog, "Touch"))
    ok = await until(core, lambda: calls(core, "scratch_touch"), 2)
    check("…Touch: the marked files, with who and the page", ok and calls(core, "scratch_touch")[-1] == ("scratch_touch", 11, "touch-selected",
          [f"{DIR}/old1.dat", f"{DIR}/near.dat"], "", "w1", user.client.id), calls(core, "scratch_touch"))
    type_in(window.exclude_field, "/keep/")
    emit(window.exclude_field, "keydown.enter", {})
    press(window, window.touch_buttons["touch-listed"])
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    check("Touch all listed: the files listed counted", dialog and "Touch 4 files" in text_of(dialog), dialog and text_of(dialog))
    press(window, button(dialog, "Touch"))
    ok = await until(core, lambda: len(calls(core, "scratch_touch")) == 2, 2)
    check("…the files listed (not the excluded one)", ok and calls(core, "scratch_touch")[-1][2:5] == ("touch-listed",
          [f"{DIR}/old1.dat", f"{DIR}/old2.dat", f"{DIR}/near.dat", f"{DIR}/new.dat"], ""), calls(core, "scratch_touch")[-1])
    press(window, window.touch_buttons["touch-all"])
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    text = text_of(dialog) if dialog else ""
    check("Touch all my files there: all of the user's there, except those the regex matches", f"Touch all 5 files of the user in {DIR} except those matching /keep/" in text, text)
    check("…its button the warning's colour, as the question's", window.touch_buttons["touch-all"].props.get("color") == "warning"
          and button(dialog, "Touch").props.get("color") == "warning")
    press(window, button(dialog, "Touch"))
    ok = await until(core, lambda: len(calls(core, "scratch_touch")) == 3, 2)
    check("…the directory's files, the regex passed", ok and calls(core, "scratch_touch")[-1][2:5] == ("touch-all", [], "/keep/"), calls(core, "scratch_touch")[-1])
    async def refuses(uid, which, paths=(), exclude="", by="", page=None, directory=None):
      core.calls.append(("scratch_touch", uid, which, list(paths), exclude, by, page))
      return "the files to touch are not among those the search found: search again"
    core.scratch_touch = refuses
    press(window, window.touch_buttons["touch-listed"])
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    press(window, button(dialog, "Touch"))
    ok = await until(core, lambda: any("not among those" in n for n in notes(user)), 2)
    check("a refusal of the app's: said", ok, notes(user))
    n = len(calls(core, "scratch_touch"))
    press(window, window.touch_buttons["touch-listed"])
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    push(core, 11, res=result(), seq=3)
    await until(core, lambda: window.result is core.scratch_snap[11]["result"], 2)
    press(window, button(dialog, "Touch"))
    ok = await until(core, lambda: SV.CHANGED in notes(user), 2)
    check("the search changed while it asked: nothing touched, said so", ok and len(calls(core, "scratch_touch")) == n, notes(user))
    res = window.result
    push(core, 11, res=res, seq=4, touching=True, status=(SV.TOUCHING, "yellow"))
    ok = await until(core, lambda: window.status.text == SV.TOUCHING, 2)
    check("a touch runs (any view's): \"touching …\"", ok, window.status.text)
    push(core, 11, res=res, seq=5)
    ok = await until(core, lambda: window.status.text.startswith("5 files"), 2)
    check("…it ended without a new search (it failed): the result's words again", ok, window.status.text)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


@pytest.mark.parametrize("how", ["subtab", "tab", "page"])
def test_it_leaves(check, core, caplog, how):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  core.scratch_snap[11] = snap(res=result())
  async def scenario(user, server):
    window, view = await open_scratch(user, server, core)
    await until(core, lambda: window.table.rows, 2)
    press(window, window.touch_buttons["touch-listed"])
    dialog = await until(core, lambda: dialogs(user), 2) and top(user)
    check("the question open", dialog is not None)
    viewer = (user.client.id, "scratch 11")
    if how == "subtab":
      view.panels[11].close_view(scratch.NAME)
    elif how == "tab":
      await core.tab_close(11, by="w2")
    else:
      user.client.delete()
    ok = await until(core, lambda: calls(core, "scratch_unview"), 2)
    check(f"its {how} gone: the search left, once, with the page's viewer", ok and calls(core, "scratch_unview") == [("scratch_unview", viewer)],
          calls(core, "scratch_unview"))
    await until(core, lambda: False, 0.3)
    check("…once only", len(calls(core, "scratch_unview")) == 1, calls(core, "scratch_unview"))
    check("…its question closed unanswered: nothing touched", (how == "page" or not dialogs(user)) and not calls(core, "scratch_touch"))
    push(core, 11, res=result(), seq=5)
    await until(core, lambda: False, 0.2)
    check("…what the app publishes then reaches it no more", window.seq == 1)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_two_tabs_in_one_page(check, core, caplog):
  """A page with the subtab of two tabs: each its own viewer, so closing one leaves only its tab's search (the core
  keeps one tab per viewer, as ui/webcore_storage.py: one viewer for both left the wrong tab's search)"""
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  core.scratch_snap[10] = snap(10, res=result())
  core.scratch_snap[11] = snap(res=result())
  viewers, kept = {}, {10: set(), 11: set()} # (the core's map viewer -> tab, each tab's search's viewers)
  async def view_(uid, viewer):
    core.calls.append(("scratch_view", uid, tuple(viewer)))
    viewers[tuple(viewer)] = uid
    kept[uid].add(tuple(viewer))
    return core.scratch_snap.get(uid)
  async def unview(viewer):
    core.calls.append(("scratch_unview", tuple(viewer)))
    uid = viewers.pop(tuple(viewer), None)
    if uid is not None:
      kept[uid].discard(tuple(viewer))
  core.scratch_view, core.scratch_unview = view_, unview
  async def scenario(user, server):
    window, view = await open_scratch(user, server, core)
    with view.area:
      view.show_cluster(10)
    choose(user, "scratch")
    ok = await until(core, lambda: 10 in view.panels and scratch.NAME in view.panels[10].views, 2)
    check("the subtab of two tabs in one page", ok and len(calls(core, "scratch_view")) == 2, calls(core, "scratch_view"))
    check("…each tab's search has its viewer", all(len(v) == 1 for v in kept.values()), kept)
    view.panels[11].close_view(scratch.NAME)
    await until(core, lambda: calls(core, "scratch_unview"), 2)
    check("daint's closed: daint's search left, the local tab's still shown", not kept[11] and len(kept[10]) == 1, kept)
    view.panels[10].close_view(scratch.NAME)
    await until(core, lambda: len(calls(core, "scratch_unview")) == 2, 2)
    check("…the local tab's closed too: no search shown", not kept[10] and not viewers, (kept, viewers))
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)
