"""The background of a page's terminals (a shell's, a login's) in a real browser (Playwright): on a dark page darker
than the page, not black (web/theme.py's TERMINAL_DARK_BG, set as xterm.js's theme, also for a terminal that comes
later); on a light page xterm's own; it follows the page as it turns dark or light. On a page of its own
(shell_bg_page.py)."""
import os
import subprocess
import sys
import time
import urllib.request

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from linkkit import free_port  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture
def served():
  port = free_port()
  env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HERE, "..", "..", "src"), os.environ.get("PYTHONPATH", "")]))
  env.pop("PYTEST_CURRENT_TEST", None) # (with it, NiceGUI's ui.run takes its port from its own test setup)
  proc = subprocess.Popen([sys.executable, os.path.join(HERE, "shell_bg_page.py"), str(port)], env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
  try:
    for _ in range(200):
      try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1)
        break
      except OSError:
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}/"
  finally:
    proc.terminate()
    proc.wait(10)


# (what is seen in the middle of a terminal: the first background that is not transparent, from the element on top)
BACKGROUND = """(which) => {
  const r = document.querySelector('.' + which).getBoundingClientRect();
  for (let e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); e; e = e.parentElement) {
    const bg = getComputedStyle(e).backgroundColor;
    if (bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') return bg;
  }
  return null;
}"""

def seen(page, which, want):
  try:
    page.wait_for_function(f"(want) => ({BACKGROUND})({which!r}) === want", arg=want, timeout=3000)
  except Exception:
    pass
  return page.evaluate(f"() => ({BACKGROUND})({which!r})")

def test_the_terminals_background(served, page, check):
  from slurp.web.theme import TERMINAL_DARK_BG
  page.goto(served)
  page.wait_for_selector(".login .xterm", timeout=10000)
  black = "rgb(0, 0, 0)"
  r, g, b = (int(TERMINAL_DARK_BG[i:i + 2], 16) for i in (1, 3, 5))
  dark = f"rgb({r}, {g}, {b})"
  check("light: xterm's own (black), a shell's and a login's", seen(page, "shell", black) == black and seen(page, "login", black) == black)
  page.get_by_text("Dark").click()
  check("dark: their own, darker than the page, not black: the shell's", seen(page, "shell", dark) == dark, seen(page, "shell", dark))
  check("…and the login's", seen(page, "login", dark) == dark, seen(page, "login", dark))
  page.get_by_text("Light").click()
  check("light again: xterm's", seen(page, "shell", black) == black and seen(page, "login", black) == black)
