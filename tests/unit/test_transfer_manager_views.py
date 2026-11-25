"""Transfers: the manager with several views of it (the terminal's, each browser's): what a click causes is said to who
clicked (tell), a transfer is shown until its last view goes, what nobody caused (a run's end) also goes to the other
frontends (notices), a Verify is the manager's (every view sees it), the store's part of the wizard's Add and Save and of
Delete, with why not"""
import queue
import time
import types

from slurp.transfer import endpoints as E, manager as MG, model as M


class App:
  """What the manager needs of the app, and no more"""
  def __init__(self, *tabs):
    self.clusters = [tab("Local", None), *tabs]
    self.calls = queue.Queue()
    self.notes = []

  def call_from_thread(self, fn, *args):
    self.calls.put((fn, args))

  def notify(self, message, title="", severity="information", timeout=None):
    self.notes.append((message, severity, title, timeout))

  def login_visible(self, cluster):
    return False

  def pump(self):
    while True:
      try:
        fn, args = self.calls.get_nowait()
      except queue.Empty:
        return
      fn(*args)


def tab(name, destination, ready=False):
  connection = types.SimpleNamespace(ready=ready, state="ready" if ready else "new", wanted=False, latency=None) if destination else None
  return types.SimpleNamespace(name=name, destination=destination, connection=connection, ssh=None, pre_login="")


def until(app, cond, seconds=10):
  end = time.time() + seconds
  while time.time() < end:
    app.pump()
    if cond():
      return True
    time.sleep(0.02)
  app.pump()
  return cond()


def manager(tmp_path, *tabs):
  app = App(*tabs)
  return app, MG.Manager(app, M.Store(str(tmp_path / "transfers.json")), E.EndpointStore(str(tmp_path / "endpoints.json")))


def between(m, src, dst, name="t", **fields):
  ref = lambda c, **more: {"endpoint": E.tab_id(c), "name": c.name, "tab": M.tab_ref(c), **more}
  t = M.Transfer(M.new_id(), name, ref(src, paths=["/data/run"]), ref(dst, path="/scratch/in"), **fields)
  m.add(t)
  return t


def teller():
  told = []
  return told, lambda message, severity, title, seconds: told.append((message, severity, title, seconds))


# ---- shown: by how many views
def test_shown_until_the_last_view_goes(check, tmp_path, monkeypatch):
  """Two views of a transfer (the terminal's, a browser's): one goes, it is still shown (and its run looked at as
  often); a view of another transfer does not count for it"""
  app, m = manager(tmp_path)
  here = app.clusters[0]
  t, other = between(m, here, here, runs_on="detached"), between(m, here, here, name="other")
  check("not shown", t.id not in m.shown and len(m.shown) == 0)
  m.shown.add(t.id); m.shown.add(t.id); m.shown.add(other.id)
  check("two views: shown", t.id in m.shown and sorted(m.shown) == sorted([t.id, other.id]))
  m.shown.discard(t.id)
  check("one of them gone: still shown", t.id in m.shown)
  t.run = {"kind": "detached", "folder": "/x"}
  m.followed[t.id] = 0
  monkeypatch.setattr(m, "poll", lambda t: None)
  before = time.monotonic()
  m.tick()
  check("…its run looked at as often as a shown one", before + MG.POLL_SHOWN <= m.followed[t.id] < before + MG.POLL_HIDDEN, m.followed[t.id] - before)
  m.shown.discard(t.id)
  check("the last one gone: not shown", t.id not in m.shown and other.id in m.shown)
  m.shown.discard(t.id)
  m.shown.add(t.id)
  check("a view that went twice does not hide the next one", t.id in m.shown)
  m.polling.discard(t.id); m.shown.discard(t.id); m.followed[t.id] = 0
  before = time.monotonic()
  m.tick()
  check("not shown: looked at less often", m.followed[t.id] >= before + MG.POLL_HIDDEN)


