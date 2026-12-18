"""A transfer that is being checked (Check again; Run now checks a route first, and runs it after) is not deleted and
not changed meanwhile, with why; a check's end for a transfer that is gone, whichever way, starts no run; a check
always ends (its Globus part failing does not leave the transfer "being checked")"""
from test_transfer_manager_views import between, manager, until

from slurp import transferlist as TL
from slurp.transfer import manager as MG, model as M

PASSED = {"done": True, "steps": {}, "routes": {"relay": {"ok": True}}, "remaining_bytes": 5, "remaining_files": 1}


def checked(m, monkeypatch):
  """The manager's checks do not run: -> what they would call ([(report, done)], in the order they started)"""
  asked = []
  monkeypatch.setattr(m, "check", lambda t, report, done: asked.append((report, done)))
  return asked


def test_not_deleted_or_changed_while_checked(check, tmp_path, monkeypatch):
  app, m = manager(tmp_path)
  here = app.clusters[0]
  t = between(m, here, here, route="relay")
  asked, started = checked(m, monkeypatch), []
  monkeypatch.setattr(m, "start", lambda t: started.append(t.id))
  m.run_now(t)
  check("Run now of a route that did not pass a check: checked first", t.id in m.checking and len(asked) == 1 and started == [])
  check("Delete meanwhile: not now, with why", m.delete_transfer(t.id) == "wait for its check to end" and m.get(t.id) is t, m.transfers)
  edited = M.Transfer(t.id, "renamed", dict(t.source), dict(t.dest), route="same-fs")
  saved, why = m.save_transfer(edited, t.id)
  check("Save meanwhile: not now, with why (the check's result is for the settings as they were)", saved is None
        and why == "wait for its check to end: a transfer that is being checked cannot be changed" and (t.name, t.route) == ("t", "relay"), (why, t.name))
  check("the views refuse with the same words (they know of the check as plain data)",
        TL.edit_refusal(t, True) == why and TL.delete_refusal(t, True) == "wait for its check to end"
        and TL.edit_refusal(t) == "" and TL.delete_refusal(t, False) == "", (TL.edit_refusal(t, True), TL.delete_refusal(t, True)))
  t.state = "running"
  check("…one that runs: pause it first, as before", TL.edit_refusal(t, True) == "pause it first: a running transfer cannot be changed"
        and TL.delete_refusal(t, True) == "pause it first")
  t.state = "new"
  asked[0][1](dict(PASSED))
  check("the check ends: the run", t.id not in m.checking and started == [t.id] and t.plan["routes"]["relay"]["ok"], (m.checking, started))
  saved, why = m.save_transfer(edited, t.id)
  check("…then Save and Delete as ever", saved is t and why == "" and t.name == "renamed" and m.delete_transfer(t.id) == "" and m.get(t.id) is None, why)


def test_a_check_of_a_transfer_that_is_gone_starts_nothing(check, tmp_path, monkeypatch):
  app, m = manager(tmp_path)
  here = app.clusters[0]
  t = between(m, here, here, route="relay")
  asked, started, changed = checked(m, monkeypatch), [], []
  monkeypatch.setattr(m, "start", lambda t: started.append(t.id))
  m.run_now(t)
  m.store.remove(t) # (gone, whichever way: not by Delete, which waits for the check)
  m.listeners.append(lambda t: changed.append(t.id if t else None))
  report, done = asked[0]
  report({"steps": {"facts": {"state": "running", "text": "…"}}, "routes": {}})
  done(dict(PASSED))
  check("its check ends: no run of a transfer that is not stored, nothing said of it", started == [] and app.notes == [] and changed == []
        and t.state == "new" and not t.run and t.plan == {}, (started, app.notes, changed, t.plan))
  check("…and it is no longer being checked", t.id not in m.checking, m.checking)
  again = M.Transfer(t.id, "again", dict(t.source), dict(t.dest), route="relay") # (another transfer under its id)
  m.add(again)
  m.run_now(t)
  check("a view that still holds the one that is gone clicks Run now: its check", len(asked) == 2)
  asked[1][1](dict(PASSED))
  check("…ends for the one that is gone, not for the stored one: no run", started == [] and again.plan == {} and t.id not in m.checking, (started, again.plan))


def test_a_check_always_ends(check, tmp_path, monkeypatch):
  app, m = manager(tmp_path)
  here = app.clusters[0]
  t = between(m, here, here, route="relay")
  monkeypatch.setattr(MG.P, "check", lambda *a, **k: {"done": True, "steps": {}, "routes": {"relay": {"ok": True}}})
  monkeypatch.setattr(MG.E, "globus_possible", lambda store, source, dest: True)
  def broken(t, report):
    raise OSError("the network is unreachable")
  monkeypatch.setattr(m, "globus_check", broken)
  check("Check again", m.recheck(t) is True and t.id in m.checking)
  ok = until(app, lambda: t.id not in m.checking, 5)
  check("its Globus part fails: the check ends all the same, with what it found", ok and t.plan.get("routes") == {"relay": {"ok": True}}, (m.checking, t.plan))


def test_add_twice_is_one_transfer(check, tmp_path):
  """Add of a draft that was added already (a second click, a page's copy of the same draft): the stored one, as it
  is by now; not a second transfer under the same id"""
  import copy
  app, m = manager(tmp_path)
  here = app.clusters[0]
  ref = {"endpoint": "local", "name": "Local", "tab": M.tab_ref(here)}
  draft = M.Transfer(M.new_id(), "run42", {**ref, "paths": ["/data/run42"]}, {**ref, "path": "/scratch/in"})
  changed = []
  m.listeners.append(lambda t: changed.append(t.id if t else None))
  first, why = m.save_transfer(copy.deepcopy(draft))
  first.state, first.runs = "done", [{"started": 1.0, "ended": 2.0, "result": "done"}] # (it ran meanwhile)
  again, why = m.save_transfer(copy.deepcopy(draft))
  check("Add again: the one stored, no reason", again is first and why == "", (again, why))
  check("…one transfer under its id, also in the file", [t.id for t in m.transfers] == [draft.id]
        and [t.id for t in M.Store(m.store.path).transfers] == [draft.id], [t.id for t in m.transfers])
  check("…as it is by now (not started anew, not set up a second time), nobody told of a change", first.state == "done" and len(first.runs) == 1
        and [e[1] for e in first.log] == ["set up"] and changed == [draft.id], (first.state, first.log, changed))
