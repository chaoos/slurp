"""The rule catalogue of a tab in a browser (web/catalogue.py; NiceGUI's simulated browser): from the ☰ menu, the help,
a job's findings (the old dialog of M1 is gone), the script view and the guides, one subtab per tab with the
terminal's label; drawn at once, then with the tab's facts (asked once): the rules that do not apply there greyed out,
also in the contents; the search (the rules with all its words, a single match shown, none: said with the web's words,
Esc and ✕ clear it); opened at a rule (one the search hides: all of them again, at it); its links; the subtab closed
and the page gone while the facts are asked."""
import asyncio
import logging

import pytest

from categorykit import choose, opened, until, with_categories
from endpointkit import field
from nicekit import emit
from test_guides_page import facts, held_facts, view_of

pytest.importorskip("nicegui")

from slurp.checks import engine as checks  # noqa: E402
from slurp.web import catalogue  # noqa: E402


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

def shown(rules):
  """The ids of the parts drawn, in their order ("": the top)"""
  return list(rules.parts)

def greyed(rules):
  return sorted(key for key, part in rules.parts.items() if part._style.get("opacity") == "0.45")

def grey_toc(rules):
  return sorted(label.text.split()[0] for label in rules.toc.descendants() if "text-grey-6" in getattr(label, "classes", []) and hasattr(label, "text"))

def part_text(rules, key):
  return rules.parts[key].props.get("innerHTML", "")

def went(monkeypatch):
  """The parts scrolled to (their ids), in their order (back: to the one of before, as all was drawn anew)"""
  out = []
  def scroll_to(self, part, back=False):
    out.append(next(k for k, p in self.parts.items() if p is part) + " again" * back)
  monkeypatch.setattr(catalogue.CatalogueView, "scroll_to", scroll_to)
  return out

async def drawn(core, rules, n=1):
  """Until the catalogue's draw n (or a later one) ended: shown, at its rule (drawn counts a draw as it begins, before
  its rules are rendered, in a thread)"""
  return await until(core, lambda: rules.shown >= n and rules.parts, 3)


