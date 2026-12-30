"""A view or a dialog that is pulled down with a finger (slurp/web/pull.py), for the browser tests of the views (test_web_pull.py)
and of the dialogs (test_web_dialogs.py): what the arrow showed, and whether slurp was told."""
import re

from browserkit import finger

BUTTONS = re.compile("Reload|Refresh|Again|Run again")

# what the arrow shows, one after the other (window.seen), and which pulls slurp was told of (window.told)
WATCH = """() => {
  window.seen = []; window.told = [];
  new MutationObserver((all) => all.forEach((r) => { if (r.target.id === "slurp-pull" && window.seen.at(-1) !== (r.target.dataset.is ?? "")) window.seen.push(r.target.dataset.is ?? ""); }))
    .observe(document.documentElement, {subtree: true, attributes: true, attributeFilter: ["data-is"]});
  const emit = window.socket.emit;
  window.socket.emit = function (kind, what) {
    if (kind === "event" && JSON.stringify(what.args).includes('\\\\"detail\\\\"')) window.told.push(what.args);
    return emit.apply(this, arguments); };
}"""
DONE = """() => { const e = document.querySelector("#slurp-pull"); return !e || !("is" in e.dataset); }""" # (no arrow, or no longer)
LOADED = ["pulled", "enough", "asked", "done", ""]


class Pulls:
  """A page of the test's (of: its Views or Dialogs) that is pulled down"""

  def __init__(self, of, page):
    self.of, self.page = of, page
    page.evaluate(WATCH)

  def pull(self, x=195, y=420, over=None, **how):
    """A finger goes down, at (x, y) or in the middle of an element -> what the arrow showed, once it is gone"""
    if over is not None:
      box = over.bounding_box()
      x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    self.page.evaluate("window.seen.length = window.told.length = 0")
    finger(self.page, self.of.name, x, y, **how)
    self.page.wait_for_timeout(50)
    self.page.wait_for_function(DONE)
    seen = self.page.evaluate("window.seen")
    if not seen:
      self.page.wait_for_timeout(500) # (what the finger scrolled glides on: a tap would only stop it)
    return seen

  def told(self):
    return len(self.page.evaluate("window.told"))

  def there(self):
    """Whether one of these is there for a screen reader, in sight or not (once the view is)"""
    try:
      self.page.get_by_role("button", name=BUTTONS).first.wait_for(state="attached", timeout=5000)
      return True
    except Exception:
      return False

  def in_sight(self):
    """The words of the buttons, and the entries of menus, that load again, in sight"""
    return self.page.evaluate("""(words) => [...document.querySelectorAll("button, .q-item")].filter((e) => e.getBoundingClientRect().width > 1
      && new RegExp(words).test(e.textContent + (e.ariaLabel ?? ""))).map((e) => e.textContent.trim())""", BUTTONS.pattern)
