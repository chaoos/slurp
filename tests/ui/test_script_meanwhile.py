"""The script window while something is under way: its file is read, checked or saved (on a slow cluster each takes a while), or changed
by something else"""
import asyncio
import os
import threading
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


def test_typed_while_it_is_checked(check, monkeypatch, tmp_path):
  """A check that runs while one types is of a text that is no more: it was said to run for good, or what it had found came over what was
  found since, in lines that were others by then. So is what was found as one typed, once that is taken back: it stayed after Done"""
  monkeypatch.setattr(scriptview, "POLL", 60)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  takes, probe, typed_checks, as_typed = {"paths": 0, "setup": 0}, checks.run_probe, scriptview.typed_checks, []
  monkeypatch.setattr(checks, "run_probe", lambda wanted: (time.sleep(takes["paths"]), probe(wanted))[1])
  monkeypatch.setattr(scriptview, "typed_checks", lambda text, *args: (as_typed.append(text), typed_checks(text, *args))[1])
  async def scenario(pilot, screen, area, status, summary, said):
    monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: time.sleep(takes["setup"]) or {})
    done = lambda: "checking" not in summary() and "follow" not in summary()
    def right(): # (S03's line is that of the text in the editor)
      line = next(f.line for f in screen.findings if f.rule.id == "S03")
      return area().text.split("\n")[line - 1] == "#SBATCH --account=late"
    await until(pilot, lambda: screen.first_shown and done())
    before = summary()
    screen.action_edit()
    await pilot.pause(1.2)
    check("Edit, nothing typed: what was found is there", not as_typed and summary() == before, (as_typed, summary()))
    takes["paths"] = 1.5
    area().insert("# one\n", (1, 0))
    screen.action_save()
    await until(pilot, lambda: "saved job.sh" in said)
    await pilot.pause(0.3)
    takes["paths"] = 0
    area().insert("# two\n# three\n", (1, 0))
    ok = await until(pilot, lambda: "as you type" in summary() and done())
    await pilot.pause(1.2)
    check("typed while the paths are checked", ok and "as you type" in summary() and done() and right(), summary())
    takes["setup"] = 1
    screen.check()
    await until(pilot, lambda: screen.first_shown)
    area().insert("# four\n", (1, 0))
    ok = await until(pilot, lambda: "as you type" in summary() and done())
    await pilot.pause(1.2)
    check("…while its environment is", ok and "as you type" in summary() and done() and right(), summary())
    takes["setup"] = 0
    for _ in range(9):
      if screen.unsaved():
        area().undo()
    screen.action_back()
    ok = await until(pilot, lambda: not screen.editing and summary() == before)
    check("taken back, Done: what is found in the file", ok and right() and shown(pilot) == "ScriptScreen", summary())
    text = script.read_text()
    for name, first in (("runs", lambda: True), ("is done", lambda: screen.first_shown and done())):
      screen.action_edit()
      await pilot.pause(0.1)
      takes["paths"] = 0.5
      area().insert("#SBATCH --array=1-9\n", (1, 0))
      await until(pilot, screen.typed_since)
      screen.check()
      await until(pilot, first)
      while screen.unsaved():
        area().undo()
      screen.action_back() # (in the same moment: that the editor has changed is heard after it)
      ok = await until(pilot, lambda: screen.first_shown and done() and summary() == before)
      await pilot.pause(0.7)
      check(f"…and left at once, while a check of what was typed {name}: the file's text, what is found in it", ok and not screen.editing and area().text == text
            and summary() == before and screen.ctx.opt("array") is None, (area().text, summary()))
    takes["paths"] = 0
    screen.action_edit()
    area().insert("# x\n", (1, 0))
    await until(pilot, lambda: "as you type" in summary() and done())
    area().undo()
    await pilot.click("#sc-edit-outside")
    ok = await until(pilot, lambda: not screen.editing and screen.first_shown and done() and summary() == before)
    check("Edit outside after it: as Done", ok and right(), summary())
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
  probe, first, rest = checks.run_probe, threading.Event(), threading.Event() # (a check's first part, and the rest of it, wait for these)
  first.set()
  monkeypatch.setattr(checks, "run_probe", lambda wanted: (first.wait(20), probe(wanted))[1])
  async def scenario(pilot, screen, area, status, summary, said):
    monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: rest.wait(20) and {})
    async def submit():
      await pilot.click("#sc-submit")
      await until(pilot, lambda: shown(pilot) == "SubmitScriptScreen")
      dialog = pilot.app.screen
      says = [str(s.render()) for s in dialog.query(Static)]
      array = dialog.query_one("#submit-array", Input).value
      dialog.dismiss(None)
      await pilot.pause(0.1)
      return " | ".join(says), array
    first.clear()
    fast = "#!/bin/bash\n#SBATCH --array=1-3\n#SBATCH --mem=8G\nsrun ./sim\n"
    script.write_text(fast)
    await until(pilot, lambda: screen.query("#script-text") and area().text == fast)
    says, array = await submit()
    check("the first ones: they are not done; the script's own array is there", not screen.first_shown and "The checks are not done yet. " in says
          and "The checks found" not in says and array == "1-3" and "every task would do the same (B03)" in says, (says, array))
    first.set()
    await until(pilot, lambda: screen.first_shown)
    says, _ = await submit()
    check("their first part: what they found so far", "The checks found 0 errors and " in says and " so far. " in says, (says, summary()))
    rest.set()
    await until(pilot, lambda: "follow" not in summary() and "checking" not in summary())
    says, _ = await submit()
    check("done: what they found", "The checks found 0 errors and " in says and "so far" not in says, says)
    first.clear()
    screen.action_edit()
    area().insert("# x\n", (1, 0))
    await until(pilot, lambda: screen.typed_on)
    area().undo()
    says, _ = await submit()
    check("typed, and taken back: all of them run again", not screen.unsaved() and "The checks are not done yet. " in says, says)
    first.set()
    await until(pilot, lambda: not screen.typed_on and screen.first_shown and "follow" not in summary() and "checking" not in summary())
    says, _ = await submit()
    check("…by themselves", "The checks found 0 errors and " in says and "so far" not in says, says)
    screen.action_back()
    first.clear()
    script.write_text(SCRIPT)
    await until(pilot, lambda: area().text == SCRIPT)
    says, array = await submit()
    check("those of a script that was changed: not what was found before", "The checks are not done yet. " in says and array == "" and "not an array: one job" in says, (says, array))
    first.set()
  in_its_window(monkeypatch, script, scenario)


