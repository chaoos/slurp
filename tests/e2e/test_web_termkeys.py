"""The page's terminals under a finger in a real browser (web/termkeys.py; Playwright; a finger that moves or rests and a
keyboard that composes words only in Chromium: they are sent through its protocol): the bytes of each key of the bar, Ctrl for the next key, also with a keyboard
that composes words, the focus that stays, a finger that scrolls (the lines above, a full-screen program, a program that
takes the mouse), the terminal over the keyboard (a stub of what a phone's browser says of it), the size of one in a
dialog, Paste and Copy; with a mouse there is nothing of it. On a page of its own (termkeys_page.py); a shell at a phone's
size against the lab: test_web_shells.py."""
import contextlib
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
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1"

# what a phone's keyboard does to a field reaches the page at once (Phone.at_once): no timer of the page runs in between, as it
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

# how much the terminals sent (Phone.sent waits for that much)
COUNTS = """() => {
  const typed = slurpKeys.typed;
  window.sentOnes = 0;
  slurpKeys.typed = (id, d) => { const sent = typed(id, d); if (sent) sentOnes++; return sent; };
}"""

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
    self.page.evaluate(COUNTS)
    self.settled()
    self.protocol = self.context.new_cdp_session(self.page) if name == "chromium" else None
    self.shell, self.login = self.page.get_by_test_id("shell"), self.page.get_by_test_id("login")
    self.bar = self.page.get_by_test_id("keys").first
    self.holding = False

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
    """What the terminal sent, once nothing more comes (and all of it is here: a busy computer takes its time)"""
    was, end = None, time.monotonic() + 15
    while (now := self.page.text_content("#sent")) != was or (len(json.loads(now)) < self.page.evaluate("sentOnes") and time.monotonic() < end):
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

  def place(self, text):
    """Where a text of the shell's is on the screen"""
    return self.page.evaluate("""(text) => { const rows = document.createTreeWalker(document.querySelector('[data-testid=shell] .xterm-rows'), NodeFilter.SHOW_TEXT);
      while (rows.nextNode()) { const at = rows.currentNode.data.indexOf(text), range = document.createRange();
        if (at < 0) continue;
        range.setStart(rows.currentNode, at); range.setEnd(rows.currentNode, at + text.length);
        const r = range.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; } }""", text)

  @contextlib.contextmanager
  def at_once(self):
    """No timer of the page runs meanwhile, as when it is busy"""
    held, self.holding = self.holding, True
    if not held:
      self.page.evaluate("atOnce(true)")
    yield
    if not held:
      self.page.evaluate("atOnce(false)")
      self.holding = False

  def step(self, change):
    """A step of Android's keyboard: a key without a name goes down (229), change(): what it does to the field, the key goes up"""
    key = {"windowsVirtualKeyCode": 229, "key": "Unidentified"}
    with self.at_once():
      self.protocol.send("Input.dispatchKeyEvent", {"type": "rawKeyDown", **key})
      change()
      self.protocol.send("Input.dispatchKeyEvent", {"type": "keyUp", **key})

  def compose(self, text, back=0, end=None, caret=None):
    """…it shows a word it composes (each word, until a space). back: so many characters before the caret (before end) belong
    to it, it took them back; caret: where in the word it is (at its end)"""
    end = end or self.page.evaluate("document.activeElement.value.length")
    place = {"replacementStart": end - back, "replacementEnd": end} if back else {}
    caret = len(text) if caret is None else caret
    self.step(lambda: self.protocol.send("Input.imeSetComposition", {"text": text, "selectionStart": caret, "selectionEnd": caret, **place}))

  def commit(self, text):
    """…the word is over: that is in its place"""
    self.step(lambda: self.protocol.send("Input.insertText", {"text": text}))

  def erase(self):
    """…a backspace: a character goes"""
    self.step(lambda: self.page.evaluate("document.execCommand('delete')"))

  def bare(self, key):
    """…a character that it presses as a key: one of no key of a real keyboard (it has no code)"""
    for kind in ("keyDown", "keyUp"):
      self.protocol.send("Input.dispatchKeyEvent", {"type": kind, "key": key, "text": key if kind == "keyDown" else "", "windowsVirtualKeyCode": ord(key.upper())})

  def menu(self, command):
    """What the browser's menu does (Cut, DeleteBackward)"""
    key = {"key": "F24", "code": "F24", "windowsVirtualKeyCode": 135}
    self.protocol.send("Input.dispatchKeyEvent", {"type": "rawKeyDown", **key, "commands": [command]})
    self.protocol.send("Input.dispatchKeyEvent", {"type": "keyUp", **key})

  def field(self):
    return self.page.evaluate("document.activeElement.value")

  def caret(self, at, to=None):
    """…a finger on its space bar moves the caret: in the field, the shell's stays. to: it selects, from at to there"""
    self.page.evaluate("([at, to]) => document.activeElement.setSelectionRange(at, to)", [at, at if to is None else to])

  def chosen(self, at, to, *steps):
    """…in Firefox: what the keyboard is about to change is selected, then its key goes down, with no rest in between"""
    with self.at_once():
      self.caret(at, to)
      for step in steps:
        step()

  def sends(self, check, what, want, *steps):
    """…what the terminal sends in these steps is that"""
    n = len(self.sent())
    for step in steps:
      step()
    check(what, self.sent(n) == want, self.sent(n))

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


