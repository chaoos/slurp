"""New job script with a file typed relative (or with ~) on a local tab: written in the home, where the script's
--chdir and logs/ are, and opened from there (it was written in slurp's working directory, with logs/ beside it, while
the job ran in the home without logs/)"""
import asyncio
import os

from slurp import newscript as NS
from slurp.checks.engine import Facts, Partition
from slurp.ui import app as app_module
from slurp.ui.app import Slurp
from slurp.ui.screens.wizard import NewScriptScreen


async def until(pilot, cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def test_a_relative_file_is_in_the_home(check, tmp_path, monkeypatch):
  home, elsewhere = tmp_path / "home", tmp_path / "elsewhere"
  home.mkdir()
  elsewhere.mkdir()
  monkeypatch.setenv("HOME", str(home))
  monkeypatch.chdir(elsewhere) # (slurp's working directory)
  monkeypatch.setattr(NS, "load_facts", lambda: Facts(partitions={"normal": Partition("normal", default=True, max_minutes=60, cpus=8)}, accounts=["a"]))
  opened = []
  monkeypatch.setattr(app_module, "open_path", lambda app, where, path, *a, **kw: opened.append(path))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 50)) as pilot:
      await until(pilot, lambda: app.main is not None)
      for typed, made in (("run.sh", home / "run.sh"), ("~/sub/x.sh", home / "sub" / "x.sh")):
        os.makedirs(made.parent, exist_ok=True)
        app.action_new_script()
        await until(pilot, lambda: isinstance(app.screen, NewScriptScreen) and app.screen.facts is not None)
        screen = app.screen
        screen.query_one("#ns-path").value = typed
        await pilot.pause(0.1)
        preview = screen.query_one("#ns-preview").text
        check(f"{typed}: the script runs in its directory in the home", f"--chdir={made.parent}" in preview, preview[:400])
        await pilot.click("#ns-create")
        ok = await until(pilot, lambda: not isinstance(app.screen, NewScriptScreen))
        check(f"{typed}: Create writes it there, with logs/ next to it, and opens it from there", ok and made.is_file() and (made.parent / "logs").is_dir()
              and opened[-1:] == [str(made)], (opened, sorted(os.listdir(made.parent))))
      check("nothing in slurp's working directory", os.listdir(elsewhere) == [], os.listdir(elsewhere))
  asyncio.run(main())


def test_closed_before_the_facts_come(check, monkeypatch, caplog):
  """New job script closed before the cluster's facts came: they are dropped (they were put into the closed dialog's
  fields: NoMatches, logged and said as slurp's error)"""
  import logging
  import threading
  gate = threading.Event()
  def slow():
    gate.wait(5)
    return Facts(partitions={"normal": Partition("normal", default=True, max_minutes=60, cpus=8)}, accounts=["a"])
  monkeypatch.setattr(NS, "load_facts", slow)
  caplog.set_level(logging.WARNING)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 50)) as pilot:
      await until(pilot, lambda: app.main is not None)
      said = []
      notify = app.notify
      app.notify = lambda message, *a, **kw: said.append((message, kw.get("severity"))) or notify(message, *a, **kw)
      app.action_new_script()
      await until(pilot, lambda: isinstance(app.screen, NewScriptScreen))
      screen = app.screen
      screen.action_cancel()
      await until(pilot, lambda: not isinstance(app.screen, NewScriptScreen))
      gate.set()
      await pilot.pause(0.5)
      errors = [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR]
      check("the facts dropped: nothing failed, nothing said", errors == [] and not [s for s in said if s[1] == "error"] and screen.facts is None,
            (errors, said))
  asyncio.run(main())
