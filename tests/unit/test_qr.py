"""QR codes (links/qr.py). SQUARES: of all eight masks of a text, as the library qrcode 8 draws them (compared with it when
qr.py was written; ZXing read them back without an error to correct)."""
import hashlib

import pytest

from slurp.links import qr

SQUARES = [("a", 21, "824bb77b584916d4"), ("https://pc.tail1234.ts.net/", 29, "d3897576dba1b915"),
           ("https://shipyard.tail0000ff.ts.net/phone#AbCdEfGhIjKlMnOpQrStUv", 37, "3938d8104d8c0f6d"),
           ("x" * 122, 45, "a12ea278ad1e1bf2"), ("é" * 106, 57, "41703e5196e90b94")] # (text, squares a side, SHA-256)

@pytest.mark.parametrize("text, size, want", SQUARES)
def test_squares(text, size, want):
  h = hashlib.sha256()
  for mask in range(8):
    m = qr.modules(text, mask)
    h.update("\n".join("".join("01"[d] for d in r) for r in m).encode())
  assert (len(m), h.hexdigest()[:16]) == (size, want)

def test_too_long():
  qr.modules("x" * 213)
  with pytest.raises(ValueError, match="214 bytes"):
    qr.modules("x" * 214)


def squares(rows):
  return ["".join("01"[d] for d in r) for r in rows]

def test_as_drawn():
  """The picture and the terminal's half blocks have the same squares, with four white ones around them"""
  import re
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
  lines = [re.sub(r"\x1b\[[0-9;]*m", "", line) for line in qr.terminal(text).splitlines()]
  assert all(line.startswith("\x1b[38;2;0;0;0;48;2;255;255;255m") for line in qr.terminal(text).splitlines()) # (black on white in any theme)
  got = [row for line in lines for row in ("".join("0101"[" ▄▀█".index(c)] if low else "0011"[" ▄▀█".index(c)] for c in line) for low in (False, True))]
  assert got[:n] == want and set("".join(got[n:])) <= {"0"}
