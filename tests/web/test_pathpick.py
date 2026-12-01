"""The path picker in the web UI (NiceGUI's simulated browser; this machine as the end): the TUI's PickPathsScreen
(web/pathpick.py): the sources: the checkboxes mark files and folders, a click on a folder goes into it, a click on a
file toggles its mark, Choose the marked, Choose this folder, a pattern shows its matches and Choose the pattern,
Reload keeps the marks, Up, a path typed, the places; the destination: New folder… (made, shown to be writable, then
into it; a bad name, one that is there, one that cannot be made), Choose this folder; a bucket: listed by the app,
a folder made there shown though its listing does not have it. Listed with the END's connection (the app's side:
tests/ui/test_web_core_transferwizard.py)"""
import gc
import os

import pytest

from nicekit import emit
from transferkit import to_transfers, until, view_of, with_tabs

pytest.importorskip("nicegui")


def press(picker, label):
  from nicegui import ui
  emit(next(b for b in picker.dialog.descendants() if isinstance(b, ui.button) and b.text == label), "click", {})

def click_row(picker, key):
  emit(picker.table, "rowClick", [{}, {"key": key}, 0])

def tick(picker, key, on=True):
  """The checkbox of a row, as the browser says it"""
  row = next(r for r in picker.table.rows if r["key"] == key)
  emit(picker.table, "selection", {"added": on, "rows": [row], "keys": [key]})

def keys(picker):
  return [r["key"] for r in picker.table.rows]

async def opened(user, core, endpoint, start, multi, answers):
  """The picker opened by a page -> it"""
  from nicegui import background_tasks
  from slurp.web.pathpick import PathPicker, pick_paths
  view = view_of(user)
  before = {id(o) for o in gc.get_objects() if isinstance(o, PathPicker)}
  async def ask():
    answers.append(await pick_paths(view, endpoint, start, multi))
  background_tasks.create(ask(), name="pick", context=view.client)
  found = []
  await until(core, lambda: found.extend(o for o in gc.get_objects() if isinstance(o, PathPicker) and id(o) not in before) or found, 3)
  return found[0]

async def local_end(user, core):
  panel = await to_transfers(user, core)
  snapshot = await panel.need_endpoints("test")
  return next(e for e in snapshot["endpoints"] if e["id"] == "local")


