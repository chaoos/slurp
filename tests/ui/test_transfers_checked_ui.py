"""The terminal's Edit…, Delete and Save of a transfer that is being checked (Check again, Run now's check first):
refused with why, as of one that runs (its check's result is for the settings as they are, and Run now's ends with a
run)"""
import asyncio

from slurp.transfer import model as M
from slurp.ui.app import Slurp
from slurp.ui.screens.transfers import TransfersScreen


def test_edit_delete_and_save_wait_for_the_check(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      ref = M.tab_ref(app.clusters[0])
      t = M.Transfer(M.new_id(), "one", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"})
      app.transfers.add(t)
      app.show_transfers(); await pilot.pause(0.6)
      said = []
      app.notify = lambda message, **kw: said.append((message, kw.get("title"), kw.get("severity")))
      app.transfers.checking.add(t.id) # (a check of it under way)
      await pilot.press("e"); await pilot.pause(0.3)
      check("Edit… while it is checked: refused, said; no wizard", isinstance(app.screen, TransfersScreen)
            and said == [("wait for its check to end: a transfer that is being checked cannot be changed", "one", "warning")], (app.screen, said))
      said.clear()
      await pilot.press("delete"); await pilot.pause(0.3)
      check("Delete: the same; no question", isinstance(app.screen, TransfersScreen) and said == [("wait for its check to end", "one", "warning")]
            and app.transfers.get(t.id) is t, (app.screen, said))
      said.clear()
      edited = M.Transfer(t.id, "not this", dict(t.source), dict(t.dest))
      app.wizard_done({"transfer": edited}, t); await pilot.pause(0.3)
      check("Save of a wizard that was open when the check began: refused, said", t.name == "one" and len(said) == 1
            and said[0][0].startswith("wait for its check to end: a transfer that is being checked cannot be changed") and said[0][1:] == ("not this", "warning"), said)
      app.transfers.checking.discard(t.id)
      said.clear()
      app.delete_transfer(t); await pilot.pause(0.3)
      check("the check ended: Delete deletes", app.transfers.get(t.id) is None and said == [], said)
      await pilot.press("q")
  asyncio.run(main())
