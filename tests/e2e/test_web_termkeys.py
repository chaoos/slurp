"""The page's terminals under a finger in a real browser (web/termkeys.py; Playwright; a finger that moves or rests and a
keyboard that composes words only in Chromium: they are sent through its protocol): the bytes of each key of the bar, Ctrl for the next key, also with a keyboard
that composes words, the focus that stays, a finger that scrolls (the lines above, a full-screen program, a program that
takes the mouse), the terminal over the keyboard (a stub of what a phone's browser says of it), the size of one in a
dialog, Paste and Copy; with a mouse there is nothing of it. On a page of its own (termkeys_page.py); a shell at a phone's
size against the lab: test_web_shells.py."""
import json
import os
import subprocess
import sys
import time
import urllib.request

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from browserkit import KEYBOARD  # noqa: E402
from linkkit import free_port  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))

# what a phone's keyboard does to a field reaches the page at once (Phone.step): no timer of the page runs in between, as it
# would between the messages of a test (xterm.js looks at the field again in one); they have run before the next step
AT_ONCE = """(() => {
  const later = window.setTimeout;
  let held = null;
  window.setTimeout = (...timer) => held ? (held.push(timer), 0) : later(...timer);
  window.atOnce = (on) => {
    const all = held ?? [];
    held = on ? [] : null;
    for (const timer of all) later(...timer);
    return new Promise((done) => later(done));
  };
})()"""

# the browser's own paste into a terminal (a phone's bubble over the text)
PASTES = """(e, text) => {
  const data = new DataTransfer();
  data.setData("text/plain", text);
  e.querySelector("textarea").dispatchEvent(Object.defineProperty(new Event("paste", {bubbles: true}), "clipboardData", {value: data}));
}"""

@pytest.fixture(scope="module")
def served():
  port = free_port()
  env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HERE, "..", "..", "src"), os.environ.get("PYTHONPATH", "")]))
  env.pop("PYTEST_CURRENT_TEST", None) # (with it, NiceGUI's ui.run takes its port from its own test setup)
  proc = subprocess.Popen([sys.executable, os.path.join(HERE, "termkeys_page.py"), str(port)], env=env,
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


class Phone:
  """The page in a phone's browser: its terminals, its fingers, its keyboard"""

  def __init__(self, page, url, width=390, height=844, **options):
    name = page.context.browser.browser_type.name
    if name != "firefox": # (it knows no is_mobile)
      options["is_mobile"] = True
    self.context = page.context.browser.new_context(viewport={"width": width, "height": height}, has_touch=True, **options)
    self.page = self.context.new_page()
    self.page.add_init_script(KEYBOARD)
    self.page.add_init_script(AT_ONCE)
    self.said = [] # (what the page sends)
    self.page.on("websocket", lambda socket: socket.on("framesent", lambda data: self.said.append(str(data))))
    self.page.goto(url)
    self.page.wait_for_selector("#ready", timeout=15000)
    self.settled()
    self.protocol = self.context.new_cdp_session(self.page) if name == "chromium" else None
    self.shell, self.login = self.page.get_by_test_id("shell"), self.page.get_by_test_id("login")
    self.bar = self.page.get_by_test_id("keys").first

  def of(self, terminal, script):
    """script with t: xterm.js's terminal"""
    return terminal.evaluate("(e) => { const t = getElement(Number(e.id.slice(3))).terminal; return " + script + "; }")

  def write(self, terminal, text):
    terminal.evaluate("(e, text) => new Promise((done) => getElement(Number(e.id.slice(3))).terminal.write(text, done))", text)

  def size(self, terminal):
    return self.of(terminal, "[t.cols, t.rows]")

  def key(self, name, bar=None):
    (bar or self.bar).locator(f'[data-key="{name}"]').tap()

  def sent(self, start=0):
    """What the terminal sent, once nothing more comes"""
    was = None
    while (now := self.page.text_content("#sent")) != was:
      was = now
      self.page.wait_for_timeout(150)
    return json.loads(now)[start:]

  def finger(self, dx, dy, at):
    x, y = at
    self.touch("touchStart", at)
    for i in range(1, 11):
      self.touch("touchMove", (x + dx * i / 10, y + dy * i / 10))
      self.page.wait_for_timeout(16)
    self.page.wait_for_timeout(100) # (it rests: the page does not glide on)
    self.touch("touchEnd")
    self.page.wait_for_timeout(200)

  def touch(self, kind, *at):
    self.protocol.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y} for x, y in at]})

  def step(self, method, **change):
    """A step of Android's keyboard: a key without a name goes down (229), what it changes in the field, the key goes up"""
    key = {"windowsVirtualKeyCode": 229, "key": "Unidentified"}
    self.page.evaluate("atOnce(true)")
    for what, args in (("Input.dispatchKeyEvent", {"type": "rawKeyDown", **key}), (method, change), ("Input.dispatchKeyEvent", {"type": "keyUp", **key})):
      self.protocol.send(what, args)
    self.page.evaluate("atOnce(false)")

  def compose(self, text):
    """…it shows a word it composes (each word, until a space): the page has not got it yet"""
    self.step("Input.imeSetComposition", text=text, selectionStart=len(text), selectionEnd=len(text))

  def commit(self, text):
    """…the word is over: that is in its place"""
    self.step("Input.insertText", text=text)

  def focused(self):
    return self.page.evaluate("(document.activeElement.closest('[data-testid]') || {dataset: {}}).dataset.testid")

  def keyboard(self, px):
    self.page.evaluate("(px) => keyboard(px)", px)
    self.settled()

  def turn(self, width, height):
    self.page.set_viewport_size({"width": width, "height": height})
    self.settled()

  def settled(self):
    """The terminals have their size (they are fitted in the next frames)"""
    was, same = None, 0
    while same < 3:
      self.page.wait_for_timeout(100)
      now = self.page.evaluate("""() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(JSON.stringify(
        [...document.querySelectorAll('.slurp-term > :first-child')].map((e) => { const t = getElement(Number(e.id.slice(3)))?.terminal, r = e.getBoundingClientRect();
          return [t?.cols, t?.rows, r.top, r.width, r.height]; }))))))""")
      was, same = now, same + 1 if now == was else 0


