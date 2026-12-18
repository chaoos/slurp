"""The app's side of the transfer wizard in a browser (ui/webcore_transferwizard.py): what the wizard and its path
picker ask of ONE END: what its tab knows, its places, your accounts there, what the sources hold, a folder's listing,
a new folder. Each runs in a thread with that end's connection, whatever tab the terminal shows (never the active
tab's), and never on a loop; a tab that is closed or not connected is refused, said so (not asked of this machine
instead); S3, SMB and WebDAV are listed with rclone here, Globus through Globus; a defined endpoint is tested once"""
import asyncio
import os
import threading
import types

from slurp.cluster import remote
from slurp.state import ClusterState
from slurp.transfer import endpoints as E, model as M
from slurp.ui.app import Slurp
from slurp.ui.webcore_transfers import TransferCommands
from slurp.ui.webcore_transferwizard import TransferWizardCommands


def web_runs(app):
  """The web UI as running, without NiceGUI -> its core"""
  app.webui.server = types.SimpleNamespace(running=True, pages={"p1": ""}, keep_fresh=lambda: None, socket_ok=lambda: True,
                                           push=lambda uid, topic, data=None: None)
  core = app.webui.core
  core.loop = asyncio.get_running_loop()
  return core


class Core(TransferWizardCommands, TransferCommands):
  """The commands over a stand-in app: tabs with stand-in connections (no cluster)"""
  def __init__(self, clusters, store):
    manager = types.SimpleNamespace(endpoint_store=store, endpoint_status={}, tested=[])
    manager.test_s3 = lambda e: manager.tested.append(("s3", e.id))
    manager.test_globus = lambda e: manager.tested.append(("globus", e.id))
    self.app = types.SimpleNamespace(clusters=clusters, transfers=manager, login_visible=lambda c: False)
    self.rows = []
    self.loop_threads = []

  async def call(self, fn, *args):
    self.loop_threads.append(threading.get_ident())
    return fn(*args)


def tabs():
  local, daint, jedi = ClusterState("Local"), ClusterState("daint", "daint"), ClusterState("jedi", "jedi")
  daint.connection = types.SimpleNamespace(ready=True, state="ready", wanted=True, latency=0.01, home="/users/me")
  jedi.connection = types.SimpleNamespace(ready=False, state="connecting", wanted=True, latency=None, home="")
  return [local, daint, jedi]


def test_an_end_on_this_machine_in_the_app(check, tmp_path):
  (tmp_path / "run42").mkdir()
  (tmp_path / "run42" / "a.h5").write_bytes(b"1234")
  (tmp_path / "b.txt").write_bytes(b"5")
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.3)
        core = web_runs(app)
        facts = await core.wizard_end("local")
        check("what this machine's tab knows: its home, how a transfer names it, no transfer partition",
              facts["home"] == os.path.expanduser("~") and facts["tab"] == M.tab_ref(app.clusters[0]) and facts["partition"] == ""
              and isinstance(facts["site"], dict), facts)
        check("an end whose tab is not open, an end that is no tab: nothing known",
              (await core.wizard_end("tab:nowhere")) == {"home": "", "tab": None, "partition": "", "site": {}, "accounts": None, "places": None}
              and (await core.wizard_end("some-bucket"))["tab"] is None)
        where, entries, error = await core.wizard_list("local", str(tmp_path))
        check("a folder listed: its entries as plain data", where == str(tmp_path) and error == ""
              and sorted((e["name"], e["dir"], e["size"]) for e in entries) == [("b.txt", False, 1), ("run42", True, entries[0]["size"] if entries[0]["dir"] else entries[1]["size"])]
              and all(set(e) == {"name", "dir", "size", "mtime"} for e in entries), entries)
        where, entries, error = await core.wizard_list("local", str(tmp_path / "nope"))
        check("a folder that is not there: why", where is None and entries is None and error, error)
        check("a path with a line break is no path", (await core.wizard_list("local", "/tmp\nx"))[2] == "a path: a line of text"
              and (await core.wizard_mkdir("local", "/tmp\nx"))[0] == "a path: a line of text" and (await core.wizard_mkdir("local", "relative"))[0])
        found = await core.wizard_count("local", [str(tmp_path / "run42"), str(tmp_path / "*.txt"), str(tmp_path / "nope")])
        check("what paths hold: a folder, a pattern's matches, one that is not there",
              found[str(tmp_path / "run42")] == {"files": 1, "dirs": 1, "links": 0, "bytes": 4}
              and found[str(tmp_path / "*.txt")] == {"files": 1, "dirs": 0, "links": 0, "bytes": 1, "matches": 1} and found[str(tmp_path / "nope")] is None, found)
        check("…of a tab that is not open: not counted", (await core.wizard_count("tab:nowhere", ["/x"])) is None)
        new = str(tmp_path / "new" / "deeper")
        check("New folder…: made, and can be written", (await core.wizard_mkdir("local", new)) == ("", "") and os.path.isdir(new)
              and os.listdir(new) == [], os.path.isdir(new))
        os.chmod(new, 0o500)
        error, note = await core.wizard_mkdir("local", new + "/inner")
        os.chmod(new, 0o700)
        check("…one that cannot be made: why", bool(error) and note == "" and not os.path.exists(new + "/inner"), error)
        places = await core.wizard_places("local")
        check("its places: its home at least; kept with the tab", places and places[0] == ("Home", os.path.expanduser("~"))
              and (app.clusters[0].places is None or [tuple(p) for p in app.clusters[0].places] == places), places)
      finally: # (the stand-in server goes before the app ends: it cannot be stopped)
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())


