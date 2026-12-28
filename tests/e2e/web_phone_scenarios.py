"""The web UI on a phone, in a real browser (Playwright) through the session holder, against the lab: the walk. A phone's
page (browserkit's context(phone=True): its size, its touch screen; also in an ordinary run) goes through every view,
each step a finger's tap (Locator.tap(): a click would be the mouse's), and after each view fits() looks whether it is
one for a phone, as it is and turned sideways:

  width     the page is not wider than the screen
  deep      nothing empty lies under the page (it would scroll to nothing)
  header    the header is at most 96 px high (a row more while the login's status page shows), nothing of it off the screen
  tab       a tap in the middle of the chosen tab, and of the chosen subtab, closes nothing; both are in view in their rows
  targets   what a finger taps in the header, the subtabs, a dialog, a menu is at least 32 x 32 px (not links in a text
            and what is in a table's cell)
  fields    a field's letters are at least 16 px (iOS zooms into a smaller one)
  buttons   a dialog's buttons are on the screen and nothing lies over them, also while notifications show; a tap on the
            one that closes it does
  cut       nothing in a dialog or a menu is cut, or makes all of it scroll sideways (a part of it that scrolls may be wider)
  words     a button's words are inside it, and no plain word is broken over two lines (a part squeezed to a few letters)
  held      a finger on a part that scrolls goes on to what is around it once the part is at its end, if there is more of that
            (overscroll-behavior: the last lines of a log stay under the screen's edge otherwise)

What does not hold is a failed check that names it; a picture of each view (web_phone_<view>-<browser>.png) is in the
lab's out directory. Three scenarios, each with a page of its own: t_web_phone_jobs (then again at other sizes),
t_web_phone_documents, t_web_phone_transfers. A view that does not open is a failed check; the page is loaded again and
the walk goes on. Run in the logged-in app of a UI session (ui_scenarios.UISession), as the other web_*_scenarios.py."""
import asyncio
import contextlib
import os
import re
import shutil
import time

import ui_scenarios as uis
from ui_scenarios import arrays, check, reload, until, xfer_tree
from browserkit import FLOW, BrowserThread, HolderThread
from web_scenarios import open_page, to_job_list
from web_shells_scenarios import web_link
from web_stage4_lab import h5_file, old_files

BROWSER = "chromium"
SAYS = {"width": "the page is not wider than the screen", "deep": "nothing empty lies under it", "header": "its header is low and on the screen",
        "tab": "the chosen tab is in view, a tap on it closes nothing", "targets": "what a finger taps is 32 px or more",
        "fields": "its fields have 16 px letters", "buttons": "its buttons are on the screen, nothing over them", "cut": "nothing in it is cut",
        "words": "its words are whole, a button's inside it", "held": "a finger brings up all of it"}
SIZES = ((320, 568), (360, 640), (844, 390)) # (a small phone, a common one, one held sideways)
TURNED = {"width": 844, "height": 390} # (every view is also looked at so)
HEADER = 96
WAIT = 15000 # ms (for what a view shows; a view that does not open ends its steps after that)

