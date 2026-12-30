"""A large log, like less: a window of it is shown (never the whole file), read on while scrolling past its ends;
g / G its start and end, : a line or a percentage, / searches the whole file; the line numbers are the file's"""
import asyncio
import shutil
import subprocess
import threading
from itertools import zip_longest

import pytest

import slurp.files
from slurp.jobnodes import clean
from slurp.ui.app import Slurp
from slurp.ui.screens import files
from slurp.ui.screens.files import FileScreen, open_path, open_resolved

N = 60000 # lines of the log: "line 000001 ……" (100 bytes each), about 6 MB


@pytest.fixture
def home(monkeypatch, tmp_path):
  home = tmp_path / "home"; home.mkdir()
  with open(home / "big.log", "w") as f:
    for i in range(1, N + 1):
      f.write(f"line {i:06d} " + ("needle " if i == 45678 else "x" * 7) + "." * 81 + "\n")
  monkeypatch.setenv("HOME", str(home)); monkeypatch.setenv("PATH", "/usr/bin:/bin")
  for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
    monkeypatch.setenv(var, str(tmp_path / var.lower()))
  if shutil.which("squeue"):
    pytest.skip("squeue is on PATH")
  return home


def small(monkeypatch):
  """Parts of 20 kB, a window of 80 kB (the real ones: 1 MiB, 4 MiB)"""
  for module in (files, slurp.files):
    monkeypatch.setattr(module, "CHUNK", 20000)
    monkeypatch.setattr(module, "WINDOW", 80000)


async def until(pilot, cond, t=10):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def number_at_cursor(f):
  """(the line number the gutter shows at the cursor, the number written in that line)"""
  a = f.area
  row = a.cursor_location[0]
  if row and not a.document.get_line(row): # (the empty line after the last newline: the one before it)
    row -= 1
  text = a.document.get_line(row)
  return (a.line_number_start + row if a.show_line_numbers else None), (int(text[5:11]) if text.startswith("line ") else None)


def test_a_large_file_like_less(check, home):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Local"], str(home / "big.log"))
      ok = await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      await pilot.pause(0.3)
      check("opens at its start: one part only", ok and f.start_pos == 0 and f.file_pos <= files.CHUNK and a.text.startswith("line 000001"), f.chunks)
      rows = a.document.line_count
      # scrolling down past the end of what is shown reads on (the scroll first: Textual makes it at the next refresh,
      # which a quick read would beat, the view then going to the end of the next part too and reading on again)
      a.scroll_end(animate=False); await pilot.pause(); a.move_cursor((rows - 1, 0))
      ok = await until(pilot, lambda: a.document.line_count > rows and not f.reading)
      check("past the end shown: the next part is read", ok and len(f.chunks) == 2, f.chunks)
      check("the line numbers stay the file's", number_at_cursor(f)[0] == number_at_cursor(f)[1], number_at_cursor(f))
      for _ in range(6): # (on and on: the window stays bounded, the first parts go; each move waits for its part, read
        # in the background: a move while a part is read, or before the read began, reads nothing more)
        pos = f.file_pos
        for _ in range(20 if pos < f.file_size else 0):
          a.move_cursor((a.document.line_count - 1, 0)); a.scroll_end(animate=False)
          if await until(pilot, lambda: f.file_pos > pos and not f.reading, 0.5):
            break
      check("a bounded window: the parts before went", f.file_pos - f.start_pos <= files.WINDOW and f.start_pos > 0, (f.start_pos, f.file_pos))
      check("and the numbers still fit", number_at_cursor(f)[0] == number_at_cursor(f)[1] and f.first_line > 1, (number_at_cursor(f), f.first_line))
      # G: the end, the numbers counted (wc -l of what comes before)
      await pilot.press("G")
      ok = await until(pilot, lambda: a.text.rstrip().endswith("." * 81) and f.file_pos == f.file_size and f.first_line is not None and not f.reading)
      await pilot.pause(0.2)
      last = a.document.get_line(a.document.line_count - 2)
      check("G: the file's end", ok and last.startswith(f"line {N:06d}"), last[:20])
      a.move_cursor((a.document.line_count - 2, 0))
      check("its line numbers counted", number_at_cursor(f) == (N, N), number_at_cursor(f))
      # up past the top shown: the part before
      before = f.start_pos
      a.move_cursor((0, 0)); a.scroll_home(animate=False)
      ok = await until(pilot, lambda: f.start_pos < before and not f.reading)
      await pilot.pause(0.2)
      check("past the top shown: the part before is read, the view stays on the same line", ok and number_at_cursor(f)[0] == number_at_cursor(f)[1], number_at_cursor(f))
      # g: the start
      await pilot.press("g")
      ok = await until(pilot, lambda: f.start_pos == 0 and not f.reading); await pilot.pause(0.2)
      check("g: the file's start", ok and a.cursor_location == (0, 0) and f.first_line == 1)
      # : a line, a percentage
      await pilot.press("colon"); await pilot.pause(0.1)
      f.query_one("#goto").value = "30000"; await pilot.press("enter")
      ok = await until(pilot, lambda: number_at_cursor(f) == (30000, 30000) and not f.reading)
      check(": 30000: that line, numbered", ok, number_at_cursor(f))
      await pilot.press("colon"); await pilot.pause(0.1)
      f.query_one("#goto").value = "75%"; await pilot.press("enter")
      ok = await until(pilot, lambda: number_at_cursor(f)[1] is not None and abs(number_at_cursor(f)[1] - 45000) < 50 and not f.reading)
      check(": 75%: three quarters into the file", ok, number_at_cursor(f))
      # / searches the whole file, not only what is shown
      await pilot.press("g"); await until(pilot, lambda: f.start_pos == 0 and not f.reading); await pilot.pause(0.2)
      await pilot.press("slash"); f.query_one("#search").value = "NEEDLE"; await pilot.press("enter")
      ok = await until(pilot, lambda: number_at_cursor(f)[1] == 45678 and a.selected_text.lower() == "needle" and not f.reading
                       and f.first_line is not None, 15) # (the lines before it are counted in the background)
      check("/ a term far below what is shown: found in the file, shown and selected", ok, (number_at_cursor(f), a.selected_text))
      check("numbered", number_at_cursor(f)[0] == 45678, number_at_cursor(f))
      await pilot.press("G"); await until(pilot, lambda: f.file_pos == f.file_size and not f.reading); await pilot.pause(0.2)
      await pilot.press("N")
      ok = await until(pilot, lambda: number_at_cursor(f)[1] == 45678 and not f.reading, 15)
      check("N from the end: the match above, in the file", ok, number_at_cursor(f))
      await pilot.press("n"); await until(pilot, lambda: not f.reading, 15); await pilot.pause(0.3)
      check("n: none below, said so", number_at_cursor(f)[1] == 45678)
      # less keys
      row = a.cursor_location[0]
      await pilot.press("j"); await pilot.press("j"); await pilot.press("k")
      check("j / k: a line down, up", a.cursor_location[0] == row + 1, (row, a.cursor_location))
      await pilot.press("space")
      check("space: a page down", a.cursor_location[0] > row + 10, a.cursor_location)
      await pilot.press("q")
  asyncio.run(main())