# ---- a pause that does not work
def test_pause_that_fails(check, tmp_path, monkeypatch):
  """Said, and the run is what it was: running (it stayed "pausing …", and its end counted as a pause)"""
  jedi = tab("jedi", "jedi", ready=True)
  app, m = manager(tmp_path, jedi)
  t = between(m, jedi, jedi, route="same-fs", runs_on="detached")
  t.state, t.message, t.run = "running", "on login02", {"kind": "detached", "folder": "/x", "started": 1.0}
  app.clusters.remove(jedi) # (its tab closed: the run cannot be reached)
  m.pause(t)
  check("pausing", (t.state, t.message) == ("pausing", "pausing …"))
  check("it does not work: said, from its thread", until(app, lambda: bool(app.notes))
        and app.notes[0][0].startswith("pausing did not work: ") and app.notes[0][1:] == ("error", "t", 8), app.notes)
  check("…and it runs as before, with its words", (t.state, t.message) == ("running", "on login02"), (t.state, t.message))
  # a Globus task: cancelled at Globus
  g = between(m, app.clusters[0], app.clusters[0], name="g", route="globus", runs_on="globus")
  g.state, g.message, g.run = "running", "3 of 10 files", {"kind": "globus", "task": "task-1", "started": 1.0}
  def no_client():
    raise MG.G.GlobusError("expired", "log in to Globus again")
  monkeypatch.setattr(MG.G, "client", no_client)
  app.notes.clear()
  m.pause(g)
  check("Globus: the same", until(app, lambda: bool(app.notes)) and app.notes == [("pausing did not work: log in to Globus again", "error", "g", 8)]
        and (g.state, g.message) == ("running", "3 of 10 files"), (app.notes, g.state, g.message))
  g.state, g.message, g.run = "pausing", "pausing …", {"kind": "globus", "started": 1.0} # (paused while it was submitted)
  app.notes.clear()
  m.globus_submitted(g, "task-2")
  check("…one paused while it was submitted: it waits at Globus", until(app, lambda: bool(app.notes))
        and (g.state, g.message) == ("queued", "submitted to Globus"), (app.notes, g.state, g.message))


# ---- what a click causes: said to who clicked
def test_recheck_tells_who_clicked(check, tmp_path):
  jedi = tab("jedi", "jedi")
  app, m = manager(tmp_path, jedi)
  t = between(m, app.clusters[0], jedi)
  told, tell = teller()
  check("a tab not connected: no check", m.recheck(t, tell=tell) is False and t.id not in m.checking)
  check("…said to who clicked, titled with the transfer", told == [("connect jedi first", "warning", "t", 8)], told)
  check("…not by the app", app.notes == [], app.notes)
  m.recheck(t)
  check("nobody named (the terminal's click): the app's notification, as before", app.notes == [("connect jedi first", "warning", "t", 8)]
        and len(told) == 1, app.notes)


def test_run_now_tells_who_clicked(check, tmp_path):
  app, m = manager(tmp_path)
  here = app.clusters[0]
  t = between(m, here, here, route="relay")
  m.check = lambda t, report, done: done({"done": True, "steps": {}, "routes": {"relay": {"ok": False, "why": "no rsync there"}}})
  told, tell = teller()
  m.run_now(t, tell=tell)
  why = "relay through slurp did not pass the check before the run (no rsync there): choose another route (Edit…), or Check again later"
  check("a route that does not pass its check: no run", t.state == "failed" and t.message == why, (t.state, t.message))
  check("…said to who clicked, after the check", told == [(why, "error", "t", 12)] and app.notes == [], (told, app.notes))
  t.state = "new"
  m.run_now(t)
  check("nobody named: the app's notification", app.notes == [(why, "error", "t", 12)] and len(told) == 1, app.notes)


