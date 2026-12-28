"""The web UI's script view while something is under way: its file is read, checked or saved (on a slow cluster each takes a while), or
changed by something else"""
import asyncio
import os
import threading
import time

import pytest

pytest.importorskip("nicegui")

from slurp import scriptview as sv  # noqa: E402
from slurp.checks import engine as checks  # noqa: E402
from slurp.web import shells  # noqa: E402
from nicekit import emit  # noqa: E402
from test_page_scriptview import SCRIPT, click, fast, local_tab, see, status, summary, the_panel, until, view_of  # noqa: E402, F401 (fast: a fixture)
from test_pages import simulate  # noqa: E402


def in_its_view(core, script, scenario, first=lambda v: v.first_shown):
  """scenario(user, v, asks) in the script's view, once first(v): what the user does, the view, whether a dialog asks (its title;
  answer: the button of it that is clicked)"""
  local_tab(core)
  async def opened(user, server):
    from nicegui import ui
    await user.open("/")
    await see(user, "Jobs")
    panel = the_panel()
    panel.open_path(str(script))
    await until(lambda: view_of(panel, script) is not None and first(view_of(panel, script)))
    def asks(title, answer=None):
      open_ones = [d for d in user.client.elements.values() if isinstance(d, ui.dialog) and d.value
                   and any(isinstance(e, ui.label) and e.text == title for e in d.descendants())]
      if open_ones and answer:
        emit(next(b for b in open_ones[0].descendants() if isinstance(b, ui.button) and b.text == answer), "click", {})
      return open_ones
    await scenario(user, view_of(panel, script), asks)
  simulate(core, opened)


def settled(v):
  return v.first_shown and "checking" not in summary(v) and "follow" not in summary(v)


def slowly(monkeypatch, *names, seconds):
  """These of scriptview's take a while: half of it on the way there, half on the way back -> what they were asked"""
  asked = []
  for name in names:
    def slow(*args, real=getattr(sv, name)):
      asked.append(args)
      time.sleep(seconds / 2)
      result = real(*args)
      time.sleep(seconds / 2)
      return result
    monkeypatch.setattr(sv, name, slow)
  return asked


def test_a_file_whose_time_was_there_before(check, core, fast, monkeypatch, tmp_path):  # noqa: F811
  """The script as it is in the file is shown by itself also when its time is one that was seen before (it was not: cp -p, rsync -t,
  moved away and back), or when Edit was pressed while it was read"""
  script, kept, away = tmp_path / "job.sh", tmp_path / "job.sh.bak", tmp_path / "away.sh"
  script.write_text(SCRIPT)
  one = SCRIPT + "# one\n"
  async def scenario(user, v, asks):
    script.write_text(one)
    ok = await until(lambda: v.editor.value == one and settled(v))
    kept.write_text(one)
    os.utime(kept, ns=(script.stat().st_mtime_ns,) * 2)
    click(user, "Edit")
    v.editor.value = SCRIPT + "# mine\n"
    click(user, "Save")
    await until(lambda: "saved job.sh" in user.notify.messages and settled(v))
    click(user, "Done")
    os.replace(kept, script)
    check("a copy with its time moved over what was saved here", await until(lambda: v.editor.value == one and settled(v)) and ok, v.editor.value)
    script.rename(away)
    click(user, "Check")
    ok = await until(lambda: "reading it failed" in status(v) and settled(v))
    away.rename(script)
    check("moved away and back", ok and await until(lambda: v.editor.value == one and settled(v)), status(v))
    reads = slowly(monkeypatch, "read_shown", seconds=1)
    changed = SCRIPT + "# changed\n"
    script.write_text(changed)
    ok = await until(lambda: reads)
    click(user, "Edit")
    ok = ok and v.editor.value == one and await until(lambda: settled(v))
    check("Edit while it is read: the text there was, its checks (it said for good that they run)", ok and v.editor.value == one, summary(v))
    click(user, "Done")
    check("…Done: the text as it is now", await until(lambda: v.editor.value == changed), v.editor.value)
    script.write_text(one)
    reads.clear()
    ok = await until(lambda: reads)
    click(user, "Edit")
    click(user, "Check")
    ok = ok and v.editor.value == changed and await until(lambda: settled(v))
    click(user, "Done")
    check("Edit and Check while it is read, then Done", ok and await until(lambda: v.editor.value == one and settled(v)), v.editor.value)
  in_its_view(core, script, scenario, settled)


