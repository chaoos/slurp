"""The job list kept from the last run (slurp/cluster/jobcache.py) comes with its jobs' categories at once: a browser
may draw a tab the terminal has not drawn yet (the categories were assigned only when the terminal drew the list)"""
from datetime import datetime

from slurp.cluster import categories as cat, jobcache
from slurp.cluster.jobs import Job, SACCT_FIELDS
from slurp.state import ClusterSession


def test_kept_jobs_have_their_categories(check, tmp_path, monkeypatch):
  monkeypatch.setenv("HOME", str(tmp_path / "home"))
  for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
    monkeypatch.setenv(var, str(tmp_path / var.lower()))
  def job(jid):
    rec = dict.fromkeys(SACCT_FIELDS, ""); rec.update(JobID=jid, JobIDRaw=jid, JobName=f"n{jid}", State="COMPLETED")
    return Job(rec)
  kept = ClusterSession("Local")
  kept.jobs = {j.jid: j for j in (job("100"), job("101"))}
  kept.updated, kept.since = datetime(2026, 11, 16, 9, 12), datetime(2026, 11, 15, 9, 12)
  kept.categories = cat.Store("default"); kept.categories.assign(["100"], "proj/prod")
  jobcache.save(kept)
  from slurp.ui.app import Slurp
  app = Slurp() # (not run: what a browser finds before the terminal has drawn anything)
  jobs = app.clusters[0].jobs
  check("the kept list, with each job's category", sorted(jobs) == ["100", "101"] and jobs["100"].category == "proj/prod"
        and jobs["101"].category == "", {j: getattr(x, "category", None) for j, x in jobs.items()})
