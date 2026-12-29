"""M5's stage 4 put together (NiceGUI's simulated browser; the parts as they are, no stand-in of one for another; the
app's side is the fake core's): a tab starts on its overview or its job list by start_page, the overview's Health, Quota
and Jobs, Jobs closed and opened again from the overview and the ☰ menu; every new entry of the menu opens its view, also
from Transfers; a job's checks to the catalogue at a rule, to the guides, back to the catalogue; the files to an HDF5
file, its external link in a subtab of its own; Old files in scratch in two browsers from the menu; About's Copy
details; ⬆ and Skip this version in two browsers; the ? of each view with its web text; a tab closed while each of
its new subtabs and dialogs is open."""
import logging
import time
from types import SimpleNamespace

import pytest

from categorykit import choose, opened, until, with_categories
from endpointkit import button, by_testid, dialogs, text_of, top
from nicekit import emit
from tabskit import came_through, notes

pytest.importorskip("nicegui")

from fake_stage4 import fake_pypi  # noqa: E402
from overviewkit import errors, info  # noqa: E402
from slurp import helptexts_web, overviewview as OV, update  # noqa: E402
from slurp.web import catalogue, clipboard, files, guides, scratch  # noqa: E402
from slurp.web.overview import OverviewView  # noqa: E402
from test_guides_page import facts  # noqa: E402
from test_quota_page import answer as quota_answer  # noqa: E402
from test_scratch_page import DIR, result, snap  # noqa: E402


def click(e):
  emit(e, "click", {})

def dialog_with(user, testid):
  """The dialog on top when it holds testid (None: none)"""
  d = top(user) if dialogs(user) else None
  return d if d is not None and by_testid(d, testid) is not None else None

def sub(panel, name):
  """The view of a subtab of the panel (None: not open)"""
  return panel.views[name][2] if name in panel.views else None

async def close_dialog(user, core, d):
  d.close()
  return await until(core, lambda: not dialogs(user), 2)

def calls(core, name):
  return [c for c in core.calls if c[0] == name]

def setup(core):
  _, daint, _ = with_categories(core)
  OV.data(daint).update(info=info(), info_at=time.time() - 30)
  core.quota_answer = quota_answer()
  core.scratch_snap[11] = snap(res=result())
  core.facts[11] = facts()
  return daint


