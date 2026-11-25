"""Transfers: the manager with several views of it (the terminal's, each browser's): what a click causes is said to who
clicked (tell), a transfer is shown until its last view goes"""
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