# ---- in the page
# what a view looks like: {check: [what does not hold: {what: how it is called, box: [x, y, width, height]}]}. o: the
# screen (width, height; the page's own innerWidth grows with a page that is too wide), header: how high it may be,
# said: notifications show (only the buttons are looked at)
LOOK = r"""(o) => {
  const out = {width: [], deep: [], header: [], tab: [], targets: [], fields: [], buttons: [], cut: [], words: [], held: []};
  const styles = new Map();
  const style = (e) => { if (!styles.has(e)) styles.set(e, getComputedStyle(e)); return styles.get(e); };
  const rect = (e) => e.getBoundingClientRect();
  const shown = (e) => {
    const r = rect(e), pulled = e.closest(".slurp-pulled"); // (a Reload is there for a screen reader only: slurp/web/pull.py)
    return r.width > 0 && r.height > 0 && e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}) && !(pulled && style(pulled).clipPath !== "none");
  };
  const all = (root, which) => [...root.querySelectorAll(which)].filter(shown);
  const what = (e) => { // its words, its classes, its test id or the one it is in
    const at = e.closest("[data-testid]");
    const words = (e.getAttribute("aria-label") || e.innerText || e.placeholder || "").trim().replace(/\s+/g, " ").slice(0, 60);
    const marks = [...e.classList].filter((c) => /^(q|slurp|xterm|cm)-/.test(c) && !/--|focusable|hoverable|manual/.test(c)).slice(0, 3);
    return [e.tagName.toLowerCase() + marks.map((c) => "." + c).join(""), words && `"${words}"`, at && `[${at.dataset.testid}]`].filter(Boolean).join(" ");
  };
  const add = (check, e, r, how) => {
    const found = {what: (e ? what(e) + ": " : "") + how, box: [r.left, r.top, r.width, r.height].map(Math.round)};
    if (!out[check].some((f) => f.what === found.what)) out[check].push(found);
  };
  const scrolls = (e, axis) => /auto|scroll/.test(style(e)["overflow" + axis])
    || axis === "X" && e.classList.contains("q-tabs__content"); // (a finger swipes the tabs)
  const swiped = (e, root) => {
    for (let a = e.parentElement; a && a !== root; a = a.parentElement) if (scrolls(a, "X")) return true;
    return false;
  };
  const texts = (root, skip) => { // (its pieces of text shown, but an icon's name and what skip says)
    const found = [], nodes = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = nodes.nextNode(); n; n = nodes.nextNode())
      if (n.data.trim() && shown(n.parentElement) && !n.parentElement.closest("svg, .q-icon, script, style, " + skip)) found.push(n);
    return found;
  };
  const lines = (n, from = 0, to = n.data.length) => { // (the boxes of a text's lines)
    const range = document.createRange();
    range.setStart(n, from); range.setEnd(n, to);
    return [...range.getClientRects()].filter((r) => r.width > 1 && r.height > 1);
  };

  // the top layer: a menu, else the last dialog, else the page
  const layers = [...document.querySelectorAll(".q-menu, .q-dialog__inner > *")].filter(shown);
  const top = layers[layers.length - 1] || null;

  if (!o.said) {
    // ---- the page and its header
    const wide = document.documentElement.scrollWidth;
    if (wide > o.width + 1) {
      add("width", null, {left: 0, top: 0, width: wide, height: 0}, `the page is ${wide} px wide, the screen ${o.width}`);
      const far = all(document.body, "*").filter((e) => rect(e).right > o.width + 1 && !swiped(e, document.body));
      for (const e of far.filter((e) => !far.some((x) => x !== e && e.contains(x))).slice(0, 8)) add("width", e, rect(e), "beyond the right edge");
    }
    const deep = document.documentElement.scrollHeight, end = Math.max(o.height, Math.ceil(rect(document.querySelector(".q-layout")).bottom + scrollY));
    if (deep > end + 1) add("deep", null, {left: 0, top: end, width: o.width, height: deep - end}, `the page is ${deep} px high, what is in it ${end}`);
    const header = document.querySelector(".q-header");
    if (header && shown(header)) {
      const status = all(header, ".slurp-status")[0], most = o.header + (status ? Math.ceil(rect(status).height) + 4 : 0);
      if (rect(header).height > most) add("header", null, rect(header), `the header is ${Math.round(rect(header).height)} px high, not ${most} at most`);
      for (const e of all(header, "button, .q-tab, [data-testid]"))
        if ((rect(e).left < -1 || rect(e).right > o.width + 1) && !swiped(e, header)) add("header", e, rect(e), "off the screen");
    }

    // ---- the chosen tab and the chosen subtab, in rows that a finger swipes
    if (!top) for (const e of all(document.body, '.q-header [role="tab"][aria-selected="true"], .slurp-subnav [role="tab"][aria-selected="true"]')) {
      const row = e.closest(".q-tabs__content"), r = rect(e), b = row && rect(row);
      if (b && (r.left < b.left - 2 || r.right > b.right + 2))
        add("tab", e, r, `not wholly in view in its row (${Math.round(b.left)} to ${Math.round(b.right)} px)`);
    }

    // ---- what a finger taps, what it types in
    const TARGETS = "button, .q-btn, .q-tab, .q-checkbox, .q-radio, .q-toggle, .q-chip--clickable, .q-item--clickable";
    for (const area of top ? [top] : [header, ...document.querySelectorAll(".slurp-subnav")].filter(Boolean))
      for (const e of all(area, TARGETS)) {
        const r = rect(e);
        if (!e.closest("td, th") && (r.width < 31.5 || r.height < 31.5)) add("targets", e, r, `${Math.round(r.width)} x ${Math.round(r.height)} px`);
      }
    for (const e of all(top || document.body, 'input, textarea, .cm-content[contenteditable="true"]')) {
      const size = parseFloat(style(e).fontSize);
      if (!/^(checkbox|radio|file|range|button|submit)$/.test(e.type || "") && size < 16) add("fields", e, rect(e), `${size} px letters`);
    }

    // ---- words: a button's wider than the button; plain ones (no path, no number) that go on in the next line
    for (const e of all(top || document.body, ".q-btn")) {
      const r = rect(e), over = texts(e, "code").flatMap((n) => lines(n)).filter((l) => l.left < r.left - 2 || l.right > r.right + 2);
      if (over.length) add("words", e, r, `its words are ${Math.round(Math.max(...over.map((l) => l.width)))} px wide, the button ${Math.round(r.width)}`);
    }
    for (const n of texts(top || document.body, "code, pre, .cm-editor, .xterm")) {
      if (lines(n).length < 2) continue;
      for (const word of n.data.matchAll(/\S+/g)) {
        if (!/^\p{P}?\p{L}{2,14}\p{P}*$/u.test(word[0])) continue;
        const parts = lines(n, word.index, word.index + word[0].length);
        if (parts.length > 1 && parts[parts.length - 1].top > parts[0].top + parts[0].height / 2)
          add("words", n.parentElement, parts[0], `the word "${word[0]}" is broken over ${parts.length} lines`);
      }
    }

    // ---- what scrolls and, at its end, keeps a finger from moving what is around it (overscroll-behavior), though that goes on under it
    const goes = (e) => scrolls(e, "Y") && e.scrollHeight > e.clientHeight + 1;
    const around = (e) => {
      for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) if (goes(a)) return a;
      return !top && document.documentElement.scrollHeight > o.height + 1 && document.body;
    };
    for (const e of all(top || document.body, "*")) {
      const more = scrolls(e, "Y") && style(e).overscrollBehaviorY !== "auto" && around(e);
      if (more) add("held", e, rect(e), `a finger on it does not move ${more === document.body ? "the page" : what(more).slice(0, 80)}, which goes on under it`);
    }
  }
  if (!top) return out;

  // ---- a dialog's buttons: its last row of them (it stays in view while the rest scrolls), and the ones in its corner
  if (top.closest(".q-dialog")) {
    const rows = [...top.children].filter((e) => shown(e) && !e.matches(".q-btn") && e.querySelector(".q-btn"));
    const last = top.querySelector(":scope > .slurp-dialog-buttons") || rows[rows.length - 1];
    const corner = [...top.children].filter((e) => e.matches(".q-btn") && shown(e));
    const said = o.said ? all(document.body, ".q-notification").map(rect) : [];
    for (const e of [...(last ? all(last, ".q-btn") : []), ...corner]) {
      const r = rect(e), x = r.left + r.width / 2, y = r.top + r.height / 2;
      if (r.left < -1 || r.top < -1 || r.right > o.width + 1 || r.bottom > o.height + 1) { add("buttons", e, r, "not on the screen"); continue; }
      const at = document.elementFromPoint(x, y); // (a disabled one lets the tap through to what it is in)
      if (!at || !e.contains(at) && !(at.contains(e) && last && last.contains(at))) add("buttons", e, r, `under ${at ? what(at) : "nothing"}`);
      else if (!corner.includes(e) && said.some((s) => s.left < r.right && s.right > r.left && s.top < r.bottom && s.bottom > r.top))
        add("buttons", e, r, "under a notification"); // (one lets a tap through, but hides what is under it)
    }
  }
  if (o.said) return out;

  // ---- what is cut: each text and each control followed outwards, through what clips it, to the window's edge
  const cut = (e, r, control) => {
    let left = r.left, right = r.right, up = r.top, down = r.bottom;
    for (let a = control ? e.parentElement : e; a; a = a.parentElement) {
      const s = style(a), b = rect(a);
      const L = b.left + a.clientLeft, T = b.top + a.clientTop, R = L + a.clientWidth, B = T + a.clientHeight;
      const all = scrolls(a, "X") && a.scrollWidth <= a.clientWidth + 1; // (it has nothing to scroll: a space at the end of a line hangs over)
      if (s.overflowX !== "visible" && !all && (left < L - 2 || right > R + 2)) {
        if (a === top && scrolls(a, "X")) return add("cut", e, r, `makes the whole window scroll sideways (${a.scrollWidth} px in ${a.clientWidth})`);
        if (scrolls(a, "X") && a.matches(".slurp-dialog-body:not(.q-table__container), .q-scrollarea__container"))
          return add("cut", e, r, `makes all of the window's middle scroll sideways (${a.scrollWidth} px in ${a.clientWidth})`);
        if (!scrolls(a, "X") && (control || s.textOverflow !== "ellipsis")) return add("cut", e, r, `cut at the side by ${what(a).slice(0, 80)}`);
        left = Math.max(left, L); right = Math.min(right, R);
      }
      if (scrolls(a, "Y") || s.overflowY !== "visible" && (up < T - 4 || down > B + 4)) { // (of what scrolls the part in sight counts)
        if (!scrolls(a, "Y") && s.webkitLineClamp === "none") return add("cut", e, r, `cut above or below by ${what(a).slice(0, 80)}`);
        up = Math.max(up, T); down = Math.min(down, B);
      }
      if (right - left < 1 || down - up < 1) return; // (scrolled away: a finger gets there)
      if (a === top) break;
    }
    if (left < -2 || up < -2 || right > o.width + 2 || down > o.height + 2) add("cut", e, r, "beyond the screen's edge");
  };
  const whole = rect(top);
  if (whole.left < -2 || whole.top < -2 || whole.right > o.width + 2 || whole.bottom > o.height + 2)
    add("cut", top, whole, "is itself beyond the screen's edge");
  for (const e of all(top, "button, .q-btn, .q-tab, input, textarea, .q-checkbox, .q-radio, .q-toggle, .q-chip, img, svg, canvas, table"))
    if (!e.parentElement.closest("svg")) cut(e, rect(e), true);
  for (const n of texts(top, ".xterm-accessibility")) for (const r of lines(n)) cut(n.parentElement, r, false);
  return out;
}"""
# nothing moves any more: no dialog comes or goes, no transition runs (a spinner's turning never ends: not waited for)
STILL = """() => !document.querySelector(".q-dialog__inner--animating") && document.fonts.status === "loaded" && !document.getAnimations().some((a) =>
  a.playState === "running" && a.effect.getComputedTiming().endTime !== Infinity && a.effect.target
  && a.effect.target.closest(".q-dialog, .q-menu, .q-notification, .q-header, .slurp-subnav"))"""
