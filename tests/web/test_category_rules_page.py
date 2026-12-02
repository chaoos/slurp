"""The rules of a tab's categories in a browser (web/category_rules.py; NiceGUI's simulated browser, the app's own
category_facts over the stand-in app, its changes applied at once and pushed to the pages as the app does): the list
(its rows, the rule chosen and its detail, none yet, the buttons that cannot act without rules), New… (the preview as
it is typed, the red line, the category of the window), Edit… (unchanged: nothing; changed: its "after" as categoryview
says), On / off, Delete (the terminal's question), Apply now… (nothing to do, the two choices, Cancel, how many were
put in), another browser's changes while the list is open, a rule deleted elsewhere, the tab closed."""
import logging

import pytest

from categorykit import opened, until, with_categories
from endpointkit import dialogs, text_of
from nicekit import emit
from rulekit import (button, changes, chosen, choose, click, detail, double_click, error, fields, form, listed, open_list, preview,
                     preview_classes, rows, table_of, type_in, with_testid)
from tabskit import notes

pytest.importorskip("nicegui")

from slurp import categoryview as CV  # noqa: E402
from slurp.cluster import categories as cat  # noqa: E402
from slurp.web import category_rules  # noqa: E402

R1 = ("r1", "●", "ci-[0-9]+", "CI", "in no category", "1 (1 not in it)") # (daint's rule as the list shows it)


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]


