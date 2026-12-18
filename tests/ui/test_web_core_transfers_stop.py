"""The web UI stops (W off, its last link ended) while pages show transfers: what they showed is no longer shown
(the manager looked at their runs every few seconds for as long as slurp ran, unless each page's goodbye arrived)"""
import asyncio
import types

from slurp.transfer import model as M
from slurp.ui.app import Slurp


async def until(pilot, cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return cond()


def test_what_the_pages_showed_ends_with_the_web_ui(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        server = types.SimpleNamespace(running=True, pages={"p1": "", "p2": ""}, keep_fresh=lambda: None, socket_ok=lambda: True,
                                       push=lambda uid, topic, data=None: None)
        app.webui.server = server
        core = app.webui.core
        core.loop = asyncio.get_running_loop()
        ref = M.tab_ref(app.clusters[0])
        t = M.Transfer(M.new_id(), "one", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"})
        app.transfers.add(t)
        await core.transfers_shown(("p1", "transfers"), [t.id])
        await core.transfers_shown(("p2", "transfers"), [t.id], endpoints=True)
        await pilot.pause(1.3)
        check("two pages show a transfer, one the endpoints: shown, as long as the web UI runs", t.id in app.transfers.shown and len(core.transfer_viewers) == 2,
              core.transfer_viewers)
        server.running = False # (W off: no page said that it went)
        ok = await until(pilot, lambda: not core.transfer_viewers, 4)
        check("the web UI stopped: no page shows anything any more", ok, core.transfer_viewers)
        check("…the transfer is no longer shown (its run is looked at as one nobody shows)", t.id not in app.transfers.shown and len(app.transfers.shown) == 0,
              list(app.transfers.shown))
        server.running, server.pages = True, {"p3": ""}
        await core.transfers_shown(("p3", "transfers"), [t.id])
        check("it runs again, a new page shows it: shown once", t.id in app.transfers.shown and list(core.transfer_viewers) == [("p3", "transfers")])
        await core.transfers_shown(("p3", "transfers"))
        check("…and no longer when that page shows none", t.id not in app.transfers.shown)
      finally:
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())
