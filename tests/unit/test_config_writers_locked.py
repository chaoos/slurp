"""The writers of what Options shows read the config under its lock, as Options' Save and a browser's mute do (in a
thread, decision L2.3 of M5): what one of them wrote while another was about to write stays (Mute … everywhere, a
drive's mount, a progress file or pattern chosen, against a browser's Save, mute or Forget)"""
import json
import threading
import time
from types import SimpleNamespace

from slurp import config, findings
from slurp.cluster import jobs
from slurp.links import mounts


def raced(write, other):
  """write() in a thread while another writer holds the lock and writes other: what the config is after both"""
  config.update_config(checks_muted=[], drive_mounts={}, progress_files={}, array_progress_patterns={})
  with config._lock:
    t = threading.Thread(target=write)
    t.start()
    time.sleep(0.3) # (a writer that read before the lock has read by now)
    data = config.load_config()
    data.update(other)
    with open(config.config_path(), "w") as f:
      json.dump(data, f)
  t.join(5)
  return config.load_config()


def test_writers_keep_what_another_wrote_meanwhile(check):
  cfg = raced(lambda: findings.mute_rule("S07"), {"checks_muted": ["R07"]})
  check("Mute … everywhere keeps a rule muted meanwhile", cfg.get("checks_muted") == ["R07", "S07"], cfg)
  cfg = raced(lambda: mounts.save(SimpleNamespace(destination="b"), "/y", False), {"drive_mounts": {"a": {"path": "/x"}}})
  check("a drive's mount keeps a drive saved meanwhile", sorted(cfg.get("drive_mounts") or {}) == ["a", "b"], cfg)
  cfg = raced(lambda: jobs.set_progress_file("2", "/p2", tab="t"), {"progress_files": {"t|1": "/p1"}})
  check("a progress file chosen keeps one chosen meanwhile", cfg.get("progress_files") == {"t|1": "/p1", "t|2": "/p2"}, cfg)
  cfg = raced(lambda: jobs.set_array_pattern("2", {"dir": "/d", "name": "x"}, tab="t"), {"array_progress_patterns": {"t|1": {"dir": "/c", "name": "y"}}})
  check("an array's pattern keeps one chosen meanwhile", sorted(cfg.get("array_progress_patterns") or {}) == ["t|1", "t|2"], cfg)
  check("the jobs' cache follows the config", jobs._saved_progress_files == {"t|1": "/p1", "t|2": "/p2"}, jobs._saved_progress_files)
