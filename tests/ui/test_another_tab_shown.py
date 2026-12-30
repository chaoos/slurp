"""What the views of one tab do while another cluster's tab is shown: they ask, and write to, their own cluster"""
import asyncio
import os
import subprocess
import threading
import time

import pytest
from textual.widgets import Button, Static, TextArea

from slurp import scriptview
from slurp.checks import engine as checks
from slurp.cluster import categories, remote
from slurp.cluster.jobs import Job, SACCT_FIELDS
from slurp.state import ClusterSession
from slurp.ui.app import Slurp
from slurp.ui.screens import job as job_screen
from slurp.ui.screens.cancel import CancelScreen
from slurp.ui.screens.dialogs import ConfirmScreen
from slurp.ui.screens.files import FileScreen
from slurp.ui.screens.script import ScriptScreen
from test_script_long import SCRIPT, until

OF_B = "#!/bin/bash\n#SBATCH --time=02:00:00\nsrun ./of_b\n"


class Elsewhere(remote.RemoteSSH):
  """A cluster: what is in the folder root is /work there; each command takes a while (seconds)"""
  def __init__(self, name, root):
    super().__init__(name)
    self.root, self.seconds, self.state, self.home = str(root), 0, "ready", "/work"

  def request(self, requests, timeout=60, retry=True, partial=False):
    if not self.ready:
      return super().request(requests, timeout, retry, partial) # (which waits for the login)
    time.sleep(self.seconds)
    answers = []
    for argv, _, _, *given in requests:
      result = subprocess.run([str(a).replace("/work/", f"{self.root}/") for a in argv], input="".join(given).encode(), capture_output=True)
      answers.append((result.returncode, result.stdout, result.stderr))
    return answers


@pytest.fixture
def two(monkeypatch, tmp_path):
  """scenario(app, pilot, a, b, said, opened): slurp with the tabs of the clusters a (shown) and b, on both of which there is a
  /work/job.sh; what is said; opened(window): shown in a subtab of a"""
  monkeypatch.setattr(checks, "cached_quota", lambda ttl=300: None)
  monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: {})
  for name, text in (("a", SCRIPT), ("b", OF_B)):
    (tmp_path / name).mkdir()
    (tmp_path / name / "job.sh").write_text(text)
  def run(scenario):
    async def main():
      app = Slurp()
      async with app.run_test(size=(200, 45)) as pilot:
        await until(pilot, lambda: app.main is not None)
        said, connections = [], [Elsewhere(name, tmp_path / name) for name in "ab"]
        for c in connections:
          tab = ClusterSession(c.destination, c.destination)
          tab.connection = c
          app.clusters.append(tab)
        monkeypatch.setattr(ScriptScreen, "notify", lambda self, message, **how: said.append(message))
        app.activate_cluster(1, connect=False)
        await pilot.pause(0.3)
        async def opened(window):
          app.open_window(window)
          await until(pilot, lambda: app.screen is window and window.query(TextArea))
          return window
        try:
          await scenario(app, pilot, *connections, said, opened)
        finally:
          for c in connections: # (nothing waits for a login any more)
            c.state = "closed"
    asyncio.run(main())
  return run


def test_save_and_the_other_tab(check, two, monkeypatch, tmp_path):
  """Ctrl+S, then a click on another cluster's tab before it is done: the text went into the file of that path there, and nobody was asked"""
  monkeypatch.setattr(scriptview, "POLL", 60)
  async def scenario(app, pilot, a, b, said, opened):
    screen = await opened(ScriptScreen(["Jobs"], "/work/job.sh"))
    await until(pilot, lambda: screen.first_shown)
    area = screen.query_one("#script-text", TextArea)
    screen.action_edit()
    area.insert("# mine\n", (1, 0))
    mine, a.seconds = area.text, 0.5
    screen.action_save()
    await pilot.pause(0.2)
    app.select_cluster(2)
    ok = await until(pilot, lambda: "saved job.sh" in said and screen.first_shown)
    check("it is in this one's file, and that of the other is as it was", ok and (tmp_path / "a" / "job.sh").read_text() == mine
          and (tmp_path / "b" / "job.sh").read_text() == OF_B, (said, (tmp_path / "b" / "job.sh").read_text()))
    check("…what is checked after it is this one's", app.cluster.name == "b" and not screen.unsaved() and area.text == mine == screen.text, screen.text)
  two(scenario)


