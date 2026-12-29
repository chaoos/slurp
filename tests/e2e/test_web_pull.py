"""A view that is pulled down with a finger loads again (slurp/web/pull.py), in a real browser (Playwright: Chromium with its own
touches, the others with events of the page's making: browserkit.finger()), over the fake core of the unit tests
(views_page.py: no lab): every view, what is not a pull, and where the buttons stay. The dialogs: test_web_dialogs.py; with
a connection that goes: test_web_away.py. What a pull does in slurp: tests/web/test_pull.py."""
import os
import re

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from browserkit import PULL  # noqa: E402
from pullkit import DONE, LOADED, Pulls  # noqa: E402
from test_web_views import DURING_A_TAP, served, views  # noqa: E402, F401 (fixtures)
from views_page import LOG, SCRIPT  # noqa: E402


def asked(of):
  """What slurp's app was asked since the last time (views_page.py)"""
  of.open("asked")
  with open(os.path.join(of.folder, "asked")) as f:
    return f.read().split("\n")

def asked_for(page, of, what):
  """…until it was asked for this (5 s at most)"""
  calls = asked(of)
  for _ in range(50):
    if what in calls:
      break
    page.wait_for_timeout(100)
    calls += asked(of)
  return calls


# a view (views_page.py), and what tells that it was loaded again: what slurp's app was asked, or the words that were written to its file meanwhile
VIEWS = {"overview": "overview_reload", "jobs": "reload", "job 7001": "load_details", "array": "array_overview", "file .": ("a_new_file.txt", "x", "a_new_file.txt"),
         "file notes.md": ("notes.md", "\n## Written meanwhile\n", "Written meanwhile"), f"file {SCRIPT}": (SCRIPT, "echo written-meanwhile\n", "written-meanwhile"),
         "file data.h5": "h5_reload", "file old.h5": None, "guides": "tab_facts", "catalogue": "tab_facts", "categories": "categories_reload",
         "transfers": "transfers_reload", "transfers endpoints": "transfers_reload", "transfer": "transfers_reload", "transfer waits": "transfers_reload", "step": None,
         "runs": "transfers_reload", "file core.4242": ("core.4242", "x" * 100_000, "104.1 kB"), "scratch": "scratch_search"}


@pytest.mark.parametrize("names", [list(VIEWS)[k::3] for k in range(3)], ids=["a", "b", "c"]) # (to run beside each other)
def test_every_view_loads_again(views, check, names): # noqa: F811
  page = views.page()
  p = Pulls(views, page)
  for name in names:
    if name == "overview":
      views.tab("Overview") # (of daint, the first tab shown)
      views.open("overview 11") # (its first answer is there)
    else:
      views.open(name)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(300)
    check(f"{name}: no button for it in sight", not p.in_sight(), p.in_sight())
    if name not in ("guides", "catalogue", "step", "runs", "file core.4242", "scratch"):
      check("…but there for a screen reader, which cannot pull", p.there())
    what = VIEWS[name]
    if isinstance(what, tuple):
      views.write(*what[:2])
    asked(views)
    page.evaluate("window.moved = 0; new PerformanceObserver((all) => { for (const e of all.getEntries()) window.moved += e.value; }).observe({type: 'layout-shift'})")
    if name == "overview": # (the fake core's load ends when the test says so)
      page.evaluate(PULL, {})
      page.wait_for_timeout(1000)
      calls = asked(views)
      check("…pulled down: it is loaded again, the arrow turns until slurp has the answer", page.evaluate("window.seen.at(-1)") == "asked" and calls.count(what) == 1, (page.evaluate("window.seen"), calls))
      views.open("overview 11")
      page.wait_for_function(DONE)
      continue
    seen = p.pull()
    check("…pulled down: an arrow comes, turns, goes; slurp was told once", seen == LOADED and p.told() == 1, (seen, p.told()))
    if isinstance(what, tuple):
      page.get_by_text(what[2]).filter(visible=True).first.wait_for()
    elif what is not None:
      calls = asked(views)
      check("…and it was loaded again, once", calls.count(what) == 1, calls)
    check("…nothing is wider than the screen", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))