def test_picking_the_sources(check, core, tmp_path, monkeypatch):
  from test_pages import simulate
  monkeypatch.setenv("HOME", str(tmp_path))
  work = tmp_path / "work"
  (work / "run42" / "deep").mkdir(parents=True)
  (work / "Alpha").mkdir()
  for name in ("a.h5", "b.h5", "notes.txt"):
    (work / name).write_bytes(b"12")
  with_tabs(core)
  async def scenario(user, server):
    from nicegui import ui
    core.server = server
    await user.open("/")
    end = await local_end(user, core)
    answers = []
    picker = await opened(user, core, end, str(work), True, answers)
    ok = await until(core, lambda: keys(picker) == ["..", "Alpha", "run42", "a.h5", "b.h5", "notes.txt"])
    check("the folder: .., the folders first, the files", ok, keys(picker))
    rows = {r["key"]: r for r in picker.table.rows}
    check("…a folder with its slash, a file with its size and when it changed", rows["run42"]["name"] == "run42/" and rows["run42"]["size"] == ""
          and rows["a.h5"]["size"] == "2 Bytes" and len(rows["a.h5"]["mtime"]) == 16, rows)
    labels = [e.text for e in picker.dialog.descendants() if isinstance(e, (ui.label, ui.button))]
    check("its title and controls (the sources: a pattern, Choose the marked; no New folder…)", "Choose what to copy from Local" in labels
          and all(b in labels for b in ("↑ Up", "↻ Reload", "Choose the pattern", "Cancel", "Choose the marked", "Choose this folder"))
          and "New folder…" not in labels, labels)
    check("the status: the folder, how many are marked, what a click does (no keys)", picker.status.text == f"{work} · 0 marked · the checkboxes mark, a click: into a folder",
          picker.status.text)
    check("nothing marked: Choose the marked waits; no pattern: Choose the pattern waits", not picker.marked_button.enabled and not picker.pattern_button.enabled)
    check("the list marks several, and .. has no mark", picker.table.props["selection"] == "multiple" and "props.row.key !== '..'" in picker.table.slots["body-selection"].template
          and "@click.stop" in picker.table.slots["body-selection"].template, picker.table.slots)
    click_row(picker, "a.h5")
    await until(core, lambda: picker.marked, 1)
    check("a click on a file marks it", picker.marked == {"a.h5"} and [r["key"] for r in picker.table.selected] == ["a.h5"]
          and picker.status.text.startswith(f"{work} · 1 marked") and picker.marked_button.enabled, (picker.marked, picker.status.text))
    tick(picker, "run42")
    check("a checkbox marks a folder too (a click on it would go into it)", picker.marked == {"a.h5", "run42"} and picker.path == str(work), picker.marked)
    click_row(picker, "a.h5")
    await until(core, lambda: picker.marked == {"run42"}, 1)
    check("a click on a marked file takes its mark", picker.marked == {"run42"})
    click_row(picker, "notes.txt")
    await until(core, lambda: "notes.txt" in picker.marked, 1)
    (work / "notes.txt").unlink()
    (work / "new.dat").write_bytes(b"1")
    press(picker, "↻ Reload")
    ok = await until(core, lambda: "new.dat" in keys(picker))
    check("Reload: the folder again (a file gone, a new one), the marks kept where their entries still are", ok and "notes.txt" not in keys(picker)
          and picker.marked == {"run42"} and [r["key"] for r in picker.table.selected] == ["run42"], (keys(picker), picker.marked))
    picker.pattern_field.value = "*.h5"
    check("a pattern: the list shows its matches (no ..), the status counts them", keys(picker) == ["a.h5", "b.h5"]
          and picker.status.text == f"{work}/*.h5: 2 matches (shown)" and picker.pattern_button.enabled, (keys(picker), picker.status.text))
    tick(picker, "b.h5")
    check("…a mark made meanwhile; one the pattern hides stays", picker.marked == {"run42", "b.h5"}, picker.marked)
    picker.pattern_field.value = ""
    click_row(picker, "run42")
    ok = await until(core, lambda: picker.path == str(work / "run42"))
    check("a click on a folder goes into it: the path field follows, the marks of the folder left are gone", ok and keys(picker) == ["..", "deep"]
          and picker.path_field.value == str(work / "run42") and picker.marked == set() and picker.table.selected == [], (picker.path, keys(picker)))
    click_row(picker, "..")
    ok = await until(core, lambda: picker.path == str(work))
    check(".. goes up", ok, picker.path)
    press(picker, "↑ Up")
    ok = await until(core, lambda: picker.path == str(tmp_path))
    check("Up too", ok and keys(picker) == ["..", "work"], (picker.path, keys(picker)))
    picker.path_field.value = "~/work/nope"
    emit(picker.path_field, "keydown.enter", {})
    ok = await until(core, lambda: "text-red-8" in picker.status.classes)
    check("a path typed that is not there: said in red, the folder shown stays", ok and picker.path == str(tmp_path) and picker.status.text, picker.status.text)
    picker.path_field.value = "~/work"
    emit(picker.path_field, "keydown.enter", {})
    ok = await until(core, lambda: picker.path == str(work))
    check("a path typed (~: your home): there", ok, picker.path)
    click_row(picker, "a.h5")
    await until(core, lambda: picker.marked == {"a.h5"}, 1)
    tick(picker, "Alpha")
    press(picker, "Choose the marked")
    ok = await until(core, lambda: answers)
    check("Choose the marked: their paths, sorted", ok and answers == [[str(work / "Alpha"), str(work / "a.h5")]] and picker.dialog.is_deleted, answers)
    picker = await opened(user, core, end, str(work), True, answers)
    await until(core, lambda: "a.h5" in keys(picker))
    picker.pattern_field.value = "*.h5"
    press(picker, "Choose the pattern")
    await until(core, lambda: len(answers) == 2)
    check("Choose the pattern: the pattern in the folder shown", answers[-1] == [str(work / "*.h5")], answers)
    picker = await opened(user, core, end, "", True, answers)
    ok = await until(core, lambda: picker.path == str(tmp_path) and "work" in keys(picker))
    check("without a folder to start in: the tab's home", ok, picker.path)
    await until(core, lambda: [b.text for b in picker.places.default_slot.children] != [])
    check("the places of the tab (its home at least)", [b.text for b in picker.places.default_slot.children][0] == "Home",
          [b.text for b in picker.places.default_slot.children])
    press(picker, "Choose this folder")
    await until(core, lambda: len(answers) == 3)
    check("Choose this folder: the folder shown is a source", answers[-1] == [str(tmp_path)], answers)
    picker = await opened(user, core, end, str(work), True, answers)
    press(picker, "Cancel")
    await until(core, lambda: len(answers) == 4)
    check("Cancel: nothing", answers[-1] is None, answers)
    check("every listing was asked of the end (the app's side lists it with that end's connection)",
          all(c[1] == "local" for c in core.calls if c[0] in ("wizard_list", "wizard_places", "wizard_end")), core.calls)
  simulate(core, scenario)


