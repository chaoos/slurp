"""The array window: why its pending tasks were cancelled is kept with the array also when the window is closed before
scancel answered (the app receives scancel's answer, not the window), on the tab it was cancelled on"""
import asyncio
import json
import os
import shutil
import subprocess
import threading

import pytest

from slurp.ui.app import Slurp
from slurp.ui.screens.array import ArrayScreen
from slurp.ui.screens.cancel import CancelScreen


@pytest.fixture
def home(monkeypatch, tmp_path):
  home = tmp_path / "home"
  home.mkdir()
  monkeypatch.setenv("HOME", str(home))
  monkeypatch.setenv("PATH", "/usr/bin:/bin")
  if shutil.which("squeue") or shutil.which("scontrol"):
    pytest.skip("Slurm is on PATH")
  return home


async def until(pilot, cond, t=10):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def tasks():
  return {i: {"state": "RUNNING" if i <= 3 else "PENDING", "exit": "0:0", "reason": "Priority" if i > 3 else "", "submit": "",
              "start": "", "end": "", "elapsed": "", "nodes": "1", "node": ""} for i in range(1, 6)}


def test_kept_when_the_window_is_gone(check, home, monkeypatch):
  import slurp.ui.screens.cancel as cancel_screen
  calls, answer = [], threading.Event()
  def scancel(args, **kw): # (Slurm answers once the window is gone)
    calls.append(args)
    answer.wait(10)
    return subprocess.CompletedProcess(args, 0, "", "")
  monkeypatch.setattr(cancel_screen, "run_cmd", scancel)
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 50)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      cluster = app.cluster
      app.open_array("9600")
      ok = await until(pilot, lambda: isinstance(app.screen, ArrayScreen) and app.screen.last_refresh and not app.screen.fetching)
      scr = app.screen # (its load found no Slurm here: its tasks as Slurm would have them)
      scr.overview = {"tasks": tasks(), "errors": []}
      scr.show_groups(); scr.show_info(); await pilot.pause(0.2)
      await pilot.click("#arr-cancel-pending")
      ok = ok and await until(pilot, lambda: isinstance(app.screen, CancelScreen))
      dlg = app.screen
      check("Cancel pending tasks asks why, with the command", ok and "2 tasks (4-5)" in dlg.dialog_message
            and dlg.dialog_message.endswith("scancel --state=PENDING 9600"), getattr(dlg, "dialog_message", None))
      next(b for b in dlg.query("RadioButton") if b.name == "allocation").value = True; await pilot.pause(0.2)
      dlg.query_one("#cr-details").value = "array too small"
      dlg.query_one("#cr-ok").press()
      ok = await until(pilot, lambda: calls)
      check("scancel --state=PENDING of the array runs", ok and calls == [["scancel", "--state=PENDING", "9600"]], calls)
      view = next(v for v in cluster.view.views if v.key == "array 9600")
      app.close_view(view)
      ok = await until(pilot, lambda: not scr.is_attached)
      check("the window is closed before scancel answered", ok)
      answer.set()
      ok = await until(pilot, lambda: (cluster.categories.cancel_reason_of("9600") if cluster.categories else None))
      entry = cluster.categories.cancel_reason_of("9600") if ok else {}
      check("why is kept with the array all the same: the reason, the details, which tasks", ok and entry.get("reason") == "allocation"
            and entry.get("text") == "array too small" and entry.get("what") == "the pending tasks", entry)
      path = os.path.join(os.environ["XDG_CONFIG_HOME"], "slurp", "categories.json")
      kept = json.load(open(path))["clusters"]["default"]["cancelled"] if os.path.exists(path) else {}
      check("…in the categories' file (this machine's: a local tab)", kept.get("9600", {}).get("what") == "the pending tasks", kept)
      check("…and the answer is told", any("cancelled the pending tasks of job 9600" in str(n.message) for n in app._notifications),
            [str(n.message) for n in app._notifications])
      await pilot.press("q")
  asyncio.run(main())