def test_what_is_no_pull(views, check): # noqa: F811
  page = views.page()
  views.open("jobs")
  p = Pulls(views, page)
  asked(views)
  check("not far enough: the arrow goes back", p.pull(by=(0, 80)) == ["pulled", "back", ""] and not p.told())
  check("sideways, or up: no arrow", not p.pull(by=(200, 60)) and not p.pull(by=(0, -150)))
  page.evaluate("window.scrollTo(0, 0)")
  page.wait_for_timeout(200)
  seen = p.pull(ends="touchcancel")
  check("the system took the finger (a message came): nothing is loaded", seen[-2:] == ["back", ""] and "asked" not in seen, seen)
  page.evaluate(PULL, {"fingers": 2})
  check("two fingers: they zoom", not p.told() and page.evaluate("window.seen.at(-1) ?? ''") == "", page.evaluate("window.seen"))
  page.get_by_test_id("menu").tap()
  page.locator(".q-menu:visible:not([class*='q-transition'])").wait_for()
  check("a menu is open: not the view under it", not p.pull(over=page.locator(".q-menu .q-item").filter(visible=True).nth(2)) and not p.pull(x=330, y=700))
  page.keyboard.press("Escape")
  page.locator(".q-menu").wait_for(state="detached")
  field = page.locator(".slurp-filter input").filter(visible=True).first
  field.tap()
  check("in a field one types in: no", not p.pull(over=field))
  check("nothing of all that asked slurp for the jobs", "reload" not in asked(views))
  field.blur()
  check("then a pull does", p.pull() == LOADED and "reload" in asked(views))
  page.evaluate("window.seen.length = 0")
  page.evaluate(PULL, {"anew": True})
  page.wait_for_function(DONE)
  check("…also when what is under the finger is drawn anew meanwhile", page.evaluate("window.seen") == LOADED and "reload" in asked(views), page.evaluate("window.seen"))
  views.open("job 7001")
  page.get_by_text("file11.dat").filter(visible=True).first.wait_for()
  page.wait_for_function("window.scrollTo(0, 300), window.scrollY > 250")
  page.wait_for_timeout(300)
  seen = p.pull(by=(0, 250))
  check("a page that is scrolled goes back to its top", not seen and (views.name != "chromium" or page.evaluate("window.scrollY") < 200), (seen, page.evaluate("window.scrollY")))


# what a browser of a test does not do by itself: a page that is zoomed (seen("offsetTop", 99), seen("scale", 1.3): what the browser says is seen of it)
SEEN = """(() => {
  const said = {};
  window.seen_part = (offsetTop, scale) => Object.assign(said, {offsetTop, scale});
  for (const what of ["offsetTop", "scale"]) {
    const get = Object.getOwnPropertyDescriptor(VisualViewport.prototype, what).get;
    Object.defineProperty(window.visualViewport, what, {get: () => said[what] ?? get.call(window.visualViewport), configurable: true});
  }
})()"""
# selects the first of these words that is in sight -> where they end
SELECT = """(words) => {
  const all = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (all.nextNode()) {
    const at = all.currentNode.data.indexOf(words), range = document.createRange();
    if (at < 0 || !all.currentNode.parentElement.getClientRects().length) continue;
    range.setStart(all.currentNode, at); range.setEnd(all.currentNode, at + words.length);
    getSelection().removeAllRanges(); getSelection().addRange(range);
    const box = range.getBoundingClientRect();
    return {x: box.right, y: box.bottom};
  }
}"""

