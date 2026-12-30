"""helptexts, about, update's texts, the catalogue's sections (neutral, both frontends): the terminal's help texts by
view, the web's wording or the terminal's marked as not reworded, About's facts without the app, Update's words"""
import types

from slurp import about, helptexts, update
from slurp.checks import engine as checks


def test_help(check, monkeypatch):
  check("the terminal's texts by view", "Job list" == helptexts.VIEW_HELP["MainScreen"][0] and helptexts.EVERYWHERE.strip())
  from slurp.ui.screens import help as H
  check("…importable from the terminal's module as before", H.VIEW_HELP is helptexts.VIEW_HELP and H.EVERYWHERE is helptexts.EVERYWHERE)
  monkeypatch.setattr("slurp.helptexts_web.WEB_HELP", {})
  title, text, reworded = helptexts.web_help("JobScreen")
  check("no web wording yet: the terminal's, not reworded", (title, reworded) == ("Job window", False) and text == helptexts.VIEW_HELP["JobScreen"][1].strip())
  monkeypatch.setattr("slurp.helptexts_web.WEB_HELP", {"JobScreen": ("Job view", "A job.")})
  check("…the web's own", helptexts.web_help("JobScreen") == ("Job view", "A job.", True))
  check("a view of the web's own", helptexts.web_help("LinksList")[0] == "Links and drives")


def test_about(check, monkeypatch):
  monkeypatch.setattr("slurp.links.holder.under_holder", lambda: False)
  cluster = types.SimpleNamespace(name="daint", destination="me@daint", connection=None)
  facts = about.about_facts(about.WEB_VIEW, cluster)
  check("the facts without the app: the view and the tab given", facts["view"] == about.WEB_VIEW and facts["tab"].startswith("daint: SSH me@daint")
        and facts["version"] and facts["host"], facts)
  text = about.about_text(facts)
  check("as text, its sections", "The machine slurp runs on" in text and "This slurp" in text)
  check("as Markdown, with another text", about.about_markdown(facts, "WEB TEXT").splitlines()[1] == "WEB TEXT")


def test_update_words(check):
  check("the terminal's words, the web's", update.installed("pipx").endswith("run in a terminal:") and update.installed("pipx", web=True).endswith("on the machine slurp runs on:")
        and "(q;" in update.restart() and "q;" not in update.restart(web=True) and "quit slurp in its terminal" in update.restart(web=True))
  check("found: the title bar, the header", "title bar" in update.found_text("9.9") and "header" in update.found_text("9.9", web=True))
  check("skipped, with who", update.skipped_text("9.9") == "no reminder of slurp 9.9 (a newer one is said again)"
        and update.skipped_text("9.9", "from a browser").endswith(": skipped from a browser"))


def test_catalogue_sections(check):
  sections = checks.rules_sections()
  ids = [s["id"] for s in sections]
  check("the top, the categories, each rule", ids[0] == "" and all(r in ids for r in checks.RULES) and sections[0]["markdown"].startswith("# Rule catalogue"))
  check("no facts: none inactive", not any(s["inactive"] for s in sections))
  facts = checks.Facts()
  facts.stacks = {"uenv"}
  inactive = {s["id"] for s in checks.rules_sections(facts, "lab") if s["inactive"]}
  check("facts without modules: the module rules inactive", inactive and all(checks.RULES[i].stack not in ("any", "uenv") for i in inactive), inactive)
  check("search: the ids that match", checks.rules_search("") == [] and set(checks.rules_search("gpu")) <= set(checks.RULES) and checks.rules_search("gpu"))
