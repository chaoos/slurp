"""The terminal while a Verify of a transfer goes on (any view's: also one a browser started): Run now, Edit… and
Delete are refused with why, Continue too; the buttons of its details wait"""
import asyncio

from slurp.transfer import model as M
from slurp.ui.app import Slurp
from slurp.ui.screens.transfers import TransferScreen, TransfersScreen


async def until(pilot, cond, seconds=5):
  for _ in range(int(seconds / 0.1)):
    if cond():
      return True
    await pilot.pause(0.1)
  return cond()


def test_run_edit_and_delete_wait_for_the_verify(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 50)) as pilot:
      await pilot.pause(0.5)
      ref = M.tab_ref(app.clusters[0])
      t = M.Transfer(M.new_id(), "one", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"},
                     route="rclone-here", plan={"routes": {"rclone-here": {"ok": True}}})
      app.transfers.add(t)
      started = []
      monkeypatch.setattr(app.transfers, "start", lambda t: started.append(t.id))
      app.show_transfers(); await pilot.pause(0.6)
      said = []
      app.notify = lambda message, **kw: said.append((message, kw.get("title"), kw.get("severity")))
      app.transfers.verifying.add(t.id) # (a Verify of it under way: another view's, a browser's)
      await pilot.press("s"); await pilot.pause(0.3)
      check("Run now while it is verified: no run, said", not started and said == [("wait for its Verify to end", "one", "warning")], (started, said))
      said.clear()
      await pilot.press("e"); await pilot.pause(0.3)
      check("Edit…: refused, said; no wizard", isinstance(app.screen, TransfersScreen)
            and said == [("wait for its Verify to end: a transfer that is being verified cannot be changed", "one", "warning")], (app.screen, said))
      said.clear()
      await pilot.press("delete"); await pilot.pause(0.3)
      check("Delete: the same; no question", isinstance(app.screen, TransfersScreen) and said == [("wait for its Verify to end", "one", "warning")]
            and app.transfers.get(t.id) is t, (app.screen, said))
      said.clear()
      t.state = "paused"
      await pilot.press("c"); await pilot.pause(0.3)
      check("Continue of a paused one: the same", not started and said == [("wait for its Verify to end", "one", "warning")], (started, said))
      t.state = "new"
      app.open_transfer(t); await pilot.pause(0.8)
      s = app.screen
      run = s.query_one("#xd-run")
      check("its details: Run now waits, its tooltip says for what", isinstance(s, TransferScreen) and await until(pilot, lambda: run.disabled)
            and run.tooltip == "its Verify goes on: after it", run.tooltip)
      app.transfers.verifying.discard(t.id)
      check("the Verify ended: Run now to click, its tooltip with its key", await until(pilot, lambda: not run.disabled) and run.tooltip == "a run now (s)", run.tooltip)
      await pilot.press("s"); await pilot.pause(0.3)
      check("…and it runs", started == [t.id], started)
      await pilot.press("q")
  asyncio.run(main())
