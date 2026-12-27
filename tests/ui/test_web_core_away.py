"""A page of the web UI that is away (a locked phone: kept for minutes, in case it comes back) shows nothing to anybody: the
app asks no cluster and no machine for it (webcore_transfers.py, webcore_tabs.py: pages_away)."""
import asyncio

from slurp.ui.app import Slurp
from test_web_core_transfers import make, until, web_runs


def test_a_transfer_whose_page_is_away(check, monkeypatch):
  import slurp.ui.webcore_transfers as WT
  monkeypatch.setattr(WT, "LOGIN_ASKED_EVERY", 0.5) # (20 s)
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        t = make(app, "one")
        t.route, t.options = "direct-push", {"login": "you"}
        core, _, server = web_runs(app, pages=("p1", "p2"))
        server.away = set()
        asked, shown = [], app.transfers.shown
        def login_state(transfer, done):
          asked.append(transfer.id)
          app.transfers.logins[transfer.id] = ((True, "login1"), WT.time.monotonic())
          done((True, "login1"))
        monkeypatch.setattr(app.transfers, "login_state", login_state)
        details = lambda: core.transfers()["transfers"][t.id]["details"]
        await core.transfers_shown(("p1", "transfers"), [t.id])
        ok = await until(pilot, lambda: len(asked) >= 2, 5)
        check("a page shows it: your login is looked at now and then, its run more often", ok and t.id in shown, asked)
        before = details()
        server.away.add("p1")
        await until(pilot, lambda: t.id not in shown, 3)
        n = len(asked)
        await pilot.pause(2.5)
        check("its page is away: neither", len(asked) == n and t.id not in shown, (n, asked))
        check("…what the page shows stays (it is there when it is back)", details() is not None and details()["login"][0] == before["login"][0], details())
        await core.transfers_shown(("p2", "transfers"), [t.id])
        ok = await until(pilot, lambda: len(asked) > n, 3)
        check("another page shows it too: both again", ok and t.id in shown)
        await core.transfers_shown(("p2", "transfers"))
        check("…and not any more once that one shows something else", t.id not in shown)
        await core.transfers_shown(("p1", "transfers"), [t.id]) # (said just before it went, heard only now)
        check("a page that is away says that it shows it: not counted", t.id not in shown)
        looks, later = [], WT.time.monotonic() + 15
        monkeypatch.setattr(app.transfers, "poll", lambda transfer: (looks.append(transfer.id), app.transfers.polling.discard(transfer.id)))
        app.transfers.followed[t.id] = later # (its run goes on on a cluster; nobody shows it: the next look at it)
        await pilot.pause(1.5)
        check("(its run is not looked at yet)", not looks)
        server.away.clear()
        n = len(asked)
        ok = await until(pilot, lambda: len(asked) > n and t.id in shown, 3)
        check("the page is back: both again", ok)
        check("…its run at once, not when it was due", await until(pilot, lambda: looks, 3) and WT.time.monotonic() < later - 5, looks)
        app.transfers.followed.pop(t.id)
        await core.transfers_shown(("p1", "transfers"))
        check("…counted once: it shows something else, nobody shows it", t.id not in shown, shown.views)
      finally:
        app.webui.server = None
  asyncio.run(main())


def test_a_connection_window_whose_page_is_away(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        core, _, server = web_runs(app, pages=("p1", "p2"))
        server.away = set()
        uid, looked, built = app.clusters[0].uid, [], core.connection_snapshot
        monkeypatch.setattr(core, "connection_snapshot", lambda cluster: looked.append(cluster.uid) or built(cluster))
        await core.connection_shown(("p1", "connection"), uid)
        ok = await until(pilot, lambda: len(looked) >= 3, 5)
        check("a page shows the window: looked at each second", ok)
        server.away.add("p1")
        await until(pilot, lambda: "p1" in core.pages_away, 3)
        n = len(looked)
        await pilot.pause(2.5)
        check("its page is away: not looked at; what it showed stays", len(looked) == n and core.connection(uid) is not None, (n, len(looked)))
        server.away.clear()
        check("back: looked at again", await until(pilot, lambda: len(looked) > n, 3))
        server.away.add("p2")
        await until(pilot, lambda: "p2" in core.pages_away, 3)
        core.conn_viewers.clear()
        core.connections_update()
        check("opened by a page that went at that moment: the window is there for it", (await core.connection_shown(("p2", "connection"), uid) or {}).get("uid") == uid)
      finally:
        app.webui.server = None
  asyncio.run(main())
