"""The web UI while a Verify of a transfer goes on (any view's): Run now of the list and of its subtab waits (not to
click), Edit… and Delete say why not, Continue is refused by the app and said to this browser"""
import pytest

from nicekit import emit
from transferkit import to_transfers, until, with_tabs

pytest.importorskip("nicegui")


def click(button):
  emit(button, "click", {})


def test_run_edit_and_delete_wait_for_the_verify(check, core, monkeypatch):
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  t = core.transfer("one", local, local, route="rclone-here", plan={"routes": {"rclone-here": {"ok": True}}})
  m = core.manager
  started = []
  monkeypatch.setattr(m, "start", lambda t: started.append(t.id))
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    lst = panel.list
    lst.chosen = t.id
    lst.refresh()
    check("nothing goes on: Run now to click", lst.run_button.enabled)
    m.verifying.add(t.id) # (a Verify of it under way: the terminal's, another browser's)
    m.changed(t, save=False)
    ok = await until(core, lambda: not lst.run_button.enabled)
    check("the list while it is verified: Run now is not to click", ok)
    with user.client:
      await lst.run_now()
    await user.should_see("wait for its Verify to end")
    check("…asked all the same: said, no run", not started, started)
    click(lst.edit_button)
    await user.should_see("wait for its Verify to end: a transfer that is being verified cannot be changed")
    click(lst.delete_button)
    await until(core, lambda: False, 0.3)
    check("Edit… and Delete: said why not; it is there, nothing asked", m.get(t.id) is t)
    told = []
    check("the app refuses too (a click of a moment before): a run, a save, a delete", await core.transfer_run(t.id, lambda *a: told.append(a)) is True
          and told == [("wait for its Verify to end", "warning", "one", 8)] and not started
          and await core.transfer_delete(t.id, lambda *a: told.append(a)) is False and told[-1][0] == "wait for its Verify to end", told)
    t.state = "paused"
    m.changed(t, save=False)
    await until(core, lambda: lst.continue_button.enabled)
    told.clear()
    await core.transfer_resume(t.id, lambda *a: told.append(a))
    check("Continue of a paused one: refused by the app, said to who clicked", not started and told == [("wait for its Verify to end", "warning", "one", 8)], told)
    t.state = "new"
    panel.open_transfer(t.id)
    await until(core, lambda: (panel.entry(t.id) or {}).get("details") is not None)
    view = panel.views[f"transfer {t.id}"][2]
    view.refresh()
    run = view.buttons["run"]
    check("its subtab: Run now waits, its tooltip says for what", run.visible and not run.enabled and run.tip.text == "its Verify goes on: after it", run.tip.text)
    check("…on a phone in a line under its buttons", view.why.visible and view.why.text == "Run now: its Verify goes on: after it" and "slurp-narrow" in view.why.classes, view.why.text)
    m.verifying.discard(t.id)
    m.changed(t, save=False)
    ok = await until(core, lambda: view.refresh() or run.enabled)
    check("the Verify ended: to click", ok and run.tip.text == "a run now", run.tip.text)
    check("…nothing said under them", not view.why.visible and view.why.text == "", view.why.text)
    click(run)
    ok = await until(core, lambda: started == [t.id])
    check("…and it runs", ok, started)
  simulate(core, scenario)
