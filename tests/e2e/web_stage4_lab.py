"""What the lab gives the real-browser scenarios of M5's stage 4 (its parts' web_*_scenarios.py), besides what it has
(the fake Slurm with its health (sinfo -R, a reservation, down and drained nodes), the fake lfs and quota of
lab/bin, $SCRATCH = <lab>/scratch on the lab's PATH and environment):

  old_files(specs)        files in the lab's $SCRATCH, each with its age in days (atime and mtime) -> the directory
  slow_find()             a context: the lab's find stands in for one that runs until it is stopped (Abort): it writes
                          its pid to <lab>/find.pids; -> that path. The lab's PATH has <lab>/fakebin first
  h5_file(path)           an HDF5 file (h5py on the machine slurp runs on: the lab is that machine): a group with an
                          attribute, a 300 × 60 dataset (two pages of rows, two of columns), a compound dataset, a
                          scalar, a string named notes.md, an external link -> its path
  pypi(monkeypatch, v)    PyPI answers v to the app (None: offline): Check for updates and the ⬆ (the app runs in this
                          process: update.urllib.request.urlopen stands in)
Run in the logged-in app of a UI session (ui_scenarios.UISession), as the other web_*_scenarios.py."""
import contextlib
import os
import time

import ui_scenarios as uis


def old_files(specs=(("old1.dat", 90), ("old2.dat", 45), ("near.dat", 27), ("new.dat", 2))):
  """Files in the lab's $SCRATCH (emptied first), each aged (atime, mtime) by its days -> the directory"""
  import shutil
  d = os.path.join(uis.LAB, "scratch")
  shutil.rmtree(d, ignore_errors=True)
  os.makedirs(d)
  now = time.time()
  for name, days in specs:
    p = os.path.join(d, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
      f.write("x" * 1000)
    os.utime(p, (now - days * 86400, now - days * 86400))
  return d


@contextlib.contextmanager
def slow_find():
  """The lab's find: one that runs until it is stopped (its pid in <lab>/find.pids) -> that file's path"""
  stand_in = os.path.join(uis.LAB, "fakebin", "find")
  pids = os.path.join(uis.LAB, "find.pids")
  if os.path.exists(pids):
    os.unlink(pids)
  with open(stand_in, "w") as f:
    f.write(f"#!/bin/sh\necho $$ >> {pids}\nexec sleep 600\n")
  os.chmod(stand_in, 0o755)
  try:
    yield pids
  finally:
    os.unlink(stand_in)

def alive(pid):
  """A process runs (not a zombie)"""
  try:
    with open(f"/proc/{pid}/stat") as f:
      return f.read().split()[2] != "Z"
  except OSError:
    return False


def h5_file(path=None):
  """An HDF5 file on the lab -> its path"""
  import h5py
  import numpy as np
  path = path or os.path.join(uis.LAB, "jobs", "data.h5")
  os.makedirs(os.path.dirname(path), exist_ok=True)
  with h5py.File(path, "w") as f:
    f["results/big"] = np.arange(300 * 60, dtype="int64").reshape(300, 60)
    f["results"].attrs["unit"] = "m"
    f["results/table"] = np.array([(i, i * 0.5) for i in range(10)], dtype=[("step", "i4"), ("energy", "f8")])
    f["one"] = 42
    f["notes.md"] = "# Run notes\n\nall **fine**"
    f["other"] = h5py.ExternalLink("other.h5", "/x")
  with h5py.File(os.path.join(os.path.dirname(path), "other.h5"), "w") as f:
    f["x"] = np.arange(5)
  return path


def pypi(monkeypatch, version):
  """PyPI answers version to the app (None: offline)"""
  import io
  import json
  from slurp import update
  monkeypatch.delenv("SLURP_NO_UPDATE_CHECK", raising=False)
  def urlopen(request, timeout=None):
    if version is None:
      raise OSError("offline")
    return io.BytesIO(json.dumps({"info": {"version": version}, "releases": {version: [{}]}}).encode())
  monkeypatch.setattr(update.urllib.request, "urlopen", urlopen)