def test_following_a_growing_log_stays_bounded(check, home, monkeypatch):
  log = home / "growing.out"
  log.write_text("".join(f"line {i:06d} " + "." * 88 + "\n" for i in range(1, 1001)))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(log), follow=True)
      ok = await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      n = 1000
      for _ in range(12): # (about 7 MB appended, a part each second)
        with open(log, "a") as out:
          out.write("".join(f"line {i:06d} " + "." * 88 + "\n" for i in range(n + 1, n + 6001)))
        n += 6000
        await until(pilot, lambda: f.file_pos == log.stat().st_size, 15)
      check("followed to the end", f.file_pos == log.stat().st_size, (f.file_pos, log.stat().st_size))
      check("the window stays bounded", f.file_pos - f.start_pos <= files.WINDOW + files.CHUNK and f.start_pos > 0, (f.start_pos, f.file_pos, f.chunks))
      a.move_cursor((a.document.line_count - 2, 0))
      check("the last line, numbered as in the file", ok and number_at_cursor(f) == (n, n), number_at_cursor(f))
      fs_read, failed = files.fs_read, []
      def fails_once(*a):
        if not failed:
          failed.append(a)
          raise OSError("the connection was lost")
        return fs_read(*a)
      monkeypatch.setattr(files, "fs_read", fails_once)
      with open(log, "a") as out:
        out.write("written as the connection went\n")
      ok = await until(pilot, lambda: a.text.endswith("written as the connection went\n"), 5)
      check("a read that fails, its size read just before: the next one brings it", ok and len(failed) == 1, failed)
      getsize, ahead = files.fs_getsize, []
      monkeypatch.setattr(files, "fs_getsize", lambda path: ahead.append(path) or getsize(path) + 50)
      await until(pilot, lambda: ahead, 5)
      monkeypatch.setattr(files, "fs_getsize", getsize)
      with open(log, "a") as out:
        out.write("after its size was ahead\n")
      ok = await until(pilot, lambda: a.text.endswith("after its size was ahead\n"), 5)
      check("its size was ahead once (a network disk): what is written then comes", ok and ahead, (f.file_pos, f.file_size))
      await pilot.press("q")
  asyncio.run(main())