def test_pause_tells_who_clicked(check, tmp_path, monkeypatch):
  jedi = tab("jedi", "jedi", ready=True)
  app, m = manager(tmp_path, jedi)
  t = between(m, jedi, jedi, route="same-fs", runs_on="detached")
  t.state, t.message, t.run = "running", "on login02", {"kind": "detached", "folder": "/x", "started": 1.0}
  app.clusters.remove(jedi) # (its tab closed: the run cannot be reached)
  told, tell = teller()
  m.pause(t, tell=tell)
  check("pausing", t.state == "pausing")
  check("a pause that does not work: said to who clicked, from its thread", until(app, lambda: bool(told))
        and told[0][0].startswith("pausing did not work: ") and told[0][1:] == ("error", "t", 8) and app.notes == [], (told, app.notes))
  check("…and it runs as before", (t.state, t.message) == ("running", "on login02"), (t.state, t.message))
  m.pause(t)
  check("nobody named: the app's notification", until(app, lambda: bool(app.notes)) and app.notes[0][0].startswith("pausing did not work: ")
        and len(told) == 1, app.notes)
  # a Globus task: cancelled at Globus
  g = between(m, app.clusters[0], app.clusters[0], name="g", route="globus", runs_on="globus")
  g.state, g.run = "running", {"kind": "globus", "task": "task-1", "started": 1.0}
  def no_client():
    raise MG.G.GlobusError("expired", "log in to Globus again")
  monkeypatch.setattr(MG.G, "client", no_client)
  told.clear(); app.notes.clear()
  m.pause(g, tell=tell)
  check("Globus: the same", until(app, lambda: bool(told)) and told == [("pausing did not work: log in to Globus again", "error", "g", 8)]
        and app.notes == [] and g.state == "running", (told, app.notes, g.state))


# ---- what nobody caused: to every frontend
def test_a_runs_end_goes_to_every_frontend(check, tmp_path, monkeypatch):
  app, m = manager(tmp_path)
  here = app.clusters[0]
  t = between(m, here, here, route="relay")
  heard, changed = [], []
  m.notices.append(lambda t, message, severity, seconds: heard.append((t.id, t.state, message, severity, seconds)))
  m.listeners.append(lambda t: changed.append(t.state if t else None))
  t.state, t.run = "running", {"kind": "slurp", "started": time.time() - 5, "route": "relay"}
  m.ended(t, 0)
  check("done: the app's notification, as before", app.notes == [("done", "information", "t", 6)], app.notes)
  check("…and the notices, after the transfer changed", heard == [(t.id, "done", "done", "information", 6)] and changed == ["done"], (heard, changed))
  t.state, t.run = "running", {"kind": "slurp", "started": time.time() - 5, "route": "relay"}
  m.ended(t, None, "the run did not start: no rsync on jedi")
  check("failed: with why, an error, longer", heard[-1] == (t.id, "failed", "failed: the run did not start: no rsync on jedi", "error", 10)
        and app.notes[-1] == ("failed: the run did not start: no rsync on jedi", "error", "t", 10), (heard[-1], app.notes[-1]))
  t.state, t.run = "pausing", {"kind": "slurp", "started": time.time() - 5, "route": "relay"}
  m.ended(t, None, "", stopped=True)
  check("paused", heard[-1][1:] == ("paused", "paused", "information", 6), heard[-1])
  def broken(t, message, severity, seconds):
    raise RuntimeError("a frontend's own trouble")
  m.notices.insert(0, broken)
  t.state, t.run = "running", {"kind": "slurp", "started": time.time() - 5, "route": "relay"}
  m.ended(t, 0)
  check("a hook that fails does not hide it from the others", len(heard) == 4 and len(app.notes) == 4, (len(heard), len(app.notes)))
  m.notices.remove(broken)
  # what a click caused is not announced: only who clicked hears it
  told, tell = teller()
  jedi = tab("jedi", "jedi")
  app.clusters.append(jedi)
  far = between(m, here, jedi, name="far")
  m.recheck(far, tell=tell)
  m.recheck(far)
  check("a refusal: to who clicked, or to the app; never to the notices", len(told) == 1 and len(app.notes) == 5 and len(heard) == 4,
        (told, app.notes[-1], len(heard)))
  # a pause of a Globus transfer that was being submitted: who paused is not known when it fails
  g = between(m, here, here, name="g", route="globus", runs_on="globus")
  g.state, g.message, g.run = "pausing", "pausing …", {"kind": "globus", "started": 1.0}
  def no_client():
    raise MG.G.GlobusError("expired", "log in to Globus again")
  monkeypatch.setattr(MG.G, "client", no_client)
  m.globus_submitted(g, "task-2")
  check("…announced", until(app, lambda: len(heard) == 5) and heard[-1] == (g.id, "queued", "pausing did not work: log in to Globus again", "error", 8)
        and app.notes[-1] == ("pausing did not work: log in to Globus again", "error", "g", 8), (heard[-1], app.notes[-1]))


