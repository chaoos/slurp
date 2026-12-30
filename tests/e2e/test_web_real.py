"""W in slurp's own processes: the session holder a process of its own, the app in its pseudo terminal, NiceGUI inside
the app under Textual (whose stderr is no file: what NiceGUI's start has to cope with), and the web UI in a real browser
through the holder's web view (Playwright: --browser). The other browser tests run the holder in the test's process
and the app under Textual's Pilot (web_scenarios.py). Isolated: own runtime, state and config directories."""
import fcntl
import json
import os
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import time

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import browserkit  # noqa: E402,F401 (PLAYWRIGHT_BROWSERS_PATH, taken before the UI sessions set XDG_CACHE_HOME)
import pyte  # noqa: E402

from slurp.launch import slurp_command  # noqa: E402


class Term:
  """A terminal (pyte) with slurp in it. Read it while waiting (pump): else slurp's output fills it, and its keys
  stop too."""
  def __init__(self, cols, rows, env, args=()):
    self.master, slave = os.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    self.proc = subprocess.Popen(slurp_command(*args), stdin=slave, stdout=slave, stderr=slave, env=env,
                                 start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
    os.close(slave)
    self.screen = pyte.Screen(cols, rows)
    self.stream = pyte.ByteStream(self.screen)

  def pump(self, t=0.1):
    end = time.time() + t
    while time.time() < end:
      r, _, _ = select.select([self.master], [], [], 0.05)
      if r:
        try:
          self.stream.feed(os.read(self.master, 65536))
        except OSError:
          return

  def text(self):
    return "\n".join(self.screen.display)

  def wait(self, pattern, t=20):
    end = time.time() + t
    while time.time() < end:
      self.pump(0.2)
      if re.search(pattern, self.text()):
        return True
    return False

  def send(self, data):
    os.write(self.master, data.encode())


def test_w_in_slurps_own_processes(check, tmp_path, browser_name):
  env = {k: v for k, v in os.environ.items() if k not in ("SLURP_INNER", "SLURP_HOLDER", "SLURP_HOLDER_KEY")}
  env |= {name: str(tmp_path / name.lower()) for name in ("XDG_RUNTIME_DIR", "XDG_STATE_HOME", "XDG_CONFIG_HOME",
                                                           "XDG_DATA_HOME", "XDG_CACHE_HOME")}
  env["TERM"] = "xterm-256color"
  os.makedirs(env["XDG_RUNTIME_DIR"], mode=0o700)
  sock = subprocess.run([sys.executable, "-c", "import slurp.links.holder as h; print(h.socket_path())"], env=env,
                        capture_output=True, text=True).stdout.strip()
  def holder_pids():
    return subprocess.run(["pgrep", "-f", "--", f"--holder {sock}"], capture_output=True, text=True).stdout.split()
  term = Term(140, 40, env, ("--log", str(tmp_path / "slurp.log")))
  try:
    ok = term.wait(r"Jobs", 60)
    check("slurp starts, through its session holder (a process of its own)", ok and os.path.exists(sock), term.text()[-500:])
    term.send("W")
    # (the dialog all drawn: on a slow runner its first lines were there while the rest of the frame was still on its way)
    ok = term.wait(r"(?s)(?=.*Remote web access)(?=.*web UI)(?=.*/terminal)", 30)
    check("W: the Web dialog, saying that the URL opens the web UI (it runs: the holder took it)",
          ok and "web UI" in term.text() and "/terminal" in term.text(), term.text())
    r = subprocess.run([sys.executable, "-c", "import json, slurp.links.holder as h; print(json.dumps(h.control('web_start')))"],
                       env=env | {"SLURP_HOLDER": sock}, capture_output=True, text=True)
    reply = json.loads(r.stdout or "{}")
    port, token = reply.get("port"), reply.get("token")
    check("the web view runs (its port; its first token: no web link has one of its own yet)", port and token, (reply, r.stderr[-300:]))
    base = f"http://127.0.0.1:{port}"
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
      browser = getattr(p, browser_name).launch()
      try:
        page = browser.new_page()
        response = page.goto(base + f"/?token={token}")
        page.get_by_role("tab").filter(has_text="Local").first.click(timeout=15000)
        state = page.get_by_test_id("connection").inner_text(timeout=10000)
        check("the browser: the web UI (NiceGUI in the app, through the holder), with the app's tabs",
              response.status == 200 and "local" in state, state)
        live = False
        for _ in range(40):
          term.pump(0.25)
          if page.evaluate("() => !!(window.socket && window.socket.connected)"):
            live = True
            break
        check("…its socket is up: the page is live", live)
        other = browser.new_page()
        check("a reload without the token: refused", other.goto(base + "/").status == 403)
        response = other.goto(base + f"/terminal?token={token}")
        check("/terminal: the terminal page", response.status == 200 and "textual-terminal" in other.content(), response.status)
        term.send("\x1b") # (Esc: the dialog closes without a web link, so the web view stops, and the web UI with it)
        ended = False
        for _ in range(60):
          term.pump(0.25)
          if page.get_by_text("Session ended.").count():
            ended = True
            break
        check("Esc, no web link made: the web view and the web UI stop, the open page says that the session ended", ended)
      finally:
        browser.close()
    term.send("q")
    for _ in range(60):
      term.pump(0.25)
      if not holder_pids():
        break
    check("q: slurp quits, its holder too", not holder_pids(), holder_pids())
  finally:
    term.proc.kill() # (first: on a slow machine it may only now be about to start the holder)
    term.proc.wait()
    for pid in holder_pids():
      os.kill(int(pid), signal.SIGTERM)
    os.close(term.master)