def test_a_change_that_takes_long_to_read(check, core, fast, monkeypatch, tmp_path):  # noqa: F811
  """…longer than the time between two looks at the file: each look began anew to read it, and it was never shown. Edit and Save right
  after it is shown, its checks still run: no question"""
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(user, v, asks):
    reads, changed, probe = slowly(monkeypatch, "read_shown", seconds=1), SCRIPT + "srun ./added_elsewhere\n", checks.run_probe
    monkeypatch.setattr(checks, "run_probe", lambda wanted: (time.sleep(1.5), probe(wanted))[1])
    script.write_text(changed)
    ok = await until(lambda: v.editor.value == changed, 5)
    check("shown, read once", ok and len(reads) == 1, (len(reads), v.editor.value))
    ok = not v.first_shown
    click(user, "Edit")
    v.editor.value = changed + "# mine\n"
    click(user, "Save")
    await until(lambda: "saved job.sh" in user.notify.messages or asks("The file changed on disk"))
    check("saved: nobody changed it since", ok and "saved job.sh" in user.notify.messages, user.notify.messages)
  in_its_view(core, script, scenario, settled)


def test_explain_before_the_checks(check, core, fast, monkeypatch, tmp_path):  # noqa: F811
  """The file was changed by something else and is shown, its checks are not done, Explain: the text went back to the one before,
  with the time of the new one: Edit and Save wrote it over the change, without a question"""
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(user, v, asks):
    probe = checks.run_probe
    monkeypatch.setattr(checks, "run_probe", lambda wanted: (time.sleep(1.5), probe(wanted))[1])
    changed = SCRIPT + "srun ./added_elsewhere\n"
    script.write_text(changed)
    ok = await until(lambda: v.editor.value == changed)
    click(user, "Explain")
    check("explained", ok and "⟵" in v.editor.value and "Explain on" in status(v) and not v.first_shown, (status(v), v.editor.value))
    click(user, "Edit")
    check("Edit: the text as it is in the file", v.editor.value == changed and not v.unsaved(), v.editor.value)
  in_its_view(core, script, scenario)