# a finger's tap comes to the page as a click a moment later (counted before anything can stop it), and the browser may
# give it to a small ✕ beside: each ✕ of a chosen tab says so when it hears one
EARS = """() => {
  window.slurpTaps = {clicks: 0, closed: []};
  if (!window.slurpEars) {
    window.slurpEars = new WeakSet();
    window.addEventListener("click", (e) => { if (e.isTrusted) window.slurpTaps.clicks++; }, true);
  }
  for (const x of document.querySelectorAll('[role="tab"][aria-selected="true"] .q-btn')) {
    if (window.slurpEars.has(x)) continue;
    window.slurpEars.add(x);
    x.addEventListener("click", () => window.slurpTaps.closed.push(x.closest('[role="tab"]').innerText.replace(/\\s+/g, " ").trim()));
  }
}"""
SAY = "(all) => { window.slurpSaid = all.map((o) => Quasar.Notify.create(o)); }" # (as ui.notify's)
SAID = """() => [...document.querySelectorAll(".q-notification")].filter((e) => !/-(enter|leave)-/.test(e.className)
  && getComputedStyle(e).opacity === "1").length >= 2""" # (both there, no longer coming)
UNSAY = "() => { window.slurpSaid.forEach((end) => end()); }"
UNSAID = "(all) => ![...document.querySelectorAll('.q-notification')].some((e) => all.some((o) => e.innerText.includes(o.message)))" # (gone, no longer going)


