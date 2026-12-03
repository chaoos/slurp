"""What M5's stage 4 gives its parts (web/menu.py, web/view.py, web/update.py, web/help.py; NiceGUI's simulated
browser): the ☰ menu's entries in the terminal's order, each reaching its part's entry point, for the tab shown (from
Transfers: that tab first), no Quit anywhere (decision R3); the header's version, its ⬆ while a newer slurp is known and
its dialog (the command, Copy, Skip this version), Check for updates; ? slurp; a tab's overview and a closable Jobs
(start_page, ✕, the menu's Job list, the subtab shown before when one closes); the ? of every view and its help."""
import ast
import logging
import pathlib

import pytest

from categorykit import choose, opened, until, with_categories
from endpointkit import button, dialogs, text_of, top

pytest.importorskip("nicegui")

from fake_stage4 import fake_pypi  # noqa: E402
from nicekit import emit  # noqa: E402
from slurp import VERSION_TEXT, helptexts, update  # noqa: E402
from slurp.web import about, catalogue, clusterinfo, files, guides, menu, quota, scratch  # noqa: E402


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

def by_testid(user, testid):
  from nicegui import ui
  return [e for e in user.client.elements.values() if e.props.get("data-testid") == testid and not isinstance(e, ui.tooltip)]


def test_the_menu_reaches_the_parts(check, core, monkeypatch, caplog):
  from nicegui import ui
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  reached = []
  async def health(panel):
    reached.append(("health", panel.uid))
  async def open_quota(panel):
    reached.append(("quota", panel.uid))
  async def open_about(view):
    reached.append(("about", None))
  monkeypatch.setattr(clusterinfo, "open_health", health)
  monkeypatch.setattr(quota, "open_quota", open_quota)
  monkeypatch.setattr(scratch, "open_scratch", lambda panel: reached.append(("scratch", panel.uid)))
  monkeypatch.setattr(guides, "open_guides", lambda panel, anchor="": reached.append(("guides", panel.uid)))
  monkeypatch.setattr(catalogue, "open_catalogue", lambda panel, rule_id="": reached.append(("catalogue", panel.uid, rule_id)))
  monkeypatch.setattr(about, "open_about", open_about)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    for action, expected in (("cluster_info", ("health", 11)), ("quota", ("quota", 11)), ("scratch", ("scratch", 11)),
                             ("guides", ("guides", 11)), ("rule_catalogue", ("catalogue", 11, "")), ("about", ("about", None))):
      choose(user, action)
      ok = await until(core, lambda: reached and reached[-1] == expected, 2)
      check(f"{action}: its part's entry point, for the tab shown", ok, reached)
    with view.area:
      view.show_transfers()
    choose(user, "quota")
    ok = await until(core, lambda: len(reached) == 7, 2)
    check("…from Transfers: the tab shown before is shown first (as the terminal's)", ok and reached[-1] == ("quota", 11) and not view.in_transfers)
    check("no Quit: not in the menu, not in its actions, nowhere in the page (R3)", "quit" not in menu.ACTIONS
          and all(item is None or item[0] != "quit" for item in menu.ITEMS)
          and not [e for e in user.client.elements.values() if "Quit" in (getattr(e, "text", "") or "")])
    header = next(e for e in user.client.elements.values() if isinstance(e, ui.header))
    check("the header: slurp's version beside its name, as the terminal's title", [e.text for e in by_testid(user, "version")] == [VERSION_TEXT]
          and by_testid(user, "version")[0] in header.descendants())
    emit(by_testid(user, "about")[0], "click", {})
    ok = await until(core, lambda: reached[-1] == ("about", None), 2)
    check("? slurp in the header: About", ok)
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_no_tab(check, core):
  from test_pages import simulate
  core.rows.clear()
  async def scenario(user, server):
    view = await opened(user, server, core)
    check("no tab: what acts on a tab cannot be chosen; Options, Check for updates and About can",
          not any(view.menu_items[a].enabled for a in ("job_list", "cluster_info", "quota", "scratch", "guides", "rule_catalogue"))
          and all(view.menu_items[a].enabled for a in ("options", "check_updates", "about")))
  simulate(core, scenario)