# ---- Verify: the manager's
def test_verify_is_the_managers(check, tmp_path, monkeypatch):
  """A view starts it: every view sees it going on (no second one beside it); its result to who clicked"""
  app, m = manager(tmp_path)
  here = app.clusters[0]
  t = between(m, here, here, route="rclone-here")
  asked, changed = [], []
  monkeypatch.setattr(m, "verify", lambda t, done: asked.append(done))
  m.listeners.append(lambda t: changed.append(t.id if t else None))
  told, tell = teller()
  check("nothing verified", m.verifying == set())
  check("Verify: started", m.verify_now(t, tell=tell) is True and len(asked) == 1)
  check("…verifying, said in its log, the views told", t.id in m.verifying and t.log[-1][1] == "verifying (rclone check) …" and changed == [t.id],
        (m.verifying, t.log[-1:], changed))
  check("another view's Verify meanwhile: not a second one", m.verify_now(t) is False and len(asked) == 1 and app.notes == [])
  asked[0]((True, "everything of the sources is on the destination, the same"))
  check("its end: no longer verifying, in its log", t.id not in m.verifying and t.log[-1][1] == "verified: everything of the sources is on the destination, the same"
        and changed == [t.id, t.id], (t.log[-1:], changed))
  check("…its result to who clicked, titled as the terminal's", told == [("everything of the sources is on the destination, the same", "information",
                                                                         "t: Verify", 10)] and app.notes == [], (told, app.notes))
  check("again, from the terminal (nobody named)", m.verify_now(t) is True and len(asked) == 2)
  asked[1]((False, "2 differences (1 missing on the destination)"))
  check("…differences: a warning, the app's notification", app.notes == [("2 differences (1 missing on the destination)", "warning", "t: Verify", 10)]
        and len(told) == 1, app.notes)
  t.state = "running"
  check("not while a run is under way", m.verify_now(t) is False and len(asked) == 2 and t.id not in m.verifying)