def test_follow_after_much_was_written(check, home):
  """A file is open at its start, 3 MB are written to it, then f: its end is in sight. All of it was read, part by part, and the view
  stood some hundred lines before its end until one more line came"""
  log = home / "later.out"
  log.write_text("".join(f"line {i:06d}\n" for i in range(1, 101)))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(log))
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      with open(log, "a") as out:
        out.write("".join(f"line {i:06d} " + "." * 88 + "\n" for i in range(101, 30001)))
      await pilot.press("f")
      ok = await until(pilot, lambda: f.file_pos == log.stat().st_size and not f.reading and a.scroll_y >= a.max_scroll_y - 1, 5)
      check("f: its end is in sight", ok and a.document.get_line(a.document.line_count - 2).startswith("line 030000"), (a.scroll_y, a.max_scroll_y, f.chunks))
      with open(log, "a") as out:
        out.write("one line more\n")
      ok = await until(pilot, lambda: a.text.endswith("one line more\n") and a.scroll_y >= a.max_scroll_y - 1, 5)
      check("…and what comes", ok, (a.scroll_y, a.max_scroll_y))
      ok = await until(pilot, lambda: f.first_line is not None, 5)
      a.move_cursor((a.document.line_count - 3, 0))
      check("…its lines numbered", ok and number_at_cursor(f) == (30000, 30000), number_at_cursor(f))
      await pilot.press("q")
  asyncio.run(main())


def test_go_to_while_much_is_read(check, home, monkeypatch):
  """At the end of a followed log, 3 MB are written, and one goes to a line while they are read: one is there, not at the end again"""
  log = home / "loud.out"
  log.write_text("".join(f"line {i:06d} " + "." * 88 + "\n" for i in range(1, 20001))) # (2 MB: its first lines are not shown)
  asked, answers = [], {name: threading.Event() for name in ("poll", "line", "end")}
  def held(module, name, key):
    work = getattr(module, name)
    def waits(*a):
      asked.append(key(a))
      answers[key(a)].wait(5)
      return work(*a)
    monkeypatch.setattr(module, name, waits)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(log), follow=True)
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      await until(pilot, lambda: a.scroll_y >= a.max_scroll_y - 1 and f.first_line is not None, 5)
      held(files, "fs_read", lambda a: "poll")
      held(files, "part_at", lambda a: a[1])
      with open(log, "a") as out:
        out.write("".join(f"line {i:06d} " + "." * 88 + "\n" for i in range(20001, 50001)))
      ok = await until(pilot, lambda: asked == ["poll"], 5)
      f.jump("line", 3)
      answers["poll"].set()
      ok = ok and await until(pilot, lambda: not f.polling, 5)
      await pilot.pause(0.3)
      answers["line"].set()
      ok = ok and await until(pilot, lambda: f.start_pos == 0, 5)
      answers["end"].set()
      await pilot.pause(0.5)
      check("one is at the line gone to", ok and f.start_pos == 0 and number_at_cursor(f) == (3, 3), (asked, f.chunks, number_at_cursor(f)))
      await pilot.press("q")
  asyncio.run(main())


def test_elsewhere_while_much_is_read(check, home, monkeypatch):
  """At the end of a followed log, 3 MB are written, and one goes to its start, a page up, to a line or to the match before while its end is
  read, all of it in what is shown already: one stays there, and G goes to the end"""
  asked, answer, part_at = [], threading.Event(), files.part_at
  def waits(*a):
    asked.append(a[1])
    answer.wait(5)
    return part_at(*a)
  monkeypatch.setattr(files, "part_at", waits)
  line = lambda i: f"line {i:06d} " + ("needle " if i == 20 else "." * 7) + "." * 81 + "\n"
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      for keys, row in (("g", 0), ("pageup", None), ("colon 5 enter", 4), ("N", 19)):
        log = home / f"burst-{keys[:5].strip()}.out"
        log.write_text("".join(line(i) for i in range(1, 201)))
        answer.set()
        open_path(app, ["Jobs", "1"], str(log), follow=True)
        await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.path == str(log) and app.screen.file_size is not None
                    and not app.screen.reading and not app.screen.settling)
        f = app.screen; a = f.area
        f.term = "needle"
        ok = await until(pilot, lambda: a.scroll_y >= a.max_scroll_y - 1, 5)
        answer.clear(); asked.clear()
        with open(log, "a") as out:
          out.write("".join(line(i) for i in range(201, 30001)))
        ok = ok and await until(pilot, lambda: asked == ["end"], 5)
        await pilot.press(*keys.split())
        ok = ok and await until(pilot, lambda: a.scroll_y < a.max_scroll_y - 1, 5)
        await pilot.pause(0.3)
        there = a.cursor_location[0], a.scroll_y
        answer.set()
        ok = ok and await until(pilot, lambda: not f.reading, 5)
        await pilot.pause(0.3)
        now = a.cursor_location[0], a.scroll_y
        check(f"{keys}: one stays there", ok and now == there and f.start_pos == 0 and row in (None, there[0]), (ok, there, now, f.chunks))
        await pilot.press("G")
        ok = await until(pilot, lambda: f.file_pos == log.stat().st_size and not f.reading and a.scroll_y >= a.max_scroll_y - 1, 5)
        check(f"{keys}, then G: the end", ok and a.document.get_line(a.document.line_count - 2).startswith("line 030000"), (a.scroll_y, a.max_scroll_y, f.chunks))
        await pilot.press("escape")
        await until(pilot, lambda: app.screen is not f)
      await pilot.press("q")
  asyncio.run(main())


