"""The ☰ menu of a page and what M5's stage 2 gives its parts (web/menu.py, web/view.py; NiceGUI's simulated browser):
☰ Menu first in the header, its entries in the terminal's order and groups (only what the web UI has), Categories for
the tab shown (from Transfers: that tab first; no tab: it cannot be chosen), Options; a view's Save of Options said in
every other page, and each page's views told (web/options.py's options_changed); the job list filtered to a category
(TabPanel.show_jobs); the notes' dialog of a category. Against the app's own commands over the stand-in app."""
import logging

import pytest

from categorykit import choose, menu_entries, opened, options_published, until, with_categories
from tabskit import came_through, notes

pytest.importorskip("nicegui")

from slurp.web import categories, menu, options  # noqa: E402


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]


def test_the_menu(check, core, monkeypatch, caplog):
  from nicegui import ui
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_categories(core)
  opened_at, options_opened = [], []
  monkeypatch.setattr(categories, "open_categories", lambda panel, path="": opened_at.append((panel.uid, path)))
  async def open_options(view):
    options_opened.append(view)
  monkeypatch.setattr(options, "open_options", open_options)
  async def scenario(user, server):
    view = await opened(user, server, core)
    header = next(e for e in user.client.elements.values() if isinstance(e, ui.header))
    first = header.default_slot.children[0]
    check("☰ Menu: first in the header (before slurp's logo and the tabs), as the terminal's: its icon", isinstance(first, ui.button) and first.props.get("icon") == "menu"
          and first.props.get("data-testid") == "menu", [type(e).__name__ for e in header.default_slot.children][:4])
    tips = [e.text for e in first.default_slot.children if isinstance(e, ui.tooltip)]
    check("…its tooltip says what is in it", tips == ["job list, health, quota, old files in scratch, interactive job, new job script, "
                                                       "categories, open on a phone, guides, rule catalogue, options, check for updates, about slurp"], tips)
    wide = [e for e in menu_entries(user) if e not in ("", "This slurp in your browser…")]
    check("its entries: the terminal's order and groups, only what the web UI has (no entry that says 'not there'; no Quit: M5's R3)",
          wide == ["Job list", "Health", "Quota", "Old files in scratch", None, "Interactive job", "New job script", None,
                   "Categories", "Open on a phone…", None, "Guides", "Rule catalogue", "Options", "Check for updates", "About slurp"], wide)
    every = menu_entries(user)
    check("…on a phone also what its header has no room for: ⬆ slurp first (hidden: no newer one), This slurp in your browser… after Categories",
          every[0] == "" and not view.update_entry.visible and every[every.index("Categories") + 1] == "This slurp in your browser…"
          and "slurp-narrow" in view.update_entry.classes and "slurp-narrow" in view.narrow_items["web_view"].classes, every)
    check("…each with its testid", sorted(view.menu_items) == ["about", "categories", "check_updates", "cluster_info", "guides", "interactive_job",
                                                               "job_list", "new_script", "options", "phones", "quota", "rule_catalogue", "scratch"]
          and view.menu_items["categories"].props.get("data-testid") == "menu-categories")
    with view.area: # (a test's call has not the page's context)
      view.show_cluster(11)
    choose(user, "categories")
    ok = await until(core, lambda: opened_at, 2)
    check("Categories: the categories window of the tab shown, at all of them", ok and opened_at == [(11, "")], opened_at)
    with view.area:
      view.show_transfers()
    choose(user, "categories")
    ok = await until(core, lambda: len(opened_at) == 2, 2)
    check("…from Transfers: the tab shown before is shown first (as the terminal's)", ok and opened_at[-1] == (11, "") and not view.in_transfers
          and view.shown == 11, (opened_at, view.in_transfers))
    choose(user, "options")
    ok = await until(core, lambda: options_opened, 2)
    check("Options: the dialog of web/options.py, with the page's view", ok and options_opened == [view])
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_no_tab(check, core, monkeypatch):
  from test_pages import simulate
  core.rows.clear()
  opened_at = []
  monkeypatch.setattr(categories, "open_categories", lambda panel, path="": opened_at.append(panel))
  async def scenario(user, server):
    view = await opened(user, server, core)
    check("no tab: Categories cannot be chosen, Options can", not view.menu_items["categories"].enabled and view.menu_items["options"].enabled)
    check("…nor Interactive job and New job script (they act on a tab)", not view.menu_items["interactive_job"].enabled
          and not view.menu_items["new_script"].enabled)
    await menu.categories(view)
    check("…and does nothing when it is all the same", opened_at == [])
  simulate(core, scenario)


