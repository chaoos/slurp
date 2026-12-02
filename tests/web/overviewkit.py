"""Helpers of the web tests of M5's stage 4, part A (the overview, Health, Quota): a cluster_info answer as the lab's
fake Slurm gives one (degraded: a down and a drained node, one not responding), the overview's lines as the page shows
them, a tab's row changed as the app publishes it, the errors logged."""
import collections
import logging
from datetime import datetime

from endpointkit import text_of


def info(**kw):
  """cluster_info()'s answer: 20 nodes, one down, one drained, one not responding (degraded), two partitions"""
  i = {"facts": None, "errors": [], "time": datetime(2026, 12, 2, 10, 11, 12), "failed": False, "slurm": "23.11.4", "nodes": 20,
       "states": collections.Counter({"allocated": 8, "mixed": 5, "idle": 5, "down": 1, "drained": 1}),
       "flags": collections.Counter({"not responding": 1}),
       "partitions": [{"name": "normal*", "avail": "up", "alloc": "8", "idle": "5", "other": "2", "total": "15", "limit": "1-00:00:00"},
                      {"name": "debug", "avail": "up", "alloc": "0", "idle": "0", "other": "5", "total": "5", "limit": "30:00"}],
       "reasons": [{"reason": "bad gpu", "state": "drained", "count": "1", "nodes": "n07", "since": "2026-12-01T10:00:00"}],
       "jobs": collections.Counter({"RUNNING": 5, "PENDING": 3}), "job_nodes": collections.Counter({"RUNNING": 10, "PENDING": 4}),
       "pending_reasons": collections.Counter({"Priority": 3}), "reservations": []}
  i.update(kw)
  return i

def failed():
  """cluster_info()'s answer when Slurm did not answer"""
  return {**info(), "failed": True, "errors": ["sinfo: error: Unable to contact slurm controller"]}

def line(ov, key):
  """The text of a line of the overview ("" when it is hidden)"""
  box = ov.lines[key] if key in ov.lines else getattr(ov, key)
  return text_of(box) if box.visible else ""

def shown(e):
  while e is not None:
    if not e.visible:
      return False
    e = e.parent_slot.parent if e.parent_slot is not None else None
  return True

def push_row(core, server, uid, **fields):
  """The tab's row changed (as the app publishes the tabs)"""
  for i, row in enumerate(core.rows):
    if row["id"] == uid:
      core.rows[i] = {**row, **fields}
  server.push(None, "tabs", core.tabs())

def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

def asked(core, uid, kind="overview"):
  return sum(1 for c in core.calls if c[0] == kind and c[1] == uid)

def with_tabs(core):
  """categorykit.with_categories, its connected tab with what the overview's snapshot reads of a connection (the error
  of its last login: transferkit.connected has none) -> (local, daint, jureca)"""
  from categorykit import with_categories
  tabs = with_categories(core)
  tabs[1].connection.error = ""
  return tabs