def test_a_key_before_the_end_is_drawn(check, home):
  """The view goes to the end of a text once more when that is drawn: not when one has gone on by then (g, PageUp and the wheel, 0.14 s after a
  file was opened at its end, were undone)"""
  log = home / "short.out"
  log.write_text("".join(f"line {i:06d}\n" for i in range(1, 301)))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(log), at_end=True)
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading and not app.screen.settling)
      f = app.screen; a = f.area
      for what, go, there in (("g", f.action_top, lambda: a.scroll_y == 0), ("PageUp", lambda: f.action_page(-1), lambda: a.max_scroll_y - 40 < a.scroll_y < a.max_scroll_y - 20),
                              ("the wheel", lambda: a.scroll_to(y=a.max_scroll_y - 3, animate=False), lambda: a.scroll_y == a.max_scroll_y - 3)):
        f.action_bottom()
        go() # (in one go: nothing is drawn in between)
        await pilot.pause(0.3)
        check(f"{what} right after G", there(), (a.scroll_y, a.max_scroll_y))
        await pilot.press("G")
        await pilot.pause(0.2)
        check("…and G alone: the end", a.scroll_y == a.max_scroll_y, (a.scroll_y, a.max_scroll_y))
      await pilot.press("q")
  asyncio.run(main())


def test_read_with_the_mouse_alone(check, home, monkeypatch):
  """The wheel and the scroll bar leave the cursor where it was: a followed log in which one has gone up with them stays there as lines come,
  and one gets through a big file, down and up. It went back to the cursor with each line, or part"""
  small(monkeypatch)
  log, big = home / "wheel.out", home / "bar.log"
  line = lambda i: f"line {i:06d} " + "." * 88 + "\n"
  log.write_text("".join(line(i) for i in range(1, 301)))
  big.write_text("".join(line(i) for i in range(1, 2001))) # (10 parts)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      async def opened(path, follow=False):
        open_path(app, ["Jobs", "1"], str(path), follow=follow)
        await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.path == str(path) and app.screen.file_size is not None
                    and not app.screen.reading and not app.screen.settling)
        return app.screen, app.screen.area
      f, a = await opened(log, follow=True)
      await until(pilot, lambda: a.scroll_y >= a.max_scroll_y - 1, 5)
      a.scroll_to(y=a.max_scroll_y - 40, animate=False) # (as the wheel)
      await pilot.pause(0.2)
      first = lambda: a.document.get_line(int(a.scroll_y))[:11]
      there = first()
      for k in range(301, 304):
        with open(log, "a") as out:
          out.write(line(k))
        await until(pilot, lambda: (f.poll(), f.file_pos == log.stat().st_size)[1], 5)
        await pilot.pause(0.2)
      check("lines come: one stays where the wheel has gone", first() == there and f.file_pos == log.stat().st_size, (there, first(), a.scroll_y))
      await pilot.press("escape")
      await until(pilot, lambda: app.screen is not f)
      f, a = await opened(big)
      for way, to, there in (("down", lambda: a.max_scroll_y, lambda: not f.head_only), ("up", lambda: 0, lambda: not f.truncated)):
        seen = []
        for _ in range(14):
          a.scroll_to(y=to(), animate=False)
          await pilot.pause(0.05)
          await until(pilot, lambda: not f.reading and not f.settling)
          await pilot.pause(0.05)
          seen.append(int(first()[5:]))
          if there():
            break
        a.scroll_to(y=to(), animate=False)
        await pilot.pause(0.1)
        steps = [b - a for a, b in zip(seen, seen[1:])]
        check(f"{way}: to its {'end' if way == 'down' else 'start'}, a part at a time", there() and all(abs(n) <= 201 for n in steps), (seen, f.chunks))
      await pilot.press("q")
  asyncio.run(main())


def test_a_page_down_at_the_end_of_a_part(check, home, monkeypatch):
  """…brings the next page: it went on by itself, part by part, to the end of the file. And g, pressed while a part is read, goes to its start
  also when the first part goes for that one"""
  small(monkeypatch)
  big = home / "pages.log"
  big.write_text("".join(f"line {i:06d} " + "." * 88 + "\n" for i in range(1, 2001))) # (10 parts of 200 lines)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(big))
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading and not app.screen.settling)
      f = app.screen; a = f.area
      reads, read_part, go = [], files.read_part, threading.Event()
      go.set()
      def counted(*a, **k):
        reads.append(a[1])
        go.wait(5)
        return read_part(*a, **k)
      monkeypatch.setattr(files, "read_part", counted)
      a.move_cursor((190, 0))
      await pilot.pause(0.2)
      reads.clear()
      await pilot.press("pagedown")
      await until(pilot, lambda: reads and not f.reading, 5)
      await pilot.pause(1)
      check("PageDown: one part more is read", len(reads) == 1 and a.cursor_location[0] < 240, (reads, a.cursor_location, len(f.chunks)))
      for _ in range(5): # (as many parts as are shown at most)
        if len(f.chunks) < 4:
          a.move_cursor((a.document.line_count - 2, 0))
          await pilot.pause(0.1)
          await until(pilot, lambda: not f.reading)
      check("(four parts are shown)", len(f.chunks) == 4 and f.start_pos == 0, f.chunks)
      go.clear(); reads.clear()
      a.move_cursor((a.document.line_count - 1, 0))
      ok = await until(pilot, lambda: reads, 5)
      await pilot.press("g")
      await pilot.pause(0.2)
      go.set()
      ok = ok and await until(pilot, lambda: not f.reading, 5)
      await pilot.pause(0.3)
      check("g while a part is read: the start of the file", ok and a.scroll_y == 0 and a.document.get_line(0).startswith("line 000001"), (a.scroll_y, f.chunks))
      await pilot.press("q")
  asyncio.run(main())


