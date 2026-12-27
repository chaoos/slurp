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
# (to the i-th heading of a document, to an element, once the browser shows it: its HTML, its place on a phone come after
# the script that asks)
TO_HEADING = ('(function go(n) { const d = document.getElementById("ID"); const h = d && d.querySelectorAll("HEADINGS")[I]; '
              'if (h && h.offsetParent !== null) h.scrollIntoView({block: "start"}); else if (n > 0) setTimeout(() => go(n - 1), 100); })(50);'
              ).replace("HEADINGS", HEADINGS)
TO_ELEMENT = ('(function go(n) { const e = document.getElementById("ID"); if (e && e.offsetParent !== null) '
              'e.scrollIntoView({block: "start"}); else if (n > 0) setTimeout(() => go(n - 1), 100); })(50);')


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
    self.go(TO_HEADING.replace("ID", doc.html_id).replace("[I]", f"[{i}]"))

  def to_element(self, e):
    """The document at a part of it"""
    self.go(TO_ELEMENT.replace("ID", e.html_id))

  def go(self, script):
    from nicegui import ui
    self.show("doc")
    with self.box:
      ui.run_javascript(script)