def test_each_end_is_asked_with_its_own_connection_in_a_thread(check, monkeypatch, tmp_path):
  from slurp.cluster import jobs, listing
  from slurp.transfer import plan as P
  clusters = tabs()
  local, daint, jedi = clusters
  core = Core(clusters, E.EndpointStore(str(tmp_path / "endpoints.json")))
  seen = []
  def note(what, result):
    def fn(*args, **kw):
      seen.append((what, remote.conn(), threading.get_ident()))
      return result
    return fn
  monkeypatch.setattr(remote, "ssh_connection", jedi.connection) # (the terminal shows another tab: the active one's connection)
  monkeypatch.setattr(listing, "listing", note("list", ("/d", [{"name": "x", "dir": True, "size": 0, "mtime": 1.0, "mode": "drwx", "owner": "me"}])))
  monkeypatch.setattr(P, "count", note("count", {"/d/x": None}))
  monkeypatch.setattr(jobs, "slurm_accounts", note("accounts", ["proj1", "proj2"]))
  monkeypatch.setattr("slurp.files.find_places", note("places", [("Home", "/users/me"), ("Scratch", "/scratch/me")]))
  monkeypatch.setattr(remote, "run_cmd", note("mkdir", types.SimpleNamespace(returncode=0, stderr="")))
  async def main():
    here = threading.get_ident()
    listed = await core.wizard_list("tab:daint", "/d")
    counted = await core.wizard_count("tab:daint", ["/d/x"])
    accounts = await core.wizard_accounts("tab:daint")
    places = await core.wizard_places("tab:daint")
    made = await core.wizard_mkdir("tab:daint", "/d/new")
    check("a tab's folder, counts, accounts, places, a new folder: each as its work gives it",
          listed == ("/d", [{"name": "x", "dir": True, "size": 0, "mtime": 1.0}], "") and counted == {"/d/x": None} and accounts == ["proj1", "proj2"]
          and places == [("Home", "/users/me"), ("Scratch", "/scratch/me")] and made == ("", ""), (listed, counted, accounts, places, made))
    check("…each asked with THAT tab's connection, though the terminal shows another tab",
          [w for w, _, _ in seen] == ["list", "count", "accounts", "places", "mkdir"] and all(c is daint.connection for _, c, _ in seen), seen)
    check("…in a thread, never on the loop", all(t != here for _, _, t in seen), seen)
    check("the accounts and the places are kept with the tab (the terminal's too), set on the app's loop",
          daint.accounts == ["proj1", "proj2"] and daint.places == [("Home", "/users/me"), ("Scratch", "/scratch/me")] and core.loop_threads
          and all(t == here for t in core.loop_threads))
    seen.clear()
    check("…and not asked again", (await core.wizard_accounts("tab:daint")) == ["proj1", "proj2"]
          and (await core.wizard_places("tab:daint"))[1] == ("Scratch", "/scratch/me") and seen == [], seen)
    facts = await core.wizard_end("tab:daint")
    check("what the tab knows by then", facts["home"] == "/users/me" and facts["tab"] == {"destination": "daint", "name": "daint"}
          and facts["accounts"] == ["proj1", "proj2"] and facts["places"] == daint.places, facts)
    await core.wizard_list("local", "/d")
    check("this machine: with no connection (here)", seen[-1][:2] == ("list", None), seen)
    seen.clear()
    not_ready = (await core.wizard_list("tab:jedi", "/d"), await core.wizard_count("tab:jedi", ["/d"]), await core.wizard_accounts("tab:jedi"),
                 await core.wizard_places("tab:jedi"), await core.wizard_mkdir("tab:jedi", "/d/new"))
    check("a tab that is not connected: refused, said so; nothing is asked (of this machine instead, or of a connection that would wait)",
          not_ready == ((None, None, "connect jedi first"), None, None, [], ("connect jedi first", "")) and seen == [], (not_ready, seen))
    closed = (await core.wizard_list("tab:gone", "/d"), await core.wizard_mkdir("tab:gone", "/d/new"), await core.wizard_accounts("tab:gone"))
    check("a tab that is not open: said", closed == ((None, None, "its tab is not open"), ("its tab is not open", ""), None) and seen == [], closed)
    def fails(*args, **kw):
      raise OSError("sacctmgr: command not found")
    monkeypatch.setattr(jobs, "slurm_accounts", fails)
    daint.accounts = None
    check("accounts that cannot be looked up: none, and not kept (asked again next time)", (await core.wizard_accounts("tab:daint")) is None and daint.accounts is None)
    monkeypatch.setattr(remote, "run_cmd", lambda *a, **kw: types.SimpleNamespace(returncode=1, stderr="/d/new cannot be written\n"))
    check("a folder that cannot be written: what the cluster said", (await core.wizard_mkdir("tab:daint", "/d/new")) == ("/d/new cannot be written", ""))
  asyncio.run(main())


