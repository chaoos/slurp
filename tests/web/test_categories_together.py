"""The categories window of one tab in two browsers (web/categories.py; NiceGUI's simulated browser): the categories
are the tab's, so what one page changes the other's window shows at once (the app pushes the tab's jobs), and its job
list too; what each page chose, marked and asked of Slurm is its own. Against the app's own read of the tab
(category_facts) and its change as the fake app makes it (fake_actions.py: on the store as it is then, the views
told)."""
import pytest

from categorykit import opened, until, view_of, with_categories
from endpointkit import button, dialogs, field, top
from nicekit import emit
from test_categories_page import changes, click_node, jobs_asks, keys, mark, press, said, window

pytest.importorskip("nicegui")

from slurp import categoryview as CV  # noqa: E402


def test_two_pages(check, core):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  local, daint, jureca = with_categories(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      second = view_of(other)
      one = await window(core, view, path="proj X/production")
      two = await window(core, second, path="proj X/production")
      ok = await until(core, lambda: one.asked and two.asked, 2)
      viewers = sorted({c[3] for c in jobs_asks(core)})
      check("each page asks Slurm with its own viewer", ok and viewers == sorted([(user.client.id, "category proj X/production"),
            (other.client.id, "category proj X/production")]), viewers)
      mark(one, "9001")
      check("marks are the page's own", one.marked == {"9001"} and not two.marked and two.categorize.text == "Categorize…")
      click_node(two, "CI")
      await until(core, lambda: two.path == "CI", 2)
      check("so is the category chosen", one.path == "proj X/production")
      await press(core, one, one.new)
      dialog = await until(core, lambda: dialogs(user), 2) and top(user)
      field(dialog, CV.NAME_PLACEHOLDER).value = "proj X/production/again"
      emit(button(dialog, "Make it"), "click", {})
      ok = await until(core, lambda: "again" in str(two.tree.props["nodes"]), 2)
      check("a category made in one page: the other's tree follows at once, its choice stays", ok and two.path == "CI", two.path)
      check("…said only where it was made (as the terminal tells none of it)", not said(other) or "again" not in " ".join(said(other)), said(other))
      click_node(two, "proj X/production/again")
      await until(core, lambda: two.path == "proj X/production/again", 2)
      await press(core, one, one.delete)
      dialog = await until(core, lambda: dialogs(user), 2) and top(user)
      emit(button(dialog, "Delete"), "click", {})
      ok = await until(core, lambda: two.path == "proj X/production", 2)
      check("the category shown in the other deleted: it shows the one it was in", ok and changes(core)[-1] == ["delete", "proj X/production/again"], two.path)
      await press(core, two, two.hide)
      ok = await until(core, lambda: one.hide.text == "Show jobs in this category in the job list", 2)
      check("hidden in one: the other's button says Show", ok and changes(core)[-1] == ["hide", "proj X/production", True, True])
      jobs = view.panels[11].jobs
      check("…the other page's job list, hidden (its Categories shown): not drawn again meanwhile, only marked", await until(core, lambda: jobs.dirty, 2))
      view.panels[11].subtabs.set_value("jobs")
      view.panels[11].show_subtab("jobs")
      check("…shown: it leaves its jobs out", await until(core, lambda: "9001" not in [r["key"] for r in jobs.table.rows], 2))
      mark(one, "9001")
      await press(core, one, one.take_out)
      ok = await until(core, lambda: "9001" not in keys(two), 2)
      check("a job taken out in one: gone from the other's table", ok and changes(core)[-1] == ["unassign", ["9001"]], keys(two))
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)
