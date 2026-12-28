"""The web UI's dialogs in a real browser (Playwright: Chromium, and the others with --browser), at a phone's sizes and
wide, over the fake core of the unit tests (dialogs_page.py: no lab): what only a browser knows, i.e. that a sheet fits the
screen, that its buttons are in reach, what scrolls, what has the focus. Against the lab: the other test_web_*.py, with and
without SLURP_PHONE=1."""
import os
import subprocess
import sys

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from browserkit import low_screen, phone_options, push  # noqa: E402
from linkkit import free_port  # noqa: E402
from pullkit import LOADED, Pulls  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SHEETS = ("about", "close tab", "connection", "copy", "destination", "directory", "drive", "file", "help", "helper", "interactive job", "links", "new script", "notes",
          "one link", "options", "phones", "quota", "site", "sources", "ssh", "update", "wizard")
SIZES = {"upright": (390, 844), "bars": (390, 664), "small": (320, 568), "sideways": (844, 390)} # (bars: what an iPhone's Safari leaves of it)

# the dialog on top: where its card is, which of its buttons a tap does not reach, what is wider than it, what has the focus
SHEET = """() => {
  const card = [...document.querySelectorAll(".q-dialog__inner > .q-card")].pop(), box = card.getBoundingClientRect();
  const row = card.querySelector(":scope > .slurp-dialog-buttons");
  const seen = [...row.querySelectorAll("button")].filter(b => b.offsetParent !== null && getComputedStyle(b).clipPath === "none").map(b => [b, b.getBoundingClientRect()]);
  const lost = seen.filter(([b, r]) => r.left < 0 || r.right > innerWidth || r.top < 0 || r.bottom > innerHeight + 1
    || !(b.matches(":disabled") || b.contains(document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2)))).map(([b]) => b.innerText);
  const middle = card.querySelector(":scope > .slurp-dialog-body"), inside = document.createRange();
  inside.selectNodeContents(middle || card);
  return {left: box.left, right: box.right, top: box.top, bottom: box.bottom, width: innerWidth, height: innerHeight, page: document.documentElement.scrollWidth,
    buttons: seen.length, lost, low: seen.filter(([, r]) => r.height < 36).length, wider: card.scrollWidth - card.clientWidth,
    middle: middle && middle.offsetHeight, needs: middle && Math.max(middle.scrollHeight, inside.getBoundingClientRect().height), // (a table scrolls inside)
    empty: middle && !middle.matches(".slurp-dialog-fill") ? Math.round(middle.getBoundingClientRect().bottom - inside.getBoundingClientRect().bottom) : 0,
    focus: document.activeElement.matches("input, textarea, [contenteditable=true]")};
}"""

# it stands still: its card at one place, of one size, for 150 ms
STILL = """() => new Promise((done) => {
  const place = () => JSON.stringify([...document.querySelectorAll(".q-dialog__inner > .q-card")].pop()?.getBoundingClientRect());
  let last = place(), since = performance.now();
  const look = () => { const now = place(); if (now !== last) { last = now; since = performance.now(); } performance.now() - since > 150 ? done(true) : requestAnimationFrame(look); };
  look(); })"""

# an iPhone's keyboard: less of the page is seen (the visual viewport), the page stays as high as it was
KEYBOARD = """(px) => {
  const height = Object.getOwnPropertyDescriptor(VisualViewport.prototype, "height").get;
  Object.defineProperty(visualViewport, "height", {get: () => height.call(visualViewport) - px, configurable: true});
  visualViewport.dispatchEvent(new Event("resize")); }"""


@pytest.fixture(scope="module")
def served(tmp_path_factory):
  """The web UI in a process of its own -> (its address, the process)"""
  folder = str(tmp_path_factory.mktemp("dialogs"))
  env = dict(os.environ, PYTHONPATH=os.pathsep.join([os.path.join(HERE, "..", "..", "src"), os.environ.get("PYTHONPATH", "")]), HOME=folder,
             **{name: os.path.join(folder, name.lower()) for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME")})
  env["SLURP_REFRESH_SECONDS"] = "590" # (as wide as a user's, and none of them comes within a test)
  env.pop("PYTEST_CURRENT_TEST", None) # (with it, NiceGUI takes its settings from its own test setup)
  port = free_port()
  with open(os.path.join(folder, "log"), "w") as log:
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, "dialogs_page.py"), str(port), folder], env=env, text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
    try:
      if proc.stdout.readline().strip() != "ok":
        proc.wait(10)
        raise RuntimeError(open(os.path.join(folder, "log")).read()[-3000:])
      yield f"http://127.0.0.1:{port}/", proc
    finally:
      proc.stdin.close()
      proc.wait(10)