@pytest.fixture
def phone(served, page):
  made = []
  def make(**k):
    made.append(Phone(page, served, **k))
    return made[-1]
  yield make
  for p in made:
    p.context.close()


def test_the_keys(phone, check):
  p = phone()
  check("the page is not wider than the phone", p.page.evaluate("document.documentElement.scrollWidth") == 390)
  check("the bar: two rows of keys of a finger's size, under the terminal, both on the screen",
        p.page.evaluate("""() => { const bar = document.querySelector('.slurp-keys'), t = document.querySelector('[data-testid=shell]').getBoundingClientRect();
          const keys = [...bar.children].map((k) => k.getBoundingClientRect());
          return keys.length === 14 && new Set(keys.map((k) => k.top)).size === 2 && keys.every((k) => k.height >= 36 && k.width >= 40 && k.top >= t.bottom)
            && bar.getBoundingClientRect().bottom <= innerHeight; }"""))
  names = p.bar.locator("button").evaluate_all("keys => keys.map((k) => k.getAttribute('aria-label') || k.textContent)")
  check("…each has a name", names == ["Escape", "|", "/", "-", "up", "~", "paste", "Tab", "Control, for the next key", "Control C", "left", "down", "right", "copy the screen"], names)
  p.key("up")
  check("a key without the keyboard: it is sent, the keyboard does not come", p.sent() == ["\x1b[A"] and p.focused() is None, (p.sent(), p.focused()))
  p.shell.tap()
  check("a tap on the terminal takes the keys", p.focused() == "shell", p.focused())
  want = {"esc": "\x1b", "tab": "\t", "|": "|", "/": "/", "-": "-", "~": "~", "^c": "\x03", "up": "\x1b[A", "down": "\x1b[B", "left": "\x1b[D", "right": "\x1b[C"}
  n = len(p.sent())
  for name in want:
    p.key(name)
  check("the bytes of each key", p.sent(n) == list(want.values()), p.sent(n))
  check("…the terminal keeps the focus: the keyboard stays", p.focused() == "shell", p.focused())
  n = len(p.sent())
  p.key("tab")
  for word in ("scratch", " backup"):
    p.page.keyboard.insert_text(word)
  check("a word that comes without a key (an iPhone's: slid, dictated, suggested), after a key of the bar", p.sent(n) == ["\t", "scratch", " backup"], p.sent(n))
  p.write(p.shell, "\x1b[?1h") # (application cursor keys: vim)
  n = len(p.sent())
  p.key("up")
  check("a program's own arrows (vim): xterm.js makes the bytes", p.sent(n) == ["\x1bOA"], p.sent(n))
  p.write(p.shell, "\x1b[?1l")
  if p.protocol is None:
    return
  # ---- held
  n, box = len(p.sent()), p.bar.locator('[data-key="left"]').bounding_box()
  p.touch("touchStart", (box["x"] + 9, box["y"] + 9))
  p.page.wait_for_timeout(300)
  first = json.loads(p.page.text_content("#sent"))[n:]
  p.page.wait_for_timeout(700)
  shown = p.bar.locator("button.down").evaluate_all("keys => keys.map((k) => k.dataset.key)")
  p.touch("touchEnd")
  held = p.sent(n)
  check("an arrow that is held goes on after a moment, until the finger goes", first == ["\x1b[D"] and len(held) >= 4 and set(held) == {"\x1b[D"}, (first, held))
  check("…it shows that it is pressed", shown == ["left"] and p.bar.locator("button.down").count() == 0, shown)
  n, box = len(p.sent()), p.bar.locator('[data-key="esc"]').bounding_box()
  p.touch("touchStart", (box["x"] + 9, box["y"] + 9))
  p.page.wait_for_timeout(700)
  p.touch("touchEnd")
  check("…another key does not", p.sent(n) == ["\x1b"], p.sent(n))


