"""While a Verify of a transfer goes on (any view's: it compares the two sides as they are, with the transfer's
settings as they are) no run of it starts (Run now, Continue), its settings are not changed and it is not deleted:
refused by the manager, said to who clicked; the views' rules say the same (their buttons, their refusals)"""
import types

from slurp import transferlist as TL, transferview as TV
from slurp.transfer import manager as MG, model as M


def make(tmp_path):
  notes = []
  app = types.SimpleNamespace(clusters=[types.SimpleNamespace(name="Local", destination=None, connection=None, ssh=None, pre_login="")],
                              call_from_thread=lambda fn, *a: fn(*a), login_visible=lambda c: False,
                              notify=lambda message, title="", severity="information", timeout=None: notes.append((message, severity, title)))
  m = MG.Manager(app, M.Store(str(tmp_path / "transfers.json")))
  ref = {"destination": None, "name": "Local"}
  t = M.Transfer("t1", "one", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"},
                 route="rclone-here", plan={"routes": {"rclone-here": {"ok": True}}})
  m.add(t)
  return m, t, notes


def test_no_run_save_or_delete_while_it_is_verified(check, tmp_path, monkeypatch):
  m, t, notes = make(tmp_path)
  started, rechecked = [], []
  monkeypatch.setattr(m, "start", lambda t: started.append(t.id))
  monkeypatch.setattr(m, "recheck", lambda t, **kw: rechecked.append(t.id))
  monkeypatch.setattr(m, "verify", lambda t, done: None) # (a Verify that goes on)
  check("Verify starts", m.verify_now(t) is True and t.id in m.verifying)
  told = []
  tell = lambda *a: told.append(a)
  m.run_now(t, tell=tell)
  check("Run now while it is verified: no run, no check; said to who clicked, titled with its name", not started and not rechecked
        and told == [("wait for its Verify to end", "warning", "one", 8)] and notes == [], (started, told, notes))
  m.run_now(t)
  check("…the terminal's: its notification", not started and notes == [("wait for its Verify to end", "warning", "one")], notes)
  t.state = "paused"
  told.clear()
  m.resume(t, tell=tell)
  check("Continue of a paused one: the same", not started and told == [("wait for its Verify to end", "warning", "one", 8)], (started, told))
  t.state = "new"
  edited = M.Transfer("t1", "edited", dict(t.source), dict(t.dest))
  check("Save: refused, why; nothing changed", m.save_transfer(edited, "t1") ==
        (None, "wait for its Verify to end: a transfer that is being verified cannot be changed") and t.name == "one")
  check("Delete: refused, why; it is there", m.delete_transfer("t1") == "wait for its Verify to end" and m.get("t1") is t)
  m.verifying.discard(t.id)
  m.run_now(t)
  check("the Verify ended: Run now runs", started == ["t1"], started)
  t.state = "paused"
  m.resume(t)
  check("…Continue continues", started == ["t1", "t1"], started)
  t.state = "new"
  check("…Save saves, Delete deletes", m.save_transfer(edited, "t1") == (t, "") and t.name == "edited" and m.delete_transfer("t1") == ""
        and m.get("t1") is None)


def test_the_views_rules_agree(check, tmp_path):
  m, t, _ = make(tmp_path)
  check("Run now: can, while nothing goes on; not while it is verified", TL.can_run_now(t) and TL.can_run_now(t, False) and not TL.can_run_now(t, True))
  check("…why not", TL.run_refusal(t) == "" and TL.run_refusal(t, True) == "wait for its Verify to end")
  check("Edit…, Delete while it is verified: why not", TL.edit_refusal(t, False, True) ==
        "wait for its Verify to end: a transfer that is being verified cannot be changed" and TL.delete_refusal(t, False, True) == "wait for its Verify to end"
        and TL.edit_refusal(t) == "" and TL.delete_refusal(t) == "")
  check("…a check under way comes first, a run before both", TL.edit_refusal(t, True, True).startswith("wait for its check to end")
        and TL.delete_refusal(t, True, True) == "wait for its check to end")
  t.state = "running"
  check("a run under way: its own refusals, as before", TL.run_refusal(t, True) == "" and not TL.can_run_now(t, True)
        and TL.edit_refusal(t, False, True).startswith("pause it first") and TL.delete_refusal(t, False, True) == "pause it first")
  t.state = "new"
  rules, verified = TV.buttons(t), TV.buttons(t, verifying=True)
  check("a view's Run now: to click; while it is verified: not, its tooltip says why", rules["run"]["enabled"] and rules["run"]["tip"] == "a run now"
        and verified["run"]["shown"] and not verified["run"]["enabled"] and verified["run"]["tip"] == "its Verify goes on: after it", verified["run"])
  check("…what it waits for comes first", TV.buttons(t, waits=["connect daint"], verifying=True)["run"]["tip"] == "first connect daint")
  t.state = "paused"
  rules, verified = TV.buttons(t), TV.buttons(t, verifying=True)
  check("Continue of a paused one: the same", rules["resume"]["enabled"] and rules["resume"]["tip"] == "a new run: it goes on where it stopped"
        and verified["resume"]["shown"] and not verified["resume"]["enabled"] and verified["resume"]["tip"] == "its Verify goes on: after it", verified["resume"])