# ---- what a view's steps are made of: each a function of the page -> a coroutine on the browser's loop
def at(where):
  """The element shown: a test id, or a function of the page"""
  return lambda page: (page.get_by_test_id(where) if isinstance(where, str) else where(page)).filter(visible=True).first

def words(text):
  return lambda page: page.get_by_text(text, exact=False)

def button(name):
  """A button by its words (an icon's name may come before them)"""
  return lambda page: page.locator(".q-btn").filter(has_text=re.compile(rf"(^|\s|[a-z_]){re.escape(name)}$"))

def line(text, cell="td:not(.q-table--col-auto-width)"):
  """The first cell of a table's row with that text (not its checkbox)"""
  return lambda page: page.locator("tbody tr").filter(has_text=text).filter(visible=True).first.locator(cell)

def subtab(name):
  return lambda page: page.locator('.slurp-subnav [role="tab"]').filter(has_text=name)

def tap(where):
  return lambda page: at(where)(page).tap()

def fill(where, text, enter=False):
  async def step(page):
    await at(where)(page).fill(text)
    if enter:
      await at(where)(page).press("Enter")
  return step

def sees(where, text=None, timeout=WAIT):
  """The element is shown, with that text (waited for)"""
  async def step(page):
    from playwright.async_api import expect
    await expect(at(where)(page)).to_be_visible(timeout=timeout)
    if text is not None:
      await expect(at(where)(page)).to_contain_text(text, timeout=timeout)
  return step

def menu(action):
  """☰, its entry"""
  async def step(page):
    await tap("menu")(page)
    await tap(f"menu-{action}")(page)
  return step

def tab_action(action):
  """⋮ beside the subtabs, its entry"""
  async def step(page):
    await tap("tab-actions")(page)
    await tap(f"tab-action-{action}")(page)
  return step

def choose(select, text):
  """A list to choose from (on a phone Quasar opens it as a dialog): its entry"""
  async def step(page):
    await at(select)(page).tap()
    await page.get_by_role("option").filter(has_text=text).filter(visible=True).first.tap()
  return step

def jobs(text):
  """The job list with what its filter leaves"""
  async def step(page):
    await tap(subtab("Jobs"))(page)
    await fill(lambda p: p.locator(".slurp-filter input"), text)(page)
  return step


def few(offenders, most=3):
  """What does not hold, a line each; of many that differ only in their words and numbers (a list of checkboxes) the
  first ones, and how many more"""
  alike = {}
  for o in offenders:
    alike.setdefault(re.sub(r'"[^"]*"|\[[^]]*\]|\d+', "", o["what"]), []).append(f"{o['what']}  {o['box']}")
  return [line for lines in alike.values() for line in lines[:most] + ([f"… and {len(lines) - most} more like these"] if len(lines) > most else [])]