def android(p, check):
  """-> sends(what, want, *steps), and steps of such a keyboard: compose(text), commit(text), press(key), erase"""
  if p.protocol is None:
    pytest.skip("such a keyboard is sent through Chromium's protocol")
  return ((lambda *a: p.sends(check, *a)), (lambda *a, **k: lambda: p.compose(*a, **k)), (lambda text: lambda: p.commit(text)),
          (lambda key: lambda: p.page.keyboard.press(key)), p.erase)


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
  p.compose("mak")
  p.page.evaluate("window.ends = 0; document.addEventListener('compositionend', () => { ends++; }, true)")
  p.key("tab")
  check("a key of the bar within a word", p.sent(n) == ["mak", "\t"] and p.focused() == "shell", p.sent(n))
  check("…the word is over for the keyboard too (what it would put in its place is not what the shell has)", p.page.evaluate("ends") == 1, p.page.evaluate("ends"))
  for before in ("", "ls ", "ab"): # (nothing; a word that is over; one that is not)
    n = len(p.sent())
    if before.strip():
      p.compose(before.strip())
    if before.endswith(" "):
      p.commit(before)
    p.key("ctrl")
    p.compose("w")
    check(f"Ctrl, then a letter, after {before!r}: that key with Ctrl, at once, no backspace", "".join(p.sent(n)) == before + "\x17" and armed() == "false", p.sent(n))
    n = len(p.sent())
    p.compose("ls")
    p.commit("ls ")
    check("…the next word is a new one", "".join(p.sent(n)) == "ls ", p.sent(n))
  n = len(p.sent())
  p.key("ctrl")
  p.compose("make")
  off = armed()
  p.commit("make ")
  check("Ctrl and a word that is slid there: it goes as it is, Ctrl is off", p.sent(n) == ["make", " "] and off == "false", (p.sent(n), off))
  p.commit("ls")
  n = len(p.sent())
  p.key("ctrl")
  check("Ctrl leaves the word in the field", p.field().endswith("make ls"), repr(p.field()))
  p.compose("l", back=2)
  check("…a backspace into it is a backspace, not its first letter with Ctrl", p.sent(n) == ["\x7f"] and armed() == "false", (p.sent(n), armed()))


