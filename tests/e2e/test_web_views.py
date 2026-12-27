"""The web UI's views in a real browser (Playwright: Chromium, and the others with --browser), at a phone's size and wide,
over the fake core of the unit tests (views_page.py: no lab): what only a browser knows, i.e. what is in sight, what
scrolls, what a tap reaches. Against the lab: the other test_web_*.py, with and without SLURP_PHONE=1."""
import os
import subprocess
import sys

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from browserkit import phone_options  # noqa: E402
from linkkit import free_port  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


class Views:
  """The served web UI and a browser: a page (page()), at a phone's size or wide, and the view it shows (open())"""

  def __init__(self, url, proc, pw, browser, name):
    self.url, self.proc, self.pw, self.browser, self.name = url, proc, pw, browser, name
    self.errors = []

  def page(self, phone=True, **options):
    base = phone_options(self.pw, self.name) if phone else {"viewport": {"width": 1280, "height": 720}}
    context = self.browser.new_context(**base | options)
    context.set_default_timeout(10000)
    page = context.new_page()
    page.on("pageerror", lambda e: None if str(e).startswith("ResizeObserver loop") else self.errors.append(str(e)))
    page.goto(self.url)
    page.locator(".slurp-subnav:visible").wait_for()
    page.wait_for_function("window.did_handshake === undefined || window.did_handshake") # (its socket is up: open() finds the page)
    self.shown = page
    return page

  def open(self, line):
    """Open a view in the page made last (views_page.py's names), once it is there"""
    self.proc.stdin.write(line + "\n")
    self.proc.stdin.flush()
    answer = self.proc.stdout.readline().strip()
    assert answer == "ok", f"{line}: {answer}"
    self.shown.wait_for_timeout(300) # (what it brings is drawn; what a test looks for it waits for)

  def tab(self, name):
    """A tap (a click) on a tab, a tab's subtab"""
    self.shown.get_by_role("tab").filter(has_text=name, visible=True).first.click()
    self.shown.wait_for_timeout(200)


@pytest.fixture(scope="module")
def served(tmp_path_factory):
  """The web UI in a process of its own -> (its address, the process)"""
  folder = str(tmp_path_factory.mktemp("views"))
  env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HERE, "..", "..", "src"), os.environ.get("PYTHONPATH", "")]),
             **{name: os.path.join(folder, name.lower()) for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")})
  env.pop("PYTEST_CURRENT_TEST", None) # (with it, NiceGUI takes its settings from its own test setup)
  port = free_port()
  with open(os.path.join(folder, "log"), "w") as log:
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, "views_page.py"), str(port), folder], env=env, text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
    try:
      if proc.stdout.readline().strip() != "ok":
        proc.wait(10)
        raise RuntimeError(open(os.path.join(folder, "log")).read()[-3000:])
      yield f"http://127.0.0.1:{port}/", proc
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
  def scroll(to):
    page.wait_for_function("y => document.documentElement.scrollHeight >= innerHeight + y", arg=to)
    page.evaluate("""y => new Promise((done) => { // (a browser tells of a scroll later, WebKit without a screen after 200 ms)
      if (Math.round(window.scrollY) === y) return done();
      window.addEventListener("scroll", () => setTimeout(done, 50), {once: true});
      window.scrollTo(0, y); })""", to)
  views.open("job 7001")
  scroll(450)
  views.open("job 7002")
  check("a job opened from another's middle: at its top", y() == 0, y())
  scroll(200)
  views.open("job 7001")
  check("back to the first: where it was", y() == 450, y())
  views.tab("daint")
  check("another tab: its list, at the top", y() == 0, y())
  views.tab("Local")
  check("…and back: the job, where it was", y() == 450, y())
  views.open("job 7002")
  check("…and the second", y() == 200, y())
  views.tab("jureca")
  check("a tab that is not connected: from its top", y() == 0, y())
  views.tab("Local")
  check("…and back", y() == 200, y())
  views.open("job 7001")
  page.get_by_text("submit_the_training.sh").filter(visible=True).last.click()
  page.locator(".cm-content:visible").wait_for()
  check("a file of the job: at its top", y() == 0, y())
  views.tab("job 7001")
  check("back to the job after one of its files: not at its top, where the file was tapped", y() > 100, y())
  # a view opened from a dialog: Quasar holds the page while the dialog shows
  scroll(450)
  page.get_by_role("button", name="Placement").filter(visible=True).click()
  before = y()
  page.get_by_test_id("numa-guide").click()
  page.wait_for_function("document.qScrollPrevented !== true")
  page.wait_for_timeout(300)
  check("a guide opened from a dialog in the middle of the job: its top", y() < 60, y())
  views.open("job 7001")
  check("…the job stayed where it was", y() == before, (y(), before))