class Walk:
  """A phone's page that goes from view to view"""
  def __init__(self, browser, page, url):
    self.browser, self.page, self.url = browser, page, url
    self.suffix = ""
    self.begun = time.monotonic()

  async def run(self, *steps):
    """The steps, one after the other, on the browser's loop"""
    async def go():
      for step in steps:
        await step(self.page)
    await self.browser.run(go)

  async def ready(self):
    """The page shows the lab's tab, connected, with its jobs"""
    chosen = lambda p: p.locator('header [role="tab"][aria-selected="true"]')
    await self.run(sees("connection", "● SSH"), sees(chosen, "lab"), sees(line("run")))

  async def again(self):
    """The page loaded anew (whatever was open in it is gone)"""
    await self.browser.run(lambda: self.page.goto(self.url))
    await self.ready()

  async def size(self, width, height):
    """Another phone, or one held sideways: the page loaded on it"""
    self.suffix = f"-{width}x{height}"
    await self.browser.run(lambda: self.page.set_viewport_size({"width": width, "height": height}))
    await self.again()

  async def view(self, name, *steps, stay=False):
    """A view opened by its steps, looked at, its dialog closed (stay: it is left open, for the next) -> whether it opened"""
    name += self.suffix
    try:
      await self.run(*steps)
      await self.fits(name)
      if not stay:
        await self.leave(name)
      return True
    except Exception as e: # (Playwright's errors, an expect's: what did not come, or could not be tapped)
      check(f"{name}: opens", False, " ".join(str(e).split())[:700])
      with contextlib.suppress(Exception):
        await self.shot(f"{name}-failed")
      await self.again()
      return False

  async def shot(self, name):
    path = os.path.join(uis.OUT, f"web_phone_{name}-{BROWSER}.png")
    await self.browser.run(lambda: self.page.screenshot(path=path, animations="disabled"))

  # ---- the checks
  async def fits(self, name):
    """What of the view shown is not for a phone: failed checks, with a picture"""
    page = self.page
    screen = page.viewport_size
    async def look(said=False, size=screen):
      await page.wait_for_function(STILL)
      return await page.evaluate(LOOK, {**size, "header": HEADER, "said": said})
    async def asked():
      """(whether a dialog or a menu shows, whether the browser is a touch screen's)"""
      return await page.evaluate("""() => [[...document.querySelectorAll(".q-dialog__inner > *, .q-menu")].some((e) => e.getBoundingClientRect().height),
        matchMedia("(hover: none)").matches]""")
    layer, touch = await self.browser.run(asked)
    lost = []
    if screen["width"] > 700 and not touch: # (held sideways: narrow.NARROW asks for a touch screen; a browser that is none is a desktop's)
      return
    found = await self.browser.run(look)
    await self.shot(name)
    if touch and screen != TURNED:
      await self.turned(name, look)
    if layer:
      from slurp.web import toast
      long = "a notification of two or three lines, as slurp says them when a job was cancelled or a file could not be read"
      said = [{**toast.options(kind, "lab", timeout=0, position=position, multi_line=True), "message": f"{first} {long}"} # (the same words twice are one)
              for first, kind, position in (("This is", None, None), ("Here is", "negative", "bottom-left"))]
      async def with_notifications():
        await page.evaluate(SAY, said)
        await page.wait_for_function(SAID)
        return await look(said=True)
      under = [o for o in (await self.browser.run(with_notifications))["buttons"] if o not in found["buttons"]]
      if under:
        await self.shot(f"{name}-said")
      async def without():
        await page.evaluate(UNSAY)
        await page.wait_for_function(UNSAID, arg=said)
      await self.browser.run(without)
      found["buttons"] += [{**o, "what": o["what"] + " (while notifications show)"} for o in under]
    else:
      lost = await self.browser.run(self.tapped_tabs)
      found["tab"] += lost
    self.say(name, found)
    if lost:
      await self.again()

  async def turned(self, name, look):
    """The view held sideways, as it is, and upright again"""
    page, screen = self.page, self.page.viewport_size
    async def sideways():
      await page.set_viewport_size(TURNED)
      return await look(size=TURNED)
    found = await self.browser.run(sideways)
    if any(found.values()):
      await self.shot(f"{name}-turned")
    self.say(f"{name}, turned", found)
    await self.browser.run(lambda: page.set_viewport_size(screen))

  async def tapped_tabs(self):
    """The chosen tab and the chosen subtab tapped in the middle -> those whose ✕ heard it, those that no tap reaches"""
    from playwright.async_api import Error
    page = self.page
    for row in ("header", ".slurp-subnav"):
      tab = page.locator(f'{row} [role="tab"][aria-selected="true"]').filter(visible=True).first
      if not await tab.count():
        continue
      called = " ".join((await tab.inner_text()).split())
      box = [round(v) for v in (await tab.bounding_box()).values()]
      await page.evaluate(EARS)
      try:
        await tab.tap(timeout=5000)
        await page.wait_for_function("() => window.slurpTaps.clicks > 0", timeout=5000)
      except Error as e:
        return [{"what": f'a tap in the middle of the chosen tab "{called}" does not reach it: ' + " ".join(str(e).split())[-300:], "box": box}]
      if await page.evaluate("() => window.slurpTaps.closed.length"): # (it is gone, or asked about in a dialog over the other row)
        return [{"what": f'a tap in the middle of the chosen tab "{called}" closes it', "box": box}]
    return []

  async def leave(self, name):
    """The dialogs and menus shown closed, the top one first: by its button that only closes, tapped; without one by Esc"""
    from playwright.async_api import Error, expect
    page = self.page
    async def close():
      layers = page.locator(".q-dialog__inner > *, .q-menu").filter(visible=True)
      while n := await layers.count():
        only_closes = layers.last.locator(".q-btn").filter(has_text=re.compile(r"^(Close|Cancel|Do not cancel|No|✕)$")).filter(visible=True)
        try:
          if await only_closes.count():
            await only_closes.last.tap(timeout=5000)
          else:
            await page.keyboard.press("Escape")
          await expect(layers).to_have_count(n - 1, timeout=5000)
        except (AssertionError, Error) as e:
          return [{"what": "a tap on the button that closes it does not: " + " ".join(str(e).split())[:300], "box": []}]
      return []
    stuck = await self.browser.run(close)
    if stuck:
      self.say(name, {"buttons": stuck})
      await self.again()

  def say(self, name, found):
    """What was found in a view, a check for each kind"""
    for kind, offenders in found.items():
      check(f"{name}: {SAYS[kind]}", not offenders, few(offenders))


