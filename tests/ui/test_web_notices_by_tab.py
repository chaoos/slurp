"""Notifications by tab: finished since or the scope set in a browser on a tab that is not connected says so to that
browser (the TUI's reload said it in the TUI, titled with the TUI's tab); a notice nobody caused goes to the browsers
of its tab in their words (without the TUI's keys); a warning about a tab logged outside its work (the heartbeat's
thread, the TUI's loop) is titled with that tab, not with the one the TUI shows"""
import asyncio
import logging
import shutil

import pytest

from slurp.state import ClusterSession, collector
from slurp.ui.app import Slurp
from slurp.ui.webui import WebCore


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


class Core(WebCore):
  """The app's WebCore, with a tab of the test's own besides the app's (not shown in the TUI)"""
  def __init__(self, app):
    super().__init__(app)
    self.extra = {}

  def cluster(self, uid):
    return self.extra.get(uid) or super().cluster(uid)


def test_notices_by_tab(check, home):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      core = Core(app)
      core.loop = asyncio.get_running_loop()
      lab = ClusterSession("lab", "lab")
      core.extra[lab.uid] = lab
      why = await core.set_since(lab.uid, "1w")
      check("finished since on a tab not connected: set, not loaded, the browser told why", lab.since_value == "1w"
            and lab.loader is None and why == "not connected to lab: the list loads once you are logged in", why)
      why = await core.set_scope(lab.uid, "all")
      check("…the scope too", lab.scope == "all" and lab.loader is None and why and why.startswith("not connected to lab"), why)
      check("…nothing of it in the TUI", not any("lab" in str(n.message) for n in app._notifications),
            [str(n.message) for n in app._notifications])
      published = []
      app.webui.publish = lambda cluster, topic, data=None: published.append((cluster.name, topic, data))
      app.notice(lab, "B09: x (pid 1) … on the login node: run heavy work as a job (i: interactive job)", severity="warning",
                 web="B09: x (pid 1) … on the login node: run heavy work as a job")
      await pilot.pause(0.1)
      check("a notice nobody caused: to the tab's browsers in their words (no keys), the TUI's with its keys",
            published == [("lab", "notice", ("lab", "B09: x (pid 1) … on the login node: run heavy work as a job", "warning"))]
            and any("i: interactive job" in str(n.message) for n in app._notifications), published)
      await pilot.press("q")
  asyncio.run(main())


def test_a_warning_names_its_tab(check):
  log = logging.getLogger("slurp.test")
  log.addHandler(collector) # (the app adds it to slurp's logger: setup_logging)
  collector.drain()
  log.warning("session lab broke: gone", extra={"tab": "lab"})
  log.warning("something of the tab at work")
  got = collector.drain()
  log.removeHandler(collector)
  check("a warning about a tab: titled with that tab; others with the tab of the work (here: Local)",
        got == [("lab", "session lab broke: gone"), ("Local", "something of the tab at work")], got)


def test_a_warning_of_the_web_uis_loop(check):
  """A warning logged on the web UI's loop (not in a worker of a tab): no tab's (not the one the TUI shows)"""
  import threading
  from slurp.cluster import remote
  log = logging.getLogger("slurp.test")
  log.addHandler(collector)
  collector.drain()
  remote.ui_threads.add(threading.get_ident())
  try:
    log.warning("a subscriber of a page failed")
  finally:
    remote.ui_threads.discard(threading.get_ident())
    log.removeHandler(collector)
  got = collector.drain()
  check("titled with no tab (the TUI says it as the web UI's; no tab's browsers get it)",
        got == [(None, "a subscriber of a page failed")], got)


def test_a_drives_events(check, home):
  """What happens to a drive by itself (stuck, lost, mounted again, ended with an error) also goes to the browsers of
  its tab; mounted or unmounted as asked: the TUI only"""
  import types
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      lab = ClusterSession("lab", "lab")
      published = []
      app.webui.publish = lambda cluster, topic, data=None: published.append((cluster.name, topic, data))
      app.drive_task = lambda *a, **kw: None
      drive = types.SimpleNamespace(path="/mnt/lab", cluster=lab, read_only=False, server=None, remount=lambda: None)
      for kind, message in (("lost", ""), ("mounted", "again"), ("ended", "fusermount failed"), ("mounted", ""), ("ended", "")):
        app.drive_event(kind, drive, message)
      check("by itself: to the tab's browsers", [d[1] for _, _, d in published] == [
        "drive at /mnt/lab lost its connection: it is mounted again when the session of the tab is back",
        "drive mounted again at /mnt/lab", "drive at /mnt/lab ended: fusermount failed"], published)
      await pilot.press("q")
  asyncio.run(main())
