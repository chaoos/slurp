"""An HDF5 file in a browser (web/h5view.py, web/h5tree.py; NiceGUI's simulated browser): opened from the files (the
directory's view opens it: web/files.py), the line of the file, the tree (the root's members, a group's listed only when
it is first expanded and only its members sent, the members not listed, a group that cannot be listed), an item's
description, a scalar, a string named *.md rendered, a dataset's page with the paging buttons (not past the end) and
the selection (a bad one red, kept per dataset), a compound dataset, an external link (its file in a subtab of its
own; one that is not there said), Reload, what failed said; without h5py: h5dump -H's text in the pager (run again
with the tab's connection), or why not; the file closed with its subtab and with its page, also while it is read; two
browsers with a file each; one question at a time, what a newer click replaced not asked. Against the fake core
answering from real files with the app's reading (h5kit.Reader)."""
import asyncio
import logging
import os

import pytest

from categorykit import opened, until, with_categories
from endpointkit import button, text_of
from h5kit import Reader, calls, h5_file
from nicekit import emit
from test_tabs_together import second_browser
from weblinkkit import notes

pytest.importorskip("nicegui")
pytest.importorskip("h5py")

from slurp import h5view as HV  # noqa: E402
from slurp.web import files, h5tree  # noqa: E402


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

def item(path, kind, extra="", **more):
  name = path.rsplit("/", 1)[1]
  return {"path": path, "name": name, "kind": kind, "label": HV.h5_label(name, kind, extra), **more}

def sent(monkeypatch):
  """What the page sends the tree after it was made: [("members", key, children) | ("failed", key)]"""
  out = []
  monkeypatch.setattr(h5tree.H5Tree, "members", lambda self, key, children: out.append(("members", key, children)))
  monkeypatch.setattr(h5tree.H5Tree, "failed", lambda self, key: out.append(("failed", key)))
  return out

async def open_h5(core, view, path, start="/", uid=11):
  """The file's view opened in the page, as the directory's view opens it -> (panel, the view), once it shows"""
  with view.area:
    panel = view.show_cluster(uid)
    files.show(panel, "hdf5", path, start=start)
  h5v = panel.views[files.key_of(path)][2]
  await until(core, lambda: h5v.tree is not None and "reading …" not in text_of(h5v.info) or h5v.pager is not None
              or "cannot open" in h5v.status.text or not h5v.box.default_slot.children[0:1], 3)
  return panel, h5v

def ids(nodes):
  return [n["id"] for n in nodes]

def root(h5v):
  return h5v.tree.props["nodes"][0]

def child(nodes, key):
  return next(n for n in nodes if n["id"] == key)

def info(h5v):
  return text_of(h5v.info)

def page_line(h5v):
  return text_of(h5v.page_status)

def enabled(h5v):
  return {label: b.enabled for label, b in h5v.paging_buttons.items()}

async def pick(core, h5v, key):
  n = len(core.calls)
  emit(h5v.tree, "pick", {"key": key})
  await until(core, lambda: len(core.calls) > n and "reading …" not in info(h5v) and "reading …" not in page_line(h5v), 3)

async def press(core, h5v, label):
  n = len(core.calls)
  emit(h5v.paging_buttons[label], "click", {})
  await until(core, lambda: len(core.calls) > n and "reading …" not in page_line(h5v), 3)