@contextlib.asynccontextmanager
async def phone(app, pilot, label):
  """A phone with slurp's web UI open on the lab's tab, through a web link made in slurp's terminal -> its Walk; then
  all of it ended"""
  failed_before = len(uis.CURRENT.failed)
  await until(pilot, lambda: app.cluster.loader is None and app.cluster.loaded, 30)
  browser = await asyncio.to_thread(BrowserThread(BROWSER, uis.OUT).start)
  holder = HolderThread().start()
  holder.attach_app()
  try:
    await to_job_list(app, pilot)
    link = await web_link(app, pilot, holder)
    check("a web link made in slurp's terminal (through the lab's relay)", link is not None and link.web_token, link and link.relay_error)
    url = f"http://127.0.0.1:{holder.holder.web[1]}/?token={link.web_token}"
    page, status = await open_page(browser, await browser.context(phone=True), url)
    check("a phone opens the web UI", status == 200, status)
    walk = Walk(browser, page, url)
    await walk.ready()
    yield walk
    print(f"the walk {label}: {time.monotonic() - walk.begun:.0f} s")
  finally:
    await to_job_list(app, pilot)
    await browser.finish(keep=len(uis.CURRENT.failed) > failed_before, label=f"web_phone_{label}")
    browser.stop()
    for l in list(app.link_manager.links): # (the tests after this one count the links)
      app.link_manager.revoke(l)
      app.link_manager.links.remove(l)
    if app.webui.running or app.web_port is not None:
      await asyncio.to_thread(app.webui.stop)
      app.web_port = None
    holder.detach_app()
    holder.stop()


# ---- the walk
async def t_web_phone_jobs(app, pilot):
  """The job list, its folded controls, ☰ and ⋮, the links, a job, a step of it, its Cancel, array 9600, the overview,
  Health, Quota, New job script, Interactive job, Options, About; then the job list, a job and a dialog at SIZES"""
  arrays(True)
  await reload(app, pilot)
  try:
    async with phone(app, pilot, "jobs") as walk:
      await walk.view("job-list", jobs(""), sees(line("9600_[1-150]")))
      await walk.view("job-list-controls", tap("jobs-fold"), sees(words("finished since")))
      await walk.run(tap("jobs-fold"))
      await walk.view("menu", tap("menu"), sees("menu-about"))
      await walk.view("tab-actions", tap("tab-actions"), sees("tab-action-drive"))
      await walk.view("links", tap("links"), sees("links-title"), sees(line("web")))
      job = (jobs("9001"), tap(line("run01")), sees(words("slurm-9001.out")), sees(line("in9001.dat")))
      ok = await walk.view("job", *job)
      ok = ok and await walk.view("job-cancel", tap(button("Cancel job")), sees(words("scancel 9001")))
      if ok:
        await walk.view("job-step", tap(line("in9001.dat")), sees(words("SubmitLine")))
      ok = await walk.view("array", jobs("9600"), tap(line("9600-arr")), sees(words("100 completed")), sees(words("Cancel the whole array")))
      if ok:
        await walk.view("array-tasks", tap(lambda p: p.get_by_role("tab", name="Tasks")), sees(line("9600_1")))
        await walk.view("array-cancel", tap(button("Cancel pending tasks")), sees(words("scancel --state=PENDING 9600")))
      await walk.view("overview", tap("subtab-overview"), sees("overview-health", "● degraded", 30000), sees("overview-about", "Slurm 23.11.4"))
      await walk.view("health", menu("cluster_info"), sees("health-window", "maint1", 30000))
      await walk.view("quota", menu("quota"), sees("quota-window", "60%", 30000))
      new_job = (menu("new_script"), sees("newscript-note", "normal:"))
      await walk.view("new-job", *new_job)
      await walk.view("interactive-job", menu("interactive_job"), sees("interactive-command", "sbatch"))
      await walk.view("options", menu("options"), sees("options-rule-R07"))
      await walk.view("about", menu("about"), sees("about-dialog", "the web UI, in a browser"))
      for width, height in SIZES:
        await walk.size(width, height)
        await walk.view("job-list", jobs(""), sees(line("9600_[1-150]")))
        await walk.view("job", *job)
        await walk.view("new-job", *new_job)
  finally:
    arrays(False)
    await reload(app, pilot)


