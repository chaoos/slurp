"""What both frontends' pagers share (slurp/files.py): the part of a large file a jump reads (its start, its end, a
byte, a line, a percentage: whole lines, never the whole file), a search in the text shown, the status line"""
import random
import re
import subprocess

import pytest

from slurp import files
from slurp.jobnodes import clean


def a_log(tmp_path, monkeypatch, n=3000):
  path = tmp_path / "big.log"
  path.write_text("".join(f"line {i:06d} " + "." * 87 + "\n" for i in range(1, n + 1))) # (100 bytes a line)
  monkeypatch.setattr(files, "CHUNK", 20000) # (a part: 200 lines)
  return str(path)


def test_part_at(check, tmp_path, monkeypatch):
  path = a_log(tmp_path, monkeypatch)
  size, start, end, data, at = files.part_at(path, "top")
  check("top: the first part, from the start", (size, start, end, at) == (300000, 0, 20000, None) and data.startswith(b"line 000001"),
        (size, start, end, at))
  size, start, end, data, at = files.part_at(path, "end")
  check("end: the last part, up to the end", (start, end) == (280000, 300000) and data.endswith(b"." * 87 + b"\n"), (start, end))
  size, start, end, data, at = files.part_at(path, "line", 1500)
  check("a line: the part around it, whole lines, where it starts", at == 149900 and start < at < end and start % 100 == 0
        and data[at - start:].startswith(b"line 001500"), (start, end, at))
  size, start, end, data, at = files.part_at(path, "percent", 50)
  check("a percentage: there", at == 150000 and start <= at < end, (start, end, at))
  size, start, end, data, at = files.part_at(path, "offset", 299950)
  check("near the end: the last part", end == size and at == 299950, (start, end, at))
  try:
    files.part_at(str(tmp_path / "gone"), "top")
    check("a file that is not there: OSError", False)
  except OSError:
    check("a file that is not there: OSError", True)


def test_a_search_in_a_file_that_is_not_all_text(check, tmp_path, monkeypatch):
  """A line with a byte that is not UTF-8 (a ° of a program that writes Latin-1), and what is behind zero bytes (a log emptied while its job
  writes on), are found as they are in the text shown; grep took such a file for a binary one, and slurp said that the word was not found"""
  monkeypatch.setenv("LC_ALL", "C.UTF-8")
  lines = [f"line {i:06d}\n".encode() for i in range(1, 1001)] # (12 bytes each)
  lines[499] = b"at 21 \xb0C needle\n"
  path = tmp_path / "latin.out"
  path.write_bytes(b"".join(lines))
  check("a byte of Latin-1 in the line: found, forward and back", [files.grep_offset(str(path), "Needle", 24, True),
        files.grep_offset(str(path), "Needle", 9000, False)] == [499 * 12, 499 * 12])
  lines[499], lines[299], lines[4] = b"a needle\n", b"\0" * 60 + b"\n", b"a needle\n"
  path.write_bytes(b"".join(lines))
  at = b"".join(lines[:499])
  check("zero bytes before it: found too, and so the last one before a place", [files.grep_offset(str(path), "needle", 100, True),
        files.grep_offset(str(path), "needle", len(at) + 200, False)] == [len(at)] * 2)
  check("a word that is not there: none", files.grep_offset(str(path), "nowhere", 0, True) is None and files.grep_offset(str(path), "nowhere", 9000, False) is None)


def test_a_search_in_a_file_with_a_big_hole(check, tmp_path, monkeypatch):
  """A log of 200 MB that was emptied while its job wrote on: all before its place is zero bytes, a line of 200 MB to grep, which keeps it in its memory
  (a login node stops who takes too much of it). Here it has 100 MB"""
  path = tmp_path / "emptied.out"
  with open(path, "wb") as f:
    f.write(b"a needle\n")
    f.truncate(200_000_000)
    f.seek(200_000_000)
    f.write(b"step 1\na needle\n" + b"step 2\n" * 3)
  run = files.run_cmd
  monkeypatch.setattr(files, "run_cmd", lambda cmd, **k: run(["sh", "-c", 'ulimit -v 100000 2>/dev/null; exec "$@"', "sh", *cmd], **k))
  got = [files.grep_offset(str(path), "needle", 20, True), files.grep_offset(str(path), "needle", 200_000_005, False)]
  check("found behind it, and before it", got == [200_000_007, 0], got)


def test_the_words_of_a_search(check, tmp_path):
  """A word is looked for as it is typed, whatever a pattern makes of its signs, also where a colour begins or ends within it (a compiler's message)"""
  path = tmp_path / "make.log"
  words = ["a.b*c", "[100%]", "x{2}", "(a|b)", "^top$", "c:\\new", "+?", "'\"$(date)\"'", "-e", "schön", "漢字", "[/scratch/run1]"]
  path.write_text("".join(f"step {i} {word} done\n" for i, word in enumerate(words)) + "\x1b[01;31m\x1b[Kerror: \x1b[m\x1b[Kno such file\n")
  text = path.read_bytes()
  for i, word in enumerate(words):
    at = text.index(f"step {i} ".encode())
    got = [files.grep_offset(str(path), word, 0, True), files.grep_offset(str(path), word, len(text), False)]
    check(f"{word} is found where it is", got == [at, at], (got, at))
  at = text.index(b"\x1b[01;31m")
  check("…and so is a word with a colour's code in it", [files.grep_offset(str(path), word, 0, True) for word in ("error: no such", "OR: NO")] == [at, at])
  check("no other word is", [files.grep_offset(str(path), word, 0, True) for word in ("aXbbc", "xx", "error:no", "top$x")] == [None] * 4)


