"""Tabs moved with the mouse, as a browser's own: a tab dragged along its row goes where it is dropped (a finger moves no
tab: it swipes the row, also on a tablet). Both rows: the header's cluster tabs and each panel's subtabs. The order is
the page's own (the app's tabs stay in their order for slurp's terminal and the other browsers; a reload of the page
shows them in the app's order again). A row's pinned tabs (Transfers, a tab's Overview, the Transfers tab's All
transfers and Endpoints) stay first: they do not move and nothing goes before them. The chosen tab of a row stays in
view (its ✕ too) while it grows or its row gets narrower.

movable(tabs) marks a ui.tabs, pinned(tab) a ui.tab of it; BrowserView.build calls listen() once per page. The
browser drags (MOVE_JS: the tab follows the pointer, a mark where it goes, Esc gives up) and says where it was dropped
(the event "slurp_tab_moved": the tab's element id, the one it goes before, null: the end); the page moves it
(Element.move): the browser shows what the page has, as it always does."""

EVENT = "slurp_tab_moved"
MOVABLE = "slurp-movable"
PINNED = "slurp-pinned"

CSS = """
.slurp-movable .q-tab.slurp-dragging { z-index: 5; cursor: grabbing; background: var(--s-panel, #fff);
  box-shadow: 0 2px 8px rgba(0, 0, 0, .25); transition: none; }
.slurp-movable .q-tab.slurp-drop-before { box-shadow: inset 3px 0 0 var(--q-primary); }
.slurp-movable .q-tab.slurp-drop-after { box-shadow: inset -3px 0 0 var(--q-primary); }
body.slurp-tab-drag, body.slurp-tab-drag * { cursor: grabbing !important; user-select: none !important; }
.slurp-movable .q-tab--active { animation: slurp-chosen 1ms; } /* (nothing to see: MOVE_JS hears that a tab is the chosen one, or is shown) */
@keyframes slurp-chosen { from { outline-offset: 0; } }
"""

