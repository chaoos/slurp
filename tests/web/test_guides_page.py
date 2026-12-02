"""The guides of a tab in a browser (web/guides.py; NiceGUI's simulated browser): from the ☰ menu, the help, a job's
kept reason, Placement and the cancel dialog, one subtab per tab with the terminal's label; the tab's facts asked once
(its numbers in the text; "asking …" until they come; none: the guides without them), the contents beside it, the
Markdown sanitized by the browser (ui.markdown's), its links: a rule to the catalogue at it, #… a heading of it, a web
address left to the browser (a new browser tab, never this page); open again at a heading; the subtab closed or the
page gone while the facts are asked: nothing said, nothing logged."""
import asyncio
import logging

import pytest

from categorykit import choose, opened, until, with_categories
from nicekit import emit

pytest.importorskip("nicegui")

from slurp.checks.engine import Facts, Partition  # noqa: E402
from slurp.web import guides  # noqa: E402


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

def facts(stacks=("uenv",)):
  """A cluster's facts: a default partition of 2 × 64 cores, the accounts, its stacks (uenv: the module rules do not
  apply)"""
  return Facts(partitions={"normal": Partition("normal", default=True, max_minutes=1440, cpus=256, mem_mb=512000, sockets=2, cores=64, threads=2)},
               accounts=["proj7"], stacks=set(stacks))

def asks(core, uid=11):
  return [c for c in core.calls if c == ("tab_facts", uid)]

def held_facts(core, monkeypatch):
  """tab_facts waits for the event it returns (set: the facts answer), as a cluster that takes its time"""
  event = asyncio.Event()
  answer = type(core).tab_facts
  async def tab_facts(uid, ask=True):
    await event.wait()
    return await answer(core, uid, ask)
  monkeypatch.setattr(core, "tab_facts", tab_facts)
  return event

def view_of(panel, name):
  return panel.views[name][2] if name in panel.views else None

def html(view):
  return view.doc.props.get("innerHTML", "")

def toc(view):
  return [label.text for label in view.toc.descendants() if hasattr(label, "text")]


def test_the_guides_from_the_menu(check, core, caplog, monkeypatch):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  core.facts[11] = facts()
  went = []
  monkeypatch.setattr(guides.GuidesView, "to_heading", lambda self, i: went.append(self.headings[i][1]))
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    choose(user, "guides")
    panel = view.panels[11]
    ok = await until(core, lambda: view_of(panel, "guides") is not None and view_of(panel, "guides").headings is not None, 3)
    g = view_of(panel, "guides")
    check("the menu's Guides: the guides of the tab shown, in a subtab of its own, shown", ok and panel.subtabs.value == "guides", list(panel.views))
    check("…labelled as the terminal's subtab", panel.views["guides"][0].props.get("label") == "¶ Guides", panel.views["guides"][0].props)
    check("…with the tab's numbers: its name, its partition, its accounts", "How to use daint well" in html(g) and "proj7" in html(g)
          and "normal (default)" in html(g), html(g)[:300])
    check("…the facts asked once, of the tab", asks(core) == [("tab_facts", 11)], core.calls)
    check("…the contents beside it: its headings", toc(g)[:3] == ["Guides", "Slurm in five minutes", "Writing a job script"] and "NUMA placement" in toc(g), toc(g))
    check("…sanitized by the browser (ui.markdown's), its own links kept as the page keeps them", g.doc.props.get("sanitize") is True
          and 'href="#rule:B01"' in html(g) and 'href="rule:' not in html(g), html(g)[:200])
    check("…'asking …' said no more; the ? of its help", not g.note.visible and any(e.props.get("data-testid") == "help-GuidesScreen" for e in g.box.descendants()))
    with view.area:
      panel.show_subtab("jobs")
      panel.subtabs.set_value("jobs")
    choose(user, "guides")
    ok = await until(core, lambda: panel.subtabs.value == "guides", 2)
    check("again: the same subtab shown again, the facts not asked again", ok and [n for n in panel.views if n == "guides"] == ["guides"]
          and len(asks(core)) == 1, list(panel.views))
    with view.area:
      guides.open_guides(panel, "numa-placement")
    check("open at a heading (a slug, as the terminal's anchors): moved there", went == ["NUMA placement"], went)
    emit(g.doc, "click", "#arrays-and-dependencies")
    check("a #… link: the heading of it", went[-1] == "Arrays and dependencies", went)
    emit(g.doc, "click", "#rule:B01")
    ok = await until(core, lambda: view_of(panel, "rules") is not None, 2)
    check("a rule's link: the rule catalogue at that rule, in its subtab", ok and panel.subtabs.value == "rules" and view_of(panel, "rules").rule_id == "B01")
    emit(g.doc, "click", "#rule:")
    check("…the catalogue's own link (rule:): the catalogue", panel.subtabs.value == "rules")
    count = len(panel.views)
    emit(g.doc, "click", "https://example.org/docs")
    check("a web address: left to the browser (a new browser tab: the page's script), slurp opens nothing",
          len(panel.views) == count and "window.open(a.href, '_blank', 'noopener')" in guides.LINK and "e.preventDefault()" in guides.LINK)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_asking_and_without_facts(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  event = held_facts(core, monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      guides.open_guides(panel)
    g = view_of(panel, "guides")
    check("'asking …' while the cluster is asked", g.note.visible and g.note.text == guides.ASKING and g.headings is None and not g.toc.visible)
    event.set()
    ok = await until(core, lambda: g.headings is not None, 3)
    check("no facts known (none could be asked): the guides all the same, without its numbers", ok and "How to use daint well" in html(g)
          and "(none found)" in html(g) and not g.note.visible, html(g)[:300])
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_closed_or_gone_while_asked(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  event = held_facts(core, monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      guides.open_guides(panel)
      g = view_of(panel, "guides")
      panel.close_view("guides")
    event.set()
    await asyncio.sleep(0.3)
    check("the subtab closed while the facts are asked: nothing drawn, nothing said", g.headings is None and "guides" not in panel.views)
    event.clear()
    with view.area:
      guides.open_guides(panel)
    user.client.delete() # (reloaded, or its browser tab closed)
    event.set()
    await asyncio.sleep(0.3)
    check("…the page gone: likewise, nothing logged", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_a_closed_tab(check, core):
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
    core.clusters.pop(11)
    with view.area:
      guides.open_guides(panel)
    check("a tab closed meanwhile: no subtab", "guides" not in panel.views)
  simulate(core, scenario)
