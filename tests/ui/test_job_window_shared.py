"""The TUI's job window follows what other views change of the job (a browser's): its notes, category and why it was
cancelled show at once (not with its next reload), and the memory watch's interval, which every view of the job
shares, shows the one set now (and one chosen in it is not put back while its Changed is on the way)"""
import asyncio
import shutil

import pytest

from slurp.cluster import categories
from slurp.cluster.jobs import Job
from slurp.ui.app import Slurp


@pytest.fixture
def home(monkeypatch, tmp_path):
  home = tmp_path / "home"
  home.mkdir()
  monkeypatch.setenv("HOME", str(home))
  monkeypatch.setenv("PATH", "/usr/bin:/bin")
  for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
    monkeypatch.setenv(var, str(tmp_path / var.lower()))
  if shutil.which("squeue"):
    pytest.skip("Slurm is on PATH")
  return home


async def until(pilot, cond, t=10):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def test_the_job_window_follows_other_views(check, home, monkeypatch):
  import slurp.ui.screens.job as job_screen
  from textual.widgets import Select, Static
  monkeypatch.setattr(job_screen, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": [], "progress": None})
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 50)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      rec = {"JobID": "9001", "JobIDRaw": "9001", "JobName": "sim", "User": "me", "Account": "a", "Partition": "p",
             "State": "RUNNING", "NNodes": "1", "NodeList": "n1", "NTasks": "1", "Elapsed": "00:01:00", "Timelimit": "01:00:00",
             "Start": "2026-11-16T10:00:00", "End": "Unknown", "Submit": "2026-11-16T09:59:00", "WorkDir": "/w", "ExitCode": "0:0"}
      from slurp.cluster.jobs import SACCT_FIELDS
      job = Job(rec={**dict.fromkeys(SACCT_FIELDS, ""), **rec}, queued=True)
      cluster = app.cluster
      cluster.jobs = {job.jid: job}
      cluster.categories = categories.Store("default")
      app.open_view(f"job {job.jid}", lambda: job_screen.JobScreen(job), kind="job", key=f"job {job.jid}")
      await until(pilot, lambda: isinstance(app.screen, job_screen.JobScreen))
      screen = app.screen
      await pilot.pause(0.3)
      store = cluster.categories # (as a browser's change ends: the tab's store changed, then the app's jobs_changed)
      store.job_note(job.jid, "seen from a browser")
      store.assign([job.jid], "proj/prod")
      app.jobs_changed(cluster)
      await pilot.pause(0.2)
      from rich.console import Console
      console = Console(width=200)
      with console.capture() as out:
        console.print(screen.query_one("#info", Static).content)
      info = out.get()
      check("the category, at once", "proj/prod" in info, info)
      check("the notes, at once", getattr(screen, "notes_shown", None) == "seen from a browser", getattr(screen, "notes_shown", None))
      every = screen.query_one("#memory-every", Select)
      other = next(v for _, v in job_screen.MEMORY_EVERY if v and v != every.value)
      screen.memory["every"] = other # (as the browser's set_memory_every changes the shared watch)
      ok = await until(pilot, lambda: every.value == other, t=3)
      check("the memory watch's interval: the one set now", ok and screen.memory["every"] == other, (every.value, other))
      chosen = next(v for _, v in job_screen.MEMORY_EVERY if v and v != other)
      every.value = chosen # (chosen here: its Changed comes later; the second's refresh before it does not put it back)
      screen.show_memory_watch()
      await pilot.pause(0.3)
      dues = []
      for _ in range(5):
        dues.append(screen.memory["due"])
        await pilot.pause(0.2)
      check("chosen here, the refresh before its Changed: the choice stays, no query again and again",
            every.value == chosen and screen.memory["every"] == chosen and len(set(dues)) == 1, (every.value, screen.memory["every"], dues))
      # closed: while Textual takes the window apart (still attached, its widgets going), a change of the tab's jobs (a
      # reload) does not draw it (it raised NoMatches, CI's e2e test_array_window)
      app.close_view(next(v for v in cluster.view.views if v.key == f"job {job.jid}"))
      errors = []
      for _ in range(200):
        try:
          app.jobs_changed(cluster)
        except Exception as e:
          errors.append(repr(e))
        if not screen.is_attached:
          break
        await asyncio.sleep(0.001)
      check("closing: a change of the tab's jobs leaves the window alone", not errors and not screen.is_attached, errors[:2])
      await pilot.press("q")
  asyncio.run(main())