def test_a_finger_that_moves_something_else(views, check): # noqa: F811
  """What is seen of a zoomed page, or while a keyboard is there; an end of what is selected"""
  page = views.page(script=SEEN)
  p = Pulls(views, page)
  views.open(f"file {LOG}")
  page.get_by_role("button", name="Top", exact=True).filter(visible=True).tap()
  page.wait_for_timeout(500)
  seen = lambda *part: page.evaluate("(part) => window.seen_part(...part)", part)
  seen(99, 1.3)
  check("zoomed, its upper part is out of sight: each finger moves what is seen", not p.pull(y=600) and not p.pull(y=600) and not p.told())
  seen(0, 1.3)
  check("…its upper part is in sight: read again", p.pull(y=600) == LOADED)
  seen(24, 1)
  page.evaluate("document.body.classList.add('slurp-keyboard')")
  check("while there is a keyboard: each finger moves what is seen", not p.pull(y=600) and not p.pull(y=600) and not p.told())
  page.evaluate("document.body.classList.remove('slurp-keyboard')")
  views.open("job 7001")
  page.get_by_text("file11.dat").filter(visible=True).first.wait_for()
  page.evaluate("window.scrollTo(0, 0)")
  page.wait_for_timeout(300)
  moves = lambda top: page.evaluate("(top) => { window.seen_part(top, 1); window.visualViewport.dispatchEvent(new Event('scroll')); }", top)
  moves(0)
  moves(24)
  check("…none, but the browser says there is more above: a finger may move it", not p.pull() and not p.told())
  moves(24)
  check("…it did not (iOS 26 says so for good, once there was a keyboard): the next one loads the view again, and each after it", p.pull() == LOADED and p.pull() == LOADED)
  moves(0)
  moves(24)
  check("…it did, and what is seen went down again: a finger moves it", not p.pull())
  seen(None, None)
  at = page.evaluate(SELECT, "srun")
  check("an end of what is selected: the finger moves it", not p.pull(x=at["x"] - 2, y=at["y"] - 3) and not p.pull(x=at["x"] + 40, y=at["y"] - 6) and not p.told(), at)
  page.evaluate("window.seen.length = 0")
  page.evaluate(PULL, {"y": at["y"] + 150, "rest": 500})
  check("a finger that rested first selects, from anywhere", page.evaluate("!window.seen.length"), page.evaluate("window.seen"))
  check("one that goes down at once beside it: loaded again", p.pull(y=at["y"] + 150) == LOADED, at)


def test_while_the_connection_is_down(views, check): # noqa: F811
  """The page takes no finger then, so none scrolls what is in it: a log keeps its place, at its buttons a pull connects and reads it again"""
  page = views.page()
  views.open(f"file {LOG}")
  p = Pulls(views, page)
  text = page.locator(".slurp-pager:visible")
  page.get_by_role("button", name="Top", exact=True).filter(visible=True).tap()
  page.wait_for_timeout(500)
  text.evaluate("e => { e.scrollTop = 5000; }")
  page.wait_for_timeout(500)
  was = text.evaluate("e => e.scrollTop")
  page.evaluate("window.socket.disconnect()")
  page.wait_for_function("document.body.classList.contains('slurp-down')")
  check("over a log in its middle: nothing", not p.pull(y=600) and text.evaluate("e => e.scrollTop") == was > 4000, (was, text.evaluate("e => e.scrollTop")))
  box = page.get_by_role("button", name="Next").filter(visible=True).first.bounding_box()
  check("over its buttons: connected at once, and read again", p.pull(x=box["x"] + 10, y=box["y"] + 10) == LOADED and page.evaluate("window.socket.connected"))


