"""The Transfers tab in the web UI (NiceGUI's simulated browser): always in the header, first, labelled as the
terminal's (how many run or wait); a browser shows it or a cluster tab (its own choice: a new browser starts on the
terminal's cluster tab, or on Transfers while the terminal shows its own); the header's words while it is shown; its
subtabs (the list and the endpoints stay, a transfer's is this browser's); what a transfer says that nobody caused
shows in every browser, whatever it shows."""
import asyncio

import pytest

from transferkit import labels, shown, to_transfers, until, view_of, with_tabs

pytest.importorskip("nicegui")


def test_the_tab_its_label_and_switching(check, core):
  from test_pages import simulate, tab_labels
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await user.should_see("user@daint.alps.cscs.ch · ● healthy · 12 ms")
    view = view_of(user)
    check("the Transfers tab is in the header, first, also while there are no transfers; then the app's tabs",
          tab_labels(user, transfers=True) == ["⇅ Transfers", "Local", "daint ●", "jureca ○"], tab_labels(user, transfers=True))
    check("a new browser starts on the terminal's cluster tab (daint)", view.shown == 11 and not view.in_transfers and view.tabs.value == "11")
    t = core.transfer("results", daint, local, state="running", progress={"percent": 42.0, "rate": 12 * 2 ** 20})
    ok = await until(core, lambda: tab_labels(user, transfers=True)[0] == "⇅ Transfers · 1 running · 42 %")
    check("its label as the terminal's: how many run, how far the one is", ok, tab_labels(user, transfers=True))
    check("…on a cluster tab the header's words: that tab's connection, then what runs (as the terminal's status line, on every tab)",
          view.connection.text == "user@daint.alps.cscs.ch · ● healthy · 12 ms · ⇅ 1 · 42 % · 12.0 MiB/s", view.connection.text)
    panel = await to_transfers(user, core)
    check("a click on it: this browser shows Transfers (its list), not the cluster tab's panel",
          view.in_transfers and shown(panel.box) and shown(panel.list.box) and not shown(view.panels[11].box) and view.shown == 11)
    check("…the header's words: Transfers, and what runs (the manager's footer, as the terminal's)",
          view.connection.text == "Transfers · ⇅ 1 · 42 % · 12.0 MiB/s", view.connection.text)
    check("its subtabs: the list and the endpoints, which stay (no ✕)", labels(panel.subtabs) == ["≡ All transfers", "⇄ Endpoints"]
          and panel.subtabs.value == "list", labels(panel.subtabs))
    t.state, t.progress = "queued", {}
    core.manager.changed(t)
    ok = await until(core, lambda: view.transfers_tab.label == "⇅ Transfers · 1 waiting" and view.connection.text == "Transfers · ⇅ waiting")
    check("…following the transfers: one that waits", ok, (view.transfers_tab.label, view.connection.text))
    view.tabs.set_value("11")
    ok = await until(core, lambda: view.connection.text == "user@daint.alps.cscs.ch · ● healthy · 12 ms · ⇅ waiting")
    check("…on a cluster tab too", ok and not view.in_transfers, view.connection.text)
    t.state = "done"
    core.manager.changed(t)
    ok = await until(core, lambda: view.connection.text == "user@daint.alps.cscs.ch · ● healthy · 12 ms")
    check("…nothing runs or waits: the tab's connection alone", ok, view.connection.text)
    panel = await to_transfers(user, core)
    check("…and Transfers alone", view.connection.text == "Transfers", view.connection.text)
    t.state = "queued"
    core.manager.changed(t)
    await until(core, lambda: view.connection.text == "Transfers · ⇅ waiting")
    panel.show("endpoints")
    await user.should_see("New endpoint…")
    ok = await until(core, lambda: core.transfers()["endpoints"] is not None)
    check("the Endpoints subtab: its view, made when first shown; the app is told that the endpoints are shown (they are in the "
          "snapshot then)", ok and shown(panel.endpoints_box) and not shown(panel.list.box) and core.transfer_viewers == {panel.viewer: ((), True)},
          core.transfer_viewers)
    view.tabs.set_value("10") # (the browser clicks the Local tab)
    ok = await until(core, lambda: core.transfers()["endpoints"] is None)
    check("back on a cluster tab: its panel, the Transfers panel hidden, its list at rest; the endpoints no longer asked for",
          ok and not view.in_transfers and view.shown == 10 and not shown(panel.box) and shown(view.panels[10].box)
          and not panel.list.timer.active and core.transfer_viewers == {}, core.transfer_viewers)
    await to_transfers(user, core)
    check("Transfers again: what it showed last (its Endpoints subtab)", panel.subtabs.value == "endpoints" and shown(panel.endpoints_box))
    del core.rows[1] # (the cluster tab it showed before is closed in the terminal)
    del core.clusters[11]
    server.push(None, "tabs", core.tabs())
    ok = await until(core, lambda: tab_labels(user) == ["Local", "jureca ○"])
    check("a cluster tab closed in the terminal while Transfers is shown: it stays on Transfers", ok and view.in_transfers and shown(panel.box),
          (tab_labels(user), view.in_transfers))
    core.rows.clear()
    core.clusters.clear()
    server.push(None, "tabs", core.tabs())
    ok = await until(core, lambda: tab_labels(user, transfers=True) == ["⇅ Transfers · 1 waiting"])
    check("no cluster tab at all: the Transfers tab is still there, and shown", ok and view.in_transfers and shown(panel.box) and not view.no_tabs.visible,
          tab_labels(user, transfers=True))
  simulate(core, scenario)


