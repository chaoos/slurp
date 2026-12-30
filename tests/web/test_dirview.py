"""A directory in the web UI (NiceGUI's simulated browser; a local tab, its work on this machine): the TUI's directory
window (web/dirview.py): the listing (../ first, directories first, sorted by a click on a header), its status line,
hidden files, the search here and in the subdirectories, following, a directory entered in the same subtab (Back
returns), a file opened in its view, a path typed, a place, Shell here, Download; Open a directory… of the tab's panel
(a new subtab each time; a tab not connected: said so)"""
import asyncio
import gc
import os

import pytest

from nicekit import back, disconnect, emit

pytest.importorskip("nicegui")

from slurp.cluster import remote  # noqa: E402
from slurp.state import ClusterState  # noqa: E402


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def names(view):
  return ["".join(p["t"] for p in r["name"]) for r in view.table.rows]


def status(view):
  from nicegui import ui
  return "".join(e.text for e in view.status.descendants() if isinstance(e, ui.label))


@pytest.fixture
def tree(tmp_path):
  d = tmp_path / "work"
  (d / "run" / "deep").mkdir(parents=True)
  (d / "alpha").mkdir()
  (d / "b.out").write_text("x" * 500)
  (d / "a.out").write_text("x" * 5)
  (d / "notes.md").write_text("# notes\n")
  (d / ".hidden").write_text("h")
  (d / "run" / "step.out").write_text("1/2\n")
  (d / "run" / "deep" / "last.out").write_text("2/2\n")
  return d


@pytest.fixture
def local(core, tree):
  core.rows[0] = dict(core.rows[0], in_tui=True)
  cluster = ClusterState("Local")
  cluster.places = [("Home", str(tree)), ("Scratch", str(tree / "run"))] # (looked up already: kept with the tab)
  core.clusters[10] = cluster
  return cluster


def press(user, label):
  """A click on the button with exactly that label"""
  from nicegui import ui
  emit(next(b for b in user.find(ui.button).elements if b.text == label), "click", {})


def panel_of():
  from slurp.web.view import TabPanel
  return next(o for o in gc.get_objects() if isinstance(o, TabPanel) and not o.box.is_deleted)


def dir_views():
  from slurp.web.dirview import DirView
  return [o for o in gc.get_objects() if isinstance(o, DirView) and o.alive()]