def test_the_end_of_a_long_log(views, check): # noqa: F811
  """It is not shown whole: at the top of what is a finger that goes down reads on (a pull threw one back to the log's end)"""
  views.write("a_long_one.log", "".join(f"step {k:>7}  some words of a log that is long\n" for k in range(1, 120001)))
  page = views.page()
  views.open("file a_long_one.log")
  p = Pulls(views, page)
  text = page.locator(".slurp-pager:visible")
  page.get_by_role("button", name="Bottom").filter(visible=True).tap()
  page.wait_for_function("() => [...document.querySelectorAll('[data-above]')].some((e) => e.getClientRects().length)")
  text.evaluate("e => { e.scrollTop = 0; }")
  check("no arrow, it is not read anew", not p.pull(y=600) and not p.told(), page.evaluate("window.seen"))
  page.evaluate("window.socket.disconnect()")
  page.wait_for_function("document.body.classList.contains('slurp-down')")
  text.evaluate("e => { e.scrollTop = 0; }") # (what is above it cannot come now)
  check("…nor with the connection down", not p.pull(y=600) and not page.evaluate("window.seen.length"), page.evaluate("window.seen"))
  page.evaluate("window.slurpCome()")
  page.wait_for_function("!document.body.classList.contains('slurp-down')")
  page.get_by_role("button", name="Top", exact=True).filter(visible=True).tap()
  page.get_by_text(re.compile("^step +1 ")).filter(visible=True).wait_for()
  page.wait_for_timeout(300)
  check("at the log's own top: it is", p.pull(y=600) == LOADED)
  page.evaluate("document.body.style.minHeight = '2000px'")
  page.wait_for_function("window.scrollTo(0, 60), window.scrollY > 50")
  page.wait_for_timeout(300)
  check("…also where the page is scrolled: the log leaves it nothing of the finger", p.pull(y=500) == LOADED and page.evaluate("window.scrollY") > 50, (page.evaluate("window.seen"), page.evaluate("window.scrollY")))


def test_the_job_list_stands_still(views, check): # noqa: F811
  """While it loads: Abort is there (its Reload is not), and what it says of the load moves no row under a finger"""
  page = views.page()
  views.open("jobs")
  p = Pulls(views, page)
  row, countdown = page.locator(".q-table tbody tr").filter(visible=True).nth(1), page.locator(".slurp-controls .slurp-countdown").filter(visible=True)
  where = lambda: [round(row.bounding_box()[k]) for k in ("x", "y")]
  abort = page.get_by_role("button", name="Abort").filter(visible=True)
  before = where()
  check("at rest: neither Reload nor Abort", not p.in_sight() and not abort.count())
  asked(views)
  views.open("list loading")
  abort.wait_for()
  page.get_by_text(re.compile("^loading jobs")).filter(visible=True).wait_for()
  check("it loads: Abort, and nothing moved", where() == before and abort.bounding_box()["width"] > 60, (before, where(), abort.bounding_box()))
  page.evaluate(PULL, {})
  page.wait_for_timeout(1000)
  calls = asked(views)
  check("pulled down then: that load is waited for, it is neither ended nor asked for again", page.evaluate("window.seen.at(-1)") == "asked" and not {"reload", "abort"} & set(calls), (page.evaluate("window.seen"), calls))
  page.evaluate(PULL, {})
  check("…and once more: the arrow turns on", page.evaluate("window.seen") == LOADED[:3] and p.told() == 1, page.evaluate("window.seen"))
  views.open("list files")
  page.wait_for_function(DONE)
  page.get_by_text(re.compile("^reading the files of the jobs")).filter(visible=True).wait_for()
  check("the list is there, the files of its jobs are read: the arrow is gone, nothing moved", where() == before, (before, where()))
  abort.tap()
  check("a tap on Abort ends it", "abort" in asked_for(page, views, "abort"))
  views.open("list")
  abort.wait_for(state="hidden")
  check("at rest again: as before", where() == before and not p.in_sight(), (before, where()))
  countdown.tap()
  page.get_by_text("automatic refreshing off (reload this view by hand)").wait_for()
  check("a tap on the countdown: how to load it now", True)
  page.locator(".q-notification").first.wait_for(state="detached")
  countdown.tap()
  page.get_by_text("automatic refreshing on").wait_for()
  views.open("list no Slurm")
  check("no Slurm: it says how to look again on a phone", page.get_by_text("Pull down to look again").filter(visible=True).count() == 1 and not page.get_by_text("looks again").filter(visible=True).count())
  asked(views)
  check("…and does", p.pull() == LOADED and "reload" in asked(views))
  views.open("list")


