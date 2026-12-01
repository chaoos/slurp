"""The terminal's Delete of a transfer whose subtab is open, refused by the manager (a check of it began, or it runs,
by a browser's click after the question was asked): said, and its subtab stays (it closed, and the transfer was
still there); deleted: its subtab closes"""
import asyncio

from slurp.transfer import model as M
from slurp.ui.app import Slurp
from slurp.ui.screens.transfers import TransferScreen


def test_a_refused_delete_leaves_the_subtab(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      ref = M.tab_ref(app.clusters[0])
      t = M.Transfer(M.new_id(), "one", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"})
      app.transfers.add(t)
      app.open_transfer(t); await pilot.pause(0.8)
      said = []
      app.notify = lambda message, **kw: said.append((message, kw.get("title"), kw.get("severity")))
      check("its subtab is open", app.transfer_view(t) is not None and isinstance(app.screen, TransferScreen))
      app.transfers.checking.add(t.id) # (a check of it began meanwhile: a browser's)
      app.delete_transfer(t); await pilot.pause(0.4)
      check("Delete refused by the manager (it is being checked by now): said, the transfer is there", said == [("wait for its check to end", "one", "warning")]
            and app.transfers.get(t.id) is t, said)
      check("…and its subtab stays, shown", app.transfer_view(t) is not None and isinstance(app.screen, TransferScreen) and app.screen.transfer is t,
            (app.transfer_view(t), app.screen))
      app.transfers.checking.discard(t.id)
      t.state = "running"
      said.clear()
      app.delete_transfer(t); await pilot.pause(0.4)
      check("one that runs by now: the same", said == [("pause it first", "one", "warning")] and app.transfer_view(t) is not None, said)
      t.state = "paused"
      said.clear()
      app.delete_transfer(t); await pilot.pause(0.6)
      check("deleted: it is gone, and its subtab with it", app.transfers.get(t.id) is None and app.transfer_view(t) is None
            and not isinstance(app.screen, TransferScreen) and said == [], (said, app.screen))
      await pilot.press("q")
  asyncio.run(main())
