"""The checks of the job list after a load: those of the load before stop, and their end does not take the spinners of
the newer ones"""
import asyncio
import threading
import time

from slurp.cluster import remote
from slurp.cluster.jobs import Job, SACCT_FIELDS
from slurp.ui import app as app_module
from slurp.ui.app import Slurp


async def until(pilot, cond, t=8):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def job(jid):
  return Job(dict.fromkeys(SACCT_FIELDS, "") | {"JobID": jid, "JobIDRaw": jid, "State": "PENDING", "NNodes": "1"}, queued=True)


def test_a_newer_load_stops_the_older_check(check, monkeypatch, tmp_path):
  monkeypatch.setenv("PATH", str(tmp_path)) # (no Slurm here: nothing loads by itself)
  stopped, go = [], threading.Event()
  def check_jobs(jobs):
    try:
      while not go.is_set():
        remote.check_cancelled()
        time.sleep(0.02)
    except remote.Cancelled:
      stopped.append(jobs[0].jid)
      raise
    for j in jobs:
      j.checks = []
  monkeypatch.setattr(app_module, "check_jobs", check_jobs)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      cluster, old, new = app.cluster, [job("1")], [job("2")]
      app.check_jobs_later(cluster, old); await pilot.pause(0.2)
      app.check_jobs_later(cluster, new)
      check("the older one stops", await until(pilot, lambda: stopped == ["1"]), stopped)
      check("the newer one runs: still being checked", bool(cluster.checking))
      go.set()
      check("it ends: no longer", await until(pilot, lambda: not cluster.checking) and new[0].checks == [] and old[0].checks is None)
  asyncio.run(main())


def test_the_checks_end_during_a_load(check, monkeypatch, tmp_path):
  """A load runs and has listed nothing yet: what the checks found is shown (it stayed hidden when that load was aborted)"""
  monkeypatch.setenv("PATH", str(tmp_path))
  go = threading.Event()
  def check_jobs(jobs):
    go.wait(10)
    for j in jobs:
      j.checks = []
  monkeypatch.setattr(app_module, "check_jobs", check_jobs)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      app.show_view(None); await until(pilot, lambda: app.screen is app.main)
      cluster, jobs = app.cluster, [job("1")]
      cluster.jobs = {"1": jobs[0]}
      drawn = []
      app.check_jobs_later(cluster, jobs)
      monkeypatch.setattr(app, "populate", lambda: drawn.append(jobs[0].checks))
      cluster.loader = object()
      go.set()
      check("drawn with the findings", await until(pilot, lambda: drawn == [[]]), drawn)
      cluster.listed = True; drawn.clear()
      app.check_jobs_later(cluster, jobs)
      await until(pilot, lambda: not cluster.checking)
      check("not once the load has listed its own", drawn == [] and cluster.stale_list, drawn)
      cluster.loader, cluster.listed = None, False
  asyncio.run(main())