def test_defined_endpoints_and_ends_that_are_gone(check, monkeypatch, tmp_path):
  from slurp.transfer import globus as G, rclone as RC
  clusters = tabs()
  store = E.EndpointStore(str(tmp_path / "endpoints.json"))
  store.defs = [E.EndpointDef("b1", "bucket", "s3", {"bucket": "data"}), E.EndpointDef("g1", "coll", "globus", {"collection": "c-1"})]
  core = Core(clusters, store)
  asked = []
  class Remote:
    def __init__(self, definition):
      asked.append(("keys", definition.id, threading.get_ident()))
      self.env = {"RCLONE_CONFIG_X_SECRET": "s3cr3t"}
    def path(self, p):
      return "x:data" + p
  monkeypatch.setattr(RC, "Endpoint", Remote)
  monkeypatch.setattr(RC, "lsjson", lambda env, p: asked.append(("lsjson", p)) or [{"name": "in", "dir": True, "size": -1, "mtime": 2.0}])
  monkeypatch.setattr(RC, "make_folder", lambda e, p: asked.append(("mkdir", p)) or "S3 keeps no empty folders: it is there once something is copied into it")
  monkeypatch.setattr(G, "client", lambda: "tc")
  monkeypatch.setattr(E, "kept_state", lambda d: ("not connected", "")) # (set up: its keys are there, not tested in this session)
  monkeypatch.setattr(G, "ls", lambda tc, cid, path: asked.append(("globus ls", cid, path)) or [{"name": "run", "dir": True, "size": 0, "mtime": 3.0}])
  async def main():
    here = threading.get_ident()
    listed = await core.wizard_list("b1", "/in")
    check("a bucket: listed with rclone on this machine; its keys read from the keyring in the thread, none of them in the answer",
          listed == ("/in", [{"name": "in", "dir": True, "size": -1, "mtime": 2.0}], "") and asked[0][:2] == ("keys", "b1") and asked[0][2] != here
          and asked[1] == ("lsjson", "x:data/in") and "s3cr3t" not in repr(listed), (listed, asked))
    check("…a new folder there: rclone's, with its note", (await core.wizard_mkdir("b1", "/in/new")) ==
          ("", "S3 keeps no empty folders: it is there once something is copied into it") and asked[-1] == ("mkdir", "/in/new"), asked)
    check("a Globus collection: listed through Globus, its home as Globus names it", (await core.wizard_list("g1", "/~/run")) ==
          ("/~/run/", [{"name": "run", "dir": True, "size": 0, "mtime": 3.0}], "") and asked[-1] == ("globus ls", "c-1", "/~/run"), asked)
    def refuses(env, p):
      raise RC.RcloneError("the bucket data does not exist")
    monkeypatch.setattr(RC, "lsjson", refuses)
    check("…what rclone says when it cannot", (await core.wizard_list("b1", "/in")) == (None, None, "the bucket data does not exist"))
    check("a defined endpoint that is not connected is tested (once, by who asks); one that is not there is not",
          (await core.wizard_test("b1")) is True and (await core.wizard_test("g1")) in (True, False) and (await core.wizard_test("gone")) is False
          and core.app.transfers.tested[0] == ("s3", "b1"), core.app.transfers.tested)
    core.app.transfers.endpoint_status["b1"] = ("connected", "lists 3 entries")
    before = len(core.app.transfers.tested)
    check("…one that is connected is not tested again", (await core.wizard_test("b1")) is False and len(core.app.transfers.tested) == before)
    e = await core.wizard_resolve({"endpoint": "tab:gone", "name": "gone", "tab": {"destination": "gone", "name": "the old one"}})
    check("the end of a transfer whose tab is closed: as an endpoint that is not open, with its name",
          (e["id"], e["name"], e["kind"], e["state"], e["words"], e["uid"]) == ("tab:gone", "the old one", "tab", "tab not open", "its tab is not open", None), e)
    e = await core.wizard_resolve({"endpoint": "deleted-one"})
    check("…one whose endpoint was deleted", (e["name"], e["state"], e["words"]) == ("(deleted)", "failed", "this endpoint was deleted"), e)
    check("…what is no end", (await core.wizard_resolve("x")) is None and (await core.wizard_resolve({"endpoint": 3})) is None)
    check("the tab of an end: by its destination; this machine's", core.end_cluster("tab:daint") is clusters[1] and core.end_cluster("local") is clusters[0]
          and core.end_cluster("tab:gone") is None and core.end_cluster("b1") is None and core.end_cluster(None) is None)
  asyncio.run(main())