def test_from_the_menu_greyed_by_the_tabs_facts(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  event = held_facts(core, monkeypatch)
  core.facts[11] = facts(stacks=("uenv",))
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    choose(user, "rule_catalogue")
    panel = view.panels[11]
    ok = await until(core, lambda: view_of(panel, "rules") is not None and view_of(panel, "rules").parts, 3)
    rules = view_of(panel, "rules")
    check("the menu's Rule catalogue: the catalogue of the tab shown, in a subtab of its own, shown", ok and panel.subtabs.value == "rules")
    check("…labelled as the terminal's subtab, titled as its window", panel.views["rules"][0].props.get("label") == "Rule catalogue"
          and rules.title.text == "Rule catalogue", panel.views["rules"][0].props)
    check("…at once, while the tab's facts are asked: every rule, none greyed (as the terminal's)", len([k for k in shown(rules) if k in checks.RULES]) == len(checks.RULES)
          and greyed(rules) == [] and grey_toc(rules) == [])
    check("…its parts: the top, a category, its rules", shown(rules)[:3] == ["", "S", "S01"], shown(rules)[:4])
    check("…without the terminal's keys", "(F1)" not in part_text(rules, "") and "The guides explain the background" in part_text(rules, ""))
    event.set()
    ok = await drawn(core, rules, 2)
    modules = sorted(r.id for r in checks.RULES.values() if r.stack == "modules")
    check("the facts known (a uenv, no modules): the module rules greyed out, also in the contents", ok and greyed(rules) == modules
          and grey_toc(rules) == modules, (greyed(rules), grey_toc(rules)))
    check("…and said so in their text", "Not active on daint" in part_text(rules, modules[0]) and "daint has uenv" in part_text(rules, ""), part_text(rules, ""))
    check("…the facts asked once", [c for c in core.calls if c == ("tab_facts", 11)] == [("tab_facts", 11)])
    check("…rule ids in its text are links the page keeps", 'href="#rule:' in "".join(part_text(rules, k) for k in checks.RULES), "")
    check("the ? of its help, in its bar", any(e.props.get("data-testid") == "help-RuleCatalogueScreen" for e in rules.box.descendants()))
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_the_search(check, core, monkeypatch):
  from test_pages import simulate
  with_categories(core)
  core.facts[11] = facts()
  to = went(monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      catalogue.open_catalogue(panel)
    rules = view_of(panel, "rules")
    await drawn(core, rules, 2)
    search = field(rules.box, catalogue.SEARCH)
    check("the search field, with the terminal's placeholder without its keys", search is not None and "/" not in catalogue.SEARCH and "Esc" not in catalogue.SEARCH)
    n = rules.drawn
    search.value = "uenv view"
    ok = await drawn(core, rules, n + 1)
    expected = checks.rules_search("uenv view")
    check("words: only the rules with all of them (and their categories)", ok and [k for k in shown(rules) if k in checks.RULES] == expected
          and len(expected) > 1 and f"{len(expected)} of {len(checks.RULES)} rules match" in part_text(rules, ""),
          (shown(rules), part_text(rules, "")[-300:]))
    check("…more than one match: not moved", to == [], to)
    check("…on a phone, which shows the contents without the document: how many match over them", rules.note.visible and "slurp-narrow" in rules.note.classes
          and rules.note.text == f"Search: {len(expected)} of {len(checks.RULES)} rules match “uenv view”.", rules.note.text)
    n = rules.drawn
    search.value = "R07"
    ok = await drawn(core, rules, n + 1)
    check("a single match: shown there", ok and to == ["R07"], to)
    emit(search, "keydown.enter", {})
    check("…Enter: there again", to == ["R07", "R07"], to)
    n = rules.drawn
    search.value = "nothing-like-this"
    ok = await drawn(core, rules, n + 1)
    check("no match: said, with the web's words", ok and [k for k in shown(rules) if k in checks.RULES] == [] and "(clear the search to show all)" in part_text(rules, "")
          and "Esc" not in part_text(rules, ""), part_text(rules, "")[-200:])
    check("…on a phone too", rules.note.visible and rules.note.text.endswith("rules match “nothing-like-this” (clear the search to show all)."), rules.note.text)
    n = rules.drawn
    emit(search, "keydown.esc", {})
    ok = await drawn(core, rules, n + 1)
    check("Esc in the field clears it: all of them again (the terminal's Esc)", ok and search.value == "" and len([k for k in shown(rules) if k in checks.RULES]) == len(checks.RULES))
    check("…the field has its ✕ too", "clearable" in search.props)
    check("…nothing said of a search", not rules.note.visible and rules.note.text == "", rules.note.text)
  simulate(core, scenario)


def test_at_a_rule(check, core, monkeypatch):
  from test_pages import simulate
  with_categories(core)
  core.facts[11] = facts()
  to = went(monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      catalogue.open_catalogue(panel, "R01")
    rules = view_of(panel, "rules")
    ok = await drawn(core, rules, 2)
    check("opened at a rule: there, titled with it (as the terminal's crumbs); again once drawn with the facts", ok and to == ["R01", "R01 again"]
          and rules.title.text == "Rule catalogue › R01", (to, rules.title.text))
    with view.area:
      catalogue.open_catalogue(panel, "B01")
    check("open already, at another rule: the same subtab, moved there", to[-1] == "B01" and rules.title.text == "Rule catalogue › B01"
          and [n for n in panel.views if n == "rules"] == ["rules"])
    n = rules.drawn
    field(rules.box, catalogue.SEARCH).value = "uenv"
    await drawn(core, rules, n + 1)
    n = rules.drawn
    with view.area:
      catalogue.open_catalogue(panel, "R01")
    ok = await drawn(core, rules, n + 1)
    check("…a rule the search hides: the search cleared, all of them, at that rule", ok and field(rules.box, catalogue.SEARCH).value == ""
          and "R01" in rules.parts and to[-1] == "R01", to)
    emit(rules.doc, "click", "#rule:S01")
    check("a rule's link in it: there", to[-1] == "S01" and rules.title.text == "Rule catalogue › S01", to)
    emit(rules.doc, "click", "https://example.org/")
    check("a web address: left to the browser (a new browser tab)", to[-1] == "S01" and list(panel.views) == ["rules"])
    with view.area:
      catalogue.open_catalogue(panel, "nonsense")
    check("an id that is no rule: the catalogue, not moved", rules.title.text == "Rule catalogue" and to[-1] == "S01")
  simulate(core, scenario)


def test_where_one_went_before_the_facts(check, core, monkeypatch):
  """The facts of the tab come later than the catalogue: drawn with them it is at the part one went to last"""
  from test_pages import simulate
  with_categories(core)
  event = held_facts(core, monkeypatch)
  core.facts[11] = facts()
  to = went(monkeypatch)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      catalogue.open_catalogue(panel, "R01")
    rules = view_of(panel, "rules")
    await drawn(core, rules)
    entry = next(e for e in rules.toc.descendants() if getattr(e, "text", "").startswith("S01"))
    emit(entry, "click", {})
    event.set()
    ok = await drawn(core, rules, 2)
    check("an entry of the contents: there again, not at the rule it was opened at", ok and to == ["R01", "S01", "S01 again"], to)
  simulate(core, scenario)


def test_from_a_jobs_findings_and_the_help(check, core, monkeypatch):
  from types import SimpleNamespace
  from test_pages import simulate
  from slurp.web import help as web_help
  from slurp.web.job_checks import ChecksSection
  with_categories(core)
  reached = []
  monkeypatch.setattr(catalogue, "open_catalogue", lambda panel, rule_id="": reached.append((panel.uid, rule_id)))
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
    section = SimpleNamespace(view=SimpleNamespace(panel=panel))
    ChecksSection.catalogue(section, "R01")
    ChecksSection.catalogue(section)
    check("a job's findings (a rule's link, the Rule catalogue button): the catalogue of its tab, at the rule (no dialog of its own any more)",
          reached == [(11, "R01"), (11, "")], reached)
    from slurp.web.scriptview import ScriptView
    ScriptView.catalogue(SimpleNamespace(panel=panel), "S07")
    check("the script view's: likewise", reached[-1] == (11, "S07"), reached)
    web_help.catalogue(view, "B02")
    check("the help's: the tab shown", reached[-1] == (11, "B02"), reached)
    from slurp.web import guides
    g = SimpleNamespace(panel=panel)
    guides.GuidesView.clicked(g, SimpleNamespace(args="#rule:U05"))
    check("the guides': the tab's", reached[-1] == (11, "U05"), reached)
    check("the old dialog is gone", not hasattr(__import__("slurp.web.job_checks", fromlist=["x"]), "Catalogue"))
  simulate(core, scenario)


def test_a_guides_link_and_the_subtab_closed(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  event = held_facts(core, monkeypatch)
  core.facts[11] = facts()
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      catalogue.open_catalogue(panel)
    rules = view_of(panel, "rules")
    await drawn(core, rules, 1)
    emit(rules.doc, "click", "#guides:numa-placement")
    ok = await until(core, lambda: view_of(panel, "guides") is not None, 2)
    check("a link into the guides: the guides of the tab, at that heading", ok and view_of(panel, "guides").anchor == "numa-placement")
    with view.area:
      panel.close_view("rules")
      panel.close_view("guides")
    event.set()
    await asyncio.sleep(0.3)
    check("closed while the facts are asked: not drawn again, nothing said", rules.drawn == 1 and "rules" not in panel.views)
    event.clear()
    with view.area:
      catalogue.open_catalogue(panel)
    user.client.delete()
    event.set()
    await asyncio.sleep(0.3)
    check("…the page gone: nothing logged", not errors(caplog), errors(caplog))
  simulate(core, scenario)
