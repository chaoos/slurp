"""The box of a view in the page: the page scrolls as one, and of its subtabs (and tabs) only the box of the one shown is
in it. The browser does two things for it (JS):

- each view comes back where it was left: a subtab opened where the one before it was scrolled to, a job in its middle.
  A box of the class BOX is at its top when it is shown first, later where it was;
- a view that is a list or a text of its own fills a phone's screen (the class FILL; the part of it that scrolls: GROW;
  web/narrow.py: on a phone only): its height is what the screen has left under its top, which depends on what is over
  it (the header, the subtabs, the login's status page). Else it scrolls inside a page that scrolls. What stays under
  the header while the page scrolls goes by the header's height (--slurp-header)."""

BOX, PANEL = "slurp-view", "slurp-views" # (a view's box; a panel's: a tab's, Transfers')
FILL, GROW = "slurp-fill", "slurp-grow"

# (while a dialog shows, Quasar holds the page: nothing scrolls it, on an iPhone it is at 0 meanwhile and goes back to
# where it was; a view shown meanwhile, e.g. a directory chosen in the dialog, gets its place after that)
JS = """<script>
(() => {
  const places = new WeakMap(); // a view's box -> how far the page was scrolled in it
  let shown = null, owed = null;
  const held = () => document.qScrollPrevented === true;
  const visible = (which) => [...document.querySelectorAll(which)].find((e) => e.offsetParent !== null);
  function place() {
    if (owed !== null && !held()) { const y = owed; owed = null; window.scrollTo(0, y); }
    const now = visible(".BOX") || null; // (none: a tab not connected yet; its login from the top)
    if (now === shown) return;
    shown = now;
    const y = now && places.get(now) || 0;
    if (held()) owed = y; else window.scrollTo(0, y);
  }
  window.addEventListener("scroll", () => {
    if (shown && owed === null && !held() && shown.offsetParent !== null) places.set(shown, window.scrollY);
  }, {passive: true});
  function set(name, px) {
    const style = document.documentElement.style, value = `${Math.round(px)}px`;
    if (style.getPropertyValue(name) !== value) style.setProperty(name, value);
  }
  function fill() {
    if (held()) return;
    const header = document.querySelector("header"), e = visible(".FILL");
    if (header) set("--slurp-header", header.offsetHeight);
    if (e) set("--slurp-fill-top", e.getBoundingClientRect().top + window.scrollY);
  }
  let queued = false;
  const later = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; fill(); }); } };
  // (a class changes when a subtab or a tab is shown or hidden, and when Quasar lets the page go: heard at once, before
  // the page moves to what the new view leaves of it)
  const ours = (r) => r.type === "attributes" ? r.target === document.documentElement || r.target.matches(".BOX, .PANEL")
    : [...r.addedNodes].some((n) => n.nodeType === 1 && (n.matches(".BOX") || n.querySelector(".BOX")));
  new MutationObserver((records) => { if (records.some(ours)) place(); later(); }).observe(document.documentElement,
    {childList: true, subtree: true, attributes: true, attributeFilter: ["class"]});
  window.addEventListener("resize", later);
  const start = () => new ResizeObserver(later).observe(document.body);
  if (document.body) start(); else document.addEventListener("DOMContentLoaded", start);
})();
</script>""".replace("BOX", BOX).replace("PANEL", PANEL).replace("FILL", FILL)
