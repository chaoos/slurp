"""Old files in scratch of one tab in two browsers (web/scratch.py; NiceGUI's simulated browser): the search is the
tab's ONE (decision L4.4 of M5), so the second page joins the one the first started instead of starting another, both
show its result, an Abort in one stops it for both (the other says who did it, the one itself its own words), a Search
in one runs for both, a touch is said to both with who did it; the marks are each page's own; one page leaving does
not stop what the other shows, the last one does. The app's side stands in as the app has it (ui/scratchsearch.py:
the viewers, the state, the snapshot it publishes, the notice of a touch); against the real app:
tests/ui/test_web_core_stage4_b.py."""
import pytest

from categorykit import until, view_of, with_categories
from endpointkit import button, dialogs, top
from tabskit import came_through, notes
from test_scratch_page import DIR, calls, click_row, marked, open_scratch, press, result

pytest.importorskip("nicegui")

from slurp import storageview as SV  # noqa: E402
from slurp.optionsview import where_text  # noqa: E402
from slurp.web import scratch  # noqa: E402


class Search:
  """The tab's one search, as the app keeps it (ui/scratchsearch.py), on the fake core"""

  def __init__(self, core):
    self.core, self.viewers, self.started, self.stopped = core, set(), 0, 0
    self.state, self.directory, self.by, self.result, self.aborted, self.seq = "dir", "", "atime", None, None, 0
    core.scratch_view, core.scratch_unview, core.scratch = self.view, self.unview, self.snap_of
    core.scratch_search, core.scratch_abort, core.scratch_touch = self.search, self.abort, self.touch

  def snap(self):
    status = ((SV.searching(self.directory), "yellow") if self.state == "searching" else
              (f"{SV.ABORTED} {where_text(self.aborted['by'])}", "yellow") if self.state == "aborted" else ("", ""))
    return {"uid": 11, "directory": self.directory, "by": self.by, "state": self.state, "running": self.state == "searching",
            "touching": False, "seq": self.seq, "status": status, "own_status": (SV.ABORTED, "yellow") if self.state == "aborted" else status,
            "aborted": self.aborted, "result": self.result}

  def changed(self):
    self.seq += 1
    self.core.server.push(11, "scratch", self.snap())

  async def view(self, uid, viewer):
    self.core.calls.append(("scratch_view", uid, tuple(viewer)))
    if not self.viewers: # (none there: one starts, in $SCRATCH)
      self.started += 1
      self.state, self.directory = "searching", DIR
    self.viewers.add(tuple(viewer))
    return self.snap()

  async def snap_of(self, uid):
    return self.snap() if self.viewers else None

  async def unview(self, viewer):
    self.core.calls.append(("scratch_unview", tuple(viewer)))
    self.viewers.discard(tuple(viewer))
    if not self.viewers:
      self.stopped += 1

  def found(self, res):
    self.state, self.result = "done", res
    self.changed()

  async def search(self, uid, directory, by):
    self.core.calls.append(("scratch_search", uid, directory, by))
    if self.state == "searching":
      return False
    self.started += 1
    self.state, self.directory, self.by, self.aborted = "searching", directory, by, None
    self.changed()
    return True

  async def abort(self, uid, by="", page=None):
    self.core.calls.append(("scratch_abort", uid, by, page))
    if self.state != "searching":
      return False
    self.state, self.aborted = "aborted", {"by": by, "page": page}
    self.changed()
    return True

  async def touch(self, uid, which, paths=(), exclude="", by="", page=None, directory=None):
    self.core.calls.append(("scratch_touch", uid, which, list(paths), exclude, by, page))
    text = SV.touched_text(len(paths), "")[0]
    self.core.server.push(None, "tab-notice", ("old files in scratch · daint", f"{text} {where_text(by)}", "information", 8))
    return None


def test_two_pages_one_search(check, core):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  with_categories(core)
  search = Search(core)
  async def scenario(user, server):
    one, _view = await open_scratch(user, server, core)
    came_through(user, server, "w1")
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      two, second = await open_scratch(other, server, core)
      came_through(other, server, "w2")
      check("the second page joins the first's search: ONE started, both show it running", search.started == 1
            and one.search.text == two.search.text == "Abort" and one.status.text == two.status.text == SV.searching(DIR), search.started)
      search.found(result())
      ok = await until(core, lambda: one.table.rows and two.table.rows, 2)
      check("its result in both", ok and len(one.table.rows) == len(two.table.rows) == 5)
      click_row(one, "old1.dat")
      check("marks are the page's own", marked(one) == ["old1.dat"] and marked(two) == [])
      press(two, two.search)
      ok = await until(core, lambda: one.search.text == "Abort", 2)
      check("Search in the second: it runs for both", ok and search.started == 2 and one.status.text == SV.searching(DIR))
      check("…the first's marks stay while no new result is there", marked(one) == ["old1.dat"])
      press(one, one.search)
      ok = await until(core, lambda: two.search.text == "Search" and one.search.text == "Search", 2)
      check("Abort in the first: stopped for both", ok and calls(core, "scratch_abort") == [("scratch_abort", 11, "w1", user.client.id)])
      check("…the first says its own words, the second who did it", one.status.text == SV.ABORTED
            and two.status.text == "search aborted from a browser (through web link w1)", (one.status.text, two.status.text))
      press(one, one.touch_buttons["touch-selected"])
      dialog = await until(core, lambda: dialogs(user), 2) and top(user)
      check("Touch selected asks in the page that touches only", dialog and not dialogs(other))
      press(one, button(dialog, "Touch"))
      ok = await until(core, lambda: any("touched 1 files from a browser (through web link w1)" in n for n in notes(other)), 2)
      check("…done: the other page is told, with who did it", ok, notes(other))
      check("…and the page that touched too", await until(core, lambda: any("touched 1 files" in n for n in notes(user)), 2), notes(user))
      second.panels[11].close_view(scratch.NAME)
      await until(core, lambda: len(search.viewers) == 1, 2)
      check("the second page's subtab closed: the search is kept for the first", search.viewers == {(user.client.id, "scratch 11")}
            and not search.stopped)
      view_of(user).panels[11].close_view(scratch.NAME)
      ok = await until(core, lambda: search.stopped == 1, 2)
      check("…the first's closed too: the last view gone, it stops", ok and not search.viewers)
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)


def test_a_page_opened_later_shows_the_result(check, core):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  with_categories(core)
  search = Search(core)
  async def scenario(user, server):
    one, _view = await open_scratch(user, server, core)
    search.found(result(by="mtime"))
    await until(core, lambda: one.table.rows, 2)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      two, _second = await open_scratch(other, server, core)
      ok = await until(core, lambda: two.table.rows, 2)
      check("a page that opens later joins the finished search: its result at once, no new find", ok and search.started == 1
            and len(two.table.rows) == 5 and two.directory.value == DIR and two.by.value == "mtime", two.by.value)
      check("…its status from the result", two.status.text.startswith("5 files") and "not changed" in two.status.text, two.status.text)
      check("…and it searched nothing itself", not calls(core, "scratch_search"))
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)
