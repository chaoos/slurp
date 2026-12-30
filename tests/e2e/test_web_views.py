"""The web UI's views in a real browser (Playwright: Chromium, and the others with --browser), at a phone's size and wide,
over the fake core of the unit tests (views_page.py: no lab): what only a browser knows, i.e. what is in sight, what
scrolls, what a tap reaches. Against the lab: the other test_web_*.py, with and without SLURP_PHONE=1."""
import os
import re
import subprocess
import sys

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from browserkit import PULL, low_screen, phone_options, push  # noqa: E402
from linkkit import free_port  # noqa: E402
from pullkit import DONE  # noqa: E402
from views_page import DEEP, LINES, LOG, SCRIPT  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))

# an iPhone's rule in every browser (Safari up to iOS 26: WebKit refuses what is written after the tap; the browsers of a
# test let a page write at any time or never): a page writes to the clipboard during a tap only. What it writes is kept
DURING_A_TAP = """(() => {
  let tap = false;
  window.slurpCopied = [];
  window.addEventListener("click", () => { tap = true; setTimeout(() => { tap = false; }); }, true);
  const refused = () => Promise.reject(new DOMException("not during a tap", "NotAllowedError"));
  const keep = (text) => { window.slurpCopied.push(text); };
  Object.defineProperty(navigator, "clipboard", {configurable: true, value: {
    writeText: (text) => tap ? Promise.resolve(text).then(keep) : refused(),
    write: ([item]) => tap ? item.getType("text/plain").then((blob) => blob.text()).then(keep) : refused(),
  }});
})();"""


class Views:
  """The served web UI and a browser: a page (page()), at a phone's size or wide, and the view it shows (open())"""

  def __init__(self, url, proc, folder, pw, browser, name):
    self.url, self.proc, self.folder, self.pw, self.browser, self.name = url, proc, folder, pw, browser, name
    self.errors = []

  def page(self, phone=True, script=None, **options):
    """script: what runs in the page before slurp's"""
    base = phone_options(self.pw, self.name) | {"viewport": {"width": 390, "height": 844}} if phone else {"viewport": {"width": 1280, "height": 720}}
    context = self.browser.new_context(**base | options)
    context.set_default_timeout(10000)
    if script:
      context.add_init_script(script)
    page = context.new_page()
    page.on("pageerror", lambda e: None if str(e).startswith("ResizeObserver loop") else self.errors.append(str(e)))
    page.goto(self.url)
    page.locator(".slurp-subnav:visible").wait_for()
    page.wait_for_function("window.did_handshake === undefined || window.did_handshake") # (its socket is up: open() finds the page)
    self.shown = page
    return page

  def open(self, line):
    """Open a view in the page made last (views_page.py's names), once it is there"""
    before = self.shown.evaluate("window.opened ?? 0")
    self.proc.stdin.write(line + "\n")
    self.proc.stdin.flush()
    answer = self.proc.stdout.readline().strip()
    assert answer == "ok", f"{line}: {answer}"
    self.shown.wait_for_function("(n) => (window.opened ?? 0) > n", arg=before) # (a click right after it met the tab that was in front before)
    self.shown.wait_for_timeout(300) # (what it brings is drawn; what a test looks for it waits for)
    self.shown.wait_for_function("() => !document.querySelector('.q-dialog__inner--animating')") # (a dialog no longer moves)

  def write(self, name, text):
    """Written at the end of a file of the job's directory"""
    with open(os.path.join(self.folder, "results_of_the_long_run", name), "a") as f:
      f.write(text)

  def tab(self, name):
    """A tap (a click) on a tab, a tab's subtab"""
    self.shown.get_by_role("tab").filter(has_text=name, visible=True).first.click()
    self.shown.wait_for_timeout(200)


@pytest.fixture(scope="module")
def served(tmp_path_factory):
  """The web UI in a process of its own -> (its address, the process, its directory)"""
  folder = str(tmp_path_factory.mktemp("views"))
  env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HERE, "..", "..", "src"), os.environ.get("PYTHONPATH", "")]),
             **{name: os.path.join(folder, name.lower()) for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME")})
  env["SLURP_REFRESH_SECONDS"] = "590" # (as wide as a user's, and none of them comes within a test)
  env.pop("PYTEST_CURRENT_TEST", None) # (with it, NiceGUI takes its settings from its own test setup)
  port = free_port()
  with open(os.path.join(folder, "log"), "w") as log:
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, "views_page.py"), str(port), folder], env=env, text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
    try:
      if proc.stdout.readline().strip() != "ok":
        proc.wait(10)
        raise RuntimeError(open(os.path.join(folder, "log")).read()[-3000:])
      yield f"http://127.0.0.1:{port}/", proc, folder
    finally:
      proc.stdin.close()
      proc.wait(10)


@pytest.fixture
def views(served, browser_name, check):
  from playwright.sync_api import sync_playwright
  with sync_playwright() as pw:
    browser = getattr(pw, browser_name).launch()
    try:
      views = Views(*served, pw, browser, browser_name)
      yield views
      check("no error in the page", not views.errors, views.errors)
    finally:
      browser.close()

both_sizes = pytest.mark.parametrize("phone", [True, False], ids=["phone", "wide"])


@both_sizes
def test_a_view_comes_back_where_it_was(views, check, phone):
  """(a tap on a subtab scrolls to it first: a view left that way is at its top. What is opened from the middle of a view,
  and a tab of the header, which stays in sight, leave it where it is)"""
  page = views.page(phone)
  y = lambda: page.evaluate("Math.round(window.scrollY)")
  def gets(there):
    """Whether the page gets there, and stays (a view is shown a moment after it was asked for, on a busy machine a second)"""
    for _ in range(50):
      if there(y()):
        page.wait_for_timeout(100)
        if there(y()):
          return True
      page.wait_for_timeout(100)
    return False
  at = lambda place: gets(lambda now: now == place)
  def scroll(to):
    page.wait_for_function("y => document.documentElement.scrollHeight >= innerHeight + y", arg=to)
    page.evaluate("""y => new Promise((done) => { // (a browser tells of a scroll later, WebKit without a screen after 200 ms)
      if (Math.round(window.scrollY) === y) return done();
      window.addEventListener("scroll", () => setTimeout(done, 50), {once: true});
      window.scrollTo(0, y); })""", to)
  views.open("job 7001")
  scroll(450)
  views.open("job 7002")
  check("a job opened from another's middle: at its top", at(0), y())
  scroll(200)
  views.open("job 7001")
  check("back to the first: where it was", at(450), y())
  views.tab("daint")
  check("another tab: its list, at the top", at(0), y())
  views.tab("Local")
  check("…and back: the job, where it was", at(450), y())
  views.open("job 7002")
  check("…and the second", at(200), y())
  views.tab("jureca")
  check("a tab that is not connected: from its top", at(0), y())
  views.tab("Local")
  check("…and back", at(200), y())
  views.open("job 7001")
  page.get_by_text("submit_the_training.sh").filter(visible=True).last.click()
  page.locator(".cm-content:visible").wait_for()
  check("a file of the job: at its top", at(0), y())
  views.tab("job 7001")
  check("back to the job after one of its files: not at its top, where the file was tapped", gets(lambda now: now > 100), y())
  # a view opened from a dialog: Quasar holds the page while the dialog shows
  scroll(450)
  button = page.get_by_role("button", name="Placement").filter(visible=True)
  button.scroll_into_view_if_needed() # (as a click does; and while the dialog shows, the page is held at its top)
  page.wait_for_timeout(500)
  before = y()
  button.click()
  page.get_by_test_id("numa-guide").click()
  page.wait_for_function("document.qScrollPrevented !== true")
  page.wait_for_timeout(300)
  check("a guide opened from a dialog in the middle of the job: its top", gets(lambda now: now < 60), y())
  views.open("job 7001")
  check("…the job stayed where it was", at(before), (y(), before))


# (a tab's row stands still: Quasar moves it a while after a tab was closed, for a third of a second and longer, and a click whose ✕ moves is none)
STILL = """(tab) => new Promise((done) => { let timer; const again = () => { clearTimeout(timer); timer = setTimeout(done, 400); };
  tab.parentElement.addEventListener("scroll", again); again(); })"""

@both_sizes
def test_the_countdown_says_what_comes_next(views, check, phone):
  """The browser counts by itself, in the text of slurp's: what slurp says after that is seen (it stayed at its last time)"""
  page = views.page(phone)
  views.open("jobs")
  words = page.locator(".slurp-controls .slurp-countdown .block").filter(visible=True)
  counts = lambda: page.wait_for_function("(e) => /^\\d+:\\d\\d$/.test(e.textContent)", arg=words.element_handle())
  counts()
  first = words.inner_text()
  page.wait_for_function("([e, was]) => e.textContent !== was && /^\\d+:\\d\\d$/.test(e.textContent)", arg=[words.element_handle(), first])
  words.click()
  words.filter(has_text=re.compile("^off$")).wait_for()
  page.locator(".q-notification").first.wait_for(state="detached")
  words.click()
  counts()
  check("it counts, says off, and counts again", True)


@both_sizes
def test_the_chosen_tab_is_closed(views, check, phone):
  """…again and again, by its ✕: the tab chosen next is whole in its row, its ✕ too (what brings it there meets the closed
  one as well, which is in no row any more: an error in the page, see the fixture views)"""
  page = views.page(phone)
  names = [LOG, SCRIPT, "notes.md", "plain.md", "data.h5"]
  for name in names:
    views.open(f"file {name}")
  chosen = page.locator(".slurp-subnav:visible .q-tab--active")
  for name in reversed(names[1:]):
    check(f"{name} is the chosen one", name[:12] in chosen.inner_text(), chosen.inner_text())
    was, close = chosen.get_attribute("id"), chosen.locator(".q-btn")
    close.tap() if phone else close.click()
    page.wait_for_function("(id) => !document.getElementById(id)", arg=was)
    chosen.evaluate(STILL)
    at = chosen.evaluate("(e) => { const t = e.getBoundingClientRect(), r = e.parentElement.getBoundingClientRect(); return [t.left - r.left, r.right - t.right].map(Math.round); }")
    check(f"without {name}: the next one is whole in its row", min(at) >= -1, at)
  check("only the first file is left", LOG[:12] in chosen.inner_text(), chosen.inner_text())


# (what is selected in the pager, from a line to another; what is selected now)
SELECT = """([from, to]) => { const line = (n) => [...document.querySelectorAll('.slurp-pager [data-r]')].find((e) => e.offsetParent && e.dataset.r === String(n)).querySelector('.t').firstChild;
  const s = getSelection(); s.setBaseAndExtent(line(from), 0, line(to), 10); }"""
SELECTED = "getSelection().toString()"
# (the pager scrolled to a row, and drawn there: a browser tells of a scroll later, WebKit without a screen after 500 ms)
SCROLL = """(e, row) => new Promise((done) => { const was = e.scrollTop;
  e.addEventListener("scroll", () => requestAnimationFrame(() => requestAnimationFrame(done)), {once: true});
  e.scrollTop = row * 18;
  if (e.scrollTop === was) done(); })"""

def test_subtabs_are_closed_one_after_another(views, check):
  """…by taps at one place: the ✕ of the next one is there as soon as the last one is gone"""
  page = views.page()
  for name in ("file .", "file data.h5", "file notes.md"):
    views.open(name)
  page.wait_for_timeout(500) # (the row is still)
  subtabs = "[...document.querySelectorAll('.slurp-subnav .q-tab')].filter((t) => t.offsetParent).length"
  close, n = page.locator(".slurp-subnav:visible .q-tab--active .q-btn").bounding_box(), page.evaluate(subtabs)
  for k in (1, 2, 3):
    page.touchscreen.tap(close["x"] + close["width"] / 2, close["y"] + close["height"] / 2)
    try:
      page.wait_for_function(f"{subtabs} === {n - k}", timeout=3000)
    except Exception: # (the tap was lost)
      pass
    check(f"tap {k}: one less", page.evaluate(subtabs) == n - k, page.locator(".slurp-subnav:visible").inner_text())


@both_sizes
def test_a_selection_in_a_text_lasts(views, check, phone):
  """What is selected in the pager stays selected while one scrolls and while lines come: only the lines in sight are in
  the page, drawn again at each"""
  page = views.page(phone)
  views.open(f"file {LOG}")
  text = page.locator(".slurp-pager:visible")
  page.get_by_text("step     1  loss", exact=False).filter(visible=True).wait_for()
  scroll = lambda rows: text.evaluate(SCROLL, text.evaluate("e => e.scrollTop / 18") + rows)
  page.evaluate(SELECT, [3, 5])
  was = page.evaluate(SELECTED)
  check("(three lines selected, without the line numbers)", was.startswith("step     4  loss") and was.count("\n") == 2 and was.endswith("\nstep     6"), was)
  scroll(4)
  check("after a scroll it is selected as before", page.evaluate(SELECTED) == was, page.evaluate(SELECTED))
  scroll(300)
  check("…also after a long one", page.evaluate(SELECTED) == was, page.evaluate(SELECTED))
  drawn = page.locator(".slurp-pager:visible [data-r]").count()
  page.evaluate("""() => { const s = getSelection(), last = [...document.querySelectorAll('.slurp-pager [data-r]')].filter((e) => e.offsetParent).pop();
    s.extend(last.querySelector('.t').firstChild, 5); }""")
  scroll(100)
  got = page.evaluate(SELECTED).split("\n")
  check("a selection over many screens has every line of it, in order", len(got) > 300 and [int(line.split()[1]) for line in got[:-1]] == list(range(4, 3 + len(got))), (len(got), got[:3], got[-2:]))
  page.evaluate("getSelection().removeAllRanges()")
  scroll(1)
  check("without one only the lines near those in sight are in the page", 300 < drawn and page.locator(".slurp-pager:visible [data-r]").count() < 120,
        (drawn, page.locator(".slurp-pager:visible [data-r]").count()))
  # a followed file: lines come at the end
  page.get_by_role("button", name="Follow", exact=True).click()
  page.get_by_text(f"step  {LINES}  loss", exact=False).filter(visible=True).wait_for()
  page.evaluate(SELECT, [LINES - 4, LINES - 3])
  was = page.evaluate(SELECTED)
  views.write(LOG, "one more line\nand another\n")
  page.get_by_text("and another", exact=True).filter(visible=True).wait_for()
  check("lines come: what was selected still is", was.startswith("step") and page.evaluate(SELECTED) == was, (was, page.evaluate(SELECTED)))
  page.get_by_role("button", name="Stop following", exact=True).click()


def test_a_selection_dragged_out_of_a_text(views, check):
  """A drag with the mouse past an edge of the pager scrolls it: every line from where it began is selected, also where the
  other end is in what is beside the pager (over it: its buttons)"""
  page = views.page(phone=False)
  views.open(f"file {LOG}")
  text = page.locator(".slurp-pager:visible")
  page.get_by_text("step     1  loss", exact=False).filter(visible=True).wait_for()
  box = text.bounding_box()
  steps = lambda: [int(n) for n in re.findall(r"^step +(\d+)", page.evaluate(SELECTED), re.M)]
  whole = lambda got: len(got) > 45 and got == list(range(got[0], got[-1] + 1))
  brief = lambda got: (got[:1], got[-1:], len(got))
  def drag(row, column, y):
    """From a row to y, over or under the box, held there until 45 rows went by (the first is no longer near those in sight:
    it would not be drawn), and let go -> (what was selected, what is)"""
    began = text.evaluate("e => e.scrollTop")
    x, y0 = page.evaluate("""([row, column]) => { const e = [...document.querySelectorAll('.slurp-pager [data-r]')].find((e) => e.offsetParent && e.dataset.r === String(row));
      const b = e.querySelector('.t').getBoundingClientRect(); return [b.left + column, b.top + b.height / 2]; }""", [row, column])
    page.mouse.move(x, y0)
    page.mouse.down()
    page.mouse.move(x + 20, y, steps=8)
    for i in range(200): # (WebKit scrolls some 15 rows a second)
      if abs(text.evaluate("e => e.scrollTop") - began) > 45 * 18:
        break
      page.wait_for_timeout(50)
      page.mouse.move(x + 20 + i % 2, y)
    held = steps()
    page.mouse.up()
    page.wait_for_timeout(100)
    return held, steps()
  held, got = drag(3, 1, min(box["y"] + box["height"] + 12, 718))
  check("past the lower edge: every line from the one it began in", whole(held) and held[0] == 4, brief(held))
  check("…let go there", whole(got) and got[0] == 4, brief(got))
  text.evaluate(SCROLL, 0)
  check("…scrolled back to where it began: all of it still", steps() == got, brief(steps()))
  page.evaluate("getSelection().removeAllRanges()")
  text.evaluate(SCROLL, 300)
  held, got = drag(310, 100, box["y"] - 12)
  check("past the upper edge: every line down to the one it began in", whole(held) and held[-1] == 311, brief(held))
  check("…let go there", whole(got) and got[-1] == 311, brief(got))
  text.evaluate(SCROLL, 300)
  check("…scrolled back to where it began: all of it still", steps() == got, brief(steps()))


def test_a_click_and_a_click_with_shift(views, check):
  """They select from the one to the other, as anywhere in a browser, however far one scrolls between them"""
  page = views.page(phone=False)
  views.open(f"file {LOG}")
  text = page.locator(".slurp-pager:visible")
  page.get_by_text("step     1  loss", exact=False).filter(visible=True).wait_for()
  def click(row):
    page.mouse.click(*page.evaluate("""(row) => { const e = [...document.querySelectorAll('.slurp-pager [data-r]')].find((e) => e.offsetParent && e.dataset.r === String(row));
      const b = e.querySelector('.t').getBoundingClientRect(); return [b.left + 100, b.top + b.height / 2]; }""", row))
  click(3)
  text.evaluate(SCROLL, 300)
  page.keyboard.down("Shift")
  click(310)
  page.keyboard.up("Shift")
  got = page.evaluate(SELECTED).split("\n") # (of the first and the last line a part)
  check("every line between them", len(got) == 308 and [int(line.split()[1]) for line in got[1:-1]] == list(range(5, 311)), (len(got), got[:3], got[-2:]))
  page.evaluate("getSelection().removeAllRanges()")
  text.evaluate(SCROLL, 301)
  check("without them only the lines near those in sight are in the page", page.locator(".slurp-pager:visible [data-r]").count() < 120,
        page.locator(".slurp-pager:visible [data-r]").count())


def test_the_empty_lines_of_what_is_copied(views, check):
  """They are there (they were missing: what is a paragraph of its own in the file came right after the one before it)"""
  page = views.page(phone=False)
  name, text = f"empty_{views.name}.txt", "a heading\n\nsome words   \n\n\n   \nmore of them\n\nthe end of it"
  views.write(name, text + "\n")
  views.open(f"file {name}")
  page.get_by_text("the end of it", exact=True).filter(visible=True).wait_for()
  page.evaluate("""() => { const lines = [...[...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent).querySelectorAll('.t')].filter((e) => e.firstChild);
    const last = lines.at(-1).firstChild; getSelection().setBaseAndExtent(lines[0].firstChild, 0, last, last.length); }""")
  got = page.evaluate(SELECTED)
  check("the text as it is in the file", got == text, got)