def test_while_the_rest_is_searched(check, home, monkeypatch):
  """A followed log goes on while the rest of it is searched, the same key pressed again does not start the search over, and where one has come to
  the top of what is shown meanwhile, the part before is read once nothing was found"""
  small(monkeypatch)
  log = home / "searched.out"
  line = lambda i: f"line {i:06d} " + "." * 88 + "\n"
  log.write_text("".join(line(i) for i in range(1, 1001)))
  answer, searches = threading.Event(), []
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(log), follow=True)
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and app.screen.first_line is not None
                  and not app.screen.reading and not app.screen.settling)
      f = app.screen; a = f.area
      grep = files.grep_offset
      monkeypatch.setattr(files, "grep_offset", lambda *a: (searches.append(a), answer.wait(10), grep(*a))[2])
      f.term = "not in it"
      await pilot.press("N")
      await until(pilot, lambda: searches, 5)
      await pilot.press("N")
      with open(log, "a") as out:
        out.write("written meanwhile\n")
      ok = await until(pilot, lambda: a.text.endswith("written meanwhile\n"), 5)
      check("what is written comes; one search only", ok and not answer.is_set() and len(searches) == 1, (a.text[-30:], len(searches)))
      a.move_cursor((0, 0))
      a.scroll_home(animate=False)
      await pilot.pause(0.3)
      first = f.start_pos
      answer.set()
      ok = await until(pilot, lambda: f.start_pos < first and not f.reading, 5)
      check("nothing found, one is at the top of what is shown: the part before is read", ok, (first, f.start_pos))
      await pilot.press("q")
  asyncio.run(main())


def test_a_key_as_a_big_file_opens(check, home, monkeypatch):
  """f, G and g, pressed before its text is there: f shows its end and follows it, G shows its end, g its start (also of a log, which opens at
  its end), and so does Go to 1. They were lost, and f said that it follows"""
  small(monkeypatch)
  line = lambda i: f"line {i:06d} " + "." * 88 + "\n"
  part_at, answer = files.part_at, threading.Event()
  monkeypatch.setattr(files, "part_at", lambda *a: (answer.wait(10), part_at(*a))[1])
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      for key, at_end, there in (("f", False, "end"), ("G", False, "end"), ("g", True, "start"), (":", True, "start")):
        log = home / f"opens-{'goto' if key == ':' else key}.out"
        log.write_text("".join(line(i) for i in range(1, 1001)))
        answer.clear()
        open_path(app, ["Jobs", "1"], str(log), at_end=at_end)
        await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.path == str(log) and app.screen.reading)
        f = app.screen; a = f.area
        await pilot.press(*(key, "1", "enter") if key == ":" else key)
        await pilot.pause(0.1)
        answer.set()
        ok = await until(pilot, lambda: f.file_size is not None and not f.reading and not f.settling, 5)
        await pilot.pause(0.3)
        at = a.document.get_line(int(a.scroll_y))[:11], a.scroll_y >= a.max_scroll_y - 1
        check(f"{key}: its {there}", ok and at == (("line 000001", False) if there == "start" else (at[0], True)) and f.head_only == (there == "start"), (at, f.chunks))
        if key == "f":
          with open(log, "a") as out:
            out.write("one line more\n")
          ok = await until(pilot, lambda: a.text.endswith("one line more\n"), 5)
          check("…and what comes then", ok and f.following)
        await pilot.press("escape")
        await until(pilot, lambda: app.screen is not f)
      await pilot.press("q")
  asyncio.run(main())


