"""Transfers with S3 (rclone on this machine, an S3 server in the test): the check (rclone, what the sources hold, the
destination listed and written), a run with its progress, Pause and Continue (what is there is skipped), a run again
copies nothing, Verify, Copy as a command (the keys as placeholders), the keys only in the keyring"""
import copy
import json
import os
import queue
import shutil
import time
import types

import pytest

from slurp.transfer import endpoints as E, manager as MG, model as M, secrets as S

pytestmark = pytest.mark.skipif(not shutil.which("rclone"), reason="needs rclone")
moto_server = pytest.importorskip("moto.server")
boto3 = pytest.importorskip("boto3")


@pytest.fixture
def s3():
  import urllib.request
  server = moto_server.ThreadedMotoServer(ip_address="127.0.0.1", port=0)
  server.start()
  host, port = server.get_host_and_port()
  url = f"http://{host}:{port}"
  urllib.request.urlopen(urllib.request.Request(url + "/moto-api/reset", method="POST")).read()
  client = boto3.client("s3", endpoint_url=url, aws_access_key_id="AK", aws_secret_access_key="SK", region_name="us-east-1")
  client.create_bucket(Bucket="data")
  yield url, client
  server.stop()


class App:
  def __init__(self):
    self.clusters = [types.SimpleNamespace(name="Local", destination=None, connection=None, ssh=None, pre_login="")]
    self.calls, self.notes = queue.Queue(), []

  def call_from_thread(self, fn, *args):
    self.calls.put((fn, args))

  def notify(self, message, title="", severity="information", timeout=None):
    self.notes.append((title, message, severity))

  def pump(self):
    while True:
      try:
        fn, args = self.calls.get_nowait()
      except queue.Empty:
        return
      fn(*args)


def until(app, m, cond, seconds=30):
  end = time.time() + seconds
  while time.time() < end:
    app.pump()
    m.tick()
    if cond():
      return True
    time.sleep(0.05)
  app.pump()
  return cond()


def keys(client):
  return sorted(o["Key"] for o in client.list_objects_v2(Bucket="data").get("Contents", []))


def setup(tmp_path, url):
  store = E.EndpointStore(str(tmp_path / "endpoints.json"))
  store.add(E.EndpointDef("s1", "my bucket", "s3", {"provider": "Other", "endpoint": url, "region": "us-east-1", "bucket": "data"},
                          ["access_key", "secret_key"]))
  S.put(S.user("s1", "access_key"), "AK")
  S.put(S.user("s1", "secret_key"), "SK")
  src = tmp_path / "src" / "run1"
  (src / "sub").mkdir(parents=True)
  (src / "sub" / "big.bin").write_bytes(os.urandom(4_000_000))
  (src / "b.txt").write_text("hello")
  return store, src


def test_up_pause_continue_verify(check, s3, tmp_path):
  url, client = s3
  store, src = setup(tmp_path, url)
  app = App()
  m = MG.Manager(app, M.Store(str(tmp_path / "transfers.json")), store)
  check("this machine and S3: rclone here", E.rclone_routes(store, {"endpoint": "local"}, {"endpoint": "s1"}) == ["rclone-here"])
  check("a tab and S3: rclone on the cluster, or here over slurp's SSH",
        E.rclone_routes(store, {"endpoint": "tab:jedi"}, {"endpoint": "s1"}) == ["rclone-cluster", "rclone-here"])
  t = M.Transfer(M.new_id(), "up", {"endpoint": "local", "paths": [str(src)]}, {"endpoint": "s1", "name": "my bucket", "path": "/in"},
                 route="rclone-here", runs_on="slurp", options={"bwlimit": "1"})
  m.add(t)
  plan = m.rclone_check(t, lambda p: None)
  check("the check: passed, what the sources hold, the destination written", plan["routes"]["rclone-here"]["ok"]
        and plan["total_bytes"] == 4_000_005 and "can be written" in plan["steps"]["rclone"]["text"], plan)
  t.plan = plan
  text = m.command_text(t)
  check("Copy as a command: rclone copy, the keys as placeholders", "rclone --config '' copy" in text and "SK" not in text.replace("SKIP", "")
        and "=$AWS_SECRET_ACCESS_KEY" in text and "export RCLONE_CONFIG_" in text, text)
  m.run_now(t)
  check("running, with its progress", until(app, m, lambda: t.state == "running" and t.progress.get("bytes", 0) > 0), (t.state, t.progress))
  m.pause(t)
  check("paused", until(app, m, lambda: t.state == "paused"), (t.state, t.message))
  check("paused mid-run: Continue", m.paused_mid_run(t))
  t.options = {}
  m.resume(t)
  check("Continue: done", until(app, m, lambda: t.state == "done", 60), (t.state, t.message))
  check("all of it there", keys(client) == ["in/run1/b.txt", "in/run1/sub/big.bin"], keys(client))
  m.run_now(t)
  check("a run again: done, nothing copied", until(app, m, lambda: t.state == "done" and len(t.runs) == 3, 30) and t.runs[-1]["files"] == 0, t.runs[-1:])
  results = []
  m.verify(t, results.append)
  check("Verify: the same", until(app, m, lambda: results, 30) and results[0][0], results)
  client.put_object(Bucket="data", Key="in/run1/b.txt", Body=b"changed")
  results.clear()
  m.verify(t, results.append)
  check("Verify: a difference found", until(app, m, lambda: results, 30) and not results[0][0] and "1 difference" in results[0][1], results)