def test_a_click_on_a_path_beside_many_emoji(views, check):
  """Of a line of thousands of letters slurp gets those around the click. The first or the last one was the half of an emoji now and then, and
  nothing was opened"""
  page = views.page(phone=False)
  name, path = f"emoji_{views.name}.jsonl", f"told_{views.name}.txt"
  views.write(path, "this is what was told\n")
  views.write(name, "\U0001f600" * 5001 + f" {path} " + "\U0001f600" * 6000 + "\n")
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function("(e) => e.textContent.length > 20000", arg=text, timeout=8000)
  for k in (3, 4): # (one of two letters is so far from the emoji that one of them is cut)
    at = text.evaluate("""(e, k) => { const t = e.querySelector('.t').firstChild, r = document.createRange(); r.setStart(t, k); r.setEnd(t, k + 1);
      e.scrollLeft += r.getBoundingClientRect().left - e.getBoundingClientRect().left - 300;
      const b = r.getBoundingClientRect(); return [b.x + b.width / 4, b.y + b.height / 2]; }""", 10003 + k)
    page.wait_for_timeout(200)
    page.mouse.click(*at)
    try:
      page.wait_for_function("() => [...document.querySelectorAll('.slurp-pager')].some((e) => e.offsetParent && e.textContent.includes('this is what was told'))", timeout=5000)
      opened = True
    except Exception:
      opened = False
    check(f"a click on letter {k} of the path opens it", opened)
    if opened:
      page.locator(".slurp-subnav:visible .q-tab--active .q-btn").click()
      page.wait_for_function("(e) => e.offsetParent", arg=text, timeout=5000)
      page.wait_for_timeout(300)


def test_a_click_on_a_path_as_lines_come_before_it(views, check):
  """The file one clicks on is opened, also when slurp and the page have other rows for a moment, as a part is read on before what is shown: it was
  the one that a line some rows further on names"""
  page = views.page(phone=False)
  name, path = f"names_{views.name}.log", lambda k: f"part_{k}_{views.name}.txt"
  for k in range(10):
    views.write(path(k), f"this is part {k}\n")
  views.write(name, "".join(f"line {k:04} wrote {path(k % 10)}\n" for k in range(1, 301)))
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function(LINE_IN_SIGHT, arg=f"line 0001 wrote {path(1)}", timeout=8000)
  text.evaluate("e => getElement(Number(e.id.slice(3))).prepend('before it\\n'.repeat(3), null, 10 ** 6)") # (slurp has them not)
  page.wait_for_timeout(300)
  page.mouse.click(*text.evaluate("""(e, word) => { const low = e.getBoundingClientRect().top + 40, r = document.createRange();
    const n = [...e.querySelectorAll('.t')].find((t) => t.textContent.includes(word) && t.getBoundingClientRect().top > low).firstChild, i = n.data.indexOf(word);
    r.setStart(n, i); r.setEnd(n, i + word.length); const b = r.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }""", path(4)))
  got = "none"
  try:
    page.wait_for_function("() => [...document.querySelectorAll('.slurp-pager')].some((e) => e.offsetParent && e.textContent.includes('this is part'))", timeout=8000)
    got = page.locator(".slurp-pager:visible").inner_text()
  except Exception:
    pass
  check("the file that was clicked on", "this is part 4" in got, got[:60])


def test_a_selection_out_of_sight_lasts(views, check):
  """What is selected stays selected while it is out of sight and the text around it changes, as the pager reads on in a
  file: lines before it, the first lines gone, lines after it; their numbers known, or not yet, and then come"""
  page = views.page(phone=False)
  views.open(f"file {LOG}")
  page.get_by_text("step     1  loss", exact=False).filter(visible=True).wait_for()
  def text(script): # (t: the pager's text, web/pagertext.js)
    page.evaluate("""(script) => { const e = [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent);
      const lines = (n, what) => Array.from({length: n}, (_, i) => what + ' line ' + i).join('\\n') + '\\n';
      new Function('t', 'lines', script)(getElement(Number(e.id.slice(3))), lines); }""", script)
    page.wait_for_timeout(50)
  for known, first in (("numbered", 1001), ("no numbers yet", None)):
    now = lambda rows: "null" if first is None else str(first + rows)
    text(f"t.load(lines(1500, 'first'), {now(0)}, 1, {{row: 614, col: 0, len: 0}})")
    page.evaluate(SELECT, [602, 604])
    was = page.evaluate(SELECTED)
    check(f"({known}: three lines selected)", was == "first line 602\nfirst line 603\nfirst line", was)
    for what, script in (
        ("lines come before it, read above it", f"t.scrollTo(100); t.look(); t.draw(); t.prepend(lines(400, 'earlier'), {now(-400)}, 2)"),
        ("…read below it", f"t.scrollTo(1400); t.look(); t.draw(); t.prepend(lines(300, 'still earlier'), {now(-700)}, 3)"),
        ("the first lines go, read below it", f"t.dropTop(500, {now(-200)}, 4)"),
        ("…read above it", f"t.scrollTo(200); t.look(); t.draw(); t.dropTop(150, {now(-50)}, 5)"),
        ("lines come after it", "t.append(lines(200, 'later'), 6, false)"),
        ("the numbers come (counted on the cluster)", "t.number(951)") if first is None else ("the numbers get a digit more", "t.append(lines(9000, 'last'), 7, false)")):
      text(script)
      got = page.evaluate(SELECTED)
      check(f"{known}: {what}", got == was, got[:80])


# (is this line of the text shown in sight, whole)
LINE_IN_SIGHT = """(line) => {
  const text = [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent), box = text.getBoundingClientRect();
  return [...text.querySelectorAll('[data-r]')].some((row) => { const r = row.getBoundingClientRect();
    return r.top >= box.top - 1 && r.bottom <= box.bottom + 1 && row.querySelector('.t').textContent === line; });
}"""

def test_a_text_left_before_it_is_there(views, check):
  """A big file is opened, or searched, and another subtab shown before the cluster has sent the text: looked at again it
  shows its end, or what was found, also when the numbers of its lines came meanwhile (they are counted after it)"""
  page = views.page()
  views.open(f"file {LOG}")
  page.get_by_text("step     1  loss", exact=False).filter(visible=True).wait_for()
  text = page.locator(".slurp-pager:visible").element_handle()
  for what, where, line in (("its end", "end", "line 4999"), ("what was found in it", {"row": 2500, "col": 0, "len": 4}, "line 2500")):
    views.tab("Jobs")
    text.evaluate("""(e, where) => { const t = getElement(Number(e.id.slice(3))); // (the pager's text, web/pagertext.js)
      t.load(Array.from({length: 5000}, (_, i) => 'line ' + i).join('\\n'), null, 10 ** 6, where); t.number(36700); }""", where)
    views.tab(LOG)
    page.wait_for_timeout(300)
    check(f"{what} is in sight", page.evaluate(LINE_IN_SIGHT, line), page.evaluate("[...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent).innerText")[:60])
  # one has read to the end of the part shown: what follows it comes while another subtab is shown, after the numbers of the lines
  text.evaluate("""(e) => getElement(Number(e.id.slice(3))).load(Array.from({length: 5000}, (_, i) => 'line ' + i).join('\\n') + '\\n', null, 10 ** 6, "end")""")
  page.wait_for_timeout(300)
  there = page.evaluate(LINE_IN_SIGHT, "line 4990")
  views.tab("Jobs")
  text.evaluate("""(e) => { const t = getElement(Number(e.id.slice(3)));
    t.number(36700); t.append(Array.from({length: 5000}, (_, i) => 'read on ' + i).join('\\n'), 10 ** 6, false); }""")
  views.tab(LOG)
  page.wait_for_timeout(300)
  check("what one read is in sight, not the end of what was read on", there and page.evaluate(LINE_IN_SIGHT, "line 4990"),
        page.evaluate("[...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent).innerText")[:60])


def test_what_one_reads_stays_in_sight(views, check):
  """A little above the end, as the box gets higher and lower again (a phone's keyboard closed and there again, a phone turned
  and turned back), and while lines come (Safari has whole pixels only)"""
  page = views.page()
  views.open(f"file {LOG}")
  page.get_by_text("step     1  loss", exact=False).filter(visible=True).wait_for()
  text = page.locator(".slurp-pager:visible").element_handle()
  low, high = {"width": 390, "height": 520}, {"width": 390, "height": 844}
  page.set_viewport_size(low)
  page.wait_for_timeout(300)
  text.evaluate("""(e) => getElement(Number(e.id.slice(3))).load(Array.from({length: 1000}, (_, i) => 'line ' + i).join('\\n'), 1, 10 ** 6, "top")""")
  first = "(e) => { const t = getElement(Number(e.id.slice(3))); return [t.lines[Math.floor(e.scrollTop / 18 + .5)], e.scrollTop]; }"
  for row in (965, 975, 985):
    text.evaluate(SCROLL, row)
    was = text.evaluate(first)
    for size in (high, low):
      page.set_viewport_size(size)
      page.wait_for_timeout(300)
    check(f"line {row}: the same is at the top again", was[0] == f"line {row}" and text.evaluate(first) == was, (was, text.evaluate(first)))
  # (a window that is dragged: higher and lower again before the browser draws)
  dragged = """async (e) => { const is = (what, how) => e.style.setProperty(what, how, 'important'); is('flex', 'none'); is('max-height', 'none');
    for (const high of ['500px', '200px']) { is('height', high); void e.scrollTop; }
    e.dispatchEvent(new Event('scroll')); await new Promise((done) => setTimeout(done, 200)); }"""
  let_go = "(e) => ['flex', 'max-height', 'height'].forEach((what) => e.style.removeProperty(what))"
  text.evaluate(SCROLL, 975)
  was = text.evaluate(first)
  text.evaluate(dragged)
  check("a window dragged: the same line is at the top", text.evaluate(first) == was, (was, text.evaluate(first)))
  text.evaluate(let_go)
  text.evaluate("(e) => getElement(Number(e.id.slice(3))).show('end')")
  page.wait_for_timeout(200)
  text.evaluate(dragged)
  check("…and the end stays in sight", page.evaluate(LINE_IN_SIGHT, "line 999"), text.evaluate(first))
  text.evaluate(let_go)
  text.evaluate(SCROLL, 500.3)
  was = text.evaluate(first)
  text.evaluate("(e) => { const t = getElement(Number(e.id.slice(3))); for (let i = 0; i < 200; i++) t.append('one more\\n', 10 ** 6, true); }")
  check("200 times lines came: nothing moved", text.evaluate(first) == was, (was, text.evaluate(first)))


def test_the_end_key_in_a_growing_log(views, check):
  """The browser scrolls to the end there was when the key was pressed, for a part of a second: lines came meanwhile"""
  page = views.page(phone=False)
  name = f"growing_{views.name}.log"
  views.write(name, "".join(f"line {k}\n" for k in range(1, 3001)))
  views.open(f"file {name}")
  page.get_by_role("button", name="Follow", exact=True).filter(visible=True).click()
  page.wait_for_function(LINE_IN_SIGHT, arg="line 3000", timeout=5000)
  text = page.locator(".slurp-pager:visible").element_handle()
  text.evaluate(SCROLL, 2500)
  text.focus()
  page.keyboard.press("End")
  text.evaluate("""(e) => new Promise((done) => { const t = getElement(Number(e.id.slice(3))); let n = 0;
    const more = setInterval(() => { t.append(`come ${++n}\\n`, t.gen, true); if (n === 5) { clearInterval(more); done(); } }, 40); })""")
  page.wait_for_timeout(500)
  check("End: at the end, also of what came meanwhile", page.evaluate(LINE_IN_SIGHT, "come 5"), page.evaluate("[...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent).innerText")[:60])


def test_a_match_stays_as_the_keyboard_comes(views, check):
  """Next, with the keyboard away, brings a match to the middle; then a tap into the search field: the match went out of sight, and Enter found
  one of those before it again. And the text is where it was once the keyboard has gone"""
  page = views.page()
  name = f"matches_{views.name}.log"
  views.write(name, "".join(f"line {k}{' needle' if k % 4 == 0 else ''}\n" for k in range(1, 401)))
  views.open(f"file {name}")
  field = page.get_by_placeholder("search", exact=True).filter(visible=True)
  field.fill("needle")
  MARKED = """(line) => { const e = [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent), m = e.querySelector('mark'); if (!m) return false;
    const b = e.getBoundingClientRect(), r = m.getBoundingClientRect(); return m.parentElement.textContent === line + ' needle' && r.top >= b.top - 1 && r.bottom <= b.bottom + 1; }"""
  def marked(line):
    try:
      page.wait_for_function(MARKED, arg=line, timeout=5000)
      return True
    except Exception:
      return False
  first = lambda: page.evaluate("""() => { const e = [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent), top = e.getBoundingClientRect().top + e.clientTop;
    return [...e.querySelectorAll('[data-r]')].find((r) => r.getBoundingClientRect().bottom > top + 4).querySelector('.t').textContent; }""")
  def high(height):
    page.set_viewport_size({"width": 390, "height": height})
    page.wait_for_timeout(400)
  for k in range(1, 26):
    page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
    page.wait_for_function(MARKED, arg=f"line {4 * k}", timeout=5000)
  read = first()
  high(480)
  check("the keyboard comes: the match is in sight", marked("line 100"), first())
  high(844)
  check("…it goes: the text is where it was", first() == read and marked("line 100"), (read, first()))
  high(480)
  field.press("Enter")
  check("it comes again, and Enter finds the one after it", marked("line 104"), first())
  read = first()
  high(844)
  check("found with the keyboard there: the text stays as that goes", first() == read and marked("line 104"), (read, first()))
  high(480)
  field.press("Enter")
  check("…and comes, and on to the next one", marked("line 108"), first())
  high(844)
  page.evaluate("[...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent).scrollBy(0, -126)")
  page.wait_for_timeout(300)
  read = first()
  high(480)
  check("who has scrolled since, the match still in sight, stays there", first() == read, (read, first()))
  high(844)
  check("…and there", first() == read, (read, first()))
  page.get_by_role("button", name="Top", exact=True).filter(visible=True).click()
  page.wait_for_timeout(300)
  field.fill("line 9")
  field.press("Enter")
  page.wait_for_timeout(300)
  page.get_by_role("button", name="Top", exact=True).filter(visible=True).click()
  page.wait_for_timeout(300)
  high(480)
  check("who has gone to the start since is there", first() == "line 1", first())


def test_run_again_while_a_match_is_held_in_sight(views, check):
  """Next brings a match to the middle, then a phone's keyboard comes, or the phone is turned: the match is held in sight. The command runs
  again (Watch) and says the same: that line is in sight still, also when it ran before the keyboard came. Those from before the keyboard were"""
  page = views.page()
  name = f"watched_{views.name}.txt"
  views.write(name, "".join(f"line {k}{' needle' * (k == 160)}\n" for k in range(1, 401)))
  views.open(f"output {name}")
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  def run_again():
    page.get_by_role("button", name="Run again", exact=True).first.evaluate("e => e.click()") # (on a phone it is there for a screen reader)
    page.wait_for_function("() => ![...document.querySelectorAll('.slurp-pager mark')].some((e) => e.offsetParent)") # (its text has come: nothing is marked in it)
  for what, width, height in (("the keyboard is there", 390, 480), ("the phone is turned", 844, 390)):
    sized = lambda: page.set_viewport_size({"width": width, "height": height})
    for how, steps in (("", (sized, run_again)), (", after the command ran again", (run_again, sized))):
      page.set_viewport_size({"width": 390, "height": 844})
      page.get_by_role("button", name="Top", exact=True).filter(visible=True).click()
      page.wait_for_timeout(300)
      page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
      page.wait_for_timeout(300)
      held = []
      for step in steps:
        step()
        page.wait_for_timeout(400)
        held.append(page.evaluate(LINE_IN_SIGHT, "line 160 needle"))
      check(f"{what}{how}: the line is in sight still", held == [True, True], (held, page.locator(".slurp-pager:visible").inner_text()[:30]))


# (the match shown: its row, whether it is in sight, and how far the text is scrolled sideways)
MATCH = """() => { const e = [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent), mark = e.querySelector('mark'); if (!mark) return null;
  const b = e.getBoundingClientRect(), m = mark.getBoundingClientRect(), row = mark.closest('[data-r]');
  return [Number(row.dataset.r), m.left >= row.querySelector('.n').getBoundingClientRect().right - 1 && m.right <= b.left + e.clientLeft + e.clientWidth + 1 && m.top >= b.top && m.bottom <= b.bottom, e.scrollLeft]; }"""
# (the text in sight: its lines that are not empty, those of which something is seen beside their number, and how far it is scrolled sideways)
SEEN = """(e) => { const b = e.getBoundingClientRect(), all = [...e.querySelectorAll('[data-r]')].filter((r) => { const x = r.getBoundingClientRect(); return x.top >= b.top - 1 && x.bottom <= b.bottom + 1 && r.querySelector('.t').textContent; });
  return [all.length, all.filter((r) => r.querySelector('.t').getBoundingClientRect().right > r.querySelector('.n').getBoundingClientRect().right).length, e.scrollLeft]; }"""

@both_sizes
def test_a_match_far_right_in_a_long_line(views, check, phone):
  """Next brings it into sight sideways too: it was beyond the box's edge, on a phone from column 40 on"""
  page = views.page(phone=phone)
  name = f"wide_{views.name}_{phone}.log"
  columns = [900, 10, 1200, 0, 260, 262] # (of the word in its line)
  views.write(name, "".join(f"{'x' * col}needle{'y' * 300}\n" + "short\n" * 100 for col in columns))
  views.open(f"file {name}")
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  for k, col in enumerate(columns):
    page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
    try:
      page.wait_for_function(f"(row) => ({MATCH})()?.[0] === row", arg=101 * k, timeout=5000)
    except Exception:
      pass
    got = page.evaluate(MATCH)
    check(f"the match at column {col} is in sight" + ("" if col > 20 else ", its line from the start"), got and got[:2] == [101 * k, True] and (col > 20 or got[2] == 0), got)


SLANTED = "(e, x) => new Promise((done) => { let n = 0; const on = () => { e.scrollBy(x, 30); if (++n < 50) requestAnimationFrame(on); else done(); }; on(); })"