def test_a_tab_starts_on_its_overview_and_reaches_health_quota_jobs(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  setup(core)
  core.start = "overview"
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
    ov = panel.overview
    check("start_page overview: the tab starts on its overview (the real one), Jobs not open", panel.subtabs.value == "overview"
          and isinstance(ov, OverviewView) and not panel.jobs_tab.visible)
    click(by_testid(ov.card, "overview-info"))
    d = await until(core, lambda: dialog_with(user, "health-window"), 2) and top(user)
    check("the overview's Health: Health's dialog of the tab, the cached answer", d is not None and "Health of daint" in text_of(by_testid(d, "health-title"))
          and "degraded" in text_of(by_testid(d, "health-title")), d and text_of(d)[:200])
    await close_dialog(user, core, d)
    click(by_testid(ov.card, "overview-quota"))
    d = await until(core, lambda: dialog_with(user, "quota-window") and "as of" in by_testid(top(user), "quota-title").text, 2) and top(user)
    check("the overview's Quota: Quota's dialog of the tab, its rows", d is not None and "/scratch" in text_of(by_testid(d, "quota-info")))
    await close_dialog(user, core, d)
    check("…closed: its ask stopped", await until(core, lambda: calls(core, "quota_stop"), 2))
    click(ov.jobs)
    ok = await until(core, lambda: panel.subtabs.value == "jobs" and panel.jobs_tab.visible, 2)
    check("the overview's Jobs: the job list opened and shown", ok)
    check("…with its ✕", by_testid(panel.jobs_tab, "close-jobs") is not None)
    with view.area:
      panel.close_jobs()
    check("Jobs' ✕: back to the overview", panel.subtabs.value == "overview" and not panel.jobs_tab.visible)
    choose(user, "job_list")
    ok = await until(core, lambda: panel.subtabs.value == "jobs" and panel.jobs_tab.visible, 2)
    check("the menu's Job list: Jobs again", ok)
    with view.area:
      panel.close_jobs()
    click(ov.jobs)
    ok = await until(core, lambda: panel.subtabs.value == "jobs" and panel.jobs_tab.visible, 2)
    check("…and the overview's Jobs again", ok)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)
  core.start = "jobs"
  async def jobs_first(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
    check("start_page jobs: the tab starts on Jobs, its overview there too", panel.subtabs.value == "jobs" and isinstance(panel.overview, OverviewView))
  simulate(core, jobs_first)


def test_the_menus_entries_open_their_views(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  setup(core)
  copied = []
  async def copy_text(text, label, caption=None, parent=None, position="bottom"):
    copied.append(text)
    return True
  monkeypatch.setattr(clipboard, "copy_text", copy_text)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
    for start in ("tab", "transfers"):
      if start == "transfers":
        for name in ("scratch", "guides", "rules"):
          with view.area:
            panel.close_view(name)
        with view.area:
          view.show_transfers()
      choose(user, "cluster_info")
      d = await until(core, lambda: dialog_with(user, "health-window"), 2) and top(user)
      check(f"{start}: Health, of the tab", d is not None and not view.in_transfers and view.shown == 11)
      await close_dialog(user, core, d)
      choose(user, "quota")
      d = await until(core, lambda: dialog_with(user, "quota-window"), 2) and top(user)
      check(f"{start}: Quota", d is not None)
      await close_dialog(user, core, d)
      choose(user, "scratch")
      ok = await until(core, lambda: sub(panel, scratch.NAME) is not None and sub(panel, scratch.NAME).table.rows, 2)
      check(f"{start}: Old files in scratch, its subtab joined the tab's search", ok and panel.subtabs.value == scratch.NAME)
      choose(user, "guides")
      ok = await until(core, lambda: sub(panel, "guides") is not None and sub(panel, "guides").headings, 3)
      check(f"{start}: Guides, with the tab's numbers", ok and panel.subtabs.value == "guides" and "proj7" in sub(panel, "guides").doc.props.get("innerHTML", ""))
      choose(user, "rule_catalogue")
      ok = await until(core, lambda: sub(panel, "rules") is not None and sub(panel, "rules").parts, 3)
      check(f"{start}: Rule catalogue", ok and panel.subtabs.value == "rules")
      choose(user, "about")
      d = await until(core, lambda: dialog_with(user, "about-dialog"), 2) and top(user)
      check(f"{start}: About slurp, of the tab shown", d is not None and calls(core, "about")[-1] == ("about", 11))
      click(button(d, "Copy details"))
      ok = await until(core, lambda: copied, 2)
      check("…Copy details: the facts as text", ok and "slurp-host.example" in copied[-1], copied)
      if dialogs(user):
        await close_dialog(user, core, top(user))
      copied.clear()
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_checks_the_catalogue_and_the_guides(check, core, monkeypatch, caplog):
  from test_pages import simulate
  from slurp.web.job_checks import ChecksSection
  caplog.set_level(logging.WARNING)
  setup(core)
  monkeypatch.setattr(guides.GuidesView, "to_heading", lambda self, i: setattr(self, "went", self.headings[i][1]))
  monkeypatch.setattr(catalogue.CatalogueView, "scroll_to", lambda self, part, back=False: setattr(self, "went", next(k for k, p in self.parts.items() if p is part)))
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      ChecksSection.catalogue(SimpleNamespace(view=SimpleNamespace(panel=panel)), "N01") # (a finding's rule link)
    ok = await until(core, lambda: sub(panel, "rules") is not None and sub(panel, "rules").parts and getattr(sub(panel, "rules"), "went", None), 3)
    rules = sub(panel, "rules")
    check("a job's finding: the catalogue of its tab at the rule", ok and panel.subtabs.value == "rules" and rules.went == "N01", getattr(rules, "went", None))
    emit(rules.doc, "click", "#guides:numa-placement")
    ok = await until(core, lambda: sub(panel, "guides") is not None and getattr(sub(panel, "guides"), "went", None), 3)
    check("…its link into the guides: the guides at NUMA placement", ok and panel.subtabs.value == "guides" and sub(panel, "guides").went == "NUMA placement")
    emit(sub(panel, "guides").doc, "click", "#rule:B01")
    ok = await until(core, lambda: panel.subtabs.value == "rules" and rules.went == "B01", 2)
    check("…a rule: link of the guides: back to the catalogue, at that rule", ok, rules.went)
    check("one subtab each", list(panel.views).count("rules") == 1 and list(panel.views).count("guides") == 1)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_the_files_an_hdf5_file_and_its_external_link(check, core, tmp_path, caplog):
  pytest.importorskip("h5py")
  from h5kit import Reader, h5_file
  from test_pages import simulate
  from slurp.web.h5view import H5View
  caplog.set_level(logging.WARNING)
  setup(core)
  path = h5_file(tmp_path / "data.h5")
  other = str(tmp_path / "other.h5")
  reader = Reader(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(10)
      panel.open_path(str(tmp_path)) # (the directory's view)
      panel.open_path(path) # (a click on the file in it)
    key = files.key_of(path)
    ok = await until(core, lambda: sub(panel, key) is not None and sub(panel, key).tree is not None, 3)
    h5v = sub(panel, key)
    check("the files: an HDF5 file opens its view in a subtab", ok and isinstance(h5v, H5View) and panel.subtabs.value == key)
    emit(h5v.tree, "load", {"key": "/results"}) # (its group expanded)
    await until(core, lambda: calls(core, "h5_list"), 2)
    emit(h5v.tree, "pick", {"key": "/results/big"})
    ok = await until(core, lambda: getattr(h5v, "table", None) is not None and h5v.table.rows, 3)
    check("…a dataset: its first page (200 rows at most)", ok and len(h5v.table.rows) == 200, ok and len(h5v.table.rows))
    emit(h5v.tree, "pick", {"key": "/other"})
    link = f"{files.key_of(other)} /x"
    ok = await until(core, lambda: sub(panel, link) is not None and sub(panel, link).tree is not None, 3)
    check("…its external link: the other file in a subtab of its own, at the link's target", ok and panel.subtabs.value == link
          and sub(panel, link).tree.props["selected"] == "/x")
    core.xfer.close_cluster(core.cluster(10), by="w2")
    server.push(None, "tabs", core.tabs())
    ok = await until(core, lambda: len(reader.closed) == 2, 3)
    check("the tab closed with both open: both files closed", ok and not reader.files, reader.closed)
    check("no error", not errors(caplog), errors(caplog))
  try:
    simulate(core, scenario)
  finally:
    reader.close_all()


def test_scratch_in_two_browsers_from_the_menu(check, core, caplog):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  from test_scratch_together import Search
  caplog.set_level(logging.WARNING)
  setup(core)
  search = Search(core)
  async def open_in(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    choose(user, "scratch")
    await until(core, lambda: sub(view.panels[11], scratch.NAME) is not None, 2)
    return view, sub(view.panels[11], scratch.NAME)
  async def scenario(user, server):
    view, one = await open_in(user, server)
    came_through(user, server, "w1")
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      second, two = await open_in(other, server)
      came_through(other, server, "w2")
      check("two browsers, one search", search.started == 1 and one.search.text == two.search.text == "Abort")
      emit(two.search, "click", {})
      ok = await until(core, lambda: one.search.text == "Search", 2)
      check("Abort in the second: stopped for both, the first says who", ok and one.status.text == "search aborted from a browser (through web link w2)",
            one.status.text)
      emit(one.search, "click", {})
      await until(core, lambda: two.search.text == "Abort", 2)
      search.found(result())
      ok = await until(core, lambda: one.table.rows and two.table.rows, 2)
      check("Search in the first: both show its result", ok and DIR in one.directory.value)
      with second.area:
        second.panels[11].close_view(scratch.NAME)
      await until(core, lambda: len(search.viewers) == 1, 2)
      check("the second's subtab closed while the first shows it: the search goes on", not search.stopped and one.table.rows)
      emit(one.touch_buttons["touch-all"], "click", {})
      d = await until(core, lambda: dialogs(user), 2) and top(user)
      emit(button(d, "Touch"), "click", {})
      ok = await until(core, lambda: any("from a browser (through web link w1)" in n for n in notes(other)), 2)
      check("Touch all my files there in the first: the other browser is told who did it", ok, notes(other))
      check("…asked of the app as Touch all", calls(core, "scratch_touch")[-1][2] == "touch-all")
    finally:
      await other.http_client.aclose()
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_update_and_skip_in_two_browsers(check, core, monkeypatch):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  with_categories(core)
  monkeypatch.delenv("SLURP_NO_UPDATE_CHECK", raising=False)
  async def scenario(user, server):
    await opened(user, server, core)
    came_through(user, server, "w1")
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await opened(other, server, core)
      ups = [next(e for e in u.client.elements.values() if e.props.get("data-testid") == "update") for u in (user, other)]
      fake_pypi(monkeypatch, "99.0.0")
      choose(user, "check_updates")
      ok = await until(core, lambda: all(u.visible for u in ups), 3)
      check("a newer slurp found in one browser: ⬆ in both", ok and ups[1].text == "⬆ slurp 99.0.0")
      emit(button(top(user), update.SKIP), "click", {})
      ok = await until(core, lambda: not any(u.visible for u in ups), 3)
      check("Skip this version in the first: the ⬆ goes in both", ok)
      check("…the terminal told who did it", any("skipped from a browser (through web link w1)" in n[0] for n in core.xfer.notes), core.xfer.notes)
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)


def test_the_question_mark_of_each_view(check, core, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  setup(core)
  core.start = "overview"
  async def help_of(user, box, key):
    q = by_testid(box, f"help-{key}")
    if q is None:
      return False
    n = len(dialogs(user))
    click(q)
    ok = await until(core, lambda: len(dialogs(user)) > n and by_testid(top(user), f"help-dialog-{key}") is not None, 2)
    text = " ".join(getattr(e, "content", "") or "" for e in top(user).descendants()) if ok else ""
    shown = ok and f"# {helptexts_web.WEB_HELP[key][0]}" in text and helptexts_web.WEB_HELP[key][1].strip()[:40] in text
    if ok:
      top(user).close()
      await until(core, lambda: len(dialogs(user)) == n, 2)
    return shown
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
    seen = {"OverviewScreen": await help_of(user, panel.overview.card, "OverviewScreen")}
    choose(user, "cluster_info")
    d = await until(core, lambda: dialog_with(user, "health-window"), 2) and top(user)
    seen["ClusterInfoScreen"] = await help_of(user, d, "ClusterInfoScreen")
    await close_dialog(user, core, d)
    choose(user, "quota")
    d = await until(core, lambda: dialog_with(user, "quota-window"), 2) and top(user)
    seen["QuotaScreen"] = await help_of(user, d, "QuotaScreen")
    await close_dialog(user, core, d)
    for action, name, key in (("scratch", scratch.NAME, "ScratchScreen"), ("guides", "guides", "GuidesScreen"), ("rule_catalogue", "rules", "RuleCatalogueScreen")):
      choose(user, action)
      await until(core, lambda: sub(panel, name) is not None, 2)
      seen[key] = await help_of(user, panel.views[name][1], key)
    with view.area:
      files.show(panel, "hdf5", str(tmp_path / "x.h5")) # (as the files open it: the app says it cannot be opened)
    await until(core, lambda: sub(panel, files.key_of(str(tmp_path / "x.h5"))) is not None, 2)
    seen["H5Screen"] = await help_of(user, panel.views[files.key_of(str(tmp_path / "x.h5"))][1], "H5Screen")
    seen["MainScreen"] = await help_of(user, panel.jobs.box, "MainScreen")
    wrong = sorted(k for k, ok in seen.items() if not ok)
    check("the ? of each view of stage 4 (and the job list's): its web text, titled", wrong == [], wrong)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_a_tab_closed_while_its_views_are_open(check, core, tmp_path, caplog):
  pytest.importorskip("h5py")
  import asyncio
  from h5kit import Reader, h5_file
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  daint = setup(core)
  path = h5_file(tmp_path / "data.h5")
  reader = Reader(core)
  core.quota_hold = asyncio.Event() # (Quota asks while the tab goes)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
    for action, name in (("scratch", scratch.NAME), ("guides", "guides"), ("rule_catalogue", "rules")):
      choose(user, action)
      await until(core, lambda: sub(panel, name) is not None, 2)
    with view.area:
      files.show(panel, "hdf5", path) # (as the files open it)
    await until(core, lambda: sub(panel, files.key_of(path)) is not None and reader.files, 3)
    choose(user, "cluster_info")
    await until(core, lambda: dialog_with(user, "health-window"), 2)
    choose(user, "quota")
    await until(core, lambda: dialog_with(user, "quota-window"), 2)
    check("open: the overview, Old files in scratch, the guides, the catalogue, the HDF5 file, Health and Quota",
          len(dialogs(user)) == 2 and all(n in panel.views for n in (scratch.NAME, "guides", "rules", files.key_of(path))), list(panel.views))
    core.xfer.close_cluster(daint, by="w2")
    server.push(None, "tabs", core.tabs())
    ok = await until(core, lambda: 11 not in view.panels and not dialogs(user), 3)
    check("the tab closed by another view: its subtabs and its dialogs go", ok)
    ok = await until(core, lambda: calls(core, "quota_stop") and calls(core, "scratch_unview") and reader.closed, 2)
    check("…Quota's ask stopped, the search left, the HDF5 file closed", ok and not reader.files, (calls(core, "quota_stop"), calls(core, "scratch_unview"), reader.closed))
    core.quota_hold.set()
    await until(core, lambda: False, 0.3)
    check("…ended cleanly: nothing logged as an error", not errors(caplog), errors(caplog))
  try:
    simulate(core, scenario)
  finally:
    reader.close_all()
