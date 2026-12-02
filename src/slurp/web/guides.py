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
from ..resources.icons import ICONS
from ..state import log
from .help import help_button

NAME = "guides" # (its subtab's, one per tab)
LABEL = f"{ICONS['docs'][0]} Guides" # (the terminal's subtab: its icon and title)
ASKING = "asking the cluster for its numbers …"
HEADINGS = "h1, h2, h3, h4, h5, h6"
# a click on a link: a web address in a new browser tab, any other to slurp (a heading of the document, a rule, a guide)
LINK = """(e) => { const a = e.target.closest('a'); if (!a) return; e.preventDefault();
  const href = a.getAttribute('href') || '';
  if (/^https?:/i.test(href)) { window.open(a.href, '_blank', 'noopener'); return; }
  if (href) emit(href); }"""
# (to the i-th heading of a document once the browser shows it: its HTML comes after the script that asks)
TO_HEADING = ('(function go(n) { const d = document.getElementById("ID"); const h = d && d.querySelectorAll("HEADINGS")[I]; '
              'if (h && h.offsetParent !== null) h.scrollIntoView({block: "start"}); else if (n > 0) setTimeout(() => go(n - 1), 100); })(50);'
              ).replace("HEADINGS", HEADINGS)
# (to an element once the browser shows it)
TO_ELEMENT = ('(function go(n) { const e = document.getElementById("ID"); if (e && e.offsetParent !== null) '
              'e.scrollIntoView({block: "start"}); else if (n > 0) setTimeout(() => go(n - 1), 100); })(50);')
# slurp's own links: the browser's sanitizer drops a link of a scheme it does not know (rule:, guides:): as #rule:…
OWN = re.compile(r"\]\((rule|guides):")
GUIDES_KEY = " (F1)" # (the terminal's key of the guides in the texts of the checks)
GUIDES_WEB = " (☰ Menu → Guides)"
# the guides' words that name the terminal's keys or windows, and the web's (checks/guides.py is both frontends': its
# texts as the terminal has them)
WEB_WORDS = [("(or *Interactive job*, `i` in the job list)", "(or *Interactive job* in the ☰ Menu)"),
             ("(`n` in the job list)", "(**New job script…** above the job list, or the ☰ Menu)"),
             ("**Quota** (`Q`) shows yours, **Old scratch files** (`X`) what the purge would take.",
              "**Quota** (☰ Menu) shows yours, **Old files in scratch** (☰ Menu) what the purge would take."),
             ("job window", "job view")]


def own_links(markdown):
  """slurp's links of a document (rule:R01, guides:<heading>) as the page keeps them: #rule:R01, #guides:<heading>"""
  return OWN.sub(r"](#\1:", markdown)

def keyless(text):
  """A text of the checks with the web's way to the guides where the terminal names its key (F1), and the job's view
  where it names its window"""
  return text.replace(GUIDES_KEY, GUIDES_WEB).replace("job window", "job view")

def web_words(markdown):
  """The guides as a page shows them: the web's words where the terminal's name a key or a window"""
  for terminal, web in WEB_WORDS:
    markdown = markdown.replace(terminal, web)
  return markdown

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
  panel.open_view(NAME, lambda box: GuidesView(panel, box, anchor), LABEL)
  if not made and anchor:
    panel.views[NAME][2].go(anchor)


class GuidesView:
  """The guides of a tab, as one browser shows them"""

  def __init__(self, panel, box, anchor=""):
    from nicegui import background_tasks, ui
    self.panel, self.anchor = panel, anchor
    self.headings = None # [(level, text)] once shown
    with box:
      with ui.column().classes("w-full gap-1") as self.box:
        with ui.row().classes("items-center gap-2 w-full no-wrap"):
          self.note = ui.label(ASKING).classes("text-grey-7")
          ui.space()
          help_button("GuidesScreen")
        with ui.row().classes("w-full no-wrap gap-4 items-start"):
          self.toc = ui.column().classes("gap-0 shrink-0").style("width: 16rem; max-height: 75vh; overflow: auto")
          self.toc.visible = False
          # (rendered in a thread: the HTML set as ui.markdown's own, still sanitized in the browser)
          self.doc = ui.markdown("").classes("grow min-w-0").style("max-height: 75vh; overflow: auto")
          self.doc.on("click", self.clicked, js_handler=LINK)
    background_tasks.create(self.load(), name="guides", context=panel.view.client)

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
    html, headings = await asyncio.to_thread(render, web_words(guides_markdown(answer["facts"], answer["name"])))
    if not self.box.is_deleted:
      self.show(html, headings)

  def show(self, html, headings):
    from nicegui import ui
    self.note.visible = False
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
    from nicegui import ui
    with self.box:
      ui.run_javascript(TO_HEADING.replace("ID", self.doc.html_id).replace("[I]", f"[{i}]"))

  def clicked(self, e):
    """A link: a rule (the catalogue at it), a heading here, a guide"""
    from .catalogue import open_catalogue
    kind, arg = target(e.args)
    if kind == "rule":
      open_catalogue(self.panel, arg)
    elif arg:
      self.go(arg)