def test_a_followed_log_written_in_blocks(check, home, monkeypatch):
  """A program writes in blocks, which seldom end with a line: the window stays bounded all the same (what is shown was one part for as
  long). A line longer than the window is one part, and stays when the next one begins: that was all that was left for a moment"""
  small(monkeypatch)
  log = home / "blocks.out"
  line = lambda i: f"line {i:06d} " + "." * 88 + "\n"
  log.write_text("".join(line(i) for i in range(1, 101)))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(log), follow=True)
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      shown = []
      append = f.append
      f.append = lambda *what: (append(*what), shown.append((f.file_pos - f.start_pos, a.document.line_count)))
      async def written(text):
        with open(log, "a") as out:
          out.write(text)
        return await until(pilot, lambda: (f.poll(), f.file_pos == log.stat().st_size)[1], 3)
      async def last_line():
        await until(pilot, lambda: a.scroll_y >= a.max_scroll_y - 1, 3) # (Textual scrolls with the next refresh)
        return a.scroll_y >= a.max_scroll_y - 1, a.document.get_line(a.document.line_count - 2)[:11]
      text = "".join(line(i) for i in range(101, 2121))
      ok = all([await written(text[i:i + 14030]) for i in range(0, len(text), 14030)])
      check("the window stays bounded, and has more than a few lines at each step", ok and max(shown)[0] <= files.WINDOW + files.CHUNK
            and min(lines for _, lines in shown) > 100 and f.start_pos > 0, (max(shown), min(lines for _, lines in shown), f.chunks))
      got = await last_line()
      check("…followed on, the lines numbered", got == (True, "line 002120") and f.first_line == int(a.document.get_line(0)[5:11]), (got, f.first_line))
      f.action_reload()
      await until(pilot, lambda: f.first_line is not None and not f.reading)
      ok = all([await written("=" * 14030) for _ in range(8)])
      check("a line that is longer than the window: one part", ok and f.chunks[-1][1] - f.chunks[-1][0] > files.WINDOW, f.chunks)
      first = f.start_pos
      shown.clear()
      ok = await written("\n") and await written("".join(line(i) for i in range(2122, 2132)))
      got = await last_line()
      check("it has ended: a new part, and all of it is still shown (not a few lines alone)", ok and len(f.chunks) > 1 and f.start_pos == first
            and min(lines for _, lines in shown) > 100 and got == (True, "line 002131"), (f.chunks, first, shown, got))
      await pilot.press("q")
  asyncio.run(main())