def test_androids_keyboard(phone, check):
  """It presses no keys, it changes the terminal's field, in Chrome as here: what is sent is what changed there, at once"""
  p = phone()
  sends, compose, commit, press, erase = android(p, check)
  p.shell.tap()
  check("it is asked for no suggestions", p.page.evaluate("document.activeElement.autocomplete") == "off")
  check("…it finds something before the caret (some do nothing for a backspace where nothing is)", p.field() == "\n" * 8, repr(p.field()))
  sends("before the terminal shows anything (a slow login): digits, then a word", ["12", "make", " "], commit("12"), compose("make"), commit("make "))
  p.write(p.shell, "$ ")
  sends("each letter of a word at once: a q in less waits for nothing", ["q", "u"], compose("q"), compose("qu"))
  check("…and is not shown over the screen (it may be a passphrase)", p.page.locator(".composition-view.active").count() == 0)
  sends("a space, a backspace over it", [" ", "\x7f"], commit("qu "), erase)
  sends("the word that is taken back is there once (then Chrome says that it is composed again: it is in the field, nothing changed)", [],
        lambda: p.page.evaluate("""() => { for (const [kind, data] of [["compositionstart", ""], ["compositionupdate", "qu"]])
          document.activeElement.dispatchEvent(new CompositionEvent(kind, {data, bubbles: true})); }"""))
  check("…also on the screen", p.page.locator(".composition-view.active").count() == 0)
  sends("…it gets shorter, and another one", ["\x7f", "i", "t"], compose("q", back=2), compose("qi"), compose("qit"))
  sends("…it is over", [" "], commit("qit "))
  sends("a word that is corrected", ["teh", "\x7f\x7fhe", " "], compose("teh"), compose("the"), commit("the "))
  sends("one that is over, and is corrected", ["\x7f\x7fis "], compose("this ", back=4), commit("this "))
  sends("Enter within a word", ["ls", "\r"], compose("ls"), press("Enter"))
  check("…and the field is not left empty", p.field() == "\n" * 8, repr(p.field()))
  sends("a backspace where the field has nothing of the line (after an Enter, an arrow)", ["\x1b[A"] + ["\x7f"] * 20,
        lambda: p.key("up"), *[erase] * 20)
  sends("…a word after it", ["x", "\x7f", "\x7f"], compose("x"), erase, erase)
  for name, key, want in (("Tab of the bar", lambda: p.key("tab"), "\t"), ("an arrow of the keyboard", press("ArrowLeft"), "\x1b[D")):
    sends(f"{name} after a word that is over", ["ls ", want], commit("ls "), key)
    check("…the field has nothing of what was before it (the keyboard would correct what the shell has changed)", p.field() == "\n" * 8, repr(p.field()))
  sends("a backspace that is a key (Samsung's), within a word: the word gets shorter in the field too", ["make", "\x7f", "\x7f", "p", " "],
        compose("make"), press("Backspace"), press("Backspace"), compose("map", back=2), commit("map "))
  for name, text, gone in (("a letter with a mark", "é", 1), ("a smiley", "😀", 1), ("a heart: two characters, one place", "\u2764\ufe0f", 1),
                           ("a digit in a box: three", "1\ufe0f\u20e3", 1), ("a family: three smileys, joined", "👨\u200d👩\u200d👧", 3),
                           ("England's flag: seven", "🏴" + "".join(chr(0xe0000 + ord(c)) for c in "gbeng\x7f"), 1)):
    sends(f"a backspace over {name}: what a shell has of it goes", [text, "\x7f" * gone], commit(text), erase)
  for name, text in (("a Korean syllable in parts", "\u1112\u1161\u11ab"), ("a letter with signs that are not seen", "a\u2060\ufeff")):
    sends(f"{name}, the last one goes, then one more: what is left anew, as a shell needs it", [text, "\x7f" + text[:2], "\x7f" + text[0]], commit(text), erase, erase)
  sends("a letter and its marks, one after the other: each alone (a DEL takes a letter with its marks in one program, a mark in another)",
        ["\u0e17", "\u0e35", "\u0e48", " "], compose("\u0e17"), compose("\u0e17\u0e35"), compose("\u0e17\u0e35\u0e48"), commit("\u0e17\u0e35\u0e48 "))
  sends("…one that goes again: the letter anew, as a shell needs it", ["e", "\u0301", "\x7fe"], compose("e"), compose("e\u0301"), compose("e"))
  press("Enter")()
  for name, mark in (("an accent", "\u0301"), ("a vowel of Thai", "\u0e35")):
    sends(f"{name} for the letter before, after an arrow: that alone, no Enter", ["ก", "\x1b[D", mark], compose("ก"), lambda: p.key("left"), compose(mark))
    sends("…taken back: a backspace, no Enter", ["\x7f"], compose(""))
    sends("…after a key of the bar, a real key: the same", ["\r", "a", "/", mark, "b", mark], press("Enter"), commit("a"), lambda: p.key("/"), commit(mark), press("b"), commit(mark))
    press("Enter")()
  sends("a digit that is a key: once", ["foo", "1", "b"], compose("foo"), commit("foo"), lambda: p.bare("1"), compose("b"))
  check("…it is in the field too, one word for the keyboard", p.field() == "\n" * 8 + "foo1b", repr(p.field()))
  press("Enter")()
  # (Firefox ends such a word by its key: the word is selected, the key puts the letter there)
  for word, end, want in (("q", "q", []), ("i", "I", ["\x7fI"])):
    sends(f"a word of one letter, {word}, that is over as {end}, a key", [word, *want, " "], compose(word), commit(word),
          lambda: p.caret(len(p.field()) - 1, len(p.field())), press(end), lambda: p.bare(" "))
  p.context.close()
  p = phone(permissions=["clipboard-read", "clipboard-write"])
  sends, compose, _, press, erase = android(p, check)
  p.page.evaluate("navigator.clipboard.writeText('df -h')")
  p.shell.tap()
  sends("the browser's own paste comes once", ["df -h"], press("Control+Shift+V"))
  p.page.evaluate("navigator.clipboard.writeText('teh cat')")
  sends("…a word of it is corrected: what is behind it is typed anew", ["teh cat", "\x7f" * 6 + "he cat"], press("Control+Shift+V"), compose("the", back=3, end=3))
  p.page.evaluate("navigator.clipboard.writeText('df -h')")
  sends("…and a backspace after it", ["\x7f"], erase)
  p.key("paste")
  p.page.wait_for_timeout(200)
  check("Paste of the bar: the field is not left empty", p.field() == "\n" * 8, repr(p.field()))
  sends("…a backspace after it", ["\x7f"], erase)
  p.page.evaluate("window.ends = 0; document.addEventListener('compositionend', () => { ends++; }, true)")
  sends("…within a word: it comes after it", ["ls", "df -h"], compose("ls"), lambda: p.key("paste"))
  check("…and the word is over for the keyboard too", p.page.evaluate("ends") == 1, p.page.evaluate("ends"))


