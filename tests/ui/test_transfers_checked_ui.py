"""The terminal's Edit…, Delete and Save of a transfer that is being checked (Check again, Run now's check first):
refused with why, as of one that runs (its check's result is for the settings as they are, and Run now's ends with a
run)"""
import asyncio

from slurp.transfer import model as M
from slurp.ui.app import Slurp
from slurp.ui.screens.transfers import TransfersScreen


def test_edit_delete_and_save_wait_for_the_check(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      ref = M.tab_ref(app.clusters[0])
      t = M.Transfer(M.new_id(), "one", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"})
      app.transfers.add(t)
      app.show_transfers(); await pilot.pause(0.6)
      said = []
      app.notify = lambda message, **kw: said.append((message, kw.get("title"), kw.get("severity")))
      app.transfers.checking.add(t.id) # (a check of it under way)
      await pilot.press("e"); await pilot.pause(0.3)
      check("Edit… while it is checked: refused, said; no wizard", isinstance(app.screen, TransfersScreen)
            and said == [("wait for its check to end: a transfer that is being checked cannot be changed", "one", "warning")], (app.screen, said))
      said.clear()
      await pilot.press("delete"); await pilot.pause(0.3)
      check("Delete: the same; no question", isinstance(app.screen, TransfersScreen) and said == [("wait for its check to end", "one", "warning")]
            and app.transfers.get(t.id) is t, (app.screen, said))
      said.clear()
      edited = M.Transfer(t.id, "not this", dict(t.source), dict(t.dest))
      app.wizard_done({"transfer": edited}, t); await pilot.pause(0.3)
      check("Save of a wizard that was open when the check began: refused, said", t.name == "one" and len(said) == 1
            and said[0][0].startswith("wait for its check to end: a transfer that is being checked cannot be changed") and said[0][1:] == ("not this", "warning"), said)
      app.transfers.checking.discard(t.id)
      said.clear()
      app.delete_transfer(t); await pilot.pause(0.3)
      check("the check ended: Delete deletes", app.transfers.get(t.id) is None and said == [], said)
      await pilot.press("q")
  asyncio.run(main())


def test_a_refused_save_keeps_what_the_wizard_had(check):
  """A Save that is refused (the transfer started, or is checked, while its wizard was open) does not lose what was
  set: Edit… of that transfer brings the wizard back as it was, once"""
  from textual.widgets import Input
  from slurp.ui.screens.transfers import TransferWizard

  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      ref = M.tab_ref(app.clusters[0])
      t = M.Transfer(M.new_id(), "one", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"})
      app.transfers.add(t)
      said = []
      app.notify = lambda message, **kw: said.append((message, kw.get("title")))
      edited = M.Transfer(t.id, "one, edited", {**t.source, "paths": ["/x", "/x2"]}, {**t.dest, "path": "/z"}, options={"checksum": True})
      t.state = "running" # (started in another view while the wizard was open)
      app.wizard_done({"transfer": edited}, t); await pilot.pause(0.3)
      check("Save of one that runs by now: refused, said, nothing changed", said == [("pause it first: a running transfer cannot be changed", "one, edited")]
            and t.name == "one" and t.dest["path"] == "/y", said)
      t.state = "paused"
      said.clear()
      app.edit_transfer(t); await pilot.pause(0.8)
      w = app.screen
      check("paused, Edit…: the wizard as it was left (the name, the sources, the destination, the options), said",
            isinstance(w, TransferWizard) and w.query_one("#tw-name", Input).value == "one, edited" and w.paths == ["/x", "/x2"]
            and w.dest_path == "/z" and w.options().get("checksum") is True
            and said == [("the wizard as you left it: what you set then was not saved", "one")], (getattr(w, "paths", None), said))
      w.dismiss({"transfer": w.build(), "saved": True}); await pilot.pause(0.6)
      check("…its Save now: saved to the transfer", (t.name, t.source["paths"], t.dest["path"], t.options.get("checksum")) ==
            ("one, edited", ["/x", "/x2"], "/z", True), (t.name, t.source, t.dest, t.options))
      said.clear()
      app.edit_transfer(t); await pilot.pause(0.8)
      check("Edit… again: the transfer as it is (nothing kept any more)", isinstance(app.screen, TransferWizard) and app.screen.editing is t and said == [], said)
      app.screen.dismiss(None); await pilot.pause(0.3)
      # ---- one that is gone: nothing to bring back
      other = M.Transfer(M.new_id(), "two", dict(t.source), dict(t.dest))
      app.transfers.add(other)
      app.transfers.delete_transfer(other.id)
      app.wizard_done({"transfer": M.Transfer(other.id, "two, edited", dict(t.source), dict(t.dest))}, other); await pilot.pause(0.3)
      check("a Save of one deleted meanwhile: nothing is kept", app.wizard_edit is None)
      await pilot.press("q")
  asyncio.run(main())
