"""The script window while something is under way: its file is read, checked or saved (on a slow cluster each takes a while), or changed
by something else"""
import os
import time

from textual.widgets import Input, Static

from slurp import scriptview
from slurp.checks import engine as checks
from test_script_long import SCRIPT, in_its_window, until


def shown(pilot):
  """The dialog that is open"""
  return type(pilot.app.screen).__name__


def slowly(monkeypatch, *names, seconds):
  """These of scriptview's take a while: half of it on the way there, half on the way back -> what they were asked"""
  asked = []
  for name in names:
    def slow(*args, real=getattr(scriptview, name)):
      asked.append(args)
      time.sleep(seconds / 2)
      result = real(*args)
      time.sleep(seconds / 2)
      return result
    monkeypatch.setattr(scriptview, name, slow)
  return asked


def test_a_file_whose_time_was_there_before(check, monkeypatch, tmp_path):
  """The script as it is in the file is shown by itself also when its time is one that was seen before (it was not: cp -p, rsync -t,
  moved away and back), or when Edit was pressed while it was read"""
  monkeypatch.setattr(scriptview, "POLL", 0.2)
  script, kept, away = tmp_path / "job.sh", tmp_path / "job.sh.bak", tmp_path / "away.sh"
  script.write_text(SCRIPT)
  one = SCRIPT + "# one\n"
  async def scenario(pilot, screen, area, status, summary, said):
    settled = lambda: screen.first_shown and "checking" not in summary() and "follow" not in summary()
    await until(pilot, settled)
    script.write_text(one)
    ok = await until(pilot, lambda: area().text == one and settled())
    kept.write_text(one)
    os.utime(kept, ns=(script.stat().st_mtime_ns,) * 2)
    screen.action_edit()
    area().insert("# mine\n", (1, 0))
    screen.action_save()
    await until(pilot, lambda: "saved job.sh" in said and settled())
    screen.action_back()
    os.replace(kept, script)
    check("a copy with its time moved over what was saved here", await until(pilot, lambda: area().text == one and settled()) and ok, area().text)
    script.rename(away)
    screen.check()
    ok = await until(pilot, lambda: "reading it failed" in status() and settled())
    away.rename(script)
    check("moved away and back", ok and await until(pilot, lambda: area().text == one and settled()), status())
    reads = slowly(monkeypatch, "read_shown", seconds=1)
    changed = SCRIPT + "# changed\n"
    script.write_text(changed)
    ok = await until(pilot, lambda: reads)
    screen.action_edit()
    ok = ok and area().text == one and await until(pilot, settled)
    check("Edit while it is read: the text there was, its checks (it said for good that they run)", ok and area().text == one, summary())
    screen.action_back()
    check("…Done: the text as it is now", await until(pilot, lambda: area().text == changed), area().text)
    script.write_text(one)
    reads.clear()
    ok = await until(pilot, lambda: reads)
    screen.action_edit()
    screen.check()
    ok = ok and area().text == changed and await until(pilot, settled)
    screen.action_back()
    check("Edit and Check while it is read, then Done", ok and await until(pilot, lambda: area().text == one and settled()), area().text)
  in_its_window(monkeypatch, script, scenario)


def test_a_change_that_takes_long_to_read(check, monkeypatch, tmp_path):
  """…longer than the time between two looks at the file: each look began anew to read it, and it was never shown. Edit and Save right
  after it is shown, its checks still run: no question"""
  monkeypatch.setattr(scriptview, "POLL", 0.2)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(pilot, screen, area, status, summary, said):
    await until(pilot, lambda: screen.first_shown)
    reads, changed, probe = slowly(monkeypatch, "read_shown", seconds=1), SCRIPT + "srun ./added_elsewhere\n", checks.run_probe
    monkeypatch.setattr(checks, "run_probe", lambda wanted: (time.sleep(1.5), probe(wanted))[1])
    script.write_text(changed)
    ok = await until(pilot, lambda: area().text == changed, 5)
    check("shown, read once", ok and len(reads) == 1, (len(reads), area().text))
    ok = not screen.first_shown
    screen.action_edit()
    area().insert("# mine\n", (1, 0))
    screen.action_save()
    await until(pilot, lambda: "saved job.sh" in said or shown(pilot) == "ConfirmScreen")
    check("saved: nobody changed it since", ok and "saved job.sh" in said, (said, shown(pilot)))
  in_its_window(monkeypatch, script, scenario)


