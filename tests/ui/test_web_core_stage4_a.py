"""The app's side of the overview's part in a browser (ui/webcore_storage.py's quota and quota_stop), against the real
app: a page's Quota that closes (or whose page goes) while its command runs stops the command itself, not only the
answer (web/quota.py calls quota_stop then)."""
import asyncio
import os

from slurp.cluster import remote, storage
from slurp.ui.app import Slurp

from test_web_core_tabs import until, web_runs


def alive(pid):
  try:
    os.kill(pid, 0)
  except ProcessLookupError:
    return False
  try: # (a zombie is gone too)
    with open(f"/proc/{pid}/stat") as f:
      return f.read().split(") ", 1)[1][0] != "Z"
  except OSError:
    return False


def test_quota_stop_ends_its_command(check, monkeypatch, tmp_path):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, _server = web_runs(app)
      local = app.clusters[0]
      pidfile = tmp_path / "pid"
      def quota_info():
        remote.run_local(["sh", "-c", f"echo $$ > {pidfile}; exec sleep 30"], timeout=60)
        raise AssertionError("not stopped")
      monkeypatch.setattr(storage, "quota_info", quota_info)
      asked = asyncio.ensure_future(core.quota(local.uid, ("p1", "quota")))
      ok = await until(pilot, lambda: pidfile.exists() and pidfile.read_text().strip())
      pid = int(pidfile.read_text())
      check("a page's Quota: its command runs", ok and alive(pid))
      await core.quota_stop(("p1", "quota")) # (its dialog closed, its page gone)
      answer = await asyncio.wait_for(asked, 10)
      check("quota_stop: the page's ask answers aborted", answer == {"aborted": True}, answer)
      check("…its command is stopped, not left to run", await until(pilot, lambda: not alive(pid)), pid)
  asyncio.run(main())


def test_the_overviews_reload_without_slurm(check, monkeypatch):
  """A browser's Reload of the overview on a tab without Slurm asks nothing, as the terminal's r there; Health's
  Reload still asks (as the terminal's Health)"""
  import threading
  from slurp import clusterinfo, overviewview as OV
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      core, _pushed, _server = web_runs(app)
      local = app.clusters[0]
      local.no_slurm = True
      calls, gate = [], threading.Event()
      def stand_in():
        calls.append(1)
        gate.wait(5)
        return None
      monkeypatch.setattr(clusterinfo, "cluster_info", stand_in)
      check("the overview's Reload without Slurm: none runs", await core.overview_reload(local.uid) is False)
      await pilot.pause(0.3)
      check("…nothing asked of the cluster", calls == [], calls)
      health = await core.health(local.uid, reload=True)
      check("Health's Reload asks, as the terminal's", health["fetching"] and await until(pilot, lambda: calls == [1]), calls)
      gate.set()
      await until(pilot, lambda: not OV.data(local).get("loading"))
  asyncio.run(main())
