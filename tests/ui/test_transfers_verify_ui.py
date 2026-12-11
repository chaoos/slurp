"""Verify in a transfer's details: the manager's (its button waits while one goes on, also one another view started: a
browser's), started through the manager, its result said by the terminal"""
import asyncio

from slurp.transfer import model as M
from slurp.transfer.manager import Manager
from slurp.ui.app import Slurp
from slurp.ui.screens.transfers import TransferScreen


async def until(pilot, cond, seconds=10):
  for _ in range(int(seconds / 0.1)):
    if cond():
      return True
    await pilot.pause(0.1)
  return cond()


def test_verify_of_another_view(check, monkeypatch):
  asked = []
  monkeypatch.setattr(Manager, "verify", lambda manager, t, done: asked.append(done))

  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 50)) as pilot:
      await pilot.pause(0.5)
      ref = M.tab_ref(app.clusters[0])
      t = M.Transfer(M.new_id(), "copy", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"},
                     route="rclone-here", runs_on="slurp")
      app.transfers.add(t)
      app.open_transfer(t); await pilot.pause(0.8)
      s = app.screen
      verify = s.query_one("#xd-verify")
      check("Verify: there, to click", isinstance(s, TransferScreen) and verify.display and not verify.disabled)
      app.transfers.verifying.add(t.id) # (as another view of it, a browser's, started one)
      check("one started elsewhere goes on: it waits", await until(pilot, lambda: verify.disabled, 3))
      app.transfers.verifying.discard(t.id)
      check("…until it ended", await until(pilot, lambda: not verify.disabled, 3))
      verify.press(); await pilot.pause(0.3)
      check("a click: started through the manager, verifying", len(asked) == 1 and t.id in app.transfers.verifying and verify.disabled
            and t.log[-1][1] == "verifying (rclone check) …", (asked, t.log[-1:]))
      said = []
      app.notify = lambda message, **kw: said.append((message, kw.get("title"), kw.get("severity")))
      asked[0]((True, "everything of the sources is on the destination, the same")); await pilot.pause(0.3)
      check("its end: said by the terminal, titled with the transfer", said == [("everything of the sources is on the destination, the same",
                                                                                "copy: Verify", "information")], said)
      check("…in its log, and Verify to click again", t.log[-1][1].startswith("verified: everything") and t.id not in app.transfers.verifying
            and await until(pilot, lambda: not verify.disabled, 3), t.log[-1:])
      await pilot.press("q")
  asyncio.run(main())