def test_save_and_close(check, two, monkeypatch, tmp_path):
  """Ctrl+S, then the ✕ of the subtab before it is done: one was asked whether to lose what was on its way into the file. And a question
  that comes up once another tab is shown says of which one the file is: both have one of that path"""
  monkeypatch.setattr(scriptview, "POLL", 60)
  monkeypatch.setattr(scriptview, "SAVE_TIME", 60)
  file = tmp_path / "a" / "job.sh"
  async def scenario(app, pilot, a, b, said, opened):
    async def edited():
      a.seconds = 0
      screen = await opened(ScriptScreen(["Jobs"], "/work/job.sh"))
      await until(pilot, lambda: screen.first_shown)
      screen.action_edit()
      screen.query_one("#script-text", TextArea).insert("# mine\n", (1, 0))
      said.clear()
      a.seconds = 0.5
      return screen
    asks = lambda: isinstance(app.screen, ConfirmScreen)
    question = lambda: " ".join(str(s.render()) for s in app.screen.query(Static))
    screen = await edited()
    mine = screen.current_text()
    screen.action_save()
    app.action_close_view()
    await pilot.pause(0.2)
    asked = asks()
    app.select_cluster(2)
    ok = await until(pilot, lambda: not app.clusters[1].view.views or asks())
    check("closed once it is saved, also from another tab: nothing asked", ok and not asked and not asks() and file.read_text() == mine, (said, file.read_text()))
    app.select_cluster(1)
    screen = await edited()
    file.write_text(SCRIPT)
    os.utime(file, (1.8e9, 1.8e9))
    screen.action_save()
    app.select_cluster(2)
    ok = await until(pilot, asks)
    check("the question says of which tab the file is", ok and "/work/job.sh on a was changed by something else since you opened it. " in question(), question())
    app.screen.dismiss(False)
    app.select_cluster(1)
    await pilot.pause(0.2)
    screen.action_save()
    ok = await until(pilot, asks)
    check("…of the tab that is shown it need not", ok and "/work/job.sh was changed by something else since you opened it. " in question(), question())
    app.screen.dismiss(False)
    await pilot.pause(0.1)
    monkeypatch.setattr(scriptview, "SAVE_TIME", 0.3)
    a.seconds = 1.5
    screen.action_save()
    app.action_close_view()
    ok = await until(pilot, asks, 1.2)
    check("a Save that takes long: asked", ok and screen.saving and "Close the subtab and lose them?" in question(), question())
    app.screen.dismiss(True)
    check("…and closed", await until(pilot, lambda: not app.clusters[1].view.views, 5), app.clusters[1].view.views)
    await pilot.pause(2)
  two(scenario)


def test_closed_as_the_answer_comes(check, two, monkeypatch, tmp_path):
  """Save, the ✕ of the subtab, another tab, and Close once one is asked there. The window is there for a moment more: the text of a Save
  whose first answer came then went into the file of that path on the cluster shown. So did one that was to overwrite, once a browser had
  closed its tab"""
  monkeypatch.setattr(scriptview, "POLL", 60)
  monkeypatch.setattr(scriptview, "SAVE_TIME", 0.3)
  file, closed, changed_since, close_view = tmp_path / "a" / "job.sh", threading.Event(), scriptview.changed_since, Slurp.close_view
  monkeypatch.setattr(scriptview, "changed_since", lambda *args: (changed_since(*args), closed.wait(20))[0])
  monkeypatch.setattr(Slurp, "close_view", lambda *args: (close_view(*args), closed.set())[0])
  async def scenario(app, pilot, a, b, said, opened):
    asks = lambda: isinstance(app.screen, ConfirmScreen)
    async def edited():
      app.select_cluster(1)
      screen = await opened(ScriptScreen(["Jobs"], "/work/job.sh"))
      await until(pilot, lambda: screen.first_shown)
      screen.action_edit()
      screen.query_one("#script-text", TextArea).insert("# mine\n", (1, 0))
      return screen
    screen = await edited()
    screen.action_save()
    app.action_close_view()
    app.select_cluster(2)
    ok = await until(pilot, asks)
    app.screen.dismiss(True)
    await until(pilot, lambda: not screen.is_attached)
    await pilot.pause(0.3)
    of_b = lambda: (tmp_path / "b" / "job.sh").read_text()
    check("it is dropped: both files are as they were", ok and closed.is_set() and file.read_text() == SCRIPT and of_b() == OF_B, (file.read_text(), of_b()))
    screen = await edited()
    file.write_text(SCRIPT + "# by something else\n")
    os.utime(file, (1.8e9, 1.8e9))
    screen.action_save()
    app.select_cluster(2)
    ok = await until(pilot, asks)
    app.close_cluster(app.clusters[1])
    app.screen.dismiss(True)
    await pilot.pause(0.5)
    check("its tab is closed meanwhile: neither is written", ok and app.cluster.name == "b" and of_b() == OF_B and "mine" not in file.read_text(), of_b())
  two(scenario)