def test_typed_while_it_is_loaded_again(check, core, fast, monkeypatch, tmp_path):  # noqa: F811
  """Reload with nothing changed asks nothing; what is typed, or saved, until the file is read was gone"""
  monkeypatch.setattr(sv, "POLL", 60)
  script = tmp_path / "job.sh"
  script.write_bytes(SCRIPT.replace("\n", "\r\n").encode())
  async def scenario(user, v, asks):
    reads, said = slowly(monkeypatch, "read_shown", seconds=1), user.notify.messages
    click(user, "Reload")
    await until(lambda: reads)
    click(user, "Edit")
    ok = await until(lambda: any("reloaded" in s for s in said))
    check("only Edit meanwhile, a script with the line ends of Windows: loaded", ok and said == ["reloaded job.sh"], said)
    click(user, "Save") # (its line ends are now those of Linux)
    await until(lambda: "saved job.sh" in said and settled(v))
    said.clear()
    reads.clear()
    click(user, "Reload")
    await until(lambda: reads)
    v.editor.value = mine = SCRIPT + "# typed\n"
    kept = "job.sh is not reloaded: it was edited meanwhile"
    ok = await until(lambda: kept in said or "reloaded job.sh" in said)
    check("it is still there, and that is said", ok and kept in said and v.editor.value == mine and v.unsaved(), said)
    said.clear()
    click(user, "Reload")
    ok = await until(lambda: asks("Reload from the file?"))
    slow, read = sv.read_shown, []
    monkeypatch.setattr(sv, "read_shown", lambda *args: (slow(*args), read.append(True), time.sleep(1.5))[0])
    asks("Reload from the file?", answer="Reload")
    ok = ok and await until(lambda: read)
    click(user, "Save")
    ok = ok and await until(lambda: kept in said or "reloaded job.sh" in said)
    monkeypatch.setattr(sv, "read_shown", slow)
    check("the next one asks; saved once the file was read, all the same: what was saved is there", ok and kept in said and await until(lambda: "saved job.sh" in said)
          and v.editor.value == mine == script.read_text() and not v.unsaved(), (said, v.editor.value))
    said.clear()
    script.write_text(mine + "# outside\n")
    click(user, "Reload")
    await asyncio.sleep(0.3)
    click(user, "Reload")
    ok = await until(lambda: said)
    await asyncio.sleep(1.3)
    check("clicked twice: loaded, and nobody edited it", ok and said == ["reloaded job.sh"] and v.editor.value == mine + "# outside\n", said)
    said.clear()
    click(user, "Reload")
    await asyncio.sleep(0.2)
    v.editor.value = mine + "# typed\n"
    click(user, "Reload")
    ok = await until(lambda: asks("Reload from the file?"), 3)
    if ok:
      asks("Reload from the file?", answer="Reload")
      ok = await until(lambda: said)
      await asyncio.sleep(1.3)
    check("typed after it and clicked again: asked, then loaded", ok and said == ["reloaded job.sh"] and v.editor.value == mine + "# outside\n" and not v.unsaved(), said)
  in_its_view(core, script, scenario)


def test_typed_while_it_is_checked(check, core, fast, monkeypatch, tmp_path):  # noqa: F811
  """A check that runs while one types is of a text that is no more: it was said to run for good, or what it had found came over what was
  found since, in lines that were others by then. So is what was found as one typed, once that is taken back: it stayed after Done"""
  monkeypatch.setattr(sv, "POLL", 60)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  takes, probe, typed_checks, as_typed = {"paths": 0, "setup": 0}, checks.run_probe, sv.typed_checks, []
  monkeypatch.setattr(checks, "run_probe", lambda wanted: (time.sleep(takes["paths"]), probe(wanted))[1])
  monkeypatch.setattr(sv, "typed_checks", lambda text, *args: (as_typed.append(text), typed_checks(text, *args))[1])
  monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: time.sleep(takes["setup"]) or {})
  async def scenario(user, v, asks):
    done = lambda: "checking" not in summary(v) and "follow" not in summary(v)
    def right(): # (S03's line is that of the text in the editor)
      line = next(f.line for f in v.findings if f.rule.id == "S03")
      return v.editor.value.split("\n")[line - 1] == "#SBATCH --account=late"
    text = lambda *names: SCRIPT.replace("\n", "\n" + "".join(f"# {name}\n" for name in names), 1)
    before = summary(v)
    click(user, "Edit")
    await asyncio.sleep(1)
    check("Edit, nothing typed: what was found is there", not as_typed and summary(v) == before, (as_typed, summary(v)))
    takes["paths"] = 1.5
    v.editor.value = text("one")
    click(user, "Save")
    await until(lambda: "saved job.sh" in user.notify.messages)
    await asyncio.sleep(0.3)
    takes["paths"] = 0
    v.editor.value = text("two", "three", "one")
    ok = await until(lambda: "as you type" in summary(v) and done())
    await asyncio.sleep(1.2)
    check("typed while the paths are checked", ok and "as you type" in summary(v) and done() and right(), summary(v))
    takes["setup"] = 1
    click(user, "Check")
    await until(lambda: v.first_shown)
    v.editor.value = text("four", "two", "three", "one")
    ok = await until(lambda: "as you type" in summary(v) and done())
    await asyncio.sleep(1.2)
    check("…while its environment is", ok and "as you type" in summary(v) and done() and right(), summary(v))
    takes["setup"] = 0
    v.editor.value = text("one")
    click(user, "Done")
    ok = await until(lambda: not v.editing and summary(v) == before)
    check("taken back, Done: what is found in the file", ok and right() and not asks("Unsaved changes"), summary(v))
    async def no_shell(*args):
      pass
    monkeypatch.setattr(shells, "open_in", no_shell)
    click(user, "Edit")
    v.editor.value = text("x", "one")
    await until(lambda: "as you type" in summary(v) and done())
    v.editor.value = text("one")
    click(user, "Edit outside")
    ok = await until(lambda: not v.editing and v.first_shown and summary(v) == before)
    check("Edit outside after it: as Done", ok and right(), summary(v))
  in_its_view(core, script, scenario, settled)


