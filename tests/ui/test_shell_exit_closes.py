"""A shell in a subtab that ends by itself (exit, Ctrl-D) closes its subtab; one that failed at once, or whose ssh lost
the connection (255), stays, with its last words and Enter to start again (shells.closes_when_ended)"""
import asyncio

from slurp.shells import closes_when_ended
from slurp.ui.app import Slurp


def test_the_rule(check):
  check("exit 0, Ctrl-D after a failed command (its code): the subtab goes", closes_when_ended(0, 0.5) and closes_when_ended(0, 60)
        and closes_when_ended(1, 60) and closes_when_ended(130, 10))
  check("failed at once, or ssh lost the connection: it stays", not closes_when_ended(1, 0.5) and not closes_when_ended(255, 600)
        and not closes_when_ended(-9, 1))


def shells(app):
  return [v for c in app.clusters for v in c.view.views if v.kind == "shell"]

async def until(pilot, cond, seconds=5):
  for _ in range(int(seconds / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return cond()


def test_exit_closes_the_subtab(check, monkeypatch):
  from slurp import shells as S
  monkeypatch.setattr(S, "FAILED_START", 0.3) # (an error after 0.3 s: not a failed start, the test's shells are quick)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await pilot.pause(0.3)
      app.open_shell(["sh"], "sh", via=None)
      ok = await until(pilot, lambda: shells(app) and shells(app)[0].session.proc is not None)
      session = shells(app)[0].session if ok else None
      check("a shell in a subtab", ok)
      if not ok:
        return
      await pilot.pause(0.3)
      session.write(b"exit\r")
      check("exit: the shell ends, its subtab goes", await until(pilot, lambda: not shells(app)) and session.done, [v.title for v in shells(app)])
      app.open_shell(["sh"], "sh", via=None)
      await until(pilot, lambda: shells(app) and shells(app)[0].session.proc is not None)
      session = shells(app)[0].session
      await pilot.pause(0.3)
      session.write(b"false\r")
      await pilot.pause(0.2)
      session.write(b"\x04") # (Ctrl-D: sh ends with the last command's code)
      check("Ctrl-D (after a failed command): its subtab goes too", await until(pilot, lambda: not shells(app)) and session.done and session.code == 1, session.code)
      app.open_shell(["sh", "-c", "echo no such host; exit 255"], "ssh", via=None)
      await until(pilot, lambda: shells(app) and shells(app)[0].session.done)
      await pilot.pause(0.3)
      check("ssh lost the connection (255): it stays, to read why", len(shells(app)) == 1 and shells(app)[0].session.code == 255,
            [(v.title, v.session.done, v.session.code) for v in shells(app)])
  asyncio.run(main())
