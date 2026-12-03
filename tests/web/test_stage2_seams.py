"""The parts of M5's stage 2 together, each the real one (NiceGUI's simulated browsers, the app's own commands over
the stand-in app: fake_categories.py, fake_actions.py, fake_options.py): ☰ Menu → Categories → a category → Rules… →
the rules' list → New… → Save → the category's numbers follow; Apply now moving jobs → the category's subtabs and the
job list follow; a job view's Category → its category's subtab → In the job list → the job list filtered; ☰ Menu →
Options → a rule muted → the open job view checks again without it; two browsers: a rename in one (the other's
subtab follows, its Notes… then says the category is gone), two Options dialogs (decision L2.3: neither reverts the
other); a tab closed while its categories subtab, a dialog of it, the rules' list or a dialog over it is open: all end,
nothing raises or is logged as an error."""
import logging

import pytest

from categorykit import choose as menu, opened, until, view_of, with_categories
from endpointkit import button, dialogs, field, top
from nicekit import emit
from rulekit import click as press_in, fields, form, listed, rows, type_in, with_testid
from tabskit import came_through, notes
from test_actions import job, local_tab
from test_categories_page import changes, click_node, info, keys, press, window_of
from test_options_page import open_dialog
from test_options_together import two_pages
from test_page_checks import Lab, a_tab, no_checks_kept, sections, summary, titles  # noqa: F401 (no_checks_kept: an autouse fixture)
from test_page_checks import open_job as open_checked_job

pytest.importorskip("nicegui")

from slurp import categoryview as CV, joblist  # noqa: E402
from slurp.config import load_config  # noqa: E402
from slurp.web import categories, category_rules  # noqa: E402


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

def category_cell(panel, jid):
  """The Category cell of the job list's row of the job"""
  row = next((r for r in panel.jobs.table.rows if r["key"] == jid), None)
  return "".join(p["t"] for p in row["category"]) if row else None

async def the_window(core, user, view, uid=11):
  """☰ Menu → Categories, the tab shown -> its window, once it has read the tab"""
  with view.area:
    panel = view.show_cluster(uid)
  menu(user, "categories")
  await until(core, lambda: window_of(panel) is not None and window_of(panel).facts is not None, 2)
  return panel, window_of(panel)