def test_the_pattern_of_a_search_is_a_fast_one(check, monkeypatch):
  """It names the letters that end a colour's code one by one: with a range of them ([A-Za-z]) grep takes ten times as long where the session has
  UTF-8 and many lines have the word (2.6 s in place of 0.25 for 150 MB)"""
  asked = []
  monkeypatch.setattr(files, "run_cmd", lambda cmd, **how: asked.append(cmd[-1]) or subprocess.CompletedProcess(cmd, 1, "", ""))
  files.grep_offset("/run.out", "step", 0, True)
  check("no range but that of the digits", asked and re.findall(r"\w-\w", asked[0]) == ["0-9"] * 3, asked)


def test_a_search_in_a_file_that_is_gone(check, tmp_path):
  """It says so (it said that the word was not found)"""
  for forward in (True, False):
    with pytest.raises(OSError, match="cannot read .*/gone.log"):
      files.grep_offset(str(tmp_path / "gone.log"), "needle", 100, forward)


def test_a_file_read_bit_by_bit(check):
  """What is read next of a followed file goes on with its last line, or writes it anew (a progress bar)"""
  decoder = files.Decoder()
  got = [decoder.decode(part) for part in (b"one\r", b"\ntwo \xc3", b"\xa4\n 7%\r", b" 8%\r", b" 9%\r\r", b"\n")]
  check("a \\r\\n and a character that are split between two reads come whole", got[:3] == ["one", "\r\ntwo ", "ä\n 7%"], got)
  check("…a \\r at the end comes with what follows it", got[3:] == ["\r 8%", "\r 9%", "\r\r\n"], got)
  check("which of them write the line before anew", [files.rewrites(text) for text in got] == [False, False, False, True, True, False],
        [files.rewrites(text) for text in got])
  check("…not one that ends that line first", not files.rewrites("the end of it\n 7%\r 8%") and files.rewrites("it goes on\r 7%\n"))
  decoder = files.Decoder()
  got = [decoder.decode(part) for part in (b"\x1b[32mINFO\x1b[", b"0m 1\nERROR \x1b", b"[31mred\r\x1b[0m", b"\r\n\x1b]0;tit", b"le\x07end")]
  check("a colour that is split comes whole, also after a \\r", [clean(text) for text in got] == ["INFO", " 1\nERROR ", "red", "\n", "end"]
        and not any(files.rewrites(text) for text in got), got)
  decoder, got = files.Decoder(), []
  for part in (b"one\n", b"\x1b[3", b"2mtwo\n", b"\xe6\xbc", b"", b"\xa2\n"):
    got.append((decoder.decode(part), decoder.whole))
  check("whether what was read ends with a line's end: not within the colour, or the character, that a line begins with", [whole for _, whole in got]
        == [True, False, True, False, False, True] and [text for text, _ in got] == ["one\n", "", "\x1b[32mtwo\n", "", "", "漢\n"], got)


def test_in_pieces_as_a_whole(check):
  """However a file is cut into reads, its text is what it is when it is read at once (random texts, the same each time)"""
  rnd = random.Random(1)
  words = [b"\x1b[32m", b"\x1b[0m", b"abc", b"\r", b"\n", b"\r\n", b"\r\r\n", "ä漢".encode(), b"\x1b]0;title\x07", b" 45%|###", b"\x1b[1;31m"]
  wrong = []
  for _ in range(2000):
    data = b"".join(rnd.choice(words) for _ in range(rnd.randint(1, 14)))
    cuts = sorted(rnd.randint(0, len(data)) for _ in range(rnd.randint(0, 5)))
    decoder, lines = files.Decoder(), [""]
    for a, z in zip([0, *cuts], [*cuts, len(data)]): # (as a pager puts what it reads after what it shows)
      text = decoder.decode(data[a:z])
      first, *rest = clean(text).split("\n")
      lines[-1:] = [first if files.rewrites(text) else lines[-1] + first, *rest]
    if lines != clean(files.Decoder().decode(data)).split("\n"):
      wrong.append((data, cuts, lines))
  check("the same text", not wrong, wrong[:2])


def test_part_before(check):
  """The part before the one shown, its last line the beginning of the first one shown: not seen where that is written anew"""
  bar = b"one\n 1%\r 2%"
  got = [files.part_before(b"one\ntwo", False), files.part_before(b"one\ntwo", True), files.part_before(bar, False), files.part_before(bar, True)]
  check("the line goes on; it is written anew; the same with a progress bar", got == [("one\ntwo", False), ("one\n", False), ("one\n 2%", False), ("one\n", False)], got)
  got = [files.part_before(b" 1%\r 2%", False), files.part_before(b" 1%\r 2%", True), files.part_before(b" 1%", True), files.part_before(b" 1%\r 2%\nend", True)]
  check("…without a line's end: what is before that one is not seen either", got == [(" 2%", True), ("", True), ("", True), (" 2%\n", True)], got)


