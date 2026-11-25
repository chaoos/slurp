"""Another view of a terminal (a browser showing the tab's login): it gets the terminal's output as it comes, its size
and its end (the tap), and, coming in, a snapshot of the screen that a terminal of that size draws the same, with the
modes the command set."""
import asyncio

import pyte

from slurp.ui.terminal import TerminalSession


class App:
  shell = None
  def shell_changed(self):
    pass
  def refresh_terminal(self):
    pass
  def close_shell(self):
    pass


def test_tap_and_snapshot(check):
  got = []
  async def main():
    t = TerminalSession(App(), ["sh", "-c", r"printf '\033[?1h\033[?25lhello \033[1mworld\033[0m'; sleep 0.5; printf ' more'"], "test")
    t.taps.append(lambda kind, data: got.append((kind, data)))
    t.ensure(40, 6)
    for _ in range(50):
      await asyncio.sleep(0.02)
      if b"world" in b"".join(d for k, d in got if k == "data"):
        break
    snap = t.snapshot()
    screen = pyte.Screen(40, 6) # (a terminal of its size that comes in)
    pyte.ByteStream(screen).feed(snap)
    check("the snapshot draws the same screen", screen.display[0].rstrip() == "hello world", screen.display[:2])
    check("…with the modes the command set (application cursor keys) and the hidden cursor",
          b"\x1b[?1h" in snap and snap.endswith(b"\x1b[?25l") and (1 << 5) in screen.mode, snap[-40:])
    t.ensure(50, 8)
    for _ in range(100):
      await asyncio.sleep(0.02)
      if t.done:
        break
    out = b"".join(d for k, d in got if k == "data")
    check("the tap: its output as it comes, its new size, its end",
          b"hello" in out and b"more" in out and ("size", (50, 8)) in got and got[-1] == ("ended", 0), got[-3:])
  asyncio.run(main())