# a finger's tap: a browser gives one that lands up to 10px beside a small button to that button (Chromium), so a tap in the
# middle of a tab would close it: it is the ✕'s only when the finger came down on it, else the tab's.
# the chosen tab in view: Quasar scrolls its row to it as it is when it is chosen: before it has its ✕ (on a phone only the
# chosen one has it), its icon and its whole name (a view that is still asked for), and never when the row gets narrower.
# the drag: it starts once the pointer went 6px along the row (a click stays a click: it chooses the tab); the click
# that ends a drag chooses nothing; near an end of a row that scrolls, the row scrolls
MOVE_JS = """<script>
(() => {
  let down = null; // where the finger came down, until its click
  document.addEventListener("pointerdown", (e) => { down = e.pointerType === "touch" ? {x: e.clientX, y: e.clientY} : null; }, true);
  document.addEventListener("pointercancel", () => { down = null; }, true); // (it swipes: no click comes)
  document.addEventListener("click", (e) => {
    const at = down;
    down = null; // (once: Enter on a ✕ later came from no finger)
    const close = at && e.target.closest && e.target.closest(".q-tab .q-btn");
    if (!close) return;
    const r = close.getBoundingClientRect();
    if (at.x >= r.left - 2 && at.x <= r.right + 2 && at.y >= r.top - 2 && at.y <= r.bottom + 2) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    close.closest(".q-tab").click();
  }, true);
})();
(() => {
  const sizes = new ResizeObserver((changed) => { // (of the chosen tabs and their rows; a tab observed again counts as changed)
    for (const {target} of changed) {
      const tab = target.matches(".q-tab") ? target : target.querySelector(":scope > .q-tab--active");
      if (!tab) continue;
      if (!tab.isConnected || !tab.matches(".q-tab--active")) { sizes.unobserve(tab); continue; } // (closed, or another is chosen)
      const row = tab.parentElement, t = tab.getBoundingClientRect(), r = row.getBoundingClientRect();
      if (!t.width || !r.width || tab.matches(".slurp-dragging")) continue;
      if (t.left < r.left) row.scrollLeft -= Math.ceil(r.left - t.left);
      else if (t.right > r.right) row.scrollLeft += Math.ceil(Math.min(t.right - r.right, t.left - r.left)); // (wider than the row: its beginning)
    }
  });
  document.addEventListener("animationstart", (e) => {
    if (e.animationName !== "slurp-chosen") return;
    sizes.observe(e.target);
    sizes.observe(e.target.parentElement);
  });
})();
(() => {
  const MOVABLE = ".slurp-movable .q-tab:not(.slurp-pinned)";
  let drag = null;
  const tabsOf = (row) => [...row.querySelectorAll(":scope > .q-tab")].filter((t) => t.offsetParent !== null);
  const clear = () => {
    if (!drag) return;
    drag.tab.style.transform = "";
    drag.tab.classList.remove("slurp-dragging");
    drag.row.querySelectorAll(".slurp-drop-before, .slurp-drop-after").forEach((t) =>
      t.classList.remove("slurp-drop-before", "slurp-drop-after"));
    document.body.classList.remove("slurp-tab-drag");
  };
  const target = (d, x) => { // the tab it goes before (null: the end), and the one marked
    const others = tabsOf(d.row).filter((t) => t !== d.tab && !t.classList.contains("slurp-pinned"));
    for (const t of others) {
      const r = t.getBoundingClientRect();
      if (x < r.left + r.width / 2) return {before: t, mark: t, side: "before"};
    }
    const last = others[others.length - 1];
    return {before: null, mark: last, side: "after"};
  };
  const end = (drop) => {
    const d = drag;
    clear();
    drag = null;
    if (!d || !d.moving) return;
    const swallow = (e) => { e.preventDefault(); e.stopPropagation(); };
    window.addEventListener("click", swallow, {capture: true, once: true});
    setTimeout(() => window.removeEventListener("click", swallow, {capture: true}), 50); // (none came: the next click is another's)
    if (!drop) return;
    const at = target(d, d.x);
    const order = tabsOf(d.row);
    const now = order.indexOf(d.tab);
    const next = order[now + 1] || null;
    if (at.before === d.tab || at.before === next) return; // (where it is)
    emitEvent("slurp_tab_moved", {tab: d.tab.id, before: at.before ? at.before.id : null});
  };
  document.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "touch" || e.button !== 0 || !e.target.closest) return;
    const tab = e.target.closest(MOVABLE);
    if (!tab || e.target.closest(".q-btn")) return; // (its ✕ is a button)
    const row = tab.parentElement;
    drag = {tab, row, x0: e.clientX, x: e.clientX, scroll0: row.scrollLeft, moving: false};
  });
  document.addEventListener("pointermove", (e) => {
    if (!drag) return;
    if (!(e.buttons & 1)) { end(false); return; }
    drag.x = e.clientX;
    if (!drag.moving) {
      if (Math.abs(e.clientX - drag.x0) < 6) return;
      drag.moving = true;
      drag.tab.classList.add("slurp-dragging");
      document.body.classList.add("slurp-tab-drag");
    }
    const box = drag.row.getBoundingClientRect();
    if (e.clientX < box.left + 30) drag.row.scrollLeft -= 12;
    else if (e.clientX > box.right - 30) drag.row.scrollLeft += 12;
    const dx = e.clientX - drag.x0 + drag.row.scrollLeft - drag.scroll0;
    drag.tab.style.transform = `translateX(${dx}px)`;
    drag.row.querySelectorAll(".slurp-drop-before, .slurp-drop-after").forEach((t) =>
      t.classList.remove("slurp-drop-before", "slurp-drop-after"));
    const at = target(drag, e.clientX);
    if (at.mark && at.mark !== drag.tab) at.mark.classList.add("slurp-drop-" + at.side);
    e.preventDefault();
  });
  document.addEventListener("pointerup", () => end(true));
  document.addEventListener("pointercancel", () => end(false));
  document.addEventListener("keydown", (e) => { if (drag && drag.moving && e.key === "Escape") { e.stopPropagation(); end(false); } }, true);
})();
</script>"""


def movable(tabs):
  """A ui.tabs whose tabs move with the mouse -> it"""
  return tabs.classes(MOVABLE)

def pinned(tab):
  """A ui.tab that stays first in its row -> it"""
  return tab.classes(PINNED)

def listen(client):
  """The page moves a tab where its browser dropped it (in the current slot: the page's)"""
  from nicegui import ui
  ui.on(EVENT, lambda e: move(client, e.args))

def element(client, html_id):
  """The element of an html id ("ng-12": NiceGUI's) of the page, None: none"""
  import re
  m = re.fullmatch(r"[a-z-]*(\d+)", str(html_id or ""))
  return client.elements.get(int(m.group(1))) if m else None

def move(client, args):
  """A tab dropped before another of its row (None: at its end) -> whether it moved. Only a tab of a movable row,
  not pinned, nor before a pinned one; one gone meanwhile (closed elsewhere) stays where it is"""
  args = args if isinstance(args, dict) else {}
  tab = element(client, args.get("tab"))
  slot = getattr(tab, "parent_slot", None)
  row = getattr(slot, "parent", None)
  if row is None or MOVABLE not in row.classes or PINNED in tab.classes:
    return False
  before = element(client, args.get("before")) if args.get("before") else None
  children = [c for c in row.default_slot.children if c is not tab]
  if before is not None and before not in children:
    return False
  at = children.index(before) if before is not None else len(children)
  if any(PINNED in c.classes for c in children[at:]):
    at = max(at, max(i for i, c in enumerate(children) if PINNED in c.classes) + 1)
  if row.default_slot.children.index(tab) == at:
    return False
  tab.move(row, target_index=at)
  return True