@pytest.mark.parametrize("width", [320, 360, 390])
def test_a_load_moves_no_row(views, check, width): # noqa: F811
  """On a small phone too, and with a marked job, whose Categorize… is in the same bar: what the load says is in the countdown's place,
  Abort where nothing was to tap"""
  page = views.page(viewport={"width": width, "height": 844})
  views.open("jobs")
  row = page.locator(".q-table tbody tr").filter(visible=True).nth(2)
  bar = page.locator(".slurp-controls").filter(visible=True)
  countdown, words, abort = bar.locator(".slurp-countdown"), bar.locator(".slurp-loads"), bar.get_by_role("button", name="Abort")
  y = lambda: round(row.bounding_box()["y"])
  for marked in (False, True):
    if marked:
      row.locator(".q-checkbox").tap()
      bar.get_by_role("button", name="Categorize").wait_for()
    top, left = y(), countdown.bounding_box()["x"]
    for state, said in (("loading", "loading jobs"), ("loading, waiting", "(waiting for the connection)"), ("files", "reading the files of the jobs")):
      views.open(f"list {state}")
      abort.wait_for()
      words.filter(has_text=said).wait_for()
      box, stop = words.bounding_box(), abort.bounding_box()
      check(f"{width} px{', a job is marked' if marked else ''}, {state}: no row moved, the words have room in the countdown's place, Abort beside them", y() == top and not countdown.is_visible()
            and box["x"] == left and box["width"] >= 70 and stop["x"] >= box["x"] + box["width"] and min(stop["width"], stop["height"]) >= 32, (y() - top, left, box, stop))
      cut = words.evaluate("e => e.scrollHeight > e.clientHeight")
      check("…without a marked job all of them", marked or not cut, words.inner_text())
    page.screenshot(path=os.path.join(views.folder, f"load-{width}{'-marked' if marked else ''}.png"))
    views.open("list")
    abort.wait_for(state="hidden")
    check("at rest: the countdown again; nothing to tap where Abort was", y() == top and countdown.is_visible() and page.evaluate(
      "([x, y]) => !document.elementFromPoint(x, y).closest('button')", [stop["x"] + stop["width"] / 2, stop["y"] + stop["height"] / 2]), y() - top)


@pytest.mark.parametrize("what", ["job", "diagnostics"])
def test_while_its_button_is_off(views, check, what): # noqa: F811
  """While a job (its diagnostics) loads its Reload (Again) is off: a pull waits for that load, and ends with it"""
  page = views.page()
  p = Pulls(views, page)
  top, call = 420, "load_details" if what == "job" else "runtime_diagnostics"
  asked(views)
  try:
    if what == "job":
      views.open("held")
      views.open("job 7002")
      page.locator(".slurp-job-bar").filter(visible=True).wait_for()
    else:
      views.open("job 7001")
      page.get_by_role("button", name="Query runtime diagnostics").filter(visible=True).tap()
      views.open("held")
      page.locator(".q-dialog").get_by_role("button", name="Query", exact=True).tap()
      page.get_by_text("measuring").filter(visible=True).wait_for()
      page.wait_for_timeout(500)
      top = page.locator(".q-dialog__inner > *").last.bounding_box()["y"] + 30
    page.evaluate(PULL, {"y": top})
    page.wait_for_timeout(1000)
    calls = asked(views)
    check(f"{what}: the arrow turns while it loads, and it is not asked for twice", page.evaluate("window.seen.at(-1)") == "asked" and calls.count(call) == 1, (page.evaluate("window.seen"), calls))
    views.open("held no")
    page.wait_for_function(DONE, timeout=5000)
    check("…until it is there; the next pull loads it again", p.pull(y=top) == LOADED and asked(views).count(call) == 1)
  finally:
    views.open("held no")


