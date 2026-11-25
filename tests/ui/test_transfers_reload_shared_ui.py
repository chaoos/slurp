"""The terminal's automatic reload of the transfers is shared with the other views (a browser's): what another view
reloaded within the time is not asked again, and the terminal's countdown counts from that reload; its Reload by hand
asks again whatever was reloaded"""
import asyncio
import time

from slurp.transfer import model as M
from slurp.ui.app import Slurp
from slurp.ui.screens.transfers import TransferScreen, TransfersScreen


def seconds(label):
  """The seconds a countdown's label shows (⟳ 0:42)"""
  minutes, _, secs = str(label).replace("⟳", "").strip().partition(":")
  return int(minutes) * 60 + int(secs)


def test_the_automatic_reload_is_shared(check, monkeypatch):
  monkeypatch.setenv("SLURP_REFRESH_SECONDS", "60")
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      m = app.transfers
      calls = []
      original = m.reload
      monkeypatch.setattr(m, "reload", lambda transfers=None: (calls.append(None if transfers is None else [t.id for t in transfers]), original(transfers)))
      ref = M.tab_ref(app.clusters[0])
      t = M.Transfer(M.new_id(), "one", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"})
      m.add(t)
      app.show_transfers(); await pilot.pause(1.3)
      screen = app.screen
      timer = screen.query_one("#refresh-timer")
      check("the list: its countdown counts from when it was shown", isinstance(screen, TransfersScreen) and 55 <= seconds(timer.label) <= 60, str(timer.label))
      screen.shown_since = time.time() - 40
      await pilot.pause(1.3)
      check("…later", 15 <= seconds(timer.label) <= 21, str(timer.label))
      m.reload_due(60) # (another view's automatic reload, or its Reload: a browser's)
      calls.clear()
      await pilot.pause(1.3)
      check("another view reloaded the transfers: the terminal's countdown counts from that", 55 <= seconds(timer.label) <= 60, str(timer.label))
      screen.shown_since = time.time() - 100 # (its own time is up, the other view's reload is fresh)
      await pilot.pause(1.5)
      check("…and its automatic reload does not ask again within the time", calls == [], calls)
      m.reloaded[None] = time.time() - 100 # (nobody reloaded for a while)
      await pilot.pause(1.5)
      check("nobody reloaded within the time: the terminal's automatic reload asks, once", calls == [None] and m.last_reload() > time.time() - 5, calls)
      await pilot.pause(1.3)
      check("…and the countdown starts again", calls == [None] and 55 <= seconds(timer.label) <= 60, (calls, str(timer.label)))
      await pilot.press("r"); await pilot.pause(0.3)
      check("Reload by hand: asked again, whatever was reloaded", calls == [None, None], calls)
      # ---- a transfer's view: that transfer
      app.open_transfer(t); await pilot.pause(1.3)
      screen = app.screen
      calls.clear()
      m.reloaded.clear(); m.reloaded[t.id] = time.time() - 100
      screen.shown_since = time.time() - 100
      await pilot.pause(1.5)
      check("a transfer's view: its automatic reload asks about that transfer", isinstance(screen, TransferScreen) and calls == [[t.id]], calls)
      screen.shown_since = time.time() - 100
      await pilot.pause(1.5)
      check("…not again within the time", calls == [[t.id]], calls)
      await pilot.press("q")
  asyncio.run(main())