class Dialogs:
  """The served web UI and a browser: a page (page()) and the dialogs it opens (open())"""

  def __init__(self, url, proc, pw, browser, name):
    self.url, self.proc, self.pw, self.browser, self.name = url, proc, pw, browser, name
    self.errors = []

  def page(self, phone=True, size=None):
    options = phone_options(self.pw, self.name) if phone else {}
    width, height = size or ((390, 844) if phone else (1280, 720))
    context = self.browser.new_context(**options | {"viewport": {"width": width, "height": height}})
    context.set_default_timeout(10000)
    context.add_init_script("Object.defineProperty(navigator, 'clipboard', {value: undefined})") # (as over http: "copy" is a dialog then)
    page = context.new_page()
    page.on("pageerror", lambda e: None if str(e).startswith("ResizeObserver loop") else self.errors.append(str(e)))
    page.goto(self.url)
    page.locator(".slurp-subnav:visible").wait_for()
    page.wait_for_function("window.did_handshake === undefined || window.did_handshake") # (its socket is up: open() finds the page)
    self.shown = page
    return page

  def open(self, name):
    """Open a dialog in the page made last (dialogs_page.py's names) -> its card, once it stands still"""
    self.proc.stdin.write(name + "\n")
    self.proc.stdin.flush()
    answer = self.proc.stdout.readline().strip()
    assert answer == "ok", f"{name}: {answer}"
    card = self.shown.locator(".q-dialog__inner > .q-card:has(> .slurp-dialog-buttons)")
    try:
      card.wait_for()
    except Exception as e:
      raise AssertionError(f"{name}: no dialog with a row of buttons") from e
    self.shown.wait_for_timeout(200)
    self.shown.wait_for_function(STILL) # (it slid in, what it asked is there)
    return card

  def close(self):
    self.shown.keyboard.press("Escape")
    self.shown.locator(".q-dialog__inner").wait_for(state="detached")


@pytest.fixture
def dialogs(served, browser_name, check):
  from playwright.sync_api import sync_playwright
  with sync_playwright() as pw:
    browser = getattr(pw, browser_name).launch()
    try:
      dialogs = Dialogs(*served, pw, browser, browser_name)
      yield dialogs
      check("no error in the page", not dialogs.errors, dialogs.errors)
    finally:
      browser.close()


# the paths in the fields of the dialog on top whose end is not in sight (it comes there a moment after the path)
CUT = """async () => {
  const cut = () => [...[...document.querySelectorAll(".q-dialog__inner > .q-card")].pop().querySelectorAll(".slurp-path input")]
    .filter((e) => e.scrollWidth - e.clientWidth - e.scrollLeft > 1).map((e) => e.value);
  if (cut().length) await new Promise((done) => setTimeout(done, 400));
  return cut();
}"""

@pytest.mark.parametrize("size", SIZES)
def test_a_dialog_is_a_sheet(dialogs, check, size):
  """Every one of them on a phone: over the bottom edge, as wide as the screen, never higher than it; all its buttons in
  reach whatever is in it; nothing pushes it wider; a path in a field shows its end, which says which one it is"""
  page = dialogs.page(size=SIZES[size])
  for name in SHEETS:
    dialogs.open(name)
    s = page.evaluate(SHEET)
    check(f"{name}: at the bottom edge, as wide as the screen, on the screen", abs(s["bottom"] - s["height"]) < 1 and s["left"] == 0 and s["right"] == s["width"]
          and s["top"] >= 0, s)
    check(f"{name}: a tap reaches each of its buttons", s["buttons"] and not s["lost"] and not s["low"], s)
    check(f"{name}: nothing in it is wider than it, nor the page wider than the screen", s["wider"] <= 0 and s["page"] == s["width"], s)
    check(f"{name}: what scrolls in it has room", s["middle"] is None or s["middle"] >= min(120, s["needs"]), s)
    check(f"{name}: …and no empty room under it", size != "upright" or s["empty"] <= 16, s)
    check(f"{name}: no field took the focus (the keyboard would cover it)", not s["focus"], s)
    cut = page.evaluate(CUT)
    check(f"{name}: the end of a path is in sight", not cut, cut)
    dialogs.close()