def test_an_emptied_editor(check, core, fast, tmp_path):  # noqa: F811
  """Everything deleted, then Check: that is a change like any other (it was held for what is in the file: Done did not ask, and showed
  an empty script)"""
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(user, v, asks):
    click(user, "Edit")
    v.editor.value = ""
    click(user, "Check")
    await until(lambda: v.first_shown)
    check("checked: still modified", v.unsaved() and "editing · modified" in status(v), status(v))
    click(user, "Done")
    ok = await until(lambda: asks("Unsaved changes"))
    check("Done asks", ok)
    if ok:
      asks("Unsaved changes", answer="Discard")
      check("Discard: the script", await until(lambda: v.editor.value == SCRIPT and v.first_shown), v.editor.value)
  in_its_view(core, script, scenario)


def test_submit_before_the_checks_are_done(check, core, fast, monkeypatch, tmp_path):  # noqa: F811
  """Submit's dialog said that the checks found nothing when they had not looked yet, or what they had found in the text before"""
  script = tmp_path / "job.sh"
  first = "#!/bin/bash\n#SBATCH --array=1-3\n#SBATCH --mem=8G\nsrun ./sim\n"
  script.write_text(first)
  probe = checks.run_probe
  monkeypatch.setattr(checks, "run_probe", lambda wanted: (time.sleep(1.5), probe(wanted))[1])
  monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: time.sleep(1.5) or {})
  async def scenario(user, v, asks):
    from nicegui import ui
    async def submit():
      click(user, "Submit…")
      await until(lambda: asks("Submit job.sh"))
      parts = list(asks("Submit job.sh")[0].descendants())
      says = " | ".join(e.text for e in parts if isinstance(e, ui.label))
      array = next(e.value for e in parts if isinstance(e, ui.input))
      asks("Submit job.sh", answer="Cancel")
      await until(lambda: not asks("Submit job.sh"))
      return says, array
    says, array = await submit()
    check("the first ones: they are not done; the script's own array is there", not v.first_shown and "The checks are not done yet. " in says
          and "The checks found" not in says and array == "1-3" and "every task would do the same (B03)" in says, (says, array))
    await until(lambda: v.first_shown)
    says, _ = await submit()
    check("their first part: what they found so far", "The checks found 0 errors and " in says and " so far. " in says, (says, summary(v)))
    await until(lambda: settled(v))
    says, _ = await submit()
    check("done: what they found", "The checks found 0 errors and " in says and "so far" not in says, says)
    text = v.editor.value
    click(user, "Edit")
    v.editor.value = text + "# x\n"
    v.editor.value = text
    says, _ = await submit()
    check("typed, and taken back: all of them run again", not v.unsaved() and "The checks are not done yet. " in says, says)
    await until(lambda: not v.typed_on and settled(v))
    says, _ = await submit()
    check("…by themselves", "The checks found 0 errors and " in says and "so far" not in says, says)
    click(user, "Done")
    script.write_text(SCRIPT)
    await until(lambda: v.editor.value == SCRIPT)
    says, array = await submit()
    check("those of a script that was changed: not what was found before", "The checks are not done yet. " in says and not array and "not an array: one job" in says, (says, array))
  in_its_view(core, script, scenario, first=lambda v: v.editor.value == first)


