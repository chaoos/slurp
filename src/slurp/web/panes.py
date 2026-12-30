"""A list and what its entries lead to, beside each other: the contents of the guides (web/guides.py), of the rule
catalogue (web/catalogue.py), of a Markdown file (web/markdownview.py), the tree of an HDF5 file (web/h5view.py). A phone
has no room for both (web/narrow.py): it shows one of them, by the row's class, which says nothing on a wide page: the
list; the document, once an entry was tapped, with a button Contents back to the list; or both, one over the other. The
two scroll each in itself, in what is left of the screen (web/viewbox.py), so each stays where it was left."""

from .viewbox import GROW

ROW, LIST, DOC = "slurp-two", "slurp-two-list", "slurp-two-doc"
NOTE = "slurp-two-note" # (a line right over the row, for a phone that shows the list: the document says it itself)
SHOWS = {"list": "", "doc": "slurp-two-at-doc", "both": "slurp-two-both"} # what a phone shows -> the row's class
CONTENTS = "Contents"
HEADINGS = "h1, h2, h3, h4, h5, h6"
# (to a PLACE in a document: a heading of d, or d itself. Its HTML, or its place on a phone, may come after the script that
# asks, and its subtab may not be the one shown: it waits for them. Of a view the place asked for last counts. BACK: to
# the place of before, as the document was drawn anew; not where one has scrolled since.
# It stays there as what is above it gets another height, by a font that comes after the text or as a phone is turned,
# until one scrolls (by: it is elsewhere, and text and box are as large as they were; else the browser has moved it).
# Safari does not see to that itself.
# (moved, as it was drawn anew: one had scrolled. At its end, further up than before, is where the browser has put it: it
# is empty for a moment then, until a style sheet has come)
TO = ('(() => { const all = window.slurpPlaces ??= {}, was = all["BOX"]?.at, mine = all["BOX"] = {}, box = () => document.querySelector("#BOX > .DOC"), '
      'moved = (b, at) => b.scrollTop !== at && !(b.scrollTop < at && b.scrollTop + b.clientHeight >= b.scrollHeight - 1); '
      'let look = BACK && was !== undefined; '
      '(function go(n) { if (all["BOX"] !== mine) return; '
      'const d = document.getElementById("ID"), hidden = d !== null && d.offsetParent === null, e = hidden ? null : PLACE; '
      'if (look && !hidden && box()) { look = false; if (moved(box(), was)) { mine.at = was; return; } } '
      'if (!e) { if (hidden || n > 0) setTimeout(() => go(hidden ? n : n - 1), 100); return; } '
      'e.scrollIntoView({block: "start"}); const b = box(), size = () => `${b.scrollHeight} ${b.clientWidth} ${b.clientHeight}`; '
      'let kept = size(); mine.at = b.scrollTop; '
      'const by = () => { if (Math.abs(b.scrollTop - mine.at) >= 1 && size() === kept) end(); }, '
      'end = () => { o.disconnect(); b.removeEventListener("scroll", by); }; '
      'const o = new ResizeObserver(() => { if (all["BOX"] !== mine || !e.isConnected) return end(); '
      'if (b.clientHeight === 0) return; '
      'const off = e.getBoundingClientRect().top - b.getBoundingClientRect().top - b.clientTop; '
      'if (Math.abs(off) >= 1) b.scrollTop += off; mine.at = b.scrollTop; kept = size(); }); '
      'b.addEventListener("scroll", by); for (const part of [b, ...b.children]) o.observe(part); })(50); })();').replace("DOC", DOC)


class Panes:
  """The two of one view: contents() makes the button (in the bar over them), row() their row; its list gets the class
  LIST, its document DOC"""

  def __init__(self, shows="list"):
    self.shows, self.listed = shows, True # (what a phone shows; whether there is a list to go back to)
    self.button = self.box = None

  def contents(self):
    from nicegui import ui
    self.button = ui.button(CONTENTS, icon="arrow_back", on_click=lambda: self.show("list")).props("no-caps dense flat").classes("slurp-narrow")
    self.button.visible = self.shows == "doc" and self.listed

  def row(self):
    from nicegui import ui
    self.box = ui.row().classes(f"w-full no-wrap gap-4 items-start {ROW} {GROW} {SHOWS[self.shows]}")
    return self.box

  def show(self, what, listed=None):
    """list, doc or both; listed: whether there is a list (False: no way back to one)"""
    self.listed = self.listed if listed is None else listed
    self.box.classes(remove=" ".join(SHOWS.values()), add=SHOWS[what])
    self.shows = what
    self.button.visible = what == "doc" and self.listed

  def to_heading(self, doc, i):
    """The document at its i-th heading"""
    self.go(doc, f'd?.querySelectorAll("{HEADINGS}")[{i}]')

  def to_element(self, e, back=False):
    """The document at a part of it, once that has its text (the first Markdown of a page waits for a style sheet); back: at
    the one of before, as it was drawn anew; not where one has scrolled since, or has gone back to the list on a phone"""
    if not back or self.shows == "doc":
      self.go(e, "d?.firstElementChild && d", back)

  def to_top(self):
    """The list and the document at their top, as what is in them is another; a phone shows the one it did"""
    from nicegui import ui
    with self.box:
      ui.run_javascript(f'for (const e of document.querySelectorAll("#{self.box.html_id} > .{LIST}, #{self.box.html_id} > .{DOC}")) e.scrollTo(0, 0);')

  def go(self, e, place, back=False):
    from nicegui import ui
    self.show("doc")
    with self.box:
      ui.run_javascript(TO.replace("BOX", self.box.html_id).replace("ID", e.html_id).replace("PLACE", place).replace("BACK", "true" if back else "false"))