def test_androids_keyboard_lines_and_the_caret(phone, check):
  p = phone()
  sends, compose, commit, press, erase = android(p, check)
  p.shell.tap()
  p.write(p.shell, "$ ")
  sends("two lines in a word's place: the word's end, both lines", ["one", "\rtwo"], compose("one"), commit("one\ntwo"))
  p.write(p.shell, "\x1b[?2004h") # (the shell is told what is pasted: it runs none of it)
  sends("lines of the keyboard's clipboard are pasted", ["\x1b[200~echo a\recho b\recho c\x1b[201~"], commit("echo a\necho b\necho c"))
  sends("…a backspace after them", ["\x7f"], erase)
  sends("…the last line at once, with its line break", ["\x7f" * 6], lambda: p.caret(len(p.field()) - 6, len(p.field())), erase)
  sends("…a word at once, an Enter that comes as text: they are typed", ["make", "\r"], commit("make"), commit("\n"))
  sends("…lines with Ctrl held: they are no key", ["\x1b[200~a\rb\x1b[201~"], lambda: p.key("ctrl"), commit("a\nb"))
  check("…which is off then", p.bar.locator('[data-key="ctrl"]').get_attribute("aria-pressed") == "false")
  p.page.keyboard.press("Enter")
  sends("…an Enter that comes as text, with nothing typed before it", ["\r"], commit("\n"))
  p.page.keyboard.press("Enter")
  sends("…a letter at the end of the first one, which the keyboard composes: that letter alone", ["\x1b[200~foo\rbar\x1b[201~", "x"], commit("foo\nbar"),
        lambda: p.caret(11), compose("foox", back=3, end=11))
  p.page.keyboard.press("Enter")
  p.write(p.shell, "\x1b[?2004l")
  # ---- the shell's cursor stays where it is, what is typed comes there
  for at in (2, 6, 10): # (among the lines that are always there, twice; within the word)
    p.compose("one")
    p.commit("one ")
    p.caret(at)
    sends(f"typed with the caret at {at}", ["x", "\x7f"], commit("x"), erase)
    p.page.keyboard.press("Enter")
  p.commit("foo bar")
  sends("a backspace with the caret behind an earlier word: one", ["\x7f"], lambda: p.caret(11), erase)
  p.page.keyboard.press("Enter")
  before = lambda n: lambda: p.page.evaluate("(n) => { const f = document.activeElement; f.setSelectionRange(f.selectionEnd - n, f.selectionEnd); }", n)
  sends("…among those lines, then more is erased at once than was typed: what was typed", ["ab", "\x7f\x7f"], lambda: p.caret(6), commit("ab"), before(4), erase)
  sends("…a letter there by no key", ["x"], lambda: p.caret(3), lambda: p.page.evaluate("document.execCommand('insertText', false, 'x')"))
  p.page.keyboard.press("Enter")
  sends("the end of a word in the place of all of it", ["sa", "\x7f\x7fa"], commit("sa"), before(2), commit("a"))
  p.page.keyboard.press("Enter")
  sends("the caret at the start of all: a backspace all the same", ["ls ", "\x7f", "\x7f", "x"], commit("ls "), lambda: p.caret(0), erase, erase, commit("x"))
  p.page.keyboard.press("Enter")
  p.commit("foo")
  sends("all that is in the field is selected, then a backspace: what was typed goes, no more", ["\x7f\x7f\x7f"], lambda: p.caret(0, 11), erase)
  check("…and the field is not left empty", p.field() == "\n" * 8, repr(p.field()))
  sends("…some of what was there before: one character (only the shell knows what it has there)", ["\x7f"], lambda: p.caret(4, 8), erase)
  sends("…all of it, then a word in its place", ["\x7fx", "y"], lambda: p.caret(0, len(p.field())), compose("x"), compose("xy"))
  p.page.keyboard.press("Enter")
  p.compose("hello")
  p.commit("hello world")
  p.caret(11) # (after "hel": the keyboard composes all of "hello")
  sends("a letter within an earlier word: that letter alone", ["x"], compose("helxlo", back=5, end=13, caret=4))
  sends("…and one more", ["y"], compose("helxylo", caret=5))
  sends("…a backspace there: one", ["\x7f"], compose("helxlo", caret=4))
  p.caret(20)
  sends("at the end again, by a menu: one too", ["\x7f"], lambda: p.menu("DeleteBackward"))
  p.page.keyboard.press("Enter")
  # ---- the caret within the word that is composed (a Japanese keyboard's arrows; Firefox tells of it as of a change)
  sends("a word that is composed with the caret at its start: it comes", ["かたな"], compose("かたな", caret=0))
  sends("…the caret goes on in it: nothing changed", [], compose("かたな", caret=2), compose("かたな", caret=1))
  sends("…another word in its place", ["\x7f\x7f\x7f刀"], commit("刀"))
  sends("…a letter in it", ["かな", "\x7fたな", "\x7f\x7f\x7fな"], compose("かな", caret=1), compose("かたな", caret=2), compose("な"))
  sends("…a word in its place that ends as it does", ["\x7fかな"], commit("かな"))
  p.page.evaluate("window.ends = 0; document.addEventListener('compositionend', () => { ends++; }, true)")
  sends("an arrow that is a key, within a word: it alone", ["helo", "\x1b[D", "l"], compose("helo"), press("ArrowLeft"), compose("l"))
  check("…the word is over for the keyboard too", p.page.evaluate("ends") == 1 and p.focused() == "shell", (p.page.evaluate("ends"), p.focused()))
  p.page.keyboard.press("Enter")
  p.commit("ls data")
  p.caret(11)
  sends("a word typed before the last one, letter by letter, and corrected: what was typed, the shell has it at the end", ["t", "e", "h", "\x7f\x7fhe "],
        compose("t"), compose("te", back=1, end=12), compose("teh", back=2, end=13), commit("the "))
  p.page.keyboard.press("Enter")
  p.commit("ls data")
  p.caret(11)
  sends("…to one that ends as it did: all of it", ["hten", "\x7f" * 4 + "then"], compose("hten"), compose("then", back=4, end=15))
  p.page.keyboard.press("Enter")
  p.commit("make")
  p.caret(8)
  sends("…one that begins with the letter that the text ends with: it alone", ["e", "c", "h"], compose("e"), compose("ec", back=1, end=9), compose("ech", back=2, end=10))
  p.page.keyboard.press("Enter")
  p.commit("teh cat")
  sends("an earlier word is corrected: what is behind it is typed anew", ["\x7f" * 6 + "he cat"], compose("the", back=3, end=11))
  p.page.keyboard.press("Enter")
  p.commit("goin home")
  sends("…one that gets a letter more, then one less: the caret was at the end, that was not typed there", ["\x7f" * 5 + "g home", "\x7f" * 6 + " home"],
        compose("going", back=4, end=12), lambda: p.caret(18), compose("goin", back=5, end=13))
  p.page.keyboard.press("Enter")
  p.commit("mak all")
  sends("…one that the keyboard selects, to put another in its place; then the same once more, by no key: nothing", ["\x7f" * 4 + "e all"], lambda: p.caret(8, 11), commit("make"),
        lambda: p.caret(8, 12), lambda: p.page.evaluate("document.execCommand('insertText', false, 'make')"))
  p.page.keyboard.press("Enter")
  p.commit("foo bar")
  sends("…one that a menu cuts, after a letter was typed at a caret that was moved, and erased", ["x", "\x7f", "\x7f" * 7 + "bar"],
        lambda: p.caret(12), commit("x"), erase, lambda: p.caret(8, 12), lambda: p.menu("Cut"))
  p.page.keyboard.press("Enter")
  p.commit("teh\ncat")
  sends("…but no line that is over", ["\x7f\x7fhe"], compose("the", back=3, end=11))
  p.page.keyboard.press("Enter")
  p.commit("foo bar")
  sends("a word before the others, the same as the last one: it alone", ["bar"], lambda: p.caret(8), commit("bar"))
  p.page.keyboard.press("Enter")
  p.commit("ls data")
  sends("…one that begins with the letter behind it, all at once (slid, a suggestion): its letters in their order", ["do "], lambda: p.caret(11), commit("do "))
  p.page.keyboard.press("Enter")
  p.commit("foo all")
  sends("one of two equal letters at the end goes, the caret between them: the shell's line is the field's; an earlier word is corrected: all behind it anew",
        ["\x7f", "\x7f" * 5 + "un al"], lambda: p.caret(14), erase, compose("fun", back=3, end=11))
  p.page.keyboard.press("Enter")
  p.commit("foo bar")
  sends("…of two that differ: the lines do from then on, also after a letter at the end; what is put right comes where the shell's cursor is",
        ["\x7f", "x", "\x7f\x7fun"], lambda: p.caret(14), erase, lambda: p.caret(14), commit("x"), compose("fun", back=3, end=11))
  p.page.keyboard.press("Enter")
  p.commit("gti ")
  sends("a letter typed there and erased again, as it came at the shell's cursor: both have the same line again",
        ["x", "\x7f", "\x7f" * 3 + "it "], lambda: p.caret(11), commit("x"), erase, compose("git", back=3, end=11))
  p.page.keyboard.press("Enter")
  p.commit("teh e\u0301")
  sends("…after an accent was taken away", ["\x7fe", "\x7f" * 4 + "he e"], erase, compose("the", back=3, end=11))
  p.page.keyboard.press("Enter")
  sends("…after two of the lines that are always there went at once", ["\x7f", "teh cat", "\x7f" * 6 + "he cat"], lambda: p.caret(6, 8), erase, commit("teh cat"),
        compose("the", back=3, end=9))
  p.page.keyboard.press("Enter")
  sends("…after one of them went with the first letters", ["a a a a", "\x7f\x7f", "\x7f" * 5 + "the a a"], commit("a a a a"), lambda: p.caret(7, 10), erase,
        compose("the", back=1, end=8))
  p.page.keyboard.press("Enter")
  undo = lambda: p.page.evaluate("document.execCommand('undo')")
  sends("…after one of them went, and an undo brought it back: that is no Enter", ["\x7f", "teh cat", "\x7f" * 6 + "he cat"], erase, undo, commit("teh cat"),
        compose("the", back=3, end=11))
  p.page.keyboard.press("Enter")
  p.write(p.shell, "\x1b[?2004h")
  sends("an undo that brings back a line of what was pasted: pasted again, with its line break", ["\x1b[200~echo a\recho b\x1b[201~", "\x7f" * 7, "\x1b[200~\recho b\x1b[201~", "\x7f"],
        commit("echo a\necho b"), before(7), erase, undo, lambda: p.caret(len(p.field())), erase)
  p.page.keyboard.press("Enter")
  sends("…that brings back its line break alone: pasted too, that is no Enter", ["\x1b[200~echo a\r\x1b[201~", "\x7f", "\x1b[200~\r\x1b[201~"], commit("echo a\n"), erase, undo)
  p.write(p.shell, "\x1b[?2004l")
  p.page.keyboard.press("Enter")
  p.commit("e")
  sends("…after an accent typed before the first letter, which the shell has on it: both went with one backspace there, with two here",
        ["\u0301", "\x7f\x7f", "teh cat", "\x7f" * 6 + "he cat"], lambda: p.caret(8), commit("\u0301"), lambda: p.caret(8, 10), erase, commit("teh cat"),
        compose("the", back=3, end=11))
  p.page.keyboard.press("Enter")
  p.context.grant_permissions(["clipboard-read", "clipboard-write"])
  p.page.evaluate("navigator.clipboard.writeText('teh cat')")
  def emptied():
    with p.at_once(): # (the field is not filled anew yet)
      p.caret(0, len(p.field()))
      p.erase()
      p.menu("Paste")
  for name, want, step in (("", [], lambda: p.menu("Paste")), (", all in its field was erased right before", ["\x7f"], emptied)):
    sends(f"…in what the browser itself pasted (a phone's bubble){name}", [*want, "teh cat", "\x7f" * 6 + "he cat"], step, compose("the", back=3, end=3))
    p.page.keyboard.press("Enter")
  p.commit("foo bar")
  p.caret(12)
  sends("a letter composed before the last word, and taken back", ["x", "\x7f"], compose("x", end=12), compose(""))