def test_a_rule_made_and_applied_from_the_categories_window(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel, win = await the_window(core, user, view)
    check("☰ Menu → Categories: the window of the tab shown, in its subtab", win is not None and panel.subtabs.value == "categories")
    with view.area: # (as a job's Category opens it: a subtab of its own)
      categories.open_categories(panel, "proj X/production")
    production = window_of(panel, "proj X/production")
    await until(core, lambda: production is not None and production.asked, 2)
    check("…a category's own subtab", production is not None and sorted(keys(production)) == ["8000", "9001", "9002"], production and keys(production))
    with view.area:
      panel.subtabs.set_value("categories")
    click_node(win, "CI")
    await until(core, lambda: win.path == "CI", 2)
    check("CI chosen in the tree: its numbers name its rule, no job in it", "Rules ci-[0-9]+: matches 1 of the job list" in info(win) and keys(win) == [],
          info(win))
    emit(win.rules, "click", {})
    rules = await listed(user, core)
    check("Rules…: the rules' list of web/category_rules.py, over the window", rules is not None and [r[2] for r in rows(rules)] == ["ci-[0-9]+"],
          rules and rows(rules))
    press_in(rules, "New…")
    f = await form(user, core)
    pattern, path, scope, _on = fields(f)
    check("New…: its form, into the category chosen in the window", f is not None and path.value == "CI", path.value)
    type_in(pattern, "prod-[0-9]+")
    scope.value = "all"
    press_in(f, "Save")
    ok = await until(core, lambda: with_testid(user, "rule-form") is None and len(rows(rules)) == 2, 2)
    check("Save: the rule made through the app, in the list", ok and changes(core)[-1][0] == "set_rule" and rows(rules)[1][2] == "prod-[0-9]+", rows(rules))
    ok = await until(core, lambda: "prod-[0-9]+: matches 2 of the job list" in info(win), 2)
    check("…the category's numbers under the list follow at once (the tab's jobs pushed)", ok, info(win))
    press_in(rules, "Apply now…")
    await until(core, lambda: with_testid(user, "rule-apply") is not None, 2)
    press_in(with_testid(user, "rule-apply"), "Also move the 2 in another")
    ok = await until(core, lambda: "2 jobs put in CI" in notes(user), 2)
    check("Apply now…, also those in another category: moved through the app, said", ok and changes(core)[-1][0] == "apply_rule"
          and daint.categories.category_of("9001") == "CI", notes(user)[-2:])
    ok = await until(core, lambda: sorted(keys(win)) == ["9001", "9002"], 2)
    check("…the window shown follows: CI has the two", ok, keys(win))
    panel.subtabs.set_value("jobs") # (a hidden job list is drawn when it is shown)
    panel.show_subtab("jobs")
    ok = await until(core, lambda: category_cell(panel, "9001") == "CI" and category_cell(panel, "9002") == "CI", 2)
    check("…the job list follows (shown): their category", ok, (category_cell(panel, "9001"), category_cell(panel, "9002")))
    press_in(rules, "Close")
    await until(core, lambda: not dialogs(user), 2)
    with view.area:
      panel.subtabs.set_value("category proj X/production")
    ok = await until(core, lambda: keys(production) == ["8000"], 2)
    check("…the category's other subtab, shown again: without them", ok and "1 job put in it" in info(production), (keys(production), info(production)))
    with view.area:
      panel.subtabs.set_value("categories")
    await until(core, lambda: win.shown, 2)
    await press(core, win, win.in_list)
    ok = await until(core, lambda: panel.subtabs.value == "jobs" and sorted(r["key"] for r in panel.jobs.table.rows) == ["9001", "9002"], 2)
    check("In the job list: the job list of the page, filtered to CI", ok and panel.jobs.filter == "cat:CI",
          (panel.subtabs.value, panel.jobs.filter, [r["key"] for r in panel.jobs.table.rows]))
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_a_job_views_category_and_in_the_job_list(check, core, monkeypatch, caplog):
  from nicegui import ui
  from test_actions import open_job
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  Lab(monkeypatch).environment.set() # (the job view's load and checks: nothing asked of this machine)
  local = local_tab(core, job("9001", name="sim"), job("9002", "PENDING", name="other", reason="Priority"))
  local.categories.assign(["9001"], "proj/runs", {"9001": "sim"})
  joblist.assign_categories(local)
  core.sacct = {"9001": [local.jobs["9001"]]}
  async def scenario(user, server):
    view = await opened(user, server, core)
    await user.should_see("2 queued")
    shown = await open_job(user, "9001")
    link = next((e for e in shown.info.descendants() if isinstance(e, ui.label) and e.text == "proj/runs"), None) if shown else None
    check("a job's view (web/jobview.py): its category is a link", link is not None and "cursor-pointer" in link.classes, shown and shown.info)
    emit(link, "click", {})
    panel = view.panels[10]
    ok = await until(core, lambda: window_of(panel, "proj/runs") is not None and window_of(panel, "proj/runs").asked, 2)
    win = window_of(panel, "proj/runs")
    check("…a click: the categories window at it, in a subtab of its own (web/categories.py)", ok and panel.subtabs.value == "category proj/runs"
          and win.path == "proj/runs" and keys(win) == ["9001"], panel.subtabs.value)
    await press(core, win, win.in_list)
    ok = await until(core, lambda: panel.subtabs.value == "jobs" and [r["key"] for r in panel.jobs.table.rows] == ["9001"], 2)
    check("In the job list: the Jobs subtab, filtered to the category", ok and panel.jobs.filter == "cat:proj/runs"
          and panel.jobs.filter_input.value == "cat:proj/runs", (panel.subtabs.value, [r["key"] for r in panel.jobs.table.rows]))
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_a_rule_muted_in_options_checks_the_open_job_again(check, core, monkeypatch, tmp_path, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  lab = Lab(monkeypatch)
  lab.environment.set()
  a_tab(core, tmp_path, "9005")
  made = sections(monkeypatch)
  async def scenario(user, server):
    await opened(user, server, core)
    came_through(user, server, "w1")
    open_checked_job(user, "9005")
    ok = await until(core, lambda: made and any(t.startswith("✖ R01") for t in titles(made[0])) and summary(made[0]).endswith("(the script as submitted)"), 5)
    check("a job's view, its checks: R01 among the findings", ok, made and titles(made[0]))
    ran = len(lab.checks)
    dialog = await open_dialog(user, core)
    check("☰ Menu → Options: the dialog (web/options.py)", dialog is not None)
    dialog.rules["R01"].set_value(True)
    emit(button(top(user), "Save"), "click", {})
    ok = await until(core, lambda: not dialogs(user) and "R01" in (load_config().get("checks_muted") or []), 3)
    check("R01 muted and saved: written in the config", ok, load_config().get("checks_muted"))
    ok = await until(core, lambda: len(lab.checks) > ran and titles(made[0]) and not any(" R01 " in t for t in titles(made[0])), 5)
    check("…the open job view checks again (the job's ChecksSection), without R01", ok and len(made) == 1, titles(made[0]))
    check("…said in the page and in the terminal, with who did it", "options saved" in notes(user)
          and any(n[0] == "options saved from a browser (through web link w1): Muted rules" for n in core.xfer.notes), core.xfer.notes[-2:])
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_two_browsers(check, core, caplog):
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_categories(core)
  async def scenario(user, other, server):
    view, theirs = view_of(user), view_of(other)
    _panel, one = await the_window(core, user, view)
    _panel2, two = await the_window(core, other, theirs)
    for win in (one, two):
      click_node(win, "proj X/production")
    await until(core, lambda: one.path == two.path == "proj X/production", 2)
    emit(two.notes_edit, "click", {})
    await until(core, lambda: dialogs(other), 2)
    check("the other page has the category's Notes… open", len(dialogs(other)) == 1)
    emit(one.rename, "click", {})
    await until(core, lambda: dialogs(user), 2)
    field(top(user), CV.NAME_PLACEHOLDER).value = "proj X/prod"
    emit(button(top(user), "Rename"), "click", {})
    ok = await until(core, lambda: one.path == "proj X/prod" and two.path != "proj X/production", 2)
    check("a rename in one page: it shows the new path; the other's subtab follows (the category it showed is gone)", ok
          and two.path == "proj X" and "prod" in str(two.tree.props["nodes"]), (one.path, two.path))
    top(other).submit("written meanwhile")
    gone = categories.GONE.format("proj X/production")
    ok = await until(core, lambda: gone in notes(other), 2)
    check("…the other's Notes… then: said that the category is not there any more, nothing written (not made again)", ok
          and not [c for c in changes(core) if c[0] == "note"] and "proj X/production" not in daint.categories.paths, notes(other)[-2:])
    mine = await open_dialog(user, core)
    yours = await open_dialog(other, core)
    type_in(mine.fields["web_shell_minutes"], "9")
    type_in(yours.fields["link_relay"], "pinggy")
    emit(button(top(user), "Save"), "click", {})
    ok = await until(core, lambda: not dialogs(user) and yours.changed_line.visible, 3)
    check("two Options dialogs: one saves; the other follows (its untouched field takes the new value)", ok
          and yours.fields["web_shell_minutes"].value == "9" and yours.fields["link_relay"].value == "pinggy")
    emit(button(top(other), "Save"), "click", {})
    ok = await until(core, lambda: not dialogs(other), 3)
    c = load_config()
    check("…then the other's Save: both changes kept, neither reverted (L2.3)", ok and c.get("web_shell_minutes") == 9 and c.get("link_relay") == "pinggy",
          {k: c.get(k) for k in ("web_shell_minutes", "link_relay")})
    check("no error", not errors(caplog), errors(caplog))
  two_pages(core, scenario)


@pytest.mark.parametrize("what", ["the window", "New's name", "the rules", "a rule's form", "Apply now's question", "a rule's Delete question"])
def test_the_tab_closed_meanwhile(check, core, caplog, what):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel, win = await the_window(core, user, view)
    click_node(win, "CI")
    await until(core, lambda: win.path == "CI", 2)
    if what == "New's name":
      emit(win.new, "click", {})
      await until(core, lambda: dialogs(user), 2)
    elif what != "the window":
      emit(win.rules, "click", {})
      rules = await listed(user, core)
      if what == "a rule's form":
        press_in(rules, "New…")
        await form(user, core)
      elif what == "Apply now's question":
        press_in(rules, "Apply now…")
        await until(core, lambda: with_testid(user, "rule-apply") is not None, 2)
      elif what == "a rule's Delete question":
        press_in(rules, "Delete")
        await until(core, lambda: with_testid(user, "rule-question") is not None, 2)
    opened_dialogs = list(dialogs(user))
    check(f"{what}: open", what == "the window" or opened_dialogs, len(opened_dialogs))
    count, asked = len(notes(user)), len(changes(core))
    await core.tab_close(11, by="w2")
    ok = await until(core, lambda: 11 not in view.rows and not dialogs(user) and user.client.id not in category_rules.OPEN, 3)
    check("another view closes the tab: the subtab, its dialogs, the rules' list and what is over it go with it", ok and win.gone()
          and all(d.is_deleted or not d.value for d in opened_dialogs), (list(view.rows), len(dialogs(user))))
    check("…the window's asks of Slurm stopped", ("category_jobs_stop", (user.client.id, "categories")) in core.calls)
    check("…the page hears who closed the tab, and nothing more; nothing is changed", notes(user)[count:] == ["tab daint closed from a browser (through web link w2)"]
          and len(changes(core)) == asked, notes(user)[count:])
    await until(core, lambda: False, 0.3)
    check("nothing raised, nothing logged as an error", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)