def test_done_while_it_is_saved(check, core, fast, monkeypatch, tmp_path):  # noqa: F811
  """Save, then Done at once: one was asked whether to lose the changes that were on their way into the file. When nobody can say whether
  something else has changed it, it is not written (it was), and the editor stays"""
  monkeypatch.setattr(sv, "POLL", 60)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(user, v, asks):
    said = user.notify.messages
    slowly(monkeypatch, "time_before_save", "fs_write", seconds=0.4)
    click(user, "Edit")
    v.editor.value = mine = SCRIPT + "# one\n"
    click(user, "Save")
    click(user, "Done")
    await asyncio.sleep(0.2)
    asked = asks("Unsaved changes")
    ok = await until(lambda: not v.editing or asks("Unsaved changes"))
    check("saved, then left", ok and not asked and not asks("Unsaved changes") and said == ["saved job.sh"] and script.read_text() == mine == v.editor.value, said)
    click(user, "Edit")
    v.editor.value = mine + "# two\n"
    click(user, "Save")
    await asyncio.sleep(0.1)
    v.editor.value = mine + "# two\n# three\n"
    click(user, "Done")
    ok = await until(lambda: asks("Unsaved changes"))
    check("typed on after it: asked about that", ok and script.read_text() == mine + "# two\n", script.read_text())
    asks("Unsaved changes", answer="No")
    await until(lambda: not asks("Unsaved changes"))
    script.write_text(SCRIPT)
    os.utime(script, (1.8e9, 1.8e9))
    monkeypatch.setattr(sv, "SAVE_TIME", 1.5)
    click(user, "Save")
    click(user, "Done")
    ok = await until(lambda: asks("The file changed on disk"))
    await asyncio.sleep(1.7)
    check("the file was changed: asked that, and nothing beside it", ok and asks("The file changed on disk") and not asks("Unsaved changes"))
    asks("The file changed on disk", answer="Overwrite")
    ok = await until(lambda: not v.editing or asks("Unsaved changes"))
    check("…Overwrite: saved, then left", ok and not asks("Unsaved changes") and script.read_text() == mine + "# two\n# three\n", script.read_text())
    script.write_text(SCRIPT)
    os.utime(script, (1.9e9, 1.9e9))
    await asyncio.sleep(0.2)
    click(user, "Edit")
    v.editor.value = mine + "# four\n"
    click(user, "Save")
    click(user, "Done")
    await until(lambda: asks("The file changed on disk"))
    asks("The file changed on disk", answer="No")
    await asyncio.sleep(0.5)
    check("…No: one stays, nothing more is asked", v.editing and v.unsaved() and not asks("Unsaved changes") and script.read_text() == SCRIPT, script.read_text())
    monkeypatch.setattr(sv, "SAVE_TIME", 60)
    script.write_text(SCRIPT + "# by something else\n")
    def fails(path):
      raise OSError("no answer from daint within 60 s")
    monkeypatch.setattr(sv, "fs_stat", fails)
    said.clear()
    click(user, "Save")
    ok = await until(lambda: said and not v.saving)
    check("its time cannot be asked: said, not written, still in the editor", ok and "no answer from daint" in said[0] and script.read_text() == SCRIPT + "# by something else\n"
          and v.editing and v.unsaved(), (said, script.read_text()))
    answers = threading.Event()
    def hangs(path):
      answers.wait(20)
      raise OSError("the connection to daint lost")
    monkeypatch.setattr(sv, "fs_stat", hangs)
    monkeypatch.setattr(sv, "SAVE_TIME", 0.5)
    click(user, "Save")
    click(user, "Done")
    await asyncio.sleep(0.2)
    at_first = asks("Unsaved changes")
    click(user, "Done")
    ok = await until(lambda: asks("Unsaved changes"))
    check("no answer to Save (the connection is gone): asked after some seconds", ok and not at_first and v.saving, (at_first, ok))
    asks("Unsaved changes", answer="Discard")
    ok = await until(lambda: not v.editing)
    await asyncio.sleep(0.3)
    check("…once, and one can leave", ok and not asks("Unsaved changes"), v.editing)
    answers.set()
    await until(lambda: not v.saving)
    monkeypatch.setattr(sv, "fs_stat", os.stat)
    monkeypatch.setattr(sv, "SAVE_TIME", 60)
    name = next(n for n, (_, _, view) in v.panel.views.items() if view is v)
    click(user, "Check")
    await until(lambda: v.first_shown)
    click(user, "Edit")
    v.editor.value = mine + "# five\n"
    click(user, "Save")
    v.panel.close_view(name)
    v.panel.close_view(name)
    ok = await until(lambda: name not in v.panel.views or asks("Unsaved changes"))
    check("Save, then the ✕ of the subtab: closed once it is saved", ok and not asks("Unsaved changes") and script.read_text() == mine + "# five\n", script.read_text())
    v.panel.open_path(str(script))
    await until(lambda: view_of(v.panel, script) is not None and view_of(v.panel, script).first_shown)
    again = view_of(v.panel, script)
    click(user, "Edit")
    again.editor.value = mine + "# six\n"
    click(user, "Save")
    await asyncio.sleep(0.1)
    again.editor.value = mine + "# six\n# seven\n"
    v.panel.close_view(name)
    v.panel.close_view(name)
    ok = await until(lambda: asks("Unsaved changes"))
    await asyncio.sleep(0.3)
    check("typed on after it: asked about that, once", ok and len(asks("Unsaved changes")) == 1 and script.read_text() == mine + "# six\n", (len(asks("Unsaved changes")), script.read_text()))
    asks("Unsaved changes", answer="No")
    script.write_text(SCRIPT)
    os.utime(script, (1.85e9, 1.85e9))
    ends = threading.Event()
    monkeypatch.setattr(sv, "fs_write", lambda *args: ends.wait(20))
    monkeypatch.setattr(sv, "SAVE_TIME", 0.5)
    click(user, "Save")
    click(user, "Done")
    await until(lambda: asks("The file changed on disk"))
    asks("The file changed on disk", answer="Overwrite")
    ok = await until(lambda: asks("Unsaved changes"), 5)
    check("Overwrite, and no answer to that: Done asks after some seconds", ok and again.saving)
    ends.set()
    await until(lambda: not again.saving)
  in_its_view(core, script, scenario)


