"""Changes to the categories come one at a time per file: each reads the file, changes it and writes it back, so two at
once (two views of the same tab, a cancel reason and a category, a load writing the changes kept meanwhile) each wrote
the file without the other's change. Here on this machine's file (no connection: a local tab), and on that of two
clusters with one home."""
import json
import os
import shutil
import threading
import time

import pytest
from clusterkit import Cluster

from slurp.cluster import categories as c
from slurp.cluster import remote
from slurp.cluster.workers import ThreadScheduler


def slowly(name, wait=0.3):
  def add(store):
    time.sleep(wait) # (meanwhile the other change has read the file)
    return store.add(name)
  return add


def test_one_change_at_a_time(check):
  threads = [threading.Thread(target=c.change, args=("lab", slowly(name))) for name in ("a", "b")]
  for t in threads:
    t.start()
  for t in threads:
    t.join(10)
  check("two changes at once: both kept", sorted(c.load("lab").paths) == ["a", "b"], c.load("lab").paths)
  hold, holds = threading.Event(), threading.Event()
  def holding(store):
    holds.set()
    hold.wait(5)
    return store.add("c")
  first = threading.Thread(target=c.change, args=("lab", holding))
  first.start()
  holds.wait(5)
  waiting = remote.start_worker(ThreadScheduler(deliver_inline=True), lambda: c.change("lab", slowly("d", 0)), "categories", connection=None)
  time.sleep(0.3)
  waiting.abort.set()
  check("a worker waiting for its turn stops when it is aborted", waiting.wait(2) is None and not waiting.is_running)
  hold.set()
  first.join(5)
  check("…and changes nothing; the one before it is kept", "c" in c.load("lab").paths and "d" not in c.load("lab").paths, c.load("lab").paths)


def test_in_the_order_they_came(check):
  order = []
  def turn(n):
    with c.alone("a file"):
      order.append(n)
  with c.alone("a file"):
    threads = [threading.Thread(target=turn, args=(n,)) for n in range(12)]
    for n, t in enumerate(threads):
      t.start()
      while len(c._lines["a file"]) < n + 2: # (it has come)
        time.sleep(0.001)
    time.sleep(0.5) # (each has looked again meanwhile)
  for t in threads:
    t.join(10)
  check("as they came", order == list(range(12)), order)
  check("and nobody is left in the line", c._lines["a file"] == [], c._lines)


def test_two_clusters_with_one_home(check, tmp_path, monkeypatch):
  """Their tabs have a connection each, and change the same file"""
  daint, eiger = Cluster(tmp_path), Cluster(tmp_path, "eiger")
  threads = [threading.Thread(target=remote.run_with, args=(tab, lambda tab=tab: c.change(tab.destination, slowly(f"of {tab.destination}"))))
             for tab in (daint, eiger)]
  for t in threads:
    t.start()
  for t in threads:
    t.join(20)
  def there():
    return {name: part["categories"] for name, part in remote.run_with(daint, c.read_all)["clusters"].items()}
  check("two changes at once: both kept", there() == {"daint": ["of daint"], "eiger": ["of eiger"]}, there())
  monkeypatch.setattr(c, "OTHER_TAB", 0.5)
  hold = threading.Event()
  first = threading.Thread(target=remote.run_with, args=(daint, lambda: c.change("daint", lambda store: hold.wait(20) and store.add("late"))))
  first.start()
  time.sleep(0.5)
  took = []
  for name in ("in time", "the next"):
    began = time.monotonic()
    remote.run_with(eiger, lambda name=name: c.change("eiger", lambda store: store.add(name)))
    took.append(time.monotonic() - began)
  hold.set()
  first.join(20)
  check("one that takes long (its cluster gives no answer) does not hold up the other tab's for good, and only the first of them",
        0.5 <= took[0] < 10 and took[1] < took[0] - 0.3, took)


def test_local_and_a_cluster_with_one_home(check, tmp_path, monkeypatch):
  """(slurp on a login node: Local is that cluster)"""
  monkeypatch.setenv("HOME", str(tmp_path))
  monkeypatch.delenv("XDG_CONFIG_HOME")
  threads = [threading.Thread(target=remote.run_with, args=(tab, lambda name=name: c.change(name, slowly(f"of {name}"))))
             for tab, name in ((None, "daint"), (Cluster(tmp_path, "eiger"), "eiger"))]
  for t in threads:
    t.start()
  for t in threads:
    t.join(20)
  there = {name: part["categories"] for name, part in remote.run_with(None, c.read_all)["clusters"].items()}
  check("two changes at once: both kept", there == {"daint": ["of daint"], "eiger": ["of eiger"]}, there)