def test_picking_the_destination_and_a_new_folder(check, core, tmp_path, monkeypatch):
  from test_pages import simulate
  monkeypatch.setenv("HOME", str(tmp_path))
  work = tmp_path / "work"
  (work / "there").mkdir(parents=True)
  (work / "locked").mkdir()
  (work / "a.h5").write_bytes(b"12")
  with_tabs(core)
  async def scenario(user, server):
    from nicegui import ui
    core.server = server
    await user.open("/")
    end = await local_end(user, core)
    answers = []
    picker = await opened(user, core, end, str(work), False, answers)
    await until(core, lambda: "there" in keys(picker))
    labels = [e.text for e in picker.dialog.descendants() if isinstance(e, (ui.label, ui.button))]
    check("the destination's picker: its title, New folder…, Choose this folder; no pattern, no marks", "Choose the destination folder on Local" in labels
          and "New folder…" in labels and "Choose this folder" in labels and "Choose the marked" not in labels and "Choose the pattern" not in labels
          and picker.table.props["selection"] == "none" and picker.pattern_field is None, labels)
    check("its status", picker.status.text == f"{work} · a click: into a folder", picker.status.text)
    click_row(picker, "a.h5")
    await until(core, lambda: False, 0.2)
    check("a click on a file does nothing there", picker.path == str(work) and picker.marked == set())
    check("the row of the new folder waits for New folder…", not picker.new_row.visible)
    press(picker, "New folder…")
    check("New folder…: a field for its name, Create and Cancel", picker.new_row.visible)
    for bad in ("", "a/b", ".."):
      picker.new_name.value = bad
      press(picker, "Create")
      await until(core, lambda: picker.status.text == "a folder's name: no / in it, not . or ..", 1)
      check(f"a name that is none ({bad!r}): said, nothing made", picker.status.text == "a folder's name: no / in it, not . or .." and picker.new_row.visible
            and not any(c[0] == "wizard_mkdir" for c in core.calls), picker.status.text)
    picker.new_name.value = "there"
    emit(picker.new_name, "keydown.enter", {})
    ok = await until(core, lambda: picker.path == str(work / "there"))
    check("one that is there already: into it, nothing made", ok and not picker.new_row.visible and not any(c[0] == "wizard_mkdir" for c in core.calls), picker.path)
    press(picker, "New folder…")
    picker.new_name.value = "run 43"
    press(picker, "Create")
    ok = await until(core, lambda: picker.path == str(work / "there" / "run 43"))
    check("a new one: made in the folder shown, and into it", ok and os.path.isdir(work / "there" / "run 43") and os.listdir(work / "there" / "run 43") == []
          and not picker.new_row.visible and picker.new_name.value == "", picker.path)
    await user.should_see(f"{work / 'there' / 'run 43'} created, and can be written")
    os.chmod(work / "locked", 0o500)
    picker.path_field.value = str(work / "locked")
    emit(picker.path_field, "keydown.enter", {})
    await until(core, lambda: picker.path == str(work / "locked"))
    press(picker, "New folder…")
    picker.new_name.value = "inner"
    press(picker, "Create")
    ok = await until(core, lambda: picker.status.text.startswith("not created: "))
    os.chmod(work / "locked", 0o700)
    check("one that cannot be made: why, in red; the row stays, the folder shown too", ok and "text-red-8" in picker.status.classes and picker.new_row.visible
          and picker.path == str(work / "locked"), picker.status.text)
    await user.should_see(f"{work / 'locked' / 'inner'} not created")
    press(picker, "Choose this folder")
    await until(core, lambda: answers)
    check("Choose this folder: the folder shown", answers == [[str(work / "locked")]], answers)
  simulate(core, scenario)


