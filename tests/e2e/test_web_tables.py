"""The web UI's tables in a real browser (Playwright: Chromium, and the others with --browser), at a phone's size and wide,
over the fake core of the unit tests (tables_page.py: no lab): on a phone a row is a box of two lines (web/narrow.py
TABLES), so what only a browser knows is looked at here: what is shown and how high it is, what a tap reaches, and a
list of 3000 jobs under a finger, sorted, turned, and made wide again. Against the lab: the other test_web_*.py, with
and without SLURP_PHONE=1."""
import os
import re
import subprocess
import sys
import time
import urllib.request

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from browserkit import phone_options  # noqa: E402
from linkkit import free_port  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
JOBS = 3000

# the table in sight: its scroller, the rows drawn, those in view
TABLE = "[...document.querySelectorAll('.q-table__middle')].find((e) => e.offsetParent !== null)"
SEEN = """() => { const m = %s, box = m.getBoundingClientRect(), head = m.querySelector('thead').getBoundingClientRect().height;
  const rows = [...m.querySelectorAll('tbody:not(.q-virtual-scroll__padding) > tr')], in_view = rows.filter((r) => {
    const b = r.getBoundingClientRect(); return b.bottom > box.top + 1 && b.top < box.bottom - 1; });
  const last = in_view.length && in_view[in_view.length - 1].getBoundingClientRect().bottom, first = in_view.length && in_view[0].getBoundingClientRect().top;
  return {drawn: rows.length, seen: in_view.map((r) => r.querySelector('.slurp-row-title').textContent.trim()), all: rows.map((r) => r.querySelector('.slurp-row-title').textContent.trim()),
    heights: rows.map((r) => Math.round(r.getBoundingClientRect().height)), at: Math.round(m.scrollTop), of: m.scrollHeight, high: m.clientHeight,
    empty: !in_view.length || first > box.top + head + 1 || last < box.bottom - 2 && m.scrollTop + m.clientHeight < m.scrollHeight - 2}; }""" % TABLE


# the page's frames: held() keeps what waits for one, as in a page in the background (or as a slow phone does for a moment); seen() gives it all
FRAMES = """(() => { const real = window.requestAnimationFrame.bind(window), waiting = []; let hold = false;
  window.requestAnimationFrame = (f) => hold ? waiting.push(f) : real(f);
  window.held = () => { hold = true; };
  window.seen = () => { hold = false; for (const f of waiting.splice(0)) real(f); }; })()"""


class Tables:
  """The served page in a browser: page() opens one at a phone's size or wide; the rest is for the one opened last"""

  def __init__(self, url, playwright, browser, name):
    self.url, self.playwright, self.browser, self.name, self.contexts, self.errors = url, playwright, browser, name, [], []

  def page(self, phone=True, width=390, height=844, **options):
    base = phone_options(self.playwright, self.name) | {"viewport": {"width": width, "height": height}} if phone else {"viewport": {"width": 1280, "height": 720}}
    context = self.browser.new_context(**base | options)
    self.contexts.append(context)
    context.set_default_timeout(10000)
    self.shown = page = context.new_page()
    self.phone = phone
    page.on("pageerror", lambda e: None if str(e).startswith("ResizeObserver loop") else self.errors.append(str(e)))
    page.goto(self.url)
    self.cluster()
    return page

  def one(self, name):
    """A page with one table, empty and out of sight -> it, change(rows=…, shown=…)"""
    self.contexts.append(context := self.browser.new_context(**phone_options(self.playwright, self.name)))
    self.shown = page = context.new_page()
    page.on("pageerror", lambda e: None if str(e).startswith("ResizeObserver loop") else self.errors.append(str(e)))
    page.add_init_script(FRAMES)
    page.goto(f"{self.url}one?name={name}")
    page.locator(".q-table__middle").wait_for(state="attached")
    page.wait_for_timeout(500)
    def change(wait=200, **what): # (Quasar looks at new rows after 35 ms, on an iPhone 120)
      assert context.request.get(f"{self.url}one/change", params=dict(what, name=name)).ok
      page.wait_for_timeout(wait)
    return page, change

  def tap(self, what):
    what.tap() if self.phone else what.click()

  def cluster(self, subtab="Jobs"):
    self.tap(self.shown.get_by_role("tab").filter(has_text="Local").first)
    self.tap(self.shown.get_by_role("tab").filter(has_text=subtab, visible=True).first)
    self.wait("m => m.querySelectorAll('tbody tr').length > 3")

  def transfers(self, subtab):
    self.tap(self.shown.get_by_role("tab").filter(has_text="Transfers").first)
    self.tap(self.shown.get_by_role("tab").filter(has_text=subtab, visible=True).first)
    self.wait("m => m.querySelectorAll('tbody tr').length > 3")

  def menu(self, action):
    self.tap(self.shown.get_by_test_id("menu"))
    self.tap(self.shown.get_by_test_id("menu-" + action))

  def wait(self, condition):
    """…until the table in sight fulfils it (a function of its scroller)"""
    self.shown.wait_for_function("() => { const m = %s; return !!m && (%s)(m); }" % (TABLE, condition))

  def seen(self):
    return self.shown.evaluate(SEEN)

  def row(self, title):
    return self.shown.locator("tbody > tr").filter(has=self.shown.locator(".slurp-row-title", has_text=title), visible=True).first

  def cell(self, title, column):
    """A cell of a row, by the position of its column's header (all of them are in the page, also those not shown; a header
    may have an icon: not of its text)"""
    names = self.shown.evaluate("() => [...%s.querySelectorAll('thead th')].map((th) => "
                                "[...th.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').replace(/[▲▼]/g, '').trim().toLowerCase())" % TABLE)
    return self.row(title).locator("td").nth(names.index(column.lower()))

  def header(self, column):
    return self.shown.locator("thead th", has_text=re.compile(rf"^\s*{re.escape(column)}\s*([▲▼]|arrow_\w+)?\s*$", re.I)).filter(visible=True).first # (arrow_…: Quasar's icon)

  def scroll(self, to):
    """The table scrolled to a place, its rows there drawn (Quasar draws them when the scrolling pauses) -> settled()"""
    self.settled() # (one that has just come is measured, and begins at its top again)
    self.shown.evaluate("to => { %s.scrollTop = to; }" % TABLE, to)
    self.shown.wait_for_timeout(300)
    return self.settled()

  def scroll_new(self, to):
    """…a table that has just come: it goes to its top once more when it is measured, however long that takes here"""
    for _ in range(8):
      now = self.scroll(to)
      if abs(now["at"] - to) < 100:
        break
    return now

  def settled(self):
    """…until neither the place nor the rows drawn change any more"""
    before = None
    for _ in range(60):
      now = self.seen()
      if before == now:
        return now
      before = now
      self.shown.wait_for_timeout(150)
    return now

  def wider(self):
    return self.shown.evaluate("document.documentElement.scrollWidth") - self.shown.viewport_size["width"]