def test_the_list(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    task = open_list(view)
    rules = await listed(user, core)
    check("Rules…: the list of the tab's rules, the terminal's title and note (they run by themselves when the job list loads)",
          rules is not None and CV.RULES_TITLE in text_of(rules) and CV.RULES_NOTE in text_of(rules))
    check("…its rows: on, the pattern, the category, what it takes, how many of the job list it matches now", rows(rules) == [R1], rows(rules))
    columns = [c["label"] for c in table_of(rules).columns]
    check("…the terminal's columns", columns == ["On", "Job names", "Category", "Takes", "Matches now"], columns)
    check("…the first rule chosen, its detail under the list", chosen(rules) == ["r1"] and detail(rules).startswith("ci-[0-9]+ → CI  (jobs in no category)")
          and "matches 1 job of the job list: 1 in no category" in detail(rules), (chosen(rules), detail(rules)))
    check("…the bar above it: New…, Edit…, On / off, Delete, Apply now…, each enabled, with the terminal's tooltips without its keys",
          all(button(rules, w) is not None and button(rules, w).enabled for w in ("New…", "Edit…", "On / off", "Delete", "Apply now…"))
          and tooltip(button(rules, "Edit…")) == "the rule selected" and tooltip(button(rules, "Apply now…")) == CV.rule_tip("apply", web=True))
    await core.change_categories(11, ["set_rule", cat.rule_entry({"id": "r2", "pattern": "prod-[0-9]+", "category": "proj X/production", "scope": "all"})], "test")
    ok = await until(core, lambda: len(rows(rules)) == 2, 3)
    check("a rule made elsewhere: the list follows, the rule chosen stays chosen", ok and rows(rules)[1][:5] == ("r2", "●", "prod-[0-9]+", "proj X/production", "all (moves)")
          and rows(rules)[1][5] == "2" and chosen(rules) == ["r1"], rows(rules))
    choose(rules, "r2")
    ok = await until(core, lambda: chosen(rules) == ["r2"], 2)
    check("a click on a row chooses it: its detail", ok and detail(rules).startswith("prod-[0-9]+ → proj X/production  (all jobs)")
          and "2 in proj X/production already" in detail(rules), detail(rules))
    for rid in ("r1", "r2"):
      await core.change_categories(11, ["drop_rule", rid], "test")
    ok = await until(core, lambda: not rows(rules), 3)
    check("no rules: the terminal's words; only New… can act", ok and detail(rules) == CV.NO_RULES and button(rules, "New…").enabled
          and not any(button(rules, w).enabled for w in ("Edit…", "On / off", "Delete", "Apply now…")), detail(rules))
    click(rules, "Close")
    ok = await until(core, lambda: task.done(), 2)
    check("Close closes it", ok and with_testid(user, "rules") is None)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def tooltip(b):
  """The tooltip of a button (NiceGUI's: an element beside it, aimed at it)"""
  from nicegui import ui
  return next((e.text for e in b.client.elements.values() if isinstance(e, ui.tooltip) and e.props.get("target") == f"#{b.html_id}"), None)


def test_no_categories_read_or_no_tab(check, core):
  from test_pages import simulate
  local, daint, jureca = with_categories(core)
  daint.categories = None
  async def scenario(user, server):
    view = await opened(user, server, core)
    task = open_list(view)
    ok = await until(core, lambda: task.done(), 2)
    check("the categories not read yet: said (in the browser's words), no list", ok and not dialogs(user)
          and CV.not_read(web=True) in notes(user), notes(user))
    task = open_list(view, uid=99)
    ok = await until(core, lambda: task.done(), 2)
    check("a tab that is closed: said", ok and not dialogs(user) and "its tab is closed" in notes(user), notes(user))
  simulate(core, scenario)


def test_new_rule(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    open_list(view, category="proj X/production")
    rules = await listed(user, core)
    click(rules, "New…")
    f = await form(user, core)
    pattern, path, scope, on = fields(f)
    check("New…: the form over the list, the terminal's title and fields; the category of the categories window", f is not None
          and CV.FORM_NEW in text_of(f) and path.value == "proj X/production" and scope.value == "new" and on.value is True
          and pattern.props.get("label") == "Job names that match" and pattern.props.get("placeholder") == "ci-[0-9]+", text_of(f)[:200])
    check("…the preview asks for a pattern", preview(f) == CV.FORM_EMPTY, preview(f))
    type_in(pattern, "prod-[0-9]")
    ok = await until(core, lambda: preview(f).startswith("matches 2 jobs"), 2)
    check("the preview follows the typing: what it matches, examples, what it takes", ok
          and preview(f) == "matches 2 jobs of the job list: 2 in proj X/production already\ne.g. prod-1, prod-2", preview(f))
    type_in(path, "CI")
    scope.value = "all"
    ok = await until(core, lambda: "moved" in preview(f) or "these 2" in preview(f), 2)
    check("…the category and which jobs too", ok and preview(f).startswith("matches 2 jobs of the job list: 2 in another category")
          and "it takes these 2, when the job list loads next" in preview(f), preview(f))
    type_in(pattern, "prod-[")
    ok = await until(core, lambda: "not a regular expression" in preview(f), 2)
    check("a pattern that is no regular expression: said in red", ok and "text-red-8" in preview_classes(f)[0], preview_classes(f))
    click(f, "Save")
    ok = await until(core, lambda: error(f), 2)
    check("…Save: refused in the form's red line, the form stays, nothing is changed", ok and error(f).startswith("not a regular expression")
          and with_testid(user, "rule-form") is f and not changes(core), error(f))
    type_in(pattern, "")
    check("…the red line goes as soon as something is typed", error(f) == "")
    click(f, "Save")
    ok = await until(core, lambda: error(f), 2)
    check("an empty pattern: refused", ok and error(f) == "give the rule a pattern of job names (ci-[0-9]+)", error(f))
    type_in(pattern, "prod-[0-9]")
    type_in(path, "auto/prod")
    scope.value = "new"
    emit(pattern, "keydown.enter", {})
    ok = await until(core, lambda: changes(core) and len(rows(rules)) == 2, 3)
    made = daint.categories.rules[-1] if ok else {}
    check("Enter in a field saves: the rule made through the app; new jobs: those above the newest of the job list", ok
          and changes(core)[-1] == ["set_rule", made] and made["pattern"] == "prod-[0-9]" and made["category"] == "auto/prod"
          and made["scope"] == "new" and made["on"] and made["after"] == 9010 and with_testid(user, "rule-form") is None, made)
    check("…the list shows it, chosen", rows(rules)[1][2:5] == ("prod-[0-9]", "auto/prod", "new jobs") and chosen(rules) == [made["id"]], rows(rules))
    click(rules, "New…")
    f = await form(user, core)
    click(f, "Cancel")
    ok = await until(core, lambda: with_testid(user, "rule-form") is None, 2)
    check("Cancel: nothing", ok and len(changes(core)) == 1)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_edit_and_on_off(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_categories(core)
  daint.categories.rules[0].update(after=5000) # (no "made": an older file's rule, as categorykit's r1)
  async def scenario(user, server):
    view = await opened(user, server, core)
    open_list(view, category="proj X/production")
    rules = await listed(user, core)
    click(rules, "Edit…")
    f = await form(user, core)
    pattern, path, scope, on = fields(f)
    check("Edit…: the form of the rule chosen (its own category, not the window's)", f is not None and CV.FORM_CHANGE in text_of(f)
          and (pattern.value, path.value, scope.value, on.value) == ("ci-[0-9]+", "CI", "uncategorized", True)
          and preview(f).startswith("matches 1 job of the job list: 1 in no category"), preview(f))
    click(f, "Save")
    ok = await until(core, lambda: with_testid(user, "rule-form") is None, 2)
    check("…unchanged: Save does nothing", ok and not changes(core))
    double_click(rules, "r1")
    f = await form(user, core)
    check("a double click on a row: its form", f is not None and fields(f)[0].value == "ci-[0-9]+")
    pattern, path, scope, on = fields(f)
    type_in(pattern, "ci-.*")
    click(f, "Save")
    ok = await until(core, lambda: changes(core), 2)
    rule = daint.categories.rule("r1")
    check("…changed: saved through the app; it starts again (in no category: all the jobs, its \"after\" 0), its \"made\" its own", ok
          and changes(core)[-1][0] == "set_rule" and rule["pattern"] == "ci-.*" and rule["after"] == 0 and rule["made"] == ""
          and chosen(rules) == ["r1"], rule)
    click(rules, "On / off")
    ok = await until(core, lambda: not daint.categories.rule("r1")["on"], 2)
    await until(core, lambda: rows(rules)[0][1] == "○ off", 2)
    check("On / off: off (kept, it does nothing)", ok and rows(rules)[0][1] == "○ off" and "(jobs in no category, off)" in detail(rules), rows(rules))
    click(rules, "On / off")
    ok = await until(core, lambda: daint.categories.rule("r1")["on"], 2)
    check("…on again, only if the rule is there then (deleted meanwhile: not made again)", ok and changes(core)[-1][1]["on"] is True and changes(core)[-1][2] is True, changes(core)[-1])
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_delete(check, core):
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    open_list(view)
    rules = await listed(user, core)
    click(rules, "Delete")
    await until(core, lambda: with_testid(user, "rule-question") is not None, 2)
    q = with_testid(user, "rule-question")
    check("Delete: the terminal's question", q is not None and text_of(q).startswith("Delete the rule ci-[0-9]+ → CI?The jobs it put in stay in the category."),
          q and text_of(q))
    click(q, "No")
    ok = await until(core, lambda: with_testid(user, "rule-question") is None, 2)
    check("…No: nothing", ok and not changes(core) and rows(rules) == [R1])
    click(rules, "Delete")
    await until(core, lambda: with_testid(user, "rule-question") is not None, 2)
    click(with_testid(user, "rule-question"), "Delete")
    ok = await until(core, lambda: not rows(rules), 2)
    check("…Delete: the rule dropped through the app, the list empty (nothing said of the rule this page deleted)", ok
          and changes(core) == [["drop_rule", "r1"]] and detail(rules) == CV.NO_RULES and not any("deleted meanwhile" in n for n in notes(user)), notes(user))
  simulate(core, scenario)


def test_apply_now(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_categories(core)
  daint.categories.set_rule(cat.rule_entry({"id": "r2", "pattern": "prod-[0-9]+", "category": "CI", "scope": "all"}))
  async def scenario(user, server):
    view = await opened(user, server, core)
    open_list(view)
    rules = await listed(user, core)
    click(rules, "Apply now…")
    await until(core, lambda: with_testid(user, "rule-apply") is not None, 2)
    a = with_testid(user, "rule-apply")
    check("Apply now…: the terminal's dialog: what it matches, to which jobs", a is not None and "Apply ci-[0-9]+ → CI now" in text_of(a)
          and "matches 1 job of the job list: 1 in no category" in text_of(a), a and text_of(a))
    check("…none in another category: one choice besides Cancel", [b.text for b in buttons_of(a)] == ["Cancel", "Put the 1 in no category in CI"],
          [b.text for b in buttons_of(a)])
    click(a, "Cancel")
    ok = await until(core, lambda: with_testid(user, "rule-apply") is None, 2)
    check("…Cancel: nothing", ok and not changes(core))
    click(rules, "Apply now…")
    await until(core, lambda: with_testid(user, "rule-apply") is not None, 2)
    click(with_testid(user, "rule-apply"), "Put the 1 in no category in CI")
    ok = await until(core, lambda: "1 job put in CI" in notes(user), 2)
    check("…put in: through the app, said with how many", ok and changes(core)[-1][0] == "apply_rule" and changes(core)[-1][1] == "r1"
          and changes(core)[-1][3] is False and daint.categories.category_of("9004") == "CI", notes(user))
    count = len(notes(user))
    click(rules, "Apply now…")
    ok = await until(core, lambda: len(notes(user)) > count, 2)
    check("nothing to do: said, no dialog", ok and notes(user)[-1] == "nothing to do: the 1 jobs it matches are in CI already"
          and with_testid(user, "rule-apply") is None, notes(user)[-1:])
    choose(rules, "r2")
    await until(core, lambda: chosen(rules) == ["r2"], 2)
    click(rules, "Apply now…")
    await until(core, lambda: with_testid(user, "rule-apply") is not None, 2)
    a = with_testid(user, "rule-apply")
    labels = [(b.text, b.enabled) for b in buttons_of(a)]
    check("jobs in another category: also moving them is the terminal's question; none in no category: that choice cannot be made",
          labels == [("Cancel", True), ("Also move the 2 in another", True), ("Put the 0 in no category in CI", False)], labels)
    click(a, "Also move the 2 in another")
    ok = await until(core, lambda: "2 jobs put in CI" in notes(user), 2)
    check("…moved: said", ok and changes(core)[-1][3] is True and daint.categories.category_of("9001") == "CI")
    await until(core, lambda: rows(rules)[1][5] == "2", 2)
    check("…the list follows: what each matches now", rows(rules)[1][5] == "2", rows(rules))
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def buttons_of(dialog):
  from nicegui import ui
  return [b for b in dialog.descendants() if isinstance(b, ui.button)]


def test_an_answer_of_the_app_said(check, core):
  """What the app says of a change (the cluster cannot be reached, a change refused) is said on the page; the list
  stays"""
  from test_pages import simulate
  with_categories(core)
  offline = "the cluster cannot be reached: the change is kept on the machine slurp runs on and written to the cluster with the next load"
  core.category_answer = {"done": True, "result": "r1", "notices": [(offline, "warning", "daint", 8)]}
  async def scenario(user, server):
    view = await opened(user, server, core)
    open_list(view)
    rules = await listed(user, core)
    click(rules, "On / off")
    ok = await until(core, lambda: offline in notes(user), 2)
    check("the app's words, said", ok and with_testid(user, "rules") is rules)
    core.category_answer = {"done": False, "result": None, "notices": [("the rule is gone (deleted meanwhile?)", "error", None, None)]}
    click(rules, "Apply now…")
    await until(core, lambda: with_testid(user, "rule-apply") is not None, 2)
    click(with_testid(user, "rule-apply"), "Put the 1 in no category in CI")
    ok = await until(core, lambda: "the rule is gone (deleted meanwhile?)" in notes(user), 2)
    check("…not done: nothing more is said (no count)", ok and not any("put in" in n for n in notes(user)), notes(user))
  simulate(core, scenario)


def test_a_rule_deleted_elsewhere(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_categories(core)
  daint.categories.set_rule(cat.rule_entry({"id": "r2", "pattern": "prod-[0-9]+", "category": "CI", "scope": "all"}))
  async def scenario(user, server):
    view = await opened(user, server, core)
    open_list(view)
    rules = await listed(user, core)
    click(rules, "Edit…")
    f = await form(user, core)
    type_in(fields(f)[0], "ci-x[0-9]+")
    await core.change_categories(11, ["drop_rule", "r1"], "test")
    ok = await until(core, lambda: len(rows(rules)) == 1, 2)
    check("the rule chosen deleted in another view: said, the row in its place chosen", ok and chosen(rules) == ["r2"]
          and "the rule ci-[0-9]+ → CI was deleted meanwhile, in another view" in notes(user), notes(user))
    calls = len(changes(core))
    click(f, "Save")
    ok = await until(core, lambda: error(f), 2)
    check("…its form open here: Save says so, the form stays, nothing is changed", ok and error(f) == category_rules.SAVE_AGAIN
          and len(changes(core)) == calls, error(f))
    click(f, "Save")
    ok = await until(core, lambda: daint.categories.rule("r1") is not None, 2)
    check("…Save again: made again (as the terminal's Save makes it)", ok and daint.categories.rule("r1")["pattern"] == "ci-x[0-9]+"
          and with_testid(user, "rule-form") is None)
    await until(core, lambda: len(rows(rules)) == 2, 2)
    choose(rules, "r2")
    await until(core, lambda: chosen(rules) == ["r2"], 2)
    click(rules, "Apply now…")
    await until(core, lambda: with_testid(user, "rule-apply") is not None, 2)
    await core.change_categories(11, ["drop_rule", "r2"], "test")
    calls = len(changes(core))
    click(with_testid(user, "rule-apply"), "Also move the 2 in another")
    ok = await until(core, lambda: with_testid(user, "rule-apply") is None and notes(user).count("the rule prod-[0-9]+ → CI was deleted meanwhile, in another view") == 1, 2)
    check("Apply now… of a rule deleted while its dialog was open: said once, nothing applied", ok and len(changes(core)) == calls, notes(user))
    count = len(notes(user))
    await core.change_categories(11, ["drop_rule", "r1"], "test")
    await until(core, lambda: not rows(rules), 2)
    await until(core, lambda: False, 0.2)
    check("the last one deleted elsewhere: said once", notes(user)[count:] == ["the rule ci-x[0-9]+ → CI was deleted meanwhile, in another view"], notes(user)[count:])
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_the_tab_closed(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    task = open_list(view)
    rules = await listed(user, core)
    click(rules, "New…")
    f = await form(user, core)
    inner = buttons_of(f)
    count = len(notes(user))
    await core.tab_close(11, by="w2")
    ok = await until(core, lambda: not dialogs(user) and task.done(), 3)
    check("the tab closed by another view: the list and its form go, as closed without an answer", ok and rules.is_deleted and f.is_deleted, dialogs(user))
    check("…the page hears who closed the tab, and nothing more", notes(user)[count:] == ["tab daint closed from a browser (through web link w2)"], notes(user)[count:])
    for b in inner:
      emit(b, "click", {})
    await until(core, lambda: False, 0.3)
    check("…a click of it that comes after does nothing", not changes(core))
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_two_browsers(check, core, caplog):
  """Two pages with the rules of the same tab open: what one changes, the other's list shows at once (the app pushes
  the tab's change to every view); a rule one deletes while the other has it chosen: said there"""
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  from transferkit import view_of
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      open_list(view)
      mine = await listed(user, core)
      open_list(view_of(other))
      theirs = await listed(other, core)
      check("the list in both pages", mine is not None and theirs is not None and rows(mine) == rows(theirs) == [R1])
      click(theirs, "New…")
      f = await form(other, core)
      pattern, path, _scope, _on = fields(f)
      type_in(pattern, "test-[0-9]+")
      type_in(path, "proj X/tests")
      click(f, "Save")
      ok = await until(core, lambda: len(rows(mine)) == 2, 3)
      check("a rule made in the other page: this page's list shows it, its own choice kept", ok and rows(mine)[1][2:5] == ("test-[0-9]+", "proj X/tests", "new jobs")
            and chosen(mine) == ["r1"] and chosen(theirs) == [rows(theirs)[1][0]], rows(mine))
      click(theirs, "On / off")
      ok = await until(core, lambda: rows(mine)[1][1] == "○ off", 3)
      check("…turned off there: off here", ok)
      count = len(notes(other))
      choose(theirs, "r1")
      await until(core, lambda: chosen(theirs) == ["r1"], 2)
      click(mine, "Delete")
      await until(core, lambda: with_testid(user, "rule-question") is not None, 2)
      click(with_testid(user, "rule-question"), "Delete")
      ok = await until(core, lambda: len(rows(theirs)) == 1, 3)
      check("deleted in this page while the other had it chosen: said there, not here", ok
            and notes(other)[count:] == ["the rule ci-[0-9]+ → CI was deleted meanwhile, in another view"]
            and not any("deleted meanwhile" in n for n in notes(user)), (notes(other)[count:], notes(user)))
      check("no error", not errors(caplog), errors(caplog))
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)