async def t_web_phone_documents(app, pilot):
  """Categories and Rules (with a rule's form), the guides (their list, one of them), the rule catalogue, old files in
  scratch, where a shell opens and a shell, Open a directory…, a directory, a file, a script, a Markdown and an HDF5
  file, the help of a view"""
  from slurp.cluster import categories as cat
  from slurp.ui.screens.categories import change_categories
  lab = app.cluster
  kept = open(uis.CATEGORIES_FILE).read() if os.path.exists(uis.CATEGORIES_FILE) else None
  async def change(*op):
    done = []
    change_categories(app, lab, list(op), lambda st, r: done.append(r))
    await until(pilot, lambda: done, 10)
  await change("assign", ["9010", "9011", "9012"], "production/lattice qcd/ensemble with a long name")
  await change("set_rule", {"id": "walk", "pattern": "run1[0-4]", "category": "production/lattice qcd", "scope": "uncategorized"})
  old_files()
  where = os.path.join(uis.LAB, "jobs", f"webphone{int(time.time())}", "results_of_the_long_run")
  os.makedirs(where)
  with open(os.path.join(where, "train_model_on_many_nodes_2026-11-14.log"), "w") as f:
    f.write("".join(f"step {k:>5}  loss {1 / (k + 1):.6f}  " + "a long line of a log " * (k % 7) + "\n" for k in range(400)))
  with open(os.path.join(where, "submit_the_training.sh"), "w") as f:
    f.write("#!/bin/bash\n#SBATCH --job-name=training\n#SBATCH --nodes=1\n#SBATCH --mem=8\n#SBATCH --time=01:00:00\n"
            "#SBATCH --output=/a/directory/that/is/not/there/slurm-%j.out\n"
            "srun ./train --input data.h5 --epochs 100 --learning-rate 0.0003 --checkpoint every-10\n")
  with open(os.path.join(where, "notes.md"), "w") as f:
    f.write("# Run notes\n\nall **fine**\n\n## A table\n\n| step | energy | what was changed before it |\n|---|---|---|\n| 1 | 0.5 | nothing |\n\n"
            "```\n" + "a wide line of code " * 6 + "\n```\n")
  h5_file(os.path.join(where, "data.h5"))
  try:
    async with phone(app, pilot, "documents") as walk:
      # (the categories' own buttons are in the view: its Rules… is the one of them)
      production = lambda p: p.get_by_test_id("categories-tree").get_by_text("production").first
      ok = await walk.view("categories", menu("categories"), sees(production), tap(production), sees("categories-info", "production"))
      if ok and await walk.view("rules", tap(button("Rules…")), sees("rules-table", "run1[0-4]"), stay=True):
        await walk.view("rule-form", tap(button("New…")), sees("rule-form"))
      if await walk.view("guides", menu("guides"), sees(words("NUMA placement"), timeout=30000)):
        await walk.view("guide", tap(words("NUMA placement")), sees(lambda p: p.locator(".nicegui-markdown").filter(has_text="How to use lab well")))
      await walk.view("rule-catalogue", menu("rule_catalogue"), sees(words("B01"), timeout=30000))
      if await walk.view("scratch", menu("scratch"), sees("scratch-status", "4 files", 30000), sees("scratch-files", "old1.dat")):
        await walk.view("help", tap("help-ScratchScreen"), sees("help-dialog-ScratchScreen", "Select all"))
      if await walk.view("shell-where", tab_action("shell"), sees(button("In slurp")), stay=True):
        await walk.view("shell", tap(button("In slurp")), sees("shell", "(cluster)", 30000))
      ok = await walk.view("directory-which", tab_action("directory"), sees(words("Open a directory on lab")), stay=True)
      directory = fill(lambda p: p.get_by_placeholder("or a path", exact=False), where, enter=True)
      if ok and await walk.view("directory", directory, sees(line("submit_the_training.sh"))):
        back = tap(subtab(where[:30])) # (its label: the start of its path)
        await walk.view("file", tap(line("train_model")), sees(subtab("train_model")), sees(words("loss 1.000000")))
        await walk.view("script", back, tap(line("submit_the_training.sh")), sees(words("--mem=8 means 8 MB"), timeout=30000))
        await walk.view("markdown", back, tap(line("notes.md")), sees(lambda p: p.get_by_role("heading", name="Run notes")))
        await walk.view("hdf5", back, tap(line("data.h5")), sees(lambda p: p.locator(".q-tree"), "results/", 30000))
  finally:
    shutil.rmtree(os.path.dirname(where), ignore_errors=True)
    if kept is None: # (the cluster's file as it was, and the app's categories read from it again)
      if os.path.exists(uis.CATEGORIES_FILE):
        os.unlink(uis.CATEGORIES_FILE)
      lab.categories = cat.Store("lab")
    else:
      with open(uis.CATEGORIES_FILE, "w") as f:
        f.write(kept)
    await reload(app, pilot)


