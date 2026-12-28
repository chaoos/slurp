"""The script window with a script that is not shown whole (longer than 1 MB: only its beginning is read): it says so, does
not edit it nor write a fixed copy, and mutes a rule in the file itself (Edit and Save, and Mute in this script, wrote
what is shown: the rest of the file was gone). And two more ways in which Save wrote what one had not seen: line breaks that
the editor makes of other characters, and over a change of the file that was being read when Edit was pressed"""
import asyncio
import time
from types import SimpleNamespace

from textual.document._document import Document
from textual.widgets import Static, TextArea

from slurp.checks import engine as checks
from slurp import scriptview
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


def test_line_breaks_that_are_none(check, monkeypatch, tmp_path):
  """A form feed, U+2028: the editor makes line breaks of them, and Save wrote those: what followed in a comment was a command"""
  script = tmp_path / "job.sh"
  text = "#!/bin/bash\n#SBATCH --time=01:00:00\n# see the page:\u2028rm -rf ./out\n# two\x0c\nsrun ./a\n"
  script.write_text(text)
  async def scenario(pilot, screen, area, status, summary, said):
    await until(pilot, lambda: screen.first_shown)
    screen.action_edit()
    why = "job.sh cannot be edited here: it has characters that the editor here would make line breaks of (a form feed, U+2028 …). Edit outside opens the file itself"
    check("not edited, why", not screen.editing and area().read_only and said == [why], said)
    breaks = [c for c in map(chr, range(0x3000)) if c not in "\r\n" and Document(f"a{c}b").line_count > 1]
    check("…with each of those the editor breaks a line at, and no other", breaks == [c for c in map(chr, range(0x3000)) if screen.not_editable(f"a{c}b", "")] != [], breaks)
    script.write_text(SCRIPT)
    await pilot.click("#sc-reload")
    await until(pilot, lambda: area().text == SCRIPT)
    screen.action_edit()
    check("without them it is", screen.editing)
    script.write_text(text)
    await pilot.click("#sc-reload")
    ok = await until(pilot, lambda: not screen.editing)
    check("Reload while editing, they are in it now: not edited any more", ok and said.count(why) == 2 and script.read_text() == text, said)
  in_its_window(monkeypatch, script, scenario)


def test_edit_while_a_changed_file_is_read(check, monkeypatch, tmp_path):
  """The file is changed by something else, slurp sees it and reads it (a slow cluster), Edit is pressed: the editor has the old
  text, and Save asks (it held the change for its own and wrote over it)"""
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  real, slow = scriptview.read_shown, []
  monkeypatch.setattr(scriptview, "read_shown", lambda path: (slow.append(1), time.sleep(1.5), real(path))[2] if slow else real(path))
  monkeypatch.setattr(scriptview, "POLL", 0.3)
  async def scenario(pilot, screen, area, status, summary, said):
    await until(pilot, lambda: screen.first_shown)
    slow.append(1)
    changed = SCRIPT + "srun ./added_elsewhere\n"
    script.write_text(changed)
    ok = await until(pilot, lambda: len(slow) > 1)
    screen.action_edit()
    check("the file is being read, Edit: the text as it was", ok and screen.editing and area().text == SCRIPT)
    ok = await until(pilot, lambda: said)
    check("…that it was changed is said", ok and said[0].startswith("the file was changed on disk while you edit it"), said)
    area().insert("# mine\n", (1, 0))
    screen.action_save()
    ok = await until(pilot, lambda: type(pilot.app.screen).__name__ == "ConfirmScreen")
    check("…Save asks before it writes over it", ok and script.read_text() == changed, script.read_text())
  in_its_window(monkeypatch, script, scenario)


def test_right_after_a_reload(check, monkeypatch, tmp_path):
  """The check that follows a Reload reads the file once more, on a slow cluster for seconds. What Reload read counts meanwhile: that it
  is not all of the file (Edit took it for all, and Save cut the file there), and its time (Save asked about a change that was none)"""
  script = tmp_path / "job.sh"
  script.write_text(LONG)
  real, reads = scriptview.read_shown, []
  monkeypatch.setattr(scriptview, "read_shown", lambda path: (reads.append(1), time.sleep(1.5 if len(reads) == 2 else 0), real(path))[2])
  monkeypatch.setattr(scriptview, "POLL", 60) # (it would have the file read once more)
  async def scenario(pilot, screen, area, status, summary, said):
    await until(pilot, lambda: screen.first_shown)
    async def reload():
      reads.clear()
      said.clear()
      await pilot.click("#sc-reload")
      return await until(pilot, lambda: "reloaded job.sh" in said) and not screen.first_shown
    ok = await reload()
    screen.action_edit()
    check("a script that is not shown whole: Edit is refused, as before", ok and not screen.editing
          and said[-1] == f"job.sh cannot be edited here: {LACKS}. Edit outside opens the file itself", said)
    script.write_text(SCRIPT)
    await reload()
    await until(pilot, lambda: area().text == SCRIPT and screen.first_shown)
    ok = await reload()
    screen.action_edit()
    area().insert("# mine\n", (1, 0))
    screen.action_save()
    done = await until(pilot, lambda: "saved job.sh" in said)
    mine = SCRIPT.replace("#!/bin/bash\n", "#!/bin/bash\n# mine\n")
    check("one that nobody changed: Save writes it, without a question", ok and done and script.read_text() == mine, (said, script.read_text()))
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