def test_ctrl(phone, check):
  p = phone()
  armed = lambda: p.bar.locator('[data-key="ctrl"]').get_attribute("aria-pressed")
  p.shell.tap()
  p.key("ctrl")
  check("Ctrl is held, and shows it", armed() == "true" and p.sent() == [] and p.focused() == "shell")
  p.page.keyboard.type("dd")
  check("the next key with Ctrl, the one after it as it is", p.sent() == ["\x04", "d"] and armed() == "false", p.sent())
  for typed, want in ((" ", "\x00"), ("[", "\x1b"), ("?", "\x7f"), ("_", "\x1f"), ("5", "5")):
    n = len(p.sent())
    p.key("ctrl")
    p.page.keyboard.type(typed)
    check(f"Ctrl and {typed!r}", p.sent(n) == [want] and armed() == "false", p.sent(n))
  n = len(p.sent())
  p.key("ctrl")
  p.key("left")
  check("Ctrl and an arrow (a word further)", p.sent(n) == ["\x1b[1;5D"] and armed() == "false", p.sent(n))
  p.key("ctrl")
  p.key("ctrl")
  check("a second tap: no Ctrl", armed() == "false")
  p.key("ctrl")
  n = len(p.sent())
  p.write(p.shell, "\x1b[6n") # (a program asks where the cursor is: the terminal answers)
  check("the terminal's own answers go as they are, Ctrl stays", p.sent(n) == ["\x1b[1;1R"] and armed() == "true", (p.sent(n), armed()))
  p.page.keyboard.type("c")
  # ---- what is no key: it goes as it is, and Ctrl is off
  for text, mode, sent in (("df -h", "l", "df -h"), ("d", "l", "d"), ("df -h", "h", "\x1b[200~df -h\x1b[201~")): # (h: the program is told what is pasted)
    p.write(p.shell, "\x1b[?2004" + mode)
    n = len(p.sent())
    p.key("ctrl")
    p.shell.evaluate(PASTES, text)
    check(f"Ctrl, then the browser's own paste of {text!r} (2004{mode}): there is no ^D in it", p.sent(n) == [sent] and armed() == "false", (p.sent(n), armed()))
  p.write(p.shell, "\x1b[?2004l")
  n = len(p.sent())
  p.key("ctrl")
  p.page.keyboard.insert_text("make")
  check("Ctrl, then a whole word (slid, dictated, suggested): there is no ^M in it, an Enter", p.sent(n) == ["make"] and armed() == "false", (p.sent(n), armed()))
  if p.protocol is None:
    return
  # ---- a keyboard that composes (Android)
  n = len(p.sent())
  p.commit("12")
  p.compose("make")
  p.commit("make ")
  check("typed before anything is shown there (a slow login): a word after digits comes as it is", p.sent(n) == ["12", "make "], p.sent(n))
  n = len(p.sent())
  p.page.evaluate("window.ends = 0; document.addEventListener('compositionend', () => { ends++; })")
  p.compose("mak")
  check("a word that is composed is not sent yet", p.sent(n) == [], p.sent(n))
  p.key("tab")
  check("…a key of the bar: first the word, then the key", p.sent(n) == ["mak", "\t"] and p.focused() == "shell", p.sent(n))
  check("…the word is over for the keyboard too (it would go on with it, and send it once more)", p.page.evaluate("ends") == 1, p.page.evaluate("ends"))
  n = len(p.sent())
  p.key("ctrl")
  p.compose("c")
  check("Ctrl, then a letter that is only composed: that key with Ctrl, at once", p.sent(n) == ["\x03"] and armed() == "false", p.sent(n))
  p.compose("ls")
  p.commit("ls ")
  check("…the next word is a new one", p.sent(n) == ["\x03", "ls "], p.sent(n))
  n = len(p.sent())
  p.key("ctrl")
  p.compose("w")
  check("Ctrl and a letter after a word: that key alone, no backspace", p.sent(n) == ["\x17"], p.sent(n))
  n = len(p.sent())
  p.key("ctrl")
  p.compose("make")
  off = armed()
  p.commit("make ")
  check("Ctrl and a word that is slid there: it goes as it is once it is over, Ctrl is off", p.sent(n) == ["make "] and off == "false", (p.sent(n), off))
  n = len(p.sent())
  p.compose("ab")
  p.key("ctrl")
  p.compose("k")
  check("Ctrl within a word: the word, then that key with Ctrl", p.sent(n) == ["ab", "\x0b"], p.sent(n))


