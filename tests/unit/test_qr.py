"""QR codes (links/qr.py). SQUARES: of all eight masks of a text, as the library qrcode 8 draws them (compared with it when
qr.py was written; ZXing read them back without an error to correct); those with error correction L as ZXing 3 draws them
(the address's: as qrcode 8 does)."""
import hashlib
import re

import pytest

from slurp.links import qr

SQUARES = [("a", 21, "824bb77b584916d4"), ("https://pc.tail1234.ts.net/", 29, "d3897576dba1b915"),
           ("https://the-box.tail1234.ts.net:8500/phone#AbCdEfGhIjKlMnOpQrStUv", 37, "32854d25125bf019"),
           ("x" * 122, 45, "a12ea278ad1e1bf2"), ("é" * 106, 57, "41703e5196e90b94")] # (text, squares a side, SHA-256)
SQUARES_L = [("a", 21, "06ea440b9280fae3"), ("https://pc.tail1234.ts.net/", 25, "dfdb2dcdfdb80bd0"),
             ("https://the-box.tail1234.ts.net:8500/phone#AbCdEfGhIjKlMnOpQrStUv", 33, "d86b43dcc273ec4d"),
             ("x" * 154, 45, "f70873c02324ab72"), ("x" * 271, 57, "e8405428fcb007f5")]

@pytest.mark.parametrize("level, text, size, want", [*(("M", *s) for s in SQUARES), *(("L", *s) for s in SQUARES_L)])
def test_squares(level, text, size, want):
  h = hashlib.sha256()
  for mask in range(8):
    m = qr.modules(text, mask, level)
    h.update("\n".join("".join("01"[d] for d in r) for r in m).encode())
  assert (len(m), h.hexdigest()[:16]) == (size, want)

def test_too_long():
  qr.modules("x" * 213)
  with pytest.raises(ValueError, match="214 bytes"):
    qr.modules("x" * 214)


def squares(rows):
  return ["".join("01"[d] for d in r) for r in rows]

def in_terminal(drawn):
  """The squares of what terminal() drew"""
  assert all(line.startswith("\x1b[38;2;0;0;0;48;2;255;255;255m") for line in drawn.splitlines()) # (black on white in any theme)
  lines = [re.sub(r"\x1b\[[0-9;]*m", "", line) for line in drawn.splitlines()]
  return ["".join("0101"[" ▄▀█".index(c)] if low else "0011"[" ▄▀█".index(c)] for c in line) for line in lines for low in (False, True)]

def test_as_drawn():
  """The picture and the terminal's half blocks have the same squares, with four white ones around them"""
  text = "https://box.tail1234.ts.net:8500/phone#AbCdEfGhIjKlMnOpQrStUv"
  want = squares(qr.modules(text))
  n = len(want) + 8
  want = ["0" * n] * 4 + [f"0000{r}0000" for r in want] + ["0" * n] * 4
  image = qr.svg(text)
  assert f'viewBox="0 0 {n} {n}"' in image and '<path fill="#fff" d="M0 0' in image
  got = [["0"] * n for _ in range(n)]
  for x, y, w in re.findall(r"M(\d+) (\d+)h(\d+)v1", image):
    got[int(y)][int(x):int(x) + int(w)] = "1" * int(w)
  assert ["".join(r) for r in got] == want
  got = in_terminal(qr.terminal(text))
  assert got[:n] == want and set("".join(got[n:])) <= {"0"}

@pytest.mark.parametrize("machine, lines, level, above, below", [
  ("laptop.tail1a2b3c", 23, "M", 4, 5), ("laptop.tail1a2b3c", 22, "M", 4, 3), ("laptop.tail1a2b3c", 20, "M", 2, 1), ("laptop.tail1a2b3c", 19, "L", 3, 2),
  ("christophers-macbook-pro.tailwhale-gecko", 25, "M", 4, 5), ("christophers-macbook-pro.tailwhale-gecko", 20, "L", 2, 1),
  ("christophers-macbook-pro.tailwhale-gecko", 19, "L", 2, 1)])
def test_in_few_lines(machine, lines, level, above, below):
  """With too few lines for the white around it there is less, then a smaller code; with fewer than that it is cut. (20: the
  dialog at 80x24. ZXing 3 and OpenCV 5 read these from pictures of it, dark and light, as well as those with all the white)"""
  text = f"https://{machine}.ts.net:8500/phone#AbCdEfGhIjKlMnOpQrStUv"
  code = squares(qr.modules(text, level=level))
  white = "0" * (len(code) + 8)
  assert in_terminal(qr.terminal(text, lines)) == [white] * above + [f"0000{r}0000" for r in code] + [white] * below

def test_in_few_columns():
  """One column of white at the right is enough; with fewer the smaller code"""
  text = "https://christophers-macbook-pro.tailwhale-gecko.ts.net:8500/phone#AbCdEfGhIjKlMnOpQrStUv"
  large, small = (qr.terminal(text, columns=n) for n in (999, 0))
  wide = len(in_terminal(large)[0]) - 3
  assert len(small) < len(large) == len(qr.terminal(text, columns=wide)) and qr.terminal(text, columns=wide - 1) == small
