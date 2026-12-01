"""The web UI's wizard, Edit…: a check of the transfer that ended while the wizard was open (its Save refused
meanwhile: the transfer was being checked) is not written over by the older plan the wizard had"""
import pytest

from transferkit import to_transfers, until
from wizardkit import click, opened, tabs

pytest.importorskip("nicegui")

OLD = {"done": True, "steps": {}, "routes": {"relay": {"ok": True, "rate": 1e6}}, "recommended": "relay", "remaining_bytes": 1000, "remaining_files": 2}
NEW = {"done": True, "steps": {}, "routes": {"relay": {"ok": True, "rate": 5e6}}, "recommended": "relay", "remaining_bytes": 0, "remaining_files": 0}


def test_save_keeps_a_check_that_ended_meanwhile(check, core, tmp_path):
  from test_pages import simulate
  local, daint, jureca = tabs(core)
  t = core.transfer("one", local, jureca, paths=[str(tmp_path)], path="/scratch/in", route="relay", plan=dict(OLD)) # (jureca is not connected: no check here)
  u = core.transfer("two", local, jureca, paths=[str(tmp_path)], path="/scratch/in", route="relay", plan=dict(OLD))
  m = core.manager
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    answers = []
    w = await opened(user, core, answers, editing=t.id)
    w.name.value = "one, edited"
    m.checking.add(t.id) # (a check of it began: another view's Check again)
    m.changed(t, save=False)
    click(w.save)
    await user.should_see("wait for its check to end: a transfer that is being checked cannot be changed")
    check("Save while it is checked: refused, the wizard stays", t.name == "one" and answers == [] and w.dialog.value)
    t.plan = dict(NEW) # (the check ended: its result)
    m.checking.discard(t.id)
    m.changed(t)
    await until(core, lambda: panel.entry(t.id)["t"].plan == NEW and not panel.entry(t.id)["checking"])
    click(w.save)
    ok = await until(core, lambda: answers == [t.id])
    check("Save after the check: saved, the check's result stays (the wizard's older plan was written over it)", ok and t.name == "one, edited"
          and t.plan == NEW, (answers, t.name, t.plan))
    # ---- nothing checked meanwhile: the wizard's plan, as before
    w = await opened(user, core, answers, editing=u.id)
    w.name.value = "two, edited"
    w.plan = dict(OLD, remaining_bytes=7) # (as its own check left it)
    click(w.save)
    ok = await until(core, lambda: answers == [t.id, u.id])
    check("no check of the transfer since: the wizard's plan is saved", ok and u.name == "two, edited" and u.plan == dict(OLD, remaining_bytes=7), u.plan)
  simulate(core, scenario)
