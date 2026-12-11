"""Notes in Markdown (of categories and jobs): what is shown is the text with its web addresses and the paths in it that
exist on the cluster as links; a click on one opens it (a page in the browser, a file or directory in slurp)"""

import re

from ..cluster.paths import resolve_path
from ..cluster.remote import in_background
from ..notes import MAX_PATHS, PATH, URL, candidates, linked, segments # noqa: F401 (the TUI's names too)

def show_notes(screen, widget, text, bases=(), env=None):
  """Show notes in a Markdown widget: at once with the web addresses as links, then (looked up in the background)
  with the paths that exist too"""
  widget.notes_markdown = linked(text) # (what is shown)
  widget.update(widget.notes_markdown)
  words = candidates(text)
  if not words:
    return
  def work():
    found = {}
    for word in words:
      path = resolve_path(word, bases, env)
      if path:
        found[word] = path
    return found
  def looked_up(found):
    if found and getattr(widget, "notes_text", None) == text and widget.is_attached:
      widget.notes_markdown = linked(text, found)
      widget.update(widget.notes_markdown)
  widget.notes_text = text
  in_background(screen, work, looked_up, group="notes-paths")

def open_link(screen, href, crumbs, bases=(), env=None):
  """A click on a link of notes: a web page in the browser, a path (as written, looked up again) in slurp"""
  from .screens.files import open_resolved
  href = (href or "").strip().strip("<>")
  if href.startswith(("http://", "https://")):
    screen.app.open_page(href)
  elif href and not re.match(r"\w+:", href):
    open_resolved(screen, href, crumbs, bases, env, quiet=False)
