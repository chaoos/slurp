"""The text of the pager in the page (pagertext.js): read only, numbered from the first line shown; only the lines in
sight are drawn, so a window of 4 MiB stays quick. The browser gets the text in pieces as the pager's copy changes
(load, then appended, prepended, trimmed), never again whole for each piece; it sends back where one reads (view) and
a click on a word (word). It asks for the whole text when it is (re)made (ready)."""

from nicegui.element import Element


class PagerText(Element, component="pagertext.js"):

  def __init__(self):
    super().__init__()

  def load(self, text, first, gen, where):
    """The whole text (first: the number of its first line, None: not known), where to show: "top", "end", "keep", or
    {"row", "col", "len"} (that row centred, the match marked)"""
    self.run_method("load", text, first, gen, where)

  # (each piece numbered: gen; the browser says where one reads with the number of the last one it has)
  def append(self, text, gen, follow=False, anew=False):
    """(follow: what was written to a followed file: a view at the end stays at the end; anew: its first line stands for
    the last one shown)"""
    self.run_method("append", text, gen, follow, anew)

  def prepend(self, text, first, gen):
    """(the part before the text shown: text ends with a newline, unless a line is longer than the part)"""
    self.run_method("prepend", text, first, gen)

  def drop_top(self, rows, first, gen):
    self.run_method("dropTop", rows, first, gen)

  def keep_rows(self, rows, gen):
    """(the rows after the first ones go: an empty last line stays, as after a newline)"""
    self.run_method("keepRows", rows, gen)

  def number(self, first):
    self.run_method("number", first)

  def show(self, where, gen):
    self.run_method("show", where, gen)
