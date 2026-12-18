"""The overview of a tab without Slurm whose jobs were not loaded yet (Local shown only in a browser, never selected in
the TUI): "No Slurm available" in place of Jobs, as every other tab, from the overview's own answer (cluster_info found
no Slurm); a Reload's load of the jobs still looks again (load_worker)"""
import asyncio

from slurp.ui.app import Slurp
from slurp.ui.screens.overview import OverviewScreen
from slurp.ui.webcore_overview import overview_snapshot

from test_health_machine import no_slurm # noqa: F401 (the fixture: a PATH without Slurm)


def test_the_overview_says_no_slurm(check, no_slurm): # noqa: F811
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      local = app.cluster
      for _ in range(100):
        await pilot.pause(0.05)
        if local.loader is None and not app.overview_waiters and not local.overview.get("loading"):
          break
      # (as before any load of its jobs: nothing known of Slurm there)
      local.no_slurm = local.slurm_found = False
      local.overview = {}
      check("not known yet: Jobs offered", not overview_snapshot(app, local)["no_slurm"])
      app.load_overview(local, force=True)
      for _ in range(100):
        await pilot.pause(0.1)
        if local.overview.get("info") is not None:
          break
      await pilot.pause(0.3)
      check("the overview found no Slurm: the tab knows it, a page's overview says No Slurm available",
            local.no_slurm and overview_snapshot(app, local)["no_slurm"], local.overview.get("info"))
      if isinstance(app.screen, OverviewScreen):
        q = app.screen.query("#ov-no-slurm")
        check("…the terminal's overview too", q and q.first().display and "No Slurm available" in str(q.first().render()))
      check("…a later load of the jobs still looks again", not local.slurm_found)
  asyncio.run(main())