def test_updates(check, core, monkeypatch):
  from test_pages import simulate
  with_categories(core)
  monkeypatch.delenv("SLURP_NO_UPDATE_CHECK", raising=False)
  async def scenario(user, server):
    await opened(user, server, core)
    up = by_testid(user, "update")[0]
    check("no newer slurp known: no ⬆", not up.visible)
    fake_pypi(monkeypatch, "99.0.0")
    choose(user, "check_updates")
    ok = await until(core, lambda: dialogs(user), 3)
    d = top(user)
    text = text_of(d) if ok else ""
    check("Check for updates: a newer one, its dialog: the terminal's, said for a browser", ok and update.title("99.0.0") in text
          and update.installed("pip", web=True).split(" To ")[1] in text and update.RESTART_WEB in text and "(q;" not in text, text)
    check("…the command to copy, as it was installed", by_testid(user, "update-command") and update.how_to_update()[1] in by_testid(user, "update-command")[0].content)
    check("…the header's ⬆ in every page", await until(core, lambda: up.visible and up.text == "⬆ slurp 99.0.0", 2), up.text)
    check("…its ?", [e for e in d.descendants() if e.props.get("data-testid") == "help-UpdateScreen"])
    emit(button(d, update.SKIP), "click", {})
    ok = await until(core, lambda: not dialogs(user), 3)
    check("Skip this version: kept (the app's skip_version), the dialog closes, the ⬆ goes", ok and core.xfer.new_version is None and not up.visible)
    from slurp.config import load_config
    check("…the config's update_skip, the terminal told who did it", load_config().get("update_skip") == "99.0.0"
          and any("skipped from a browser" in n[0] for n in core.xfer.notes), core.xfer.notes)
    await until(core, lambda: False, 0.3)
    check("…the page that skipped says its own words, once", [m for m in said(user) if "no reminder" in m] == [update.skipped_text("99.0.0")],
          said(user))
    core.xfer.new_version = "99.0.1"
    core.xfer.update_changed()
    await until(core, lambda: up.visible, 2)
    core.xfer.skip_version("99.0.1") # (the terminal's Skip)
    ok = await until(core, lambda: update.skipped_text("99.0.1", "in slurp's terminal") in said(user), 2)
    check("another view's Skip: every other page is told, with who did it", ok and not up.visible, said(user))
    fake_pypi(monkeypatch, update.current())
    choose(user, "check_updates")
    ok = await until(core, lambda: any("is the newest" in m for m in said(user)), 3)
    check("…the newest: said, no dialog", ok and not dialogs(user), said(user))
    fake_pypi(monkeypatch, None)
    choose(user, "check_updates")
    ok = await until(core, lambda: update.NO_ANSWER in said(user), 3)
    check("…offline: said", ok, said(user))
  simulate(core, scenario)

def said(user):
  return list(user.notify.messages)


def test_overview_and_a_closable_jobs(check, core, caplog):
  from test_pages import simulate
  from slurp.web.overview import OverviewView
  caplog.set_level(logging.WARNING)
  with_categories(core)
  core.start = "overview"
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    panel = view.panels[11]
    check("start_page: the overview: shown first, Jobs not open (as the terminal)", panel.subtabs.value == "overview" and not panel.jobs_tab.visible
          and isinstance(panel.overview, OverviewView) and panel.fixed["overview"].visible and not panel.jobs.box.visible)
    await until(core, lambda: ("overview", 11) in [c[:2] for c in core.calls], 2)
    await until(core, lambda: False, 0.3)
    check("…the real overview of a connected tab: no error", not errors(caplog), errors(caplog))
    choose(user, "job_list")
    ok = await until(core, lambda: panel.subtabs.value == "jobs", 2)
    check("the menu's Job list: Jobs opened and shown", ok and panel.jobs_tab.visible and panel.jobs.box.visible)
    with view.area:
      files.open_text(panel, "t", "a text", "hello") # (a subtab that asks nothing of the tab's fake connection)
    with view.area:
      panel.show_jobs()
      panel.close_jobs()
    check("✕ of Jobs: the subtab shown before it (the text), as the terminal", panel.subtabs.value == "text t" and not panel.jobs_tab.visible)
    with view.area:
      panel.close_view("text t")
    check("…the last one closed: the overview", panel.subtabs.value == "overview")
    with view.area:
      panel.show_jobs()
      files.open_text(panel, "t", "a text", "hello") # (a subtab that asks nothing of the tab's fake connection)
      panel.show_overview()
      panel.show_subtab("text t")
      panel.subtabs.set_value("text t")
      panel.close_view("text t")
    check("a subtab closed: the one shown before it", panel.subtabs.value == "overview", panel.subtabs.value)
  simulate(core, scenario)
  core.start = "jobs"
  async def jobs_first(user, server):
    view = await opened(user, server, core)
    panel = view.panels[view.shown]
    check("start_page jobs: Jobs shown first, the overview there too", panel.subtabs.value == "jobs" and panel.jobs_tab.visible
          and "overview" in panel.fixed)
  simulate(core, jobs_first)


def test_the_help_of_a_view(check, core, monkeypatch):
  from test_pages import simulate
  with_categories(core)
  monkeypatch.setattr("slurp.helptexts_web.WEB_HELP", {"ArrayScreen": ("Array window", "One job array, **said for a browser**.")})
  reached = []
  monkeypatch.setattr(catalogue, "open_catalogue", lambda panel, rule_id="": reached.append(rule_id))
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel = view.panels[view.shown]
    found = [e for e in panel.jobs.box.descendants() if e.props.get("data-testid") == "help-MainScreen"]
    check("the job list's ?", found and found[0].props.get("label") == "?", found and found[0].props)
    emit(found[0], "click", {})
    ok = await until(core, lambda: dialogs(user), 2)
    d = top(user)
    text = " ".join(getattr(e, "content", "") or "" for e in d.descendants())
    check("…its help: the terminal's text, marked as not yet reworded, then what is true everywhere", ok and "# Job list" in text
          and helptexts.NOT_REWORDED in text and "## Everywhere" in text, text[:300])
    from slurp.resources.icons import ICONS
    rules = button(d, f"{ICONS['rules'][0]} Rule catalogue")
    check("…Guides and Rule catalogue in it, as the terminal's", button(d, f"{ICONS['docs'][0]} Guides") is not None and rules is not None)
    emit(rules, "click", {})
    ok = await until(core, lambda: reached == [""] and not dialogs(user), 2)
    check("…Rule catalogue: the catalogue of the tab (web/catalogue.py), the help closed", ok, reached)
    from slurp.web.help import help_markdown
    title, md = help_markdown("ArrayScreen")
    check("a view with the web's wording: it, not marked", title == "Array window" and "said for a browser" in md and helptexts.NOT_REWORDED not in md.split("## Everywhere")[0])
  simulate(core, scenario)