# ---- the wizard's Add and Save, Delete: the store's part
def test_add_and_save(check, tmp_path):
  app, m = manager(tmp_path)
  here = app.clusters[0]
  changed = []
  m.listeners.append(lambda t: changed.append(t.id if t else None))
  ref = {"endpoint": "local", "name": "Local", "tab": M.tab_ref(here)}
  draft = M.Transfer(M.new_id(), "run42", {**ref, "paths": ["/data/run42"]}, {**ref, "path": "/scratch/in"}, route="relay", runs_on="slurp",
                     state="done", message="of the draft")
  t, why = m.save_transfer(draft)
  check("Add: stored, not started, said in its log", t is draft and why == "" and m.get(draft.id) is t and (t.state, t.message) == ("new", "")
        and t.log[-1][1] == "set up" and changed == [t.id], (why, t.state, t.log, changed))
  check("…written", M.Store(m.store.path).get(t.id) is not None)
  t.runs, t.state = [{"started": 1.0, "ended": 2.0, "result": "done"}], "done"
  edited = M.Transfer(t.id, "run42 again", {**ref, "paths": ["/data/run42", "/data/run43"]}, {**ref, "path": "/scratch/in2"}, route="same-fs",
                      runs_on="detached", options={"checksum": True}, plan={"done": True}, secrets_to={"jedi": ["s1"]}, state="new")
  saved, why = m.save_transfer(edited, t.id)
  check("Save: the stored transfer gets the settings", saved is t and why == "" and t.name == "run42 again" and t.source["paths"] == ["/data/run42", "/data/run43"]
        and t.dest["path"] == "/scratch/in2" and (t.route, t.runs_on) == ("same-fs", "detached") and t.options == {"checksum": True}
        and t.plan == {"done": True} and t.secrets_to == {"jedi": ["s1"]}, vars(t))
  check("…its state, its runs and its log stay", t.state == "done" and len(t.runs) == 1 and [e[1] for e in t.log] == ["set up", "settings changed"]
        and changed[-1] == t.id, (t.state, t.log))
  t.state = "running" # (another view's Run now while the wizard was open)
  again = M.Transfer(t.id, "not this", dict(edited.source), dict(edited.dest))
  saved, why = m.save_transfer(again, t.id)
  check("Save of one that runs by now: refused, as Edit… refuses", saved is None and why == "pause it first: a running transfer cannot be changed"
        and t.name == "run42 again" and t.log[-1][1] == "settings changed", (why, t.name))
  t.state = "paused"
  saved, why = m.save_transfer(again, t.id)
  check("…paused: saved (the last Save wins)", saved is t and t.name == "not this", why)
  check("Delete: gone", m.delete_transfer(t.id) == "" and m.get(t.id) is None and changed[-1] is None)
  saved, why = m.save_transfer(again, t.id)
  check("Save of one deleted meanwhile: said, not put back", saved is None and why == "it was deleted meanwhile: its settings are not saved"
        and m.transfers == [], (why, m.transfers))


def test_delete(check, tmp_path):
  app, m = manager(tmp_path)
  here = app.clusters[0]
  t = between(m, here, here)
  t.state = "running"
  check("one that runs: not deleted, why", m.delete_transfer(t.id) == "pause it first" and m.get(t.id) is t)
  t.state = "paused"
  check("paused: deleted", m.delete_transfer(t.id) == "" and m.get(t.id) is None and M.Store(m.store.path).transfers == [])
  check("deleted before (another view): nothing to say", m.delete_transfer(t.id) == "")


# ---- the views' automatic reloads: shared
def test_automatic_reloads_are_shared(check, tmp_path, monkeypatch):
  app, m = manager(tmp_path)
  here = app.clusters[0]
  a, b = between(m, here, here, "a"), between(m, here, here, "b")
  reloads = []
  reload = m.reload
  def counted(transfers=None):
    reloads.append(None if transfers is None else [t.id for t in transfers])
    reload(transfers)
  monkeypatch.setattr(m, "reload", counted)
  check("not reloaded yet in this session", m.last_reload() == 0 and m.last_reload(a.id) == 0)
  check("a view's automatic reload of all: due", m.reload_due(60) is True and reloads == [None], reloads)
  check("…another view's, within the time: not again", m.reload_due(60) is False and reloads == [None], reloads)
  check("…one transfer's view: the reload of all was its too", m.reload_due(60, [a.id]) is False and reloads == [None], reloads)
  m.reloaded[None] = time.time() - 100
  check("a transfer's view after the time: that transfer", m.reload_due(60, [a.id]) is True and reloads[-1] == [a.id], reloads)
  check("…a second view of it: not again; another transfer's: its own", m.reload_due(60, [a.id]) is False
        and m.reload_due(60, [a.id, b.id]) is True and reloads[-1] == [b.id], reloads)
  check("…the list (all of them) is due by its own time", m.reload_due(60) is True and reloads[-1] is None, reloads)
  check("a Reload by hand (any view's) counts", m.last_reload(b.id) >= time.time() - 5)
  check("a transfer that is gone: nothing", m.reload_due(0, ["nope"]) is False)
