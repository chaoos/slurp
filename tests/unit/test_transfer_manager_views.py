"""Transfers: the manager with several views of it (the terminal's, each browser's)"""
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