@both_sizes
def test_from_a_match_far_right_to_elsewhere(views, check, phone):
  """…the lines there are in sight: they end before where the match stood, and only their numbers were seen, as if the file were empty"""
  page = views.page(phone=phone)
  name = f"from_{views.name}_{phone}.log"
  views.write(name, "".join(f"line {k}\n" if k != 200 else "argument=value " * 40 + "needle\n" for k in range(1, 401)))
  views.open(f"file {name}")
  button = lambda name: page.get_by_role("button", name=name, exact=True).filter(visible=True)
  field = page.get_by_placeholder("search", exact=True).filter(visible=True)
  field.fill("needle")
  text = page.locator(".slurp-pager:visible").element_handle()
  def gone(what, there, panned=0):
    button("Next").click()
    page.wait_for_timeout(300)
    far = text.evaluate(SEEN)[2]
    if panned:
      text.evaluate("(e, x) => { e.scrollLeft += x; }", panned)
      page.wait_for_timeout(100)
    what()
    try:
      reached = bool(page.wait_for_function(LINE_IN_SIGHT, arg=there, timeout=5000))
    except Exception:
      reached = False
    page.wait_for_timeout(300)
    got = text.evaluate(SEEN)
    return far > 1000 and reached and got[0] > 10 and got[1] == got[0], (far, reached, *got)
  def go_to():
    page.get_by_placeholder("a line (12000)", exact=False).filter(visible=True).fill("300")
    button("Go to").click()
  for what, does, there, *panned in (("Top", button("Top").click, "line 1"), ("Bottom", button("Bottom").click, "line 400"), ("Go to", go_to, "line 300"),
                                     ("Top, after a finger moved it a little sideways", button("Top").click, "line 1", -20),
                                     ("scrolled on by hand", lambda: text.evaluate("e => e.scrollBy(0, 1500)"), "line 290"),
                                     ("…not quite straight, as with two fingers on a touchpad", lambda: text.evaluate(SLANTED, -3), "line 290"),
                                     ("…and far to the side by then, a long swipe", lambda: text.evaluate(SLANTED, -16), "line 290"),
                                     ("the key Home", lambda: text.press("Home"), "line 1"),
                                     *([] if phone else [("read again", button("Reload").click, "line 1")])):
    ok, got = gone(does, there, *panned)
    check(f"{what}: the lines are in sight", ok, got)
  button("Next").click()
  page.wait_for_timeout(300)
  far = text.evaluate("e => e.scrollLeft")
  views.open(f"file {name}")
  page.wait_for_timeout(700)
  got = page.locator(".slurp-pager:visible").evaluate(SEEN)
  check("opened again it is where it was", got[1] == 1 and got[2] == far, (far, *got))
  text = page.locator(".slurp-pager:visible").element_handle()
  button("Top").click()
  page.wait_for_timeout(300)
  button("Next").click()
  page.wait_for_timeout(300)
  far = text.evaluate("e => e.scrollLeft")
  text.evaluate("e => e.scrollBy(0, 36)")
  page.wait_for_timeout(300)
  check("…not as long as its line is in sight", text.evaluate("e => e.scrollLeft") == far > 1000, (far, text.evaluate("e => e.scrollLeft")))
  text.evaluate("e => { e.scrollLeft = 30; }")
  button("Top").click()
  page.wait_for_timeout(300)
  check("…nor from where one has scrolled sideways since", text.evaluate("e => e.scrollLeft") == 30, text.evaluate("e => e.scrollLeft"))


def test_a_long_swipe_from_a_match_far_right(views, check):
  """…that is not quite straight, and rests where another line is as long: the next swipe leaves that line, and the lines are in sight. So are
  they when the swipe went on over that line, and further aside meanwhile than half the page is wide, and when another subtab was opened while the
  text still glided. In Safari, where the text goes back to the lines' start only once it rests, nothing but their numbers was, for good"""
  page = views.page()
  name = f"swipe_{views.name}.log"
  long, down, frames = "argument=value " * 40 + "needle " + "and the rest of it " * 20, 40, 40
  views.write(name, "".join(f"line {k} {long if k in (60, 60 + down * frames // 18) else ''}\n" for k in range(1, 401)))
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function(LINE_IN_SIGHT, arg="line 1", timeout=8000)
  button = lambda name: page.get_by_role("button", name=name, exact=True).filter(visible=True)
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  jobs = page.locator(".slurp-subnav:visible .q-tab").filter(has_text="Jobs").first.element_handle()
  swipe = """(e, [x, y, n, leaves]) => new Promise((done) => { let i = 0;
    const on = () => { e.scrollBy(x, y); if (++i < n) requestAnimationFrame(on); else { leaves?.click(); done(); } }; on(); })"""
  def seen():
    page.wait_for_timeout(700)
    return text.evaluate(SEEN)
  safari = page.context.browser.browser_type.name == "webkit"
  for x in (6, -6) if safari else (0,): # (elsewhere it goes back in the middle of the swipe, which goes on to the side then)
    button("Top").click()
    page.wait_for_timeout(300)
    button("Next").click()
    page.wait_for_timeout(300)
    text.evaluate(swipe, [x, down, frames, None])
    rests = seen()
    text.evaluate(swipe, [0, down, 20, None])
    got = seen()
    check(f"{x} px aside at each step, and on: the lines are in sight", (rests[2] > 500 or not safari) and got[0] > 10 and got[1] == got[0], (rests, got))
  for x in (18, -18) if safari else ():
    button("Top").click()
    page.wait_for_timeout(300)
    button("Next").click()
    page.wait_for_timeout(300)
    text.evaluate(swipe, [x, down, frames * 2, None])
    got = seen()
    check(f"{x} px aside at each step, over that line and on: the lines are in sight", got == [got[0], got[0], 0] and got[0] > 10, got)
  button("Top").click()
  page.wait_for_timeout(300)
  button("Next").click()
  page.wait_for_timeout(300)
  text.evaluate(swipe, [0, down, 20, jobs])
  page.wait_for_function("(e) => !e.offsetParent", arg=text, timeout=5000)
  page.wait_for_timeout(500)
  views.open(f"file {name}")
  got = seen()
  check("another subtab while it glides, and back: the lines are in sight", got[0] > 10 and got[1] == got[0], got)


# (each [x, y, how many] of steps, px to the right and down: the next one once the pager has been told of the last one, WebKit without a screen tells
# it late; at once where nothing moves)
STEPS = """(e, steps) => new Promise((done) => { const all = steps.flatMap(([x, y, n]) => Array(n).fill([x, y])), on = () => { const s = all.shift(); if (!s) { done(e.scrollLeft); return; }
  const x = e.scrollLeft, y = e.scrollTop; e.scrollBy(s[0], s[1]);
  if (e.scrollLeft === x && e.scrollTop === y) on(); else e.addEventListener("scroll", () => requestAnimationFrame(on), {once: true}); }; on(); })"""
WIDE = lambda k: " ".join(f"m{c:02d}={k * c % 997:03d}" for c in range(1, 40))