# a phone: its screen (with a browser's bars there is less of it), what its keyboard leaves of that, the dialogs whose fields are typed in there
TYPING = {"upright": ((390, 844), 508, ("notes", "ssh", "sources", "new script")), "bars": ((393, 659), 400, ("sources", "file", "site")),
          "sideways": ((844, 390), 190, ("directory", "drive", "file", "interactive job", "new script", "notes", "options", "phones", "site", "sources", "destination", "ssh", "wizard"))}
# the fields of the dialog on top that one types in (data-k: its number) -> what each is called
FIELDS = """() => [...[...document.querySelectorAll(".q-dialog__inner > .q-card")].pop()
    .querySelectorAll("textarea, input:not([type=checkbox], [type=radio], [type=file], [role=combobox]), .cm-content[contenteditable=true]")]
  .filter((e) => e.offsetParent !== null && !e.readOnly).map((e, k) => { e.dataset.k = k; return (e.getAttribute("aria-label") || e.placeholder || e.className).slice(0, 40); })"""
# where one types in a field (an editor: the line with the caret; a high field: its first line): it is seen there, nothing lies over it. held: a
# part of its sheet that keeps a finger from moving the sheet, which is higher than what is seen of it
SEEN = """(e) => {
  const line = e.matches(".cm-content") && getSelection().focusNode?.parentElement.closest(".cm-line"), r = (line || e).getBoundingClientRect();
  const at = document.elementFromPoint(r.left + Math.min(r.width, 80) / 2, r.top + Math.min(r.height, 40) / 2), card = e.closest(".q-card");
  const keeps = (s) => s.overflowY !== "visible" && s.overflowY !== "clip" && s.overscrollBehaviorY !== "auto";
  return {seen: e.contains(at), focus: e === document.activeElement, field: [r.top, r.bottom].map(Math.round), over: at && at.className.toString().slice(0, 60),
    held: card.scrollHeight > card.clientHeight + 1 && [...card.querySelectorAll("*")].filter((e) => keeps(getComputedStyle(e))).map((e) => e.className)[0], sheet: SHEET()};
}""".replace("SHEET", "(" + SHEET + ")")

@pytest.mark.parametrize("held", TYPING)
def test_a_sheet_over_the_keyboard(dialogs, check, held):
  """While one types, the sheet ends where the phone's keyboard begins: its buttons are in reach, and each of its fields is in sight as one
  types in it, not under them. (No browser of a test has a keyboard: Android's makes the page lower, as the viewport asks for; an iPhone's covers
  it, and Quasar says so)"""
  (width, height), low, names = TYPING[held]
  page = dialogs.page(size=(width, height))
  def keyboard(up):
    if dialogs.name == "webkit":
      page.evaluate(KEYBOARD, height - low if up else 0)
    else:
      page.set_viewport_size({"width": width, "height": low if up else height})
    if up:
      page.wait_for_function(STILL)
  for name in names:
    dialogs.open(name)
    fields = page.evaluate(FIELDS)
    check(f"{name}: (it has a field)", fields)
    for k, field in enumerate(fields):
      e = page.locator(f'.q-dialog [data-k="{k}"]')
      e.tap()
      keyboard(True)
      s = e.evaluate(SEEN)
      check(f"{name}, {field}: in sight while one types", s["seen"] and s["focus"], s)
      sheet = s["sheet"]
      check(f"{name}, {field}: …all of the sheet is over the keyboard, a tap reaches each of its buttons, a finger moves it from anywhere", sheet["top"] >= 0
            and abs(sheet["bottom"] - low) < 1 and not sheet["lost"] and not s["held"], s)
      keyboard(False)
    page.evaluate("document.activeElement.blur()")
    page.locator(".q-tooltip").first.wait_for(state="detached") # (a field's, which a finger does not see: it would take the Escape)
    dialogs.close()


@pytest.mark.parametrize("size", [(844, 390), (320, 480)], ids=["sideways", "low"])
def test_a_new_folder_comes_up_in_sight(dialogs, check, size):
  """New folder… of the picker of a destination, on a phone whose screen the sheet fills: its field, Create and Cancel (they came up behind the
  sheet's buttons: the tap seemed to do nothing)"""
  page = dialogs.page(size=size)
  card = dialogs.open("destination")
  card.get_by_role("button", name="New folder…").tap()
  field = card.get_by_placeholder("the name of the new folder")
  field.wait_for()
  page.wait_for_timeout(300)
  s = field.evaluate(SEEN)
  reached = {name: card.get_by_role("button", name=name, exact=True).first.evaluate("e => { const r = e.getBoundingClientRect(); return e.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }")
             for name in ("Create", "Cancel")}
  check("its field is in sight, it has the focus; a tap reaches its buttons", s["seen"] and s["focus"] and all(reached.values()), (s, reached))