def test_the_questions_over_another_tab(check, two, monkeypatch, tmp_path):
  """What Done and the ✕ of a subtab ask once the Save they wait for takes long: with another tab, or the transfers, shown by then, they say
  of which tab the script is (one read it as a question about the script shown, and gave up the other's changes)"""
  monkeypatch.setattr(scriptview, "POLL", 60)
  monkeypatch.setattr(scriptview, "SAVE_TIME", 0.3)
  file = tmp_path / "a" / "job.sh"
  async def scenario(app, pilot, a, b, said, opened):
    screen = await opened(ScriptScreen(["Jobs"], "/work/job.sh"))
    await until(pilot, lambda: screen.first_shown)
    screen.action_edit()
    async def asked(leave, *shown):
      """What is asked after Save and leave(), with that tab shown (none: the script's)"""
      screen.query_one("#script-text", TextArea).insert("# mine\n", (1, 0))
      a.seconds = 1.5
      screen.action_save()
      leave()
      for show in shown:
        show()
      await until(pilot, lambda: isinstance(app.screen, ConfirmScreen) and app.screen.query(Button))
      question = " ".join(str(s.render()) for s in app.screen.query(Static))
      a.seconds = 0
      app.screen.dismiss(False)
      await until(pilot, lambda: not screen.saving and screen.first_shown)
      app.select_cluster(1)
      await pilot.pause(0.2)
      return question
    done, close, other = lambda: screen.leave_editing(lambda: None), app.action_close_view, lambda: app.select_cluster(2)
    said_ = [await asked(done), await asked(done, other), await asked(close), await asked(close, other)]
    check("Done, and the ✕", "Leave without saving? Your changes are lost (Ctrl+S saves)." in said_[0] and "job.sh has unsaved changes. Close" in said_[2], said_)
    check("…over another tab", "Leave job.sh on a without saving? Your changes are lost." in said_[1] and "job.sh on a has unsaved changes. Close" in said_[3], said_)
    file.write_text(SCRIPT)
    os.utime(file, (1.8e9, 1.8e9))
    said_ = await asked(app.show_transfers)
    check("changed by something else, over the transfers", "/work/job.sh on a was changed by something else" in said_, said_)
  two(scenario)


def test_closed_while_it_is_checked(check, two, monkeypatch):
  """What came of the check of a script whose subtab was closed did not find its place in a window that was taken apart, and an error was shown"""
  errors, ends = [], threading.Event()
  monkeypatch.setattr(Slurp, "notify", lambda self, message, **how: errors.append(message))
  def steps(path, text, mtime, progress):
    end = time.monotonic() + 20
    while not ends.is_set() and time.monotonic() < end:
      progress("its paths")
    yield from ()
  async def scenario(app, pilot, a, b, said, opened):
    for _ in range(3):
      ends.clear()
      monkeypatch.setattr(scriptview, "check_steps", steps)
      screen = await opened(ScriptScreen(["Jobs"], "/work/job.sh"))
      await pilot.pause(0.1)
      app.action_close_view()
      await until(pilot, lambda: not screen.is_attached)
      ends.set()
      await pilot.pause(0.1)
    said = [e for e in errors if "failed" in e]
    check("no error is shown", not said, said)
  two(scenario)


def test_two_clicks_on_tabs(check, two):
  """Another tab and this one again, before slurp has done what the first click asks for (it was busy, or both came at once over a line that
  hung): the buttons of this one's subtabs were still being removed, and a second one of the same name ended slurp, with all its shells"""
  async def scenario(app, pilot, a, b, said, opened):
    for _ in range(2):
      await opened(ScriptScreen(["Jobs"], "/work/job.sh"))
      app.show_view(None)
      await pilot.pause(0.5)
    buttons = lambda: [b.id for b in app.screen.query("#view-tabs Button") if b.id.rsplit("-", 1)[1].isdigit()]
    before = buttons()
    for _ in range(3):
      app.select_cluster(2)
      app.select_cluster(1)
      await pilot.pause(0.02)
    await pilot.pause(0.5)
    check("the buttons of its subtabs are there again, in their order", len(before) == 4 and buttons() == before, (before, buttons()))
  two(scenario)


