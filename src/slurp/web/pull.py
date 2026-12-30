"""Pull down to reload: on a phone a finger that pulls a view down from its top loads it again, as in every app there. So
the views and dialogs have no Reload button under a finger (web/narrow.py's FINGER: a phone; a tablet, which has the wide
page, and a narrow window of a computer keep theirs).

The button stays in the page, out of sight (a screen reader has it): reloads() puts beside it what a pull turns to, an
empty element with the button's own work and what says that it still loads (the button itself is off while a job loads:
it hears nothing then). A view that has none (a transfer's runs, the guides) has the empty element alone
(without_button()); where nothing can be loaded again (a shell) a pull asks slurp whether it is there (PAGE), so it is
answered in every view. In a dialog it is the dialog's; one without a Reload (a form, a question) takes no pull, and
neither does the view under it.

The browser's part (JS):
- a pull begins where a finger that goes down moves nothing: what scrolls under it is at its top, and so is the page (a
  part of a file that has more above it says so: data-above), also when it is zoomed. Not in what one types in, not at what
  is selected, not with a menu open, not where another script takes the finger (a shell's lines), not with two of them. With
  a dialog open it is the dialog that is pulled, also from beside it;
- an arrow comes out from under the header, or from a dialog's upper edge, half as far as the finger goes. From ENOUGH on
  it reloads once the finger is lifted, and turns until slurp says that it is done;
- with the connection down it connects at once, then reloads; so too when the connection dies meanwhile. Where the page says
  that slurp is not there, a pull is a tap on that page's own button.
The listeners are there before a finger comes: an iPhone lets a page keep a touch from scrolling only then."""

import inspect

from .busy import settled
from .narrow import FINGER

BUTTON, CLASS, PAGE = "slurp-pulled", "slurp-pulls", "slurp-pulls-page" # (a button that a finger does not see; what a pull turns to: a view's or a dialog's, the page's)
LONGEST = 60.0 # (seconds: what takes longer goes on, but a pull is not told of its end)


def reloads(control, work, loading=None):
  """A pull of the view or dialog that control is in: work(), as a click on it. It ends when loading() is no longer true
  (without_button) -> control"""
  with control.parent_slot:
    without_button(work, loading)
  return control.classes(BUTTON)

def without_button(work, loading=None):
  """What a pull turns to, made in the current slot, never shown: work(), awaited if it is to be. It ends when loading() is no
  longer true; while it is already, nothing is asked twice: the pull ends with that load"""
  from nicegui import ui
  running = False
  def going():
    return running or loading is not None and bool(loading())
  async def pulled(e):
    nonlocal running
    try:
      if not going():
        running = True
        try:
          result = work()
          if inspect.isawaitable(result):
            await result
        finally:
          running = False
      await settled(lambda: hears.is_deleted or not going(), LONGEST)
    finally:
      if not e.client.is_deleted:
        e.client.run_javascript(f"window.slurpPulled?.({int(e.args['detail'])})")
  hears = ui.element("div").classes(CLASS).style("display: none").on("pull", pulled, args=["detail"])
  return hears


CSS = """
#slurp-pull { display: none; position: fixed; height: 100px; overflow: hidden; pointer-events: none; }
#slurp-pull[data-is] { display: block; }
#slurp-pull > div { position: absolute; top: -44px; left: calc(50% - 20px); box-sizing: border-box; width: 40px; height: 40px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center; font-size: 24px; color: var(--s-muted); background: var(--s-panel);
  border: 1px solid var(--s-line); box-shadow: 0 2px 8px rgba(0, 0, 0, .2); }
#slurp-pull:is([data-is="enough"], [data-is="asked"], [data-is="done"]) > div { color: var(--q-primary); }
#slurp-pull:is([data-is="back"], [data-is="asked"], [data-is="done"]) > div { transition: transform .2s, opacity .2s; }
#slurp-pull[data-is="done"] > div { opacity: 0; }
#slurp-pull[data-is="asked"] i { animation: slurp-turn .8s linear infinite; }
@keyframes slurp-turn { to { rotate: 360deg; } }
"""