def test_reading_at_the_start_of_a_followed_log(check, home, monkeypatch):
  """One reads in the first part of a followed log that has grown as long as the window: what one reads stays, as in the web UI. The first
  part went as the log grew on, and lines far below stood there, without a key pressed; Up did nothing then"""
  small(monkeypatch)
  log = home / "blocks.out"
  line = lambda i: f"line {i:06d} " + "." * 88 + "\n"
  log.write_text("".join(line(i) for i in range(1, 101)))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(log), follow=True)
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      text = "".join(line(i) for i in range(101, 1201))
      async def written(size):
        """So much more of it, in blocks"""
        nonlocal text
        for _ in range(size // 14030):
          with open(log, "a") as out:
            out.write(text[:14030])
          text = text[14030:]
          await until(pilot, lambda: (f.poll(), f.head_only or f.file_pos == log.stat().st_size)[1], 3)
      in_sight = lambda: a.document.get_line(round(a.scroll_y))[:11]
      await written(56120)
      check("(the log is nearly as long as the window)", f.start_pos == 0 and f.file_pos > files.WINDOW - files.CHUNK, f.chunks)
      await pilot.press("g")
      await until(pilot, lambda: a.scroll_y == 0)
      await written(42090)
      check("at its start, and it grows on: the start stays in sight", (in_sight(), a.cursor_location) == ("line 000001", (0, 0)), (in_sight(), a.cursor_location, f.chunks))
      await pilot.press("G")
      ok = await until(pilot, lambda: not f.head_only and not f.reading and a.scroll_y >= a.max_scroll_y - 1 and a.max_scroll_y > 0)
      with open(log, "a") as out:
        out.write("\nthe last line\n")
      ok = ok and await until(pilot, lambda: a.document.get_line(a.document.line_count - 2) == "the last line")
      check("…and its end again: what comes is shown there", ok and f.following, (f.chunks, a.document.line_count))
      await pilot.press("q")
  asyncio.run(main())


def test_after_a_read_that_failed(check, home, monkeypatch):
  """The cluster did not answer (a laptop that slept): what went wrong stands in place of the text, until G or g is pressed once it answers
  again: they did nothing. A search that got no answer is said to have failed, not that the word is not there"""
  gone, part_at, run_cmd = [], files.part_at, slurp.files.run_cmd
  def no_part(*a):
    if gone:
      raise OSError("no answer from box within 60 s")
    return part_at(*a)
  monkeypatch.setattr(files, "part_at", no_part)
  monkeypatch.setattr(slurp.files, "run_cmd", lambda cmd, **how: subprocess.CompletedProcess(cmd, 255, "", "no answer from box within 600 s")
                      if gone else run_cmd(cmd, **how))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Local"], str(home / "big.log"))
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      for keys, last in ((["G"], N), (["g"], 1), (["colon", "1", "enter"], 1)):
        gone.append(1)
        await pilot.press("r")
        failed = await until(pilot, lambda: a.text.startswith("cannot read") and not f.reading)
        gone.clear()
        await pilot.press(*keys)
        ok = await until(pilot, lambda: f.file_size is not None and f.first_line is not None and f.chunks and not f.reading, 3)
        check(f"it could not be read, and then {keys}: that", failed and ok and number_at_cursor(f) == (last, last), (number_at_cursor(f), a.text[:60]))
      gone.append(1)
      f.term = "needle"
      await pilot.press("n")
      await until(pilot, lambda: not f.reading)
      said = [str(n.message) for n in app._notifications]
      check("a search without an answer: that it failed", "searching the file failed: no answer from box within 600 s" in said
            and not any("not found" in text for text in said), said)
      no = lambda path: (_ for _ in ()).throw(OSError(f"cannot look at {path} on box: no answer from box within 60 s"))
      monkeypatch.setattr(files, "fs_kind", no)
      open_path(app, ["Local"], str(home / "other.log"))
      open_resolved(f, "run.out", ["Local"], [], None, quiet=False)
      ok = await until(pilot, lambda: sum("no answer from box within 60 s" in str(n.message) for n in app._notifications) == 2)
      said = [str(n.message) for n in app._notifications]
      check("another file is opened then, by its path and by its name in the text: not that it is not there", ok
            and not any("exist" in text for text in said), said)
      await pilot.press("q")
  asyncio.run(main())


def test_a_read_that_ends_within_a_line(check, home, monkeypatch):
  """A followed log is read up to where the program has written: within a line, now and then in the colour that it begins with. Nothing of
  that line is seen yet, and it was taken for one that has not begun: a part of the file began there, and once one had gone up until that
  part went, and down again, the line was lost and all after it had the number of the line before. So it was, without a colour, where the
  first of more than one read ended"""
  small(monkeypatch)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      async def lines_after(name, begin, *steps):
        """A log of 1500 lines is followed, and more is written to it (steps: up to where; until when; whether one has gone up a bit
        before). Then one goes up until what was read first of it is the most that is shown, and down again -> what is not right then"""
        line = lambda i: f"{begin} line {i:06d} " + "." * (85 - len(begin)) + "\n"
        log = home / name
        log.write_text("".join(line(i) for i in range(1, 1501)))
        open_path(app, ["Jobs", "1"], str(log), follow=True)
        await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.path == str(log) and app.screen.file_size is not None
                    and app.screen.first_line is not None and not app.screen.reading and not app.screen.settling)
        f = app.screen; a = f.area
        async def go(row):
          a.move_cursor((row, 0)); a.scroll_to(y=row, animate=False)
          await pilot.pause()
          await until(pilot, lambda: not f.reading and not f.settling)
        text = "".join(line(i) for i in range(1501, 2001))
        cut = None
        for end, there, gone_up in steps:
          await go(100 if gone_up else a.document.line_count - 1)
          with open(log, "a") as out:
            out.write(text[:end])
          text = text[end:]
          if not await until(pilot, lambda: there(f, log.stat().st_size)):
            return "not read"
          cut = cut or f.file_pos
        for _ in range(20):
          if f.head_only:
            await go(a.document.line_count - 1)
        for _ in range(20):
          if f.file_pos > cut:
            await go(5); await go(0)
        for _ in range(20):
          if f.head_only:
            await go(a.document.line_count - 1)
        right = clean(log.read_text()).split("\n")[f.first_line - 1:]
        got = [(f.first_line + row, shown[:20]) for row, (shown, text) in enumerate(zip_longest(a.document.lines, right, fillvalue="")) if shown != text]
        await pilot.press("escape")
        await until(pilot, lambda: app.screen is not f)
        return got
      all_of_it = lambda f, size: f.file_pos == size
      wrong = await lines_after("colours.out", "\x1b[32mINFO\x1b[0m", (103, all_of_it, False), (None, all_of_it, False))
      check("cut in a line's first colour: each line is there, with its number", not wrong, wrong[:3])
      monkeypatch.setattr(files, "TAIL_BYTES", 5030)
      wrong = await lines_after("plain.out", "INFO", (None, lambda f, size: f.head_only, True))
      check("the first of more than one read, cut in a line: the same", not wrong, wrong[:3])
      await pilot.press("q")
  asyncio.run(main())


def test_a_log_with_form_feeds(check, home, monkeypatch):
  """A program that begins each page with a form feed (Fortran's do): it ends no line. The text area took it for one: the numbers were wrong after it,
  and once one had gone down and up again lines were there twice, and others missing"""
  small(monkeypatch)
  log = home / "pages.log"
  log.write_text("".join(("\f" if i % 60 == 0 else "") + f"line {i:06d} " + "." * 87 + "\n" for i in range(1, 2001)))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Local"], str(log))
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      await until(pilot, lambda: not f.settling)
      def wrong():
        """The lines shown whose number is not the one written in them, and how many lines are shown"""
        lines = a.document.lines[:-1]
        return [(a.line_number_start + k, line[:13]) for k, line in enumerate(lines) if line.strip()[5:11] != f"{a.line_number_start + k:06d}"][:3], len(lines)
      async def read_on(down):
        """To the end (or the start) of what is shown, and once more, until it is the file's"""
        for _ in range(14):
          a.move_cursor((a.document.line_count - 1 if down else 0, 0))
          (a.scroll_end if down else a.scroll_home)(animate=False)
          await pilot.pause(0.1)
          await until(pilot, lambda: not f.reading)
      got = wrong()
      check("the lines have the file's numbers", got == ([], 199), got)
      await read_on(True)
      got = wrong()
      check("…also at its end", got[0] == [] and a.line_number_start > 1 and a.line_number_start + got[1] == 2001, (got, a.line_number_start))
      await read_on(False)
      got = wrong()
      check("…and at its start again: none twice, none missing", got[0] == [] and got[1] > 600 and a.line_number_start == 1, (got, a.line_number_start))
  asyncio.run(main())