def test_too_long(check, monkeypatch):
  """What is shown is cut to the window only where it is that much text too"""
  monkeypatch.setattr(files, "WINDOW", 80000)
  parts = [[k * 20000, (k + 1) * 20000, 200] for k in range(5)]
  lines = ["." * 99] * 1000
  got = [files.too_long(parts, lines), files.too_long(parts[:4], lines[:800]), files.too_long([[0, 100000, 1000]], lines), files.too_long(parts, lines[:100])]
  check("five parts of 200 lines; four; one long part; five that are 100 lines (a progress bar)", got == [True, False, False, False], got)


def test_lines_before(check, tmp_path, monkeypatch):
  path = a_log(tmp_path, monkeypatch)
  check("the lines before a byte", files.lines_before(path, 150000) == 1500, files.lines_before(path, 150000))
  got = [files.lines_before(path, 150000, since=since) for since in (100000, 100050, 150000)]
  check("…only those that end after another one", got == [500, 500, 0], got)


def test_find_in(check):
  lines = ["alpha", "beta Needle", "gamma", "needle and needle", ""]
  get = lines.__getitem__
  check("forward from the start: the first match", files.find_in(get, 5, 0, 0, "needle", True, False) == (1, 5))
  check("forward after a match: the next one", files.find_in(get, 5, 1, 11, "needle", True, False) == (3, 0))
  check("…and in the same line", files.find_in(get, 5, 3, 6, "needle", True, False) == (3, 11))
  check("past the end shown: none (the rest of the file is searched on the cluster)",
        files.find_in(get, 5, 3, 17, "needle", True, False) is None)
  check("around (the whole file shown): from the start again", files.find_in(get, 5, 3, 17, "needle", True, True) == (1, 5))
  check("backward: the one before", files.find_in(get, 5, 3, 11, "needle", False, False) == (3, 0))
  check("backward past the top shown: none", files.find_in(get, 5, 1, 5, "needle", False, False) is None)


def test_pager_status(check):
  head, parts = files.pager_status("/w/big.log", 6_000_000, False, 30001, 10001, 3_000_000, 4_000_000, False, False, True, None, False)
  check("a part of a file: its path and size, the lines and the share shown, following", head == "/w/big.log  6.0 MB"
        and parts == ["showing lines 30,001–40,000, 50%–67% of it (scrolling reads on; g / G: start / end, :: a line or %)",
                      "following"], (head, parts))
  hints = {"window": "", "not following": "not following", "rerun": ""}
  head, parts = files.pager_status("/w/big.log", None, False, None, 1, 0, 0, True, True, False, None, False, hints)
  check("loading, reading; the web's words (no keys)", head == "/w/big.log · loading …" and parts == ["reading …", "not following"],
        (head, parts))
  head, parts = files.pager_status(None, None, False, 1, 3, 0, 0, True, False, False, lambda: "", True)
  check("a text run again: no head, watching", head == "" and parts == ["watching every 5 s"], (head, parts))
  head, parts = files.pager_status(None, None, False, 1, 3, 0, 0, True, False, False, lambda: "", False, hints)
  check("…not watching, without a hint: nothing", parts == [], parts)


def test_the_part_before_a_long_line(check, tmp_path, monkeypatch):
  """Reading the part before the one shown when a line longer than a part crosses their border: the part up to it,
  whole (it was cut at its last line end: the text between went missing)"""
  from slurp import files
  monkeypatch.setattr(files, "CHUNK", 2000)
  data = b"short\n" + b"B" * 5000 + b"\nend\n"
  path = tmp_path / "f"
  path.write_bytes(data)
  end = 3000 # (where the part shown starts: inside the long line)
  start, got_end, got = files.read_part(str(path), max(0, end - files.CHUNK), end, end)
  check("up to the part shown, whole", got_end == end and data[start:end] == got and got.endswith(b"B" * 100), (start, got_end))

def test_the_search_wraps_backward(check):
  """Previous, the whole file shown: from the start round to the end"""
  from slurp.files import find_in
  lines = ["a", "b", "c needle", "d", "e"]
  check("before the first match: round to the last one", find_in(lambda i: lines[i], 5, 1, 0, "needle", False, True) == (2, 2),
        find_in(lambda i: lines[i], 5, 1, 0, "needle", False, True))
  check("…not round when only a part is shown", find_in(lambda i: lines[i], 5, 1, 0, "needle", False, False) is None)

def test_submit_with_the_scripts_own_range(check):
  """Submit with the range the script has (#SBATCH --array): no --array option added"""
  from slurp.scriptview import submit_array
  args, _ = submit_array(None, "/w/a.sh", "0-9", "0-9", True)
  check("the command as it is", args == ["sbatch", "/w/a.sh"], args)