JS = """<script>
(() => {
  const finger = window.matchMedia("FINGER");
  const SLOP = 8, HALF = .5, ENOUGH = 56, MOST = 84; // px: the move that says where a finger goes; how far the arrow comes
  const LEAST = 600, LONG = 45000; // ms: the arrow turns at least, and at most
  let touch = null, pull = null, asked = null, count = 0, looking = 0, hiding = 0;
  const room = document.createElement("div"), disc = document.createElement("div"), arrow = document.createElement("i");
  room.id = "slurp-pull";
  arrow.className = "q-icon notranslate material-symbols-outlined"; arrow.textContent = "refresh"; arrow.setAttribute("aria-hidden", "true");
  room.append(disc); disc.append(arrow);

  // ---- what is pulled, and what loads it again
  const seen = (e) => e.getClientRects().length > 0;
  const own = (box) => box.matches("#slurp-gone, #slurp-ended"); // (the page says that slurp is not there)
  const down = () => document.body.classList.contains("slurp-down");
  function where() {
    const gone = document.querySelector("#slurp-gone, #slurp-ended");
    if (gone) return gone;
    const cards = [...document.querySelectorAll(".q-dialog__inner > *")].filter(seen);
    return cards.pop() || [...document.querySelectorAll(".VIEW")].find(seen) || document.body;
  }
  function turns(box) {
    if (own(box)) return window.slurpUnsaved?.().length ? null : box.querySelector(":scope > button:last-of-type"); // (with edits that are not saved
    // it is tapped, not pulled: they go with the page, and an iPhone asks nothing)
    const all = [...box.querySelectorAll(".CLASS:not(.PAGE)")].find((e) => !e.closest(".hidden"));
    return all || (box.closest(".q-dialog") && !down() ? null : document.querySelector(".PAGE"));
  }
  const near = (r, px) => r.left - px <= touch.x && touch.x <= r.right + px && r.top - px <= touch.y && touch.y <= r.bottom + px;
  function free(e, box, rested) { // nothing moves under the finger as it goes down
    const chosen = getSelection();
    if (document.querySelector(".q-menu") || !chosen.isCollapsed && (rested || near(chosen.getRangeAt(0).getBoundingClientRect(), 60))) return false; // (it
    // moves an end of what is selected: an iPhone asks the page first)
    const typed = 'textarea, [contenteditable="true"], input:focus';
    if (down() && [...box.querySelectorAll("*")].some((i) => (i.scrollTop > 1 || i.dataset?.above || i.matches(typed)) && near(i.getBoundingClientRect(), 0)))
      return false; // (e is the page then, whatever is under the finger: web/theme.py)
    for (; e && e !== document.body && e !== document.documentElement; e = e.parentElement) {
      if (e.matches(typed) || e.dataset.above) return false;
      const s = getComputedStyle(e);
      if (!/auto|scroll/.test(s.overflowY) || e.scrollHeight <= e.clientHeight + 1) continue;
      if (e.scrollTop > 1) return false;
      if (s.overscrollBehaviorY !== "auto") return true; // (it leaves nothing to what is around it)
    }
    return own(box) || document.qScrollPrevented === true || window.scrollY <= 1;
  }
  let stuck = 0; // px: where what is seen of the page began for the last finger, if it has not moved since
  const view = window.visualViewport;
  view?.addEventListener("scroll", () => { if (view.offsetTop !== stuck) stuck = 0; });
  function pans() { // what is seen is a part of the page, with more above it: the finger moves it (the page is zoomed, a keyboard is there)
    const top = view?.offsetTop ?? 0, was = stuck;
    stuck = top;
    return top > 1 && (top !== was || view.scale > 1.01 || document.body.classList.contains("slurp-keyboard"));
  } // (else iOS 26 only says so, 24 px for good once a keyboard was there, webkit.org/b/297779: one finger did not move it, the next one pulls)

  // ---- the arrow
  function lay(box) {
    const card = box.closest(".q-dialog") && box.getBoundingClientRect(), header = !own(box) && document.querySelector("header");
    const top = card ? card.top : header ? header.getBoundingClientRect().bottom : 0;
    Object.assign(room.style, {top: `${Math.max(0, top)}px`, left: `${card ? card.left : 0}px`, width: card ? `${card.width}px` : "100%",
                               zIndex: own(box) ? 10001 : card ? 6500 : 1999});
    if (!room.isConnected) document.body.append(room);
  }
  function say(is, way) {
    clearTimeout(hiding);
    room.dataset.is = is;
    disc.style.transform = `translateY(${way}px)`;
    arrow.style.transform = is === "asked" ? "" : `rotate(${way * 4}deg)`;
    if (is === "back" || is === "done") hiding = setTimeout(() => { delete room.dataset.is; }, 220);
  }

  // ---- the finger
  function start(e) {
    leave(false); // (nobody may have said that the last one was lifted)
    if (e.touches.length > 1) return; // (they zoom)
    touch = {on: e.target, x: e.touches[0].clientX, y: e.touches[0].clientY, at: e.timeStamp};
    for (const end of ["touchend", "touchcancel"]) e.target.addEventListener(end, ended, {passive: true}); // (one that is drawn anew under the
  } // finger still gets its touches, but the page no longer)
  function move(e) {
    if (!touch) return;
    const {clientX: x, clientY: y} = e.touches[0], dx = Math.abs(x - touch.x), dy = y - touch.y;
    if (!pull) {
      if (Math.max(dx, Math.abs(dy)) < SLOP) return;
      if (dy < 1.5 * dx || e.defaultPrevented || !begins(y, e.timeStamp - touch.at > 400)) { touch = null; return; }
    }
    if (e.cancelable) e.preventDefault();
    pull.way = Math.max(0, Math.min(MOST, (y - pull.y) * HALF));
    say(pull.way < ENOUGH ? "pulled" : "enough", pull.way);
  }
  function begins(y, rested) {
    const box = where();
    if (asked?.box === box || !turns(box) || !free(touch.on, box, rested) || pans()) return false;
    if (asked) end();
    pull = {box, y, way: 0};
    touch.on.addEventListener("touchmove", move, {passive: false});
    lay(box);
    return true;
  }
  const ended = (e) => leave(e.type === "touchend");
  function leave(lifted) {
    const p = pull;
    touch?.on.removeEventListener("touchmove", move);
    touch = pull = null;
    if (p) lifted && p.way >= ENOUGH && where() === p.box && turns(p.box) ? ask(p.box) : say("back", 0);
  }

  // ---- slurp is asked
  function ask(box) {
    asked = {box, by: turns(box), n: ++count, at: performance.now(), id: null, done: false};
    say("asked", ENOUGH);
    looking = setInterval(look, 100);
    if (own(box)) asked.by.click(); else window.slurpCome?.();
    look();
  }
  function look() {
    const {box, by, at, n, id, done} = asked, s = window.socket;
    if (performance.now() - at > (done ? LEAST : LONG) || !by.isConnected || where() !== box) { end(); return; }
    if (own(box) || done || !s?.connected) return;
    if (s.id !== id) { asked.id = s.id; by.dispatchEvent(new CustomEvent("pull", {detail: n})); } // (again on a new connection: slurp may not have heard it)
    else window.slurpCome?.(); // (one that has died unnoticed is given up)
  }
  function end() {
    clearInterval(looking);
    asked = null;
    if (!pull) say("done", ENOUGH);
  }
  window.slurpPulled = (n) => { if (asked?.n === n) { asked.done = true; look(); } };

  function listen() {
    const how = finger.matches ? "addEventListener" : "removeEventListener";
    document[how]("touchstart", start, {passive: true});
    document[how]("touchmove", move, {passive: false});
    if (!finger.matches) leave(false);
  }
  finger.addEventListener("change", listen);
  listen();
})();
</script>"""

def head():
  """The style and the script of the page's head"""
  from .viewbox import BOX
  return f"<style>{CSS}</style>" + JS.replace("FINGER", FINGER).replace("PAGE", PAGE).replace("CLASS", CLASS).replace("VIEW", BOX)