def test_a_new_browser_while_the_terminal_shows_transfers(check, core):
  from test_pages import simulate
  with_tabs(core)
  core.xfer.in_transfers = True # (the terminal shows its Transfers tab)
  core.pump()
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await user.should_see("New transfer")
    view = view_of(user)
    check("a new browser starts on Transfers too", view.in_transfers and view.tabs.value == "transfers" and view.connection.text == "Transfers",
          (view.tabs.value, view.connection.text))
    check("…its cluster tab to go to: the terminal's", view.shown == 11, view.shown)
  simulate(core, scenario)


def test_a_new_browser_without_cluster_tabs_while_the_terminal_shows_transfers(check, core):
  from test_pages import simulate
  core.rows.clear()
  core.clusters.clear()
  core.xfer.in_transfers = True
  core.pump()
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await user.should_see("New transfer")
    view = view_of(user)
    check("no cluster tab, the terminal shows Transfers: a new browser starts on Transfers too (not on \"No tabs\")",
          view.in_transfers and view.tabs.value == "transfers" and not view.no_tabs.visible and view.shown is None, (view.tabs.value, view.no_tabs.visible))
    core.xfer.in_transfers = False
    core.pump()
    server.push(None, "tabs", core.tabs())
    await until(core, lambda: False, 0.3)
    check("…it stays there when the terminal leaves its own", view.in_transfers)
  simulate(core, scenario)


def test_a_new_browser_without_cluster_tabs(check, core):
  from test_pages import simulate
  core.rows.clear()
  core.clusters.clear()
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await user.should_see("No tabs.")
    view = view_of(user)
    check("no cluster tab, the terminal does not show Transfers: \"No tabs\", the Transfers tab in the header", not view.in_transfers
          and view.no_tabs.visible and view.transfers_panel is None)
    core.xfer.in_transfers = True # (later: the terminal goes to its Transfers tab)
    core.pump()
    server.push(None, "tabs", core.tabs())
    await until(core, lambda: False, 0.3)
    check("…the terminal going to Transfers later does not move this browser", not view.in_transfers and view.no_tabs.visible)
  simulate(core, scenario)


def test_what_nobody_caused_shows_in_every_browser(check, core):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  t = core.transfer("results", daint, local)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await user.should_see("user@daint.alps.cscs.ch")
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      await to_transfers(other, core)
      core.manager.announce(t, "failed: the connection broke", "error", 10) # (a run's end: nobody clicked)
      for _ in range(40):
        await asyncio.sleep(0.05)
        if user.notify.messages and other.notify.messages:
          break
      check("what a transfer says on its own (a run ended): in the browser that shows a cluster tab",
            user.notify.contains("failed: the connection broke"), user.notify.messages)
      check("…and in the one that shows Transfers", other.notify.contains("failed: the connection broke"), other.notify.messages)
      check("…and in the terminal", core.xfer.notes == [("failed: the connection broke", "error", "results", 10)], core.xfer.notes)
      panel = view_of(other).transfers_panel
      panel.open_transfer(t.id)
      ok = await until(core, lambda: t.id in core.manager.shown)
      check("a transfer opened in one browser: its subtab there only", ok and labels(panel.subtabs) == ["≡ All transfers", "⇄ Endpoints", "⇅ results"]
            and view_of(user).transfers_panel is None, labels(panel.subtabs))
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)