def test_explain_before_the_checks(check, monkeypatch, tmp_path):
  """The file was changed by something else and is shown, its checks are not done, Explain: the text went back to the one before,
  with the time of the new one: Edit and Save wrote it over the change, without a question"""
  monkeypatch.setattr(scriptview, "POLL", 0.2)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(pilot, screen, area, status, summary, said):
    await until(pilot, lambda: screen.first_shown)
    probe = checks.run_probe
    monkeypatch.setattr(checks, "run_probe", lambda wanted: (time.sleep(1.5), probe(wanted))[1])
    changed = SCRIPT + "srun ./added_elsewhere\n"
    script.write_text(changed)
    ok = await until(pilot, lambda: area().text == changed)
    screen.action_explain()
    check("explained", ok and "⟵" in area().text and "Explain on" in status() and not screen.first_shown, (status(), area().text))
    screen.action_edit()
    check("Edit: the text as it is in the file", area().text == changed and not screen.unsaved(), area().text)
  in_its_window(monkeypatch, script, scenario)


def test_typed_while_it_is_loaded_again(check, monkeypatch, tmp_path):
  """Reload with nothing changed asks nothing; what is typed, or saved, until the file is read was gone"""
  monkeypatch.setattr(scriptview, "POLL", 60)
  script = tmp_path / "job.sh"
  script.write_bytes(SCRIPT.replace("\n", "\r\n").encode())
  async def scenario(pilot, screen, area, status, summary, said):
    await until(pilot, lambda: screen.first_shown)
    slowly(monkeypatch, "read_shown", seconds=1)
    screen.action_reload()
    screen.action_edit()
    ok = await until(pilot, lambda: any("reloaded" in s for s in said))
    check("only Edit meanwhile, a script with the line ends of Windows: loaded", ok and said == ["reloaded job.sh"], said)
    screen.action_save() # (its line ends are now those of Linux)
    await until(pilot, lambda: "saved job.sh" in said and screen.first_shown)
    said.clear()
    await pilot.click("#sc-reload")
    area().insert("# typed\n", (1, 0))
    mine = area().text
    kept = "job.sh is not reloaded: it was edited meanwhile"
    ok = await until(pilot, lambda: kept in said or "reloaded job.sh" in said)
    check("it is still there, and that is said", ok and kept in said and area().text == mine != SCRIPT and screen.unsaved(), said)
    said.clear()
    screen.action_reload()
    ok = await until(pilot, lambda: shown(pilot) == "ConfirmScreen")
    reads, read = scriptview.read_shown, []
    monkeypatch.setattr(scriptview, "read_shown", lambda *args: (reads(*args), read.append(True), time.sleep(1.5))[0])
    pilot.app.screen.dismiss(True)
    ok = ok and await until(pilot, lambda: read)
    screen.action_save()
    ok = ok and await until(pilot, lambda: kept in said or "reloaded job.sh" in said)
    monkeypatch.setattr(scriptview, "read_shown", reads)
    check("the next one asks; saved once the file was read, all the same: what was saved is there", ok and kept in said and await until(pilot, lambda: "saved job.sh" in said)
          and area().text == mine == script.read_text() and not screen.unsaved(), (said, area().text))
    said.clear()
    script.write_text(mine + "# outside\n")
    screen.action_reload()
    await pilot.pause(0.3)
    screen.action_reload()
    ok = await until(pilot, lambda: said)
    await pilot.pause(1.3)
    check("pressed twice: loaded, and nobody edited it", ok and said == ["reloaded job.sh"] and area().text == mine + "# outside\n", said)
    said.clear()
    screen.action_reload()
    area().insert("# typed\n", (1, 0))
    await pilot.pause(0.3)
    screen.action_reload()
    ok = await until(pilot, lambda: shown(pilot) == "ConfirmScreen", 3)
    if ok:
      pilot.app.screen.dismiss(True)
      ok = await until(pilot, lambda: said)
      await pilot.pause(1.3)
    check("typed after it and pressed again: asked, then loaded", ok and said == ["reloaded job.sh"] and area().text == mine + "# outside\n" and not screen.unsaved(), said)
  in_its_window(monkeypatch, script, scenario)


def test_an_emptied_editor(check, monkeypatch, tmp_path):
  """Everything deleted, then Check: that is a change like any other (it was held for what is in the file: Done did not ask, and showed
  an empty script)"""
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(pilot, screen, area, status, summary, said):
    await until(pilot, lambda: screen.first_shown)
    screen.action_edit()
    area().clear()
    screen.check()
    await until(pilot, lambda: screen.first_shown)
    check("checked: still modified", screen.unsaved() and "editing · modified" in status(), status())
    screen.action_back()
    ok = await until(pilot, lambda: shown(pilot) == "ConfirmScreen")
    check("Done asks", ok)
    if ok:
      pilot.app.screen.dismiss(True)
      check("Discard: the script", await until(pilot, lambda: area().text == SCRIPT and screen.first_shown), area().text)
  in_its_window(monkeypatch, script, scenario)