def test_the_listing(check, core, local, tree, monkeypatch):
  from slurp.web import files as web_files
  monkeypatch.setenv("HOME", str(tree)) # (the local tab's home: where a relative path is)
  opened = []
  monkeypatch.setattr(web_files, "open_path", lambda panel, path, then=None, **how: opened.append((path, how)))
  async def scenario(user, server):
    from slurp.web.dirview import DirView
    await user.open("/")
    await user.should_see("Jobs")
    panel = panel_of()
    panel.open_view("dir 1", lambda box: DirView(panel, box, str(tree), crumbs=["Local"]), label="work")
    view = panel.views["dir 1"][2]
    ok = await until(lambda: len(view.table.rows) == 7)
    check("../ first, the directories, then the files by name (hidden ones too, at first)",
          ok and names(view) == ["../", "alpha/", "run/", ".hidden", "a.out", "b.out", "notes.md"], names(view))
    row = view.table.rows[5]
    check("a file's row: its size, time, permissions, owner, what you cannot do (nothing), a Download", row["size"][0]["t"] == "500 Bytes"
          and row["mode"][0]["t"].startswith("-rw") and ":" in row["owner"][0]["t"] and row["you"] == [] and row["file"], row)
    check("the status line: n of m entries, the directory's mode and owner", status(view).startswith("6 of 6 entries · drwx"), status(view))
    from nicegui import ui
    check("…its places as buttons next to the path", [b.text for b in view.places_box.descendants() if isinstance(b, ui.button)] == ["Home", "Scratch"])
    emit(view.table, "sort", "size")
    check("a click on Size: by size, largest first, directories first", names(view)[1:3] in (["alpha/", "run/"], ["run/", "alpha/"])
          and names(view)[3:] == ["b.out", "notes.md", "a.out", ".hidden"], names(view))
    emit(view.table, "sort", "size")
    check("…again: smallest first", names(view)[3:] == [".hidden", "a.out", "notes.md", "b.out"], names(view))
    emit(view.table, "sort", "name")
    view.hidden_box.set_value(False)
    check("Hidden files off: no .hidden", ".hidden" not in names(view) and status(view).startswith("5 of 6 entries"), status(view))
    view.search.set_value("*.out")
    check("the search: only the names that match, said in the status", names(view) == ["../", "a.out", "b.out"]
          and "search '*.out'" in status(view), (names(view), status(view)))
    view.recursive.set_value(True)
    ok = await until(lambda: view.searching is None and view.results is not None and len(view.table.rows) == 4)
    check("Subdirectories: also the matches below, by their path, without ../",
          ok and sorted(names(view)) == ["a.out", "b.out", "run/deep/last.out", "run/step.out"], names(view))
    check("…its status: how many found", status(view) == "4 found for '*.out' here and in the subdirectories", status(view))
    emit(view.table, "rowClick", [{}, {"key": "run/deep/last.out"}, 0])
    check("a click on a file found: it opens in its view, with where it was opened from", opened and opened[-1][0] == str(tree / "run" / "deep" / "last.out")
          and opened[-1][1]["crumbs"] == ["Local", f"{tree}/"], opened)
    view.recursive.set_value(False)
    view.search.set_value("")
    check("the search off: the listing again", len(view.table.rows) == 6, names(view))
    emit(view.table, "rowClick", [{}, {"key": "run"}, 1])
    ok = await until(lambda: "step.out" in names(view))
    check("a click on a directory: entered in the same subtab, with Back", ok and view.path == str(tree / "run") and view.back_button.visible
          and view.path_field.value == str(tree / "run") and set(panel.views) == {"dir 1"}, (view.path, list(panel.views)))
    check("…as the TUI's: a new directory with its defaults (hidden files shown, by name)", view.hidden_box.value and view.sort == ("name", False))
    view.back()
    ok = await until(lambda: "b.out" in names(view))
    check("Back: where it was, as it was left (no hidden files)", ok and view.path == str(tree) and not view.back_button.visible
          and not view.hidden_box.value, (view.path, names(view)))
    view.path_field.set_value("run/deep")
    emit(view.path_field, "keydown.enter", {})
    ok = await until(lambda: view.path == str(tree / "run" / "deep") and "last.out" in names(view))
    check("a path typed (relative: in the home): gone there", ok, view.path)
    view.path_field.set_value(str(tree / "notes.md"))
    emit(view.path_field, "keydown.enter", {})
    ok = await until(lambda: opened[-1][0] == str(tree / "notes.md"))
    check("…a file typed: opened in its view, the directory stays", ok and view.path == str(tree / "run" / "deep"), opened[-1])
    emit(next(b for b in view.places_box.descendants() if getattr(b, "text", "") == "Scratch"), "click", {})
    ok = await until(lambda: view.path == str(tree / "run"))
    check("a place: gone there", ok, view.path)
    view.follow_box.set_value(True)
    (tree / "run" / "new.log").write_text("new")
    ok = await until(lambda: "new.log" in names(view), 5)
    check("Follow: listed again every 2 s (a new file shows), said in the status", ok and status(view).endswith(" · following"), status(view))
    was = disconnect(user.client)
    (tree / "run" / "newer.log").write_text("newer")
    await asyncio.sleep(2.4)
    check("…not while its page is away", "newer.log" not in names(view), names(view))
    await back(user.client, was)
    ok = await until(lambda: "newer.log" in names(view), 5)
    check("…it is back: listed again", ok, names(view))
  from test_pages import simulate
  simulate(core, scenario)


