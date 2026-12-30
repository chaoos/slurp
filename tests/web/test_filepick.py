"""The file picker in the web UI (NiceGUI's simulated browser; a local tab): the TUI's FilePickScreen (web/filepick.py):
the listing (directories first, to go into), the filter of the files, a file clicked (the cursor): its end and what
describe says of it, Up, a path typed (a file: its directory, the file under the cursor), Reload, Choose and Cancel"""
import asyncio
import gc

import pytest

from nicekit import emit

pytest.importorskip("nicegui")

from slurp.cluster import remote  # noqa: E402
from slurp.state import ClusterState  # noqa: E402


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def no_answer(path):
  raise OSError(f"cannot look at {path} on box: no answer from box within 60 s")


def press(picker, label):
  """A click on the picker's button of that label"""
  from nicegui import ui
  emit(next(b for b in picker.dialog.descendants() if isinstance(b, ui.button) and b.text == label), "click", {})


def test_choosing_a_file(check, core, tmp_path, monkeypatch):
  from nicegui import background_tasks
  from slurp.web.filepick import FilePicker, pick_file
  monkeypatch.setenv("HOME", str(tmp_path))
  work = tmp_path / "work"
  (work / "logs").mkdir(parents=True)
  (work / "slurm-1.out").write_text("starting\n\x1b[1mstep 2/10\x1b[0m\n")
  (work / "run.log").write_text("".join(f"line {i}\n" for i in range(20)))
  (work / "logs" / "task_1.log").write_text("epoch 1\n")
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = ClusterState("Local")
  said = []
  def describe(path, tail):
    said.append(path)
    return [("found: ", "green"), (str(tail.count("\n")), "bold green")]
  async def scenario(user, server):
    from slurp.web.view import TabPanel
    await user.open("/")
    await user.should_see("Jobs")
    panel = next(o for o in gc.get_objects() if isinstance(o, TabPanel) and not o.box.is_deleted)
    answers = []
    async def ask(**kw):
      answers.append(await pick_file(panel, "The progress file of job 1", str(work), describe=describe, **kw))
    background_tasks.create(ask(chosen=str(work / "run.log")), name="pick", context=panel.view.client)
    await user.should_see("The progress file of job 1")
    picker = next(o for o in gc.get_objects() if isinstance(o, FilePicker) and not o.dialog.is_deleted)
    keys = lambda: [r["key"] for r in picker.table.rows]
    ok = await until(lambda: keys() == ["..", "logs", "run.log", "slurm-1.out"])
    check("the directory: .., the directories first, the files", ok, keys())
    check("the file chosen before: under the cursor (its end read, what describe says of it)", picker.selected == "run.log"
          and await until(lambda: said == [str(work / "run.log")]), (picker.selected, said))
    await user.should_see("found: ")
    await user.should_see("line 14\nline 15\nline 16\nline 17\nline 18\nline 19")
    check("its status: how many files, what a click does (the web's words)", picker.status.text.startswith(f"{work}: 2 of 2 files · a click"), picker.status.text)
    emit(picker.table, "rowClick", [{}, {"key": "slurm-1.out"}, 0])
    ok = await until(lambda: len(said) == 2)
    await user.should_see("starting\nstep 2/10")
    check("a file clicked: under the cursor, its end without escapes", ok and picker.selected == "slurm-1.out" and picker.ok.enabled)
    picker.filter.set_value("*.log")
    check("the filter: only the files that match (the directories stay); the cursor's file filtered out: none",
          keys() == ["..", "logs", "run.log"] and picker.selected == "" and not picker.ok.enabled
          and picker.status.text.startswith(f"{work}: 1 of 2 files match *.log"), (keys(), picker.status.text))
    emit(picker.table, "rowClick", [{}, {"key": "logs"}, 0])
    ok = await until(lambda: keys() == ["..", "task_1.log"])
    check("a directory clicked: into it (the filter stays)", ok and picker.path == str(work / "logs") and picker.path_field.value == str(work / "logs"), keys())
    press(picker, "↑ Up")
    ok = await until(lambda: picker.path == str(work))
    check("Up: the directory above", ok, picker.path)
    picker.filter.set_value("")
    picker.path_field.set_value("work/slurm-1.out")
    emit(picker.path_field, "keydown.enter", {})
    ok = await until(lambda: picker.selected == "slurm-1.out")
    check("a file typed (relative: in the home): its directory, the file under the cursor", ok and picker.path == str(work))
    picker.path_field.set_value("/no/such/dir")
    emit(picker.path_field, "keydown.enter", {})
    ok = await until(lambda: picker.status.text == "/no/such/dir: no such directory")
    check("…a path that is not there: said so, it stays", ok and picker.path == str(work), picker.status.text)
    with monkeypatch.context() as m:
      m.setattr(remote, "fs_kind", no_answer)
      emit(picker.path_field, "keydown.enter", {})
      ok = await until(lambda: picker.status.text == "cannot look at /no/such/dir on box: no answer from box within 60 s")
      check("…one of which the cluster says nothing: that", ok and picker.path == str(work), picker.status.text)
    (work / "new.log").write_text("new\n")
    press(picker, "Reload")
    ok = await until(lambda: "new.log" in keys())
    check("Reload: listed again, the cursor stays on its file", ok and picker.selected == "slurm-1.out", (keys(), picker.selected))
    press(picker, "Choose")
    ok = await until(lambda: answers)
    check("Choose: the file under the cursor", ok and answers == [str(work / "slurm-1.out")], answers)
    background_tasks.create(ask(), name="pick", context=panel.view.client)
    await until(lambda: any(isinstance(o, FilePicker) and not o.dialog.is_deleted and o is not picker for o in gc.get_objects()))
    second = next(o for o in gc.get_objects() if isinstance(o, FilePicker) and not o.dialog.is_deleted and o is not picker)
    await until(lambda: len(second.table.rows) > 1)
    check("nothing chosen before: no file under the cursor, Choose off", second.selected == "" and not second.ok.enabled)
    check("(its dialog closes only by its buttons and Esc)", second.dialog.props.get("no-backdrop-dismiss") is True)
    press(second, "Cancel")
    ok = await until(lambda: len(answers) == 2)
    check("Cancel: none", ok and answers[1] is None, answers)

  from test_pages import simulate
  simulate(core, scenario)


def test_not_connected(check, core):
  from slurp.web.filepick import pick_file
  core.rows[1], core.rows[2] = dict(core.rows[1], in_tui=False), dict(core.rows[2], in_tui=True)
  core.clusters[12] = ClusterState("jureca", destination="jureca")
  async def scenario(user, server):
    from slurp.web.view import TabPanel
    await user.open("/")
    await user.should_see("Jobs")
    panel = next(o for o in gc.get_objects() if isinstance(o, TabPanel) and not o.box.is_deleted)
    with panel.box:
      check("a tab not connected: none, said so", await pick_file(panel, "a file", "/") is None)
    await user.should_see("not connected to jureca")
  from test_pages import simulate
  simulate(core, scenario)