def test_a_progress_bar_in_a_followed_log(check, home):
  """A program writes its line anew (\\r): one line, as in a terminal and as in the file read again. Each second's was put after the
  one before, a line that got longer and longer"""
  log = home / "bar.err"
  log.write_text("".join(f"line {i:06d}\n" for i in range(1, 101)))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(log), follow=True)
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      for text, *lines in (("\r  7%|#", "  7%|#"), ("\r  8%|#\r  9%|##", "  9%|##"), (" 2.0 it/s", "  9%|## 2.0 it/s"),
                           ("\r100%|####\n", "100%|####", ""), ("saved\r", "100%|####", "saved"), ("half\r", "100%|####", "half")):
        with open(log, "a") as out:
          out.write(text)
        ok = await until(pilot, lambda: a.text.split("\n")[100:] == lines, 5)
        check(f"{text!r}", ok, a.text.split("\n")[100:])
      check("…its end in sight", a.scroll_y >= a.max_scroll_y - 1 and a.cursor_location[0] == a.document.line_count - 1, (a.scroll_y, a.max_scroll_y, a.cursor_location))
      await pilot.press("q")
  asyncio.run(main())


def test_a_long_progress_bar(check, home, monkeypatch):
  """A progress bar of more than the window (an hour of it), lines before and after it: all of them are shown once one has gone up
  to the first. The ones after it went then, as so much of the file was shown, though it is one line of text; and what each part of
  the file had of the bar stood in that line, one after the other"""
  small(monkeypatch)
  log = home / "bar.err"
  log.write_text("".join(f"line {i:06d}\n" for i in range(1, 101)) + "".join(f"\r{k / 11:6.2f}%|{'#' * 80}" for k in range(1101)) + "\n"
                 + "".join(f"after {i:06d}\n" for i in range(1, 101)))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Jobs", "1"], str(log), follow=True)
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      for _ in range(8):
        before = f.start_pos
        if not before:
          break
        a.move_cursor((1, 0)); await pilot.pause(); a.move_cursor((0, 0))
        await until(pilot, lambda: f.start_pos < before and not f.reading, 3)
      got = a.text.split("\n")
      check("the lines before it, the bar as it was at last, the lines after it", f.whole and got[0] == "line 000001" and got[100] == f"100.00%|{'#' * 80}"
            and got[-2] == "after 000100" and len(got) == 202, (f.chunks, len(got), got[100][:120], got[-2:]))
      await pilot.press("q")
  asyncio.run(main())


@pytest.mark.parametrize("wide", [2500, 5000])
def test_lines_that_fill_what_is_shown(check, home, monkeypatch, wide):
  """Lines so long that what is in sight goes from the first part shown into the last one, or is all of it: once more than the window
  was shown one of the two went, was in sight and read again, the other one went then, and so on for ever (a megabyte each time, with
  lines of 100 kB)"""
  small(monkeypatch)
  log = home / "wide.txt"
  log.write_text("".join(f"line {i:06d} " + "." * (wide - 13) + "\n" for i in range(1, 201)))
  reads, read = [], files.read_part
  monkeypatch.setattr(files, "read_part", lambda path, start, *a, **k: reads.append(start) or read(path, start, *a, **k))
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Local"], str(log))
      await until(pilot, lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      f = app.screen; a = f.area
      for _ in range(60):
        if f.start_pos > 0 or f.file_pos - f.start_pos > files.WINDOW:
          break
        await pilot.press("down"); await pilot.pause(0.02)
      await until(pilot, lambda: not f.reading)
      n, top = len(reads), a.scroll_y
      await pilot.pause(1)
      check("no key is pressed: no more is read, and what is in sight stays", len(reads) == n and a.scroll_y == top and f.file_pos - f.start_pos <= 2 * files.WINDOW,
            (reads[n:], top, a.scroll_y, f.chunks))
      f.action_bottom()
      await until(pilot, lambda: f.file_pos == f.file_size and not f.reading and f.first_line is not None); await pilot.pause(0.5)
      check("its end: there too", number_at_cursor(f) == (200, 200), number_at_cursor(f))
      n = len(reads)
      await pilot.pause(1)
      check("…and no more is read then", len(reads) == n, (reads[n:], f.chunks))
      await pilot.press("q")
  asyncio.run(main())