def test_a_log_is_pulled_from_its_top(views, check): # noqa: F811
  page = views.page()
  views.open(f"file {LOG}")
  p = Pulls(views, page)
  top = lambda: page.locator(".slurp-pager:visible").evaluate("e => e.scrollTop")
  page.get_by_role("button", name="Bottom").filter(visible=True).tap()
  page.wait_for_timeout(500)
  check("at its end a finger scrolls it back", not p.pull(y=600) and not p.told(), top())
  page.get_by_role("button", name="Top", exact=True).filter(visible=True).tap()
  page.wait_for_timeout(500)
  views.write(LOG, "the line written meanwhile\n")
  seen = p.pull(y=600)
  check("at its top it is read again, and stays there", seen == LOADED and page.get_by_text(re.compile("^step +1 ")).filter(visible=True).count() == 1
        and not page.get_by_text("the line written meanwhile").filter(visible=True).count(), seen)
  page.get_by_role("button", name="Bottom").filter(visible=True).tap()
  page.get_by_text("the line written meanwhile").filter(visible=True).wait_for()
  check("what was written meanwhile is at its end", True)
  seen = p.pull(over=page.get_by_role("button", name="Next").filter(visible=True).first)
  check("at the buttons over it: from anywhere in it", seen == LOADED, seen)


def test_a_script_that_is_edited(views, check): # noqa: F811
  page = views.page()
  views.open(f"file {SCRIPT}")
  page.get_by_text("R01 · line 4", exact=False).filter(visible=True).first.wait_for()
  p = Pulls(views, page)
  bar = page.locator(".slurp-script-bar:visible")
  page.get_by_test_id("script-more").filter(visible=True).tap()
  page.locator(".q-menu").get_by_text("Edit outside").wait_for()
  check("no Reload behind its ⋮ either", not p.in_sight(), p.in_sight())
  page.keyboard.press("Escape")
  page.locator(".q-menu").wait_for(state="detached")
  bar.get_by_role("button", name="Edit").tap()
  page.get_by_text("editing", exact=False).filter(visible=True).first.wait_for()
  check("in the text one edits: no pull", not p.pull(over=page.locator(".cm-line:visible").nth(3)))
  page.evaluate("window.socket.disconnect()")
  page.wait_for_function("document.body.classList.contains('slurp-down')")
  check("…nor with the connection down", not p.pull(over=page.locator(".cm-line:visible").nth(3)))
  page.evaluate("window.slurpCome()")
  page.wait_for_function("!document.body.classList.contains('slurp-down')")
  page.locator(".cm-line:visible").nth(6).tap()
  page.keyboard.type("x")
  page.get_by_text("editing · modified", exact=False).filter(visible=True).first.wait_for()
  page.evaluate(PULL, {"y": bar.bounding_box()["y"] + 15})
  question = page.locator(".q-dialog__inner > *")
  question.wait_for()
  check("at the buttons over it: Reload's own question, as edits are not saved", "nsaved" in question.inner_text(), question.inner_text())
  page.wait_for_function(DONE)
  check("…a question takes no pull, nor does the view under it", not p.pull(over=question) and question.is_visible())
  page.keyboard.press("Escape")
  question.wait_for(state="detached")


# an iPhone asks nothing when a page goes with edits
ASKS_NOTHING = """(() => { const add = window.addEventListener;
  window.addEventListener = function (kind, ...rest) { if (kind !== "beforeunload") return add.call(this, kind, ...rest); }; })();"""

