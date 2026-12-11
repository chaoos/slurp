"""Closing and adding tabs from a browser, as slurp's terminal sees it (ui/webcore_tabs.py behind the web UI's + and
✕: web/tabsbar.py), against the real app: a browser closes the tab the terminal shows, with a subtab of the
terminal's open in it (the question counts it; the terminal goes back to the tab it showed before); a browser closes
the last tab (the terminal says that there are none) and adds one again (the terminal shows it: the only one)."""
import asyncio

from test_web_core_tabs import heard, home, said, until, values, web_runs  # noqa: F401 (home: the fixture)

from slurp.ui.app import Slurp


def test_a_browser_closes_the_tab_the_terminal_shows(check, home):  # noqa: F811
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      core, pushed, server = web_runs(app)
      first = app.clusters[0]
      app.add_cluster({"destination": "", "name": "Second"})
      app.add_cluster({"destination": "", "name": "Third"})
      await pilot.pause(0.2)
      second, third = app.clusters[1:]
      app.select_cluster(0)
      await pilot.pause(0.1)
      app.select_cluster(2)
      await pilot.pause(0.1)
      app.select_cluster(1)
      await until(pilot, lambda: app.cluster is second)
      from slurp.ui.screens.files import open_path
      from slurp.ui.screens.script import ScriptScreen
      open_path(app, ["Second"], str(home / "job.sh"))
      ok = await until(pilot, lambda: isinstance(app.screen, ScriptScreen) and app.screen.ctx is not None)
      server.showing.update(p1=second.uid, p2=first.uid)
      asked = await core.tab_close_question(second.uid, "p1")
      check("✕ in a browser, of the tab the terminal shows with a subtab open in it: the question counts what ends there", ok and app.cluster is second
            and asked == {"name": "Second", "question": ("Close the tab Second?", "This ends its job list and its other subtabs (1) in slurp's terminal. It closes in every view: "
            "in slurp's terminal and in every browser, with the shells and subtabs each has open in it (slurp's terminal shows it now).", "Close tab")}, asked)
      check("Close tab: closed; the terminal goes back to the tab it showed before, on its first subtab", await core.tab_close(second.uid, by="w1") == ""
            and app.clusters == [first, third] and app.cluster is third and not isinstance(app.screen, ScriptScreen), (app.clusters, app.cluster_index, app.screen))
      text = "tab Second closed from a browser (through web link w1)"
      check("…the terminal and every browser hear who closed it; the pages have the tabs left", await heard(pilot, app, text) and said(pushed)[-1] == ("Second", text, "information", 8)
            and [r["id"] for r in said(pushed, "tabs")[-1]] == [first.uid, third.uid], said(pushed)[-1])
      # ---- the last tab, and a new one
      check("a browser closes every tab", await core.tab_close(third.uid, by="") == "" and await core.tab_close(first.uid, by="") == "" and app.clusters == [])
      await pilot.pause(0.2)
      check("…the terminal says that there are none; the pages have no tab", app.main.has_class("-no-tabs") and said(pushed, "tabs")[-1] == []
            and said(pushed)[-1] == (first.name, f"tab {first.name} closed from a browser", "information", 8), (app.main.classes, said(pushed)[-1]))
      got = await core.tab_add(values(), by="w1")
      await pilot.pause(0.2)
      check("+ in a browser while there is no tab: the terminal shows the new one (the only one)", len(app.clusters) == 1 and got == {"uid": app.clusters[0].uid, "name": "Local"}
            and app.cluster is app.clusters[0] and not app.main.has_class("-no-tabs") and [r["id"] for r in said(pushed, "tabs")[-1]] == [got["uid"]], (got, app.main.classes))
  asyncio.run(main())