def test_what_you_cannot_do(check, core, local, tree):
  if os.geteuid() == 0:
    pytest.skip("root may read and write everything")
  closed, readonly = tree / "closed", tree / "readonly"
  closed.mkdir()
  readonly.mkdir()
  (readonly / "f").write_text("x")
  os.chmod(closed, 0)
  os.chmod(readonly, 0o555)
  async def scenario(user, server):
    from slurp.web.dirview import DirView
    await user.open("/")
    await user.should_see("Jobs")
    panel = panel_of()
    panel.open_view("dir 1", lambda box: DirView(panel, box, str(tree)), label="work")
    view = panel.views["dir 1"][2]
    await until(lambda: "closed/" in names(view))
    row = next(r for r in view.table.rows if r["key"] == "closed")
    check("a directory you cannot read: no read, no write (as the TUI marks them)", [p["t"] for p in row["you"]] == ["no read", " ", "no write"]
          and "text-red-8" in row["you"][0]["c"], row["you"])
    panel.open_view("dir 2", lambda box: DirView(panel, box, str(readonly)), label="readonly")
    view2 = panel.views["dir 2"][2]
    ok = await until(lambda: "read-only for you" in status(view2))
    check("a directory read-only for you: said in the status", ok, status(view2))
    panel.open_view("dir 3", lambda box: DirView(panel, box, str(closed)), label="closed")
    view3 = panel.views["dir 3"][2]
    ok = await until(lambda: "you cannot list this directory" in status(view3))
    check("…one you cannot list: said so", ok, status(view3))
  from test_pages import simulate
  try:
    simulate(core, scenario)
  finally:
    os.chmod(closed, 0o700)
    os.chmod(readonly, 0o755)


def test_shell_here_and_download(check, core, local, tree, monkeypatch):
  from slurp.web import shells
  started = []
  async def open_in(panel, args, title):
    started.append((args, title))
  monkeypatch.setattr(shells, "open_in", open_in)
  (tree / "data ü.bin").write_bytes(bytes(range(256)) * 4000)
  async def scenario(user, server):
    from slurp.web.dirview import DirView
    await user.open("/")
    await user.should_see("Jobs")
    panel = panel_of()
    panel.open_view("dir 1", lambda box: DirView(panel, box, str(tree / "run")), label="run")
    view = panel.views["dir 1"][2]
    await until(lambda: "step.out" in names(view))
    user.find("Shell here").click()
    ok = await until(lambda: started)
    check("Shell here: a browser shell started in the directory, named by it", ok and started[0][0][-1] == str(tree / "run")
          and started[0][1] == "shell in run on the machine slurp runs on", started)
    view.go(str(tree))
    await until(lambda: "data ü.bin" in names(view))
    check("no Download for a directory", not next(r for r in view.table.rows if r["key"] == "run")["file"])
    emit(view.table, "download", "data ü.bin")
    response = await user.download.next(timeout=3)
    check("Download: the file, whole, as an attachment with its name (RFC 5987), its length, kept nowhere",
          response.status_code == 200 and response.content == bytes(range(256)) * 4000
          and response.headers["content-disposition"] == "attachment; filename=\"data _.bin\"; filename*=UTF-8''data%20%C3%BC.bin"
          and response.headers["content-length"] == str(256 * 4000) and response.headers["cache-control"] == "no-store",
          (response.status_code, dict(response.headers)))
    await user.should_see("downloading data ü.bin (1.0 MB)")
    (tree / "gone").write_text("x")
    view.reload()
    await until(lambda: "gone" in names(view))
    os.remove(tree / "gone")
    emit(view.table, "download", "gone")
    await user.should_see(f"cannot download {tree}/gone: no such file", retries=20)
    check("a file gone meanwhile: said so, no download", len(user.download.http_responses) == 1)
  from test_pages import simulate
  simulate(core, scenario)