async def t_web_phone_transfers(app, pilot):
  """Transfers with one in the list, a transfer, each step of the wizard and its path picker, Endpoints, New endpoint
  and its form, + with the SSH form, the connection window, a link's window, a new link's setup, the drive, the question of
  a tab's ✕"""
  from slurp import sshform as SF
  from slurp.transfer import endpoints as E, model as M
  src, dst = xfer_tree("webphone")
  lab, local = (next(c for c in app.clusters if bool(c.destination) == remote) for remote in (True, False))
  ref = lambda c, **more: {"endpoint": E.tab_id(c), "name": c.name, "tab": M.tab_ref(c), **more}
  t = M.Transfer(M.new_id(), "results to this machine", ref(lab, paths=[src]), ref(local, path=dst), route="relay", runs_on="slurp",
                 plan={"routes": {"relay": {"ok": True}}})
  app.transfers.add(t)
  before = {x.id for x in app.transfers.transfers}
  header_tab = lambda name: lambda p: p.locator('header [role="tab"]').filter(has_text=name)
  # (in the wizard's step shown: its list of endpoints, a field)
  endpoint = lambda p: p.locator(".q-dialog").get_by_role("combobox")
  field = lambda text: lambda p: p.locator(".q-dialog").get_by_placeholder(text, exact=False)
  folder = field("the destination folder")
  flow = lambda p: p.get_by_test_id(FLOW).filter(visible=True).locator("svg")
  next_step = tap(button("Next →"))
  try:
    async with phone(app, pilot, "transfers") as walk:
      ok = await walk.view("transfers", tap(header_tab("Transfers")), sees(line("results to this machine")))
      ok = ok and await walk.view("wizard-source", tap(button("New transfer")), sees(words("Transfer data")), choose(endpoint, re.compile(r"^lab\s")),
                                  sees(words("ssh (cluster tab): connected")), fill(field("a path or a pattern"), src, enter=True),
                                  sees(words("2 files · 2 folders")), stay=True)
      if ok:
        await walk.view("wizard-browse", tap(button("Browse…")), sees(words("Choose what to copy from lab")), sees(line("src/")), stay=True)
        await walk.run(tap(lambda p: p.locator(".q-dialog").last.locator(".q-btn").filter(has_text=re.compile("^Cancel$"))))
        ok = await walk.view("wizard-destination", next_step, sees(folder), choose(endpoint, re.compile(r"^Local\s")), fill(folder, dst),
                             sees(words(f"Local:{dst}/src")), stay=True)
        ok = ok and await walk.view("wizard-options", next_step, sees(words("limit the speed to")), stay=True)
        ok = ok and await walk.view("wizard-route", next_step, sees(words("(recommended)"), timeout=90000), sees(flow), stay=True)
        ok = ok and await walk.view("wizard-summary", next_step, sees(words("If slurp closes:")))
      await walk.view("transfer", tap(header_tab("Transfers")), tap(lambda p: p.get_by_role("link", name="results to this machine")),
                      sees("transfer-status", "NOT STARTED"), sees(flow))
      ok = await walk.view("endpoints", tap(header_tab("Transfers")), tap(subtab("Endpoints")), sees(line("slurp's machine")),
                           sees("endpoints-note", "slurp's machine"))
      if ok and await walk.view("endpoint-new", tap(button("New endpoint…")), sees(words("The machine slurp runs on and the cluster tabs are")), stay=True):
        await walk.view("endpoint-form", tap(lambda p: p.get_by_role("radio", name=re.compile("WebDAV"))), tap(button("Next")),
                        sees(words("A new WebDAV endpoint")))
      await walk.view("tab-new", tap("tab-add"), sees(words(SF.NEW_TITLE)), tap(words(SF.FULL_TITLE)),
                      sees(lambda p: p.get_by_label("Identity files", exact=True)))
      await walk.view("connection", tap(header_tab("lab")), sees(line("run")), tap("connection"), sees("conn-rows", "(ESTAB)"))
      await walk.view("link", tap("web-timer"), sees("link-commands", "http://localhost:8000/"))
      await walk.view("link-new", menu("web_view"), sees("link-setup"))
      await walk.view("drive", tab_action("drive"), sees("drive-window-title"))
      await walk.view("tab-close", tap(lambda p: p.locator('header [aria-selected="true"]').get_by_test_id("tab-close")), sees("tab-close-question"))
  finally:
    for x in [x for x in app.transfers.transfers if x.id == t.id or x.id not in before]:
      app.transfers.delete_transfer(x.id)
