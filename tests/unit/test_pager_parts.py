"""What both frontends' pagers share (slurp/files.py): the part of a large file a jump reads (its start, its end, a
byte, a line, a percentage: whole lines, never the whole file), a search in the text shown, the status line"""
from slurp import files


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