def test_down_and_errors(check, s3, tmp_path):
  url, client = s3
  store, src = setup(tmp_path, url)
  client.put_object(Bucket="data", Key="runs/a.h5", Body=b"1" * 100)
  client.put_object(Bucket="data", Key="runs/b.h5", Body=b"2" * 200)
  client.put_object(Bucket="data", Key="runs/c.txt", Body=b"3")
  app = App()
  m = MG.Manager(app, M.Store(str(tmp_path / "transfers.json")), store)
  down = tmp_path / "down"
  t = M.Transfer(M.new_id(), "down", {"endpoint": "s1", "paths": ["/runs/*.h5"]}, {"endpoint": "local", "path": str(down)},
                 route="rclone-here", runs_on="slurp")
  t.plan = {"routes": {"rclone-here": {"ok": True}}}
  m.add(t)
  m.run_now(t)
  check("down: each match", until(app, m, lambda: t.state == "done") and sorted(os.listdir(down)) == ["a.h5", "b.h5"],
        (t.state, t.message, os.listdir(down) if down.exists() else None))
  S.delete(S.user("s1", "secret_key"))
  check("a key missing: not set up, said", E.default_state(store.get("s1"))[0] == "not set up")
  plan = m.rclone_check(t, lambda p: None)
  check("the check says so", not plan["routes"]["rclone-here"]["ok"] and "keyring has no secret key" in plan["routes"]["rclone-here"]["why"], plan)


def test_make_folder(check, s3, tmp_path):
  """New folder… on S3: an rclone mkdir there does nothing and says nothing (S3 keeps no empty folders), also without
  write rights: the folder is shown writable by a marker written and deleted in it; a note says it is there once
  something is copied into it (moto checks no keys or rights: a refusal is tested with WebDAV, read only)"""
  from slurp.transfer import rclone as RC
  url, client = s3
  store, _ = setup(tmp_path, url)
  d = store.get("s1")
  note = RC.make_folder(RC.Endpoint(d), "/new")
  check("made: the note of S3's empty folders", "no empty folders" in note, note)
  check("no marker left", keys(client) == [], keys(client))