def test_androids_keyboard_in_firefox(phone, check):
  """Firefox selects what the keyboard is about to change before its key goes down: a word further back that it puts right, the
  letter that a backspace takes, but also the word at the caret for a letter more in it. Where the caret was before tells them apart"""
  p = phone()
  sends, compose, commit, press, erase = android(p, check)
  p.shell.tap()
  p.write(p.shell, "$ ")
  chosen = lambda *a: lambda: p.chosen(*a)
  for what, typed, at, want, *steps in (
    ("the caret at the end: a word further back gets a letter more", "goin home", None, ["\x7f" * 5 + "g home"], chosen(8, 12, compose("going"))),
    ("…one less", "theme park", None, ["\x7f" * 6 + " park"], chosen(8, 13, compose("them"))),
    ("…one out of it", "foo bar", None, ["\x7f" * 5 + " bar"], chosen(9, 10, erase)),
    ("…a word of one letter", "a owl", None, ["\x7f" * 4 + "n owl"], chosen(8, 9, compose("an"))),
    ("…two words at once", "goin hom now", None, ["\x7f" * 8 + "g hom now", "\x7f" * 4 + "e now"], chosen(8, 12, commit("going"), lambda: p.caret(14, 17), commit("home"))),
    ("the caret was moved behind that word: a letter more in it, one more, both go: at the shell's end", "foo bar", 11, ["x", "y", "\x7f", "\x7f"],
     chosen(8, 11, compose("foox")), compose("fooxy"), compose("foox"), compose("foo")),
    ("…into it", "foo bar", 10, ["x", "\x7f"], chosen(8, 11, compose("foxo", caret=3)), compose("foo", caret=2)),
    ("…into the last word, which is composed: in its place", "foo", 10, ["\x7fxo"], chosen(8, 11, compose("foxo", caret=3))),
    ("…a backspace", "foo bar", 11, ["\x7f"], chosen(10, 11, erase)),
    ("…a suggestion for that word, all at once: in its place", "mak all", 11, ["\x7f" * 4 + "e all"], chosen(8, 11, commit("make"))),
  ):
    p.commit(typed)
    if at:
      p.caret(at)
    sends(what, want, *steps)
    p.page.keyboard.press("Enter")
  # a key with Ctrl is no word: the field is left, and as the word ends by that Firefox says the change once more
  p.commit("foo bar")
  p.caret(11)
  p.page.evaluate("""() => { const f = document.activeElement; f.blur = () => { delete f.blur;
    for (const kind of ['beforeinput', 'input']) f.dispatchEvent(new InputEvent(kind, {inputType: 'insertCompositionText', data: 'c', bubbles: true}));
    f.blur(); }; }""")
  sends("Ctrl, then c at a caret that was moved: ^C, nothing of what is behind it", ["\x03"], lambda: p.key("ctrl"), compose("c"))


