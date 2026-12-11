"""The terminal's part of the wizard's Save and of Delete, with other views of the transfers beside it (a browser's): a
Save of a transfer that runs by now, or was deleted meanwhile, is refused and said; a transfer another view deleted
loses its subtab, and the tab goes with the last one"""
import asyncio

from slurp.transfer import model as M
from slurp.ui.app import Slurp
from slurp.ui.screens.transfers import TransferScreen


def make(app, name):
  ref = M.tab_ref(app.clusters[0])
  t = M.Transfer(M.new_id(), name, {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"})
  app.transfers.add(t)
  return t


def edited(t, name):
  return M.Transfer(t.id, name, dict(t.source), {**t.dest, "path": "/z"}, route="same-fs", runs_on="detached")


def test_save_looks_again(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      t = make(app, "one")
      said = []
      app.notify = lambda message, **kw: said.append((message, kw.get("title"), kw.get("severity")))
      app.wizard_done({"transfer": edited(t, "one, edited")}, t); await pilot.pause(0.5)
      check("Save of an edit: its settings, its subtab shown", (t.name, t.dest["path"], t.route) == ("one, edited", "/z", "same-fs")
            and isinstance(app.screen, TransferScreen) and app.screen.tid == t.id and not said, (t.name, said))
      t.state = "running" # (started in another view while the wizard was open)
      app.wizard_done({"transfer": edited(t, "not this")}, t); await pilot.pause(0.3)
      check("Save of one that runs by now: refused, said", t.name == "one, edited"
            and said == [("pause it first: a running transfer cannot be changed", "not this", "warning")], (t.name, said))
      t.state = "new"
      app.transfers.delete_transfer(t.id) # (deleted in another view)
      said.clear()
      app.wizard_done({"transfer": edited(t, "nor this")}, t); await pilot.pause(0.3)
      check("Save of one deleted meanwhile: said, not put back", app.transfers.transfers == []
            and said == [("it was deleted meanwhile: its settings are not saved", "nor this", "warning")], said)
      new = M.Transfer(M.new_id(), "two", dict(t.source), dict(t.dest), state="done", message="of the draft")
      app.wizard_done({"transfer": new}, None); await pilot.pause(0.5)
      check("Add: stored, not started, its subtab shown", app.transfers.get(new.id) is new and (new.state, new.message) == ("new", "")
            and new.log[-1][1] == "set up" and isinstance(app.screen, TransferScreen) and app.screen.tid == new.id, (new.state, new.log))
      await pilot.press("q")
  asyncio.run(main())


def test_deleted_by_another_view(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      a, b = make(app, "a"), make(app, "b")
      app.open_transfer(a); await pilot.pause(0.4)
      app.open_transfer(b); await pilot.pause(0.4)
      check("two subtabs", len(app.transfer_views) == 2 and app.in_transfers)
      check("the other view's Delete: gone from the store", app.transfers.delete_transfer(b.id) == "" and app.transfers.get(b.id) is None)
      app.transfer_deleted(b); await pilot.pause(0.5)
      check("…the terminal's part: its subtab closed, the tab stays (a transfer is left)", app.transfer_view(b) is None and app.transfer_view(a) is not None
            and app.in_transfers and bool(app.screen.query("#transfers-tab")), [v.key for v in app.transfer_views])
      a.state = "running"
      said = []
      notify, app.notify = app.notify, lambda message, **kw: said.append((message, kw.get("title")))
      app.delete_transfer(a); await pilot.pause(0.3)
      check("the terminal's own Delete of one that runs: refused, said", app.transfers.get(a.id) is a and said == [("pause it first", "a")], said)
      app.notify = notify
      a.state = "paused"
      app.transfers.delete_transfer(a.id)
      app.transfer_deleted(a); await pilot.pause(0.6)
      check("the last one deleted elsewhere: the terminal leaves the Transfers tab", not app.in_transfers and app.transfer_views == []
            and not any(b.display for b in app.screen.query("#transfers-tab")), app.in_transfers)
      await pilot.press("q")
  asyncio.run(main())