def test_open_a_directory(check, core, local, tree, monkeypatch):
  from nicegui import ui
  from slurp.files import home_of
  home = home_of(local)
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("Jobs")
    panel = panel_of()
    user.find(kind=ui.button, content="Open a directory…").click()
    await user.should_see("Open a directory on Local", retries=20)
    await user.should_see("Scratch")
    items = [t for e in sorted(user.find(ui.item).elements, key=lambda e: e.id) # (a set has no order: as they were made)
             for t in [c.text for c in e.descendants() if getattr(c, "text", "") in ("Home", "Scratch")]]
    check("the places of the tab: home first", items[:2] == ["Home", "Scratch"], items)
    item = next(e for e in user.find(ui.item).elements if any(getattr(c, "text", "") == "Scratch" for c in e.descendants()))
    emit(item, "click", {})
    ok = await until(lambda: "dir 1" in panel.views)
    check("a place chosen: a new subtab with it", ok and panel.views["dir 1"][2].path == str(tree / "run"), list(panel.views))
    user.find(kind=ui.button, content="Open a directory…").click()
    await user.should_see("Open a directory on Local", retries=20)
    field = next(e for e in user.find(ui.input).elements if (e.props.get("placeholder") or "").startswith("or a path"))
    field.set_value(str(tree / "run"))
    press(user, "Open")
    ok = await until(lambda: "dir 2" in panel.views)
    check("the same directory again: another subtab (each time a new one)", ok and panel.views["dir 2"][2].path == str(tree / "run"), list(panel.views))
    user.find(kind=ui.button, content="Open a directory…").click()
    await user.should_see("Open a directory on Local", retries=20)
    press(user, "Open")
    ok = await until(lambda: "dir 3" in panel.views)
    check("nothing typed: home (the default)", ok and panel.views["dir 3"][2].path == os.path.normpath(home), list(panel.views))
    user.find(kind=ui.button, content="Open a directory…").click()
    await user.should_see("Open a directory on Local", retries=20)
    field = next(e for e in user.find(ui.input).elements if (e.props.get("placeholder") or "").startswith("or a path"))
    field.set_value(str(tree / "a.out"))
    emit(field, "keydown.enter", {})
    await user.should_see(f"{tree}/a.out is not a directory", retries=20)
    check("a file typed: said so, no subtab", "dir 4" not in panel.views)
    def no_answer(path):
      raise OSError(f"cannot look at {path} on box: no answer from box within 60 s")
    monkeypatch.setattr(remote, "fs_kind", no_answer)
    user.find(kind=ui.button, content="Open a directory…").click()
    await user.should_see("Open a directory on Local", retries=20)
    field = next(e for e in user.find(ui.input).elements if (e.props.get("placeholder") or "").startswith("or a path"))
    field.set_value(str(tree / "run"))
    emit(field, "keydown.enter", {})
    await user.should_see(f"opening {tree}/run failed: cannot look at {tree}/run on box: no answer from box within 60 s", retries=20)
    check("the cluster gives no answer: that (it said that the directory does not exist)", "dir 4" not in panel.views)
  from test_pages import simulate
  simulate(core, scenario)


def test_open_a_directory_not_connected(check, core):
  from nicegui import ui
  core.rows[1], core.rows[2] = dict(core.rows[1], in_tui=False), dict(core.rows[2], in_tui=True)
  core.clusters[12] = ClusterState("jureca", destination="jureca")
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("Jobs")
    user.find(kind=ui.button, content="Open a directory…").click()
    await user.should_see("jureca: log in first")
  from test_pages import simulate
  simulate(core, scenario)


def test_a_search_ends_with_its_subtab(check, core, local, tree, monkeypatch):
  """A search of the subdirectories stops when its subtab closes (it ran on, a batch per round trip on the login node,
  until the whole tree was walked)"""
  import time
  from slurp.cluster import listing
  batches = []
  def search_batch(dirs, text): # (a tree without end, a batch at a time)
    batches.append(dirs)
    time.sleep(0.05)
    return [], [f"{d}/sub" for d in dirs]
  monkeypatch.setattr(listing, "search_batch", search_batch)
  async def scenario(user, server):
    from slurp.web.dirview import DirView
    await user.open("/")
    await user.should_see("Jobs")
    panel = panel_of()
    panel.open_view("dir 1", lambda box: DirView(panel, box, str(tree), crumbs=["Local"]), label="work")
    view = panel.views["dir 1"][2]
    await until(lambda: len(view.table.rows) == 7)
    view.search.set_value("*.never")
    view.recursive.set_value(True)
    ok = await until(lambda: len(batches) >= 3)
    panel.close_view("dir 1")
    await asyncio.sleep(0.3)
    after = len(batches)
    await asyncio.sleep(0.5)
    check("searching, then its subtab closed: the search stops", ok and len(batches) <= after + 1, (after, len(batches)))
  from test_pages import simulate
  simulate(core, scenario)