@pytest.fixture(scope="module")
def served(tmp_path_factory):
  """The web UI in a process of its own -> its address"""
  folder = str(tmp_path_factory.mktemp("tables"))
  env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HERE, "..", "..", "src"), os.environ.get("PYTHONPATH", "")]), SLURP_NO_UPDATE_CHECK="1",
             SLURP_REFRESH_SECONDS="100000", **{name: os.path.join(folder, name.lower()) for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME")})
  env.pop("PYTEST_CURRENT_TEST", None) # (with it, NiceGUI takes its settings from its own test setup)
  port = free_port()
  url = f"http://127.0.0.1:{port}/"
  with open(os.path.join(folder, "log"), "w") as log:
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, "tables_page.py"), str(port), str(JOBS)], env=env, stdout=log, stderr=log)
    try:
      for _ in range(300):
        try:
          urllib.request.urlopen(url, timeout=1)
          break
        except OSError:
          assert proc.poll() is None, open(os.path.join(folder, "log")).read()[-3000:]
          time.sleep(0.1)
      yield url
    finally:
      proc.terminate()
      proc.wait(10)


@pytest.fixture
def tables(served, playwright, browser, browser_name, check):
  tables = Tables(served, playwright, browser, browser_name)
  yield tables
  for context in tables.contexts:
    context.close()
  check("no error in the page", not tables.errors, tables.errors)