def test_a_transfers_subtab_until_its_view_is_there(check, core):
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  t = core.transfer("results", daint, local, state="running", progress={"percent": 10.0, "rate": 2 ** 20})
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    panel.open_transfer(t.id)
    view = panel.views[f"transfer {t.id}"][2]
    drawn = view.flow.content
    check("a transfer's subtab: the picture of how its data flows, moving while it runs", "animate: true" in drawn and "daint" in drawn, drawn)
    for rate in (3, 5, 7):
      t.progress = {"percent": 10.0 * rate, "rate": rate * 2 ** 20}
      core.manager.changed(t)
      await until(core, lambda: panel.entry(t.id)["t"].progress["rate"] == rate * 2 ** 20)
    check("…its changing rate does not draw the picture anew (Mermaid blanks it each time)", view.flow.content == drawn and "MiB/s" not in drawn,
          view.flow.content)
    heard = lambda: len(server.hub.subscribers.get((None, "transfers"), []))
    before = heard()
    for _ in range(5):
      panel.close_view(f"transfer {t.id}")
      panel.open_transfer(t.id)
    check("its subtab closed and opened five times: one view hears of the snapshot, not six (a closed one's subscription ends)",
          heard() == before, (before, heard()))
    panel.close_view(f"transfer {t.id}")
    check("…closed: none", heard() == before - 1, (before, heard()))
  simulate(core, scenario)


def test_who_needs_the_endpoints_gets_them(check, core, monkeypatch):
  from test_pages import simulate
  with_tabs(core)
  said = []
  shown_by_the_app = core.transfers_shown
  async def slowly(viewer, tids=(), endpoints=False): # (the app's answer takes a while: Textual's loop is busy)
    said.append((tuple(tids), endpoints))
    await asyncio.sleep(0.1)
    return await shown_by_the_app(viewer, tids, endpoints)
  monkeypatch.setattr(core, "transfers_shown", slowly)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    await until(core, lambda: False, 0.3)
    check("the list shown: the endpoints are not in the snapshot (the keyring is not asked for nothing)", core.transfers()["endpoints"] is None)
    first, second = await asyncio.gather(panel.need_endpoints("a wizard"), panel.need_endpoints("a form"))
    check("two that need the endpoints at the same time (a wizard, a form over it): each gets the snapshot with them, the app is told once",
          first["endpoints"] is not None and second["endpoints"] is not None and said == [((), True)],
          (first["endpoints"] is not None, second["endpoints"] is not None, said))
    core.xfer.kinds["s3"] = "rclone is not installed" # (what the keyring and this machine say changed, outside slurp)
    await until(core, lambda: False, 0.3)
    check("what the app read from the keyring is kept meanwhile (not asked each second)", core.transfers()["kinds"]["s3"] == "", core.transfers()["kinds"])
    third = await panel.need_endpoints("an endpoint's window")
    check("another one opens while the endpoints are shown (an endpoint's window): read again, as when the terminal's opens",
          third["kinds"]["s3"] == "rclone is not installed" and len(said) == 1, (third["kinds"], said))
    panel.release_endpoints("an endpoint's window")
    panel.release_endpoints("a wizard")
    await until(core, lambda: False, 0.4)
    check("one of them released: still there for the other", core.transfers()["endpoints"] is not None and len(said) == 1, said)
    panel.release_endpoints("a form")
    ok = await until(core, lambda: core.transfers()["endpoints"] is None)
    check("…both: no longer asked for", ok and said[-1] == ((), False), said)
  simulate(core, scenario)


def test_a_transfer_is_shown_while_its_subtab_is(check, core):
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  a, b = core.transfer("alpha", daint, local), core.transfer("beta", local, daint)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    view = view_of(user)
    details = lambda: [t.name for t in (a, b) if core.transfers()["transfers"][t.id]["details"] is not None]
    panel.open_transfer(a.id)
    panel.open_transfer(b.id)
    ok = await until(core, lambda: list(core.manager.shown) == [b.id])
    check("two transfers opened: the one whose subtab is shown is the one the app looks at (its details, its run more often)",
          ok and details() == ["beta"] and core.transfer_viewers == {panel.viewer: ((b.id,), False)}, (list(core.manager.shown), details()))
    panel.subtabs.set_value(f"transfer {a.id}")
    ok = await until(core, lambda: list(core.manager.shown) == [a.id] and details() == ["alpha"])
    check("the other's subtab shown: that one", ok, (list(core.manager.shown), details()))
    panel.show("list")
    ok = await until(core, lambda: not core.manager.shown and details() == [])
    check("the list shown: none (both subtabs are still there)", ok and len(panel.views) == 2 and core.transfer_viewers == {},
          (list(core.manager.shown), details()))
    panel.subtabs.set_value(f"transfer {a.id}")
    await until(core, lambda: list(core.manager.shown) == [a.id])
    view.tabs.set_value("11") # (the browser goes to a cluster tab)
    ok = await until(core, lambda: not core.manager.shown and details() == [])
    check("a cluster tab shown: none", ok and core.transfer_viewers == {}, (list(core.manager.shown), details()))
    view.tabs.set_value("transfers")
    ok = await until(core, lambda: list(core.manager.shown) == [a.id] and details() == ["alpha"])
    check("Transfers again (its subtab as it was left): shown again", ok, (list(core.manager.shown), details()))
  simulate(core, scenario)