def test_the_tree_an_item_and_a_page(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  path = h5_file(tmp_path / "data.h5")
  reader = Reader(core)
  out = sent(monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel, h5v = await open_h5(core, view, path)
    check("opened in a subtab of the tab's, labelled with the file's name, the file opened by the app for this view",
          panel.subtabs.value == files.key_of(path) and panel.views[files.key_of(path)][0].props["label"] == "data.h5"
          and calls(core, "h5_open") == [(11, path, (user.client.id, f"hdf5 {path} /"), "/")], calls(core, "h5_open"))
    check("…the line of the file (its size, Reload)", h5v.status.text == HV.status_text(path, os.path.getsize(path), web=True)
          and "reload it (e.g. while a job writes it)" in h5v.status.text, h5v.status.text)
    top = root(h5v)
    check("the tree: the file's name, its members as the terminal labels them (a group as name/, a dataset with its shape)",
          top["label"] == "data.h5" and ids(top["children"]) == ["/gone", "/notes.md", "/one", "/other", "/results"]
          and child(top["children"], "/results")["parts"][0] == {"t": "results/", "c": "text-blue-8 text-weight-bold"}
          and child(top["children"], "/one")["label"] == "one  scalar int64", top["children"])
    check("…a group not listed yet: listed when expanded (lazy), the root open and chosen", child(top["children"], "/results").get("lazy") is True
          and "children" not in child(top["children"], "/results") and h5v.tree.props["expanded"] == ["/"] and h5v.tree.props["selected"] == "/")
    check("…the root shown: its description", "group with 5 members" in info(h5v) and calls(core, "h5_show") == [(7, "/", "group", "", 0, 0)], info(h5v))
    check("…what a phone shows: the tree and the group under it, no way back needed", h5v.panes.shows == "both" and not h5v.panes.button.visible, h5v.panes.shows)
    check("no group listed but those it opened with", calls(core, "h5_list") == [] and out == [])
    emit(h5v.tree, "load", {"key": "/results"})
    await until(core, lambda: out, 2)
    check("a group expanded: listed (only it), its members sent to the tree (only its)", calls(core, "h5_list") == [(7, ["/results"])]
          and [(k, ids(c)) for _, k, c in out] == [("/results", ["/results/big", "/results/table"])], out)
    await pick(core, h5v, "/results/big")
    check("a dataset clicked: its description", "dataset  300 × 60  int64" in info(h5v) and "contiguous" in info(h5v), info(h5v))
    check("…its first page: 200 rows × 50 columns at most, the row numbers before them", len(h5v.table.rows) == 200 and len(h5v.table.columns) == 51
          and h5v.table.rows[0]["_row"] == "0" and h5v.table.rows[0]["c1"] == "1" and h5v.table.columns[-1]["label"] == "49", h5v.table.columns[-1])
    check("…the page's line names the buttons (the terminal's: its keys)", page_line(h5v) ==
          "rows 0–199 (200 of 300, Rows ↑ ↓: page) · columns 0–49 (50 of 60, Cols ← →: page)", page_line(h5v))
    check("…the selection field, the paging: only what moves the page on", h5v.selection_row.visible and h5v.paging.visible
          and enabled(h5v) == {"Rows ↑": False, "Rows ↓": True, "Cols ←": False, "Cols →": True}, enabled(h5v))
    back = button(h5v.box, "Contents")
    check("…a phone shows it in the tree's place, with a way back", h5v.panes.shows == "doc" and back.visible and "slurp-narrow" in back.classes, h5v.panes.shows)
    emit(back, "click", {})
    n = len(core.calls)
    check("…Contents: the tree again", h5v.panes.shows == "list" and not back.visible, h5v.panes.shows)
    emit(h5v.tree, "pick", {"key": "/results/big"})
    await until(core, lambda: h5v.panes.shows == "doc", 2)
    check("…the same dataset again: it is shown, not asked for", h5v.panes.shows == "doc" and len(core.calls) == n, (h5v.panes.shows, core.calls[n:]))
    emit(back, "click", {})
    await pick(core, h5v, "/results")
    check("…a group: under the tree", h5v.panes.shows == "both", h5v.panes.shows)
    await pick(core, h5v, "/results/big")
    await press(core, h5v, "Rows ↓")
    check("Rows ↓: the next 200 rows (the last 100)", calls(core, "h5_page")[-1] == (7, "/results/big", "", 200, 0)
          and len(h5v.table.rows) == 100 and h5v.table.rows[0]["_row"] == "200" and h5v.table.rows[-1]["_row"] == "299"
          and enabled(h5v) == {"Rows ↑": True, "Rows ↓": False, "Cols ←": False, "Cols →": True}, (calls(core, "h5_page"), enabled(h5v)))
    n = len(calls(core, "h5_page"))
    emit(h5v.paging_buttons["Rows ↓"], "click", {})
    await until(core, lambda: False, 0.3)
    check("…not past the end (nothing asked)", len(calls(core, "h5_page")) == n)
    await press(core, h5v, "Cols →")
    check("Cols →: the next 50 columns (the last 10)", calls(core, "h5_page")[-1] == (7, "/results/big", "", 200, 50)
          and [c["label"] for c in h5v.table.columns[1:]] == [str(i) for i in range(50, 60)] and h5v.table.rows[0]["c0"] == str(200 * 60 + 50)
          and enabled(h5v) == {"Rows ↑": True, "Rows ↓": False, "Cols ←": True, "Cols →": False}, enabled(h5v))
    await press(core, h5v, "Rows ↑")
    check("Rows ↑: back", calls(core, "h5_page")[-1] == (7, "/results/big", "", 0, 50))
    check("the status line follows what was read", h5v.status.text == HV.status_text(path, os.path.getsize(path), web=True))
    check("the view's ?", any(e.props.get("data-testid") == "help-H5Screen" for e in h5v.box.descendants()))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  try:
    simulate(core, scenario)
  finally:
    reader.close_all()


def test_selection_scalar_markdown_compound(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  path = h5_file(tmp_path / "data.h5")
  reader = Reader(core)
  sent(monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    _, h5v = await open_h5(core, view, path, start="/results/big")
    check("opened at a dataset (start): the groups on the way listed and open, it chosen and shown", h5v.tree.props["selected"] == "/results/big"
          and h5v.tree.props["expanded"] == ["/", "/results"] and ids(child(root(h5v)["children"], "/results")["children"]) == ["/results/big", "/results/table"]
          and len(h5v.table.rows) == 200, h5v.tree.props["expanded"])
    h5v.selection.value = "[5, :]"
    n = len(core.calls)
    emit(h5v.selection, "keydown.enter", {})
    await until(core, lambda: len(core.calls) > n and "reading …" not in page_line(h5v), 3)
    check("a selection, Enter: the page of what it selects, from its start", calls(core, "h5_page")[-1] == (7, "/results/big", "[5, :]", 0, 0)
          and [c["label"] for c in h5v.table.columns] == ["", "value"] and len(h5v.table.rows) == 60 and h5v.table.rows[0]["c0"] == "300"
          and page_line(h5v) == "rows 0–59 (60 of 60)", (page_line(h5v), h5v.table.columns))
    h5v.selection.value = "[1, 2, 3]"
    n = len(core.calls)
    emit(button(h5v.selection_row, "Apply"), "click", {})
    await until(core, lambda: len(core.calls) > n and "reading …" not in page_line(h5v), 3)
    check("…Apply; a bad one: said in red, no table", page_line(h5v) == "the dataset has 2 dimensions, not 3"
          and h5v.page_status.default_slot.children[0].classes == ["text-red-8"] and not h5v.table_box.default_slot.children
          and not any(enabled(h5v).values()), page_line(h5v))
    await pick(core, h5v, "/one")
    check("a scalar: its value in its description, no table, no selection, no paging", "value: 42" in info(h5v)
          and not h5v.selection_row.visible and not h5v.paging.visible and not h5v.table_box.default_slot.children, info(h5v))
    await pick(core, h5v, "/results/big")
    check("…the dataset again: its selection kept (as the terminal)", h5v.selection.value == "[1, 2, 3]"
          and calls(core, "h5_show")[-1] == (7, "/results/big", "dataset", "[1, 2, 3]", 0, 0))
    await pick(core, h5v, "/notes.md")
    await until(core, lambda: h5v.doc.visible, 2)
    html = h5v.doc.props.get("innerHTML", "")
    check("a string named *.md: rendered", h5v.doc.visible and "<h1>Run notes</h1>" in html and "<strong>fine</strong>" in html, html)
    check("…sanitized in the browser; its links never take the page away (web addresses in a new browser tab)", h5v.doc.props.get("sanitize") is True
          and "preventDefault" in str(h5v.doc._event_listeners) and "emit(" not in str(h5v.doc._event_listeners))
    await pick(core, h5v, "/results/table")
    check("a compound dataset: a column per field", [c["label"] for c in h5v.table.columns] == ["", "step", "energy"] and len(h5v.table.rows) == 10
          and h5v.table.rows[3] == {"_row": "3", "c0": "3", "c1": "1.5"} and not h5v.doc.visible, h5v.table.rows[3])
    check("nothing raised", errors(caplog) == [], errors(caplog))
  try:
    simulate(core, scenario)
  finally:
    reader.close_all()


def test_an_external_link(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  path = h5_file(tmp_path / "data.h5")
  other = str(tmp_path / "other.h5")
  reader = Reader(core)
  sent(monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel, h5v = await open_h5(core, view, path)
    emit(h5v.tree, "pick", {"key": "/other"})
    key = f"{files.key_of(other)} /x"
    await until(core, lambda: getattr(panel.views.get(key, (0, 0, None))[2], "tree", None) is not None, 3)
    check("an external link clicked: what it is ('a click opens it'), the app looks for its file", info(h5v) ==
          f"/other\nexternal link to /x in {other}\na click opens it" and calls(core, "h5_link") == [(11, path, "other.h5")], info(h5v))
    linked = panel.views[key][2] if key in panel.views else None
    check("…its file in a subtab of its own, at the link's target (shown)", linked is not None and panel.subtabs.value == key
          and panel.views[key][0].props["label"] == "other.h5" and calls(core, "h5_open")[-1] == (11, other, (user.client.id, f"hdf5 {other} /x"), "/x")
          and linked.tree.props["selected"] == "/x" and calls(core, "h5_show")[-1] == (8, "/x", "dataset", "", 0, 0), calls(core, "h5_open"))
    panel.subtabs.set_value(files.key_of(path))
    panel.show_subtab(files.key_of(path))
    emit(h5v.tree, "pick", {"key": "/other"})
    await until(core, lambda: panel.subtabs.value == key, 2)
    check("…clicked again: its subtab shown again (one per link target)", panel.subtabs.value == key and len(calls(core, "h5_open")) == 2)
    emit(h5v.tree, "pick", {"key": "/gone"})
    gone = f"{tmp_path}/gone.h5 of the external link does not exist or is no HDF5 file"
    await until(core, lambda: gone in notes(user), 2)
    check("a link to a file that is not there: said, no subtab", gone in notes(user) and len(panel.views) == 2, notes(user))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  try:
    simulate(core, scenario)
  finally:
    reader.close_all()


def test_reload(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  path = h5_file(tmp_path / "data.h5")
  reader = Reader(core)
  out = sent(monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    _, h5v = await open_h5(core, view, path)
    emit(h5v.tree, "load", {"key": "/results"})
    await until(core, lambda: out, 2)
    emit(h5v.tree, "expanded", {"keys": ["/", "/results"]})
    await pick(core, h5v, "/results/big")
    await press(core, h5v, "Rows ↓")
    old = h5v.tree
    import h5py
    reader.files[7][1].close() # (a job writes it meanwhile: h5py of one process opens it once)
    with h5py.File(path, "a") as f:
      f["results/new"] = 1
    n = len(core.calls)
    emit(button(h5v.box, "Reload"), "click", {})
    await until(core, lambda: h5v.tree is not old and len(core.calls) > n + 1 and "reading …" not in info(h5v), 3)
    results = child(root(h5v)["children"], "/results")
    check("Reload: the file opened again with the groups expanded and the item shown", calls(core, "h5_reload") == [(7, ["/", "/results"], "/results/big")])
    check("…the tree anew: what changed in it, the same groups open, the same item chosen and shown from its start",
          ids(results["children"]) == ["/results/big", "/results/new", "/results/table"] and h5v.tree.props["expanded"] == ["/", "/results"]
          and h5v.tree.props["selected"] == "/results/big" and calls(core, "h5_show")[-1] == (7, "/results/big", "dataset", "", 0, 0)
          and h5v.table.rows[0]["_row"] == "0", (ids(results.get("children", [])), h5v.tree.props["expanded"]))
    real, read, old = core.h5_reload, asyncio.Event(), h5v.tree
    async def slow(*asked):
      answer = await real(*asked)
      await read.wait()
      return answer
    monkeypatch.setattr(core, "h5_reload", slow)
    emit(button(h5v.box, "Reload"), "click", {})
    await until(core, lambda: len(calls(core, "h5_reload")) == 2, 3)
    emit(h5v.tree, "pick", {"key": "/results/table"})
    await asyncio.sleep(0.05)
    read.set()
    await until(core, lambda: h5v.tree is not old and "reading …" not in info(h5v) and "reading …" not in page_line(h5v), 3)
    check("an item tapped while the file is read again is the one shown after it", h5v.tree.props["selected"] == "/results/table" and info(h5v).startswith("/results/table")
          and calls(core, "h5_show")[-1][1] == "/results/table", (h5v.tree.props["selected"], info(h5v)[:40]))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  try:
    simulate(core, scenario)
  finally:
    reader.close_all()


def test_a_big_group_and_what_failed(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  out = sent(monkeypatch)
  members = [item(f"/g/d{i}", "dataset", "  scalar int64") for i in range(HV.H5_MEMBERS)]
  core.h5_answers.update(open={"handle": 3, "status": "/x/data.h5  2 MB · reload it (e.g. while a job writes it)",
                               "listings": {"/": ([item("/g", "group"), item("/bad", "group")], 0)}},
                         list={"/g": (members, 17)})
  async def scenario(user, server):
    view = await opened(user, server, core)
    _, h5v = await open_h5(core, view, "/x/data.h5")
    emit(h5v.tree, "load", {"key": "/g"})
    await until(core, lambda: out, 2)
    (what, key, children), = out
    check("a group of thousands expanded: its first 5000 members sent, and the line of those not listed (not to be chosen)",
          what == "members" and key == "/g" and len(children) == HV.H5_MEMBERS + 1
          and children[-1] == {"id": "/g\0more", "label": "… 17 more members not listed", "parts": [{"t": "… 17 more members not listed", "c": "text-grey-6"}],
                               "selectable": False}, children[-1])
    core.h5_answers["list"] = {"/bad": ([{"path": "/bad", "kind": "error", "error": "bad things", "label": HV.h5_label("cannot list", "error", ": bad things")}], 0)}
    emit(h5v.tree, "load", {"key": "/bad"})
    await until(core, lambda: len(out) == 2, 2)
    check("a group that cannot be listed: a line that says so, its own key", out[1][2][0]["id"] == "/bad\0error" and out[1][2][0]["label"] == "cannot list: bad things",
          out[1])
    emit(h5v.tree, "pick", {"key": "/bad\0error"})
    await until(core, lambda: "bad things" in info(h5v), 2)
    check("…clicked: what failed, in red", info(h5v) == "/bad\nbad things" and h5v.info.default_slot.children[0].classes == ["text-red-8"], info(h5v))
    core.h5_answers["list"] = {"error": "listing a group of an HDF5 file failed: the connection is gone"}
    emit(h5v.tree, "load", {"key": "/g"})
    await until(core, lambda: len(out) == 3, 2)
    check("a listing that failed: said as the app says it; the group can be expanded again", out[2] == ("failed", "/g")
          and "listing a group of an HDF5 file failed: the connection is gone" in notes(user), notes(user))
    core.h5_answers["show"] = {"error": "reading an HDF5 file failed: truncated file"}
    emit(h5v.tree, "pick", {"key": "/g/d3"})
    await until(core, lambda: "truncated" in info(h5v), 2)
    check("an item that cannot be read: said, also in its place", info(h5v) == "/g/d3\nreading an HDF5 file failed: truncated file"
          and "reading an HDF5 file failed: truncated file" in notes(user), info(h5v))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_what_cannot_be_opened(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  from slurp.cluster import remote
  from slurp.web.pager import Pager
  caplog.set_level(logging.WARNING)
  _, daint, _ = with_categories(core)
  daint.connection.destination = "daint" # (what a worker's notice says the tab by)
  ran = []
  def run(command, *a, **kw):
    ran.append((command, remote.conn()))
    return "HDF5 \"data.h5\" {\nGROUP \"/\" {\n   DATASET \"new\"\n}\n}\n"
  monkeypatch.setattr(remote, "run", run)
  command = ["h5dump", "-H", "/x/data.h5"]
  core.h5_answers["open"] = {"fallback": "HDF5 \"data.h5\" {\nGROUP \"/\" {\n}\n}\n", "note": HV.FALLBACK_NOTE, "command": command}
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel, h5v = await open_h5(core, view, "/x/data.h5")
    await until(core, lambda: h5v.pager is not None and h5v.pager.lines[0] == 'HDF5 "data.h5" {', 2)
    check("no h5py on the machine slurp runs on: h5dump -H's text in the pager, in the file's subtab, said",
          isinstance(h5v.pager, Pager) and h5v.pager.lines[:2] == ['HDF5 "data.h5" {', 'GROUP "/" {'] and HV.FALLBACK_NOTE in notes(user)
          and HV.FALLBACK_NOTE in text_of(h5v.box) and h5v.tree is None, (notes(user), getattr(h5v.pager, "lines", None)))
    check("…its ?: the pager's (the terminal's text pager is its file window)",
          [e.props.get("data-testid") for e in h5v.box.descendants() if str(e.props.get("data-testid", "")).startswith("help-")] == ["help-FileScreen"])
    emit(button(h5v.box, "Run again"), "click", {})
    await until(core, lambda: ran and h5v.pager.lines[2] == '   DATASET "new"', 3)
    check("…Run again: h5dump -H on the cluster again, with the tab's connection (in a worker)", ran == [(command, daint.connection)]
          and h5v.pager.lines[2] == '   DATASET "new"', ran)
    panel.close_view(files.key_of("/x/data.h5"))
    check("…its subtab closed: nothing to close in the app", calls(core, "h5_close") == [])
    core.h5_answers["open"] = {"missing": HV.no_h5py("/x/a.h5")}
    _, h5v = await open_h5(core, view, "/x/a.h5")
    await until(core, lambda: HV.no_h5py("/x/a.h5") in notes(user), 2)
    check("no h5py and no h5dump there: said", HV.no_h5py("/x/a.h5") in notes(user) and text_of(h5v.box) == HV.no_h5py("/x/a.h5"), text_of(h5v.box))
    core.h5_answers["open"] = {"error": "opening an HDF5 file failed: cannot read the HDF5 file over SSH (bad signature)"}
    _, h5v = await open_h5(core, view, "/x/b.h5")
    await until(core, lambda: "cannot open" in h5v.status.text, 2)
    check("a file that cannot be opened: said as the terminal says it, and what failed", h5v.status.text == "/x/b.h5 · cannot open"
          and h5v.status.classes == ["text-red-8"] and info(h5v) == "cannot open /x/b.h5"
          and "opening an HDF5 file failed: cannot read the HDF5 file over SSH (bad signature)" in notes(user), (h5v.status.text, notes(user)))
    check("…also on a phone: no tree to go back to", h5v.panes.shows == "both" and not h5v.panes.button.visible, h5v.panes.shows)
    core.h5_answers["open"] = {"handle": 5, "status": "/x/b.h5  1 kB · reload it (e.g. while a job writes it)", "listings": {"/": ([], 0)}}
    emit(button(h5v.box, "Reload"), "click", {})
    await until(core, lambda: h5v.handle == 5, 2)
    check("…Reload: opened again", h5v.handle == 5 and h5v.status.text.startswith("/x/b.h5  1 kB") and h5v.status.classes == [], h5v.status.text)
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_opened_from_a_directory(check, core, tmp_path):
  from test_pages import simulate
  from slurp.web.h5view import H5View
  with_categories(core)
  path = h5_file(tmp_path / "data.h5")
  reader = Reader(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(10)
      panel.open_path(path) # (as a click in the directory's view)
    await until(core, lambda: getattr(panel.views.get(files.key_of(path), (0, 0, None))[2], "tree", None) is not None, 3)
    check("an HDF5 file of the local tab opened from the files: its view", isinstance(panel.views[files.key_of(path)][2], H5View)
          and calls(core, "h5_open") == [(10, path, (user.client.id, f"hdf5 {path} /"), "/")], calls(core, "h5_open"))
  try:
    simulate(core, scenario)
  finally:
    reader.close_all()


def test_closed_with_its_subtab_and_its_page(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  path = h5_file(tmp_path / "data.h5")
  reader = Reader(core)
  sent(monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    other = second_browser()
    await other.open("/")
    from categorykit import view_of
    theirs = view_of(other)
    panel, mine = await open_h5(core, view, path)
    their_panel, yours = await open_h5(core, theirs, path)
    check("two browsers, one file: opened for each (a handle each, each page its viewer)", (mine.handle, yours.handle) == (7, 8)
          and [c[2][0] for c in calls(core, "h5_open")] == [user.client.id, other.client.id], calls(core, "h5_open"))
    panel.close_view(files.key_of(path))
    await until(core, lambda: calls(core, "h5_close"), 2)
    check("one browser closes its subtab: its file is closed, not the other's", calls(core, "h5_close") == [(7,)] and list(reader.files) == [8])
    await pick(core, yours, "/one")
    check("…the other reads on", "value: 42" in info(yours) and calls(core, "h5_show")[-1][0] == 8, info(yours))
    other.client.delete() # (its browser tab closed)
    await until(core, lambda: len(calls(core, "h5_close")) == 2, 2)
    check("the other page gone: its file closed (once)", calls(core, "h5_close") == [(7,), (8,)] and reader.files == {})
    check("nothing raised", errors(caplog) == [], errors(caplog))
  try:
    simulate(core, scenario)
  finally:
    reader.close_all()


def test_ends_while_it_reads(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  path = h5_file(tmp_path / "data.h5")
  reader = Reader(core)
  sent(monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    reader.hold = asyncio.Event()
    with view.area:
      panel = view.show_cluster(11)
      files.show(panel, "hdf5", path)
    await until(core, lambda: calls(core, "h5_open"), 2)
    panel.close_view(files.key_of(path))
    reader.hold.set()
    await until(core, lambda: calls(core, "h5_close"), 2)
    check("the subtab closed while the file opens: the file it opened is closed when it is", calls(core, "h5_close") == [(7,)] and reader.files == {})
    reader.hold = None
    _, h5v = await open_h5(core, view, path)
    reader.hold = asyncio.Event()
    emit(h5v.tree, "pick", {"key": "/results"})
    emit(h5v.tree, "load", {"key": "/results"})
    await until(core, lambda: calls(core, "h5_show")[-1][1] == "/results", 2)
    core.clusters.pop(11) # (another view closes the tab)
    core.rows[:] = [r for r in core.rows if r["id"] != 11]
    core.server.push(None, "tabs", core.tabs())
    await until(core, lambda: 11 not in view.panels, 2)
    reader.hold.set()
    await until(core, lambda: len(calls(core, "h5_close")) == 2, 2)
    check("the tab closed while the file is read: closed, what was read dropped", calls(core, "h5_close")[-1] == (8,) and reader.files == {})
    reader.hold = None
    _, h5v = await open_h5(core, view, path, uid=10)
    reader.hold = asyncio.Event()
    emit(h5v.tree, "pick", {"key": "/one"})
    await until(core, lambda: calls(core, "h5_show")[-1][1] == "/one", 2)
    user.client.delete() # (reloaded, or its browser tab closed)
    reader.hold.set()
    await until(core, lambda: len(calls(core, "h5_close")) == 3, 2)
    await until(core, lambda: False, 0.3)
    check("the page gone while the file is read: closed", calls(core, "h5_close")[-1] == (9,) and reader.files == {})
    check("nothing raised, nothing logged as an error", errors(caplog) == [], errors(caplog))
  try:
    simulate(core, scenario)
  finally:
    reader.close_all()


def test_one_question_at_a_time(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  path = h5_file(tmp_path / "data.h5")
  reader = Reader(core)
  sent(monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    _, h5v = await open_h5(core, view, path)
    reader.hold = asyncio.Event()
    for key in ("/one", "/notes.md", "/gone", "/one", "/results"):
      emit(h5v.tree, "pick", {"key": key})
    await until(core, lambda: len(calls(core, "h5_show")) == 2, 2)
    await until(core, lambda: False, 0.3)
    check("clicks while the file is read: one question at a time", [c[1] for c in calls(core, "h5_show")] == ["/", "/one"])
    reader.hold.set()
    await until(core, lambda: "group with 2 members" in info(h5v), 2)
    check("…what a newer click replaced is not asked; the last one shown", [c[1] for c in calls(core, "h5_show")] == ["/", "/one", "/results"]
          and "/results" in info(h5v) and h5v.current["path"] == "/results", info(h5v))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  try:
    simulate(core, scenario)
  finally:
    reader.close_all()
