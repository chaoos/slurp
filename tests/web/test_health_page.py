"""Health of a tab in a browser (web/clusterinfo.py; NiceGUI's simulated browser), against the app's own snapshot of it
(ui/webcore_overview.py's health_snapshot) over the fake core's tabs: from the ☰ menu and the overview; the cached
answer at once, then the tab's one load (asked at the start, as the terminal's), its end followed; the sections as a
grid, the title with the level and its colour (the border), Reload (not twice while one runs), a tab not connected, an
answer that failed; a dialog that only shows (a click beside it closes it), its ?, gone with its tab; two browsers;
the page gone while it is open."""
import logging
import time

import pytest

from categorykit import choose, opened, until
from endpointkit import button, by_testid, dialogs, text_of, top
from nicekit import emit
from overviewkit import errors, failed, info, with_tabs

pytest.importorskip("nicegui")

from slurp import overviewview as OV, storageview as SV  # noqa: E402
from slurp.web import clusterinfo  # noqa: E402


def click(e):
  emit(e, "click", {})

def card_of(d):
  return by_testid(d, "health-window")

def title(d):
  return text_of(by_testid(d, "health-title"))

def body(d):
  return text_of(by_testid(d, "health-info"))

def reloads(core, uid=11):
  return sum(1 for c in core.calls if c[:3] == ("health", uid, True))

async def health(user, server, core, uid=11):
  """The page open on the tab, Health from the menu -> (its view, the dialog)"""
  view = await opened(user, server, core)
  with view.area:
    view.show_cluster(uid)
  choose(user, "cluster_info")
  await until(core, lambda: dialogs(user) and by_testid(top(user), "health-title") is not None and title(top(user)), 2)
  return view, top(user)