def test_edits_on_a_page_that_has_ended(views, check): # noqa: F811
  """It shows them, to copy: a finger over them is no tap on its Reload, with which they go"""
  page = views.page(script=ASKS_NOTHING + DURING_A_TAP)
  p = Pulls(views, page)
  views.open(f"file {SCRIPT}")
  page.get_by_text("R01 · line 4", exact=False).filter(visible=True).first.wait_for()
  page.locator(".slurp-script-bar:visible").get_by_role("button", name="Edit").tap()
  page.get_by_text("editing", exact=False).filter(visible=True).first.wait_for()
  page.locator(".cm-line:visible").nth(6).tap()
  page.keyboard.type("x")
  page.get_by_text("editing · modified", exact=False).filter(visible=True).first.wait_for()
  page.evaluate("window.mark = 1; window.slurpStay()") # (slurp has the page no more)
  notice = page.locator("#slurp-gone")
  words = notice.get_by_text("with edits that are not saved")
  check("no arrow, the edits are there, so is its Reload", not p.pull(over=words) and page.evaluate("window.mark") == 1 and words.is_visible()
        and notice.get_by_role("button", name="Reload").is_visible(), page.evaluate("window.seen"))
  notice.get_by_role("button", name="Copy").tap()
  notice.get_by_role("button", name="Copied").wait_for()
  page.evaluate(PULL, {"y": 60})
  page.wait_for_function("window.mark === undefined && window.did_handshake")
  check("copied: a pull is a tap on Reload", True)


@pytest.mark.parametrize("name", ["placement", "health", "diagnostics"])
def test_a_dialog_over_a_view(views, check, name): # noqa: F811
  page = views.page()
  p = Pulls(views, page)
  if name == "placement":
    views.open("job 7001")
    page.get_by_role("button", name="Placement").filter(visible=True).tap()
  elif name == "diagnostics":
    views.open("job 7001")
    page.get_by_role("button", name="Query runtime diagnostics").filter(visible=True).tap()
    page.locator(".q-dialog").get_by_role("button", name="Query", exact=True).tap() # (on all nodes)
    page.get_by_text("measured at").filter(visible=True).wait_for()
  else:
    views.open("daint")
    views.tab("Overview")
    page.get_by_test_id("overview-info").filter(visible=True).tap()
    views.open("overview 11") # (its first answer is there)
  card = page.locator(".q-dialog__inner > *")
  card.wait_for()
  page.wait_for_timeout(600)
  check("no button for it in sight", not p.in_sight(), p.in_sight())
  top = card.bounding_box()["y"]
  asked(views)
  if name == "placement":
    check("the dialog is loaded again, not the view under it", p.pull(y=top + 30) == LOADED and "load_details" not in asked(views))
  elif name == "diagnostics":
    seen, calls = p.pull(y=top + 30), asked(views)
    check("it is measured again, the view under it is not loaded again", seen == LOADED and calls.count("runtime_diagnostics") == 1 and "load_details" not in calls, (seen, calls))
  else:
    page.evaluate(PULL, {"y": top + 30})
    calls = asked_for(page, views, "health")
    check("Health is asked again", page.evaluate("window.seen.at(-1)") == "asked" and "health" in calls, (page.evaluate("window.seen"), calls))
  page.locator(".q-dialog").get_by_role("button", name=re.compile("Close|✕")).tap()
  card.wait_for(state="detached")
  page.wait_for_function(DONE)
  check("closed: the arrow goes with it", True)