def test_a_run_on_the_cluster_that_does_not_start(check, tmp_path, monkeypatch):
  """The keys are in the run's folder there before Slurm is asked for the job; it refuses it: they are removed (they stayed there for
  good, also once the transfer was deleted, as slurp did not know that folder yet). So are those of a run whose connection was lost just
  then, once the tab is connected again, whatever became of the transfer meanwhile"""
  store, src = setup(tmp_path, "http://127.0.0.1:9")
  bin_, seen = tmp_path / "bin", tmp_path / "seen"
  bin_.mkdir()
  (bin_ / "sbatch").write_text(f'#!/bin/sh\n[ ! -e "{bin_}/slow" ] || sleep 1.5\ncp "$(dirname "$2")/keys" "{seen}"\n[ ! -e "{bin_}/slow" ] || sleep 0.5\n'
                               'echo "sbatch: error: Invalid account" >&2\nexit 1\n')
  (bin_ / "sbatch").chmod(0o755)
  monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
  monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
  app = App()
  def slurp():
    m = MG.Manager(app, M.Store(str(tmp_path / "transfers.json")), store)
    monkeypatch.setattr(m, "end_cluster", lambda ref: app.clusters[0] if E.ref_id(ref).startswith("tab:") else None) # (the tab daint: here)
    return m
  m = slurp()
  t = M.Transfer(M.new_id(), "up", {"endpoint": "tab:daint", "tab": {"destination": "daint", "name": "daint"}, "paths": [str(src)]},
                 {"endpoint": "s1", "path": "/in"}, route="rclone-cluster", runs_on="job", options={"account": "none"})
  t.secrets_to = {"daint": ["s1"]}
  m.add(t)
  m.start(t)
  ok = until(app, m, lambda: t.state == "failed")
  check("Slurm refuses it: said", ok and "Invalid account" in t.message, (t.state, t.message))
  folder = tmp_path / "cache" / "slurp" / "transfers" / t.id
  check("…the keys were there, and are gone", until(app, m, lambda: seen.exists() and "SK" in seen.read_text() and not (folder / "keys").exists())
        and (folder / "job.sh").exists(), (seen.exists(), sorted(os.listdir(folder)) if folder.exists() else None))
  removing, sh = [], MG.Host.sh
  def slow(self, script, *args, **how):
    if "/keys" in script:
      removing.append(script)
      time.sleep(1)
    return sh(self, script, *args, **how)
  monkeypatch.setattr(MG.Host, "sh", slow)
  seen.unlink()
  m.start(t)
  ok = until(app, m, lambda: t.state == "failed" and removing)
  seen.unlink()
  (bin_ / "slow").touch()
  m.start(t)
  ok = ok and until(app, m, lambda: seen.exists())
  known = len(m.store.keys)
  ok = ok and until(app, m, lambda: t.state == "failed")
  (bin_ / "slow").unlink()
  check("run again while they are being removed: it has its own, which are known of", ok and "SK" in seen.read_text() and known == 1, (t.state, t.message, removing, known))
  ok = until(app, m, lambda: not (folder / "keys").exists() and not m.store.keys)
  check("…which are gone after it, and no more is known of them", ok and "keys" not in json.loads((tmp_path / "transfers.json").read_text()), m.store.keys)

  lost = [True]
  monkeypatch.setattr(MG.Host, "ready", property(lambda self: not lost[0]))
  m.start(t)
  check("known of from its start on (slurp may end then)", len(m.store.keys) == 1, m.store.keys)
  m.store.keys.clear() # (as if a slurp had started it that did not do so)
  ok = until(app, m, lambda: t.state == "failed") and len(m.store.keys) == 1
  time.sleep(0.5)
  check("the connection is lost just then: they stay", ok and (folder / "keys").exists(), (t.state, t.message))
  prepare = MG.RN.prepare
  monkeypatch.setattr(MG.RN, "prepare", lambda *a, **how: (_ for _ in ()).throw(OSError("Disk quota exceeded")))
  m.start(t) # (a run that does not come so far; then another route, Delete, and slurp ends)
  ok = until(app, m, lambda: t.state == "failed" and "quota" in t.message)
  monkeypatch.setattr(MG.RN, "prepare", prepare)
  new = copy.deepcopy(t)
  new.route, new.runs_on = "rclone-here", "slurp"
  stored, why = m.save_transfer(new, t.id)
  m.delete(t)
  until(app, m, lambda: False, 1)
  m = slurp()
  until(app, m, lambda: False, 1)
  check("…while the tab is away", ok and stored and (folder / "keys").exists() and not m.transfers, (t.message, why))
  lost[0] = False
  check("…and are gone once it is back", until(app, m, lambda: not (folder / "keys").exists() and not m.store.keys), sorted(os.listdir(folder)))