def test_androids_keyboard_and_what_is_selected(phone, check):
  """xterm.js puts what is selected on its screen into its field, for a mouse's menu: that is no text of the keyboard's, a
  backspace took a character for each of it"""
  p = phone()
  sends, compose, commit, press, erase = android(p, check)
  p.write(p.shell, "$ say hello world\r\n$ ")
  p.shell.tap()
  at, chosen = p.place("hello"), lambda: p.of(p.shell, "t.getSelection()")
  def twice():
    p.page.touchscreen.tap(*at)
    p.page.touchscreen.tap(*at)
    p.page.wait_for_timeout(100)
  for name, want, step in (("a backspace", ["\x7f"], erase), ("a backspace that is a key", ["\x7f"], press("Backspace")), ("a letter", ["x"], compose("x")),
                           ("a word", ["ls "], commit("ls ")), ("Cut of a menu", [], lambda: p.menu("Cut"))):
    twice()
    was = chosen()
    sends(f"a word is selected by two taps, then {name}", want, step)
    check("…(it was selected)", was == "hello", was)
  p.page.mouse.dblclick(*at)
  sends("by a mouse", ["\x7f"], erase)
  p.page.mouse.dblclick(*at)
  p.page.mouse.click(*at, button="right")
  p.page.wait_for_timeout(100)
  check("a mouse's menu finds the text", p.field() == "hello", repr(p.field()))
  sends("…and a backspace after it", ["\x7f"], erase)
  p.page.mouse.dblclick(*at)
  p.page.mouse.click(*at, button="right")
  sends("…its Cut", [], lambda: p.menu("Cut"))
  p.of(p.shell, "t.clearSelection()")
  p.page.evaluate("([x, y]) => document.elementFromPoint(x, y).dispatchEvent(new MouseEvent('contextmenu', {clientX: x, clientY: y, bubbles: true, cancelable: true}))", at)
  p.page.wait_for_timeout(100)
  check("a finger that rests where nothing is selected (a menu's event, no other): the field is not left empty", p.field() == "\n" * 8, repr(p.field()))