def test_diagnostics_that_failed(views, check): # noqa: F811
  """Their window has one line: a finger has its way in it all the same, or begins beside it"""
  page = views.page()
  p = Pulls(views, page)
  views.open("job 7001")
  views.open("fails")
  try:
    page.get_by_role("button", name="Query runtime diagnostics").filter(visible=True).tap()
    page.locator(".q-dialog").get_by_role("button", name="Query", exact=True).tap()
    line = page.locator(".q-dialog").get_by_text("not measured", exact=True)
    line.wait_for()
    page.wait_for_timeout(600)
    top = page.locator(".q-dialog__inner > *").bounding_box()["y"]
    asked(views)
    seen = p.pull(y=top + 20, by=(0, 844 - top - 22))
    check("from its title to the screen's end: measured again, in vain", seen == LOADED and asked(views).count("runtime_diagnostics") == 1 and line.is_visible(), (seen, top))
  finally:
    views.open("fails no")
  seen = p.pull(y=top - 150)
  check("from beside it: too; now there are some", seen == LOADED and page.get_by_text("measured at").filter(visible=True).count() == 1 and not line.count(), seen)


def test_the_room_of_the_buttons(views, check): # noqa: F811
  """The bar of a file whose Reload is gone: the ? is beside the path, not in a line of its own; with Contents there are two"""
  page = views.page()
  views.write("plain.md", "no heading in it\n")
  for name, lines in (("file plain.md", 1), ("file data.h5", 1), ("file notes.md", 2)):
    views.open(name)
    bar = page.locator(".slurp-bar").filter(visible=True)
    page.get_by_text("Contents", exact=True).filter(visible=True).wait_for() if lines == 2 else page.wait_for_timeout(500)
    box, path, help_ = (of.bounding_box() for of in (bar, bar.locator("> .slurp-line"), bar.locator('> [data-testid^="help-"]')))
    beside = abs(path["y"] + path["height"] / 2 - help_["y"] - help_["height"] / 2) < 5
    check(f"{name}: {lines} line(s), the ? at the right", beside == (lines == 1) and (box["height"] < 45) == (lines == 1) and help_["x"] + help_["width"] > 370 and path["width"] > 280,
          (box, path, help_))


@pytest.mark.parametrize("where", ["a computer's narrow window", "a tablet"])
def test_where_the_buttons_stay(views, check, where): # noqa: F811
  page = views.page(False, viewport={"width": 390, "height": 844}) if where != "a tablet" else views.page(viewport={"width": 820, "height": 1180})
  views.open("jobs")
  p = Pulls(views, page)
  check(f"{where}: Reload is there", p.in_sight() == ["Reload"] or p.in_sight() == ["refreshReload"], p.in_sight())
  page.evaluate(PULL, {})
  page.wait_for_timeout(200)
  check("…and a pull does nothing", not p.told() and not page.evaluate("window.seen.length"))
  countdown = page.locator(".slurp-controls .slurp-countdown").filter(visible=True)
  countdown.click()
  page.get_by_text("automatic refreshing off (reload this view by hand)").wait_for()
  countdown.click()
  if where != "a tablet":
    views.open(f"file {SCRIPT}")
    page.get_by_test_id("script-more").filter(visible=True).click()
    entry = page.locator(".q-menu").get_by_test_id("script-reload")
    entry.wait_for()
    check("…a script's is behind its ⋮", entry.is_visible())
    page.keyboard.press("Escape")
    entry.wait_for(state="hidden")
    views.open("jobs")
    page.set_viewport_size({"width": 360, "height": 844})
    row, abort = page.locator(".q-table tbody tr").filter(visible=True).nth(2), page.get_by_role("button", name="Abort").filter(visible=True)
    row.locator(".q-checkbox").click()
    page.get_by_role("button", name="Categorize").filter(visible=True).wait_for()
    top = row.bounding_box()["y"]
    views.open("list loading")
    abort.wait_for()
    page.get_by_text("loading jobs").filter(visible=True).wait_for()
    check("…a load moves no row there either, with a marked job", row.bounding_box()["y"] == top, row.bounding_box()["y"] - top)
    views.open("list")
    abort.wait_for(state="hidden")
  views.open("list no Slurm")
  check("…no Slurm: how to look again there", page.get_by_text("looks again").filter(visible=True).count() == 1 and not page.get_by_text("Pull down").filter(visible=True).count())
  views.open("list")