def test_a_question_over_another_tab(check, core, fast, monkeypatch, tmp_path):  # noqa: F811
  """What is asked once a Save has taken a while says of which tab the script is, when the page shows another one by then: that may have a
  file of the same name"""
  from nicegui import ui
  monkeypatch.setattr(sv, "POLL", 60)
  monkeypatch.setattr(sv, "SAVE_TIME", 0.4)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(user, v, asks):
    view, uid = v.panel.view, v.uid
    name = next(n for n, (_, _, shown) in v.panel.views.items() if shown is v)
    slowly(monkeypatch, "time_before_save", seconds=1)
    click(user, "Edit")
    v.editor.value = SCRIPT + "# one\n"
    async def asked(title, leave, show):
      """What is asked after Save and leave(), once the page shows that; answered No"""
      click(user, "Save")
      with v.box.client:
        leave()
        show()
      await until(lambda: asks(title))
      said = [e.text for d in asks(title) for e in d.descendants() if isinstance(e, ui.label)]
      asks(title, answer="No")
      await until(lambda: not v.saving and not asks(title))
      with v.box.client:
        view.show_cluster(uid)
      v.editor.value += "# more\n"
      return said[-1]
    done, close, stays = lambda: click(user, "Done"), lambda: v.panel.close_view(name), lambda: view.show_cluster(uid)
    said = [await asked("Unsaved changes", leave, show) for leave in (done, close) for show in (stays, view.show_transfers)]
    check("Done, and the ✕", said[0] == "Leave without saving? Your changes are lost (Save writes them)."
          and said[2] == "job.sh has unsaved changes. Close the subtab and lose them?", said)
    check("…over the transfers", said[1] == "Leave job.sh on Local without saving? Your changes are lost."
          and said[3] == "job.sh on Local has unsaved changes. Close the subtab and lose them?", said)
    said = []
    for time_, show in ((1.8e9, stays), (1.9e9, view.show_transfers)):
      script.write_text(SCRIPT)
      os.utime(script, (time_, time_))
      said.append(await asked("The file changed on disk", lambda: None, show))
    check("changed by something else", said == [f"{script}{where} was changed by something else since you opened it. Overwrite it with your version?"
                                               for where in ("", " on Local")], said)
  in_its_view(core, script, scenario)


