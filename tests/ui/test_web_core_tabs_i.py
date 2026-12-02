"""The app's side of the tabs in a browser, what the parts of M5's stage 1 left (against the real app, as
test_web_core_tabs.py): Disconnect of a tab from the Endpoints of a browser says who did it, as Disconnect of its
connection window; the terminal hears of a browser's Reconnect or Disconnect of a tab it does not show, titled with
the tab, as it hears everything else that happens to a tab (a browser only while it shows the tab)."""
import asyncio

from slurp.transfer import endpoints as E
from slurp.ui.app import Slurp
from test_web_core_tabs import NOWHERE, heard, home, notes, said, until, values, web_runs  # noqa: F401 (home: a fixture)


def test_disconnect_from_the_endpoints_says_who(check, home):  # noqa: F811
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
        core, pushed, server = web_runs(app)
        first = app.clusters[0]
        await core.tab_add(values(**NOWHERE, name="nowhere"), by="w1")
        remote = app.clusters[-1]
        check("a tab added from a browser: the terminal shows its own", app.cluster is first and remote.connection is not None)
        done = await core.endpoint_disconnect(E.tab_id(remote), by="w1")
        text = "nowhere: disconnected from a browser (through web link w1): it stays so until Connect or Reconnect"
        check("Disconnect of the tab in a browser's Endpoints: its session ends", done is True and remote.connection.state == "closed" and not remote.connection.wanted,
              (done, remote.connection.state))
        check("…the browsers showing the tab are told who did it (it said: from a browser, without the web link)", said(pushed, "notice")[-1] == ("nowhere", text, "information"),
              said(pushed, "notice")[-1:])
        check("…the terminal too, though it shows another tab: titled with the tab, as its other notices of a tab", await heard(pilot, app, text)
              and [str(n.title) for n in app._notifications if str(n.message) == text] == ["nowhere"], notes(app))
        remote.connection.wanted = True
        done = await core.endpoint_disconnect(E.tab_id(remote), window=True)
        check("…without a web link known: from a browser", done is True and said(pushed, "notice")[-1][1]
              == "nowhere: disconnected from a browser: it stays so until Connect or Reconnect", said(pushed, "notice")[-1:])
      finally:
        for cluster in list(app.clusters):
          if cluster.connection is not None:
            cluster.connection.wanted = False
            cluster.connection.close()
  asyncio.run(main())
