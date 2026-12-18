"""What a wizard's refused Save had, kept for the next Edit… of its transfer: a check of the transfer that ended
meanwhile is not written over by the older plan the wizard had (of the same sources and destination); the draft of
one transfer stays while another transfer is edited"""
import asyncio

from textual.widgets import Input

from slurp.transfer import model as M
from slurp.ui.app import Slurp
from slurp.ui.screens.transfers import TransferWizard

OLD = {"done": True, "steps": {}, "routes": {"relay": {"ok": True, "rate": 1e6}}, "recommended": "relay", "remaining_bytes": 1000, "remaining_files": 2}
NEW = {"done": True, "steps": {}, "routes": {"relay": {"ok": True, "rate": 5e6}}, "recommended": "relay", "remaining_bytes": 0, "remaining_files": 0}


def make(app, name, **fields):
  ref = M.tab_ref(app.clusters[0])
  t = M.Transfer(M.new_id(), name, {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"}, **fields)
  app.transfers.add(t)
  return t


def test_a_kept_draft_has_no_plan_older_than_the_transfers(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      t = make(app, "one", plan=dict(OLD))
      app.notify = lambda *a, **kw: None
      edited = M.Transfer(t.id, "one, edited", dict(t.source), dict(t.dest), plan=dict(OLD)) # (the wizard had the transfer's plan)
      app.transfers.checking.add(t.id) # (a check of it began while the wizard was open: another view's)
      app.wizard_done({"transfer": edited}, t); await pilot.pause(0.3)
      check("Save while it is checked: refused, the draft kept", t.name == "one" and t.id in app.wizard_edit)
      t.plan = dict(NEW) # (the check ended: its result)
      app.transfers.checking.discard(t.id)
      app.edit_transfer(t); await pilot.pause(0.8)
      w = app.screen
      check("Edit… after the check: the wizard as it was left, with the check's result (not the older plan it had)", isinstance(w, TransferWizard)
            and w.query_one("#tw-name", Input).value == "one, edited" and w.plan == NEW, getattr(w, "plan", None))
      w.dismiss({"transfer": w.build(), "saved": True}); await pilot.pause(0.6)
      check("…Save: its settings saved, the newer plan stays", t.name == "one, edited" and t.plan == NEW, (t.name, t.plan))
      # ---- a draft with other sources: its own plan is the one for them
      other = dict(OLD, remaining_bytes=7)
      edited = M.Transfer(t.id, "one, other sources", {**t.source, "paths": ["/x2"]}, dict(t.dest), plan=other)
      app.transfers.checking.add(t.id)
      app.wizard_done({"transfer": edited}, t); await pilot.pause(0.3)
      t.plan = dict(NEW, remaining_files=1)
      app.transfers.checking.discard(t.id)
      app.edit_transfer(t); await pilot.pause(0.8)
      w = app.screen
      check("a draft with other sources than the transfer's: its own plan (the check of those sources)", isinstance(w, TransferWizard) and w.paths == ["/x2"]
            and w.plan == other, getattr(w, "plan", None))
      w.dismiss(None); await pilot.pause(0.3)
      # ---- no check meanwhile: the wizard's own plan
      mine = dict(OLD, remaining_bytes=3) # (the wizard's own Check again, newer than the transfer's)
      edited = M.Transfer(t.id, "one, again", dict(t.source), dict(t.dest), plan=mine)
      t.state = "running"
      app.wizard_done({"transfer": edited}, t); await pilot.pause(0.3)
      t.state = "paused"
      app.edit_transfer(t); await pilot.pause(0.8)
      w = app.screen
      check("no check of the transfer since: the plan the wizard had", isinstance(w, TransferWizard) and w.plan == mine, getattr(w, "plan", None))
      w.dismiss(None); await pilot.pause(0.3)
      await pilot.press("q")
  asyncio.run(main())


def test_each_transfer_keeps_its_own_draft(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      a, b = make(app, "a", state="running"), make(app, "b", state="running")
      said = []
      app.notify = lambda message, **kw: said.append((message, kw.get("title")))
      app.wizard_done({"transfer": M.Transfer(a.id, "a, edited", dict(a.source), dict(a.dest))}, a)
      app.wizard_done({"transfer": M.Transfer(b.id, "b, edited", dict(b.source), dict(b.dest))}, b); await pilot.pause(0.3)
      a.state = b.state = "paused"
      said.clear()
      app.edit_transfer(b); await pilot.pause(0.8)
      w = app.screen
      check("two Saves refused; Edit… of the second: its draft", isinstance(w, TransferWizard) and w.query_one("#tw-name", Input).value == "b, edited"
            and said == [("the wizard as you left it: what you set then was not saved", "b")], said)
      w.dismiss(None); await pilot.pause(0.3)
      said.clear()
      app.edit_transfer(a); await pilot.pause(0.8)
      w = app.screen
      check("…then of the first: its draft is still there (it was dropped without a word)", isinstance(w, TransferWizard)
            and w.query_one("#tw-name", Input).value == "a, edited" and said == [("the wizard as you left it: what you set then was not saved", "a")], said)
      w.dismiss(None); await pilot.pause(0.3)
      said.clear()
      app.edit_transfer(a); await pilot.pause(0.8)
      check("…once: Edit… again shows the transfer as it is", isinstance(app.screen, TransferWizard) and app.screen.editing is a and said == [], said)
      app.screen.dismiss(None); await pilot.pause(0.3)
      app.wizard_done({"transfer": M.Transfer(b.id, "b, edited", dict(b.source), dict(b.dest))}, b) # (refused? no: b is paused: saved)
      b.state = "running"
      app.wizard_done({"transfer": M.Transfer(b.id, "b, twice", dict(b.source), dict(b.dest))}, b); await pilot.pause(0.3)
      b.state = "paused"
      check("a draft kept…", b.id in app.wizard_edit)
      app.delete_transfer(b); await pilot.pause(0.3)
      check("…goes with its transfer", app.transfers.get(b.id) is None and b.id not in app.wizard_edit, app.wizard_edit)
      await pilot.press("q")
  asyncio.run(main())
