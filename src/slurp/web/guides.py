"""The guides in a browser (the terminal's GuidesScreen, ui/screens/checks.py, checks/guides.py): how to use the cluster
well, with the numbers of the tab's cluster, in a subtab of the tab (one per tab): its contents beside it (a click
scrolls there), Markdown rendered in a thread and sanitized in the browser (ui.markdown's). Its links: rule:R01 the rule
catalogue at that rule (web/catalogue.py), #… a heading of the guides, a web address in a new browser tab; none takes
slurp's page away.

The tab's facts (its partitions, accounts, site) come from the app (core.tab_facts: kept per tab, else asked in a worker
bound to the tab's connection); until then the subtab says it asks."""

import asyncio
import re
from functools import lru_cache
from urllib.parse import unquote

from ..checks import engine as checks
from ..state import log
from . import panes, pull
from .help import help_button
from .viewbox import FILL

NAME = "guides" # (its subtab's, one per tab)
LABEL = "Guides" # (the terminal's subtab: its title; its icon: the subtab's)
ASKING = "asking the cluster for its numbers …"
# a click on a link: a web address in a new browser tab, any other to slurp (a heading of the document, a rule, a guide)
LINK = """(e) => { const a = e.target.closest('a'); if (!a) return; e.preventDefault();
  const href = a.getAttribute('href') || '';
  if (/^https?:/i.test(href)) { window.open(a.href, '_blank', 'noopener'); return; }
  if (href) emit(href); }"""
# slurp's own links: the browser's sanitizer drops a link of a scheme it does not know (rule:, guides:): as #rule:…
OWN = re.compile(r"\]\((rule|guides):")
GUIDES_KEY = " (F1)" # (the terminal's key of the guides in the texts of the checks)
GUIDES_WEB = " (☰ Menu → Guides)"
HEALTH_KEY = " (C)" # (the terminal's key of Health, in a rule's fix)
HEALTH_WEB = " (☰ Menu → Health)"


def own_links(markdown):
  """slurp's links of a document (rule:R01, guides:<heading>) as the page keeps them: #rule:R01, #guides:<heading>"""
  return OWN.sub(r"](#\1:", markdown)

def keyless(text):
  """A text of the checks with the web's way to the guides and to Health where the terminal names its key (F1, C), and
  the job's view where it names its window"""
  return text.replace(GUIDES_KEY, GUIDES_WEB).replace(HEALTH_KEY, HEALTH_WEB).replace("job window", "job view")

def target(href):
  """What a link of a document points to -> ("rule", id) | ("guides", heading) | ("anchor", heading)"""
  href = unquote(href if isinstance(href, str) else "").strip()
  href = href[1:] if href.startswith("#") else href
  kind, _, arg = href.partition(":")
  return (kind, arg) if kind in ("rule", "guides") else ("anchor", href)

@lru_cache(maxsize=64)
def render(markdown):
  """(a thread) The Markdown as HTML, as ui.markdown makes it, with slurp's own links kept, and its headings [(level,
  text)] (web/markdownview.py's)"""
  from .markdownview import render as markdown_html
  return markdown_html(own_links(markdown))

def heading_index(headings, anchor):
  """The index of the heading an anchor names (its slug, as the terminal's viewer makes it; or its text), None: none"""
  anchor = unquote(anchor or "").strip().lower()
  for i, (_, text) in enumerate(headings):
    if anchor in (unquote(checks.slug(text)), text.strip().lower()):
      return i
  return None


def open_guides(panel, anchor=""):
  """The guides of the panel's tab, at a heading (anchor: its slug, "" the top): its subtab (one per tab; open
  already: shown and moved there)"""
  if panel.view.core.cluster(panel.uid) is None:
    return
  made = NAME not in panel.views
  panel.open_view(NAME, lambda box: GuidesView(panel, box, anchor), LABEL, icon="docs")
  if not made and anchor:
    panel.views[NAME][2].go(anchor)


class GuidesView:
  """The guides of a tab, as one browser shows them"""

  def __init__(self, panel, box, anchor=""):
    from nicegui import background_tasks, ui
    self.panel, self.anchor = panel, anchor
    self.headings = None # [(level, text)] once shown
    self.panes = panes.Panes() # (a phone shows the contents first, then what one taps)
    with box:
      with ui.column().classes(f"w-full gap-1 {FILL}") as self.box:
        pull.without_button(self.again, lambda: not self.first.done())
        with ui.row().classes("items-center gap-2 w-full no-wrap"):
          self.panes.contents()
          with ui.row().classes("items-center gap-2 no-wrap") as self.asking:
            ui.spinner(size="1.2em")
            self.note = ui.label(ASKING).classes("text-grey-7")
          ui.space()
          help_button("GuidesScreen")
        with self.panes.row():
          self.toc = ui.column().classes(f"gap-0 shrink-0 {panes.LIST}").style("width: 16rem; max-height: 75dvh; overflow: auto")
          self.toc.visible = False
          # (rendered in a thread: the HTML set as ui.markdown's own, still sanitized in the browser)
          self.doc = ui.markdown("").classes(f"grow min-w-0 {panes.DOC}").style("max-height: 75dvh; overflow: auto")
          self.doc.on("click", self.clicked, js_handler=LINK)
          # (until the guides are rendered: their place, as a skeleton)
          with ui.column().classes(f"grow gap-2 {panes.LIST}").props('data-testid="guides-pending"') as self.pending:
            ui.skeleton("text", height="1.6em").style("width: 40%")
            for width in ("95%", "90%", "70%", "92%", "60%"):
              ui.skeleton("text").style(f"width: {width}")
    self.first = background_tasks.create(self.load(), name="guides", context=panel.view.client)

  async def load(self):
    """The tab's facts (asked once when the app keeps none), then the guides with them"""
    from ..checks.guides import guides_markdown
    try:
      answer = await self.panel.view.core.tab_facts(self.panel.uid)
    except Exception as e: # (slurp ends)
      log.debug(f"the guides: no facts: {e!r}")
      return
    if answer is None or self.box.is_deleted: # (the tab closed, the subtab or the page gone)
      return
    html, headings = await asyncio.to_thread(render, guides_markdown(answer["facts"], answer["name"], web=True))
    if not self.box.is_deleted:
      self.show(html, headings)

  async def again(self):
    """Pulled down (web/pull.py): with the facts as they are known now (a tab that was not connected before)"""
    self.anchor = "" # (it was gone to)
    await self.load()

  def show(self, html, headings):
    from nicegui import ui
    self.note.visible = self.asking.visible = self.pending.visible = False
    self.doc._props["innerHTML"] = html # (ui.markdown's prop of the rendered text: its content stays empty)
    self.doc.update()
    self.headings = headings
    self.toc.clear()
    with self.toc:
      for i, (level, text) in enumerate(headings):
        ui.label(text).classes("cursor-pointer text-primary").style(f"padding-left: {level - 1}em") \
          .on("click", lambda _, i=i: self.to_heading(i))
    self.toc.visible = bool(headings)
    if self.anchor:
      self.go(self.anchor)

  def go(self, anchor):
    """To the heading an anchor names (not shown yet: once it is)"""
    self.anchor = anchor
    if self.headings is None:
      return
    i = heading_index(self.headings, anchor)
    if i is not None:
      self.to_heading(i)

  def to_heading(self, i):
    self.panes.to_heading(self.doc, i)

  def clicked(self, e):
    """A link: a rule (the catalogue at it), a heading here, a guide"""
    from .catalogue import open_catalogue
    kind, arg = target(e.args)
    if kind == "rule":
      open_catalogue(self.panel, arg)
    elif arg:
      self.go(arg)