# every view and dialog of the web UI, with the key of its help (the terminal's VIEW_HELP, or the web's WEB_VIEWS): its
# module builds the ? (help_button in its bar, help_corner in its dialog's corner); About has none (as the terminal's)
HELP_OF = {
  "joblist": ["MainScreen"], "jobview": ["JobScreen"], "arrayview": ["ArrayScreen"], "pager": ["FileScreen"], "markdownview": ["MarkdownScreen"],
  "dirview": ["DirScreen", "OpenDirScreen"], "scriptview": ["ScriptScreen", "ConfirmScreen", "SubmitScriptScreen"],
  "coreview": ["CoreScreen", "GdbCommandScreen"], "shells": ["ShellChoiceScreen"], "transferlist": ["TransfersScreen"],
  "transferview": ["TransferScreen"], "transfer_runs": ["TransferRunsScreen", "TransferRunScreen"],
  "transferwizard": ["TransferWizard", "TransferLoginScreen"], "endpoints": ["EndpointsScreen", "EndpointScreen"],
  "endpoint_forms": ["NewEndpointScreen", "RcloneEndpointScreen", "GlobusEndpointScreen", "GlobusLoginScreen"],
  "linklist": ["LinksList", "ConfirmScreen"], "linkwindow": ["LinkScreen", "ConfirmScreen", "ExtendScreen", "WebEndingScreen", "HelperSetupScreen"],
  "linksetup": ["LinkSetupScreen"], "drive": ["DriveScreen"], "connwindow": ["ConnectionScreen"], "sshform": ["AddClusterScreen"],
  "categories": ["CategoriesScreen", "NameScreen"], "category_rules": ["RulesScreen", "ConfirmScreen", "ApplyRuleScreen", "RuleFormScreen"],
  "options": ["OptionsScreen"], "newscript": ["NewScriptScreen"], "interactive": ["InteractiveJobScreen"], "cancel": ["CancelScreen"],
  "job_actions": ["RestartScreen", "RunArrayScreen", "NotesScreen", "CategorizeScreen"], "job_checks": ["PlacementScreen"],
  "job_diagnostics": ["DiagnosticsScreen", "NodeChoiceScreen"], "filepick": ["FilePickScreen"], "pathpick": ["PickPathsScreen"],
  "sitepick": ["SiteClusterScreen"], "sshcheck": ["SshCheckScreen"], "sshbrowse": ["FilePickScreen"], "tabsbar": ["ConfirmScreen"],
  "transfer_login": ["TransferLoginScreen"], "findings_list": ["FixPreviewScreen"], "update": ["UpdateScreen"],
  "overview": ["OverviewScreen"], "clusterinfo": ["ClusterInfoScreen"], "quota": ["QuotaScreen"], "scratch": ["ScratchScreen"],
  "h5view": ["H5Screen"], "catalogue": ["RuleCatalogueScreen"], "guides": ["GuidesScreen"],
}

def test_every_view_has_its_help(check):
  import slurp.web
  web = pathlib.Path(slurp.web.__file__).parent
  for module, keys in HELP_OF.items():
    tree = ast.parse((web / f"{module}.py").read_text())
    found = [node.args[0].value for node in ast.walk(tree) if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("help_button", "help_corner")
             and node.args and isinstance(node.args[0], ast.Constant)]
    check(f"{module}: the ? of each of its views and dialogs", sorted(found) == sorted(keys), found)
    check(f"…{module}'s keys have a help (the terminal's or the web's)", all(k in helptexts.VIEW_HELP or k in helptexts.WEB_VIEWS for k in keys))
  source = (web / "shells.py").read_text()
  check("a shell's ? is its own help (ⓘ Help: the terminal's ? of a shell is its terminal help too)", 'data-testid="help-TerminalScreen"' in source)
  dialogs_without = []
  for path in web.glob("*.py"):
    text = path.read_text()
    if ("asking()" in text or "ui.dialog()" in text) and "ui.card()" in text and path.stem not in HELP_OF and path.stem not in (
        "job_actions", "clipboard", "job_progress", "help", "about", "busy"): # (busy: the card while a dialog is prepared)
      dialogs_without.append(path.stem)
  check("every other module with a dialog is listed", dialogs_without == [], dialogs_without)