def test_a_bucket_is_listed_by_the_app(check, core, monkeypatch):
  from test_pages import simulate
  with_tabs(core)
  listed, made = [], []
  async def wizard_list(eid, path, abort=None):
    listed.append((eid, path))
    if path == "/gone":
      return None, None, "the bucket has no such folder"
    return path, [{"name": "in", "dir": True, "size": 0, "mtime": 0.0}, {"name": "x.dat", "dir": False, "size": 2048, "mtime": 0.0}] if path in ("/", "/~/") else [], ""
  async def wizard_mkdir(eid, path, abort=None):
    made.append((eid, path))
    return "", "S3 keeps no empty folders: it is there once something is copied into it"
  monkeypatch.setattr(core, "wizard_list", wizard_list, raising=False)
  monkeypatch.setattr(core, "wizard_mkdir", wizard_mkdir, raising=False)
  bucket = {"id": "b1", "name": "bucket", "kind": "s3", "is_tab": False, "uid": None, "state": "connected", "words": "", "connected": True}
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await to_transfers(user, core)
    answers = []
    picker = await opened(user, core, bucket, "", False, answers)
    ok = await until(core, lambda: keys(picker) == ["..", "in", "x.dat"])
    check("an end that is no tab, without a folder to start in: its top as its engine names it (/~/); no tab is asked for a home or places",
          ok and picker.path == "/~/" and listed == [("b1", "/~/")] and not any(c[0] in ("wizard_end", "wizard_places") for c in core.calls), (picker.path, listed, core.calls))
    picker.path_field.value = ""
    emit(picker.path_field, "keydown.enter", {})
    await until(core, lambda: len(listed) == 2)
    check("its path field: as typed (no home of a tab)", listed[-1] == ("b1", "/~/"), listed)
    picker.path_field.value = "/"
    emit(picker.path_field, "keydown.enter", {})
    await until(core, lambda: picker.path == "/")
    check("its root: no ..", keys(picker) == ["in", "x.dat"], keys(picker))
    press(picker, "New folder…")
    picker.new_name.value = "fresh"
    press(picker, "Create")
    ok = await until(core, lambda: picker.path == "/fresh")
    check("New folder… there: made by the app on that end, and into it", ok and made == [("b1", "/fresh")], (picker.path, made))
    await user.should_see("/fresh created, and can be written (S3 keeps no empty folders: it is there once something is copied into it)")
    press(picker, "↑ Up")
    ok = await until(core, lambda: picker.path == "/" and "fresh" in keys(picker))
    check("…shown in its folder though the listing does not have it (S3 keeps no empty folders)", ok and keys(picker) == ["fresh", "in", "x.dat"], keys(picker))
    picker.path_field.value = "/gone"
    emit(picker.path_field, "keydown.enter", {})
    ok = await until(core, lambda: picker.status.text == "the bucket has no such folder")
    check("what its engine says when it cannot list: in red, the folder shown stays", ok and picker.path == "/" and "text-red-8" in picker.status.classes, picker.status.text)
  simulate(core, scenario)