def test_one_that_stands_still_half_way(check, tmp_path, monkeypatch):
  """The change of one tab has read the file and gets no answer for longer than the other tab waits for it: what that one writes meanwhile
  stays, and so does its own (it wrote the file as it had read it)"""
  monkeypatch.setattr(c, "OTHER_TAB", 0.3)
  for n, step in enumerate(("mkdir -p", "not all of the text", "mv -f")):
    home = tmp_path / str(n)
    home.mkdir()
    daint, eiger = Cluster(home), Cluster(home, "eiger")
    stands, goes_on, answers = threading.Event(), threading.Event(), daint.request
    def request(requests, *a, step=step, stands=stands, goes_on=goes_on, answers=answers, **k):
      if not stands.is_set() and step in " ".join(map(str, requests[0][0])):
        stands.set()
        goes_on.wait(20)
      return answers(requests, *a, **k)
    daint.request = request
    first = threading.Thread(target=remote.run_with, args=(daint, lambda tab=daint: c.change("daint", lambda store: store.add("first"))))
    first.start()
    check(f"(it stands still at: {step})", stands.wait(20))
    remote.run_with(eiger, lambda: c.change("eiger", lambda store: store.add("second")))
    goes_on.set()
    first.join(20)
    folder = home / ".config" / "slurp"
    there = {name: part["categories"] for name, part in json.loads((folder / "categories.json").read_text())["clusters"].items()}
    check(f"both are there (it stood still at: {step})", there == {"daint": ["first"], "eiger": ["second"]}, there)
    check("and nothing else is left", [p.name for p in folder.iterdir()] == ["categories.json"], list(folder.iterdir()))


def test_two_that_go_on_at_the_same_moment(check, tmp_path, monkeypatch):
  """(the network stood still under both tabs: they go on in step) Both had read the same file, and both saw that it still was as they moved theirs into place"""
  monkeypatch.setattr(c, "OTHER_TAB", 0.6)
  (tmp_path / "bin").mkdir()
  (tmp_path / "bin" / "mv").write_text(f'#!/bin/sh\nsleep 0.2\nexec {shutil.which("mv")} "$@"\n') # (between the look and the move)
  (tmp_path / "bin" / "mv").chmod(0o755)
  daint, eiger = Cluster(tmp_path, first=tmp_path / "bin"), Cluster(tmp_path, "eiger", first=tmp_path / "bin")
  goes_on, answers = threading.Event(), (daint.request, eiger.request)
  def stands(requests, *a, **k):
    if "not all of the text" in " ".join(map(str, requests[0][0])): # (it has read the file)
      goes_on.wait(20)
    return answers[0](requests, *a, **k)
  def last(requests, *a, **k):
    if "mv -f" in " ".join(map(str, requests[0][0])):
      goes_on.set()
    return answers[1](requests, *a, **k)
  daint.request, eiger.request = stands, last
  threads = [threading.Thread(target=remote.run_with, args=(tab, lambda name=name: c.change(name, lambda store: store.add(f"of {name}"))))
             for tab, name in ((daint, "daint"), (eiger, "eiger"))]
  for t in threads:
    t.start()
    time.sleep(0.1)
  for t in threads:
    t.join(20)
  there = {name: part["categories"] for name, part in json.loads((tmp_path / ".config" / "slurp" / "categories.json").read_text())["clusters"].items()}
  check("both are there", there == {"daint": ["of daint"], "eiger": ["of eiger"]}, there)


def test_one_that_lost_its_place(check, tmp_path, monkeypatch):
  """(the other tab did not wait for it any longer) It lines up again; beside the line one change after the other of that tab (those
  kept while the connection was gone, say) came between its reading and its writing"""
  monkeypatch.setattr(c, "OTHER_TAB", 1)
  daint, eiger, others = Cluster(tmp_path), Cluster(tmp_path, "eiger"), []
  answers, path = daint.request, remote.run_with(daint, c.file_path)
  def request(requests, *a, **k):
    if "mv -f" in " ".join(map(str, requests[0][0])):
      n = len(others)
      others.append(threading.Thread(target=remote.run_with, args=(eiger, lambda: c.change("eiger", lambda store: store.add(f"other {n}")))))
      others[n].start()
      while others[n].is_alive() and (n == 0 or len(c._lines.get(path, [])) < 2): # (until it is made, or waits; the first one waits as long as it does)
        time.sleep(0.01)
    return answers(requests, *a, **k)
  daint.request = request
  remote.run_with(daint, lambda: c.change("daint", lambda store: store.add("mine")))
  for t in others:
    t.join(20)
  there = {name: part["categories"] for name, part in json.loads((tmp_path / ".config" / "slurp" / "categories.json").read_text())["clusters"].items()}
  check("all are there", there == {"daint": ["mine"], "eiger": [f"other {n}" for n in range(len(others))]}, there)