def test_health(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  import types
  _, daint, _ = with_tabs(core)
  part = types.SimpleNamespace(name="normal", default=True, cpus=128, sockets=2, cores=64, threads=1, gpus=0, mem_mb=256000, exclusive=False)
  facts = types.SimpleNamespace(partitions={"normal": part}, site={"numa_domains": 8}) # (the node topology, its NUMA row)
  OV.data(daint).update(info=info(facts=facts), info_at=time.time() - 30) # (the overview's last answer: the tab's)
  async def scenario(user, server):
    view, d = await health(user, server, core)
    check("the menu's Health: its dialog, the tab's one load asked (the terminal's at its start)", ("health", 11, True) in core.calls
          and core.overview_loads == [11], core.calls)
    check("…the cached answer at once, the level and loading in the title", title(d).startswith("♥ Health of daint · ● degraded: ")
          and title(d).endswith(" · loading …"), title(d))
    text = body(d)
    check("…the sections: the terminal's (Health, Occupancy, Partitions), their rows", all(t in text for t in ("Health", "Occupancy", "Partitions", "bad gpu", "normal*")),
          text[:300])
    grid = by_testid(d, "health-grid")
    labels = [e for e in grid.descendants() if "text-weight-bold" in e.classes]
    check("…a grid, the labels and the tables' headers bold, the titles underlined", grid is not None and labels
          and any("underline" in (e.props.get("style") or "") or "underline" in str(e.style) for e in grid.descendants()))
    check("…the node topology, the guides as the web says where they are", "Node topology" in text
          and "NUMA placement: the guides (Guides in the ☰ menu)" in text and "(F1)" not in text, text[-300:])
    check("its border: the level's colour (degraded: the terminal's $warning)", card_of(d).props.get("data-level") == "warn"
          and clusterinfo.BORDER["warn"] in str(card_of(d).style))
    check("its ?", by_testid(d, "help-ClusterInfoScreen") is not None)
    check("it only shows: a click beside it closes it (no persistent, no no-backdrop-dismiss)", "no-backdrop-dismiss" not in d.props
          and "persistent" not in d.props)
    n = reloads(core)
    click(button(d, "↻ Reload"))
    await until(core, lambda: False, 0.3)
    check("Reload while the load runs: joined, not asked again", reloads(core) == n and core.overview_loads == [11])
    core.overview_done(11, info(states={"allocated": 20}, flags={}, reasons=[]))
    ok = await until(core, lambda: "healthy" in title(d) and "loading" not in title(d), 2)
    check("the load's end (the topic \"overview\"): the new answer, as of when", ok and title(d) == "♥ Health of daint · ● healthy: all 20 nodes usable · as of 10:11:12",
          title(d))
    check("…the border follows", card_of(d).props.get("data-level") == "good" and clusterinfo.BORDER["good"] in str(card_of(d).style))
    click(button(d, "↻ Reload"))
    ok = await until(core, lambda: core.overview_loads == [11, 11] and "loading" in title(d), 2)
    check("Reload: the tab's load again", ok and reloads(core) == n + 1)
    core.overview_done(11, failed())
    ok = await until(core, lambda: "Could not query the cluster" in body(d), 2)
    check("an answer that failed: what Slurm said, in red; no level", ok and "Unable to contact" in body(d) and card_of(d).props.get("data-level") == ""
          and any("text-red-8" in e.classes for e in by_testid(d, "health-info").descendants()), body(d))
    click(button(d, "Close"))
    check("Close", await until(core, lambda: not dialogs(user), 2))
    await until(core, lambda: False, 0.1) # (its task ends)
    with view.area:
      view.show_cluster(12)
    choose(user, "cluster_info")
    await until(core, lambda: dialogs(user) and SV.not_connected(core.cluster(12)) in body(top(user)), 2)
    d = top(user)
    check("a tab not connected: said, in bold yellow (as the terminal's); nothing asked", SV.not_connected(core.cluster(12)) in body(d)
          and any("text-amber-9" in e.classes and "text-weight-bold" in e.classes for e in by_testid(d, "health-info").descendants())
          and 12 not in core.overview_loads, body(d))
    check("…the terminal's words: Connect in the overview or the job list", "Connect in the overview or the job list, then Reload." in body(d))
    click(button(d, "Close"))
    await until(core, lambda: not dialogs(user), 2)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_from_the_overview_and_gone_with_its_tab(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  _, daint, _ = with_tabs(core)
  core.start = "overview"
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
    click(by_testid(panel.overview.card, "overview-info"))
    ok = await until(core, lambda: dialogs(user) and by_testid(top(user), "health-title") is not None, 2)
    d = top(user)
    check("the overview's Health: the dialog of its tab", ok and title(d).startswith("♥ Health of daint"))
    check("…nothing yet: the title says loading, no sections", title(d).endswith("loading …") and body(d) == "", (title(d), body(d)))
    click(by_testid(panel.overview.card, "overview-info"))
    await until(core, lambda: False, 0.2)
    check("one per page (a second click while it is open)", len(dialogs(user)) == 1)
    core.overview_done(11, info())
    ok = await until(core, lambda: "Occupancy" in body(d), 2)
    check("the overview's load ends: Health and the overview both show it", ok and "degraded" in title(d)
          and await until(core, lambda: "degraded" in panel.overview.drawn.get("health", [("", "")])[0][0], 2))
    core.xfer.close_cluster(daint, by="w2")
    server.push(None, "tabs", core.tabs())
    check("its tab closed by another view: the dialog goes", await until(core, lambda: not dialogs(user), 2))
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_two_browsers_and_a_page_gone(check, core, caplog):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  from categorykit import view_of
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  async def scenario(user, server):
    view, d = await health(user, server, core)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    await other.open("/")
    second = view_of(other)
    with second.area:
      second.show_cluster(11)
    choose(other, "cluster_info")
    await until(core, lambda: dialogs(other) and by_testid(top(other), "health-title") is not None, 2)
    e = top(other)
    check("two browsers, Health of one tab in each: ONE load (the tab's: the second joins it)", core.overview_loads == [11]
          and title(e).endswith("loading …"))
    core.overview_done(11, info())
    ok = await until(core, lambda: "degraded" in title(d) and "degraded" in title(e), 2)
    check("…its end shown in both", ok, (title(d), title(e)))
    user.client.delete()
    core.overview_done(11, info(states={"allocated": 20}, flags={}, reasons=[]))
    ok = await until(core, lambda: "healthy" in title(e), 2)
    check("a page gone while its Health is open: the other goes on; nothing logged as an error", ok and not errors(caplog), errors(caplog))
  simulate(core, scenario)