def test_the_time_after_a_save_cannot_be_asked(check, core, fast, monkeypatch, tmp_path):  # noqa: F811
  """The connection ends right after the file is written: the next Save wrote over what something else had changed since, without a
  question, and the change that slurp made itself was said to be somebody's"""
  monkeypatch.setattr(sv, "POLL", 0.2)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  time_of, lost = sv.mtime, []
  monkeypatch.setattr(sv, "mtime", lambda path: None if lost else time_of(path))
  async def scenario(user, v, asks):
    said = user.notify.messages
    click(user, "Edit")
    async def save():
      said.clear()
      v.editor.value += "# mine\n"
      click(user, "Save")
      await until(lambda: "saved job.sh" in said or asks("The file changed on disk"))
      return bool(asks("The file changed on disk"))
    lost.append(True)
    asked = await save()
    lost.clear()
    await asyncio.sleep(0.7)
    check("saved; nobody else has changed it", not asked and v.mtime is None and said == ["saved job.sh"], said)
    lost.append(True)
    asked = await save()
    lost.clear()
    check("saved once more: no question", not asked and script.read_text() == v.editor.value, script.read_text())
    script.write_text(other := v.editor.value + "srun ./added_elsewhere\n")
    check("changed by something else since: asked", await save() and script.read_text() == other, script.read_text())
  in_its_view(core, script, scenario)


def test_save_over_a_slow_line(check, core, fast, monkeypatch, tmp_path):  # noqa: F811
  """Save clicked twice, and the poll while Save runs: the file has its new time before that is known here, which was held for a change
  by something else (said, and asked before the second). The button is busy until the file is written"""
  monkeypatch.setattr(sv, "POLL", 0.05)
  monkeypatch.setattr(sv, "LIVE_DELAY", 30)
  script = tmp_path / "job.sh"
  script.write_text(SCRIPT)
  async def scenario(user, v, asks):
    said = user.notify.messages
    slowly(monkeypatch, "time_before_save", "fs_write", seconds=0.4)
    click(user, "Edit")
    for n, wait in enumerate((0.1, 0.5, 0.9, 1.3)):
      said.clear()
      v.editor.value = mine = f"# {n}\n" + SCRIPT
      click(user, "Save")
      await asyncio.sleep(wait)
      click(user, "Save")
      ok = await until(lambda: script.read_text() == mine and not v.unsaved() or asks("The file changed on disk"))
      await asyncio.sleep(1.5)
      check(f"twice, {wait} s apart: written, nothing asked nor said", ok and not asks("The file changed on disk") and script.read_text() == mine
            and not v.unsaved() and not [s for s in said if "changed on disk" in s], said)
      if asks("The file changed on disk"):
        asks("The file changed on disk", answer="Overwrite")
        await asyncio.sleep(2)
    script.write_text(SCRIPT)
    check("a change by something else: said", await until(lambda: any("changed on disk" in s for s in said)), said)
    v.editor.value = "# x\n" + SCRIPT
    click(user, "Save")
    check("…and asked", await until(lambda: asks("The file changed on disk")))
  in_its_view(core, script, scenario)