def test_a_sheet_over_a_page_wider_than_the_screen(dialogs, check):
  """A view that does not fit (none should be): one scrolls it sideways, and what stays in place is on the screen (Chromium laid
  it out as wide as that view: the header's buttons were beside the screen, a sheet's below it)"""
  page = dialogs.page()
  page.evaluate("""() => { const wide = document.createElement("div"); wide.style.cssText = "width: 600px; height: 10px"; document.body.append(wide); }""")
  page.wait_for_timeout(200)
  header = page.locator("header").bounding_box()
  check("the header is as wide as the screen", header["width"] == 390, header)
  dialogs.open("close tab")
  s = page.evaluate(SHEET)
  check("the sheet is on the screen, its buttons in reach", (s["left"], s["right"], s["bottom"]) == (0, 390, 844) and not s["lost"], s)


def test_a_dialog_when_wide(dialogs, check):
  """A wide page: a card in the middle, as high as what is in it; its first field has the focus"""
  page = dialogs.page(phone=False)
  for name, focus in (("ssh", True), ("notes", True), ("close tab", False)):
    dialogs.open(name)
    s = page.evaluate(SHEET)
    check(f"{name}: in the middle", abs(s["left"] + s["right"] - s["width"]) <= 2 and abs(s["top"] + s["bottom"] - s["height"]) <= 2 and s["left"] > 100, s)
    check(f"{name}: a field has the focus" if focus else f"{name}: no field to have it", s["focus"] is focus, s)
    dialogs.close()


@pytest.mark.parametrize("height", (420, 560))
def test_the_wizards_buttons_in_a_low_window(dialogs, check, height):
  """(its middle did not shrink: what one added there pushed Next and Save below the card, one had to scroll for them)"""
  page = dialogs.page(phone=False, size=(1000, height))
  card = dialogs.open("wizard")
  source = card.get_by_placeholder("a path or a pattern")
  for k in range(8):
    source.fill(f"~/results_of_the_long_run/file{k:03}.dat")
    source.press("Enter")
    card.get_by_text(f"file{k:03}.dat").wait_for()
  s = page.evaluate(SHEET)
  check("the transfer wizard with many sources: every button is in the card, in reach", s["buttons"] == 2 and not s["lost"], s)
  check("…its middle scrolls", card.locator("> .slurp-dialog-body").evaluate("e => e.scrollHeight > e.clientHeight"))


@pytest.mark.parametrize("phone", [True, False], ids=["phone", "wide"])
def test_the_quotas_scroll_in_their_frame(dialogs, check, phone):
  """(the whole window scrolled sideways, its notes too)"""
  page = dialogs.page(phone, None if phone else (800, 600))
  dialogs.open("quota")
  page.get_by_test_id("quota-table").wait_for()
  widths = lambda what: page.evaluate("s => { const e = document.querySelector(s); return [e.clientWidth, e.scrollWidth]; }", what)
  shown, needed = widths(".q-dialog .q-scrollarea__container")
  check("the window's text is as wide as the window", needed <= shown, (shown, needed))
  shown, needed = widths('[data-testid="quota-table"]')
  check("the table scrolls in its own frame", needed > shown, (shown, needed))


def test_picking_among_many_files(dialogs, check):
  """The pickers on a phone: the list has the room, scrolls to its last file; a tap beside a mark is the mark's"""
  page = dialogs.page()
  card = dialogs.open("sources")
  rows = card.locator("tbody tr:has(.q-checkbox)")
  rows.first.wait_for()
  listed = card.locator(".q-table__middle")
  check("the list has the room the rest leaves", listed.bounding_box()["height"] > 350, listed.bounding_box())
  cell = rows.filter(has_text="deep/").locator("td").first.bounding_box()
  check("the marks' column is wide enough for a finger", cell["width"] >= 44, cell)
  for x in (3, cell["width"] - 3): # (its left edge, its right one)
    page.touchscreen.tap(cell["x"] + x, cell["y"] + cell["height"] / 2)
    page.wait_for_timeout(300)
  marked = lambda: card.get_by_test_id("path-pick-status").inner_text()
  check("a tap at the left edge of a mark's column marks the folder, one at its right edge takes it back: neither opens it", "results_of_the_long_run · 0 marked" in marked(), marked())
  rows.filter(has_text="deep/").locator(".q-checkbox").tap()
  for _ in range(40):
    listed.evaluate("e => e.scrollTop = e.scrollHeight")
    page.wait_for_timeout(50)
  last = rows.filter(has_text="file499.dat")
  check("the list goes to its last file", last.is_visible())
  last.locator(".q-checkbox").tap()
  page.wait_for_timeout(300)
  check("two marked, a folder far above and the last file", "· 2 marked" in marked(), marked())
  s = page.evaluate(SHEET)
  check("…the buttons in reach", not s["lost"] and s["bottom"] == s["height"], s)
  card.get_by_role("button", name="Choose the marked").tap()
  page.locator(".q-dialog__inner").wait_for(state="detached")