def test_a_finger_scrolls(phone, check):
  p = phone()
  if p.protocol is None:
    pytest.skip("a finger is sent through Chromium's protocol")
  at = (200, 400)
  where = lambda: p.of(p.shell, "[t.buffer.active.viewportY - t.buffer.active.baseY, Math.round(scrollY)]")
  p.write(p.shell, "\r\n".join(f"line {i}" for i in range(200)))
  check("at the end of its lines", where() == [0, 0], where())
  p.finger(0, 200, at)
  up = where()
  check("the finger goes down: the lines above, the page stays", -16 <= up[0] <= -9 and up[1] == 0, up)
  p.finger(0, -100, at)
  check("…up: down again", up[0] < where()[0] < 0 and where()[1] == 0, (up, where()))
  p.finger(0, -300, at)
  check("…to the end; that finger moves no page", where() == [0, 0], where())
  p.finger(0, -200, at)
  check("at the end of the lines the page moves", where()[0] == 0 and where()[1] > 50, where())
  p.page.evaluate("scrollTo(0, 0)")
  check("…a finger takes no focus (the keyboard stays away)", p.focused() is None, p.focused())
  p.write(p.shell, "\x1b[?1049h") # (a full-screen program: less, vim)
  n = len(p.sent())
  p.finger(0, 100, at)
  sent = p.sent(n)
  check("a full-screen program: a row, an arrow", 4 <= len(sent) <= 8 and set(sent) == {"\x1b[A"} and where()[1] == 0, sent)
  n = len(p.sent())
  p.finger(0, -100, at)
  check("…the other way", set(p.sent(n)) == {"\x1b[B"}, p.sent(n))
  p.write(p.shell, "\x1b[?1000h\x1b[?1006h") # (one that takes the mouse: htop, tmux)
  n = len(p.sent())
  p.finger(0, 100, at)
  sent = p.sent(n)
  check("a program that takes the mouse: its wheel", sent and all(s.startswith("\x1b[<64;") for s in sent), sent)
  p.write(p.shell, "\x1b[?1000l\x1b[?1006l\x1b[?1049l")
  check("…back at the lines", where()[0] == 0, where())


