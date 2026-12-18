"""Changes to the categories come one at a time per file: each reads the file, changes it and writes it back, so two at
once (two views of the same tab, a cancel reason and a category, a load writing the changes kept meanwhile) each wrote
the file without the other's change. Here on this machine's file (no connection: a local tab)."""
import threading
import time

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
  hold = threading.Event()
  def holding(store):
    hold.wait(5)
    return store.add("c")
  first = threading.Thread(target=c.change, args=("lab", holding))
  first.start()
  time.sleep(0.1)
  waiting = remote.start_worker(ThreadScheduler(deliver_inline=True), lambda: c.change("lab", slowly("d", 0)), "categories", connection=None)
  time.sleep(0.3)
  waiting.abort.set()
  check("a worker waiting for its turn stops when it is aborted", waiting.wait(2) is None and not waiting.is_running)
  hold.set()
  first.join(5)
  check("…and changes nothing; the one before it is kept", "c" in c.load("lab").paths and "d" not in c.load("lab").paths, c.load("lab").paths)
