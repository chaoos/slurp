"""The script window with a script that is not shown whole (longer than 1 MB: only its beginning is read): it says so, does
not edit it nor write a fixed copy, and mutes a rule in the file itself (Edit and Save, and Mute in this script, wrote
what is shown: the rest of the file was gone)."""
import asyncio
import time
from types import SimpleNamespace

from textual.widgets import Static, TextArea

from slurp.checks import engine as checks
from slurp.ui.app import Slurp
from slurp.ui.screens.job import JobScreen
from slurp.ui.screens.script import ScriptScreen

SCRIPT = "#!/bin/bash\n#SBATCH --mem=64\n#SBATCH --time=01:00:00\nsrun ./sim\n#SBATCH --account=late\n" # (S03 on line 5)
LONG = SCRIPT + "# filler filler filler filler filler filler\n" * 30_000 + "srun ./last\n"
LACKS = "it is longer than 1 MB, only its beginning is shown and checked"


async def until(pilot, cond, t=15):
  end = time.monotonic() + t
  while not cond():
    if time.monotonic() > end:
      return False
    await pilot.pause(0.05)
  return True


def in_its_window(monkeypatch, script, scenario):
  """scenario(pilot, screen, area, status, summary, said) in the script's window: its editor, its lines above and below, what it said"""
  monkeypatch.setattr(checks, "cached_quota", lambda ttl=300: None)
  monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: {})
  async def main():
    app = Slurp()
    async with app.run_test(size=(200, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      said = []
      monkeypatch.setattr(ScriptScreen, "notify", lambda self, message, **kw: said.append(message))
      screen = ScriptScreen(["jobs"], str(script))
      app.push_screen(screen)
      line = lambda selector: str(screen.query_one(selector, Static).render())
      await scenario(pilot, screen, lambda: screen.query_one("#script-text", TextArea), lambda: line("#script-status"), lambda: line("#sc-findings .fv-summary"), said)
  asyncio.run(main())


def test_a_long_script(check, monkeypatch, tmp_path):
  script = tmp_path / "job.sh"
  script.write_text(LONG)
  async def scenario(pilot, screen, area, status, summary, said):
    ids = lambda: [f.rule.id for f in screen.findings]
    ok = await until(pilot, lambda: screen.ctx is not None and "S03" in ids())
    check("its beginning, checked; the status says that it is only that", ok and LONG.startswith(area().text)
          and "srun ./last" not in area().text and status().endswith(f" · {LACKS}"), status())
    await pilot.click("#sc-edit")
    ok = await until(pilot, lambda: said)
    check("Edit: refused, why", ok and not screen.editing and area().read_only
          and said[-1] == f"job.sh cannot be edited here: {LACKS}. Edit outside opens the file itself", said)
    await pilot.click("#sc-fix")
    ok = await until(pilot, lambda: len(said) > 1)
    check("Fixed copy: refused too", ok and said[-1] == f"no copy of job.sh: {LACKS}" and not (tmp_path / "job.fixed.sh").exists(), said)
    await until(pilot, lambda: screen.first_shown)
    await pilot.click("#sc-submit")
    await until(pilot, lambda: type(pilot.app.screen).__name__ == "SubmitScriptScreen")
    says = " | ".join(str(s.render()) for s in pilot.app.screen.query(Static))
    check("Submit: it is submitted whole, the checks have seen only that", f"warnings, but {LACKS}. " in says and "never uses" not in says, says)
    pilot.app.screen.dismiss(None)
    await pilot.pause(0.1)
    screen.mute_in_script("S03")
    muted = LONG.replace("#!/bin/bash\n", "#!/bin/bash\n# slurp: ignore S03\n")
    ok = await until(pilot, lambda: "S03" not in ids())
    check("Mute S03 in this script: into the file, all the rest of it as it was", ok and script.read_text() == muted,
          (script.stat().st_size, len(LONG)))
    script.write_text(SCRIPT)
    await pilot.click("#sc-reload")
    ok = await until(pilot, lambda: area().text == SCRIPT and LACKS not in status())
    screen.action_edit()
    check("shorter now: the status no longer says it, Edit works", ok and screen.editing and not area().read_only, status())
    script.write_text(LONG) # (it grows while it is edited)
    await pilot.click("#sc-reload")
    ok = await until(pilot, lambda: not screen.editing and LACKS in status())
    check("Reload while editing a file that is too long now: not edited any more, why", ok and area().read_only
          and f"job.sh cannot be edited here: {LACKS}. Edit outside opens the file itself" in said[2:], (status(), said))
    script.unlink()
    screen.check()
    ok = await until(pilot, lambda: "reading it failed" in status())
    check("a script that is gone: that it could not be read, not that it has no problems", ok and await until(pilot, lambda: screen.first_shown)
          and status() == f"{script} · reading it failed (No such file or directory)" and summary() == "reading it failed (No such file or directory)", (status(), summary()))
    screen.action_edit()
    check("…and no empty editor for it", not screen.editing)
    probe = checks.run_probe
    monkeypatch.setattr(checks, "run_probe", lambda wanted: (time.sleep(1), probe(wanted))[1]) # (a slow cluster)
    script.write_text(SCRIPT)
    ok = await until(pilot, lambda: area().text == SCRIPT and "checking: its paths" in status())
    check("it is back: shown, by itself, and what is checked, no more that it could not be read", ok and "reading" not in summary(), (status(), summary()))
    ok = await until(pilot, lambda: screen.first_shown)
    check("…then its problems", ok and status().startswith(f"{script} · ✖") and "reading" not in status(), status())
  in_its_window(monkeypatch, script, scenario)


def test_the_fixed_copy_of_a_job(check, tmp_path):
  """Fixed copy… of a job whose script Slurm has not kept: its file, read in part only"""
  text, said, shown = "#!/bin/bash\n#SBATCH --mem=8\nsrun ./sim\n#SBATCH --account=late\n", [], []
  job = SimpleNamespace(rec={"WorkDir": str(tmp_path), "JobName": "sim"}, checks=[SimpleNamespace(rule=SimpleNamespace(id="S03"))])
  window = SimpleNamespace(job=job, check_context=SimpleNamespace(script=checks.Script(text), lacks=LACKS), notify=lambda message, **kw: said.append(message),
                           app=SimpleNamespace(push_screen=lambda screen, done: shown.append(screen)))
  press = lambda: JobScreen.checks_fix_pressed(window, SimpleNamespace(stop=lambda: None))
  press()
  check("refused, why", said == [f"no copy of sim.sh: {LACKS}"] and not shown, (said, shown))
  window.check_context.lacks = ""
  press()
  check("one that was read whole: what it changes", len(said) == 1 and len(shown) == 1, (said, shown))