def test_over_the_keyboard(phone, check):
  p = phone()
  p.write(p.shell, "\r\n".join(f"line {i}" for i in range(100)) + "\r\n$ ")
  wide, high = p.size(p.shell)
  check("52 columns on a phone (its font: 12px)", wide == 52 and high > 40, (wide, high))
  p.keyboard(400)
  check("the keyboard for another field: the terminal stays where it is", p.size(p.shell) == [wide, high] and p.page.evaluate("getComputedStyle(document.querySelector('.slurp-term')).position") == "static")
  p.keyboard(0)
  p.shell.tap()
  p.keyboard(400)
  box = p.page.evaluate("(() => { const r = document.querySelector('.slurp-term').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
  check("with the keyboard: the terminal and its keys have what is left of the screen", box == [0, 0, 390, 444], box)
  check("…over the header", p.page.evaluate("!!document.elementFromPoint(50, 10).closest('.slurp-term')"))
  check("…its keys right over the keyboard", p.page.evaluate("(() => { const r = document.querySelector('.slurp-keys').getBoundingClientRect(); return r.bottom === 444 && !!document.elementFromPoint(20, 430).closest('.slurp-keys'); })()"))
  cols, rows = p.size(p.shell)
  check("…as wide as before (its lines are not broken anew), fewer rows, the prompt in sight", cols == wide and 20 <= rows <= 27
        and "$" in p.shell.locator(".xterm-rows").inner_text().rstrip().splitlines()[-1], (cols, rows))
  if p.protocol is not None:
    p.finger(0, 100, (200, 200))
    p.finger(0, -300, (200, 300))
    check("…a finger moves only its lines, not the page under it", p.page.evaluate("scrollY") == 0)
  p.key("tab")
  check("…and its keys work there", p.sent()[-1:] == ["\t"])
  p.keyboard(200) # (the phone is turned, its keyboard is lower then)
  p.turn(844, 390)
  check("turned with the keyboard: still over it", p.page.evaluate("document.querySelector('.slurp-term').getBoundingClientRect().height") == 190)
  check("…all keys in one row there", p.page.evaluate("new Set([...document.querySelector('.slurp-keys').children].map((k) => k.getBoundingClientRect().top)).size") == 1)
  check("…and more columns", p.size(p.shell)[0] > 100 and p.size(p.shell)[1] >= 8, p.size(p.shell))
  p.keyboard(0)
  check("the keyboard goes: the terminal is back in the page", not p.page.evaluate("document.body.classList.contains('slurp-keyboard')")
        and p.page.evaluate("getComputedStyle(document.querySelector('.slurp-term')).position") == "static")
  p.page.wait_for_function("!document.activeElement.closest('.xterm')", timeout=5000)
  check("…a moment later it gives the focus up: a tap on a key of its bar does not open the keyboard again", True)
  p.turn(390, 844)
  check("…and upright as it was", p.size(p.shell) == [wide, high], p.size(p.shell))


def test_a_lower_window_is_no_keyboard(phone, check):
  """Beside another app (a phone's split screen), or in a tablet's smaller window, the page is lower at the same width"""
  p = phone()
  over = lambda: p.page.evaluate("[document.body.classList.contains('slurp-keyboard'), getComputedStyle(document.querySelector('.slurp-term')).position === 'fixed']")
  p.turn(390, 420)
  p.shell.tap()
  p.settled()
  check("lower, then a tap into the terminal: it stays in the page, no keyboard is there yet", over() == [False, False], over())
  p.keyboard(180)
  check("the keyboard comes: over it", over() == [True, True] and p.page.evaluate("document.querySelector('.slurp-term').getBoundingClientRect().height") == 240, over())
  p.keyboard(0)
  check("…goes: back in the page", over() == [False, False], over())
  p.turn(390, 844)
  p.shell.tap()
  p.keyboard(400)
  check("(high again, and the keyboard is there)", over() == [True, True], over())
  p.turn(390, 500) # (the other app comes while one types: how much of it is the keyboard cannot be told)
  p.keyboard(0)
  p.page.evaluate("document.activeElement.blur()")
  p.page.wait_for_function("!document.body.classList.contains('slurp-keyboard')", timeout=5000)
  check("made lower while one types: back in the page once nothing has the focus", over() == [False, False], over())


def test_a_tabs_login(phone, check):
  """It keeps its 100 columns (it is slurp's terminal's too): in a frame, with the line of its cursor in sight"""
  p = phone()
  p.page.get_by_role("button", name="Login's focus").tap()
  p.page.wait_for_timeout(300)
  check("on a touch screen a terminal does not take the keys by itself (the keyboard would come)", p.focused() is None, p.focused())
  p.login.scroll_into_view_if_needed()
  text = "Enter passphrase for key '/users/someone/.ssh/a-key-with-a-long-name-of-its-own': "
  p.write(p.login, "\r\n".join(f"line {i}" for i in range(25)) + "\r\n" + text)
  p.page.wait_for_timeout(200)
  where = """(e) => { const t = getElement(Number(e.id.slice(3))).terminal, s = e.querySelector('.xterm-screen').getBoundingClientRect(), f = e.getBoundingClientRect();
    const x = s.left + t.buffer.active.cursorX * s.width / t.cols, y = s.top + (t.buffer.active.cursorY + .5) * s.height / t.rows;
    return {line: y > f.top && y < f.bottom, cursor: x > f.left && x < f.right, start: s.left >= f.left, wider: s.width > f.width, higher: s.height > f.height}; }"""
  at = p.login.evaluate(where)
  check("what it asks is in sight, from its start, though it is wider than the screen", at["line"] and at["start"] and at["wider"] and p.size(p.login) == [100, 30], at)
  p.login.tap()
  p.keyboard(400)
  at = p.login.evaluate(where)
  check("…with the keyboard too", at["line"] and at["start"] and at["higher"], at)
  p.page.keyboard.type("4")
  p.write(p.login, "4") # (it is shown, as a code that is no password)
  p.page.wait_for_timeout(200)
  at = p.login.evaluate(where)
  check("…what is typed is in sight", at["line"] and at["cursor"] and not at["start"], at)
  p.write(p.login, "\r\n$ ")
  p.page.wait_for_timeout(200)
  at = p.login.evaluate(where)
  check("…the next line from its start again", at["line"] and at["cursor"] and at["start"], at)
  check("…its title stays in sight", p.page.evaluate(
    "(() => { const r = document.querySelector('[data-testid=login-title]').getBoundingClientRect(); return r.top >= 0 && r.bottom < 60 && document.elementFromPoint(r.left + 5, r.top + 5).dataset.testid === 'login-title'; })()"))
  check("…its size stays", p.size(p.login) == [100, 30], p.size(p.login))
  check("no Copy there: Copy the screen is a shell's", p.page.get_by_test_id("keys").nth(1).locator('[data-key="copy"]').count() == 0)
  # ---- a phone held sideways: 30 rows are higher than its screen
  p = phone(width=844, height=390)
  p.write(p.login, "\r\n".join(f"line {i}" for i in range(25)) + "\r\n" + text)
  p.page.wait_for_timeout(200)
  at, high = p.login.evaluate(where), p.page.evaluate("document.querySelector('[data-testid=login]').parentElement.offsetHeight")
  check("a low screen: its frame has room there with its keys, what it asks is in sight", at["line"] and at["higher"] and high <= 340, (at, high))


def test_a_dialogs_terminal(phone, check):
  """The SSH check: its command starts at the size its terminal has on the phone (a prompt written before it gets another
  one loses its middle)"""
  p = phone()
  p.page.get_by_role("button", name="Check…").tap()
  dialog = p.page.get_by_test_id("ssh-check")
  rows = dialog.locator(".xterm-rows")
  p.page.wait_for_function("document.querySelector('[data-testid=ssh-check] .xterm-rows')?.textContent.includes('passphrase')", timeout=10000)
  term = dialog.locator(".slurp-term > :first-child")
  cols, lines = p.size(term)
  check("the command has the terminal's size from its start", rows.inner_text().splitlines()[0].strip() == f"size {lines} {cols}" and cols == 52, (rows.inner_text()[:40], cols, lines))
  p.settled()
  boxes = """() => { const card = document.querySelector('[data-testid=ssh-check]').getBoundingClientRect();
    const close = [...document.querySelectorAll('[data-testid=ssh-check] .q-btn')].pop().getBoundingClientRect(); return [card.width, card.height, close.bottom]; }"""
  for _ in range(30): # (it opens: it grows to its size)
    box = p.page.evaluate(boxes)
    if box[:2] == [390, 844]:
      break
    p.page.wait_for_timeout(100)
  check("…the dialog fills the screen, its buttons are on it", box[:2] == [390, 844] and box[2] <= 844, box)
  term.tap()
  p.keyboard(400)
  check("with the keyboard: over it, as a shell", p.page.evaluate("document.activeElement.closest('.slurp-term').getBoundingClientRect().height") == 444)
  small = p.size(term)
  p.page.keyboard.type("abc")
  p.page.keyboard.press("Enter")
  p.page.wait_for_function("document.querySelector('[data-testid=ssh-check] .xterm-rows').textContent.includes('got abc')", timeout=10000)
  check("…its command has the size it has there", f"size {small[1]} {small[0]}" in rows.inner_text() and small[0] == cols and small[1] < lines, (rows.inner_text()[:120], small))
  p.page.wait_for_function("!document.activeElement.closest('.xterm')", timeout=5000)
  check("the check ended: the keyboard goes, its state and the buttons are to be seen", True)
  p.keyboard(0)
  check("…the dialog as before", p.size(term)[1] == lines or abs(p.size(term)[1] - lines) <= 2, (p.size(term), lines))


def test_a_tablets_dialog_while_slurp_does_not_answer(phone, check):
  p = phone(width=1024, height=768)
  p.page.get_by_role("button", name="Check…").tap()
  p.page.wait_for_function("document.querySelector('[data-testid=ssh-check] .xterm-rows')?.textContent.includes('passphrase')", timeout=10000)
  p.settled()
  p.page.get_by_test_id("ssh-check").locator(".slurp-term > :first-child").tap()
  p.keyboard(400)
  place = lambda: p.page.evaluate("() => { const r = document.activeElement.closest('.slurp-term').getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(Math.round); }")
  over = place()
  p.page.evaluate("document.body.classList.add('slurp-down')")
  p.settled()
  check("the terminal of a dialog, over the keyboard: it stays there when slurp does not answer", over == [0, 0, 1024, 368] and place() == over, (over, place()))
  pill = p.page.evaluate("() => { const e = document.getElementById('slurp-down') || document.body.appendChild(Object.assign(document.createElement('div'), {id: 'slurp-down', textContent: 'slurp not reachable'})); const r = e.getBoundingClientRect(); return [r.top, r.bottom].map(Math.round); }")
  check("…what says so is over the keyboard too, not under it", 0 <= pill[0] < pill[1] <= 368, pill)


def test_what_slurp_says_over_a_tablets_keyboard(phone, check):
  """It lies over the page's lower part, where a wide page says what it says"""
  p = phone(width=1024, height=768)
  p.shell.tap()
  p.keyboard(400)
  p.page.evaluate("""() => { for (const position of ["bottom-left", "bottom", "bottom-right"])
    Quasar.Notify.create({message: "there is no text on the clipboard", position, timeout: 60000, classes: "slurp-toast slurp-toast-warning"});
    const gone = Object.assign(document.createElement("div"), {id: "slurp-gone"});
    gone.append(Object.assign(document.createElement("p"), {textContent: "slurp is not reachable"}), Object.assign(document.createElement("button"), {textContent: "Reload"}));
    document.body.append(gone); }""")
  where = lambda what: p.page.locator(what).evaluate_all("(all) => all.map((e) => { const r = e.getBoundingClientRect(); return [r.top, r.bottom].map(Math.round); })")
  p.page.wait_for_function("document.querySelectorAll('.q-notification').length === 3 && !document.querySelector('.q-notification[class*=\"-enter-\"]')")
  said, gone = where(".q-notification"), where("#slurp-gone > *")
  check("notifications, wherever they are at the bottom", len(said) == 3 and all(0 <= top < bottom <= 368 for top, bottom in said), said)
  check("the notice that slurp has been away for a minute, with its button", len(gone) == 2 and all(0 <= top < bottom <= 368 for top, bottom in gone), gone)
  p.page.evaluate("document.getElementById('slurp-gone').style.display = 'none'")
  p.page.locator(".q-notification").first.tap()
  p.settled()
  check("a tap on one: the shell keeps the keyboard, and they stay where they are", p.focused() == "shell" and where(".q-notification") == said, (p.focused(), where(".q-notification"), said))
  p.page.evaluate("document.getElementById('slurp-gone').style.display = ''")
  p.keyboard(0)
  p.page.wait_for_function("!document.body.classList.contains('slurp-keyboard')")
  said, gone = where(".q-notification"), where("#slurp-gone")
  check("without it: at the bottom, and over all of the page", all(600 < top < bottom <= 768 for top, bottom in said) and gone == [[0, 768]], (said, gone))


def test_paste_and_copy(phone, check):
  p = phone()
  if p.page.context.browser.browser_type.name == "firefox": # (it asks with a menu of its own, which no test can answer)
    p.page.evaluate("() => { navigator.clipboard.readText = () => Promise.reject(new Error('no')); }")
  p.shell.tap()
  p.key("paste")
  dialog = p.page.get_by_test_id("paste")
  dialog.wait_for()
  check("the browser does not let the page read the clipboard: a field to paste into", "your browser did not let slurp read the clipboard: paste it here" in dialog.inner_text(), dialog.inner_text())
  said, p.said[:] = p.said, []
  dialog.locator("textarea").fill("hunter2")
  p.page.wait_for_timeout(300)
  check("…what is in the field goes nowhere", not any("hunter2" in s for s in said), said)
  p.page.touchscreen.tap(195, 30)
  p.page.wait_for_timeout(500) # (a dialog that closes is gone by then)
  check("…a tap beside the dialog leaves it open, with what is in the field", dialog.is_visible() and dialog.locator("textarea").input_value() == "hunter2", dialog.count())
  dialog.get_by_role("button", name="Paste").tap()
  dialog.wait_for(state="detached")
  check("…until Paste: into the terminal, which has the keys again", p.sent() == ["hunter2"] and p.focused() == "shell", (p.sent(), p.focused()))
  check("…as what is typed there, once, and nowhere else", len([s for s in said if "hunter2" in s]) == 1, [s for s in said if "hunter2" in s])
  p.key("paste")
  dialog.get_by_role("button", name="Paste").tap()
  p.page.wait_for_timeout(300)
  check("…nothing in the field: it stays", dialog.count() == 1)
  dialog.get_by_role("button", name="Cancel").tap()
  dialog.wait_for(state="detached")
  check("…Cancel: the terminal has the keys again", p.focused() == "shell" and len(p.sent()) == 1, (p.focused(), p.sent()))
  p.page.evaluate("() => { navigator.clipboard.readText = () => Promise.resolve(''); }") # (nothing on it, or a picture)
  p.key("paste")
  p.page.get_by_text("there is no text on the clipboard").wait_for()
  check("no text on the clipboard: said, no field to paste into; the keys stay in the terminal", dialog.count() == 0 and p.focused() == "shell"
        and len(p.sent()) == 1, (dialog.count(), p.focused(), p.sent()))
  if p.protocol is None: # (the others let no test read their clipboard)
    return
  p.context.close()

  p = phone(permissions=["clipboard-read", "clipboard-write"])
  p.page.evaluate("navigator.clipboard.writeText('echo one\\necho two')")
  p.shell.tap()
  p.key("ctrl")
  p.key("paste")
  check("Paste: the clipboard into the terminal, as a paste (also with Ctrl held)", p.sent() == ["echo one\recho two"] and p.focused() == "shell", p.sent())
  p.write(p.shell, "\x1b[?2004h")
  n = len(p.sent())
  p.key("paste")
  check("…a program that wants to know what is pasted is told", p.sent(n) == ["\x1b[200~echo one\recho two\x1b[201~"], p.sent(n))
  p.write(p.shell, "\r\n".join(f"line {i}" for i in range(100)))
  result = lambda: json.loads(p.page.text_content("#result") or "null")
  p.key("copy")
  p.page.wait_for_function("document.querySelector('#result').textContent.includes('copied')")
  text = p.page.evaluate("navigator.clipboard.readText()")
  rows = p.size(p.shell)[1]
  check("Copy: the screen", text.splitlines() == [f"line {i}" for i in range(100 - rows, 100)] and result() == {"result": "copied"}, text[:60])
  p.of(p.shell, "t.scrollLines(-20)")
  p.key("copy")
  p.page.wait_for_function("(was) => navigator.clipboard.readText().then((now) => now !== was)", arg=text)
  text = p.page.evaluate("navigator.clipboard.readText()")
  check("…scrolled back: what is seen, not the end", text.splitlines() == [f"line {i}" for i in range(80 - rows, 80)], text[:60])


def test_copy_a_long_line(phone, check):
  """Copy: rows that only go on from the one before are one line, as it was written"""
  p = phone()
  p.page.evaluate("navigator.clipboard.writeText = async (text) => { window.copied = text; }")
  new = "\x1b[H\x1b[2J\x1b[3J" # (nothing of what was there)
  frames = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))" # (xterm.js moves what is seen in the next one)
  def copied(text="", scroll="0"):
    p.write(p.shell, text)
    p.page.evaluate(frames)
    p.of(p.shell, scroll)
    p.page.evaluate(frames)
    p.page.evaluate("copied = null")
    p.key("copy")
    p.page.wait_for_function("copied !== null", timeout=3000)
    return p.page.evaluate("copied")
  path = "/capstor/scratch/cscs/someone/experiments/2026-12/run-0042/checkpoints/epoch=17-step=120000.ckpt"
  was = copied(f"{new}$ ls {path}\r\n{path}\r\n$ ")
  check("a path that is longer than the terminal is wide", was == f"$ ls {path}\n{path}\n$ ", was)
  p.turn(844, 390)
  was = copied()
  check("…in the other rows of a phone that was turned", p.size(p.shell)[0] > len(path) and was == f"$ ls {path}\n{path}\n$ ", was)
  p.turn(390, 844)
  cols, rows = p.size(p.shell) # (what the page says of the copies has a place over the terminal: it is lower now)
  for name, text, want in (
      ("blanks where a row ends", "a" * (cols - 2) + "    b", None),
      ("a row whose end was erased", "a" * cols + "b\x1b[A\x1b[10G\x1b[K", "a" * 9 + " " * (cols - 9) + "b"),
      ("a wide letter that had no room at a row's end", "a" * (cols - 1) + "\u6f22\u5b57", None),
      ("wide letters alone", "\u6f22\u5b57" * cols, None),
      ("two full rows that are two lines", "a" * cols + "\r\n" + "b" * cols, "a" * cols + "\n" + "b" * cols)):
    was = copied(new + text)
    check(name, was == (want or text), was)
  screen = "".join(f"\x1b[{i + 1};1H" + chr(97 + i % 26) * cols for i in range(rows))
  was = copied("\x1b[?1049h" + screen)
  check("a program that draws the whole screen: each of its rows is a line", was.split("\n") == [chr(97 + i % 26) * cols for i in range(rows)], was)
  long = "\x1b[2J\x1b[H" + "a" * cols + "bcd" + "\x1b[3;1Hshort"
  was = copied(long)
  check("…a line that it lets go on in the next row is one", was == "a" * cols + "bcd\nshort", was)
  was = copied("\x1b[2J\x1b[H" + "a" * (cols - 2) + "\u6f22" + "bcd\x1b[3;1Hshort")
  check("…also one whose row ends with a wide letter", was == "a" * (cols - 2) + "\u6f22" + "bcd\nshort", was)
  was = copied(long + "\x1b[1;1Hone\x1b[K\x1b[2;1Htwo\x1b[K") # (as vim draws after a jump)
  check("…two lines drawn over it are two", was == "one\ntwo\nshort", was)
  was = copied(long + "\x1b[1;1H" + "x" * (cols - 1) + "\u6f22\u5b57\x1b[K")
  check("…one drawn over it that goes on, with a wide letter that had no room, is one", was == "x" * (cols - 1) + "\u6f22\u5b57\nshort", was)
  p.turn(844, 390)
  p.write(p.shell, "".join(f"\x1b[{i + 1};1H" + "z" * p.size(p.shell)[0] for i in range(p.size(p.shell)[1])))
  p.turn(390, 844)
  was = copied("\x1b[H" + "a" * cols + "bcd\x1b[K" + "".join(f"\x1b[{i + 3};1Hshort {i}\x1b[K" for i in range(p.size(p.shell)[1] - 2)))
  check("…drawn again after the phone was turned there and back: as it is seen, nothing of the rows' other ends", was.split("\n") == ["a" * cols + "bcd"]
        + [f"short {i}" for i in range(p.size(p.shell)[1] - 2)], was)
  long = "".join(f"{i:4}" for i in range(cols)) # (four rows)
  was = copied("\x1b[?1049l" + new + long + "\r\n" + "\r\n".join(f"line {i}" for i in range(rows)), "t.scrollLines(-3)").split("\n")
  check("a line that begins above what is seen: what is seen of it", was[:2] == [long[cols:], "line 0"], was[:3])
  long = "".join(f"{i:4}" for i in range(rows * cols // 4 + cols)) # (four rows more than are seen)
  was = copied(new + long, "t.scrollToTop()")
  check("…that goes on below it: that too", was == long[:rows * cols], (len(was), was.count("\n")))


def test_with_a_mouse(served, page, check):
  """Nothing of it: no bar, the size and the font it had, the focus by itself"""
  page.goto(served)
  page.wait_for_selector("#ready", timeout=15000)
  check("no bar", page.locator(".slurp-keys:visible").count() == 0)
  box = lambda e: page.get_by_test_id(e).evaluate("(e) => [e.offsetHeight, getElement(Number(e.id.slice(3))).terminal.options.fontSize, e.parentElement.offsetHeight]")
  check("a shell's height is what it was, its font too", box("shell")[:2] == [page.viewport_size["height"] - 192, 15], box("shell"))
  check("a login as large as its columns and rows", page.get_by_test_id("login").evaluate("(e) => { const s = e.querySelector('.xterm-screen'); return s.clientHeight === e.clientHeight && s.clientWidth > 800 && e.scrollWidth === e.clientWidth; }"))
  page.get_by_role("button", name="Login's focus").click()
  page.wait_for_function("document.activeElement.closest('[data-testid=login]')", timeout=3000)
  check("a terminal takes the keys by itself", True)
  page.get_by_role("button", name="Check…").click()
  page.wait_for_function("document.querySelector('[data-testid=ssh-check] .xterm-rows')?.textContent.includes('passphrase')", timeout=10000)
  text = page.locator("[data-testid=ssh-check] .xterm-rows").inner_text()
  check("the check at 100 columns and 30 rows, focused", text.startswith("size 30 100") and page.evaluate("!!document.activeElement.closest('[data-testid=ssh-check]')"), text[:40])
  page.keyboard.type("abc")
  page.keyboard.press("Enter")
  page.wait_for_function("document.querySelector('[data-testid=ssh-check] .xterm-rows').textContent.includes('got abc')", timeout=10000)
  page.wait_for_timeout(300)
  check("…it keeps the focus when it ended", page.evaluate("!!document.activeElement.closest('.xterm')"))