def test_done_while_it_is_saved(check, monkeypatch, tmp_path):
  """Save, then Done at once: one was asked whether to lose the changes that were on their way into the file. When nobody can say whether
  something else has changed it, it is not written (it was), and the editor stays"""
  monkeypatch.setattr(scriptview, "POLL", 60)
  monkeypatch.setattr(scriptview, "SAVE_TIME", 2)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(pilot, screen, area, status, summary, said):
    await until(pilot, lambda: screen.first_shown)
    slowly(monkeypatch, "time_before_save", "fs_write", seconds=0.4) # (1.2 s for one Save)
    screen.action_edit()
    area().insert("# one\n", (1, 0))
    mine = area().text
    screen.action_save()
    screen.action_back()
    await pilot.pause(0.2)
    asked = shown(pilot)
    ok = await until(pilot, lambda: not screen.editing or shown(pilot) == "ConfirmScreen")
    check("saved, then left", ok and asked == shown(pilot) == "ScriptScreen" and said == ["saved job.sh"] and script.read_text() == mine == area().text, (asked, said))
    screen.action_edit()
    area().insert("# once more\n", (1, 0))
    screen.action_save()
    screen.action_back()
    ok = await until(pilot, lambda: not screen.editing or shown(pilot) == "ConfirmScreen")
    check("…and again: it has as much time as the first", ok and shown(pilot) == "ScriptScreen" and "# once more" in script.read_text(), script.read_text())
    monkeypatch.setattr(scriptview, "SAVE_TIME", 60)
    screen.action_edit()
    area().insert("# two\n", (1, 0))
    screen.action_save()
    area().insert("# three\n", (1, 0))
    screen.action_back()
    ok = await until(pilot, lambda: shown(pilot) == "ConfirmScreen")
    check("typed on after it: asked about that", ok and "# two" in script.read_text() and "# three" not in script.read_text(), script.read_text())
    pilot.app.screen.dismiss(False)
    await pilot.pause(0.1)
    script.write_text(SCRIPT)
    os.utime(script, (1.8e9, 1.8e9))
    mine = area().text
    question = lambda: " ".join(str(s.render()) for s in pilot.app.screen.query(Static))
    monkeypatch.setattr(scriptview, "SAVE_TIME", 1.5)
    screen.action_save()
    screen.action_back()
    ok = await until(pilot, lambda: shown(pilot) == "ConfirmScreen")
    await pilot.pause(1.7)
    check("the file was changed: asked that, and nothing over it", ok and "Overwrite it with your version?" in question() and len(pilot.app.screen_stack) == 3,
          (question(), pilot.app.screen_stack))
    pilot.app.screen.dismiss(True)
    ok = await until(pilot, lambda: not screen.editing or shown(pilot) == "ConfirmScreen")
    check("…Overwrite: saved, then left", ok and shown(pilot) == "ScriptScreen" and script.read_text() == mine, question())
    monkeypatch.setattr(scriptview, "SAVE_TIME", 60)
    screen.action_edit()
    area().insert("# four\n", (1, 0))
    script.write_text(SCRIPT + "# by something else\n")
    def fails(path):
      raise OSError("no answer from daint within 60 s")
    monkeypatch.setattr(scriptview, "fs_stat", fails)
    screen.action_save()
    screen.action_back()
    ok = await until(pilot, lambda: not screen.saving)
    await pilot.pause(0.3)
    check("its time cannot be asked: not written, still in the editor", ok and script.read_text() == SCRIPT + "# by something else\n" and screen.editing
          and screen.unsaved() and shown(pilot) == "ScriptScreen", (script.read_text(), shown(pilot)))
    answers = threading.Event()
    def hangs(path):
      answers.wait(20)
      raise OSError("the connection to daint lost")
    monkeypatch.setattr(scriptview, "fs_stat", hangs)
    monkeypatch.setattr(scriptview, "SAVE_TIME", 0.5)
    screen.action_save()
    screen.action_back()
    await pilot.pause(0.2)
    at_first = shown(pilot)
    screen.action_back()
    ok = await until(pilot, lambda: shown(pilot) == "ConfirmScreen")
    check("no answer to Save (the connection is gone): asked after some seconds, once", ok and at_first == "ScriptScreen" and screen.saving, (at_first, shown(pilot)))
    pilot.app.screen.dismiss(True)
    ok = await until(pilot, lambda: not screen.editing)
    answers.set()
    await until(pilot, lambda: not screen.saving)
    await pilot.pause(0.7)
    check("…and one can leave", ok and shown(pilot) == "ScriptScreen" and not screen.editing, shown(pilot))
  in_its_window(monkeypatch, script, scenario)


