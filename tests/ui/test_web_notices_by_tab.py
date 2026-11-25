"""Notifications by tab: finished since or the scope set in a browser on a tab that is not connected says so to that
browser (the TUI's reload said it in the TUI, titled with the TUI's tab)"""
import asyncio
import shutil

import pytest

from slurp.state import ClusterSession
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
      await pilot.press("q")
  asyncio.run(main())
