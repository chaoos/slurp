"""The runtime diagnostics of a job in slurp's terminal when a measuring fails: the line over them says so ("measuring … (about 2 s)"
stood there for good, beside the notification of what went wrong); what was measured before stays, with when that was. On a cluster the
answer itself says that it failed (srun's error): that was "measured on all 0 nodes", over what had been"""
import asyncio

import pytest
from textual.widgets import Button, Static

from slurp.cluster.jobs import Job
from slurp.ui.app import Slurp
from slurp.ui.screens import diagnostics


def fails():
  raise RuntimeError("srun: error: Invalid job id")


@pytest.mark.parametrize("fails", [fails, lambda: {"error": "srun: error: Invalid job id"}], ids=["raised", "answered"])
def test_diagnostics_that_fail(check, monkeypatch, fails):
  asked, told = [], []
  def measure(job, node=None):
    asked.append(node)
    return fails() if len(asked) != 2 else {"nodes": {"nid001": {}}, "memory": {}}
  monkeypatch.setattr(diagnostics, "runtime_diagnostics", measure)
  monkeypatch.setattr(diagnostics, "diagnostics_text", lambda result: f"no diagnostics: {result['error']}" if "error" in result else "12 GiB of 64 GiB")
  monkeypatch.setattr(Slurp, "notify", lambda self, message, **how: told.append(str(message)))
  job = Job(rec={"JobID": "9001", "JobIDRaw": "9001", "JobName": "sim", "State": "RUNNING", "NNodes": "1", "WorkDir": "/w"}, queued=True)
  async def main():
    app = Slurp()
    async with app.run_test(size=(120, 30)) as pilot:
      screen = diagnostics.DiagnosticsScreen(job, "nid001")
      app.push_screen(screen)
      async def measured(n):
        for _ in range(200):
          if len(asked) == n and screen.query("#diag-again") and not screen.query_one("#diag-again", Button).disabled:
            return str(screen.query_one("#diag-status", Static).render())
          await pilot.pause(0.05)
      shown = lambda: str(screen.query_one("#diag-text", Static).render())
      check("the first fails: not measured", await measured(1) == "not measured", str(screen.query_one("#diag-status", Static).render()))
      check("…why", "Invalid job id" in " ".join([*told, shown()]), (told, shown()))
      screen.action_again()
      first = await measured(2)
      check("Again: measured, when", (first or "").startswith("job 9001 on nid001 · measured at "), first)
      screen.action_again()
      told.clear()
      check("…again, in vain: what is shown was measured then", await measured(3) == first and shown() == "12 GiB of 64 GiB", (first, shown()))
      check("…why", "Invalid job id" in " ".join(told), told)
  asyncio.run(main())