def test_androids_keyboard_in_a_program(phone, check):
  """A tap that the program gets, and a finger that scrolls in it, move its cursor as a key does: a word that is composed is over,
  and what is in the field is not what stands before that cursor (a correction, a held backspace took that many letters there)"""
  p = phone()
  sends, compose, commit, press, erase = android(p, check)
  p.shell.tap()
  p.page.evaluate("window.ends = 0; document.addEventListener('compositionend', () => { ends++; }, true)")
  tap, state = lambda: p.shell.tap(position={"x": 60, "y": 60}), lambda: (p.page.evaluate("ends"), p.field().strip("\n"), p.focused())
  p.compose("helo")
  tap()
  check("a tap at a prompt: the word goes on", state() == (0, "helo", "shell"), state())
  p.commit("hello ")
  p.write(p.shell, "\x1b[?1049h\x1b[?1000h\x1b[?1006h") # (vim with the mouse)
  for what, step, sent in (("a tap in vim", tap, "\x1b[<0;"), ("a finger that scrolls there", lambda: p.finger(0, 100, (200, 300)), "\x1b[<64;"),
                           ("…in a program that does not take the mouse", lambda: p.finger(0, 100, (200, 300)), "\x1b[A")):
    if sent == "\x1b[A":
      p.write(p.shell, "\x1b[?1000l\x1b[?1006l")
    n, (ends, *_) = len(p.sent()), state()
    p.compose("helo")
    step()
    got = p.sent(n)
    check(f"{what}, within a word: the word is over", got[0] == "helo" and got[1].startswith(sent) and state() == (ends + 1, "", "shell"), (got[:3], state()))
    p.commit("hello world")
    step()
    check("…after one that is over", state() == (ends + 1, "", "shell"), state())


def test_androids_keyboard_and_a_busy_page(phone, check):
  """What is typed meanwhile is handled before any timer; and what else ends with a word that nobody ends"""
  p = phone()
  sends, compose, commit, press, erase = android(p, check)
  p.shell.tap()
  p.write(p.shell, "$ ")
  def at_once(*steps):
    with p.at_once():
      for step in steps:
        step()
  sends("Enter within a word, an arrow, 20 backspaces: all come", ["ls", "\r", "\x1b[A"] + ["\x7f"] * 20, compose("ls"),
        lambda: at_once(press("Enter"), press("ArrowUp"), *[erase] * 20))
  p.page.evaluate("""() => { const other = Object.assign(document.createElement("input"), {id: "other", style: "position: fixed; top: 0; left: 0; z-index: 9999"});
    document.body.append(other); other.focus(); }""")
  p.compose("jo")
  p.page.evaluate("document.getElementById('other').remove()") # (a dialog that closes: Chrome says no compositionend)
  p.shell.tap()
  sends("a field elsewhere went while a word was composed in it: backspaces in the shell come", ["\r", "\x1b[A"] + ["\x7f"] * 20,
        lambda: at_once(press("Enter"), press("ArrowUp"), *[erase] * 20))


def test_a_tablets_keyboard(phone, check):
  """Real keys on Android: xterm.js takes them, and they mix with those of the keyboard on the screen"""
  p = phone(width=1024, height=768)
  sends, compose, commit, press, erase = android(p, check)
  p.shell.tap()
  p.write(p.shell, "$ ")
  sends("each comes once", ["d", "f", " ", "-", "H", "\x7f"], lambda: p.page.keyboard.type("df -H"), press("Backspace"))
  sends("…after a word of the other keyboard too", ["make ", "A", " ", "\x7f", "\x7f", "\x7f"], commit("make "), lambda: p.page.keyboard.type("A "), *[press("Backspace")] * 3)
  sends("…a change by no key at all after one (undo, a menu)", ["B", "\x7f"], press("B"), lambda: p.page.evaluate("document.execCommand('delete')"))
  sends("…a key press that puts nothing into the field (the Windows key and a letter, on Android), then a letter of the other keyboard", ["C", "x"], press("C"),
        lambda: p.page.evaluate("document.activeElement.dispatchEvent(new KeyboardEvent('keypress', {key: 'v', keyCode: 118, charCode: 118, metaKey: true, bubbles: true}))"),
        commit("x"))
  p.page.keyboard.press("Enter")
  sends("a capital, then words of the other keyboard, one of which is put right: what is behind it is typed anew", ["A", " teh cat", "\x7f" * 6 + "he cat"],
        press("A"), commit(" teh cat"), compose("the", back=3, end=13))
  p.page.keyboard.press("Enter")
  sends("Ctrl, Alt or the Windows key and a backspace are other keys", ["make", "\b", "\x1b\x7f", "\x7f"], compose("make"),
        press("Control+Backspace"), press("Alt+Backspace"), press("Meta+Backspace"))
  sends("AltGr and a letter, Enter: both come", ["q", "\r"], press("AltGraph"), press("q"), press("Enter"))
  sends("AltGr, a letter of the other keyboard: it comes once", ["a"], press("AltGraph"), commit("a"))
  for name, first in (("", []), (", after a word of the other keyboard", [commit("make")])):
    sends(f"AltGr, a backspace, Enter{name}: both come (xterm.js lets the key after AltGr pass)", [*["make"] * len(first), "\x7f", "\r"],
          *first, press("AltGraph"), press("Backspace"), press("Enter"))
  sends("…once: after it a backspace is again one of the word's in the field", ["make", "\x7f", "\x7f", "p"], compose("make"), press("Backspace"), press("Backspace"),
        compose("map", back=2))