def test_keys_on_two_clusters(check, tmp_path, monkeypatch):
  """The keys of runs of one transfer are on two clusters still (it was given another end), and cannot be removed on the first (its disk is
  full): those on the other are, though (they had no turn: the first was tried again each minute)"""
  places = [{"transfer": "t1", "endpoint": f"tab:{name}", "tab": {"destination": name, "name": name}} for name in ("alps", "daint")]
  (tmp_path / "transfers.json").write_text(json.dumps({"transfers": [], "keys": places}))
  app, now, asked = App(), [1000], []
  m = MG.Manager(app, M.Store(str(tmp_path / "transfers.json")), E.EndpointStore(str(tmp_path / "endpoints.json")))
  class Host:
    ready = True
    def __init__(self, name):
      self.name = name
    def sh(self, script, *args, **how):
      asked.append(self.name)
      if self.name == "alps":
        raise OSError("Disk quota exceeded")
      return types.SimpleNamespace(returncode=0)
  monkeypatch.setattr(MG, "Host", Host)
  monkeypatch.setattr(MG.RN, "folder_of", lambda host, t: "/scratch/t1")
  monkeypatch.setattr(m, "end_cluster", lambda place: place["tab"]["name"])
  monkeypatch.setattr(MG, "time", types.SimpleNamespace(monotonic=lambda: now[0], time=time.time, sleep=time.sleep))
  for turn in range(1, 5):
    until(app, m, lambda: len(asked) == turn and app.calls.qsize())
    app.pump()
    now[0] += 61
  check("each has its turn, the one that failed again after that", asked == ["alps", "daint", "alps", "alps"] and m.store.keys == places[:1]
        and json.loads((tmp_path / "transfers.json").read_text())["keys"] == places[:1], (asked, m.store.keys))


def test_rclone_only_on_the_transfer_nodes(check, s3, tmp_path, monkeypatch):
  """A tab whose login nodes have no rclone, with a transfer partition: rclone on the cluster passes as a transfer job
  only (its nodes may have rclone: checked there with srun); without a partition: not; rclone here over SSH too"""
  import subprocess
  from slurp.transfer import plan as P
  url, client = s3
  store, src = setup(tmp_path, url)
  app = App()
  m = MG.Manager(app, M.Store(str(tmp_path / "transfers.json")), store)
  cluster = types.SimpleNamespace(name="daint", destination="daint", connection=types.SimpleNamespace(ready=True, control_path="/x", destination="daint"))
  monkeypatch.setattr(m, "end_cluster", lambda ref: cluster if E.ref_id(ref).startswith("tab:") else None)
  class Host:
    def __init__(self, c):
      self.name = c.name
    def sh(self, script, *args, **kw):
      return subprocess.CompletedProcess([], 0, "", "") # (the login node: no rclone)
  monkeypatch.setattr(MG, "Host", Host)
  monkeypatch.setattr(MG.RC, "version", lambda: (1, 60, 1))
  t = M.Transfer(M.new_id(), "up", {"endpoint": "tab:daint", "tab": {"destination": "daint", "name": "daint"}, "paths": ["/scratch/run1"]},
                 {"endpoint": "s1", "path": "/in"}, route="rclone-cluster", runs_on="job")
  monkeypatch.setattr(MG.P, "partition_of", lambda c, site: "xfer")
  plan = m.rclone_check(t, lambda p: None)
  info = plan["routes"]["rclone-cluster"]
  check("with a transfer partition: passes, as a transfer job only", info["ok"] and info["runs_on"] == ["job"] and plan["recommended"] == "rclone-cluster", plan)
  check("…said", "not on the login node of daint" in plan["steps"]["rclone"]["text"] and "xfer" in plan["steps"]["rclone"]["text"], plan["steps"])
  t.plan = plan
  check("set up as a transfer job: may run", m.route_passed(t))
  t.runs_on = "detached"
  check("set up (before) to run detached on the login node: does not pass (Run now says: only as a transfer job)", not m.route_passed(t))
  t.runs_on = "job"
  monkeypatch.setattr(MG.P, "partition_of", lambda c, site: "")
  plan = m.rclone_check(t, lambda p: None)
  check("without one: not", not plan["routes"]["rclone-cluster"]["ok"] and "not installed on daint" in plan["routes"]["rclone-cluster"]["why"], plan["routes"])

  calls = []
  class Node:
    def __init__(self, out):
      self.out = out
    def sh(self, script, *args, **kw):
      calls.append(args)
      return subprocess.CompletedProcess([], 0, self.out, "")
  check("rclone on a node of the partition", P.rclone_on(Node("rclone v1.68.2\n"), "xfer", "g34") == (True, "rclone 1.68.2 on a node of xfer")
        and "--partition=xfer" in calls[-1] and "--account=g34" in calls[-1], calls[-1:])
  ok, words = P.rclone_on(Node("sh: rclone: command not found\n"), "xfer")
  check("none there: said", ok is False and "no rclone on a node of xfer" in words, words)
  ok, words = P.rclone_on(Node("srun: error: Unable to allocate resources: Immediate execution impossible\n"), "xfer")
  check("no node free: not checked", ok is None and "not checked" in words, words)
