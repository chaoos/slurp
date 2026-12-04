"""Health of a tab without Slurm (the local tab here, no Slurm on PATH): the window shows This machine (hostinfo.py:
the machine's load, memory, users, …) with its health in the title, and the overview's health line is the machine's"""
import asyncio
import os
import shutil

import pytest

from slurp.ui.app import Slurp
from slurp.ui.screens.clusterinfo import ClusterInfoScreen
from slurp.ui.screens.overview import OverviewScreen


@pytest.fixture
def no_slurm(monkeypatch, tmp_path):
  if shutil.which("squeue"):
    pytest.skip("squeue is on PATH")
  # (the machine's programs, but no Slurm: a PATH of links to the ones the script uses)
  bin_dir = tmp_path / "bin"
  bin_dir.mkdir()
  for name in ("sh", "uname", "hostname", "nproc", "getconf", "grep", "sed", "cat", "cut", "head", "sleep", "id", "who", "awk",
               "sort", "wc", "ps", "df", "tail", "date", "sysctl", "vm_stat", "top", "sw_vers"):
    found = shutil.which(name)
    if found:
      os.symlink(found, bin_dir / name)
  monkeypatch.setenv("PATH", str(bin_dir))


def test_health_of_the_machine(check, no_slurm):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      for _ in range(100):
        await pilot.pause(0.05)
        if isinstance(app.screen, OverviewScreen) and app.cluster.loader is None and app.cluster.no_slurm:
          break
      app.push_screen(ClusterInfoScreen(app.cluster))
      for _ in range(100):
        await pilot.pause(0.1)
        if getattr(app.screen, "info", None) is not None and not app.screen.fetching:
          break
      screen = app.screen
      text = str(screen.query_one("#ci-title").render())
      from rich.console import Console
      console = Console(width=130, record=True)
      console.print(screen.shown)
      shown = console.export_text()
      check("no Slurm: This machine, its load, memory and users", screen.info.get("no_slurm") and "This machine" in shown and "Load" in shown
            and "Memory" in shown and "logged in" in shown and "Partitions" not in shown, shown[:800])
      check("…its health in the title", any(w in text for w in ("healthy", "degraded", "unhealthy")), text)
      from slurp import overviewview as OV
      d = OV.data(app.cluster)
      line = "".join(p[0] for p in OV.health(app.cluster, d, d.get("info")))
      check("the overview's health line (the tab's one load, Health's): the machine's", line.startswith(("● healthy", "● degraded", "● unhealthy")), line)
  asyncio.run(main())