def test_a_low_sheet_scrolls_from_its_list(dialogs, check):
  """A phone held sideways: a sheet with a list is higher than the screen, so all of it scrolls too: a finger on the list at its end moves
  the sheet (what is under the list stayed behind the buttons)"""
  phone, screen = low_screen(dialogs.name)
  page = dialogs.page(phone, tuple(screen.values()))
  for name in ("sources", "file", "site"):
    card = dialogs.open(name)
    listed = card.locator(".slurp-dialog-body .q-table__middle")
    listed.locator("tbody tr:not(.q-virtual-scroll__padding *)").first.wait_for()
    for _ in range(3): # (its rows come as it scrolls)
      listed.evaluate("e => { e.scrollTop = e.scrollHeight; }")
      page.wait_for_timeout(50)
    rest = lambda: card.evaluate("e => Math.round(e.scrollHeight - e.clientHeight - e.scrollTop)")
    was = rest()
    push(page, dialogs.name, listed, 150)
    check(f"{name}: a finger on its list at the end brings up what is under it", was > 0 and rest() <= 1, (was, rest()))
    listed.evaluate("e => { e.scrollTop = 0; }")
    push(page, dialogs.name, listed, -150)
    check(f"{name}: …and its title again", rest() == was, (was, rest()))
    dialogs.close()


def test_a_tooltip_goes_with_the_finger(dialogs, check):
  """A finger that presses sees what a button or a field is for; once it let go, the tooltip is gone (that of a field stayed
  as long as one typed, over what is under it). The mouse's stays as it was"""
  page = dialogs.page()
  dialogs.open("sources")
  up, path = page.get_by_role("button", name="Up"), page.locator(".slurp-path input")
  shown = lambda: [tip.inner_text() for tip in page.locator(".q-tooltip").all() if tip.is_visible()]
  path.tap()
  page.wait_for_timeout(400)
  check("a field tapped: it has the focus, no tooltip under it", path.evaluate("e => e === document.activeElement") and shown() == [], shown())
  box = up.bounding_box()
  touch = lambda kind, *at: page.evaluate("""([kind, x, y]) => { const e = document.elementFromPoint(x, y);
    for (const type of kind === "down" ? ["pointerenter", "pointerdown"] : ["pointerup", "pointerleave"])
      e.closest("button").dispatchEvent(new PointerEvent(type, {pointerType: "touch", isPrimary: true, bubbles: !/enter|leave/.test(type)})); }""",
                                             [kind, box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
  touch("down")
  page.wait_for_timeout(400)
  check("a button pressed: its tooltip, not the field's", shown() == ["the folder above"], shown())
  touch("up")
  page.wait_for_timeout(400)
  check("…let go: none", shown() == [], shown())
  up.hover()
  page.wait_for_timeout(400)
  check("the mouse on it: its tooltip", shown() == ["the folder above"], shown())


@pytest.mark.parametrize("name", ["quota", "file", "sources", "destination"])
def test_a_dialog_loads_again(dialogs, check, name):
  page = dialogs.page()
  p = Pulls(dialogs, page)
  card = dialogs.open(name)
  check(f"{name}: no button for it in sight", not p.in_sight(), p.in_sight())
  check("…pulled down: loaded again", p.pull(y=card.bounding_box()["y"] + 25) == LOADED)
  rows = card.locator(".q-table__middle")
  if rows.count():
    rows.evaluate("e => { e.scrollTop = 400; }")
    page.wait_for_timeout(300)
    check("…its list that is scrolled goes back to its top", not p.pull(over=rows) and not p.told())
  dialogs.close()


def test_other_dialogs_take_no_pull(dialogs, check):
  page = dialogs.page()
  p = Pulls(dialogs, page)
  for name in ("about", "options", "notes", "help", "links"):
    card = dialogs.open(name)
    check(f"{name}: nothing to load again, and not the view under it", not p.pull(y=card.bounding_box()["y"] + 25) and not p.told())
    dialogs.close()
