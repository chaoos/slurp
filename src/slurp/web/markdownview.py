"""A Markdown file in a browser (the TUI's MarkdownScreen, ui/screens/files.py), in a subtab of the tab's: its first
TAIL_BYTES rendered, its table of contents (its headings: a click scrolls there), Reload.

Read and rendered in a worker with the tab's connection (Markdown and Pygments on NiceGUI's loop would hold every
browser for seconds), sanitized in the browser (ui.markdown's). Its links: a web address in a new browser tab, a heading
of it (#…) scrolled to, a path (relative: to the file's directory) opened in slurp (web/files.py); none takes slurp's
page away."""

import html as htmllib
import os
import re
from urllib.parse import unquote

from . import pull, theme
from ..cluster import remote
from ..state import TAIL_BYTES
from . import files, panes
from .help import help_button
from .toast import toast
from .viewbox import FILL

EXTRAS = ["fenced-code-blocks", "tables"] # (ui.markdown's)
# a click on a link: a web address in a new browser tab, #… the heading of that name (as GitHub names them), any other
# to slurp (a path)
LINK = """(e) => { const a = e.target.closest('a'); if (!a) return; e.preventDefault();
  const href = a.getAttribute('href') || '';
  if (/^https?:/i.test(href)) { window.open(a.href, '_blank', 'noopener'); return; }
  if (href.startsWith('#')) {
    const slug = (t) => t.trim().toLowerCase().replace(/[^\\w\\- ]+/g, '').replace(/ /g, '-');
    const name = slug(decodeURIComponent(href.slice(1)));
    const h = [...e.currentTarget.querySelectorAll('%s')].find((h) => slug(h.textContent) === name);
    if (h) h.scrollIntoView({block: 'start'}); return; }
  if (href) emit(href); }""" % panes.HEADINGS


def render(text):
  """(worker) The Markdown as HTML, as ui.markdown makes it, and its headings: [(level, text)], in their order"""
  import markdown2
  html = markdown2.markdown(text, extras=EXTRAS)
  headings = [(int(m.group(1)), htmllib.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip())
              for m in re.finditer(r"<h([1-6])\b[^>]*>(.*?)</h\1>", html, re.S)]
  return html, headings


class MarkdownView:
  """A Markdown file, as one browser shows it"""

  def __init__(self, panel, box, path, crumbs=(), bases=(), env=None, **how):
    from nicegui import ui
    from .workers import PageScheduler
    self.panel, self.path, self.env = panel, path, env
    self.crumbs = [*crumbs, os.path.basename(path)]
    self.shown = False # (once it was read)
    self.panes = panes.Panes("doc") # (a phone shows the text; its headings behind Contents)
    self.panes.listed = False # (none yet)
    with box:
      with ui.column().classes(f"w-full gap-1 {FILL}") as self.box:
        with ui.row().classes("items-center gap-2 w-full no-wrap slurp-bar"):
          ui.label(path).classes("text-weight-bold slurp-line").style("word-break: break-all")
          self.panes.contents()
          ui.space()
          reload = ui.button("Reload", icon=theme.icon("reload"), on_click=self.reload).props("no-caps dense flat").tooltip("read the file again")
          pull.reloads(reload, self.reload, lambda: self.scheduler.running("reload"))
          help_button("MarkdownScreen")
        with ui.row().classes("items-center gap-2") as self.note_row:
          self.spin = ui.spinner(size="1em")
          self.note = ui.label("reading …").classes("text-grey-7")
        with self.panes.row():
          self.toc = ui.column().classes(f"gap-0 shrink-0 {panes.LIST}").style("width: 16rem; max-height: 75dvh; overflow: auto")
          # (rendered in a worker: the HTML set as ui.markdown's own, still sanitized in the browser)
          self.doc = ui.markdown("").classes(f"grow min-w-0 {panes.DOC}").style("max-height: 75dvh; overflow: auto")
          self.doc.on("click", self.link_clicked, js_handler=LINK)
    self.scheduler = PageScheduler(panel.view.client, self.box)
    self.reload()

  def reload(self):
    if not files.reachable(self.panel):
      return
    path = self.path
    def read():
      try:
        text = remote.fs_read(path, size=TAIL_BYTES).decode("utf-8", errors="replace") # the first TAIL_BYTES at most
      except OSError as e:
        return f"cannot read {path}: {e}", None, None
      return None, *render(text)
    def got(result):
      self.spin.visible = False
      if result is None: # (it failed: said so)
        self.note.text = f"{path} was not read" + (" again" if self.shown else "")
        return
      error, html, headings = result
      if error: # (said, also in its place: the subtab is not left empty)
        self.note.text = error
        toast(error, type="negative")
        return
      self.show(html, headings)
    self.note.text = "reading …"
    self.note.visible = self.spin.visible = True
    remote.in_background(self.scheduler, read, got, group="reload", name=f"reading {path}", connection=files.connection(self.panel))

  def show(self, html, headings):
    from nicegui import ui
    self.note.visible, self.shown = False, True
    self.doc._props["innerHTML"] = html # (ui.markdown's prop of the rendered text: its content stays empty)
    self.doc.update()
    self.toc.clear()
    with self.toc:
      for i, (level, text) in enumerate(headings):
        ui.label(text).classes("cursor-pointer text-primary").style(f"padding-left: {level - 1}em") \
          .on("click", lambda _, i=i: self.panes.to_heading(self.doc, i))
    self.toc.visible = bool(headings)
    self.panes.show(self.panes.shows if headings else "doc", listed=bool(headings))

  def link_clicked(self, e):
    """A link to a path: it opens in slurp (relative: to the file's directory)"""
    from .pager import open_resolved
    href = unquote((e.args if isinstance(e.args, str) else "").strip().strip("<>")).partition("#")[0]
    if not href or re.match(r"\w+:", href): # (another kind of address: nothing, as in the TUI)
      return
    open_resolved(self.panel, href, self.crumbs, [os.path.dirname(self.path)], self.env, quiet=False)
