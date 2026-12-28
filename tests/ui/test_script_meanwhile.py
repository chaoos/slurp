"""The script window while something is under way: its file is read, checked or saved (on a slow cluster each takes a while), or changed
by something else"""
import os
import time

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
