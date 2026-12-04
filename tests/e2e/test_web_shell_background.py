"""A shell's background in a real browser (Playwright): on a dark page darker than the page, not black
(web/shells.py's SHELL_DARK_BG, set as xterm.js's theme); on a light page xterm's own; it follows the page as it
turns dark or light. On a page of its own (shell_bg_page.py)."""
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


# (what is seen in the middle of the terminal: the first background that is not transparent, from the element on top)
BACKGROUND = """() => {
  const r = document.querySelector('#term').getBoundingClientRect();
  for (let e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); e; e = e.parentElement) {
    const bg = getComputedStyle(e).backgroundColor;
    if (bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') return bg;
  }
  return null;
}"""

def test_the_shell_background(served, page, check):
  from slurp.web.shells import SHELL_DARK_BG
  page.goto(served)
  page.wait_for_function("() => window.slurpShellTheme !== undefined", timeout=10000)
  light = page.evaluate(BACKGROUND)
  check("light: xterm's own (black)", light == "rgb(0, 0, 0)", light)
  page.get_by_text("Dark").click()
  r, g, b = (int(SHELL_DARK_BG[i:i + 2], 16) for i in (1, 3, 5))
  want = f"rgb({r}, {g}, {b})"
  try:
    page.wait_for_function(f"() => ({BACKGROUND})() === {want!r}", timeout=3000)
  except Exception:
    pass
  dark = page.evaluate(BACKGROUND)
  check("dark: its own, darker than the page, not black", dark == want, dark)
  page.get_by_text("Light").click()
  try:
    page.wait_for_function(f"() => ({BACKGROUND})() === 'rgb(0, 0, 0)'", timeout=3000)
  except Exception:
    pass
  check("light again: xterm's", page.evaluate(BACKGROUND) == "rgb(0, 0, 0)", page.evaluate(BACKGROUND))