@pytest.mark.parametrize("size", [(390, 844), (320, 568), (844, 390)], ids=["upright", "small", "sideways"])
def test_a_row_is_two_lines(tables, check, size):
  page = tables.page(width=size[0], height=size[1])
  seen = tables.settled()
  check("no row is higher than its two lines (three where an estimate has no room), none narrower than a finger", all(44 <= h <= 90 for h in seen["heights"])
        and sorted(seen["heights"])[len(seen["heights"]) // 2] <= 64, seen["heights"])
  check("the page is not wider than the screen", tables.wider() <= 0, tables.wider())
  top = lambda what: what.bounding_box()["y"] + what.bounding_box()["height"] / 2
  row = "run02998"
  name, state, number, elapsed = (tables.cell(row, column) for column in ("Name", "State", "Job ID", "Elapsed / limit"))
  check("name and state in the first line, the number and the time in the second", abs(top(name) - top(state)) < 4 and abs(top(number) - top(elapsed)) < 4
        and top(number) > top(name) + 12, [top(e) for e in (name, state, number, elapsed)])
  check("Nodes, Start, End and Command are left out", not any(tables.cell(row, column).is_visible() for column in ("Nodes", "Start", "End", "Command")))
  if size[0] < 700:
    swiped = page.evaluate("() => { const tr = %s.querySelector('thead tr'); tr.scrollLeft = 9999; return [tr.scrollLeft > 100, tr.lastElementChild.getBoundingClientRect().right <= innerWidth]; }" % TABLE)
    check("the header is one row of words that a finger swipes: its last word comes into sight", swiped == [True, True], swiped)


def test_a_wide_page_has_its_table(tables, check):
  page = tables.page(phone=False)
  seen = tables.settled()
  check("a row is one line", all(27 <= h <= 34 for h in seen["heights"]), seen["heights"])
  shown = page.evaluate("""() => { const m = %s, tr = m.querySelector('tbody.q-virtual-scroll__content > tr:nth-child(3)');
    return [[...tr.children].every((td) => getComputedStyle(td).display === 'table-cell'), [...m.querySelectorAll('thead th')].length === tr.children.length]; }""" % TABLE)
  check("…with all its columns", shown == [True, True], shown)
  check("…and all its controls: what only a phone has is not there", not page.get_by_test_id("jobs-fold").is_visible()
        and page.get_by_text("group arrays").filter(visible=True).count() == 1 and page.get_by_role("button", name="New job script…").filter(visible=True).count() == 1)


def test_what_a_tap_reaches(tables, check):
  page = tables.page()
  toggle = page.locator(".slurp-toggle").filter(visible=True).first
  box = toggle.bounding_box()
  check("▸ of an array has a finger's size", box["width"] >= 36 and box["height"] >= 36, box)
  toggle.tap()
  tables.wait("m => [...m.querySelectorAll('tbody tr')].filter((r) => r.textContent.includes('sweep')).length > 5")
  check("a tap on it lists the tasks under it, and opens nothing", page.get_by_role("tab").filter(visible=True, has_text=str(1_000_000 + JOBS)).count() == 0)
  toggle.tap()
  tables.wait("m => [...m.querySelectorAll('tbody tr')].filter((r) => r.textContent.includes('sweep')).length === 1")
  mark = tables.row("run02998").locator("td").first
  box = mark.bounding_box()
  check("the mark's column: a finger's width, the row's height", box["width"] >= 44 and box["height"] >= 56, box)
  mark.tap(position={"x": 6, "y": 6}) # (its edge: the checkbox takes all of it)
  color = lambda title: tables.row(title).evaluate("e => getComputedStyle(e).backgroundColor")
  page.wait_for_function("e => e.classList.contains('selected')", arg=tables.row("run02998").element_handle())
  check("a tap at its edge marks the row: the whole row is coloured", color("run02998") != color("run02997"), (color("run02998"), color("run02997")))
  tables.row("run02998").locator(".slurp-row-title").tap()
  page.get_by_role("tab").filter(visible=True, has_text="1002998").first.wait_for()
  check("a tap on the row opens the job", True)


def test_sorted_by_a_column_left_out(tables, check):
  tables.page()
  label = lambda cell: cell.evaluate("e => getComputedStyle(e, '::before').content.replace(/[\"' ]/g, '')")
  tables.header("Nodes").tap()
  tables.wait("m => /[▲▼]/.test([...m.querySelectorAll('thead th')].find((th) => /^\\s*Nodes/i.test(th.textContent)).textContent)")
  row = tables.settled()["seen"][1]
  nodes = tables.cell(row, "Nodes")
  check("sorted by Nodes: each row says its nodes, with the column's name before the number", nodes.is_visible() and label(nodes) == "Nodes", (nodes.is_visible(), label(nodes)))
  check("…the other columns left out stay so", not any(tables.cell(row, column).is_visible() for column in ("Start", "End", "Command")))
  tables.header("Name").tap()
  tables.wait("m => /[▲▼]/.test([...m.querySelectorAll('thead th')].find((th) => /^\\s*Name/i.test(th.textContent)).textContent)")
  tables.settled()
  check("sorted by another: left out again", not tables.cell(tables.seen()["seen"][1], "Nodes").is_visible())


def test_the_controls_fold(tables, check):
  page = tables.page()
  fold = page.get_by_test_id("jobs-fold")
  folded = lambda: [page.get_by_text(words, exact=True).filter(visible=True).count() for words in ("finished since", "group arrays", "Only problems")]
  coloured = lambda: "text-primary" in (fold.get_attribute("class") or "")
  check("over the list: the countdown, the filter; what says which jobs are listed is folded", folded() == [0, 0, 0]
        and page.locator(".slurp-controls .slurp-countdown").is_visible() and fold.is_visible())
  check("…the button says what it is and that it is closed, uncoloured: all as usual", (fold.get_attribute("aria-label"), fold.get_attribute("aria-expanded"), coloured())
        == ("which jobs are listed", "false", False), (fold.get_attribute("aria-label"), fold.get_attribute("aria-expanded"), coloured()))
  high = lambda: page.evaluate("%s.getBoundingClientRect().top + window.scrollY" % TABLE) # (in the page: Playwright scrolls it when it taps again)
  before = high()
  fold.tap()
  page.get_by_text("group arrays", exact=True).filter(visible=True).wait_for()
  check("a tap unfolds them", folded() == [1, 1, 1] and fold.get_attribute("aria-expanded") == "true" and tables.wider() <= 0, (folded(), tables.wider()))
  page.get_by_text("group arrays", exact=True).tap()
  page.wait_for_function("e => e.classList.contains('text-primary')", arg=fold.element_handle())
  check("arrays not grouped: the button is coloured, also folded", True)
  page.get_by_text("Only problems", exact=True).tap()
  tables.wait("m => ![...m.querySelectorAll('tbody tr')].some((r) => r.textContent.includes('COMPLETED'))")
  fold.tap()
  page.get_by_text("group arrays", exact=True).filter(visible=True).wait_for(state="hidden")
  check("a tap folds them again; Only problems stays in sight while it is on (few jobs are listed: it says why)", folded() == [0, 0, 1], folded())
  page.get_by_text("Only problems", exact=True).tap()
  page.get_by_text("Only problems", exact=True).filter(visible=True).wait_for(state="hidden")
  fold.tap()
  page.get_by_text("group arrays", exact=True).tap()
  page.wait_for_function("e => !e.classList.contains('text-primary')", arg=fold.element_handle())
  fold.tap()
  page.get_by_text("group arrays", exact=True).filter(visible=True).wait_for(state="hidden")
  check("…all as before", abs(high() - before) < 2 and folded() == [0, 0, 0], (before, high(), folded()))


def test_a_jobs_steps_and_an_arrays_tasks(tables, check):
  page = tables.page()
  middle = lambda cell: cell.bounding_box()["y"] + cell.bounding_box()["height"] / 2
  label = lambda cell: cell.evaluate("e => getComputedStyle(e, '::before').content.replace(/[\"' ]/g, '')")
  running = next(title for title in tables.settled()["seen"][1:] if "RUNNING" in tables.row(title).text_content())
  tables.row(running).locator(".slurp-row-title").tap()
  tables.wait("m => m.textContent.includes('srun --cpu-bind')")
  step = lambda column: tables.cell("app", column)
  lines = [middle(step(column)) for column in ("Name", "State", "Step", "Elapsed", "MaxRSS", "Command")]
  check("a step: its name and state; under them its number, time and memory, this one with its column's name; then its command", abs(lines[0] - lines[1]) < 4
        and max(lines[2:5]) - min(lines[2:5]) < 4 and lines[0] + 12 < lines[2] < lines[5] - 12 and label(step("MaxRSS")) == "MaxRSS" and tables.wider() <= 0, lines)
  cancel, row = tables.row("app").get_by_role("button", name="Cancel"), tables.row("app").bounding_box()
  check("…its Cancel at the end of the second line, for a finger", abs(middle(cancel) - lines[2]) < 6 and cancel.bounding_box()["height"] >= 36
        and row["x"] + row["width"] - cancel.bounding_box()["x"] - cancel.bounding_box()["width"] < 14, (cancel.bounding_box(), row))
  out = ("Exit", "Tasks", "Nodes", "~Total RSS")
  tables.header("Elapsed").tap()
  check("…what a phone has no room for is left out, its header too, also when they are sorted", not any(step(column).is_visible() for column in out)
        and not any(page.locator("th", has_text=re.compile(rf"^\s*{re.escape(column)}")).filter(visible=True).count() for column in out))
  tables.tap(page.get_by_role("tab").filter(has_text="Jobs", visible=True).first)
  tables.row("sweep").locator(".slurp-row-title").tap()
  tables.tap(page.get_by_role("tab").filter(has_text="Tasks", visible=True).first)
  tables.wait("m => m.querySelectorAll('tbody tr').length > 10")
  task = lambda column: tables.cell(tables.settled()["seen"][0], column)
  lines = [middle(task(column)) for column in ("Task", "State", "Run time", "Node")]
  check("a task: its number and state, under them its run time and node", abs(lines[0] - lines[1]) < 4 and abs(lines[2] - lines[3]) < 4 and lines[2] > lines[0] + 12
        and not task("Submit").is_visible(), lines)
  tables.header("Submit").tap()
  page.wait_for_function("() => [...%s.querySelectorAll('th')].some((th) => /Submit/i.test(th.textContent) && /[▲▼]/.test(th.textContent))" % TABLE)
  check("sorted by Submit: it shows, with its name", task("Submit").is_visible() and label(task("Submit")) == "Submit", label(task("Submit")))


def test_3000_jobs_under_a_finger(tables, check):
  """(what Quasar takes for the height of a row not drawn yet is a phone's row: else the place jumps while one scrolls)"""
  page = tables.page()
  seen = tables.settled()
  rows = JOBS + 1 # (and the array)
  check("the list is as high as its rows", abs(seen["of"] - rows * 62) < rows, (seen["of"], rows * 62))
  for to in (20000, 100000, 60000):
    now = tables.scroll(to)
    check(f"scrolled to {to}: there it stays, rows all over the view", abs(now["at"] - to) < 40 and not now["empty"], now)
  end = tables.scroll(10 ** 7)
  check("at the end: the last job", end["seen"][-1].startswith("run00000") and not end["empty"], (end["seen"][-3:], end["at"], end["of"]))
  check("back at the top: the first", tables.scroll(0)["seen"][0] == "sweep", tables.seen()["seen"][:2])
  if tables.name != "chromium":
    return # (touches are sent through Chromium's protocol)
  touch = page.context.new_cdp_session(page)
  page.evaluate("%s.scrollIntoView({block: 'end'})" % TABLE)
  def swipe(way, n=1, pause=60):
    for _ in range(n):
      y = 700 if way < 0 else 250
      touch.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": 200, "y": y}]})
      for step in range(1, 9):
        touch.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": 200, "y": y + way * 50 * step}]})
        page.wait_for_timeout(12)
      touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
      page.wait_for_timeout(pause)
  swipe(-1, 10)
  down = tables.settled()
  check("ten quick swipes down: far down, and rows are there", down["at"] > 3000 and not down["empty"], (down["at"], down["seen"]))
  swipe(1, 4)
  up = tables.settled()
  check("…back up", 0 < up["at"] < down["at"] - 800 and not up["empty"], (up["at"], up["seen"]))
  swipe(1, 25)
  check("…to the top", tables.settled()["seen"][0] == "sweep", tables.seen())
  check("no job was opened by a finger that scrolls", page.locator(".slurp-subnav:visible .q-tab:visible").count() == 2)


@pytest.mark.parametrize("phone", [True, False], ids=["phone", "wide"])
def test_back_to_the_list(tables, check, phone):
  """A job opened from the middle of the list, or another tab: back, the list is where one left it"""
  page = tables.page(phone)
  was = tables.scroll(30000)
  tables.tap(tables.row(was["seen"][len(was["seen"]) // 2]).locator(".slurp-row-title"))
  page.locator(".slurp-job-bar:visible").wait_for()
  tables.tap(page.get_by_role("tab").filter(has_text="Jobs", visible=True).first)
  tables.wait("m => m.querySelectorAll('tbody tr').length > 3")
  back = tables.settled()["seen"]
  same = lambda: was["seen"][1] in back[:3] # (to a row: the place counts from what Quasar takes for the height of the rows not drawn)
  check("back from a job: the same rows", was["at"] > 20000 and same(), (was["at"], was["seen"][:3], back[:3]))
  tables.transfers("All transfers")
  tables.cluster()
  back = tables.settled()["seen"]
  check("…from another tab too", same(), (was["seen"][:3], back[:3]))


def test_a_phone_is_turned(tables, check):
  """The rows' heights are measured again: a path in two lines needs one when the phone is held sideways (else the old
  heights stay, and what was in view is gone by all the lines that changed)"""
  page = tables.page()
  def turned(width, height, shown):
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(300)
    now = tables.settled()
    check(f"turned to {width}x{height}: what was at the top is in sight", set(shown["seen"][:2]) & set(now["seen"][:5]) and not now["empty"] and tables.wider() <= 0,
          (shown["seen"], now["seen"], now["at"], now["of"]))
    return now
  jobs = tables.scroll_new(40000)
  turned(844, 390, jobs)
  turned(390, 844, jobs)
  tables.menu("scratch")
  tables.wait("m => m.textContent.includes('/scratch/me')")
  upright = tables.scroll_new(30000)
  side = turned(844, 390, upright)
  check("…(in the middle of the list, its rows are lower now)", jobs["at"] > 39000 and upright["at"] > 29000 and max(side["heights"]) < min(upright["heights"]) - 15,
        (jobs["at"], upright["at"], upright["heights"][:3], side["heights"][:3]))
  turned(390, 844, side)


def test_a_window_made_narrow_and_wide(tables, check):
  """The same page with the other kind of rows: what is taken for the height of a row follows (Quasar leaves the row that
  was at the top in view, not in its place)"""
  page = tables.page(phone=False)
  wide = tables.scroll_new(30000)
  page.set_viewport_size({"width": 420, "height": 720})
  page.wait_for_timeout(500)
  narrow = tables.settled()
  check("made narrow: rows of two lines, the one that was at the top in view", wide["at"] > 29000 and min(narrow["heights"]) > 50 and wide["seen"][1] in narrow["seen"]
        and not narrow["empty"], (wide["at"], wide["seen"], narrow["seen"], narrow["heights"]))
  check("…the list is as high as such rows are", narrow["of"] > JOBS * 55, narrow["of"])
  page.set_viewport_size({"width": 1280, "height": 720})
  page.wait_for_timeout(500)
  again = tables.settled()
  check("made wide again: rows of one line, what was in view there, the list as high as before", max(again["heights"]) < 40 and narrow["seen"][1] in again["seen"]
        and abs(again["of"] - wide["of"]) < wide["of"] * 0.1, (wide["seen"], again["seen"], wide["of"], again["of"]))
  held = []
  page.route("**/nicegui.js", lambda route: held.append(route))
  with page.expect_request("**/nicegui.js"):
    page.goto(tables.url, wait_until="commit")
  page.wait_for_function("!!document.body", polling=50) # (its head's scripts have run; WebKit draws no frame yet to wait by)
  page.set_viewport_size({"width": 420, "height": 720})
  page.wait_for_timeout(300)
  held[0].continue_()
  tables.cluster()
  check("made narrow while it loads, before anything is there to measure: no error, and the rows of a narrow page",
        not tables.errors and min(tables.settled()["heights"]) > 50, tables.errors)


def test_a_window_that_gets_higher(tables, check):
  page = tables.page(phone=False)
  for to in (0, 30000):
    page.set_viewport_size({"width": 1280, "height": 420})
    before = tables.scroll_new(to)
    page.set_viewport_size({"width": 1280, "height": 1000})
    page.wait_for_timeout(1000)
    after = tables.settled()
    check(f"a window that gets higher, its list at {to}: rows as far as it reaches, the first one is the same", not before["empty"] and not after["empty"]
          and after["seen"][0] == before["seen"][0] and len(after["seen"]) > 2 * len(before["seen"]),
          (before["seen"][:1], len(before["seen"]), after["seen"][:1], len(after["seen"]), after["at"], after["empty"]))


def test_what_comes_later_moves_nothing(tables, check):
  """The scripts of the rows in sight are asked for when one scrolls to them, and their findings come later"""
  get = lambda what: urllib.request.urlopen(tables.url + what, timeout=5).read()
  get("forget")
  page = tables.page()
  page.wait_for_function("() => [...%s.querySelectorAll('tbody tr')].slice(0, 3).some((e) => e.textContent.includes('⚠'))" % TABLE)
  asked = int(get("asked"))
  page.evaluate("%s.scrollTop = 124000" % TABLE)
  for _ in range(100): # (drawn: in WebKit under load only after a while)
    if not tables.seen()["empty"]:
      break
    page.wait_for_timeout(50)
  early = tables.settled() # (at rest; the scripts take a second, once they are asked for)
  row = tables.row(next(t for t in early["seen"] if int(re.sub(r"\D", "", t)[:5]) % 6 in (0, 1, 2, 5))) # (a job in the queue)
  check("the rows scrolled to have no findings yet", not early["empty"] and "⚠" not in row.text_content(), row.text_content())
  page.wait_for_function("e => e.textContent.includes('⚠')", arg=row.element_handle())
  late = tables.settled()
  check("…they are asked for, those of the rows in sight", int(get("asked")) > asked)
  check("…no row became higher, none moved", early["heights"] == late["heights"] and early["seen"] == late["seen"] and early["at"] == late["at"],
        (early["heights"], late["heights"], early["at"], late["at"]))


def test_transfers_and_endpoints(tables, check):
  page = tables.page()
  tables.transfers("All transfers")
  tables.settled()
  help_at_the_right = lambda: page.locator("[data-testid^='help-']:visible").first.evaluate("e => innerWidth - e.getBoundingClientRect().right") < 30
  check("the bar over them: its ? at the right edge", help_at_the_right())
  first, other = "results of the ensemble 0", "results of the ensemble 2"
  cell = lambda column: tables.cell(other, column)
  check("a transfer: its two ends each on a line of its own, with the column's name", [cell(c).evaluate("e => getComputedStyle(e, '::before').content.replace(/[\"' ]/g, '')")
        for c in ("From", "To")] == ["From", "To"] and cell("To").bounding_box()["y"] > cell("From").bounding_box()["y"] + 12 and tables.wider() <= 0)
  chosen = lambda title: "selected" in (tables.row(title).get_attribute("class") or "")
  cell("From").tap()
  page.wait_for_function("e => e.classList.contains('selected')", arg=tables.row(other).element_handle())
  check("a tap on the line under the name chooses the row (a touch screen gives one near a link to the link)", not chosen(first))
  link = tables.row(other).get_by_role("link")
  box = link.bounding_box()
  check("the name is a link, up to the row's edge", box["height"] >= 28 and box["y"] <= tables.row(other).bounding_box()["y"] + 1, box)
  link.tap(position={"x": 20, "y": 2})
  page.get_by_text("show all …").filter(visible=True).first.tap()
  page.get_by_test_id("runs-title").filter(visible=True).wait_for()
  check("…that opens it, with its runs: each number with its column's name, what went wrong on a line of its own", tables.row("2").evaluate(
        "e => [...e.children].filter((td) => td.offsetParent && td.classList.contains('slurp-row-label')).length") == 8
        and tables.cell("2", "Message").bounding_box()["y"] > tables.cell("2", "Job / host").bounding_box()["y"] + 12 and tables.wider() <= 0)
  back, title = page.get_by_role("button", name="← Back").filter(visible=True).bounding_box(), page.get_by_test_id("runs-title").bounding_box()
  check("…← Back and ? in one line, under them what it is", help_at_the_right() and title["y"] >= back["y"] + back["height"] - 1
        and abs(page.locator("[data-testid^='help-']:visible").first.bounding_box()["y"] - back["y"]) < 6, (back, title))
  tables.row("2").tap()
  page.get_by_text("size of the files copied", exact=True).filter(visible=True).wait_for()
  beside = page.evaluate("""() => [...document.querySelectorAll('.nicegui-grid')].filter((g) => g.offsetParent && g.children.length > 4).map((g) => { const all = [...g.children].map((e) => e.getBoundingClientRect());
    return all.every((b, i) => i % 2 || all[i + 1].left > b.left + 90 && all[i + 1].top < b.bottom - 4); })""")
  check("one run: each value beside its label, of what is known of it and of rsync's statistics", beside == [True, True] and tables.wider() <= 0, beside)
  tables.transfers("Endpoints")
  tables.settled()
  check("the endpoints' bar: its ? at the right edge", help_at_the_right())
  tables.cell("bucket 3", "Kind").tap()
  page.wait_for_function("e => e.classList.contains('selected')", arg=tables.row("bucket 3").element_handle())
  check("an endpoint: a tap under its name chooses it", tables.wider() <= 0 and page.locator(".q-dialog:visible").count() == 0)


def test_old_files_in_scratch(tables, check):
  page = tables.page()
  tables.menu("scratch")
  tables.wait("m => m.textContent.includes('/scratch/me')")
  seen = tables.settled()
  path = seen["seen"][1]
  title = tables.row(path).locator(".slurp-row-title")
  check("a file: its whole path, wrapped (its end says what it is)", title.evaluate("e => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight + 1 && e.clientHeight > 30")
        and tables.wider() <= 0, title.bounding_box())
  check("…the time searched by, not the other one, nor its header", tables.cell(path, "Last access").is_visible() and not tables.cell(path, "Last modified").is_visible()
        and tables.shown.locator("th", has_text="Last modified").filter(visible=True).count() == 0)
  boxes = lambda: page.locator("[data-testid=scratch-files] .slurp-mark:visible").all_text_contents()
  check("an empty box says that a tap marks it", len(boxes()) > 5 and set(boxes()) == {""}, set(boxes()))
  tables.row(path).tap()
  page.locator("[data-testid=scratch-files] .slurp-mark:visible", has_text="check").wait_for()
  check("…and it is marked", boxes().count("check") == 1, boxes()[:4])
  field = lambda name: page.locator(".q-field", has=page.get_by_test_id(f"scratch-{name}")).bounding_box()
  bar = [field(name) for name in ("dir", "by", "days", "exclude")]
  check("the fields: each on a line of its own, wide enough to read", all(b["y"] > a["y"] + 30 for a, b in zip(bar, bar[1:])) and all(b["width"] > 100 for b in bar), bar)
  page = tables.page(phone=False)
  tables.menu("scratch")
  tables.wait("m => m.textContent.includes('/scratch/me')")
  bar = [field(name) for name in ("dir", "by", "days")]
  check("wide: both times, the fields in one line, no empty box", tables.cell(path, "Last access").is_visible() and tables.cell(path, "Last modified").is_visible()
        and max(b["y"] for b in bar) - min(b["y"] for b in bar) < 3 and boxes() == [], (bar, boxes()[:3]))


def test_the_jobs_of_a_category(tables, check):
  page = tables.page()
  tables.menu("categories")
  jobs = page.get_by_test_id("categories-jobs")
  jobs.locator("tbody tr").nth(4).wait_for(state="attached")
  high = jobs.locator(".q-table__middle").evaluate("e => e.clientHeight / innerHeight")
  check("the table leaves the tree over it in reach: at most 60 % of the screen", 0.3 < high <= 0.6, high)
  labels = jobs.locator("tbody.q-virtual-scroll__content tr").first.evaluate("e => [...e.children].filter((td) => td.classList.contains('slurp-row-label') && td.textContent).map((td) => getComputedStyle(td, '::before').content.replace(/[\"']/g, '').trim())")
  check("a job's numbers have their columns' names", {"Nodes", "Elapsed", "Node h", "Submit"} <= set(labels), labels)
  check("a category in the tree has a finger's height", page.locator(".q-tree__node-header:visible").first.bounding_box()["height"] >= 40)


def test_a_directory(tables, check, tmp_path):
  name = "a_long_name_of_a_file_as_a_program_makes_it_of_all_its_parameters_and_the_time.dat"
  for i in range(30):
    (tmp_path / f"{i:02d}_{name}").write_text("x" * 900) # ("900 Bytes": as wide as a size gets)
  (tmp_path / "a directory").mkdir()
  page = tables.page()
  def listing():
    if tables.phone:
      page.get_by_test_id("tab-actions").filter(visible=True).tap()
      page.get_by_test_id("tab-action-directory").filter(visible=True).tap()
    else:
      page.get_by_role("button", name="Open a directory…").filter(visible=True).click()
    page.locator(".q-dialog input").last.fill(str(tmp_path))
    tables.tap(page.locator(".q-dialog").get_by_role("button", name="Open", exact=True))
    page.locator(".slurp-listing tbody tr", has_text=name).first.wait_for()
    return page.locator(".slurp-listing")
  table = listing()
  row = table.locator("tbody tr", has_text="07_" + name)
  download = lambda: row.get_by_role("button", name="Download")
  cell = row.locator(".slurp-listing-name").bounding_box()
  check("a long name wraps, so that something of the rest is in sight", cell["width"] <= 0.62 * 390 and cell["height"] > 40, cell)
  box = download().bounding_box()
  check("Download is at the right edge at once, an icon with its name for a screen reader, of a finger's size", box["x"] + box["width"] <= 390 and box["width"] >= 36 and box["height"] >= 36
        and download().inner_text().strip() == "download", (box, download().inner_text()))
  end = row.locator("td").nth(2).evaluate("e => { const r = document.createRange(); r.selectNodeContents(e); return [r.getBoundingClientRect().right, e.textContent.trim()]; }")
  check("…and hides nothing of the time beside it, seconds and all", len(end[1]) == 19 and end[0] <= box["x"], (end, box))
  below = row.locator(".slurp-listing-name").evaluate("""e => { const icon = e.querySelector('.q-icon'), texts = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), r = document.createRange();
    while (texts.nextNode()) if (!icon.contains(texts.currentNode) && texts.currentNode.data.trim()) {
      r.setStart(texts.currentNode, texts.currentNode.data.search(/\\S/)); r.setEnd(texts.currentNode, r.startOffset + 1); return r.getBoundingClientRect().top - icon.getBoundingClientRect().bottom; } }""")
  check("…the name begins beside its icon, not under it", below < 0, below)
  table.locator(".q-table__middle").evaluate("e => { e.scrollLeft = 200; }")
  check("…and stays there while the rest is swiped", abs(download().bounding_box()["x"] - box["x"]) < 2, (box, download().bounding_box()))
  with page.expect_download() as got:
    download().tap()
  check("a tap on it downloads the file, and opens nothing", got.value.suggested_filename == f"07_{name}" and table.is_visible(), got.value.suggested_filename)
  check("the directory's row: of a finger's height", table.locator("tbody tr", has_text="a directory").bounding_box()["height"] >= 40)
  page = tables.page(phone=False)
  row = listing().locator("tbody tr", has_text="07_" + name)
  check("wide: a name in one line, Download in words", row.bounding_box()["height"] < 36 and download().inner_text().strip() == "Download", (row.bounding_box(), download().inner_text()))


ONE = """() => { const m = document.querySelector('.q-table__middle'), space = [...m.querySelectorAll('.q-virtual-scroll__padding')].map((e) => Math.round(e.getBoundingClientRect().height));
  return {drawn: m.querySelectorAll('.q-virtual-scroll__content > tr').length, space, at: Math.round(m.scrollTop)}; }"""

def test_rows_that_change_between_two_frames(tables, check):
  page, change = tables.one("between")
  def drawn(rows):
    """…as many as there are, or as fill what is in sight and more -> what is"""
    page.wait_for_timeout(500) # (those of before are there until the frames that waited have come)
    try:
      page.wait_for_function("rows => (%s)().drawn >= Math.min(rows, 20)" % ONE, arg=rows, timeout=4000)
    except Exception:
      pass # (told below)
    return page.evaluate(ONE)
  page.evaluate("held()")
  change(shown=True)
  change(rows=2)
  page.evaluate("seen()")
  check("a table that comes into sight without rows, and gets them before the page's next frame, has them", drawn(2)["drawn"] == 2, drawn(2))
  for was, then in ((6, (5, 6)), (30, (0, 30)), (300, (0, 300)), (12, (2, 12)), (1, (30, 2)), (0, (3,))):
    change(rows=was)
    before = drawn(was)
    page.evaluate("held()")
    for rows in then:
      change(rows=rows)
    page.evaluate("seen()")
    after = drawn(then[-1])
    check(f"{was} rows, then {' and '.join(map(str, then))} while the page is in the background: all are there when one looks", before["drawn"] >= min(was, 20)
          and after["drawn"] >= min(then[-1], 20) and (after["drawn"] < then[-1] or after["space"] == [0, 0]), (before, after))
  change(rows=30)
  drawn(30)
  page.evaluate("""() => { const q = getElement(Number(document.querySelector('.q-table__container').id.slice(3))).$refs.qRef, measure = q.resetVirtualScroll;
    window.measured = 0; q.resetVirtualScroll = () => { measured++; measure(); }; held(); }""")
  for rows in (0, 30) * 4:
    change(rows=rows, wait=300)
  page.evaluate("seen()")
  check("many changes in the background: measured again for the last one, not for each", drawn(30)["drawn"] == 30 and 1 <= page.evaluate("measured") <= 2, page.evaluate("measured"))


def test_a_scrolled_list_changes_between_two_frames(tables, check):
  page, change = tables.one("end")
  change(shown=True)
  def at_its_end():
    """…scrolled there: its last rows are drawn when the scrolling pauses, then its end is where it is"""
    for _ in range(2):
      page.evaluate("() => { const m = document.querySelector('.q-table__middle'); m.scrollTop = m.scrollHeight; }")
      page.wait_for_timeout(600)
    return page.evaluate(ONE) | {"last": page.evaluate("() => [...document.querySelectorAll('.q-virtual-scroll__content > tr')].pop().textContent.trim()")}
  # (more than a second without a frame, as in the background; or two changes shortly after each other before one)
  for was, then, wait in ((60, (62, 61), 700), (300, (306, 303), 700), (100, (30, 35), 700), (60, (62, 61), 100), (300, (306, 303), 100)):
    change(rows=was, wait=800)
    before = at_its_end()
    page.evaluate("held()")
    for rows in then:
      change(rows=rows, wait=wait)
    page.evaluate("seen()")
    page.wait_for_timeout(800)
    back, after = page.evaluate(ONE), at_its_end()
    check(f"{was} rows, scrolled to the last, then {' and '.join(map(str, then))} within {2 * wait} ms while the page has no frames: the place is about the same, not the top",
          back["at"] > 0.6 * (then[-1] * 28 - 280), back)
    check("…and the last one can be scrolled to", before["last"] == f"row {was - 1}" and after["last"] == f"row {then[-1] - 1}", (before, after))


def test_a_list_that_is_scrolled_is_not_measured(tables, check):
  page, change = tables.one("scrolled")
  change(shown=True, rows=300)
  for _ in range(8): # (a table that has just come begins at its top once more, however long that takes here)
    page.evaluate("document.querySelector('.q-table__middle').scrollTop = 2000")
    page.wait_for_timeout(600)
    if (before := page.evaluate(ONE)["at"]) > 1900:
      break
  for rows in (299, 301, 300):
    change(rows=rows, wait=500)
  check("rows come and go: the place in the list stays", page.evaluate(ONE)["at"] == before > 1900, (before, page.evaluate(ONE)))
  # (what slurp does is counted, not where each step leads: with late frames Quasar itself puts a list back to where it looked last)
  page.evaluate("""() => { const m = document.querySelector('.q-table__middle'), q = getElement(Number(m.closest('.q-table__container').id.slice(3))).$refs.qRef, measure = q.resetVirtualScroll;
    window.measured = 0; window.left = 120; q.resetVirtualScroll = () => { if (left) measured++; measure(); };
    const step = () => { m.scrollTop += 40; if (--left) requestAnimationFrame(step); }; step(); }""")
  for i in range(8):
    change(rows=300 - i % 2, wait=100)
  page.wait_for_function("left === 0")
  page.wait_for_timeout(1500)
  measured, end = page.evaluate("measured"), page.evaluate(ONE)
  check("…and while one scrolls it is not measured: it goes on from where it is", measured == 0 and end["at"] > before + 1000 and end["drawn"] > 20, (measured, before, end))
  # (measured again it would move, where the browser does not hold what is in sight, as Safari: at each return to a list that has changed)
  page.evaluate("() => { left = 1; held(); }")
  for rows in (300, 299):
    change(rows=rows, wait=700)
  page.evaluate("seen()")
  page.wait_for_timeout(800)
  check("…nor when its rows changed while the page was in the background, as none is lost there: it is where it was", page.evaluate("measured") == 0
        and page.evaluate(ONE)["at"] == end["at"], (page.evaluate("measured"), end, page.evaluate(ONE)))