def test_where_a_swipe_comes_to_rest(views, check):
  """A finger that swipes up or down takes the text to the side too, on an iPhone as far as it goes. Where the lines end before that they are in sight
  once it rests: nothing but their numbers was, for good, some swipes on from a match far right, each only a bit aside, or one that went more
  aside for a moment, as a thumb does; or where one had gone back in the match's line before, to read how it begins. And what a swipe takes
  along is no place one has chosen, so Bottom shows how the lines begin. But a column of a table that one has gone to on purpose stays"""
  page = views.page(phone=True)
  name, long = f"rest_{views.name}.log", "argument=value " * 9 + "needle " + "and the rest of it " * 3
  views.write(name, "".join(f"line {k} {WIDE(k) if k in range(250, 291) or k > 360 else long if k in range(60, 141, 20) else ''}{' total' * (k == 400)}\n" for k in range(1, 661)))
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function(LINE_IN_SIGHT, arg="line 1", timeout=8000)
  press = lambda name: (page.get_by_role("button", name=name, exact=True).filter(visible=True).click(), page.wait_for_timeout(400))
  word, line = page.get_by_placeholder("search", exact=True).filter(visible=True), page.get_by_placeholder("a line (12000)", exact=False).filter(visible=True)
  word.fill("needle")
  def found():
    press("Top")
    press("Next")
    return text.evaluate("e => e.scrollLeft")
  def swiped(*steps):
    text.evaluate(STEPS, steps)
    page.wait_for_timeout(700)
    return text.evaluate(SEEN)
  whole = lambda got: got == [got[0], got[0], 0] and got[0] > 10
  far, seen = found(), [swiped([-6, 40, 12]) for _ in range(6)]
  check("3 px aside for 20 px down, six swipes: the lines are in sight", far > 500 and all(s[1] for s in seen) and whole(seen[-1]), (far, seen))
  far, got = found(), swiped([-8, 80, 47], [-30, 10, 5], [-8, 80, 12])
  check("over a block of wide lines, more aside than down for a moment there: the lines are in sight", far > 500 and whole(got), (far, got))
  far, back, got = found(), swiped([-30, 0, 10])[2], swiped([0, 80, 25])
  check("300 px back in that line, a rest, then straight down: the lines are in sight", far > back > 100 and whole(got), (far, back, got))
  far, back = found(), swiped([-30, 0, 10])[2]
  press("Bottom")
  end, got = text.evaluate(SEEN), swiped([0, -180, 32])
  check("…Bottom, then up: there as long as something is in sight there", far > back > 100 and end[1] >= end[0] - 1 and end[2] == back and whole(got), (far, back, end, got))
  for back in (250, 210):
    far, on, got = found(), swiped([25, 0, 10])[2], swiped([-back // 10, 0, 10])[2]
    press("Bottom")
    end = text.evaluate(SEEN)
    check(f"250 px on in that line, to read the rest of it, and {back} back: at the end the lines from their start", (on, got, end[2]) == (far + 250, far + 250 - back, 0) and end[1] >= end[0] - 1, (far, on, got, end))
  far = found()
  column = text.evaluate(STEPS, [[0, 180, 33], *[step for _ in range(4) for step in ([50, 0, 3], [1, 2, 1])]])
  text.evaluate("e => e.dispatchEvent(new Event('scroll'))") # (one that goes nowhere, as of a line that comes at the end of a followed log)
  page.wait_for_timeout(700)
  press("Bottom")
  got = text.evaluate(SEEN)
  check("a column gone to in the table before the text had come to rest: it is there at the end", column > 500 and abs(got[2] - column) < 2 and got[1] >= got[0] - 1, (far, column, got))
  press("Top")
  line.fill("160")
  press("Go to")
  got = swiped([40, 0, 15], [0, 80, 6])
  check("a flick to the side, and down before the text has come to rest: the lines are in sight", whole(got), got)
  line.fill("500")
  for what, pan, want in (("60 px aside by a swipe: at the end the lines from their start", [], 0), ("120 px aside on purpose, then 60 by a swipe: there at the end", [[20, 0, 6]], 180)):
    press("Go to")
    panned, rests = swiped(*pan)[2], swiped([6, 40, 10])
    press("Bottom")
    got = text.evaluate(SEEN)
    check(f"nothing looked for, {what}", panned == len(pan) * 120 and rests[2] == panned + 60 and rests[1] >= rests[0] - 1 and got[2] == want, (panned, rests, got))
  word.fill("total")
  far, back, rests = found(), swiped([-26, 0, 10])[2], [swiped([5, 40, 12])[2] for _ in range(3)]
  press("Bottom")
  got = text.evaluate(SEEN)
  check("a column 260 px before a match at the end of the longest line, three swipes that go towards it: it is there at the end", abs(far - back - 260) < 1 and rests[-1] > far - 100 and abs(got[2] - rests[-1]) < 1,
        (far, back, rests, got))


def test_a_column_in_a_followed_log(views, check):
  """One has gone to a column of a table on purpose. It is there still when the next table comes, also after more lines than there is room for that
  end before it, and after the phone's keyboard was there: nobody has scrolled. But who swipes on while nothing is in sight there has the lines in
  sight"""
  page = views.page(phone=True)
  button = lambda name: page.get_by_role("button", name=name, exact=True).filter(visible=True)
  for swipes in (False, True):
    name = f"column_{views.name}_{swipes}.log"
    views.write(name, "".join(f"step {k} {WIDE(k)}\n" for k in range(1, 121)))
    views.open(f"file {name}")
    button("Follow").click()
    page.wait_for_timeout(500)
    text = page.locator(".slurp-pager:visible").element_handle()
    page.get_by_placeholder("search", exact=True).filter(visible=True).fill("m30=")
    button("Previous").click()
    page.wait_for_timeout(400)
    far = text.evaluate("e => e.scrollLeft")
    column = text.evaluate(STEPS, [[-35, 0, 12]])
    page.wait_for_timeout(300)
    button("Bottom").click()
    page.wait_for_timeout(400)
    views.write(name, "".join(f"short {k}\n" for k in range(1, 41)))
    page.wait_for_function("() => [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent).innerText.includes('short 40')", timeout=8000)
    page.wait_for_timeout(400)
    if swipes:
      text.evaluate(STEPS, [[0, -20, 6]])
      page.wait_for_timeout(500)
      got = text.evaluate(SEEN)
      check("a swipe up while nothing is in sight there: the lines are in sight", far > 1000 and got == [got[0], got[0], 0] and got[0] > 10, (far, column, got))
      continue
    size = page.viewport_size
    for less in (300, 0): # (the browser moves the text at its end, as there is more room again)
      page.set_viewport_size({**size, "height": size["height"] - less})
      page.wait_for_timeout(400)
    views.write(name, "".join(f"step {k} {WIDE(k)}\n" for k in range(121, 161)))
    page.wait_for_function("() => [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent).innerText.includes('step 160')", timeout=8000)
    page.wait_for_timeout(400)
    got = text.evaluate(SEEN)
    check("the column is there when the next table comes", far > 1000 and 500 < column < far - 400 and got[2] == column and got[1] >= got[0] - 1, (far, column, got))


def test_next_while_the_text_glides(views, check):
  """Next, pressed in the middle of a long swipe, finds the word below what is in sight there. It was looked for from where the swipe began"""
  page = views.page()
  name = f"glide_{views.name}.log"
  views.write(name, "".join(f"line {k}{' needle' if k % 50 == 0 else ''}\n" for k in range(1, 1001)))
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function(LINE_IN_SIGHT, arg="line 1", timeout=8000)
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  page.wait_for_timeout(300)
  # (each step once the pager has been told of the last one: WebKit without a screen tells it late)
  row = text.evaluate("""(e, next) => new Promise((done) => { let n = 0;
    const on = () => { if (++n > 40) { next.click(); done(Math.floor(e.scrollTop / 18)); return; }
      e.addEventListener("scroll", () => requestAnimationFrame(() => requestAnimationFrame(on)), {once: true}); e.scrollBy(0, 90); }; on(); })""",
    page.get_by_role("button", name="Next", exact=True).filter(visible=True).element_handle())
  page.wait_for_function("() => [...document.querySelectorAll('.slurp-pager mark')].some((e) => e.offsetParent)", timeout=8000)
  found = page.evaluate(MATCH)
  check("the one below what was in sight", row == 200 and found[0] >= 149, (row, found))


def test_a_match_found_in_a_glide_stays_in_sight(views, check):
  """Next, pressed while the text still glides, shows a match far right in a long line. It is in sight still once the phone is turned upright, also
  after a swipe that was not quite straight, as none is: its last pixels to the side were counted after the match was shown, as if one had left it"""
  page = views.page(phone=True)
  page.set_viewport_size({"width": 844, "height": 390})
  name = f"glide_aside_{views.name}.log"
  line = " argument=value" * 12 + " needle" + " and the rest of it" * 6
  views.write(name, "".join(f"line {k}{line if k % 100 == 0 else ''}\n" for k in range(1, 401)))
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function(LINE_IN_SIGHT, arg="line 1", timeout=8000)
  button = lambda name: page.get_by_role("button", name=name, exact=True).filter(visible=True)
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  for step in ([2, 3], [2, 4], [3, 5]):
    button("Top").click()
    page.wait_for_timeout(300)
    # (the text glides on until the match is there; it ends the glide)
    text.evaluate("""(e, [next, x, y]) => new Promise((done) => { let n = 0; const on = () => { if (++n === 10) next.click(); if (e.querySelector("mark") || n > 600) { done(); return; }
      e.addEventListener("scroll", () => requestAnimationFrame(on), {once: true}); e.scrollBy(x, y); }; on(); })""", [button("Next").element_handle(), *step])
    page.wait_for_timeout(500)
    sideways = page.evaluate(MATCH)
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    upright = page.evaluate(MATCH)
    page.set_viewport_size({"width": 844, "height": 390})
    page.wait_for_timeout(300)
    check(f"after steps of {step} px: in sight, held sideways and upright", sideways[1] and upright[1] and upright[2] > sideways[2] > 300, (sideways, upright))


def test_next_as_the_text_bounces_at_its_top(views, check):
  """In Safari the text goes some lines further than its top after a flick, and comes back: its scroll is below 0 then (no browser of the tests does
  so: it is made so here). Next, pressed then, finds the first match, not the one in the last lines"""
  page = views.page()
  name = f"bounce_{views.name}.log"
  views.write(name, "".join(f"line {k}{' needle' if k in (60, 400) else ''}\n" for k in range(1, 401)))
  views.open(f"file {name}")
  page.wait_for_function(LINE_IN_SIGHT, arg="line 1", timeout=8000)
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  text = page.locator(".slurp-pager:visible").element_handle()
  text.evaluate("""(e) => { Object.defineProperty(e, "scrollTop", {configurable: true, get: () => -70, set: () => {}}); e.dispatchEvent(new Event("scroll")); }""")
  page.wait_for_timeout(500) # (the page has said by now what is in sight)
  text.evaluate("(e, next) => { next.click(); delete e.scrollTop; }", page.get_by_role("button", name="Next", exact=True).filter(visible=True).element_handle())
  page.wait_for_function("() => [...document.querySelectorAll('.slurp-pager mark')].some((e) => e.offsetParent)", timeout=8000)
  found = page.evaluate(MATCH)
  check("the one in line 60", found[:2] == [59, True], found)


def test_a_swipe_that_pulls_the_text_past_its_edge(views, check):
  """In Safari a finger that goes down and a bit to the side pulls the text past its right edge, and it comes back by itself once the finger is
  lifted (no browser of the tests does so: it is made so here). Nobody has gone to the side on purpose: Bottom and Top show how the lines begin,
  also after the next swipe, which goes a bit to the other side"""
  page = views.page(phone=True)
  name = f"edge_{views.name}.log"
  lines = [f"2030-01-01 12:{k // 60:02d}:{k % 60:02d} step {k} loss=0.{k * 37 % 1000:03d} lr=0.0003 and the rest of it" for k in range(1, 801)]
  views.write(name, "\n".join(lines) + "\n")
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function(LINE_IN_SIGHT, arg=lines[0], timeout=8000)
  press = lambda name: (page.get_by_role("button", name=name, exact=True).filter(visible=True).click(), page.wait_for_timeout(400))
  edge = text.evaluate("""(e) => { const left = Object.getOwnPropertyDescriptor(Element.prototype, "scrollLeft"); let past = 0;
    Object.defineProperty(e, "scrollLeft", {configurable: true, get() { return left.get.call(this) + past; }, set(x) { left.set.call(this, x); }});
    window.pulled = async (down, ...px) => { for (past of px) { e.scrollBy(0, down); e.dispatchEvent(new Event("scroll")); await new Promise((done) => setTimeout(done, 30)); } };
    return e.scrollWidth - e.clientWidth; }""")
  for what, on in (("", []), ("then a swipe that goes back a bit, ", [[-3, 40, 8]])):
    press("Top")
    text.evaluate(STEPS, [[8, 40, edge // 8 + 1]])
    page.evaluate("async () => { await pulled(40, 9, 18, 26, 32, 36); await pulled(0, 30, 24, 18, 12, 7, 6.2, 5.4, 4.6, 3.8, 3, 2.2, 1.4, .6, 0); }") # (slower and slower)
    page.wait_for_timeout(400)
    text.evaluate(STEPS, on)
    page.wait_for_timeout(400)
    left = text.evaluate("e => e.scrollLeft")
    ends = [(press(name), text.evaluate(SEEN))[1] for name in ("Bottom", "Top")]
    check(f"to the edge and past it, {what}Bottom, Top: the lines from their start", 40 < edge < 300 and abs(left - edge + 24 * len(on)) < 1 and [end[2] for end in ends] == [0, 0], (edge, left, ends))


@both_sizes
def test_the_same_error_far_right_in_many_lines(views, check, phone):
  """Next brings one far right; one scrolls on a bit, not quite straight, or moves the text to read the rest of the line, and what the next Next
  finds is in sight there: it stays, but that is still the place of the matches, not one's own. Further down the lines are in sight, which end
  before it; nothing but their numbers was. And Top and Bottom go to where the lines start, also when one of them is as long there"""
  page = views.page(phone=phone)
  name = f"errors_{views.name}_{phone}.log"
  views.write(name, "".join(("argument=value " * 40 + "needle" + " and the rest of it" * 12 if k % 60 == 0 else "argument=value " * 60 if k in (1, 400) else f"line {k}") + "\n" for k in range(1, 401)))
  views.open(f"file {name}")
  button = lambda name: page.get_by_role("button", name=name, exact=True).filter(visible=True)
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  text = page.locator(".slurp-pager:visible").element_handle()
  for what, across, down in (("not quite straight", -6, 72), ("to the rest of the line", 90, 0)):
    for where, does in (("further down", lambda: text.evaluate("e => e.scrollBy(0, 700)")), ("at the end", button("Bottom").click), ("at the top", button("Top").click)):
      button("Top").click()
      page.wait_for_timeout(300)
      button("Next").click()
      page.wait_for_timeout(300)
      text.evaluate("(e, by) => e.scrollBy(...by)", [across, down])
      page.wait_for_timeout(300)
      far = text.evaluate("e => e.scrollLeft")
      button("Next").click()
      page.wait_for_timeout(300)
      found = page.evaluate(MATCH)
      does()
      page.wait_for_timeout(500)
      got = text.evaluate(SEEN)
      check(f"{what}, Next, {where}: the lines are in sight", far > 1000 and found == [119, True, far] and got[0] > 10 and got[1] == got[0], (far, found, *got))


def test_lines_that_are_filled_with_blanks(views, check):
  """Some programs fill each line with blanks (a Fortran program that writes character(len=132)). From a match far right one scrolls on: the
  letters are in sight. The blanks beside them counted as something to see, and nothing but the numbers of the lines was"""
  page = views.page()
  name = f"filled_{views.name}.log"
  views.write(name, "".join(f"{'argument=value ' * 7 + 'needle' if k == 100 else f'line {k}':<132}\n" for k in range(1, 301)))
  views.open(f"file {name}")
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  page.wait_for_timeout(300)
  far = page.evaluate(MATCH)
  text = page.locator(".slurp-pager:visible").element_handle()
  text.evaluate(SCROLL, 130)
  page.wait_for_timeout(500)
  LETTERS = """(e) => { const b = e.getBoundingClientRect(), lines = [...e.querySelectorAll('[data-r]')].filter((r) => { const x = r.getBoundingClientRect(); return x.top >= b.top && x.bottom <= b.bottom && r.querySelector('.t').textContent.trim(); });
    return [lines.length, lines.filter((r) => { const letters = document.createRange(); letters.setStart(r.querySelector('.t').firstChild, 0); letters.setEnd(r.querySelector('.t').firstChild, 5); return letters.getBoundingClientRect().right > b.left; }).length, e.scrollLeft]; }"""
  got = text.evaluate(LETTERS)
  check("their letters are in sight", far and far[1] and far[2] > 300 and got[0] > 10 and got[1] == got[0], (far, *got))
  text.evaluate("""(e) => { const s = getSelection(), rows = [...e.querySelectorAll('[data-r]')].filter((r) => r.offsetParent), r = rows[rows.length >> 1]; s.selectAllChildren(r); }""")
  check("…and a line is copied as it is in the file", len(page.evaluate("getSelection().toString()").strip("\n").lstrip("0123456789 ")) == 132, repr(page.evaluate("getSelection().toString()")))
  page.evaluate("getSelection().removeAllRanges()")
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle" + " " * 21)
  page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  page.wait_for_timeout(300)
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill(" " * 21)
  page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  page.wait_for_timeout(300)
  got = page.evaluate(MATCH), page.locator(".slurp-pager:visible mark").evaluate_all("all => all.map((e) => [e.textContent, e.offsetWidth > 100])")
  check("blanks that are looked for are marked", got[0] and got[0][1] and got[1] == [[" " * 21, True]], got)


def test_a_long_line_right_above_what_is_in_sight(views, check):
  """From a match far right one scrolls to the end of a log, where all lines are short and the one right above the box is long: they are in
  sight. That one counted, by a pixel at the box's edge, and nothing but the numbers of the lines was"""
  page = views.page()
  name = f"above_{views.name}.log"
  views.write(name, "".join(("argument=value " * 40 + "needle" * (k == 200) if k in (200, 374) else f"line {k}") + "\n" for k in range(1, 401)))
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  text.evaluate("""(e) => { const is = (what, how) => e.style.setProperty(what, how, 'important'); is('flex', 'none'); is('max-height', 'none');
    is('height', `${27 * 18 + e.offsetHeight - e.clientHeight}px`); }""") # (27 lines, no more and no less)
  page.wait_for_timeout(300)
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  page.wait_for_timeout(300)
  far = text.evaluate("e => e.scrollLeft")
  text.evaluate("e => e.scrollTo(e.scrollLeft, e.scrollHeight)")
  page.wait_for_timeout(400)
  got = text.evaluate(SEEN)
  check("they are in sight", far > 1000 and page.evaluate(LINE_IN_SIGHT, "line 375") and got[:2] == [26, 26], (far, *got))


@both_sizes
def test_run_again_beside_a_match_far_right(views, check, phone):
  """A command's output that is another now: the lines there are in sight, though they end before where the match stood. Nothing but their numbers was"""
  page = views.page(phone=phone)
  name = f"ps_{views.name}_{phone}.txt"
  def run(at):
    with open(os.path.join(views.folder, "results_of_the_long_run", name), "w") as f:
      f.write("".join(f"{k} python{' --argument=value' * 40 + ' needle' if k == at else f' run_{k}.py'}\n" for k in range(1, 201)))
  run(100)
  views.open(f"output {name}")
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  page.wait_for_timeout(300)
  text = page.locator(".slurp-pager:visible")
  far = text.evaluate("e => e.scrollLeft")
  check("(the match is far right)", far > 1000 and page.evaluate(MATCH)[:2] == [99, True], (far, page.evaluate(MATCH)))
  for what, at in (("the same again: still there", 100), ("its line is elsewhere now: the lines there are in sight", 190)):
    run(at)
    page.get_by_role("button", name="Run again", exact=True).first.evaluate("e => e.click()") # (on a phone it is there for a screen reader)
    page.wait_for_function("([at]) => getElement(Number([...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent).id.slice(3))).lines[at - 1].includes('needle')", arg=[at])
    page.wait_for_timeout(300)
    got = text.evaluate(SEEN)
    check(what, got[0] > 10 and (got[1:] == [1, far] if at == 100 else got[1] == got[0]), (far, *got))


@both_sizes
def test_a_place_sideways_chosen_by_hand(views, check, phone):
  """One has scrolled a wide table to its later columns, however slowly, and what Next finds is in sight there: they stay in sight, and are at the
  top, at the end, at a line gone to and once the file is read again. They were taken for the match's place, and the start of the lines came"""
  page = views.page(phone=phone)
  name = f"columns_{views.name}_{phone}.log"
  line = lambda k: f"line {k:<15}{'thread' if k % 100 == 50 else 'column':<39}{'needle' if k % 100 == 50 else 'column'} {'and more of it ' * 30}."
  views.write(name, "".join(line(k) + "\n" for k in range(1, 401)))
  views.open(f"file {name}")
  button = lambda name: page.get_by_role("button", name=name, exact=True).filter(visible=True)
  search = page.get_by_placeholder("search", exact=True).filter(visible=True)
  text = page.locator(".slurp-pager:visible").element_handle()
  if phone: # (a slow finger: slurp sees a move of one pixel each time)
    search.fill("thread")
    text.evaluate("""(e) => new Promise((done) => { let n = 0;
      const on = () => { if (++n % 3 === 0) e.scrollLeft += 1; if (e.scrollLeft < 80) requestAnimationFrame(on); else done(); }; on(); })""")
    page.wait_for_timeout(300)
    button("Next").click()
    page.wait_for_timeout(300)
    found = page.evaluate(MATCH)
    button("Bottom").click()
    page.wait_for_timeout(500)
    at = text.evaluate("e => e.scrollLeft")
    check("a slow finger, then Next and Bottom: the same columns are in sight", found and found[1:] == [True, 80] and at == 80, (found, at))
  search.fill("needle")
  def go_to():
    page.get_by_placeholder("a line (12000)", exact=False).filter(visible=True).fill("300")
    button("Go to").click()
  for what, does, there in (("Top", button("Top").click, 1), ("Bottom", button("Bottom").click, 400), ("Go to", go_to, 300),
                            *([] if phone else [("Reload", button("Reload").click, 1)])):
    text.evaluate("e => { e.scrollLeft = 330; }")
    page.wait_for_timeout(200)
    button("Next").click()
    page.wait_for_timeout(300)
    found = page.evaluate(MATCH)
    does()
    try:
      reached = bool(page.wait_for_function(LINE_IN_SIGHT, arg=line(there), timeout=5000))
    except Exception:
      reached = False
    page.wait_for_timeout(300)
    at = text.evaluate("e => e.scrollLeft")
    check(f"Next, then {what}: the same columns are in sight", found and found[1:] == [True, 330] and reached and at == 330, (found, reached, at))


def test_a_slip_to_the_side(views, check):
  """Two fingers on a touchpad that scroll down go some pixels to the side. That is no place one has chosen: at the next match, at the top and at the
  end the lines are seen from their start again; the first letter of each was cut from then on. A text a few letters wider than the window
  that one has moved to its right end stays there"""
  page = views.page(phone=False)
  button = lambda name: page.get_by_role("button", name=name, exact=True).filter(visible=True)
  search = page.get_by_placeholder("search", exact=True).filter(visible=True)
  def after(*presses):
    """The px to the side, now and after each of them"""
    at = [text.evaluate("e => e.scrollLeft")]
    for name in presses:
      button(name).click()
      page.wait_for_timeout(400)
      at.append(text.evaluate("e => e.scrollLeft"))
    return at
  name = f"slip_{views.name}.log"
  views.write(name, "".join(f"step {k:04}{' needle' if k % 60 == 0 else ''}{' and a long explanation of it' * 12 if k % 50 == 0 else ''}\n" for k in range(1, 601)))
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function(LINE_IN_SIGHT, arg="step 0001", timeout=8000)
  letters = text.evaluate("""(e) => { const line = e.querySelector('[data-r]'), t = line.querySelector('.t');
    return Math.ceil((e.clientWidth - line.querySelector('.n').getBoundingClientRect().width) / (t.getBoundingClientRect().width / t.textContent.length)); }""")
  box = text.bounding_box()
  page.mouse.move(box["x"] + 300, box["y"] + 200)
  for _ in range(6):
    page.mouse.wheel(2, 100)
    page.wait_for_timeout(16)
  page.wait_for_timeout(500)
  search.fill("needle")
  got = after("Next", "Next", "Top", "Bottom")
  check("a slip, then Next, Top and Bottom: the lines from their start", 5 < got[0] < 15 and got[1:] == [0, 0, 0, 0], got)
  name = f"slip_back_{views.name}.log"
  views.write(name, "".join(f"step {k:04} " + ("and a long explanation of it " * 9 if k == 50 else "") + ("needle" if k in (50, 90, 91, 200) else "") + "\n" for k in range(1, 401)))
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function(LINE_IN_SIGHT, arg="step 0001", timeout=8000)
  search.fill("needle")
  for press in ("Next", "Top", "Bottom"):
    button("Top").click()
    page.wait_for_timeout(300)
    button("Next").click()
    page.wait_for_timeout(400)
    far = text.evaluate("e => e.scrollLeft")
    text.evaluate("e => { e.scrollLeft = 0; }") # (back by hand, to see which line it is)
    page.wait_for_timeout(200)
    text.evaluate("e => e.scrollBy(10, 500)")
    page.wait_for_timeout(300)
    got = after(press)
    check(f"after a match far right too: a slip, then {press}", far > 500 and got == [10, 0], (far, *got))
  name = f"wider_{views.name}.log"
  views.write(name, "".join(f"line {k:04} {'needle' if k % 60 == 0 else 'column'} ".ljust(letters + 1, "=") + "|\n" for k in range(1, 401)))
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function("e => e.scrollWidth > e.clientWidth", arg=text, timeout=8000)
  text.evaluate("e => { e.scrollLeft = 10 ** 6; }")
  page.wait_for_timeout(300)
  search.fill("needle")
  got = after("Next", "Bottom", "Top")
  check("the last letters of a text that is a little wider than the window stay in sight", 25 < got[0] < 60 and got[1:] == got[:1] * 3, got)


def test_from_the_end_of_a_very_long_line(views, check):
  """One has read a long line to its end by hand, and Next finds a word in another part of the file, in sight where the browser has moved the
  text (it is less wide there): that is no place that one has chosen. Further down the lines are in sight; nothing but their numbers was"""
  page = views.page()
  name = f"longer_{views.name}.log"
  words = " word" * 11
  views.write(name, "".join(("x" * 10000 if k == 10 else "argument=value " * 20 + "needle at last" if k == 95000 else f"line {k:07}{words}") + "\n" for k in range(1, 100001)))
  views.open(f"file {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.wait_for_function(LINE_IN_SIGHT, arg=f"line 0000001{words}", timeout=8000)
  text.evaluate("e => { e.scrollLeft = 10 ** 6; }")
  page.wait_for_timeout(300)
  far = text.evaluate("e => e.scrollLeft")
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  page.wait_for_function("() => [...document.querySelectorAll('.slurp-pager mark')].some((e) => e.offsetParent)", timeout=8000)
  page.wait_for_timeout(300)
  found = page.evaluate(MATCH)
  text.evaluate(SCROLL, found[0] + 30)
  page.wait_for_timeout(500)
  got = text.evaluate(SEEN)
  check("they are in sight", far > 50000 and found and found[1] and found[2] > 1000 and got[0] > 10 and got[1] == got[0], (far, found, *got))


def test_a_key_as_a_watched_text_comes_again(views, check):
  """The key goes all its way, also from a match far right: in Safari the text ended the browser's smooth scroll"""
  page = views.page(phone=False)
  name = f"long_{views.name}.txt"
  views.write(name, "".join(f"line {k}{' argument=value' * 40 + ' needle' if k == 1501 else ''}\n" for k in range(1, 3001)))
  views.open(f"output {name}")
  text = page.locator(".slurp-pager:visible").element_handle()
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  def match():
    page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  comes = """(e) => e.addEventListener('scroll', () => setTimeout(() => { const t = getElement(Number(e.id.slice(3)));
    t.load(t.lines.join('\\n'), t.first, t.gen, 'keep'); window.came = true; }, 60), {once: true})""" # (while the key's scroll is under way)
  for key, row in (("Home", 1500), ("PageDown", 1000), ("Home", None)):
    ways = []
    for again in (False, True):
      text.evaluate(SCROLL, row) if row else match()
      page.wait_for_timeout(300)
      page.evaluate("window.came = false")
      if again:
        text.evaluate(comes)
      text.press(key)
      page.wait_for_timeout(1200)
      ways.append(text.evaluate("e => e.scrollTop"))
    check(f"{key}{'' if row else ' from a match far right'}: as far as when nothing comes", page.evaluate("window.came") and abs(ways[1] - ways[0]) < 2
          and ways[0] != 18 * (row or 1500), ways)


def test_a_match_at_the_end_of_the_longest_line(views, check):
  """A phone is turned, to read more of the line, and turned back: the match is in sight still. In between the browser has moved the text, which
  is not as wide beside a wider box, and slurp took that for a scroll by hand"""
  page = views.page()
  name = f"longest_{views.name}.log"
  views.write(name, "".join("argument=value " * 12 + "needle\n" if k == 100 else f"line {k}\n" for k in range(1, 301)))
  views.open(f"file {name}")
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  for what, width, height in (("found", 390, 844), ("turned", 844, 390), ("turned back", 390, 844)):
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(400)
    got = page.evaluate(MATCH)
    check(f"{what}: it is in sight", got and got[:2] == [99, True] and got[2] > 200, got)


def test_a_match_after_emoji(views, check):
  """A browser counts an emoji as two letters, slurp as one: the letters before a match were marked, one for each of them"""
  page = views.page()
  name = f"rockets_{views.name}.log"
  views.write(name, "🚀🚀🚀 ERROR one\n" + "short\n" * 50 + "🚀" * 60 + " ERROR two\n")
  views.open(f"file {name}")
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("error")
  MARK = """() => { const e = [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent), m = e.querySelector('mark'); if (!m) return null;
    const b = e.getBoundingClientRect(), r = m.getBoundingClientRect(); return [Number(m.closest('[data-r]').dataset.r), m.textContent, r.left >= b.left && r.right <= b.right]; }"""
  for row in (0, 51):
    page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
    try:
      page.wait_for_function(f"(row) => ({MARK})()?.[0] === row", arg=row, timeout=5000)
    except Exception:
      pass
    page.wait_for_timeout(100)
    check(f"line {row + 1}: the word is marked, and in sight", page.evaluate(MARK) == [row, "ERROR", True], page.evaluate(MARK))


def test_a_match_near_the_edge_stays_in_sight(views, check):
  """…as the numbers of the lines come before them, counted when a part further down in a big file is shown, and as a phone that was held
  sideways is upright again: it was beyond the edge then"""
  page = views.page()
  name = f"edge_{views.name}.log"
  views.write(name, "".join("x" * (38 if k == 20 else 68) + "needle" + "y" * 60 + "\n" if k in (20, 60) else "short\n" for k in range(1, 201)))
  views.open(f"file {name}")
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  text = page.locator(".slurp-pager:visible").element_handle()
  number = lambda first: text.evaluate("(e, first) => getElement(Number(e.id.slice(3))).number(first)", first) # (as the pager does)
  SEEN = """() => { const e = [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent), b = e.getBoundingClientRect(), m = e.querySelector('mark').getBoundingClientRect();
    const n = e.querySelector('mark').closest('[data-r]').querySelector('.n')?.getBoundingClientRect().right ?? b.left; return [m.left >= n - 1 && m.right <= b.left + e.clientLeft + e.clientWidth + 1, Math.round(m.left), Math.round(m.right), e.scrollLeft]; }"""
  number(None)
  page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  page.wait_for_timeout(300)
  before = page.evaluate(SEEN)
  number(100000)
  check("the numbers come", before[0] and page.evaluate(SEEN)[0], (before, page.evaluate(SEEN)))
  text.evaluate("e => { e.scrollLeft = 100; }")
  at = text.evaluate("e => e.scrollLeft")
  number(None)
  check("…not where one has scrolled sideways since", text.evaluate("e => e.scrollLeft") == at > 0, at)
  page.set_viewport_size({"width": 844, "height": 390})
  page.wait_for_timeout(300)
  page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  page.wait_for_timeout(300)
  before = page.evaluate(SEEN)
  page.set_viewport_size({"width": 390, "height": 844})
  page.wait_for_timeout(400)
  check("the phone is turned", before[0] and page.evaluate(SEEN)[0], (before, page.evaluate(SEEN)))


def test_a_long_line_of_wide_letters(views, check):
  """…can be scrolled to its end, and stays there as lines come: a letter took one column, so of a line of Chinese half was out of reach"""
  page = views.page()
  END = """() => { const e = [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent), box = e.getBoundingClientRect(), r = e.querySelector('.t').getBoundingClientRect();
    return [Math.round(r.right - box.left), Math.round(box.width), Math.round(e.scrollLeft)]; }"""
  for name, line in (("chinese", "漢字" * 150), ("emoji", "😀" * 100), ("plain", "ab" * 150)):
    name = f"{name}_{views.name}.log"
    views.write(name, line + "\nshort\n")
    views.open(f"file {name}")
    page.wait_for_function("(line) => [...document.querySelectorAll('.slurp-pager')].some((e) => e.offsetParent && e.innerText.includes(line))", arg=line, timeout=5000)
    text = page.locator(".slurp-pager:visible").element_handle()
    text.evaluate("e => { e.scrollLeft = 10 ** 6; }")
    end, width, left = page.evaluate(END)
    check(f"{name}: its end is in sight", 0 < end <= width, (end, width, left))
    text.evaluate("e => { const t = getElement(Number(e.id.slice(3))); t.append('one more\\n', t.gen, true); }")
    page.wait_for_timeout(100)
    check("…and stays there as a line comes", page.evaluate(END) == [end, width, left], (page.evaluate(END), left))
    text.evaluate("e => { const t = getElement(Number(e.id.slice(3))); t.load(t.lines.join('\\n'), 1, t.gen, 'keep'); }") # (a command that is watched is run again)
    page.wait_for_timeout(100)
    check("…and as all of it comes again", page.evaluate(END) == [end, width, left], (page.evaluate(END), left))


def test_a_last_line_that_goes_on(views, check):
  """A program writes its last line anew (a progress bar), or goes on with it: it is one line, and all of it can be seen"""
  page = views.page()
  name = f"bar_{views.name}.log"
  views.write(name, "".join(f"line {k}\n" for k in range(1, 101)))
  views.open(f"file {name}")
  page.get_by_role("button", name="Follow", exact=True).filter(visible=True).click()
  LAST = """(end) => { const e = [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent), box = e.getBoundingClientRect(); e.scrollLeft = 10 ** 6;
    const text = [...e.querySelectorAll('.t')].at(-1), r = text.getBoundingClientRect();
    return text.textContent.endsWith(end) && r.bottom <= box.bottom && r.right <= box.right && r.right > box.left && text.textContent; }"""
  def last(end):
    try:
      return page.wait_for_function(LAST, arg=end, timeout=5000).json_value()
    except Exception:
      return None
  for k in (7, 8, 9):
    views.write(name, f"\r{k:>4}%|{'#' * k:<20}| {k}/100")
    got = last(f"{k}/100")
    check(f"{k} %: as it was written last", got == f"{k:>4}%|{'#' * k:<20}| {k}/100", got)
  views.write(name, "\nEpoch 1: ")
  for k in range(1, 4):
    views.write(name, "." * 60 + str(k))
    got = last(str(k))
    check(f"dots, {k}: the end of the line can be scrolled to", got == "Epoch 1: " + "".join("." * 60 + str(n) for n in range(1, k + 1)), got)


def test_a_match_in_a_progress_bar(views, check):
  """A program writes its bar in blocks, and a look brings the first half of it: the match stays in sight, as in a terminal, where the rest is as
  before until it is written over. Nothing but the numbers of the lines was in sight then. When the bar is cleared, the lines are a moment later,
  at once where it is written over with blanks, and when it begins anew the match is again"""
  page = views.page()
  bar = lambda k: f"\r{k:>4}%|{'#' * 60}| loss=0.{k}00, and more"
  LAST = "(line) => { const e = [...document.querySelectorAll('.slurp-pager')].find((e) => e.offsetParent); return [...e.querySelectorAll('.t')].at(-1).textContent === line; }"
  for size, lines in (("a long log", 100), ("a short one", 12)):
    name = f"loss_{views.name}_{lines}.log"
    views.write(name, "".join(f"line {k}\n" for k in range(1, lines + 1)) + bar(1))
    views.open(f"file {name}")
    page.get_by_role("button", name="Follow", exact=True).filter(visible=True).click()
    page.wait_for_function(LAST, arg=bar(1)[1:])
    page.get_by_placeholder("search", exact=True).filter(visible=True).fill("loss=")
    page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
    page.wait_for_timeout(300)
    text = page.locator(".slurp-pager:visible").element_handle()
    found, ats = page.evaluate(MATCH), []
    for k in (2, 3):
      for part, seen in ((bar(k)[:40], bar(k)[1:40] + bar(k - 1)[40:]), (bar(k)[40:], bar(k)[1:])):
        views.write(name, part)
        page.wait_for_function(LAST, arg=seen, timeout=5000)
        page.wait_for_timeout(250)
        ats.append(page.evaluate(MATCH))
    check(f"{size}: it stays in sight", found and found[1] and found[2] > 100 and ats == [found] * 4, (found, ats))
    for how, cleared, within in (("cleared", "\r\x1b[Kwait", 6000), ("written over with blanks", "\r" + " " * 200 + "\r", 2000)): # (as tqdm does, with leave=False)
      views.write(name, cleared)
      try:
        page.wait_for_function(f"(e) => {{ const [all, seen] = ({SEEN})(e); return all >= {min(lines, 20)} && seen === all; }}", arg=text, timeout=within)
      except Exception:
        pass
      got = text.evaluate(SEEN)
      check(f"{size}: the bar is {how}, the lines are in sight", got[0] >= min(lines, 20) and got[1] == got[0], got)
      views.write(name, bar(4))
      page.wait_for_function(LAST, arg=bar(4)[1:], timeout=5000)
      page.wait_for_timeout(250)
      again = page.evaluate(MATCH)
      check(f"{size}: …and the match, as it begins anew", again and again[:2] == found[:2] and again[2] > 100, (again, found))


def test_a_long_progress_bar(views, check):
  """A bar of 5.5 MB (an hour of it) with an error after it, followed: the error is in sight, and stays there. The bar is one line, so the
  text fits its box, and slurp read on: the end went, came again, went, for as long as the log was open"""
  page = views.page()
  name = f"hour_{views.name}.err"
  views.write(name, "".join(f"line {k}\n" for k in range(1, 201)) + "".join(f"\r{k / 550:6.2f}%|{'#' * 90}" for k in range(55001))
              + "\n" + "".join(f"after {k}\n" for k in range(1, 15)) + "THE ERROR\n")
  views.open(f"file {name}")
  page.get_by_role("button", name="Follow", exact=True).filter(visible=True).click()
  def seen(line):
    try:
      page.wait_for_function(LINE_IN_SIGHT, arg=line, timeout=8000)
      return True
    except Exception:
      return False
  check("its end is in sight", seen("THE ERROR"))
  away = 0
  for _ in range(40):
    page.wait_for_timeout(100)
    away += not page.evaluate(LINE_IN_SIGHT, "THE ERROR")
  check("…and stays there", away == 0, f"{away} of 40 looks without it")
  views.write(name, "AND ON\n")
  check("…and what is written from then on", seen("AND ON"))


def test_a_followed_log_stays_at_its_end(views, check):
  """…as its box gets another height (a phone that is turned, its keyboard, a window made lower bit by bit), and when the
  lines that were just being read come while another subtab is shown, or more than one read brings is written then"""
  page = views.page()
  name = f"followed_{views.name}.log"
  views.write(name, "".join(f"line {k}\n" for k in range(1, 3001)))
  views.open(f"file {name}")
  page.get_by_role("button", name="Follow", exact=True).filter(visible=True).click()
  def comes(line):
    views.write(name, "more\n" * 5 + line + "\n") # (several at a time, as a program writes them)
    return seen(line)
  def seen(line):
    try:
      page.wait_for_function(LINE_IN_SIGHT, arg=line, timeout=5000)
      return True
    except Exception:
      return False
  check("what is written is in sight", comes("OPENED"))
  text = page.locator(".slurp-pager:visible").element_handle()
  views.tab("Jobs")
  text.evaluate("e => getElement(Number(e.id.slice(3))).append('more\\n'.repeat(5) + 'READ BEFORE\\n', 10 ** 6, true)") # (what a read under way brings)
  views.tab(name)
  check("…and what came while another subtab was shown", seen("READ BEFORE"))
  for n, (what, sizes) in enumerate((("turned", [(844, 390)]), ("turned back", [(390, 844)]), ("with the keyboard", [(390, 520)]), ("without it", [(390, 844)]),
      ("made lower bit by bit", [(1280, h) for h in range(900, 380, -40)]), ("made higher again", [(1280, h) for h in range(400, 910, 40)]),
      ("from a wide window to a phone's", [(390, 844)]))):
    for width, height in sizes:
      page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(300)
    check(f"{what}: what is written is in sight", comes(f"NEW {n}"))
  text.evaluate("e => { e.scrollTop = 50 * 18; }")
  page.wait_for_timeout(300)
  page.set_viewport_size({"width": 844, "height": 390})
  views.write(name, "LATER\n")
  page.wait_for_function("e => getElement(Number(e.id.slice(3))).lines.includes('LATER')", arg=text)
  check("who reads further up stays there", page.evaluate(LINE_IN_SIGHT, "line 51") and not page.evaluate(LINE_IN_SIGHT, "LATER"))
  page.get_by_role("button", name="Bottom", exact=True).filter(visible=True).click()
  check("Bottom: at its end", seen("LATER"))
  page.wait_for_timeout(300) # (the page says where one is)
  views.tab("Jobs")
  views.write(name, "".join(f"much is written {k}\n" for k in range(60000)) + "THE END OF IT\n")
  views.tab(name)
  check("more than one read brings was written while another subtab was shown: its end is in sight", seen("THE END OF IT"))
  check("…and what is written from then on", comes("AND ON"))
  field = page.get_by_placeholder("search", exact=True).filter(visible=True)
  field.fill("AND ON")
  field.press("Enter")
  page.wait_for_function("() => [...document.querySelectorAll('.slurp-pager mark')].some((e) => e.offsetParent)")
  page.wait_for_timeout(300)
  views.write(name, "more\n" * 60)
  check("a match in its last lines does not hold it", comes("AFTER THE MATCH") and comes("AND AFTER THAT"))


def test_a_match_that_has_gone_up_in_a_followed_log(views, check):
  """…as lines come: they are in sight from their start, also as each new one comes, or a bar is written on and the match's line is the topmost
  one, most of it above the edge. Nothing but their numbers was then, in Safari for a moment each time"""
  page = views.page()
  name = f"up_{views.name}.log"
  views.write(name, "".join(f"line {k}\n" for k in range(1, 201)) + "argument=value " * 40 + "needle\n" + "more\n" * 3)
  views.open(f"file {name}")
  page.get_by_role("button", name="Follow", exact=True).filter(visible=True).click()
  page.wait_for_timeout(500)
  page.get_by_placeholder("search", exact=True).filter(visible=True).fill("needle")
  page.get_by_role("button", name="Next", exact=True).filter(visible=True).click()
  page.wait_for_timeout(300)
  found = page.evaluate(MATCH)
  text = page.locator(".slurp-pager:visible").element_handle()
  WATCH = "(e) => { window.farthest = 0; const look = () => { window.farthest = Math.max(window.farthest, e.scrollLeft); requestAnimationFrame(look); }; look(); }"
  edges = text.evaluate("e => e.offsetHeight - e.clientHeight")
  page.add_style_tag(content=f".slurp-pager {{ flex: none !important; max-height: none !important; height: {27.44 * 18 + edges}px !important; }}")
  views.write(name, "more\n" * 23 + "bar 0") # (228 lines: the first one in sight is the match's, from its 0.56 on)
  page.wait_for_function(LINE_IN_SIGHT, arg="bar 0", timeout=5000)
  page.wait_for_timeout(500)
  text.evaluate(WATCH)
  for k in range(1, 4):
    views.write(name, f"\rbar {k}")
    page.wait_for_function(LINE_IN_SIGHT, arg=f"bar {k}", timeout=5000)
    page.wait_for_timeout(300)
  top = text.evaluate("e => e.scrollTop / 18")
  check("a bar goes on below: from their start all the time", 200.5 < top < 200.6 and page.evaluate("window.farthest") == 0, (top, page.evaluate("window.farthest")))
  views.write(name, "\n" + "more\n" * 10 + "UP\n") # (its line is above the box then, and drawn still)
  page.wait_for_function(LINE_IN_SIGHT, arg="UP", timeout=5000)
  page.wait_for_timeout(500)
  page.evaluate("window.farthest = 0")
  for k in range(3):
    views.write(name, f"one {k}\n")
    page.wait_for_function(LINE_IN_SIGHT, arg=f"one {k}", timeout=5000)
    page.wait_for_timeout(300)
  farthest = page.evaluate("window.farthest")
  check("they are in sight from their start all the time", found and found[1] and found[2] > 1000 and farthest == 0, (found, farthest))


# ---- what a view is on a phone

BOX = "e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); }"

def fits(page):
  """Nothing makes the page wider than the screen"""
  return page.evaluate("document.documentElement.scrollWidth <= innerWidth")

# (are these words of an element's text to be read: not behind its edge, nor where the … of their line is)
READ = """(e, words) => {
  const text = e.firstChild, box = e.getBoundingClientRect(), from = text.data.indexOf(words), start = text.data.lastIndexOf("\\n", from) + 1;
  const rect = (a, b) => { const r = document.createRange(); r.setStart(text, a); r.setEnd(text, b); return r.getBoundingClientRect(); };
  const it = rect(from, from + words.length), line = rect(start, (text.data + "\\n").indexOf("\\n", from));
  return from >= 0 && it.top >= box.top - 1 && it.bottom <= box.bottom + 1 && it.right <= box.right + .5 - (line.right > box.right + .5 ? 11 : 0);
}"""

def test_the_header_says_how_the_connection_is(views, check):
  """A phone's header: whose connection it is, and under it how it is, beside all else that a header can have; a tap anywhere
  on it opens its window. On a wide page it is one line"""
  who = "user@daint.alps.cscs.ch"
  states = {f"● SSH {who} · 2400 ms · slow": "2400 ms · slow", f"SSH {who}: no answer for 34 s": "no answer for 34 s",
            f"SSH {who}: connection lost (Connection to daint.alps.cscs.ch closed by remote host.), reconnecting in 5 s": "connection lost"}
  page = views.page()
  words, header = page.get_by_test_id("connection"), page.locator("header")
  high = header.evaluate("e => e.offsetHeight")
  for line, state in states.items():
    views.open(f"connection {line}")
    for width in (390, 360, 320):
      page.set_viewport_size({"width": width, "height": 700})
      page.wait_for_timeout(100)
      what = state if width > 340 else state[:10] # (its first words on the narrowest)
      check(f"{width}: {what}", words.evaluate(READ, what), (words.inner_text(), words.evaluate(BOX)))
      got = header.evaluate("e => e.offsetHeight")
      check(f"{width}: …the header is as high as before, and not wider than the screen", got == high and fits(page), (got, high))
  page.locator("header .slurp-pill").tap(position={"x": 6, "y": 6})
  page.get_by_test_id("conn-title").wait_for()
  page.keyboard.press("Escape")
  page.set_viewport_size({"width": 844, "height": 390})
  page.wait_for_timeout(300)
  first = header.locator(".slurp-nav .q-tab").first.evaluate(BOX)
  check("held sideways: the tabs begin at the left, as the subtabs under them", first[0] < 20, first)
  page = views.page(False)
  for line in states:
    views.open(f"connection {line}")
    got = page.get_by_test_id("connection").inner_text()
    check("wide: the terminal's words, in one line", got == line, got)


def test_a_job_on_a_phone(views, check):
  page = views.page()
  views.open("job 7001")
  box = lambda text, **kw: page.get_by_text(text, **kw).filter(visible=True).first.evaluate(BOX)
  page.get_by_text("file00.dat").filter(visible=True).first.wait_for()
  check("nothing is wider than the screen", fits(page))
  page.evaluate(PULL, {})
  buttons = page.locator(".slurp-job-bar .q-btn:not(.slurp-pulled)").filter(visible=True) # (its Reload is out of sight)
  middles = sorted((t + b) / 2 for _, t, _, b in buttons.evaluate_all(f"all => all.map({BOX})"))
  lines = 1 + sum(b - a > 15 for a, b in zip(middles, middles[1:]))
  check("what can be done with it is in two lines, also while it loads again", lines == 2, (lines, middles, buttons.all_inner_texts()))
  page.wait_for_function(DONE)
  page.get_by_text("file00.dat").filter(visible=True).first.wait_for()
  label, value = box("WorkDir", exact=True), box("sbatch job1.sh")
  check("a label is beside its value", box("Submitted with", exact=True)[1] == value[1] and value[0] > label[0] + 90, (label, value))
  kind, note, path = box("script", exact=True), box("300 Bytes"), page.locator(".slurp-file-path", has_text="submit_the").evaluate(BOX)
  check("a file: what it is and its size in a line, its path under it, from the left edge", note[1] < path[1] and abs(note[1] - kind[1]) < 8 and path[0] == kind[0], (kind, note, path))
  presets = page.locator(".slurp-presets .q-btn").evaluate_all(f"all => all.map({BOX})")
  check("the presets are of a finger's size, apart from each other", len(presets) > 3 and all(b - t >= 40 and r - x >= 44 for x, t, r, b in presets)
        and all(a[2] + 4 <= b[0] for a, b in zip(presets, presets[1:]) if a[1] == b[1]), presets)
  command = page.get_by_placeholder("command, e.g. nvidia-smi").evaluate(BOX)
  check("the command to run on the nodes has a line of its own", command[2] - command[0] > 300, command)
  chart = page.locator(".slurp-plot .nicegui-echart").first
  chart.scroll_into_view_if_needed()
  place, said = chart.evaluate(BOX), page.locator(".slurp-plot-text").first.evaluate(BOX)
  check("a plot takes the whole line, its numbers over it in one", place[2] - place[0] > 350 and said[3] <= place[1] and said[3] - said[1] < 30, (place, said))
  page.get_by_text("300 Bytes").filter(visible=True).first.click()
  page.locator(".cm-content:visible").wait_for()
  check("a tap beside its path opens a file too", "submit_the_training.sh" in page.get_by_role("tab", selected=True).last.inner_text())
  views.open("job 7001")
  page.get_by_role("button", name="Placement").filter(visible=True).click()
  page.locator(".slurp-map", has_text="NUMA 3").wait_for()
  page.locator(".q-card:has(.slurp-map)").evaluate("e => { e.style.overflowWrap = 'anywhere'; }") # (as a phone's dialogs say of their texts)
  height, lines, wide = page.locator(".slurp-map").evaluate("m => [m.scrollHeight, m.textContent.trimEnd().split('\\n').length, m.scrollWidth > m.clientWidth + 20]")
  check("the map of a placement: a line of it is one line, it scrolls sideways", lines > 30 and height / lines < 26 and wide, (height, lines, wide))
  check("…down one scrolls the dialog, not the map in it", page.locator(".slurp-map").evaluate("m => m.scrollHeight - m.clientHeight") < 4)


def test_an_array_on_a_phone(views, check):
  page = views.page()
  views.open("array")
  ids = page.locator(".slurp-ids u:visible")
  ids.first.wait_for()
  check("nothing is wider than the screen", fits(page))
  buttons = page.locator(".slurp-array-buttons .q-btn:visible").evaluate_all(f"all => all.map({BOX})")
  info = page.locator(".slurp-array-top > .slurp-facts").evaluate(BOX)
  check("its buttons are over what is known of it, in three lines at most", max(b[3] for b in buttons) <= info[1] and max(b[3] for b in buttons) - min(b[1] for b in buttons) < 140
        and info[2] - info[0] > 350, (buttons, info))
  places = ids.evaluate_all(f"all => all.slice(0, 30).map({BOX})")
  over = lambda a, b: a[0] < b[2] and b[0] < a[2] and a[1] < b[3] - 2 and b[1] < a[3] - 2
  check("an id has room for a finger, none lies over another", all(b - t >= 34 and r - x >= 18 for x, t, r, b in places)
        and not any(over(a, b) for i, a in enumerate(places) for b in places[:i]), places[:4])
  ids.filter(has_text="17").first.click()
  page.get_by_role("tab", name="job 9600_17").wait_for()
  check("a tap on an id opens its task", page.get_by_role("tab", selected=True).last.inner_text().startswith("job 9600_17"))


def test_a_text_and_a_listing_fill_a_phone(views, check):
  page = views.page()
  scrolls = lambda: page.evaluate("document.documentElement.scrollHeight - innerHeight")
  views.open(f"file {LOG}")
  text = page.locator(".slurp-pager:visible")
  page.get_by_text("step     1  loss", exact=False).filter(visible=True).wait_for()
  left, top, right, bottom = text.evaluate(BOX)
  check("a text: the page itself does not scroll, the text reaches to the end of the screen", fits(page) and scrolls() == 0 and 820 < bottom <= 844 and bottom - top > 480,
        (scrolls(), top, bottom))
  groups = page.locator(".slurp-bar:visible .slurp-group").evaluate_all(f"all => all.map((g) => [...g.children].filter((e) => e.offsetParent).map({BOX}))")
  one_line = lambda boxes: max(b[1] + b[3] for b in boxes) - min(b[1] + b[3] for b in boxes) < 16 and max(b[2] for b in boxes) <= 380
  check("its controls are three lines: where to, search, the file, its ? at the right edge", len(groups) == 3 and all(map(one_line, groups)) and groups[2][-1][2] == right, groups)
  check("…its path is one", page.locator(".slurp-line:visible").first.evaluate("e => e.clientHeight") < 26)
  page.set_viewport_size({"width": 390, "height": 600})
  page.wait_for_function("document.documentElement.scrollHeight === innerHeight")
  check("the screen gets lower (a browser's bars): the text too", text.evaluate(BOX)[3] <= 600, text.evaluate(BOX))
  page.set_viewport_size({"width": 390, "height": 844})
  views.open("step")
  page.get_by_text("the value of field 7", exact=False).filter(visible=True).wait_for()
  bar = page.locator(".slurp-bar:visible")
  buttons = {name: bar.get_by_role("button", name=name, exact=True).evaluate(BOX) for name in ("Top", "Bottom", "Next", "Previous")}
  help_at, field = bar.get_by_test_id("help-FileScreen").evaluate(BOX), bar.locator(".q-field").evaluate(BOX)
  check("a text that is not read again (a job's step): its ? beside Top and Bottom, its controls are two lines", one_line([buttons["Top"], buttons["Bottom"], help_at])
        and one_line([field, buttons["Next"], buttons["Previous"]]) and help_at[0] > 320 and buttons["Top"][3] <= field[1]
        and bar.evaluate("e => e.clientHeight") < 100 and fits(page), (buttons, help_at, field))
  views.open("file .")
  page.get_by_text("file07.dat").wait_for()
  listing = page.locator(".q-table__middle:visible")
  bottom = listing.evaluate(BOX)[3]
  check("a directory: its list reaches to the end of the screen, only it scrolls", fits(page) and scrolls() == 0 and 820 < bottom <= 844
        and listing.evaluate("e => e.scrollHeight > e.clientHeight"), (scrolls(), bottom))
  page.get_by_placeholder("search names", exact=False).fill("notes")
  page.get_by_text("file07.dat").wait_for(state="hidden")
  check("…a short list is as high as it is", listing.evaluate(BOX)[3] < 600, listing.evaluate(BOX))


# (the letters of an element's text that one sees, in the order one sees them: not those behind its edge, nor where the … of a cut line is; WebKit says
# of those that they are 0 px wide)
LETTERS = """(e) => {
  const text = [...e.childNodes].find((n) => n.nodeType === 3 && n.data), box = e.getBoundingClientRect(), range = document.createRange();
  const all = [...text.data].map((c, k) => { range.setStart(text, k); range.setEnd(text, k + 1); return [c, range.getBoundingClientRect()]; });
  const from = box.left - 2 + (all.some(([, r]) => r.left < box.left - 2) ? 11 : 0), to = box.right + 2 - (all.some(([, r]) => r.right > box.right + 2) ? 11 : 0);
  return all.filter(([, r]) => r.width > 0 && r.left > from && r.right < to).sort(([, a], [, b]) => a.left - b.left).map(([c]) => c).join("");
}"""

@both_sizes
def test_a_directory_has_the_end_of_its_path(views, check, phone):
  """Of directories whose paths begin alike a phone shows the ends, in the tab and in the field while nobody types in it; a wide page the path's
  start, in the tab as many letters as the terminal"""
  page = views.page(phone)
  label = page.locator(".slurp-subnav .q-tab--active .q-tab__label").filter(visible=True)
  field = page.locator(".slurp-path input").filter(visible=True)
  hidden = lambda: field.evaluate("e => [e.scrollLeft, e.scrollWidth - e.clientWidth - e.scrollLeft].map(Math.round)") # (px of it at its left, at its right)
  def named(what, path):
    page.wait_for_function("path => [...document.querySelectorAll('.slurp-path input')].some((e) => e.offsetParent && e.value === path)", arg=path)
    page.wait_for_timeout(400) # (the field: a moment later)
    seen, (left, right) = label.evaluate(LETTERS), hidden()
    if phone:
      check(f"{what}: its tab has the end of its path", (path + "/").endswith(seen) and len(seen) > 14, seen)
      check(f"{what}: …its field too", left > 0 and right <= 1, (left, right))
    else:
      check(f"{what}, wide: its tab has the start of its path", seen == (path + "/")[:40], seen)
      check(f"{what}, wide: …its field too", left == 0, (left, right))
  work = os.path.join(views.folder, "results_of_the_long_run", DEEP)
  for run in ("run_11", "run_12"):
    views.open(f"file {DEEP}/{run}")
    named(run, f"{work}/{run}")
  page.locator(".slurp-listing tbody tr").filter(has_text="../", visible=True).click()
  named("the directory above it", work)
  check("nothing makes the page wider than the screen", fits(page))
  if phone:
    if views.name == "chromium": # (only its protocol moves a finger)
      left, top, right, bottom = field.evaluate(BOX)
      cdp = page.context.new_cdp_session(page)
      for kind, *x in (("Start", left + 40), *(("Move", left + 40 + 20 * k) for k in range(1, 11)), ("End",)):
        cdp.send("Input.dispatchTouchEvent", {"type": f"touch{kind}", "touchPoints": [{"x": at, "y": (top + bottom) / 2} for at in x]})
      moved = None
      for _ in range(20): # (it glides, on a busy machine for more than half a second)
        page.wait_for_timeout(500)
        before, moved = moved, hidden()
        if moved == before:
          break
      page.wait_for_timeout(700)
      check("a finger moves the path to its start: it stays where it was put", moved[1] > 20 and hidden() == moved, (moved, hidden()))
    field.tap()
    page.keyboard.press("Home")
    page.wait_for_timeout(500)
    check("one types at the path's start: it stays in sight", hidden()[0] == 0, hidden())
    field.evaluate("e => e.blur()")
    named("typed", work)
    page.set_viewport_size({"width": 320, "height": 640})
    views.open("transfers")
    source = page.locator(".slurp-rows tr").filter(has_text="long run", visible=True).locator("td").filter(has_text="many/parts")
    seen, more = source.locator("span").nth(2).evaluate(LETTERS), source.locator("span").nth(3)
    check("the list of transfers, on a small phone: the end of a path, and that there are more", seen.endswith("of/many/parts") and more.inner_text() == " +1"
          and more.evaluate(BOX)[2] <= source.evaluate(BOX)[2], (seen, source.inner_text(), more.evaluate(BOX), source.evaluate(BOX)))


def test_a_wheel_scrolls_a_narrow_window(views, check):
  """A desktop browser's narrow window is laid out as a phone too: its wheel scrolls the page (not in WebKit on Linux, with the rule that keeps a
  finger from pulling the page down to load it anew)"""
  rule = "getComputedStyle(document.documentElement).overscrollBehaviorY"
  check("a phone: pulled down at its top, the page is not loaded anew", views.page().evaluate(rule) == "none")
  page = views.page(phone=False, viewport={"width": 600, "height": 700})
  views.open("job 7001")
  page.wait_for_function("document.documentElement.scrollHeight >= innerHeight + 300") # (the job's view is there: before it nothing scrolls)
  page.mouse.move(300, 400)
  page.mouse.wheel(0, 300)
  y = page.evaluate("""() => new Promise((done) => { // (it glides, on a busy machine for more than half a second)
    const end = Date.now() + 10000, look = () => scrollY > 200 || Date.now() > end ? done(scrollY) : setTimeout(look, 50);
    look(); })""")
  check("a narrow window: the wheel scrolls it", page.locator(".slurp-job-bar").count() == 1 and y > 200, y)


# a view that fills a phone's screen -> what scrolls in it
FILLS = {f"file {LOG}": ".slurp-pager", "file .": ".slurp-listing .q-table__middle", "step": ".slurp-pager", "file notes.md": ".slurp-two-doc",
         "guides": ".slurp-two-list", "catalogue": ".slurp-two-list", "file data.h5": ".slurp-two-doc", "file old.h5": ".slurp-pager"}

def test_a_view_that_fills_the_screen_ends_on_it(views, check):
  page = views.page()
  for line, inside in FILLS.items():
    views.open(line)
    part = page.locator(f"{inside}:visible").first
    part.wait_for()
    page.wait_for_timeout(300) # (its height goes by its top, a frame later)
    bottom, high, whole = part.evaluate(BOX)[3], page.evaluate("innerHeight"), page.evaluate("document.documentElement.scrollHeight")
    check(f"{line}: all of it is on the screen, the page itself does not scroll", bottom <= high and whole <= high, (bottom, high, whole))

def test_a_low_screen_shows_the_end_of_a_list(views, check):
  """A phone held sideways is lower than such a view may be, so the page scrolls too: a finger on a list or a text at its end moves the
  page, down to the last line and up again (its last lines stayed under the screen's edge)"""
  phone, screen = low_screen(views.name)
  page = views.page(phone, viewport=screen)
  y = lambda: page.evaluate("Math.round(scrollY)")
  for line, inside in FILLS.items():
    views.open(line)
    part = page.locator(f"{inside}:visible").first
    part.wait_for()
    page.wait_for_function("document.documentElement.scrollHeight > innerHeight")
    page.evaluate("window.scrollTo(0, 0)")
    for _ in range(3): # (a list's rows come as it scrolls)
      part.evaluate("e => { e.scrollTop = e.scrollHeight; }")
      page.wait_for_timeout(50)
    under = part.evaluate(BOX)[3] - screen["height"]
    push(page, views.name, part, 200)
    at, bottom = y(), part.evaluate(BOX)[3]
    check(f"{line}: its end was under the screen's edge, a finger brings it up", under > 0 and at > 0 and bottom <= screen["height"], (under, at, bottom))
    part.evaluate("e => { e.scrollTop = 0; }")
    push(page, views.name, part, -200)
    check(f"{line}: …and down again, from its first line", y() == 0, (at, y()))


def test_a_copy_where_a_page_may_only_during_a_tap(views, check):
  """What a button copies is slurp's answer to the tap: the page begins the copy during the tap (web/clipboard.py)"""
  page = views.page(script=DURING_A_TAP)
  views.open("array")
  copied = lambda: page.evaluate("window.slurpCopied")
  page.evaluate("navigator.clipboard.writeText('after the tap').catch((e) => window.slurpCopied.push(e.name))")
  check("(this browser refuses what is not written during a tap)", copied() == ["NotAllowedError"], copied())
  copy = page.get_by_role("button", name="Copy all ids")
  copy.click()
  page.get_by_text("copied 150 ids of array 9600 (all)").first.wait_for()
  check("Copy all ids: copied and said, no dialog to copy it by hand", copied()[1:] == [",".join(str(k) for k in range(1, 151))]
        and page.get_by_role("dialog").count() == 0, copied()[1:])
  # the page's script by itself: taps on two buttons, answers in the other order, none, and one that comes late
  got = page.evaluate("""async () => {
    const buttons = [1, 2].map(() => document.body.appendChild(document.createElement("button")));
    const tap = (b) => new Promise((id) => { // (its number once the tap is over)
      b.addEventListener("click", (e) => { const n = slurpCopy.begin(e.currentTarget); setTimeout(() => id(n), 20); }, {once: true}); b.click(); });
    const [first, again, other] = [await tap(buttons[0]), await tap(buttons[0]), await tap(buttons[1])], said = {twice: first === again && first !== other};
    said.other = await slurpCopy.put(other, "the other's");
    said.first = await slurpCopy.put(first, "the first's");
    said.used = await slurpCopy.put(first, "used");
    const gone = await tap(buttons[0]);
    slurpCopy.drop(gone);
    said.gone = await slurpCopy.put(gone, "gone");
    const late = await tap(buttons[0]);
    await new Promise((done) => setTimeout(done, 5300));
    said.late = await slurpCopy.put(late, "late");
    return said;
  }""")
  check("two quick taps on one button are one copy; two buttons: each its own text, whichever answer is first; a number is used once; nothing "
        "to copy, or an answer after 5 s: nothing is written", got == {"twice": True, "other": True, "first": True, "used": False, "gone": False, "late": False}
        and copied()[2:] == ["the other's", "the first's"], (got, copied()[2:]))
  page.evaluate("Object.defineProperty(window, 'isSecureContext', {value: false})")
  copy.click()
  dialog = page.get_by_role("dialog")
  dialog.get_by_text("This browser does not let the page put it on the clipboard here").wait_for()
  check("a page over plain http has no clipboard: the ids to copy by hand", dialog.locator("textarea").first.input_value().startswith("1,2,3,") and len(copied()) == 4)


def test_contents_on_a_phone(views, check):
  """The contents and the document of a Markdown file, of the guides, of the rule catalogue, the tree and an item of an
  HDF5 file: one at a time, each over the whole screen and where it was left"""
  page = views.page()
  contents = page.get_by_role("button", name="Contents", exact=True).filter(visible=True)
  listed, doc = page.locator(".slurp-two-list:visible"), page.locator(".slurp-two-doc:visible")
  at_top = lambda e: abs(e.evaluate(BOX)[1] - doc.evaluate(BOX)[1]) < 12
  entry = lambda text: listed.get_by_text(text, exact=True)
  views.open("file notes.md")
  doc.get_by_text("Part 11").wait_for()
  page.wait_for_function("() => document.documentElement.style.getPropertyValue('--slurp-fill-top')") # (the room it has is measured with the next frame)
  check("a Markdown file: its text, as wide as the screen, down to its end", fits(page) and listed.count() == 0 and doc.evaluate("e => e.clientWidth") > 360
        and 820 < doc.evaluate(BOX)[3] <= 844, doc.evaluate(BOX))
  # (how high each of its columns' names is, in lines, and how many words it has: Firefox may also break after a slash)
  heads = doc.locator("table").nth(1).locator("th").evaluate_all(
    "(all) => all.map((e) => { const r = document.createRange(); r.selectNodeContents(e); return [new Set([...r.getClientRects()].map((b) => Math.round(b.top))).size, e.innerText.split(/[ /]/).length]; })")
  check("a wide table: its words whole, it scrolls in its frame", all(lines <= words for lines, words in heads)
        and doc.locator("table").nth(1).evaluate("e => e.scrollWidth > e.clientWidth && e.clientWidth <= 370"), heads)
  contents.click()
  entry("Part 11").wait_for()
  check("Contents: its headings in the text's place, each of a finger's size", doc.count() == 0 and entry("Part 11").evaluate("e => e.clientHeight") >= 36)
  page.set_viewport_size({"width": 390, "height": 500})
  entry("Part 11").scroll_into_view_if_needed()
  place = listed.evaluate("e => Math.round(e.scrollTop)")
  entry("Part 9").click()
  heading = doc.get_by_text("Part 9", exact=True)
  heading.wait_for()
  page.wait_for_timeout(200)
  check("a heading tapped: the text at it, also the first time after Contents", at_top(heading) and listed.count() == 0, (heading.evaluate(BOX), doc.evaluate(BOX)))
  read = doc.evaluate("e => Math.round(e.scrollTop)")
  contents.click()
  entry("Part 11").wait_for()
  check("Contents: the headings, where they were", place > 50 and listed.evaluate("e => Math.round(e.scrollTop)") == place, (place, listed.evaluate("e => e.scrollTop")))
  entry("Part 9").click()
  heading.wait_for()
  page.wait_for_timeout(200)
  check("…the same heading again: there again", at_top(heading) and doc.evaluate("e => Math.round(e.scrollTop)") == read, heading.evaluate(BOX))
  page.set_viewport_size({"width": 390, "height": 844})
  views.open("file plain.md")
  doc.get_by_text("no heading here", exact=False).first.wait_for()
  check("a text without headings: no Contents", contents.count() == 0)
  views.open("guides")
  entry("NUMA placement").wait_for()
  check("the guides: their contents first", doc.count() == 0 and contents.count() == 0 and fits(page))
  entry("NUMA placement").click()
  heading = doc.locator("h2").filter(has_text="NUMA placement")
  heading.wait_for()
  page.wait_for_timeout(200)
  check("…a tap: that part", at_top(heading) and listed.count() == 0 and fits(page), heading.evaluate(BOX))
  views.open("catalogue")
  entry("R07 GPUs and the partition do not match").wait_for()
  search = page.locator('input[data-testid="rules-search"]:visible, [data-testid="rules-search"]:visible input')
  check("the rule catalogue: its contents first, its introduction the first of them, the search over them as wide as the screen", doc.count() == 0
        and listed.locator("> div").first.inner_text() == "Rule catalogue" and search.evaluate("e => e.clientWidth") > 300 and fits(page), search.evaluate(BOX))
  search.fill("zzz")
  found = page.get_by_text("Search: 0 of", exact=False).filter(visible=True)
  found.wait_for()
  check("a search that finds none: said", "(clear the search to show all)" in found.inner_text() and doc.count() == 0, found.inner_text())
  search.fill("R07")
  heading = doc.locator("h3").filter(has_text="R07")
  heading.wait_for()
  page.wait_for_timeout(200)
  check("one that finds one: that rule (under the introduction: the two are not a screen)", heading.evaluate(BOX)[3] < 700 and listed.count() == 0, heading.evaluate(BOX))
  search.fill("")
  doc.locator("h3").filter(has_text="B01").wait_for()
  check("…cleared: all of them, one stays in the document", listed.count() == 0)
  contents.click()
  entry("Rule catalogue").click()
  doc.get_by_text("Severity:", exact=False).first.wait_for()
  check("the introduction, from its entry", doc.get_by_text("Severity:", exact=False).first.evaluate(BOX)[1] < 500)
  views.open("catalogue S05")
  heading = doc.locator("h3").filter(has_text="S05")
  heading.wait_for()
  page.wait_for_timeout(300)
  check("opened at a rule: there", at_top(heading) and contents.count() == 1, heading.evaluate(BOX))
  search.fill("zzz")
  heading.wait_for(state="hidden")
  page.wait_for_timeout(200)
  check("a search in the document that finds none: said once, in the introduction", found.count() == 1 and found.evaluate("e => !!e.closest('.slurp-two-doc')"), found.count())
  views.open("file data.h5")
  item = lambda text: page.locator(".q-tree:visible .q-tree__node-header").filter(has_text=text)
  item("results/").wait_for()
  check("an HDF5 file: its tree and the group shown under it", listed.count() == 1 and "group with 5 members" in doc.inner_text() and fits(page)
        and item("results/").evaluate("e => e.clientHeight") >= 34, item("results/").evaluate("e => e.clientHeight"))
  item("results/").locator(".q-tree__arrow").click()
  item("big").click()
  doc.locator(".q-table").wait_for()
  parts = {k: e.evaluate(BOX) for k, e in {"words": doc.get_by_text("300 × 60", exact=False).first, "rows": doc.get_by_role("button", name="Rows ↓"),
                                           "table": doc.locator(".q-table__container"), "doc": doc}.items()}
  check("a dataset: in the tree's place, its description, the paging and the table in sight", listed.count() == 0 and fits(page)
        and parts["doc"][1] <= parts["words"][1] < parts["rows"][1] < parts["table"][1] < 640 and parts["table"][2] <= 390, parts)
  contents.click()
  item("big").wait_for()
  check("Contents: the tree, over the whole screen", doc.count() == 0)
  item("big").click()
  doc.locator(".q-table").wait_for()
  check("…the same dataset again: shown", listed.count() == 0)


def test_a_file_opened_at_an_item(views, check):
  """A link of an HDF5 file to an item far down another one, on a phone: the item is shown, and Contents shows the tree
  where it is (it came while the item was in its place), also after the file was pulled down. The tree that is pulled down
  stays, and so does the file with the link"""
  h5py = pytest.importorskip("h5py")
  there = lambda name: os.path.join(views.folder, "results_of_the_long_run", f"{name}_{views.name}.h5")
  with h5py.File(there("many"), "w") as f:
    for k in range(100):
      f[f"set{k:02}"] = [k, k, k]
  with h5py.File(there("links"), "w") as f:
    f["far"] = h5py.ExternalLink(os.path.basename(there("many")), "/set80")
  page = views.page()
  item = lambda text: page.locator(".q-tree:visible .q-tree__node-header").filter(has_text=text)
  doc, listed = page.locator(".slurp-two-doc:visible"), page.locator(".slurp-two-list:visible")
  contents = page.get_by_role("button", name="Contents", exact=True).filter(visible=True)
  in_sight = lambda: item("set80").evaluate("(e, box) => { const r = e.getBoundingClientRect(), b = box.getBoundingClientRect(); return r.top >= b.top - 1 && r.bottom <= b.bottom + 1; }",
                                            listed.element_handle())
  views.open(f"file links_{views.name}.h5")
  item("far").click()
  doc.get_by_text("/set80", exact=False).first.wait_for()
  contents.click()
  item("set80").wait_for()
  page.wait_for_timeout(200)
  check("Contents: the tree, at the item", in_sight(), (item("set80").evaluate(BOX), listed.evaluate(BOX)))
  item("set80").click()
  doc.get_by_text("/set80", exact=False).first.wait_for()
  def pulled():
    page.evaluate("for (const e of document.querySelectorAll('.q-tree')) e.slurpOld = true")
    page.get_by_role("button", name="Reload", exact=True).filter(visible=True).dispatch_event("click") # (what a pull does: web/pull.py)
    page.wait_for_function("() => [...document.querySelectorAll('.q-tree')].some((e) => !e.slurpOld)")
  pulled()
  contents.click()
  item("set80").wait_for()
  page.wait_for_timeout(200)
  check("…after the file was opened again too", in_sight(), (item("set80").evaluate(BOX), listed.evaluate(BOX)))
  pulled()
  page.wait_for_timeout(500)
  check("the tree pulled down: it stays, at the item", listed.count() == 1 and doc.count() == 0 and in_sight(), (listed.count(), doc.count()))
  views.tab(f"links_{views.name}.h5")
  doc.get_by_text("/far", exact=False).first.wait_for()
  pulled()
  page.wait_for_timeout(500)
  check("the file with the link pulled down: still that one", doc.get_by_text("/far", exact=False).count() > 0, doc.inner_text()[:80])


@both_sizes
def test_a_guide_left_before_it_is_there(views, check, phone):
  """A guide is opened at a heading, and another subtab shown for a while before the cluster has said what the guides tell of
  it: looked at again it is at the heading, or at another one that was asked for since"""
  page = views.page(phone)
  doc = page.locator(".slurp-two-doc:visible")
  heading = lambda text: doc.locator("h2").filter(has_text=text)
  at_top = lambda text: abs(heading(text).evaluate(BOX)[1] - doc.evaluate(BOX)[1]) < 12
  there = "() => [...document.querySelectorAll('.slurp-two-doc h2')].some((e) => e.textContent.includes('NUMA placement'))"
  def left(seconds):
    views.open("held")
    try:
      views.open("guides numa-placement")
      views.tab("Jobs")
    finally:
      views.open("held no")
    page.wait_for_function(there)
    page.wait_for_timeout(1000 * seconds)
  left(6)
  views.tab("Guides")
  heading("NUMA placement").wait_for()
  page.wait_for_timeout(300)
  check("it is at the heading", at_top("NUMA placement"), (heading("NUMA placement").evaluate(BOX), doc.evaluate(BOX)))
  page = views.page(phone)
  doc = page.locator(".slurp-two-doc:visible")
  left(0.5)
  views.open("guides writing-a-job-script")
  heading("Writing a job script").wait_for()
  page.wait_for_timeout(300)
  check("…at the one asked for last", at_top("Writing a job script"), (heading("Writing a job script").evaluate(BOX), doc.evaluate(BOX)))


@both_sizes
def test_the_catalogue_when_the_facts_come(views, check, phone):
  """The catalogue is there at once, at the rule it was opened at, and is drawn anew once the cluster has said what it has: at that
  rule again, or at the one that was gone to since; but it stays where one has scrolled, and at the contents on a phone"""
  page = doc = None
  def drawn_anew(meanwhile, back=lambda: None):
    nonlocal page, doc
    page = views.page(phone)
    doc = page.locator(".slurp-two-doc:visible")
    views.open("held")
    try:
      views.open("catalogue P09")
      heading("P09").wait_for()
      page.wait_for_timeout(300)
      check("(it is at the rule at once)", at_top("P09"))
      got = meanwhile()
    finally:
      views.open("held no")
    page.wait_for_function("() => [...document.querySelectorAll('.slurp-two-doc')].some((e) => e.textContent.includes('Not active on'))")
    back()
    page.wait_for_timeout(400)
    return got
  heading = lambda rule: doc.locator("h1, h2, h3, h4, h5").filter(has_text=rule).first
  at_top = lambda rule: abs(heading(rule).evaluate(BOX)[1] - doc.evaluate(BOX)[1]) < 12
  def read_on():
    doc.evaluate("(e) => { e.scrollTop += 1500; }")
    page.wait_for_timeout(300)
    return doc.evaluate("(e) => e.scrollTop")
  def read_on_and_left():
    at = read_on()
    views.tab("Jobs")
    return at
  def another():
    if phone:
      contents()
    page.locator(".slurp-two-list:visible").get_by_text("E01").first.click()
    heading("E01").wait_for()
    page.wait_for_timeout(300)
  def contents():
    page.get_by_role("button", name="Contents", exact=True).filter(visible=True).click()
    page.locator(".slurp-two-list:visible").wait_for()
  drawn_anew(lambda: None)
  check("at the rule again", at_top("P09"), (heading("P09").evaluate(BOX), doc.evaluate(BOX)))
  at = drawn_anew(read_on)
  check("where one has scrolled", doc.evaluate("(e) => e.scrollTop") == at, (at, doc.evaluate("(e) => e.scrollTop")))
  at = drawn_anew(read_on_and_left, lambda: views.tab("Rule catalogue"))
  check("…also when another subtab was shown meanwhile", doc.evaluate("(e) => e.scrollTop") == at, (at, doc.evaluate("(e) => e.scrollTop")))
  drawn_anew(another)
  check("at another rule that was tapped", at_top("E01"), (heading("E01").evaluate(BOX), doc.evaluate(BOX)))
  def searched():
    page.get_by_test_id("rules-search").filter(visible=True).click()
    page.keyboard.type("R07")
    doc.locator("h3").filter(has_text="P09").wait_for(state="detached")
    page.wait_for_timeout(300)
    page.keyboard.press("Escape")
    heading("P09").wait_for()
    page.wait_for_timeout(300)
  drawn_anew(searched)
  check("at the top, where a search that was cleared has left it", doc.evaluate("(e) => e.scrollTop") == 0, doc.evaluate("(e) => e.scrollTop"))
  if phone:
    drawn_anew(contents)
    check("at the contents", page.locator(".slurp-two-list:visible").count() == 1 and doc.count() == 0)
  else: # (closed without another look at it: an error in the page, views' check; on a phone only the tab chosen has a ✕)
    drawn_anew(lambda: views.tab("Jobs"), lambda: page.locator(".slurp-subnav:visible .q-tab").filter(has_text="Rule catalogue").locator(".q-btn").click())
    check("…or is closed", page.locator(".slurp-subnav:visible .q-tab").filter(has_text="Rule catalogue").count() == 0)


@both_sizes
def test_a_search_in_the_catalogue(views, check, phone):
  """Its matches from the first one on, wherever one was before: they were shown at their end"""
  page = views.page(phone)
  views.open("catalogue P09")
  doc, listed = page.locator(".slurp-two-doc:visible"), page.locator(".slurp-two-list:visible")
  doc.locator("h3").filter(has_text="P09").first.wait_for()
  page.wait_for_function("() => [...document.querySelectorAll('.slurp-two-doc')].some((e) => e.textContent.includes('Not active on'))") # (what the cluster has is known)
  page.wait_for_timeout(300)
  search = page.get_by_test_id("rules-search").filter(visible=True)
  if not phone:
    listed.evaluate("(e) => { e.scrollTop = 400; }")
  at = lambda e: e.evaluate("(e) => Math.round(e.scrollTop)")
  far = at(doc)
  search.click()
  page.keyboard.type("memory")
  doc.get_by_text("rules match", exact=False).wait_for()
  page.wait_for_timeout(300)
  check("another search: from the first match on, the contents beside it too", far > 5000 and at(doc) == 0 and (phone or at(listed) == 0), (far, at(doc), phone or at(listed)))
  doc.evaluate("(e) => { e.scrollTop = 700; }")
  page.keyboard.press("Escape")
  page.wait_for_function("() => ![...document.querySelectorAll('.slurp-two-doc')].some((e) => e.textContent.includes('rules match'))")
  page.wait_for_timeout(300)
  check("cleared: all rules, from the first one on", at(doc) == 0, at(doc))
  if phone:
    page.get_by_role("button", name="Contents", exact=True).filter(visible=True).click()
    listed.wait_for()
    listed.evaluate("(e) => { e.scrollTop = 900; }")
    page.wait_for_timeout(100)
    was = at(listed)
    search.click()
    page.keyboard.type("job")
    page.locator(".slurp-two-note").filter(has_text="“job”", visible=True).wait_for()
    page.wait_for_timeout(300)
    check("in the contents: they stay, from the first match on", was > 500 and doc.count() == 0 and at(listed) == 0, (was, doc.count(), at(listed)))


@both_sizes
def test_the_catalogue_over_a_slow_connection(views, check, phone):
  """Opened at a rule the catalogue is there once its text is, which comes later while a style sheet of NiceGUI's is on its way (it
  was at its top then)"""
  page = views.page(phone)
  held = []
  page.route("**/*codehilite*", lambda route: held.append(route))
  page.reload(wait_until="domcontentloaded")
  page.locator(".slurp-subnav:visible").wait_for()
  page.wait_for_function("window.did_handshake === undefined || window.did_handshake")
  views.open("catalogue P09")
  doc = page.locator(".slurp-two-doc:visible")
  check("(the style sheet is on its way)", len(held) == 1, len(held))
  for route in held:
    route.continue_()
  heading = doc.locator("h1, h2, h3, h4, h5").filter(has_text="P09").first
  def at_the_rule():
    heading.wait_for()
    page.wait_for_timeout(500)
    return abs(heading.evaluate(BOX)[1] - doc.evaluate(BOX)[1]) < 12, heading.evaluate(BOX), doc.evaluate(BOX)
  ok, *got = at_the_rule()
  check("at the rule", ok, got)


@both_sizes
def test_the_catalogue_drawn_anew_over_a_slow_connection(views, check, phone):
  """…and drawn anew once the cluster has said what it has, while that style sheet is still on its way: the text goes for a moment, and
  the catalogue was at its top from then on (that is not where one has scrolled)"""
  page = views.page(phone)
  held = []
  page.route("**/*codehilite*", lambda route: held.append(route))
  page.reload(wait_until="domcontentloaded")
  page.locator(".slurp-subnav:visible").wait_for()
  page.wait_for_function("window.did_handshake === undefined || window.did_handshake")
  doc = page.locator(".slurp-two-doc:visible")
  heading = doc.locator("h1, h2, h3, h4, h5").filter(has_text="P09").first
  there = lambda: abs(heading.evaluate(BOX)[1] - doc.evaluate(BOX)[1]) < 12
  views.open("held")
  try:
    views.open("catalogue P09")
    views.tab("Jobs") # (a change of the page draws the text without the style sheet)
    views.tab("Rule catalogue")
    heading.wait_for()
    page.wait_for_timeout(500)
    check("(at the rule, the style sheet is on its way)", len(held) == 1 and there(), (len(held), heading.evaluate(BOX), doc.evaluate(BOX)))
  finally:
    views.open("held no")
  page.wait_for_function("() => ![...document.querySelectorAll('.slurp-two-doc')].some((e) => e.textContent.includes('P09'))")
  page.wait_for_timeout(300)
  for route in held:
    route.continue_()
  heading.wait_for()
  page.wait_for_timeout(500)
  check("drawn anew, at the rule", "Not active on" in doc.inner_text() and there(), (heading.evaluate(BOX), doc.evaluate(BOX)))


@both_sizes
def test_a_place_as_what_is_over_it_gets_lower(views, check, phone):
  """The style sheet comes after the text: what is over the rule gets lower, and the rule was out of sight then, in Firefox each time, in
  Safari now and then. The same as a phone is turned. Who has scrolled stays where one is"""
  page = views.page(phone)
  held = []
  page.route("**/*codehilite*", lambda route: held.append(route))
  page.reload(wait_until="domcontentloaded")
  page.locator(".slurp-subnav:visible").wait_for()
  page.wait_for_function("window.did_handshake === undefined || window.did_handshake")
  doc = page.locator(".slurp-two-doc:visible")
  heading = doc.locator("h1, h2, h3, h4, h5").filter(has_text="P09").first
  off = lambda: heading.evaluate(BOX)[1] - doc.evaluate(BOX)[1]
  high = lambda: doc.evaluate("(e) => e.scrollHeight")
  views.open("held")
  try:
    views.open("catalogue P09")
    views.tab("Jobs") # (a change of the page draws the text without the style sheet)
    views.tab("Rule catalogue")
    heading.wait_for()
    page.wait_for_timeout(500)
    before = high()
    check("(at the rule, the style sheet is on its way)", len(held) == 1 and abs(off()) < 12, (len(held), off()))
    held.pop().continue_()
    page.wait_for_timeout(700)
    after = high()
    check("the style sheet is there: at the rule", after < before - 100 and abs(off()) < 12, (before, after, off()))
    size = page.viewport_size
    page.set_viewport_size({"width": size["width"] - 60, "height": size["height"]})
    page.wait_for_timeout(500)
    check("…in a narrower window its heading is in sight, at the top or a line under it", high() > after and -12 < off() < 60, (after, high(), off()))
    doc.evaluate("(e) => { e.scrollTop += 900; }")
    page.wait_for_timeout(300)
    at = off()
    page.set_viewport_size(size)
    page.wait_for_timeout(500)
    check("…not once one has scrolled", at < -500 and off() < -500, (at, off()))
  finally:
    views.open("held no")


def test_a_heading_on_a_turned_phone(views, check):
  """A heading in the last part of a text is in sight still when the phone is turned and turned back, also while another subtab is shown:
  the text is lower then, and Safari left it at its end"""
  page = views.page()
  doc = page.locator(".slurp-two-doc:visible")
  for line, tab, head in (("guides numa-placement", "Guides", "NUMA placement"), ("file notes.md", "notes.md", "Part 7")):
    views.open(line)
    heading = doc.locator("h2").filter(has_text=head).first
    heading.wait_for()
    if line.startswith("file"):
      page.get_by_role("button", name="Contents", exact=True).filter(visible=True).click()
      page.locator(".slurp-two-list:visible").get_by_text(head, exact=True).click()
    page.wait_for_timeout(500)
    off = lambda: heading.evaluate(BOX)[1] - doc.evaluate(BOX)[1]
    check(f"({head}: at its top)", abs(off()) < 12, off())
    for left in (False, True):
      for what, width, height in (("turned", 844, 390), ("turned back", 390, 844)):
        if left:
          views.tab("Jobs")
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(300)
        if left:
          views.tab(tab)
        page.wait_for_timeout(400)
        check(f"{head}, {what}{' while another subtab was shown' * left}", abs(off()) < 12, off())


def test_who_has_read_on_from_a_rule_on_a_turned_phone(views, check):
  """Who has scrolled on from the rule one went to is not taken back to it as the phone is turned"""
  page = views.page()
  doc = page.locator(".slurp-two-doc:visible")
  for left in (False, True):
    views.open("catalogue N01")
    heading = doc.locator("h1, h2, h3, h4, h5").filter(has_text="N01").first
    heading.wait_for()
    page.wait_for_timeout(500)
    off = lambda: heading.evaluate(BOX)[1] - doc.evaluate(BOX)[1]
    at = off()
    doc.evaluate("(e) => { e.scrollTop += 2500; }")
    page.wait_for_timeout(300)
    on = off()
    for what, width, height in (("turned", 844, 390), ("turned back", 390, 844)):
      if left:
        views.tab("Jobs")
      page.set_viewport_size({"width": width, "height": height})
      page.wait_for_timeout(300)
      if left:
        views.tab("Rule catalogue")
      page.wait_for_timeout(400)
      check(f"{what}{' while another subtab was shown' * left}: one is not at the rule again", abs(at) < 12 and on < -2000 and abs(off()) > 100, (at, on, off()))


def test_the_categories_on_a_phone(views, check):
  """What a tap in the tree changes is under it: in sight, so the tree is lower than a third of the screen"""
  page = views.page()
  views.open("categories")
  tree, info, jobs = (page.get_by_test_id(f"categories-{name}").filter(visible=True) for name in ("tree", "info", "jobs"))
  node = lambda text: tree.locator(".q-tree__node-header").filter(has_text=text)
  node("proj X").first.wait_for()
  info.get_by_text("all categories").wait_for()
  box = tree.evaluate(BOX)
  check("the tree over what is known of the category chosen, both as wide as the screen", fits(page) and box[2] - box[0] > 360 and box[3] - box[1] <= 254
        and box[3] < info.evaluate(BOX)[1] < 460 and info.evaluate("e => e.clientWidth") > 360, (box, info.evaluate(BOX)))
  check("an item is of a finger's size", node("proj X").first.evaluate("e => e.clientHeight") >= 34)
  node("beta 5.0").first.click()
  info.get_by_text("beta 5.0", exact=False).first.wait_for()
  check("a tap on one: its numbers, in sight at once", info.evaluate(BOX)[3] < 844 and page.evaluate("scrollY") == 0, info.evaluate(BOX))
  node("all categories").first.click()
  jobs.locator("tbody tr").nth(12).wait_for()
  height = jobs.locator(".q-table__middle").evaluate("e => e.clientHeight")
  check("its jobs: at most 60% of the screen (one sees that there is a list, and what is under it)", 300 < height <= 507, height)
  path = "proj X/production/an ensemble with a long name 03/beta 5.3"
  views.open(f"categories {path}")
  seen = page.locator(".slurp-subnav .q-tab--active .q-tab__label").filter(visible=True).evaluate(LETTERS)
  check("the tab of one: the end of its path", path.endswith(seen) and len(seen) > 14, seen)


@both_sizes
def test_a_transfer(views, check, phone):
  """A phone: what can be done with it under its name, why Run now is off in words, its flow from top to bottom"""
  page = views.page(phone)
  views.open("transfer")
  flow = page.get_by_test_id("flow-narrow" if phone else "flow").filter(visible=True)
  flow.locator("svg").wait_for()
  other = page.get_by_test_id("flow" if phone else "flow-narrow")
  box = lambda e: e.first.evaluate(BOX)
  head, run, source = box(page.get_by_test_id("transfer-head").filter(visible=True)), box(page.get_by_role("button", name="Run now").filter(visible=True)), \
    box(page.locator(".q-card:visible").filter(has_text="Source"))
  check("its buttons: under its name on a phone, under its picture when wide", (head[3] <= run[1] < run[3] <= source[1]) if phone else (source[3] < box(flow)[3] < run[1]),
        (head, run, source, box(flow)))
  check("its picture is seen as a whole; the other one is not there", fits(page) and flow.evaluate("e => e.scrollWidth <= e.clientWidth") and other.count() == 1
        and not other.is_visible(), (flow.evaluate("e => [e.scrollWidth, e.clientWidth]"), other.count()))
  nodes = flow.locator("g.node").evaluate_all("(all) => all.map((e) => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2].map(Math.round); })")
  check("…from top to bottom on a phone, from left to right when wide", abs(nodes[0][0] - nodes[1][0]) < 40 if phone else abs(nodes[0][1] - nodes[1][1]) < 5, nodes)
  why = page.get_by_test_id("transfer-why").filter(visible=True)
  check("nothing keeps it from running: nothing said", why.count() == 0)
  views.open("transfer waits")
  page.get_by_text("not connected", exact=False).filter(visible=True).first.wait_for()
  if phone:
    why.wait_for()
    check("one that waits for a tab: why Run now is off, under the buttons", why.inner_text() == "Run now: first connect jureca" and fits(page), why.inner_text())
  else:
    check("one that waits for a tab: its tooltip says it", why.count() == 0)


def test_the_transfer_wizard_on_a_phone(views, check):
  page = views.page()
  views.open("wizard")
  dialog = page.get_by_role("dialog").filter(visible=True)
  why = dialog.get_by_test_id("wizard-why")
  why.wait_for()
  page.locator(".q-dialog__inner:visible:not([class*='q-transition'])").wait_for() # (it grows while it opens)
  go = dialog.get_by_role("button", name="Next")
  check("why one cannot go on, over the buttons", why.inner_text() == "add what to copy" and go.is_disabled() and why.evaluate(BOX)[3] <= go.evaluate(BOX)[1],
        (why.inner_text(), go.is_disabled(), why.evaluate(BOX), go.evaluate(BOX)))
  field = dialog.get_by_placeholder("a path or a pattern", exact=False)
  inside = lambda e: 0 <= e.evaluate(BOX)[0] and e.evaluate(BOX)[2] <= 390
  check("the field as wide as the window, its buttons under it, inside", field.evaluate("e => e.clientWidth") > 240
        and all(inside(dialog.get_by_role("button", name=name)) and dialog.get_by_role("button", name=name).evaluate(BOX)[1] >= field.evaluate(BOX)[3]
                for name in ("Browse…", "Remove the last")) and inside(dialog.locator(".q-select").first), field.evaluate(BOX))
  field.fill(views.folder)
  field.press("Enter")
  why.wait_for(state="hidden")
  check("a source: one can go on, nothing said", go.is_enabled())
  go.click()
  dialog.get_by_placeholder("the destination folder").wait_for()
  check("the next step: its own reason", why.inner_text() == "the destination folder", why.inner_text())


def open_menu(page, button):
  """The menu of `button`, open: the one before it is gone (its entries are seen while it closes), and it hears Escape (not while it still opens)"""
  menu = page.locator(".q-menu:visible")
  menu.first.wait_for(state="hidden")
  button.click()
  page.locator(".q-menu:visible:not([class*='q-transition'])").wait_for()
  return menu


def test_a_script_on_a_phone(views, check):
  page = views.page()
  views.open(f"file {SCRIPT}")
  page.get_by_text("R01 · line 4", exact=False).filter(visible=True).first.wait_for()
  bar = page.locator(".slurp-script-bar:visible")
  buttons = bar.locator(".q-btn:not(.slurp-pulled)").filter(visible=True) # (its Reload is out of sight)
  check("nothing is wider than the screen", fits(page))
  check("its bar: what is needed most, in one line", [b.strip() for b in buttons.all_inner_texts()][:4] == ["Check", "Edit", "Test", "Submit…"]
        and bar.evaluate("e => e.clientHeight") < 50, (buttons.all_inner_texts(), bar.evaluate("e => e.clientHeight")))
  editor = page.locator(".slurp-script-text:visible .cm-scroller")
  check("its lines wrap: none is wider than the screen", editor.evaluate("e => e.scrollWidth <= e.clientWidth"), editor.evaluate("e => [e.scrollWidth, e.clientWidth]"))
  more = page.get_by_test_id("script-more").filter(visible=True)
  menu = open_menu(page, more)
  check("⋮: the rest, in the words of the wide page's buttons", menu.locator(".q-item:visible .q-item__section--main").all_inner_texts()
        == ["Explain", "Edit outside", "Fixed copy…", "Rule catalogue"], menu.inner_text())
  menu.get_by_test_id("script-explain").click()
  page.get_by_text("Explain on", exact=False).filter(visible=True).wait_for()
  check("…Explain does what the button does", "⟵" in page.locator(".cm-content:visible").inner_text())
  buttons.filter(has_text="Edit").click()
  page.get_by_text("editing", exact=False).filter(visible=True).first.wait_for()
  check("while one edits it is one line too: Save and Done for Edit", [b.strip() for b in buttons.all_inner_texts()][:5] == ["Check", "Save", "Done", "Test", "Submit…"]
        and bar.evaluate("e => e.clientHeight") < 60, buttons.all_inner_texts())
  open_menu(page, more)
  check("…Explain is not in ⋮ then", menu.get_by_text("Edit outside").is_visible() and menu.get_by_test_id("script-explain").is_hidden())
  page.keyboard.press("Escape")
  menu.wait_for(state="hidden")
  page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
  page.wait_for_timeout(200)
  header, (_, top, _, bottom) = page.locator("header").evaluate(BOX), bar.evaluate(BOX)
  check("…and stays in sight, under the header, while the page scrolls", page.evaluate("scrollY") > 50 and abs(top - header[3]) <= 1 and bottom < 160,
        (page.evaluate("scrollY"), header, top, bottom))
  buttons.filter(has_text="Done").click()
  page.get_by_text("editing", exact=False).filter(visible=True).first.wait_for(state="hidden")
  page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
  page.wait_for_timeout(200)
  check("not while one reads", bar.evaluate(BOX)[1] < header[3] - 10, (header, bar.evaluate(BOX)))


SAY = "void Quasar.Notify.create({message: 'a transfer: failed: ' + 'the end of its log '.repeat(12), position: 'bottom-right', timeout: 60000, classes: 'slurp-toast slurp-toast-negative'})"

# -> after how many milliseconds a tap at x, y meets what slurp says (null: not within 3 seconds)
MEETS = """([x, y]) => new Promise((done) => {
  const begin = performance.now(), look = () => {
    const ms = performance.now() - begin, met = document.elementFromPoint(x, y).closest(".q-notification");
    if (met || ms > 3000) done(met ? Math.round(ms) : null); else requestAnimationFrame(look);
  };
  look();
})"""

def test_a_tap_on_what_slurp_says(views, check):
  """It lies over the rows of tabs for some seconds: the tap that is to take it away must not close what is under it"""
  page = views.page()
  views.open(f"file {LOG}")
  tab = page.locator('.slurp-subnav [role="tab"]').filter(has_text=os.path.basename(LOG)[:10])
  close = tab.get_by_role("button", name="close")
  left, top, right, bottom = close.evaluate(BOX)
  at = ((left + right) / 2, (top + bottom) / 2)
  said = page.locator(".q-notification")
  ms = page.evaluate(f"(at) => {{ {SAY}; return ({MEETS})(at); }}", at)
  over = said.evaluate(BOX)
  check("what slurp says lies over the subtabs", over[0] < at[0] < over[2] and over[1] < at[1] < over[3], (over, at))
  check("…a finger that was on its way to one of them when it came still meets that", ms is not None and 300 < ms < 2000, ms)
  page.touchscreen.tap(*at)
  said.wait_for(state="detached")
  check("a tap on it takes it away, and only it", close.is_visible() and tab.get_attribute("aria-selected") == "true", page.locator(".slurp-subnav").all_inner_texts())
  page.touchscreen.tap(*at)
  tab.wait_for(state="hidden")
  check("…the next one there is for the ✕ again", not page.locator(".slurp-pager:visible").count())
  page.evaluate(SAY)
  page.evaluate(f"(at) => {{ {SAY}; return ({MEETS})(at); }}", at)
  check("the same is said again, twice: it is there again, once", said.count() == 1, said.all_inner_texts())
  page.touchscreen.tap(*at)
  said.wait_for(state="detached")


def test_a_tap_on_one_of_two_things_slurp_says(views, check):
  """A second one comes (from another corner of a wide page) while a finger is on its way to the first: that one goes, what is
  under them stays"""
  page = views.page()
  views.open(f"file {LOG}")
  tab = page.locator('.slurp-subnav [role="tab"]').filter(has_text=os.path.basename(LOG)[:10])
  left, top, right, bottom = tab.get_by_role("button", name="close").evaluate(BOX)
  at = ((left + right) / 2, (top + bottom) / 2)
  page.evaluate(SAY)
  page.evaluate(MEETS, at)
  first, second = (page.locator(".q-notification").filter(has_text=words) for words in ("a transfer: failed", "job 4711"))
  page.evaluate("void Quasar.Notify.create({message: 'job 4711 has ended: ' + 'the name of the job '.repeat(12), position: 'bottom-left', timeout: 60000, classes: 'slurp-toast slurp-toast-info'})")
  second.wait_for()
  page.touchscreen.tap(*at)
  first.wait_for(state="detached")
  check("the first one goes; the second one and the subtab stay", second.count() == 1 and tab.is_visible(), page.locator(".slurp-subnav").all_inner_texts())
  page.evaluate("document.documentElement.style.setProperty('--slurp-top', '150px'); document.body.classList.add('slurp-keyboard')")
  check("a page moved up by an iPhone's keyboard: what slurp says is where one sees it", 150 <= second.evaluate(BOX)[1] <= 200, second.evaluate(BOX))


# -> for how many milliseconds after one of the things slurp says began to go a tap at x, y still meets what it says
HOLDS = """([x, y]) => new Promise((done) => {
  let begin = null;
  const look = () => {
    const now = performance.now();
    if (begin === null && document.querySelector('.q-notification[class*="-leave-"]')) begin = now;
    if (begin === null || document.elementFromPoint(x, y).closest(".q-notification")) requestAnimationFrame(look); else done(Math.round(now - begin));
  };
  look();
})"""

def test_a_second_tap_on_what_slurp_says(views, check):
  """Two taps instead of one, or one just as the thing over it goes by itself: what is under it is not touched"""
  page = views.page()
  views.open(f"file {LOG}")
  close = page.locator('.slurp-subnav [role="tab"]').filter(has_text=os.path.basename(LOG)[:10]).get_by_role("button", name="close")
  left, top, right, bottom = close.evaluate(BOX)
  at = ((left + right) / 2, bottom - 4)
  page.evaluate(SAY.replace("repeat(12)", "repeat(10)"))
  said = page.locator(".q-notification")
  said.wait_for()
  page.wait_for_function("!document.querySelector('.q-notification[class*=\"-enter-\"]')") # (it is in its place)
  was = said.evaluate(BOX)
  check("the ✕ is under its lower edge", 0 < was[3] - at[1] < 12, (was, at))
  page.evaluate(f"(at) => {{ window.held = ({HOLDS})(at); }}", at)
  page.touchscreen.tap(*at)
  ms = page.evaluate("window.held")
  check("a tap on it: the next one there is on it too, as long as one taps twice", 300 < ms < 1500, ms)
  said.wait_for(state="detached")
  page.evaluate("void Quasar.Notify.create({message: 'copied', position: 'bottom-left', timeout: 1500, classes: 'slurp-toast slurp-toast-info'})")
  page.evaluate(SAY.replace("repeat(12)", "repeat(1)"))
  at = ((left + right) / 2, (top + bottom) / 2)
  page.evaluate(MEETS, at)
  ms = page.evaluate(HOLDS, at)
  last = said.last.evaluate(BOX)
  check("the one over it goes: it moves up, and a tap where it was is on it until it is there", 700 < ms < 2500 and last[3] < at[1], (ms, last, at))


def test_a_second_tap_on_what_slurp_said_to_a_wide_page(views, check):
  """A large phone is a wide page when it is held sideways: what was said there is in the list of its corner still when the phone is
  turned"""
  page = views.page()
  views.open(f"file {LOG}")
  said = page.locator(".q-notification")
  for position in ("bottom-left", "bottom", "bottom-right"):
    page.set_viewport_size({"width": 1008, "height": 448})
    page.evaluate(SAY.replace("bottom-right", position))
    page.wait_for_function("document.querySelector('.q-notification') && !document.querySelector('.q-notification[class*=\"-enter-\"]')")
    page.set_viewport_size({"width": 390, "height": 844})
    left, top, right, bottom = said.evaluate(BOX)
    at = ((left + right) / 2, bottom - 6)
    page.evaluate(MEETS, at)
    page.evaluate(f"(at) => {{ window.held = ({HOLDS})(at); }}", at)
    page.touchscreen.tap(*at)
    ms = page.evaluate("window.held")
    check(f"{position}: a tap on it, and the next one there is on it too", top < 100 and 300 < ms < 1500, (ms, [left, top, right, bottom]))
    said.wait_for(state="detached")


def test_a_long_path_in_what_slurp_says(views, check):
  """It has no place to break in Chromium and WebKit; its end is seen all the same, on a wide page and on a phone"""
  for phone in (False, True):
    page = views.page(phone=phone)
    page.evaluate("""void Quasar.Notify.create({message: "/scratch/project_465000123/me/results_of_the_long_run/train_model_on_many_nodes.log does not exist (yet)",
      caption: "/scratch/project_465000123/me/results_of_the_long_run/train_model_on_many_nodes_once_more.log", position: "bottom-right", timeout: 60000,
      classes: "slurp-toast slurp-toast-warning"})""")
    page.locator(".q-notification").wait_for()
    texts, box = page.evaluate("""() => { const said = document.querySelector(".q-notification"), of = (part) => { const text = document.createRange(); text.selectNodeContents(part); return Math.max(...[...text.getClientRects()].map((r) => r.right)); };
      return [[...said.querySelectorAll(".q-notification__message, .q-notification__caption")].map(of), said.getBoundingClientRect().right]; }""")
    check(f"{'a phone' if phone else 'a wide page'}: the whole path is in the box, and that on the page", len(texts) == 2 and max(texts) <= box <= page.viewport_size["width"], (texts, box))


def test_a_tap_on_what_slurp_says_while_one_types(views, check):
  """The field keeps the keyboard, and what is typed next"""
  page = views.page()
  views.open("jobs")
  field = page.locator("input.q-field__native:visible").first
  field.tap()
  page.keyboard.type("ab")
  page.evaluate(SAY)
  said = page.locator(".q-notification")
  left, top, right, bottom = said.evaluate(BOX)
  at = ((left + right) / 2, (top + bottom) / 2)
  page.evaluate(MEETS, at)
  page.touchscreen.tap(*at)
  said.wait_for(state="detached")
  page.keyboard.type("c")
  check("a tap takes it away, and one types on", field.input_value() == "abc", (field.input_value(), page.evaluate("document.activeElement.className")))