def test_the_time_after_a_save_cannot_be_asked(check, monkeypatch, tmp_path):
  """The connection ends right after the file is written: the next Save wrote over what something else had changed since, without a
  question, and the change that slurp made itself was said to be somebody's"""
  monkeypatch.setattr(scriptview, "POLL", 0.2)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  time_of, lost = scriptview.mtime, []
  monkeypatch.setattr(scriptview, "mtime", lambda path: None if lost else time_of(path))
  async def scenario(pilot, screen, area, status, summary, said):
    await until(pilot, lambda: screen.first_shown)
    screen.action_edit()
    async def save():
      said.clear()
      area().insert("# mine\n", (1, 0))
      screen.action_save()
      await until(pilot, lambda: "saved job.sh" in said or shown(pilot) == "ConfirmScreen")
      return shown(pilot) == "ConfirmScreen"
    lost.append(True)
    asked = await save()
    lost.clear()
    await pilot.pause(0.7)
    check("saved; nobody else has changed it", not asked and screen.mtime is None and said == ["saved job.sh"], said)
    lost.append(True)
    asked = await save()
    lost.clear()
    check("saved once more: no question", not asked and script.read_text() == area().text, script.read_text())
    script.write_text(other := area().text + "srun ./added_elsewhere\n")
    check("changed by something else since: asked", await save() and script.read_text() == other, script.read_text())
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
    slowly(monkeypatch, "time_before_save", "fs_write", seconds=0.4)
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
    for n in range(4):
      said.clear()
      area().insert(f"# {n}c\n", (1, 0))
      screen.action_save()
      end = time.monotonic() + 5
      while not said and time.monotonic() < end:
        await asyncio.sleep(0)
      area().insert(f"# {n}d\n", (1, 0))
      last = area().text
      screen.action_save()
      check("in the moment in which the first is done: both", await until(pilot, lambda: script.read_text() == last and not screen.unsaved(), 5), said)
    script.write_text(SCRIPT)
    ok = await until(pilot, lambda: any("changed on disk" in s for s in said))
    check("a change by something else: said", ok, said)
    area().insert("# x\n", (1, 0))
    screen.action_save()
    check("…and asked", await until(pilot, lambda: shown(pilot) == "ConfirmScreen"))
  in_its_window(monkeypatch, script, scenario)
