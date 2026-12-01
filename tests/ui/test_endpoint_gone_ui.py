"""Connect on the card of a transfer whose endpoint was deleted: the terminal says that it was deleted (it said
"(deleted): endpoints of the kind ? are not there yet")"""
import asyncio

from slurp import endpointview as EV
from slurp.transfer import endpoints as E, model as M
from slurp.ui.app import Slurp
from slurp.ui.screens.transfers import TransferScreen


def test_connect_of_a_deleted_endpoint_says_so(check):
  check("what Connect does of an end whose endpoint was deleted: said", EV.connect_step(EV.data_of(E.deleted("gone"))) ==
        ("say", "this endpoint was deleted", "warning", "Endpoints", None))
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 50)) as pilot:
      await pilot.pause(0.5)
      ref = M.tab_ref(app.clusters[0])
      t = M.Transfer(M.new_id(), "to the cloud", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "gone", "name": "cloud", "path": "/in"},
                     route="rclone-here")
      app.transfers.add(t)
      app.open_transfer(t); await pilot.pause(0.8)
      s = app.screen
      said = []
      app.notify = lambda message, **kw: said.append((message, kw.get("title"), kw.get("severity")))
      s.connect_end(t, "dst"); await pilot.pause(0.3)
      check("the terminal's card: Connect says that the endpoint was deleted", isinstance(s, TransferScreen)
            and said == [("this endpoint was deleted", "Endpoints", "warning")], said)
      await pilot.press("q")
  asyncio.run(main())