def test_submit_before_the_checks_are_done(check, monkeypatch, tmp_path):
  """Submit's dialog said that the checks found nothing when they had not looked yet, or what they had found in the text before"""
  monkeypatch.setattr(scriptview, "POLL", 0.2)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT + "#SBATCH --array=1-3\n")
  probe = checks.run_probe
  monkeypatch.setattr(checks, "run_probe", lambda wanted: (time.sleep(1.5), probe(wanted))[1])
  async def scenario(pilot, screen, area, status, summary, said):
    monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: time.sleep(1.5) or {})
    async def submit():
      await pilot.click("#sc-submit")
      await until(pilot, lambda: shown(pilot) == "SubmitScriptScreen")
      dialog = pilot.app.screen
      says = [str(s.render()) for s in dialog.query(Static)]
      array = dialog.query_one("#submit-array", Input).value
      dialog.dismiss(None)
      await pilot.pause(0.1)
      return " | ".join(says), array
    fast = "#!/bin/bash\n#SBATCH --array=1-3\n#SBATCH --mem=8G\nsrun ./sim\n"
    script.write_text(fast)
    await until(pilot, lambda: screen.query("#script-text") and area().text == fast)
    says, array = await submit()
    check("the first ones: they are not done; the script's own array is there", not screen.first_shown and "The checks are not done yet. " in says
          and "The checks found" not in says and array == "1-3" and "every task would do the same (B03)" in says, (says, array))
    await until(pilot, lambda: screen.first_shown)
    says, _ = await submit()
    check("their first part: what they found so far", "The checks found 0 errors and " in says and " so far. " in says, (says, summary()))
    await until(pilot, lambda: "follow" not in summary() and "checking" not in summary())
    says, _ = await submit()
    check("done: what they found", "The checks found 0 errors and " in says and "so far" not in says, says)
    screen.action_edit()
    area().insert("# x\n", (1, 0))
    area().undo()
    await until(pilot, lambda: "as you type" in summary())
    says, _ = await submit()
    check("typed, and taken back: those as you type are not all", not screen.unsaved() and " so far. " in says, says)
    screen.action_back()
    script.write_text(SCRIPT)
    await until(pilot, lambda: area().text == SCRIPT)
    says, array = await submit()
    check("those of a script that was changed: not what was found before", "The checks are not done yet. " in says and array == "" and "not an array: one job" in says, (says, array))
  in_its_window(monkeypatch, script, scenario)


def test_save_over_a_slow_line(check, monkeypatch, tmp_path):
  """Save pressed twice, and the poll while Save runs: the file has its new time before that is known here, which was held for a change
  by something else (said, and asked before the second)"""
  monkeypatch.setattr(scriptview, "POLL", 0.05)
  monkeypatch.setattr(scriptview, "LIVE_DELAY", 30)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(pilot, screen, area, status, summary, said):
    await until(pilot, lambda: screen.first_shown)
    slowly(monkeypatch, "mtime", "fs_write", seconds=0.4)
    screen.action_edit()
    for n, wait in enumerate((0.1, 0.5, 0.9, 1.3)):
      said.clear()
      area().insert(f"# {n}a\n", (1, 0))
      screen.action_save()
      await pilot.pause(wait)
      area().insert(f"# {n}b\n", (1, 0))
      last = area().text
      screen.action_save()
      ok = await until(pilot, lambda: script.read_text() == last and not screen.unsaved() or shown(pilot) == "ConfirmScreen")
      check(f"twice, {wait} s apart: both, nothing asked nor said", ok and shown(pilot) != "ConfirmScreen" and script.read_text() == last
            and not [s for s in said if "changed on disk" in s], (said, shown(pilot)))
      if shown(pilot) == "ConfirmScreen":
        pilot.app.screen.dismiss(True)
        await pilot.pause(2)
    script.write_text(SCRIPT)
    ok = await until(pilot, lambda: any("changed on disk" in s for s in said))
    check("a change by something else: said", ok, said)
    area().insert("# x\n", (1, 0))
    screen.action_save()
    check("…and asked", await until(pilot, lambda: shown(pilot) == "ConfirmScreen"))
  in_its_window(monkeypatch, script, scenario)