def test_an_iphones_keyboard(phone, check):
  """It presses keys; a word it composes (Chinese, Japanese) is sent once it is over, as xterm.js does it (Chromium as an iPhone:
  its protocol composes)"""
  p = phone(user_agent=IPHONE)
  sends, compose, commit, press, erase = android(p, check)
  p.context.grant_permissions(["clipboard-read", "clipboard-write"])
  armed = lambda: p.bar.locator('[data-key="ctrl"]').get_attribute("aria-pressed")
  p.shell.tap()
  check("its field is as xterm.js made it", p.page.evaluate("[document.activeElement.autocomplete, document.activeElement.value]") == ["", ""])
  sends("typed before anything is shown there (a slow login): a word after digits comes as it is", ["12", "make "], commit("12"), compose("make"), commit("make "))
  p.write(p.shell, "$ ")
  p.page.evaluate("window.ends = 0; document.addEventListener('compositionend', () => { ends++; })")
  sends("a word that is composed is not sent yet", [], compose("mak"))
  sends("…a key of the bar: first the word, then the key", ["mak", "\t"], lambda: p.key("tab"))
  check("…the word is over for the keyboard too (it would go on with it, and send it once more)", p.page.evaluate("ends") == 1 and p.focused() == "shell",
        (p.page.evaluate("ends"), p.focused()))
  p.page.evaluate("navigator.clipboard.writeText('df -h')")
  sends("…Paste of the bar: first the word, then what is pasted", ["mak", "df -h"], compose("mak"), lambda: p.key("paste"))
  ctrl = lambda: p.key("ctrl")
  sends("Ctrl, then a letter that is only composed: that key with Ctrl, at once", ["\x03"], ctrl, compose("c"))
  check("…Ctrl is off", armed() == "false")
  sends("…the next word is a new one", ["ls "], compose("ls"), commit("ls "))
  sends("Ctrl and a letter after a word: that key alone, no backspace", ["\x17"], ctrl, compose("w"))
  sends("Ctrl and a word that is slid there: it goes as it is once it is over", ["make "], ctrl, compose("make"), commit("make "))
  check("…Ctrl is off then", armed() == "false")
  sends("Ctrl within a word: the word, then that key with Ctrl", ["ab", "\x0b"], compose("ab"), ctrl, compose("k"))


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
  if page.context.browser.browser_type.name == "chromium": # (its protocol composes)
    protocol, sent = page.context.new_cdp_session(page), lambda: json.loads(page.text_content("#sent"))
    page.get_by_test_id("shell").click()
    for text in ("n", "ni"):
      protocol.send("Input.imeSetComposition", {"text": text, "selectionStart": len(text), "selectionEnd": len(text)})
      page.wait_for_timeout(200)
    was = sent()
    protocol.send("Input.insertText", {"text": "\u4f60"})
    page.wait_for_timeout(300)
    check("an input method: nothing of what it composes, then what comes of it", was == [] and sent() == ["\u4f60"], (was, sent()))
    page.evaluate("window.left = 0; document.addEventListener('focusout', () => { left++; }, true)")
    protocol.send("Input.imeSetComposition", {"text": "ni", "selectionStart": 2, "selectionEnd": 2})
    page.wait_for_timeout(200) # (xterm.js notes by a timer how long it is)
    page.keyboard.press("Tab")
    page.wait_for_timeout(300)
    check("…a key within it: what is composed, then the key; the terminal has the focus all the time",
          sent() == ["\u4f60", "ni", "\t"] and page.evaluate("left") == 0, (sent(), page.evaluate("left")))
    protocol.send("Input.imeSetComposition", {"text": "", "selectionStart": 0, "selectionEnd": 0}) # (or the next click ends it, and this page scrolls to it)
  page.get_by_role("button", name="Check…").click()
  page.wait_for_function("document.querySelector('[data-testid=ssh-check] .xterm-rows')?.textContent.includes('passphrase')", timeout=10000)
  text = page.locator("[data-testid=ssh-check] .xterm-rows").inner_text()
  check("the check at 100 columns and 30 rows, focused", text.startswith("size 30 100") and page.evaluate("!!document.activeElement.closest('[data-testid=ssh-check]')"), text[:40])
  page.keyboard.type("abc")
  page.keyboard.press("Enter")
  page.wait_for_function("document.querySelector('[data-testid=ssh-check] .xterm-rows').textContent.includes('got abc')", timeout=10000)
  page.wait_for_timeout(300)
  check("…it keeps the focus when it ended", page.evaluate("!!document.activeElement.closest('.xterm')"))