@pytest.mark.parametrize("where", ["local", "cluster", "cluster without sha256sum"])
def test_another_slurp_beside(check, tmp_path, monkeypatch, where):
  """(on another machine, or a second one here: they do not wait for each other) What it writes between the reading and the writing of a change"""
  monkeypatch.setenv("HOME", str(tmp_path))
  monkeypatch.delenv("XDG_CONFIG_HOME")
  (tmp_path / "bin").mkdir()
  if where.endswith("sha256sum"):
    (tmp_path / "bin" / "sha256sum").write_text("#!/bin/sh\nexit 127\n")
    (tmp_path / "bin" / "sha256sum").chmod(0o755)
  tab, path = None if where == "local" else Cluster(tmp_path, first=tmp_path / "bin"), tmp_path / ".config" / "slurp" / "categories.json"
  def there():
    return {name: part["categories"] for name, part in json.loads(path.read_text())["clusters"].items()}
  def change(times):
    turns = []
    def add(store):
      turns.append(len(turns) + 1)
      if len(turns) <= times:
        c.write_all({"version": 1, "clusters": {"eiger": {"categories": [f"theirs {len(turns)}"], "jobs": {}}}})
      return store.add("mine")
    remote.run_with(tab, lambda: c.change("daint", add))
    return turns
  turns = change(1)
  if where.endswith("sha256sum"):
    check("(cannot be compared there: written as it is)", turns == [1] and there() == {"daint": ["mine"]}, (turns, there()))
    return
  check("the first category, just as the other slurp makes one: both are there", turns == [1, 2] and there() == {"daint": ["mine"], "eiger": ["theirs 1"]}, (turns, there()))
  check("nothing else is left", [p.name for p in path.parent.iterdir()] == ["categories.json"], list(path.parent.iterdir()))
  turns = change(0)
  check("(alone: once)", turns == [1] and there() == {"daint": ["mine"], "eiger": ["theirs 1"]}, (turns, there()))
  turns = change(9)
  check("one that writes all the time does not hold it up for good", turns == [1, 2, 3, 4, 5] and there()["daint"] == ["mine"], (turns, there()))


def test_two_writers_at_once(check, tmp_path):
  """(two slurps on two machines, which do not wait for each other) one moves its file into place while the other is still writing: with
  one name for both, the end of what that wrote made a file of zero bytes, which it moved into place then"""
  (tmp_path / "bin").mkdir()
  waits, goes_on = tmp_path / "waits", tmp_path / "goes on"
  (tmp_path / "bin" / "dd").write_text(f'''#!/bin/sh
case "$*" in *count=0*) : > "{waits}"; i=0; while [ ! -e "{goes_on}" ] && [ $i -lt 1000 ]; do i=$((i+1)); sleep 0.02; done;; esac
exec {shutil.which("dd")} "$@"
''')
  (tmp_path / "bin" / "dd").chmod(0o755)
  slow, quick = Cluster(tmp_path, first=tmp_path / "bin"), Cluster(tmp_path, "eiger")
  def write(name):
    c.write_all({"version": 1, "clusters": {name: {"categories": ["proj"], "jobs": {}}}})
  first = threading.Thread(target=remote.run_with, args=(slow, lambda: write("daint")))
  first.start()
  end = time.monotonic() + 20
  while not waits.exists() and time.monotonic() < end:
    time.sleep(0.02)
  remote.run_with(quick, lambda: write("eiger"))
  goes_on.write_text("")
  first.join(20)
  folder = tmp_path / ".config" / "slurp"
  text = (folder / "categories.json").read_text()
  check("(the other was half way)", waits.exists())
  check("the file is that of the last one, whole", text.startswith("{") and json.loads(text)["clusters"].keys() == {"daint"}, repr(text[:60]))
  check("and nothing else is left", [p.name for p in folder.iterdir()] == ["categories.json"], list(folder.iterdir()))


@pytest.mark.parametrize("linked", [False, True])
def test_a_write_cut_off_half_way(check, tmp_path, linked):
  """(its connection ended, or its load was given up) leaves what it had written; it is taken away with a later change, not one that is written just now"""
  folder, daint = tmp_path / ".config" / "slurp", Cluster(tmp_path)
  folder.mkdir(parents=True)
  if linked: # (the folder is on another disk)
    folder.rename(tmp_path / "there")
    folder.symlink_to(tmp_path / "there")
  for name, age in (("categories.json.slurp.tmp", 7200), ("categories.json.0123456789abcdef.tmp", 7200), ("categories.json.fedcba9876543210.tmp", 60), ("other.tmp", 7200)):
    (folder / name).write_text("{")
    os.utime(folder / name, (time.time() - age,) * 2)
  remote.run_with(daint, lambda: c.change("daint", lambda store: store.add("proj")))
  left = sorted(p.name for p in folder.iterdir())
  check("only what is an hour old goes", left == ["categories.json", "categories.json.fedcba9876543210.tmp", "other.tmp"], left)
