"""clean() (escape sequences out, lines overwritten with \\r: their last state) takes linear time: a file of one long
line (a JSON written without indent) held the UI's loop for minutes, the web UI's for every browser"""
import time

from slurp.jobnodes import clean


def test_clean_is_linear(check):
  long = "x" * (1 << 20) # (a part of a file the pager reads: 1 MiB, one line)
  started = time.monotonic()
  out = clean(long)
  took = time.monotonic() - started
  check("1 MiB of one line: at once", out == long and took < 0.5, took)
  osc = "\x1b]0;" * 20000 + "y"
  started = time.monotonic()
  clean(osc)
  check("many OSCs without their end: at once", time.monotonic() - started < 0.5)
  started = time.monotonic()
  clean("\r" * (1 << 20) + "x" + "\r\r\n" * 1000)
  check("a megabyte of \\r: at once", time.monotonic() - started < 0.5)

def test_clean_as_before(check):
  cases = {"abc\rdef\rghi\n": "ghi\n", "a\r\nb\n": "a\nb\n", "one\ntwo\rTWO\nthree": "one\nTWO\nthree",
           "\x1b[1;31mred\x1b[0m": "red", "\x1b]0;title\x07text": "text", "progress 10%\rprogress 20%\r": "",
           "keep\r": "", "no escapes here": "no escapes here",
           "one\r\r\ntwo\r\r\r\n": "one\ntwo\n", "7%\r8%\r\r\n": "8%\n", # (a terminal in a terminal; a \r stayed in each line)
           "\x1b]0;cut\none\x07\ntwo": "\x1b]0;cut\none\x07\ntwo", # (no title has a line's end: the pager counts them)
           "page 1\n\fpage 2\v\x85\u2028.\n": "page 1\n page 2   .\n"} # (what the terminal's text area takes for a line's end: no other line)
  got = {k: clean(k) for k in cases}
  check("the same texts as before", got == cases, {k: v for k, v in got.items() if v != cases[k]})