def test_options_said_to_every_other_page(check, core, monkeypatch):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  with_categories(core)
  told = []
  monkeypatch.setattr(options, "options_changed", lambda view, data: told.append((view.client.id, data["keys"])))
  async def scenario(user, server):
    await opened(user, server, core)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      came_through(user, server, "w1")
      shown = await core.options()
      check("Options' snapshot for a page: what it shows, the terminal's look marked", shown["values"]["web_shell_minutes"] == "5"
            and "theme" in shown["look"] and shown["values"]["theme"] == "textual-dark", shown["values"])
      answer = await core.options_save({**shown["values"], "web_shell_minutes": "9"}, shown["values"], by="w1", page=user.client.id)
      said = "options saved from a browser (through web link w1): Browser shells: kept after their page goes (minutes)"
      ok = await until(core, lambda: said in notes(other), 2)
      check("a page's Save: the other page is told who did it, the saving page is not (it says its own answer)", answer == {"ok": True, "saved": ["web_shell_minutes"]}
            and ok and said not in notes(user), (notes(user), notes(other)))
      check("…the terminal too", any(n[0] == said for n in core.xfer.notes), core.xfer.notes)
      check("…every page's views are told (web/options.py), the saving one too", sorted(told) == sorted([(user.client.id, ["web_shell_minutes"]),
            (other.client.id, ["web_shell_minutes"])]), told)
      check("…what the app published", options_published(core)[-1] == {"keys": ["web_shell_minutes"], "by": "w1", "said": said, "said_web": said, "page": user.client.id})
      await core.options_mute("R07", True, by="", page=None)
      ok = await until(core, lambda: "rule R07 muted from a browser" in notes(user) and "rule R07 muted from a browser" in notes(other), 2)
      check("a rule muted from a browser (a page not named): every page told; the terminal's windows check again", ok and core.xfer.rechecked == 1)
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)


def test_job_list_of_a_category_and_notes(check, core):
  from nicegui import ui
  from endpointkit import dialogs, top
  from test_pages import simulate
  from slurp.web import job_actions
  with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      panel.show_jobs("cat:proj X/production")
    ok = await until(core, lambda: panel.jobs.filter == "cat:proj X/production", 2)
    check("show_jobs: the Jobs subtab shown, the filter set (the list follows it)", ok and panel.subtabs.value == "jobs"
          and panel.jobs.filter_input.value == "cat:proj X/production" and sorted(r["key"] for r in panel.jobs.table.rows) == ["9001", "9002"],
          (panel.subtabs.value, [r["key"] for r in panel.jobs.table.rows]))
    import asyncio
    async def ask():
      with view.area:
        return await job_actions.notes_dialog(None, "old", what="proj X/production", shown="in the categories view")
    task = asyncio.ensure_future(ask())
    await until(core, lambda: dialogs(user), 2)
    texts = [e.text for e in top(user).descendants() if isinstance(e, ui.label)]
    check("the notes' dialog of a category: its title, where they are shown, no key", texts[:2] == ["Notes of proj X/production",
          "Markdown: # headings, **bold**, - lists, `code`, [links](https://…). Shown in the categories view. Empty: no notes."], texts)
    top(user).submit("new")
    check("…its answer", await task == "new")
  simulate(core, scenario)


def test_a_view_is_told_when_it_is_shown(check, core):
  """A view of a subtab with shown_changed(shown) is told when it is shown or hidden: its subtab chosen or another, its
  tab shown or another, the Transfers tab (what it asks of the cluster only while shown: the categories' jobs)"""
  from test_pages import simulate
  with_categories(core)
  class Told:
    def __init__(self):
      self.said = []
    def shown_changed(self, shown):
      self.said.append(shown)
  async def scenario(user, server):
    view = await opened(user, server, core)
    told = Told()
    with view.area:
      panel = view.show_cluster(11)
      panel.open_view("categories", lambda box: told, "Categories")
    check("opened: shown", told.said == [True], told.said)
    with view.area:
      panel.show_subtab("jobs")
      panel.show_subtab("categories")
    check("another subtab chosen, then it again: hidden, shown", told.said == [True, False, True], told.said)
    with view.area:
      view.show_cluster(10)
      view.show_cluster(11)
      view.show_transfers()
    check("another tab shown, its tab again, Transfers: hidden, shown, hidden", told.said == [True, False, True, False, True, False], told.said)
    with view.area:
      view.show_cluster(11)
      panel.close_view("categories")
    check("closed: not told again (its ended() ends what it does)", told.said == [True, False, True, False, True, False, True], told.said)
  simulate(core, scenario)