def test_a_view_behind_the_other_tab(check, two, monkeypatch, tmp_path):
  """A script, and a file that is followed, left open in their tab: they show what is in their own cluster's file, also what is new in it
  (a script had the text of the other's file, and one that was edited was said to be changed on disk)"""
  monkeypatch.setattr(scriptview, "POLL", 0.2)
  (tmp_path / "a" / "out.log").write_text("a: step 1\n")
  (tmp_path / "b" / "out.log").write_text("b: step 1\nb: step 2\nb: step 3\n")
  async def scenario(app, pilot, a, b, said, opened):
    script = await opened(ScriptScreen(["Jobs"], "/work/job.sh"))
    await until(pilot, lambda: script.first_shown)
    app.switch_mode("_default")
    log = await opened(FileScreen(["Jobs"], "/work/out.log", follow=True))
    await until(pilot, lambda: "step 1" in log.area.text)
    text = script.query_one("#script-text", TextArea)
    app.select_cluster(2)
    await pilot.pause(2.5)
    check("they are as they were", app.cluster.name == "b" and text.text == SCRIPT and log.area.text.strip() == "a: step 1", (text.text, log.area.text))
    (tmp_path / "a" / "job.sh").write_text(SCRIPT + "# new\n")
    with open(tmp_path / "a" / "out.log", "a") as f:
      f.write("a: step 2\n")
    ok = await until(pilot, lambda: "# new" in text.text and "a: step 2" in log.area.text)
    check("…and have what is new", ok and "of_b" not in text.text and "b:" not in log.area.text, (text.text, log.area.text))
    script.action_edit()
    text.insert("# mine\n", (1, 0))
    await pilot.pause(1)
    check("an edited one: nobody changed its file", not [s for s in said if "changed on disk" in s], said)
  two(scenario)


def test_a_job_and_the_other_tab(check, two, monkeypatch):
  """A job is cancelled, with a reason, and another cluster's tab shown before scancel has answered: the reason was kept with the job of
  that number there. And its window has its own notes and category when it is drawn meanwhile, not those of that other job"""
  monkeypatch.setattr(job_screen, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": [], "progress": None})
  monkeypatch.setattr(job_screen, "load_jobs", lambda *a, **how: [])
  kept, answers = [], threading.Event()
  monkeypatch.setattr("slurp.ui.screens.categories.change_categories", lambda app, cluster, op, done, *what: kept.append((cluster.name, *op)))
  monkeypatch.setattr(job_screen, "run_cmd", lambda args, **how: (answers.wait(20), subprocess.CompletedProcess(args, 0, "", ""))[1])
  async def scenario(app, pilot, a, b, said, opened):
    job = Job(rec=dict.fromkeys(SACCT_FIELDS, "") | {"JobID": "77", "JobIDRaw": "77", "JobName": "sim", "User": "me", "State": "RUNNING"}, queued=True)
    for tab, note in zip(app.clusters[1:], ("of a", "of b")):
      tab.categories = categories.Store("default")
      tab.categories.job_note("77", note)
    app.open_view("job 77", lambda: job_screen.JobScreen(job), kind="job", key="job 77")
    await until(pilot, lambda: isinstance(app.screen, job_screen.JobScreen) and app.screen.query("#cancel-job") and app.screen.checks_tab)
    screen = app.screen
    screen.query_one("#cancel-job", Button).press()
    await until(pilot, lambda: isinstance(app.screen, CancelScreen))
    app.screen.dismiss({"reason": {"reason": "other", "text": "wrong input"}})
    await pilot.pause(0.2)
    app.select_cluster(2)
    await pilot.pause(0.2)
    screen.show_notes()
    check("its own notes, while the other tab is shown", app.cluster.name == "b" and screen.notes_shown == "of a", screen.notes_shown)
    answers.set()
    ok = await until(pilot, lambda: kept)
    check("the reason is kept with the job of its own cluster", ok and kept == [("a", "cancel_reason", "77", {"reason": "other", "text": "wrong input"})], kept)
  two(scenario)


def test_a_tab_that_waits_for_its_login(check, two, monkeypatch, tmp_path):
  """A script is open in a tab that logs in again (it asks for a password, say): each look at the file waited for that, in one of the
  threads that all tabs share; after a minute there was none left, and nothing worked in any tab"""
  monkeypatch.setattr(scriptview, "POLL", 0.05)
  here = tmp_path / "here.sh"
  here.write_text(SCRIPT)
  async def scenario(app, pilot, a, b, said, opened):
    screen = await opened(ScriptScreen(["Jobs"], "/work/job.sh"))
    await until(pilot, lambda: screen.first_shown)
    looks = lambda: [w for w in app.workers if w.node is screen and not w.is_finished]
    a.seconds = 1
    await pilot.pause(0.8)
    check("a slow cluster: one look at the file at a time", len(looks()) == 1, len(looks()))
    a.seconds = 0
    while looks():
      await asyncio.sleep(0)
    a.state = "connecting"
    await pilot.pause(3)
    check("no look at the file waits for the login", not looks(), len(looks()))
    app.select_cluster(0)
    await pilot.pause(0.2)
    other = await opened(ScriptScreen(["Jobs"], str(here)))
    check("a script in another tab is read and checked", await until(pilot, lambda: other.first_shown, 10))
    a.state = "ready"
    (tmp_path / "a" / "job.sh").write_text(SCRIPT + "# new\n")
    os.utime(tmp_path / "a" / "job.sh", (1.8e9, 1.8e9))
    check("…and that one is looked at again once it is there", await until(pilot, lambda: "# new" in screen.text, 10), screen.text)
  two(scenario)
