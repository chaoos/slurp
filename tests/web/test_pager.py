"""The pager in the web UI (web/pager.py, NiceGUI's simulated browser: what the browser says, its scrolling and its
clicks, is emitted here; the page's side is tests/e2e/web_pager_scenarios.py): a large log, like less (the TUI's
tests/ui/test_file_pager.py): a window of it shown, never the whole file, read on past its ends, Top and Bottom, Go to
a line or a %, the search in the rest of the file; the line numbers are the file's. Following a growing log, a click on
a path in it."""
import asyncio
import os
import subprocess
import threading
from itertools import zip_longest

import pytest

from nicekit import back, disconnect, emit, of_page

pytest.importorskip("nicegui")

from slurp.jobnodes import clean  # noqa: E402
from slurp.state import ClusterState  # noqa: E402

N = 3000 # lines of the log: "line 000001 ……" (100 bytes each); parts of 200 lines, a window of 4 parts


async def until(cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


@pytest.fixture
def small(monkeypatch):
  """Parts of 20 kB, a window of 80 kB (the real ones: 1 MiB, 4 MiB)"""
  from slurp import files
  monkeypatch.setattr(files, "CHUNK", 20000)
  monkeypatch.setattr(files, "WINDOW", 80000)


def a_log(path, n=N, needle=None):
  with open(path, "w") as f:
    for i in range(1, n + 1):
      f.write(f"line {i:06d} " + ("needle " if i == needle else "x" * 7) + "." * 80 + "\n")
  return str(path)


def numbers(p, row):
  """(the line number the pager shows at a row, the number written in that line)"""
  text = p.lines[row]
  return (p.first_line + row if p.first_line is not None else None), (int(text[5:11]) if text.startswith("line ") else None)


def local_tab(core):
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = ClusterState("Local")


async def opened(user, path, **how):
  """The Local tab's panel, the path opened in it -> (panel, its view)"""
  from slurp.web.view import TabPanel
  await user.open("/")
  await user.should_see("Jobs")
  panel = of_page(TabPanel)
  panel.open_path(path, **how)
  key = f"path {path}"
  await until(lambda: key in panel.views and panel.views[key][2] is not None)
  return panel, panel.views[key][2]


def view(p, top, bottom, at_top=False, at_end=False):
  """The browser says where one reads (it has every piece)"""
  emit(p.area, "view", {"gen": p.seq, "top": top, "bottom": bottom, "at_top": at_top, "at_end": at_end})


def test_a_large_file_like_less(check, core, small, tmp_path):
  from slurp import files
  log = a_log(tmp_path / "big.log", needle=2345)
  local_tab(core)
  async def scenario(user, server):
    panel, p = await opened(user, log)
    ok = await until(lambda: p.file_size is not None and not p.reading)
    check("opens at its start: one part only, numbered from 1", ok and p.start_pos == 0 and p.file_pos <= files.CHUNK
          and p.lines[0].startswith("line 000001") and p.first_line == 1 and p.where == "top", p.chunks)
    check("the status: the file, its size, what is shown of it (the controls named, not keys)", p.head.text == f"{log}  300.0 kB"
          and p.state.text == "showing lines 1–200, 0%–7% of it (scrolling reads on; Top / Bottom: start / end, Go to: a line or %)"
          " · not following", (p.head.text, p.state.text))
    rows = len(p.lines)
    emit(p.area, "view", {"gen": p.seq - 1, "top": rows - 30, "bottom": rows - 1, "at_top": False, "at_end": True})
    await asyncio.sleep(0.3)
    check("a browser that does not have the latest piece yet: nothing read", len(p.chunks) == 1, p.chunks)
    view(p, rows - 30, rows - 1, at_end=True)
    ok = await until(lambda: len(p.chunks) == 2 and not p.reading)
    check("near the end shown: the next part is read (appended, not sent again whole)", ok and len(p.lines) > rows
          and numbers(p, rows) == (rows + 1, rows + 1), (p.chunks, numbers(p, rows)))
    for _ in range(6): # (on and on: the window stays bounded, the first parts go)
      pos = p.file_pos
      view(p, len(p.lines) - 30, len(p.lines) - 1, at_end=True)
      await until(lambda: p.file_pos > pos and not p.reading)
    check("a bounded window: the parts before went", p.file_pos - p.start_pos <= files.WINDOW and p.start_pos > 0, (p.start_pos, p.file_pos))
    check("…and the numbers still fit", numbers(p, 0)[0] == numbers(p, 0)[1] and numbers(p, len(p.lines) - 2)[0] == numbers(p, len(p.lines) - 2)[1]
          and p.first_line > 1, (numbers(p, 0), p.first_line))
    p.bottom()
    ok = await until(lambda: p.file_pos == p.file_size and p.first_line is not None and not p.reading)
    check("Bottom: the file's end, its line numbers counted (wc -l of what comes before)", ok and p.where == "end"
          and numbers(p, len(p.lines) - 2) == (N, N), numbers(p, len(p.lines) - 2))
    before, line = p.start_pos, numbers(p, 10)[1]
    view(p, 0, 30, at_top=True)
    ok = await until(lambda: p.start_pos < before and not p.reading)
    row = next(r for r in range(len(p.lines)) if numbers(p, r)[1] == line)
    check("near the top shown: the part before is read, the line seen stays numbered", ok and numbers(p, row) == (line, line)
          and p.view[0] > 0, (numbers(p, row), p.view))
    p.top()
    ok = await until(lambda: p.start_pos == 0 and not p.reading)
    check("Top: the file's start", ok and p.where == "top" and p.first_line == 1)
    p.goto_field.set_value("1,500")
    p.goto()
    ok = await until(lambda: p.mark is not None and not p.reading)
    check("Go to 1,500: that line, centred, numbered", ok and numbers(p, p.mark[0]) == (1500, 1500)
          and p.where == {"row": p.mark[0], "col": 0, "len": 0}, (p.mark, p.where))
    p.goto_field.set_value("75%")
    p.goto()
    ok = await until(lambda: p.mark is not None and abs(numbers(p, p.mark[0])[1] - 2250) < 3 and p.first_line is not None and not p.reading)
    check("Go to 75%: three quarters into the file", ok, p.mark and numbers(p, p.mark[0]))
    p.goto_field.set_value("twelve")
    with p.box: # (as a click on Go to: in the page)
      p.goto()
    await user.should_see("a line number (12000) or a place in the file (50%)")
    p.top()
    await until(lambda: p.start_pos == 0 and not p.reading)
    p.search_field.set_value("NEEDLE")
    with p.box:
      p.find(True)
    await user.should_see("searching the rest of the file for 'NEEDLE' …")
    ok = await until(lambda: p.mark is not None and p.mark[2] == 6 and p.first_line is not None and not p.reading)
    check("Next: a term far below what is shown, found in the file, shown and marked, numbered", ok
          and numbers(p, p.mark[0]) == (2345, 2345) and p.lines[p.mark[0]][p.mark[1]:p.mark[1] + 6] == "needle", p.mark)
    p.bottom()
    await until(lambda: p.file_pos == p.file_size and not p.reading)
    with p.box:
      p.find(False)
    ok = await until(lambda: p.mark is not None and p.mark[2] == 6 and not p.reading)
    check("Previous from the end: the match above, in the file", ok and numbers(p, p.mark[0])[1] == 2345, p.mark)
    view(p, max(0, p.mark[0] - 10), p.mark[0] + 10)
    with p.box:
      p.find(True)
    await user.should_see("'NEEDLE' not found below")
    check("Next: none below, said so (the end of the file shown)", numbers(p, p.mark[0])[1] == 2345)
  from test_pages import simulate
  simulate(core, scenario)


def test_following_a_growing_log(check, core, small, tmp_path, monkeypatch):
  log = tmp_path / "growing.out"
  a_log(log, n=100)
  local_tab(core)
  async def scenario(user, server):
    panel, p = await opened(user, str(log), follow=True, at_end=True)
    ok = await until(lambda: p.file_size is not None and not p.reading)
    check("a followed log: at its end, following", ok and p.where == "end" and p.state.text == "following"
          and p.follow_button.text == "Stop following", (p.where, p.state.text))
    n = 100
    for _ in range(8): # (about 100 kB appended, a part each time: the window stays bounded)
      with open(log, "a") as out:
        out.write("".join(f"line {i:06d} " + "x" * 7 + "." * 80 + "\n" for i in range(n + 1, n + 151)))
      n += 150
      await until(lambda: p.file_pos == log.stat().st_size, 5)
    check("what is written comes, each second (sent as it comes)", p.file_pos == log.stat().st_size and numbers(p, len(p.lines) - 2) == (n, n),
          (p.file_pos, log.stat().st_size, numbers(p, len(p.lines) - 2)))
    from slurp import files
    check("…the window stays bounded", p.file_pos - p.start_pos <= files.WINDOW + files.CHUNK and p.start_pos > 0, (p.start_pos, p.chunks))
    panel.subtabs.set_value("jobs")
    panel.show_subtab("jobs")
    with open(log, "a") as out:
      out.write("not shown yet\n")
    await asyncio.sleep(2.5)
    check("not while its subtab is not shown", "not shown yet" not in p.lines)
    panel.subtabs.set_value(f"path {log}")
    panel.show_subtab(f"path {log}")
    ok = await until(lambda: "not shown yet" in p.lines)
    check("…shown again: it comes", ok)
    was = disconnect(user.client)
    with open(log, "a") as out:
      out.write("written while away\n")
    await asyncio.sleep(2.5)
    check("not while its page is away (a locked phone)", "written while away" not in p.lines)
    await back(user.client, was)
    ok = await until(lambda: "written while away" in p.lines)
    check("…the page is back: it comes", ok)
    from slurp.cluster import remote
    fs_read, failed = remote.fs_read, []
    def fails_once(*a):
      if not failed:
        failed.append(a)
        raise OSError("the connection was lost")
      return fs_read(*a)
    monkeypatch.setattr(remote, "fs_read", fails_once)
    with open(log, "a") as out:
      out.write("written as the connection went\n")
    ok = await until(lambda: "written as the connection went" in p.lines)
    check("a read that fails, its size read just before: the next one brings it", ok and len(failed) == 1, failed)
    log.write_text("line 000001 anew\n")
    ok = await until(lambda: p.lines[0] == "line 000001 anew" and p.start_pos == 0)
    check("truncated (written anew): read again", ok and p.file_pos == log.stat().st_size, p.lines[:2])
    p.toggle_follow()
    check("Follow off: said", p.state.text == "not following" and p.follow_button.text == "Follow", p.state.text)
  from test_pages import simulate
  simulate(core, scenario)


def test_next_pressed_quickly(check, core, small, tmp_path):
  """Next goes on from the match that was asked for, also when the browser has not said yet that it is in sight (over a slow connection,
  0.15 s and longer after each): from what was in sight before it found the same match again. So it does from the start and the end"""
  log = tmp_path / "words.log"
  log.write_text("".join(f"line {i:06d} " + ("needle" if i % 40 == 0 else "") + "\n" for i in range(1, 401)))
  local_tab(core)
  async def scenario(user, server):
    panel, p = await opened(user, str(log))
    await until(lambda: p.file_size is not None and not p.reading)
    view(p, 0, 30)
    p.search_field.set_value("needle")
    got = []
    with p.box:
      for _ in range(3):
        p.find(True)
        got.append(p.mark[0] + 1)
      check("Next, Next, Next: one match after the other", got == [40, 80, 120], got)
      emit(p.area, "view", {"gen": p.seq - 1, "top": 0, "bottom": 30, "at_top": True, "at_end": False})
      p.find(True)
      check("…nor does what the browser says of before", p.mark[0] + 1 == 160, p.mark)
      p.find(False)
      check("Previous, right after it: the one before", p.mark[0] + 1 == 120, p.mark)
      view(p, 300, 330)
      p.find(True)
      check("one has scrolled on: from what is in sight", p.mark[0] + 1 == 320, p.mark)
      p.top()
      p.find(True)
      check("Top, and Next at once: the first one", p.mark[0] + 1 == 40, p.mark)
      p.bottom()
      p.find(False)
      check("Bottom, and Previous at once: the last one", p.mark[0] + 1 == 400, p.mark)
  from test_pages import simulate
  simulate(core, scenario)


def test_the_last_wish_counts(check, core, small, tmp_path, monkeypatch):
  """A line far down in a huge file takes long to find, so does a word: one presses Bottom or Top meanwhile, and stays there. The answer
  took one away from it"""
  from slurp import files
  log = a_log(tmp_path / "big.log", needle=2345)
  local_tab(core)
  offset_of_line, grep_offset = files.offset_of_line, files.grep_offset
  answers = threading.Event()
  held = lambda work: lambda *a: (answers.wait(5), work(*a))[1]
  monkeypatch.setattr(files, "offset_of_line", held(offset_of_line))
  monkeypatch.setattr(files, "grep_offset", held(grep_offset))
  async def scenario(user, server):
    panel, p = await opened(user, log)
    await until(lambda: p.file_size is not None and not p.reading)
    async def answered():
      answers.set()
      await until(lambda: not p.scheduler.running("load") and not p.scheduler.running("search-file"))
      await asyncio.sleep(0.3)
      answers.clear()
      return p.where, p.start_pos, p.file_pos == p.file_size, p.reading
    p.goto_field.set_value("1500")
    p.goto()
    p.bottom()
    await until(lambda: p.where == "end")
    got = await answered()
    check("Go to, then Bottom: at the end", got == ("end", 280000, True, False), got)
    p.top()
    await until(lambda: p.start_pos == 0 and not p.reading)
    p.search_field.set_value("needle")
    with p.box:
      p.find(True)
    p.top()
    got = await answered()
    check("Next, then Top: at the top", got == ("top", 0, False, False), got)
    p.goto_field.set_value("1500")
    p.goto()
    answers.set()
    ok = await until(lambda: p.mark is not None and not p.reading and p.first_line is not None)
    check("…and what is asked for then is shown", ok and numbers(p, p.mark[0]) == (1500, 1500), p.mark)
  from test_pages import simulate
  simulate(core, scenario)


def test_gone_elsewhere_while_it_is_read(check, core, tmp_path, monkeypatch):
  """A file is read, as it was opened or loaded again, over a slow connection, and one presses Bottom, Top, Next or Go to meanwhile: what
  was read is shown, at that place. It was not: a file just opened stayed empty, one loaded again as it was before (or was at its top)"""
  from slurp import files
  log = tmp_path / "slow.out"
  log.write_text("".join(f"line {i}\n" for i in range(1, 101)))
  local_tab(core)
  part_at, answers = files.part_at, threading.Event()
  monkeypatch.setattr(files, "part_at", lambda *a: (answers.wait(5), part_at(*a))[1])
  async def scenario(user, server):
    panel, p = await opened(user, str(log))
    async def answered(last):
      answers.set()
      ok = await until(lambda: not p.reading and not p.scheduler.running("load") and p.lines[-2:-1] == [last])
      await asyncio.sleep(0.2)
      answers.clear()
      return ok, p.where, p.lines[-2:-1]
    p.bottom()
    got = await answered("line 100")
    check("opened, then Bottom: its end", got == (True, "end", ["line 100"]), got)
    p.from_top = True
    match, line = {"row": 6, "col": 0, "len": 6}, {"row": 49, "col": 0, "len": 0}
    p.goto_field.set_value("50")
    for n, (what, does, where) in enumerate((("Bottom", p.bottom, "end"), ("Top", p.top, "top"), ("Next", lambda: p.find(True), match), ("Go to", p.goto, line))):
      log.write_text("".join(f"line {i}\n" for i in range(1, 102 + n)))
      p.search_field.set_value("line 7")
      with p.box:
        p.reload()
        does()
      got = await answered(f"line {101 + n}")
      check(f"loaded again, then {what}: what it has now", got == (True, where, [f"line {101 + n}"]), got)
      p.from_top = True
    log.write_text("".join(f"line {i}\n" for i in range(1, 106)))
    view(p, 0, 30, at_top=True)
    await p.pulled()
    p.bottom()
    got = await answered("line 105")
    check("pulled down, then Bottom: what it has now", got == (True, "end", ["line 105"]), got)
  from test_pages import simulate
  simulate(core, scenario)


def test_pressed_while_it_is_read(check, core, small, tmp_path, monkeypatch):
  """The start or the end of a big log takes a second and longer to read over a slow connection. Next, pressed right after Top, looks for
  the first match once the start is there (Top was lost, and the search began where one had been); so with Previous after Bottom, and after
  Follow, which followed nothing then. Top pressed again is not read again: each press put off what the one before had asked for"""
  from slurp import files
  log = tmp_path / "words.log"
  log.write_text("".join(f"line {i:06d} " + ("needle " if i in (5, 1500, 2850, 2995) else "x" * 7) + "." * 80 + "\n" for i in range(1, N + 1)))
  local_tab(core)
  part_at, asked, answers = files.part_at, [], threading.Event()
  monkeypatch.setattr(files, "part_at", lambda path, *where: (asked.append(where[0]), answers.wait(5), part_at(path, *where))[2])
  async def scenario(user, server):
    panel, p = await opened(user, str(log), at_end=True)
    p.search_field.set_value("needle")
    async def pressed(*what):
      """These, one after the other, before the first one is there -> (the line of the match that is shown, how often was read)"""
      asked.clear()
      answers.clear()
      states = []
      with p.box:
        for press in what:
          press()
          states.append("reading …" in p.state.text)
          await asyncio.sleep(0.05)
      answers.set()
      await until(lambda: not p.reading and not p.scheduler.running("load"))
      await asyncio.sleep(0.2)
      return numbers(p, p.mark[0])[1] if p.mark else None, len(asked), all(states)
    find = lambda forward: lambda: p.find(forward)
    got = await pressed(find(False))
    check("a word looked for before the file is there: found once it is", got[0] == 2995, (got, p.where))
    got = await pressed(p.top, find(True))
    check("Top, then Next: the first match", got == (5, 1, True) and p.start_pos == 0, (got, p.chunks))
    got = await pressed(p.bottom, find(False))
    check("Bottom, then Previous: the last one", got == (2995, 1, True) and p.file_pos == p.file_size, (got, p.chunks))
    got = await pressed(p.top, p.top, p.top)
    check("Top three times: read once, and it is there", got == (None, 1, True) and p.where == "top" and p.start_pos == 0, (got, p.where, p.chunks))
    p.goto_field.set_value("1501")
    got = await pressed(p.goto, p.goto, find(False))
    check("Go to twice, then Previous: the match before that line", got == (1500, 1, True), (got, p.chunks))
    got = await pressed(p.top, find(True), p.top)
    check("Top, Next, Top: the top", got == (None, 1, True) and p.where == "top", (got, p.where))
    got = await pressed(p.toggle_follow, find(False))
    check("Follow, then Previous: the last match", got == (2995, 1, True), (got, p.chunks))
    with open(log, "a") as out:
      out.write("one line more\n")
    check("…and what comes", await until(lambda: p.lines[-2] == "one line more"), (p.lines[-2][:12], p.state.text))
  from test_pages import simulate
  simulate(core, scenario)


def test_another_word_while_a_match_is_on_its_way(check, core, small, tmp_path, monkeypatch):
  """The part with a match far below takes a second and longer to read over a slow connection. Another word looked for meanwhile is looked for,
  from what is shown, and so is the same one the other way (Previous): that press did nothing, and the first word's match below came. A press that
  waits for a file to be there is for the word it was pressed with, whatever is typed since"""
  from slurp import files
  log = tmp_path / "words.log"
  words = {10: "alpha", 20: "bravo", 40: "charlie", 50: "charlie", 1500: "alpha", 2000: "bravo", 2500: "charlie"}
  log.write_text("".join(f"line {i:06d} {words.get(i, 'x' * 5)} " + "." * 80 + "\n" for i in range(1, N + 1)))
  local_tab(core)
  part_at, answers = files.part_at, threading.Event()
  monkeypatch.setattr(files, "part_at", lambda *a: (answers.wait(5), part_at(*a))[1])
  async def scenario(user, server):
    panel, p = await opened(user, str(log))
    async def pressed(*words, back=0):
      """Each word and Enter (then Previous, so many times), before what is far away is there -> the line of the match that is shown then, and in the end"""
      with p.box:
        for k, word in enumerate((*words, *[words[-1]] * back)):
          p.search_field.set_value(word)
          p.find(k < len(words))
          await until(lambda: p.going or not p.searching)
      line = p.mark and numbers(p, p.mark[0])[1]
      answers.set()
      await until(lambda: not p.reading and not p.scheduler.running("load"))
      await asyncio.sleep(0.2)
      answers.clear()
      view(p, *((p.mark[0] - 5, p.mark[0] + 20) if p.mark else (0, 30)))
      return line, p.mark and numbers(p, p.mark[0])[1]
    p.search_field.set_value("alpha")
    with p.box:
      p.find(True)
    p.search_field.set_value("bra")
    answers.set()
    ok = await until(lambda: p.mark is not None)
    check("looked for before the file is there, and typed on: the word it was pressed with", ok and numbers(p, p.mark[0])[1] == 10, p.mark)
    answers.clear()
    view(p, 0, 30, at_top=True)
    got = await pressed("alpha", "bravo")
    check("the next match is on its way, and another word: that one, at once", got == (20, 20), got)
    got = await pressed("bravo", "bravo")
    check("the same word pressed again: its match, that is on its way", got == (20, 2000), got)
    answers.set()
    with p.box:
      p.top()
    await until(lambda: p.start_pos == 0 and not p.reading)
    view(p, 0, 30, at_top=True)
    answers.clear()
    got = await pressed("charlie", "charlie", "charlie", back=1)
    check("Next, and its match is on its way: Previous goes back from the one shown", got == (40, 40), got)
  from test_pages import simulate
  simulate(core, scenario)


def test_from_what_is_in_sight_at_an_end(check, core, small, tmp_path, monkeypatch):
  """Next right after Bottom looks from the first line in sight there, Previous right after Top from the last one, also when the browser has not
  said yet which these are (over a slow connection), or when the log is not there yet. They looked from the end itself: a word in the last lines
  was not found, or the end was left for a match at the start"""
  from slurp import files
  log = tmp_path / "words.log"
  log.write_text("".join(f"line {i:06d} " + ("needle" if i in (5, 390) else "") + "\n" for i in range(1, 401)))
  local_tab(core)
  part_at, answers = files.part_at, threading.Event()
  monkeypatch.setattr(files, "part_at", lambda *a: (answers.wait(5), part_at(*a))[1])
  async def scenario(user, server):
    panel, p = await opened(user, str(log), at_end=True)
    line = lambda: numbers(p, p.mark[0])[1] if p.mark else None
    p.search_field.set_value("needle")
    with p.box:
      p.find(True)
      answers.set()
      await until(lambda: p.file_size is not None and not p.reading)
      view(p, 370, 400, at_end=True)
      check("looked for before the log is there, which opens at its end: the match in sight there", line() == 390, p.mark)
      p.top()
      p.find(False)
      view(p, 0, 30, at_top=True)
      check("Top, and Previous at once: the one in sight", line() == 5, p.mark)
      p.bottom()
      p.find(True)
      emit(p.area, "view", {"gen": p.seq - 1, "top": 0, "bottom": 30, "at_top": True, "at_end": False})
      check("(what the browser says of before does not count)", line() is None, p.mark)
      view(p, 370, 400, at_end=True)
      check("Bottom, and Next at once: the one in sight", line() == 390, p.mark)
      p.bottom()
      p.find(True)
      p.top()
      view(p, 0, 30, at_top=True)
      check("Bottom, Next, Top: the top", (line(), p.where) == (None, "top"), (p.mark, p.where))
  from test_pages import simulate
  simulate(core, scenario)


def test_after_a_read_that_failed(check, core, small, tmp_path, monkeypatch):
  """The cluster did not answer (a laptop that slept): what went wrong stands in place of the text. Once it answers again Bottom, Top and Previous
  read the file; they did nothing. A search that got no answer is said to have failed, not that the word is not there"""
  from slurp import files
  log = a_log(tmp_path / "big.log", needle=2345)
  local_tab(core)
  part_at, run_cmd, gone = files.part_at, files.run_cmd, []
  def no_part(*a):
    if gone:
      raise OSError("no answer from box within 60 s")
    return part_at(*a)
  monkeypatch.setattr(files, "part_at", no_part)
  monkeypatch.setattr(files, "run_cmd", lambda cmd, **how: subprocess.CompletedProcess(cmd, 255, "", "no answer from box within 600 s") if gone else run_cmd(cmd, **how))
  async def scenario(user, server):
    panel, p = await opened(user, log)
    await until(lambda: p.file_size is not None and not p.reading)
    p.search_field.set_value("needle")
    with p.box:
      p.goto_field.set_value("1")
      for what, does, line in (("Bottom", p.bottom, N), ("Top", p.top, 1), ("Go to 1", p.goto, 1), ("Previous", lambda: p.find(False), 2345)):
        gone.append(1)
        p.reload()
        failed = await until(lambda: p.lines[0].startswith("cannot read") and not p.reading)
        gone.clear()
        does()
        ok = await until(lambda: p.file_size is not None and p.first_line is not None and not p.reading and not p.searching)
        row = p.mark[0] if p.mark else 0 if p.where == "top" else len(p.lines) - 2
        check(f"it could not be read, and then {what}: that", failed and ok and numbers(p, row) == (line, line), (p.where, p.mark, p.lines[:1]))
      p.top()
      await until(lambda: p.start_pos == 0 and not p.reading)
      gone.append(1)
      p.find(True)
      await user.should_see("searching the file failed: no answer from box within 600 s")
      await user.should_not_see("not found")
      check("…and the text stays, nothing is searched any more", p.lines[0].startswith("line 000001") and "reading" not in p.state.text, (p.lines[:1], p.state.text))
      p.reload()
      await until(lambda: p.lines[0].startswith("cannot read") and not p.reading)
      p.find(True)
      ok = await until(lambda: not p.reading)
      check("it still cannot be read: that is said, once", ok and p.lines[0].startswith("cannot read") and not p.going, p.lines[:1])
  from test_pages import simulate
  simulate(core, scenario)


def test_much_written_at_once_to_a_followed_log(check, core, tmp_path, monkeypatch):
  """More than one read brings, while another subtab was shown (or a phone was locked): the end is shown, if it was in sight. The
  view stood where the first read ended, and nothing more came: that was not the end"""
  from slurp import files
  log = tmp_path / "loud.out"
  a_log(log, n=2000)
  local_tab(core)
  counted, count = [], files.lines_before
  monkeypatch.setattr(files, "lines_before", lambda path, offset, since=0: counted.append(since) or count(path, offset, since))
  async def scenario(user, server):
    panel, p = await opened(user, str(log), follow=True, at_end=True)
    await until(lambda: p.file_size is not None and not p.reading)
    n = 2000
    async def much(end=lambda: not p.head_only):
      nonlocal n
      panel.show_subtab("jobs")
      before = p.file_pos
      with open(log, "a") as out:
        out.write("".join(f"line {i:06d} " + "x" * 7 + "." * 80 + "\n" for i in range(n + 1, n + 25001))) # (2.5 MB)
      n += 25000
      panel.show_subtab(f"path {log}")
      return await until(lambda: p.file_pos > before and end())
    view(p, len(p.lines) - 30, len(p.lines) - 1, at_end=True)
    size = p.file_pos
    ok = await much()
    check("the end was in sight: it is again, numbered", ok and p.where == "end" and numbers(p, len(p.lines) - 2) == (n, n), numbers(p, len(p.lines) - 2))
    check("…what lies between is counted, not the whole file again", counted == [size], (counted, size))
    with open(log, "a") as out:
      out.write("one line more\n")
    check("…and it is followed on", await until(lambda: p.lines[-2] == "one line more"), p.lines[-2])
    view(p, 100, 130)
    line = p.lines[100]
    ok = await much(lambda: p.head_only)
    check("one reads further up: that stays, and the rest comes when one gets there", ok and p.lines[100] == line, (p.chunks, p.lines[100][:12]))
  from test_pages import simulate
  simulate(core, scenario)


def test_follow_after_much_was_written(check, core, tmp_path):
  """A job's output is opened, more than one read brings is written to it, then one presses Follow: its end is in sight, and what comes. The
  view stood where the first read ended, and the button said Stop following"""
  log = tmp_path / "later.out"
  a_log(log, n=100)
  local_tab(core)
  async def scenario(user, server):
    panel, p = await opened(user, str(log))
    await until(lambda: p.file_size is not None and not p.reading)
    view(p, 0, 30, at_top=True)
    with open(log, "a") as out:
      out.write("".join(f"line {i:06d} " + "x" * 7 + "." * 80 + "\n" for i in range(101, 25101))) # (2.5 MB)
    p.toggle_follow()
    ok = await until(lambda: p.file_pos == log.stat().st_size and p.first_line is not None and not p.reading)
    check("Follow: its end, numbered", ok and p.where == "end" and numbers(p, len(p.lines) - 2) == (25100, 25100), (p.chunks, p.where, p.lines[-2][:12]))
    with open(log, "a") as out:
      out.write("one line more\n")
    check("…and what comes", await until(lambda: p.lines[-2] == "one line more"), p.lines[-2][:12])
  from test_pages import simulate
  simulate(core, scenario)


def test_to_the_end_while_it_is_read(check, core, tmp_path, monkeypatch):
  """One reads further up in a followed log, more than one read brings is written to it, and one presses Bottom while that is read: its end
  is in sight, and what comes. The view stood where the first read ended, and nothing more came, as long as one did not scroll"""
  from slurp.web import pager
  log = tmp_path / "loud.out"
  a_log(log, n=2000)
  local_tab(core)
  fs_read, asked, answers = pager.remote.fs_read, [], threading.Event()
  monkeypatch.setattr(pager.remote, "fs_read", lambda *a: (asked.append(a), answers.wait(5), fs_read(*a))[2])
  async def scenario(user, server):
    panel, p = await opened(user, str(log), follow=True, at_end=True)
    await until(lambda: p.file_size is not None and not p.reading)
    view(p, 100, 130)
    with open(log, "a") as out:
      out.write("".join(f"line {i:06d} " + "x" * 7 + "." * 80 + "\n" for i in range(2001, 27001))) # (2.5 MB)
    ok = await until(lambda: asked)
    p.bottom()
    answers.set()
    ok = ok and await until(lambda: p.file_pos == log.stat().st_size and p.first_line is not None and not p.reading)
    check("its end is in sight, numbered", ok and p.where == "end" and numbers(p, len(p.lines) - 2) == (27000, 27000), (p.chunks, p.where, p.lines[-2][:12]))
    with open(log, "a") as out:
      out.write("one line more\n")
    check("…and what comes", await until(lambda: p.lines[-2] == "one line more"), p.lines[-2][:12])
  from test_pages import simulate
  simulate(core, scenario)


def test_elsewhere_while_much_is_read(check, core, small, tmp_path, monkeypatch):
  """More than one read brings is written to a followed log, and one has pressed Bottom while it was read: its end is read by itself then.
  Who scrolls up meanwhile stays there (one was at the end again). And it is read too where one was on the way elsewhere as one pressed
  Bottom, to a line or to the part before: the view stood where the first read had ended, and nothing more came, though it was followed"""
  from slurp import files
  from slurp.web import pager
  log = tmp_path / "loud.out"
  a_log(log, n=1000)
  local_tab(core)
  gates, asked = {name: threading.Event() for name in ("look", "read_part", "end", "line")}, []
  def gated(name, work):
    def held(*a, **k):
      gate = name or a[1]
      asked.append(gate)
      gates[gate].wait(5)
      return work(*a, **k)
    return held
  for gate in gates.values():
    gate.set()
  read_part = files.read_part
  monkeypatch.setattr(pager, "TAIL_BYTES", 5000)
  monkeypatch.setattr(pager.remote, "fs_read", gated("look", pager.remote.fs_read))
  monkeypatch.setattr(files, "part_at", gated(None, files.part_at))
  monkeypatch.setattr(files, "read_part", lambda *a, **k: (read_part if gates["read_part"].is_set() else gated("read_part", read_part))(*a, **k))
  async def scenario(user, server):
    panel, p = await opened(user, str(log), follow=True, at_end=True)
    await until(lambda: p.file_size is not None and p.first_line is not None and not p.reading)
    n = 1000
    def write(count):
      nonlocal n
      with open(log, "a") as out:
        out.write("".join(f"line {i:06d} " + "x" * 7 + "." * 80 + "\n" for i in range(n + 1, n + count + 1)))
      n += count
    async def much(*held):
      """One reads further up, 30 kB are written, and a look begins (it waits, as what is held)"""
      p.bottom()
      await until(lambda: not p.reading and p.file_pos == log.stat().st_size and p.first_line is not None)
      view(p, 100, 130)
      asked.clear()
      for name in ("look", *held):
        gates[name].clear()
      write(300)
      return await until(lambda: "look" in asked)
    async def comes():
      for gate in gates.values():
        gate.set()
      ok = await until(lambda: p.file_pos == log.stat().st_size and not p.reading and p.first_line is not None, 3)
      write(1)
      return ok and await until(lambda: numbers(p, len(p.lines) - 2) == (n, n), 3) and p.where == "end"
    ok = await much("end")
    p.bottom()
    gates["look"].set()
    ok = ok and await until(lambda: "end" in asked)
    view(p, 50, 80)
    line = numbers(p, 50)
    gates["end"].set()
    await until(lambda: not p.reading)
    await asyncio.sleep(0.2)
    check("scrolled up while its end is read by itself: one stays there", ok and p.view == (50, 80) and numbers(p, 50) == line, (p.view, numbers(p, 50), line, p.where))
    ok = await much("line")
    p.goto_field.set_value("100")
    p.goto()
    p.bottom()
    gates["look"].set()
    await until(lambda: not p.polling)
    check("to a line far up, then Bottom at once: at its end, and what comes", ok and await comes(), (p.chunks, p.state.text, numbers(p, len(p.lines) - 2), n))
    ok = await much("read_part")
    view(p, 0, 30, at_top=True)
    ok = ok and await until(lambda: "read_part" in asked)
    p.bottom()
    gates["look"].set()
    await until(lambda: not p.polling)
    check("to the part before, then Bottom: the same", ok and await comes(), (p.chunks, p.state.text, numbers(p, len(p.lines) - 2), n))
  from test_pages import simulate
  simulate(core, scenario)


def test_to_the_other_end_while_it_is_read_on(check, core, small, tmp_path, monkeypatch):
  """As much of a file is shown as there may be, one reads on past an end of it, and presses Bottom, Top or Go to before that part is there:
  what goes for it is the part farthest from there. It was the one at which one had come, so that the view was in the middle of the file,
  and a followed log was not followed any more, though it said so"""
  from slurp import files
  log = a_log(tmp_path / "big.log")
  local_tab(core)
  read_part, asked, answers = files.read_part, [], threading.Event()
  answers.set()
  monkeypatch.setattr(files, "read_part", lambda *a, **k: (asked.append(a), answers.wait(5), read_part(*a, **k))[2])
  async def scenario(user, server):
    panel, p = await opened(user, log, follow=True, at_end=True)
    await until(lambda: p.file_size is not None and p.first_line is not None and not p.reading)
    async def read_on(at_top):
      asked.clear()
      seq, rows = p.seq, len(p.lines)
      view(p, 0 if at_top else rows - 30, 30 if at_top else rows - 1, at_top=at_top, at_end=not at_top)
      return await until(lambda: asked and (not answers.is_set() or (p.seq != seq and not p.reading)))
    async def full(at_top):
      """As much is shown as there may be, one is at the end where the next part is read, and that is on its way"""
      while p.file_pos - p.start_pos <= files.WINDOW - files.CHUNK:
        await read_on(at_top)
      answers.clear()
      return await read_on(at_top)
    async def arrives():
      answers.set()
      await until(lambda: not p.reading)
      await asyncio.sleep(0.1)
      row = p.view[0]
      return p.where if isinstance(p.where, str) else numbers(p, row), p.start_pos == 0, p.file_pos == p.file_size
    ok = await full(at_top=True)
    p.bottom()
    got = await arrives()
    check("up through a log, then Bottom: its end is shown", ok and got == ("end", False, True), (got, p.chunks))
    with open(log, "a") as out:
      out.write("one line more\n")
    check("…and what comes", await until(lambda: p.lines[-2] == "one line more", 3), (p.lines[-2][:12], p.state.text))
    p.toggle_follow()
    p.top()
    await until(lambda: p.start_pos == 0 and not p.reading)
    ok = await full(at_top=False)
    p.top()
    got = await arrives()
    check("down through it, then Top: its start is shown", ok and got == ("top", True, False), (got, p.chunks))
    ok = await full(at_top=False)
    p.goto_field.set_value("100")
    p.goto()
    got = await arrives()
    check("…then Go to 100: that line", ok and got == ((100, 100), True, False), (got, p.chunks))
  from test_pages import simulate
  simulate(core, scenario)


def test_at_its_edge_when_a_search_ends(check, core, small, tmp_path, monkeypatch):
  """One scrolls to the end of what is shown while the rest of a big file is searched, or a line far down is looked for that one does not
  want any more: the next part is read, in the first case at once, in the other once that has ended. Nothing was, as the browser says only
  once that one is there: scrolling down did nothing, until one had gone up a bit and down again"""
  from slurp import files
  log = a_log(tmp_path / "big.log")
  local_tab(core)
  answers = threading.Event()
  held = lambda work: lambda *a: (answers.wait(5), work(*a))[1]
  monkeypatch.setattr(files, "grep_offset", held(files.grep_offset))
  monkeypatch.setattr(files, "offset_of_line", held(files.offset_of_line))
  async def scenario(user, server):
    panel, p = await opened(user, log)
    await until(lambda: p.file_size is not None and not p.reading)
    async def to_the_end():
      """One scrolls to the end of what is shown, and what is on its way ends then -> whether the next part comes"""
      rows = len(p.lines)
      view(p, rows - 30, rows - 1, at_end=True)
      await asyncio.sleep(0.2)
      answers.set()
      return await until(lambda: len(p.lines) > rows and not p.reading, 2)
    view(p, 0, 30, at_top=True)
    p.search_field.set_value("no such word")
    with p.box:
      p.find(True)
    ok = await to_the_end()
    await user.should_see("'no such word' not found below")
    check("a word that is not found: the next part comes", ok, (p.chunks, p.state.text))
    answers.clear()
    p.goto_field.set_value("2500")
    p.goto()
    p.top()
    ok = await to_the_end()
    check("a line looked for, then Top: the same", ok and p.start_pos == 0, (p.chunks, p.state.text))
  from test_pages import simulate
  simulate(core, scenario)


def test_up_in_a_log_that_grows_over_a_slow_connection(check, core, small, tmp_path):
  """A log that is written to each second, over a connection that takes longer than that both ways: what the browser says of where one is
  is always of before the last line. At the top of what is shown the part before is read all the same (it never was); at its end it is not,
  as that may be further down by now"""
  log = tmp_path / "busy.out"
  a_log(log, n=1000)
  local_tab(core)
  async def scenario(user, server):
    panel, p = await opened(user, str(log), follow=True, at_end=True)
    await until(lambda: p.file_size is not None and p.first_line is not None and not p.reading)
    async def one_more():
      before = p.seq
      with open(log, "a") as out:
        out.write("one line more\n")
      return await until(lambda: p.seq != before, 3)
    gen, start = p.seq, p.start_pos
    ok = await one_more()
    emit(p.area, "view", {"gen": gen, "top": 0, "bottom": 30, "at_top": True, "at_end": False})
    check("at the top, said before the last line came: the part before is read", ok and await until(lambda: p.start_pos < start and not p.reading, 2), p.chunks)
    gen, start = p.seq - 1, p.start_pos
    emit(p.area, "view", {"gen": gen, "top": 0, "bottom": 30, "at_top": True, "at_end": False})
    await asyncio.sleep(0.3)
    check("…but not what was said before that part came: one is not at the top any more", p.start_pos == start, p.chunks)
  from test_pages import simulate
  simulate(core, scenario)


def test_followed_while_it_is_searched(check, core, small, tmp_path, monkeypatch):
  """The rest of a log of many GB is searched, for minutes, while it is followed: what is written comes all the same. Next or Previous
  pressed again does not start the search over, and Bottom gives it up: it ends on the cluster too. The log stood still until the search
  had ended, given up or not, and each press began it anew. So with a line that takes as long to find"""
  from slurp import files
  log = tmp_path / "long.out"
  a_log(log)
  local_tab(core)
  answers, asked = threading.Event(), []
  def held(work):
    def wait(*a):
      asked.append(a[1])
      while not answers.wait(0.05):
        remote.check_cancelled()
      return work(*a)
    return wait
  from slurp.cluster import remote
  monkeypatch.setattr(files, "grep_offset", held(files.grep_offset))
  monkeypatch.setattr(files, "offset_of_line", held(files.offset_of_line))
  async def scenario(user, server):
    panel, p = await opened(user, str(log), follow=True, at_end=True)
    await until(lambda: p.file_size is not None and p.first_line is not None and not p.reading)
    view(p, len(p.lines) - 30, len(p.lines) - 1, at_end=True)
    n = 0
    async def comes():
      nonlocal n
      n += 1
      with open(log, "a") as out:
        out.write(f"more {n}\n")
      return await until(lambda: p.lines[-2] == f"more {n}", 3)
    searches = lambda: p.scheduler.running("search-file")
    p.search_field.set_value("no such word")
    with p.box:
      p.find(False)
      await until(lambda: asked)
      p.find(False)
    ok = await comes()
    check("searched: what is written comes meanwhile", ok and searches() and "reading …" in p.state.text and p.at_end, (p.lines[-2][:12], p.state.text))
    check("Previous pressed again: it goes on, and does not start over", asked == ["no such word"] and len(searches()) == 1, asked)
    p.bottom()
    ok = await until(lambda: not searches(), 1)
    check("Bottom: the search ends", ok and "reading" not in p.state.text, (searches(), p.state.text))
    check("…and what comes is shown", await comes(), p.lines[-2][:12])
    asked.clear()
    p.goto_field.set_value("10")
    p.goto()
    await until(lambda: asked)
    p.bottom()
    ok = await comes()
    check("a line that takes long to find, then Bottom: what comes is shown", ok and "reading" not in p.state.text, (p.lines[-2][:12], p.state.text))
    answers.set()
    await until(lambda: not p.scheduler.running("load"))
    await asyncio.sleep(0.2)
    check("…also once that line is there", p.where == "end" and await comes(), (p.where, p.lines[-2][:12]))
  from test_pages import simulate
  simulate(core, scenario)


def test_a_progress_bar_in_a_followed_log(check, core, tmp_path):
  """A program writes its line anew (\\r): one line, as in a terminal and as in the file read again. Each second's was put after the
  one before, a line that got longer and longer"""
  log = tmp_path / "bar.err"
  log.write_text("start\n")
  local_tab(core)
  async def scenario(user, server):
    panel, p = await opened(user, str(log), follow=True, at_end=True)
    await until(lambda: p.file_size is not None and not p.reading)
    async def shown(text, *lines):
      with open(log, "a") as out:
        out.write(text)
      return await until(lambda: p.lines == ["start", *lines])
    for text, *lines in (("\r  7%|#", "  7%|#"), ("\r  8%|#\r  9%|##", "  9%|##"), (" 2.0 it/s", "  9%|## 2.0 it/s"),
                         ("\r100%|####\n", "100%|####", ""), ("saved\r", "100%|####", "saved"), ("half\r", "100%|####", "half"), ("\n", "100%|####", "half", ""),
                         ("\x1b[32mINFO\x1b[", "100%|####", "half", "INFO"), ("0m ok\n", "100%|####", "half", "INFO ok", "")): # (a colour in two reads)
      ok = await shown(text, *lines)
      check(f"{text!r}", ok, p.lines)
  from test_pages import simulate
  simulate(core, scenario)


def test_a_long_progress_bar(check, core, small, tmp_path):
  """A progress bar of more than the window (an hour of it) is one line of text, which fits its box with the lines after it: the page is
  at its top and at its end then. The part before was read, and more of it, until the end went, then the end again, and so on; and what
  each part had of the bar stood in its line, one after the other"""
  bar = "".join(f"\r{k / 13:6.2f}%|{'#' * 80}" for k in range(1301)) # (115 kB)
  local_tab(core)
  async def scenario(user, server):
    from slurp import files
    async def shown(name, after):
      """200 lines, the bar, so many lines and an error: opened at its end"""
      log = tmp_path / name
      log.write_text("".join(f"line {i:06d}\n" for i in range(1, 201)) + bar + "\n" + "".join(f"after {i}\n" for i in range(after)) + "the error\n")
      panel, p = await opened(user, str(log), at_end=True)
      await until(lambda: p.file_size is not None and not p.reading)
      return p
    async def read_on(p, high, times=20):
      """The browser says what is in sight at the top of the text, as it does after each piece -> how often more was read"""
      for k in range(times):
        seq = p.seq
        view(p, 0, min(len(p.lines) - 1, high), at_top=True, at_end=len(p.lines) <= high)
        if not await until(lambda: p.seq != seq and not p.reading, 0.6):
          return k
      return times
    p = await shown("short.err", 14)
    n = await read_on(p, 30)
    check("all of it is in sight: the window is filled, and no more", n == 3 and p.file_pos == p.file_size and p.file_pos - p.start_pos <= files.WINDOW,
          (n, p.chunks))
    check("…its end is there", p.lines[-2] == "the error" and len(p.lines) == 17 and p.lines[0] == f"100.00%|{'#' * 80}", p.lines)
    p.top()
    await until(lambda: p.start_pos == 0 and not p.reading)
    check("Top: the lines before it", p.lines[0] == "line 000001" and p.where == "top")
    got = []
    for _ in range(8): # (on to its end, as one scrolls)
      seq = p.seq
      view(p, len(p.lines) - 30, len(p.lines) - 1, at_end=True)
      if not await until(lambda: p.seq != seq and not p.reading, 0.6):
        break
      got.append(p.lines[200][:8])
    check("…and on from there: the bar as each part leaves it", got[-1] == "100.00%|" and got[:-1] == sorted(got[:-1]) and p.lines[200] == f"100.00%|{'#' * 80}"
          and p.lines[-2] == "the error", (got, p.lines[200][:120]))
    p = await shown("long.err", 100)
    n = await read_on(p, 30)
    check("more after it than its box has, and one goes up: all of it is shown", n < 20 and p.whole and p.lines[0] == "line 000001" and p.lines[-2] == "the error"
          and p.lines[200] == f"100.00%|{'#' * 80}" and len(p.lines) == 303, (n, p.chunks, len(p.lines), p.lines[200][:120]))
  from test_pages import simulate
  simulate(core, scenario)


def test_lines_that_fill_what_is_shown(check, core, small, tmp_path):
  """Lines so long that what is in sight goes from the first part shown into the last one: once more than the window was shown one of
  the two went, was in sight and read again, the other one went then, and so on for ever (a megabyte each time, with lines of 100 kB)"""
  log = tmp_path / "wide.txt"
  log.write_text("".join(f"line {i:06d} " + "." * 2487 + "\n" for i in range(1, 201))) # (8 of them in a part)
  local_tab(core)
  async def scenario(user, server):
    from slurp import files
    panel, p = await opened(user, str(log))
    await until(lambda: p.file_size is not None and not p.reading)
    async def says(top):
      """The browser says what is in sight: 28 rows from that one -> whether more was read for it"""
      seq, top = p.seq, max(0, top)
      view(p, top, min(top + 27, len(p.lines) - 1), at_top=top <= 1, at_end=top + 27 >= len(p.lines) - 1)
      return await until(lambda: p.seq != seq and not p.reading, 0.6)
    async def rests():
      n = 0
      while n < 6 and await says(p.view[0]):
        n += 1
      return n
    while p.file_pos < 200000: # (to the end of what is shown, again and again)
      await says(len(p.lines) - 28)
    line = numbers(p, p.view[0])
    n = await rests()
    check("nothing is touched: no more is read, and what is in sight stays", n == 0 and numbers(p, p.view[0]) == line, (n, line, numbers(p, p.view[0]), p.chunks))
    while p.file_pos < p.file_size and await says(len(p.lines) - 28):
      pass
    check("on to its end, and a bounded window", numbers(p, len(p.lines) - 2) == (200, 200) and p.file_pos - p.start_pos <= 2 * files.WINDOW, p.chunks)
    while p.start_pos > 0 and await says(0):
      pass
    check("…and back to its start", numbers(p, 0) == (1, 1) and await rests() == 0 and p.file_pos - p.start_pos <= 2 * files.WINDOW, p.chunks)
  from test_pages import simulate
  simulate(core, scenario)


def test_reading_far_up_in_a_followed_log(check, core, small, tmp_path):
  """One has read up, part by part, and reads in the first part shown when lines come: what goes then is the end (it is read
  again when one gets there), not the text one reads"""
  log = tmp_path / "long.out"
  a_log(log, n=2500)
  local_tab(core)
  async def scenario(user, server):
    from slurp import files
    panel, p = await opened(user, str(log), follow=True, at_end=True)
    await until(lambda: p.file_size is not None and p.first_line is not None and not p.reading)
    while p.file_pos - p.start_pos <= files.WINDOW - files.CHUNK: # (up to its top, as often as there is room for one more part)
      before = p.start_pos
      view(p, 0, 30, at_top=True)
      await until(lambda: p.start_pos < before and not p.reading)
    view(p, 20, 50)
    line, n = numbers(p, 20)[1], 2500
    while p.file_pos - p.start_pos <= files.WINDOW and not p.head_only and n < 6000: # (…until all of it is too long)
      size = log.stat().st_size
      with open(log, "a") as out:
        out.write("".join(f"line {i:06d} " + "x" * 7 + "." * 80 + "\n" for i in range(n + 1, n + 101)))
      n += 100
      await until(lambda: p.file_size > size)
    check("what one reads is where it was", numbers(p, 20) == (line, line) and p.view == (20, 50), (numbers(p, 20), line, p.view))
    check("…the end went, and comes when one gets there", p.head_only and p.file_pos < log.stat().st_size, (p.chunks, log.stat().st_size))
    p.bottom()
    ok = await until(lambda: not p.head_only and not p.reading and p.first_line is not None)
    check("Bottom: at its end, followed on", ok and numbers(p, len(p.lines) - 2) == (n, n), numbers(p, len(p.lines) - 2))
  from test_pages import simulate
  simulate(core, scenario)


def test_a_followed_log_written_in_blocks(check, core, small, tmp_path):
  """A program writes in blocks, which seldom end with a line: the window stays bounded all the same (what is shown was one part for as
  long, megabytes of it in the browser). A line longer than the window is one part, and stays when the next one begins: that went at once
  (taken for the end that one who reads far up does without), and the log was not followed any more"""
  log = tmp_path / "blocks.out"
  a_log(log, n=100)
  local_tab(core)
  async def scenario(user, server):
    from slurp import files
    panel, p = await opened(user, str(log), follow=True, at_end=True)
    await until(lambda: p.file_size is not None and not p.reading)
    async def written(text):
      view(p, max(0, len(p.lines) - 30), len(p.lines) - 1, at_end=True)
      with open(log, "a") as out:
        out.write(text)
      ok = await until(lambda: (p.poll(), p.file_pos == log.stat().st_size)[1], 3)
      shown.append((p.file_pos - p.start_pos, len(p.lines)))
      return ok
    lines, shown = [f"line {i:06d} " + "x" * 7 + "." * 80 + "\n" for i in range(101, 2121)], []
    text = "".join(lines)
    ok = all([await written(text[i:i + 14030]) for i in range(0, len(text), 14030)])
    check("the window stays bounded, and has more than a few lines at each step", ok and max(shown)[0] <= files.WINDOW + files.CHUNK
          and min(shown)[1] > 100 and p.start_pos > 0, (max(shown), min(shown), p.chunks))
    check("…followed on, the lines numbered", numbers(p, 0)[0] == numbers(p, 0)[1] and numbers(p, len(p.lines) - 2) == (2120, 2120),
          (numbers(p, 0), numbers(p, len(p.lines) - 2)))
    p.reload()
    await until(lambda: p.first_line is not None and not p.reading)
    ok = all([await written("=" * 14030) for _ in range(8)])
    check("a line that is longer than the window: one part", ok and p.chunks[-1][1] - p.chunks[-1][0] > files.WINDOW, p.chunks)
    first = p.start_pos
    ok = await written("\n") and await written("".join(f"line {i:06d} " + "x" * 7 + "." * 80 + "\n" for i in range(2122, 2132)))
    check("it has ended: a new part, and all of it is still shown (not a few lines alone)", ok and len(p.chunks) > 1 and p.start_pos == first
          and numbers(p, len(p.lines) - 2) == (2131, 2131), (p.chunks, first, p.lines[-2][:12]))
    n = 2131
    for _ in range(3):
      ok = ok and await written("".join(f"line {i:06d} " + "x" * 7 + "." * 80 + "\n" for i in range(n + 1, n + 101)))
      n += 100
    check("…the long part goes once enough follows it", ok and p.file_pos - p.start_pos < files.WINDOW and p.start_pos > 0
          and numbers(p, len(p.lines) - 2) == (n, n), (p.chunks, numbers(p, len(p.lines) - 2)))
  from test_pages import simulate
  simulate(core, scenario)


def test_a_read_that_ends_within_a_line(check, core, small, tmp_path, monkeypatch):
  """A followed log is read up to where the program has written: within a line, now and then in the colour that it begins with. Nothing of
  that line is seen yet, and it was taken for one that has not begun: a part of the file began there, and once one had gone up until that
  part went, and down again, the line was lost and all after it had the number of the line before. So it was, without a colour, where the
  first of more than one read ended"""
  from slurp.web import pager
  local_tab(core)
  async def scenario(user, server):
    async def lines_after(name, begin, *steps):
      """A log of 1500 lines is followed, and more is written to it (steps: up to where; until when; whether one has gone up a bit before).
      Then one goes up until what was read first of it is the most that is shown, and down again -> what is not right then"""
      line = lambda i: f"{begin} line {i:06d} " + "." * (85 - len(begin)) + "\n"
      log = tmp_path / name
      log.write_text("".join(line(i) for i in range(1, 1501)))
      panel, p = await opened(user, str(log), follow=True, at_end=True)
      await until(lambda: p.file_size is not None and p.first_line is not None and not p.reading)
      async def up(done):
        while not done():
          before = p.start_pos
          view(p, 0, 30, at_top=True)
          await until(lambda: p.start_pos < before and not p.reading)
      async def down():
        while p.head_only:
          before = p.file_pos
          view(p, len(p.lines) - 30, len(p.lines) - 1, at_end=True)
          await until(lambda: p.file_pos > before and not p.reading)
      text = "".join(line(i) for i in range(1501, 2001))
      cut = None
      for end, there, gone_up in steps:
        view(p, 10 if gone_up else len(p.lines) - 30, 40 if gone_up else len(p.lines) - 1, at_end=not gone_up)
        with open(log, "a") as out:
          out.write(text[:end])
        text = text[end:]
        if not await until(lambda: there(p, log.stat().st_size)):
          return "not read"
        cut = cut or p.file_pos
      await down()
      await up(lambda: p.file_pos <= cut)
      await down()
      right = clean(log.read_text()).split("\n")[p.first_line - 1:]
      return [(p.first_line + row, shown[:20]) for row, (shown, text) in enumerate(zip_longest(p.lines, right, fillvalue="")) if shown != text]
    all_of_it = lambda p, size: p.file_pos == size
    wrong = await lines_after("colours.out", "\x1b[32mINFO\x1b[0m", (103, all_of_it, False), (None, all_of_it, False))
    check("cut in a line's first colour: each line is there, with its number", not wrong, wrong[:3])
    monkeypatch.setattr(pager, "TAIL_BYTES", 5030)
    wrong = await lines_after("plain.out", "INFO", (None, lambda p, size: p.head_only, True))
    check("the first of more than one read, cut in a line: the same", not wrong, wrong[:3])
  from test_pages import simulate
  simulate(core, scenario)


def test_a_read_that_brings_less_than_its_size_said(check, core, small, tmp_path, monkeypatch):
  """The size of a file and what it has are asked for one after the other: a log may be cut in between (a job that is requeued), and on a
  network disk the size may be ahead. Its end is where the read ended: it was taken for one that is not shown, and the log not followed
  any more"""
  from slurp.cluster import remote
  log = tmp_path / "job.out"
  a_log(log, n=100)
  local_tab(core)
  getsize = remote.fs_getsize
  async def scenario(user, server):
    from slurp import files
    async def comes(line, how="a"):
      with open(log, how) as out:
        out.write(line + "\n")
      return await until(lambda: line in p.lines, 4)
    panel, p = await opened(user, str(log), follow=True, at_end=True)
    await until(lambda: p.file_size is not None and not p.reading)
    ahead = []
    monkeypatch.setattr(remote, "fs_getsize", lambda path: ahead.append(path) or getsize(path) + 50)
    await until(lambda: ahead)
    monkeypatch.setattr(remote, "fs_getsize", getsize)
    check("its size was ahead once: what is written then comes", await comes("after that"), (p.file_pos, p.file_size))
    cut = []
    def cut_then(path):
      size = getsize(path)
      if not cut and size > p.file_pos:
        cut.append(open(path, "w").close())
      return size
    monkeypatch.setattr(remote, "fs_getsize", cut_then)
    with open(log, "a") as out:
      out.write("the last line of the first run\n")
    ok = await until(lambda: cut)
    check("cut between the two: what the next run writes comes", ok and await comes("the next run"), (p.file_pos, p.file_size, p.lines[-3:]))
    monkeypatch.setattr(remote, "fs_getsize", getsize)
    monkeypatch.setattr(files, "fs_getsize", lambda path: getsize(path) + 50)
    p.reload()
    await until(lambda: not p.reading)
    check("ahead when it is loaded: what is written then comes", await comes("one line more"), (p.file_pos, p.file_size))
    monkeypatch.setattr(files, "fs_getsize", getsize)
    big = a_log(tmp_path / "big.log")
    panel, p = await opened(user, big)
    await until(lambda: p.file_size is not None and not p.reading)
    os.truncate(big, p.file_pos)
    reads, read_part = [], files.read_part
    monkeypatch.setattr(files, "read_part", lambda *a, **k: reads.append(a[1:3]) or read_part(*a, **k))
    for _ in range(6): # (the browser says that one is at the end, after each piece)
      seq = p.seq
      view(p, len(p.lines) - 30, len(p.lines) - 1, at_end=True)
      await until(lambda: p.seq != seq and not p.reading, 0.3)
    check("cut where the part shown ends: its end, looked for once (it was read again without end)", len(reads) == 1 and p.whole and len(p.chunks) == 1,
          (reads, p.chunks, p.file_size))
  from test_pages import simulate
  simulate(core, scenario)


def test_followed_after_it_was_opened_at_its_top(check, core, tmp_path):
  """Loaded again (on a phone: pulled) it shows its end, as it is followed: it went to its top, and what was written then was not seen"""
  log = a_log(tmp_path / "job.out", n=300)
  local_tab(core)
  async def scenario(user, server):
    panel, p = await opened(user, log)
    done = lambda: p.file_size is not None and not p.reading
    ok = await until(done)
    where = []
    send_all = p.send_all
    p.send_all = lambda shown: where.append(shown) or send_all(shown)
    p.reload()
    ok = ok and await until(lambda: where and done())
    check("a file: at its top, also once it is loaded again", ok and where == ["top"], where)
    p.toggle_follow()
    p.reload()
    ok = await until(lambda: len(where) == 2 and done())
    check("…followed: at its end", ok and where[1:] == ["end"] and p.state.text == "following", (where, p.state.text))
  from test_pages import simulate
  simulate(core, scenario)


def test_a_log_that_is_gone(check, core, small, tmp_path, monkeypatch):
  """What went wrong stands there with the number 1, not that of the part shown before: a finger could not pull it down to read the log
  again (the page takes it for a part with lines above it), and a phone shows no button for that"""
  log = a_log(tmp_path / "job.out")
  local_tab(core)
  async def scenario(user, server):
    panel, p = await opened(user, log, at_end=True)
    ok = await until(lambda: p.file_size is not None and p.first_line is not None and not p.reading)
    check("the end of a long log", ok and p.first_line > 1, p.first_line)
    sent = []
    p.area.load = lambda text, first, *how, load=p.area.load: sent.append(first) or load(text, first, *how)
    os.rename(log, f"{log}.old")
    p.reload()
    ok = await until(lambda: p.file_size is None and not p.reading)
    check("gone: said, on line 1", ok and p.lines[0].startswith("cannot read") and sent == [1], (p.lines[:1], sent))
    os.rename(f"{log}.old", log)
    p.reload()
    ok = await until(lambda: p.file_size is not None and p.first_line is not None and not p.reading)
    check("…back: its end", ok and numbers(p, len(p.lines) - 2) == (N, N), numbers(p, len(p.lines) - 2))
    p.toggle_follow()
    os.rename(log, f"{log}.old")
    p.reload()
    ok = await until(lambda: p.file_size is None and not p.reading)
    with open(f"{log}.old", "a") as f:
      f.write("the last line\n")
    os.rename(f"{log}.old", log)
    ok = ok and await until(lambda: p.lines[-2:] == ["the last line", ""])
    check("followed, gone and back: by itself (that it cannot be read stayed there)", ok and p.following, (p.state.text, p.lines[-2:]))
    from slurp import files
    asked = []
    def may_not(path, *part):
      asked.append(path)
      raise PermissionError(13, "Permission denied", path)
    with monkeypatch.context() as m:
      m.setattr(files, "fs_read", may_not)
      open(log, "w").close()
      p.reload()
      ok = await until(lambda: p.file_size is None and not p.reading and asked)
      asked.clear()
      await asyncio.sleep(2.5)
      check("one that may not be read, with nothing in it: it is not read again each second", ok and p.following and not asked, (p.lines[:1], asked))
  from test_pages import simulate
  simulate(core, scenario)


def test_a_path_in_it_and_the_browser_asking(check, core, tmp_path):
  (tmp_path / "run").mkdir()
  (tmp_path / "run" / "result.txt").write_text("42\n")
  (tmp_path / "run" / "model.pt").write_text("weights\n")
  out = tmp_path / "slurm-1.out"
  out.write_text("starting\nwrote run/result.txt (ok)\ndone\n🚀🚀🚀🚀🚀 saved to run/model.pt now\n")
  local_tab(core)
  async def scenario(user, server):
    panel, p = await opened(user, str(out))
    await until(lambda: p.file_size is not None and not p.reading)
    seq = p.seq
    emit(p.area, "ready", {})
    check("the browser (re)made the text: all of it sent again", p.seq == seq + 1)
    emit(p.area, "word", {"line": p.lines[1], "col": 1}) # (on "wrote": no such file)
    emit(p.area, "word", {"line": p.lines[1], "col": 10}) # (in run/result.txt: relative to the file's directory)
    key = f"path {tmp_path}/run/result.txt"
    ok = await until(lambda: key in panel.views and panel.views[key][2] is not None)
    check("a click on a path in it: opened (relative to the file's directory), in its own subtab; a word that is no "
          "path: nothing", ok and len(panel.views) == 2 and panel.views[key][2].lines[0] == "42", list(panel.views))
    p.search_field.set_value("MODEL")
    with p.box:
      p.find(True)
    check("a word after five emoji (two for a browser, one here): it is marked where the browser has it", p.where == {"row": 3, "col": 24, "len": 5}
          and p.mark == (3, 19, 5), (p.where, p.mark))
    emit(p.area, "word", {"line": p.lines[3], "col": 31}) # (on its last letter)
    key = f"path {tmp_path}/run/model.pt"
    check("…and a click on it opens it", await until(lambda: key in panel.views), list(panel.views))
  from test_pages import simulate
  simulate(core, scenario)
