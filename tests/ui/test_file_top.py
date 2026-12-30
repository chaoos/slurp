"""A text file opens at its top (a large one: its beginning, G or f its end); one that is followed (a running job's
log) at its end"""
import asyncio
import shutil

import pytest

from slurp import files
from slurp.state import TAIL_BYTES
from slurp.ui.app import Slurp
from slurp.ui.screens.files import FileScreen, open_path


@pytest.fixture
def home(monkeypatch, tmp_path):
  home = tmp_path / "home"; home.mkdir()
  (home / "small.txt").write_text("".join(f"line {i}\n" for i in range(500)))
  (home / "running.out").write_text("".join(f"step {i}\n" for i in range(500)))
  line = "x" * 99 + "\n"
  (home / "large.log").write_text("FIRST LINE\n" + line * (TAIL_BYTES // 100 + 2000) + "LAST LINE\n")
  monkeypatch.setenv("HOME", str(home)); monkeypatch.setenv("PATH", "/usr/bin:/bin")
  for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
    monkeypatch.setenv(var, str(tmp_path / var.lower()))
  if shutil.which("squeue"):
    pytest.skip("squeue is on PATH")
  return home


async def until(pilot, cond, t=10):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def test_a_text_file_opens_at_its_top(check, home, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      loaded = lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None
      open_path(app, ["Local"], str(home / "small.txt"))
      await until(pilot, loaded); await pilot.pause(0.2)
      area = app.screen.area
      check("a file: at its top (cursor and view)", area.cursor_location == (0, 0) and area.scroll_y == 0, (area.cursor_location, area.scroll_y))
      open_path(app, ["Local"], str(home / "large.log"))
      await until(pilot, lambda: loaded() and app.screen.path.endswith("large.log")); await pilot.pause(0.2)
      f = app.screen; area = f.area
      status = str(f.query_one("#fstatus").render())
      check("a large file: its beginning, at the top, the status says so", area.text.startswith("FIRST LINE") and "LAST LINE" not in area.text
            and area.cursor_location == (0, 0) and "showing lines 1–" in status and area.text.endswith("\n"), status)
      await pilot.press("G")
      ok = await until(pilot, lambda: "LAST LINE" in f.area.text)
      check("G: its end, at the bottom", ok and f.area.cursor_location[0] == f.area.document.line_count - 1 and not f.head_only)
      ok = await until(pilot, lambda: f.area.show_line_numbers and f.area.line_number_start > 1)
      (home / "large.log").rename(home / "gone.log")
      f.action_reload()
      ok = await until(pilot, lambda: f.area.text.startswith("cannot read")) and ok
      check("it is gone: what went wrong is its line 1 (it had the number of the part shown before)", ok and f.area.line_number_start == 1, f.area.line_number_start)
      app.show_view(None); await pilot.pause(0.2)
      open_path(app, ["Jobs", "1"], str(home / "running.out"), follow=True) # (a running job's log: followed)
      ok = await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.following and app.screen.file_size is not None)
      await pilot.pause(0.2)
      area = app.screen.area
      check("followed: at its end", ok and area.cursor_location[0] >= area.document.line_count - 2, area.cursor_location)
      f = app.screen
      (home / "running.out").rename(home / "gone.out")
      f.action_reload()
      ok = await until(pilot, lambda: area.text.startswith("cannot read"))
      with open(home / "gone.out", "a") as log:
        log.write("step 500\n")
      (home / "gone.out").rename(home / "running.out")
      ok = ok and f.following and await until(pilot, lambda: area.text.endswith("step 500\n"))
      check("gone, and there again: it is followed on (that it cannot be read stayed there)", ok and "cannot read" not in area.text, area.text[:80])
      asked = []
      def may_not(path, *part):
        asked.append(path)
        raise PermissionError(13, "Permission denied", path)
      with monkeypatch.context() as m:
        m.setattr(files, "fs_read", may_not)
        (home / "running.out").write_text("")
        f.action_reload()
        ok = await until(pilot, lambda: area.text.startswith("cannot read") and asked)
        asked.clear()
        await pilot.pause(2.5)
        check("one that may not be read, with nothing in it: it is not read again each second", ok and not asked, (area.text[:80], asked))
      app.show_view(None); await pilot.pause(0.2)
      (home / "later.out").write_text("".join(f"step {i}\n" for i in range(500)))
      open_path(app, ["Local"], str(home / "later.out"))
      await until(pilot, lambda: loaded() and app.screen.path.endswith("later.out")); await pilot.pause(0.2)
      f = app.screen
      reads = []
      f.jump = lambda where, jump=f.jump, **more: reads.append(where) or jump(where, **more)
      f.action_reload()
      f.action_follow()
      f.action_reload()
      check("one opened at its top and then followed: Reload goes to its end (it went to the top, and still said it was followed)", reads == ["top", "end"], reads)
      app.show_view(None); await pilot.pause(0.2)
      (home / "ended.out").write_text("".join(f"step {i}\n" for i in range(500)))
      open_path(app, ["Jobs", "2"], str(home / "ended.out"), at_end=True) # (an ended job's log: at its end, not followed)
      ok = await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.path.endswith("ended.out") and app.screen.file_size is not None)
      await pilot.pause(0.2)
      area = app.screen.area
      check("at its end, not followed", ok and area.cursor_location[0] >= area.document.line_count - 2 and not app.screen.following,
            (area.cursor_location, app.screen.following))
      await pilot.press("q")
  asyncio.run(main())


def test_a_long_path_leaves_room_for_the_state(check, home):
  """The status of a file: its path (and size) on a line of its own, wrapped when long; the state below, always seen"""
  deep = home / ("a_very_long_directory_name_for_a_project_" * 2) / ("and_a_run_with_many_parameters_" * 2)
  deep.mkdir(parents=True)
  log = deep / "slurm-123456_with_a_long_name_too.out"
  log.write_text("step 1/10\n")
  async def main():
    app = Slurp()
    async with app.run_test(size=(100, 30)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(log), follow=True)
      ok = await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None)
      await pilot.pause(0.3)
      box = app.screen.query_one("#fstatus")
      lines = [line.text for line in app.screen.query_one("#fstatus").render_lines(box.region.reset_offset)] if ok else []
      text = "\n".join(lines)
      check("the path wraps, the state is on a line of its own, with following", ok and box.region.height >= 3
            and lines[-1].strip().startswith("following") and "slurm-123456" in text.replace("\n", ""), lines)
      await pilot.press("q")
  asyncio.run(main())
