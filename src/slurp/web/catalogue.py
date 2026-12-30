"""The rule catalogue in a browser (the terminal's RuleCatalogueScreen, ui/screens/checks.py): every rule, the ones
that do not apply on the tab's cluster greyed out (also in the contents beside it), the search (only the rules with all
its words; a single match: there), opened at a rule, in a subtab of the tab (one per tab). Opened from the ☰ menu, the
help, a finding of a job's or a script's checks, the guides.

The catalogue in parts, one per heading (checks.engine.rules_sections), rendered in a thread and sanitized in the
browser (ui.markdown's); its links as the guides' (web/guides.py): a rule here, a web address in a new browser tab.
The tab's facts (which software stacks it has) come from the app (core.tab_facts): until they are known every rule
shows as active, as the terminal's."""

import asyncio
import re
from functools import lru_cache

from ..checks import engine as checks
from ..state import log
from . import panes, pull
from .guides import LINK, keyless, own_links, target
from .help import help_button
from .viewbox import FILL

NAME = "rules" # (its subtab's, one per tab)
LABEL = "Rule catalogue" # (the terminal's subtab: its title; its icon: the subtab's)
TITLE = "Rule catalogue"
SEARCH = "search the rules: words, an id (E01), a severity …" # (the terminal's, without its keys: / and Esc clears)
INACTIVE = "opacity: 0.45" # (the terminal's text-opacity 45%)
SEARCHED = re.compile(r"^\*\*(Search:\*\* .*)$", re.M) # (the introduction's line of a search: how many rules match)


def web_markdown(text):
  """A part of the catalogue as a page shows it: slurp's links kept, the web's words where the terminal names a key"""
  return own_links(keyless(text))

@lru_cache(maxsize=512)
def section_html(markdown):
  """(a thread) A part of the catalogue as HTML, as ui.markdown makes it"""
  from .markdownview import render
  return render(web_markdown(markdown))[0]

def heading(markdown):
  """(level, text) of a part's heading"""
  line = markdown.split("\n", 1)[0]
  level = len(line) - len(line.lstrip("#"))
  return level, line.lstrip("#").strip()


def open_catalogue(panel, rule_id=""):
  """The catalogue of the panel's tab at a rule ("" the top): its subtab (one per tab; open already: shown and moved
  to the rule)"""
  if panel.view.core.cluster(panel.uid) is None:
    return
  made = NAME not in panel.views
  panel.open_view(NAME, lambda box: CatalogueView(panel, box, rule_id), LABEL, icon="rules")
  if not made:
    panel.views[NAME][2].show_rule(rule_id)


class CatalogueView:
  """The rule catalogue of a tab, as one browser shows it"""

  def __init__(self, panel, box, rule_id=""):
    from nicegui import background_tasks, ui
    self.panel, self.rule_id = panel, rule_id if rule_id in checks.RULES else ""
    cluster = panel.view.core.cluster(panel.uid)
    self.where = (cluster.destination or "Local") if cluster is not None else "" # (the name its facts are kept under)
    self.facts = None
    self.query = ""
    self.anchor = self.rule_id # (the rule to show once drawn)
    self.last = None # (the part gone to last)
    self.other = False # (another search than the one drawn, with more than one match or none: from the top)
    self.parts = {} # a part's id (a rule's, a category's, "" the top) -> its ui.markdown
    self.drawn = 0 # (the draw shown: a newer one replaces one that is still rendered)
    self.shown = 0 # (the last draw that ended: its number, as drawn counted it when it began)
    self.panes = panes.Panes() # (a phone shows the contents first, then what one taps)
    with box:
      with ui.column().classes(f"w-full gap-1 {FILL}") as self.box:
        pull.without_button(lambda: self.load(again=True), lambda: not self.first.done())
        with ui.row().classes("items-center gap-2 w-full no-wrap slurp-bar"):
          self.panes.contents()
          self.title = ui.label(self.title_text()).classes("text-weight-bold")
          self.search = ui.input(placeholder=SEARCH, on_change=lambda e: self.searched(e.value)) \
            .props('dense clearable debounce=300 data-testid="rules-search"').classes("grow slurp-under")
          self.search.on("keydown.enter", lambda: self.searched(self.search.value, go=True))
          self.search.on("keydown.esc", lambda: self.search.set_value(""))
          help_button("RuleCatalogueScreen")
        # (how many rules the search shows: said at the top of the document, which a phone does not show beside the list)
        self.note = ui.label("").classes(f"text-grey-7 slurp-narrow {panes.NOTE}")
        self.note.visible = False
        with self.panes.row():
          self.toc = ui.column().classes(f"gap-0 shrink-0 {panes.LIST}").style("width: 18rem; max-height: 75dvh; overflow: auto")
          self.doc = ui.column().classes(f"grow min-w-0 gap-0 no-wrap {panes.DOC}").style("max-height: 75dvh; overflow: auto")
          self.doc.on("click", self.clicked, js_handler=LINK)
    self.first = background_tasks.create(self.load(), name="rule catalogue", context=panel.view.client)

  def title_text(self):
    return TITLE + (f" › {self.rule_id}" if self.rule_id else "")

  async def load(self, again=False):
    """At once without the facts of the tab, then with them (asked once, when the app keeps none); again: pulled down
    (web/pull.py), with the facts as they are known now"""
    draw = asyncio.create_task(self.draw())
    try:
      answer = await self.panel.view.core.tab_facts(self.panel.uid)
    except Exception as e: # (slurp ends)
      log.debug(f"the rule catalogue: no facts: {e!r}")
      answer = None
    await draw
    if answer is None or answer["facts"] is None or self.box.is_deleted:
      return
    self.facts, self.where = answer["facts"], answer["where"]
    await self.draw(back=not again) # (at the rule again, as the terminal's)

  async def draw(self, back=False):
    """The catalogue as the search and the facts have it, then at the rule asked for (anchor), or (back) at the part one
    went to last, if one is there still"""
    from nicegui import ui
    self.drawn += 1
    seq = self.drawn
    sections = checks.rules_sections(self.facts, self.where, self.query)
    html = await asyncio.to_thread(lambda: [section_html(s["markdown"]) for s in sections])
    if seq != self.drawn or self.box.is_deleted: # (a newer one, or the subtab or the page gone)
      return
    self.doc.clear()
    self.toc.clear()
    self.parts = {}
    for s, part_html in zip(sections, html):
      with self.doc:
        part = ui.markdown("").classes("w-full")
        part._props["innerHTML"] = part_html # (rendered in a thread: ui.markdown's prop, still sanitized in the browser)
        if s["inactive"]:
          part.style(INACTIVE)
      self.parts.setdefault(s["id"], part)
      if not s["id"]: # (its introduction, over the rules; a phone, which shows the contents alone, has an entry for it)
        found = SEARCHED.search(s["markdown"])
        self.note.text, self.note.visible = found.group(1).replace("**", "") if found else "", found is not None
        with self.toc:
          ui.label(TITLE).classes("cursor-pointer text-primary slurp-narrow").on("click", lambda: self.go(""))
        continue
      level, text = heading(s["markdown"])
      with self.toc:
        entry = ui.label(text).classes("cursor-pointer " + ("text-grey-6 italic" if s["inactive"] else "text-primary")) \
          .style(f"padding-left: {max(level - 2, 0)}em")
        entry.on("click", lambda _, key=s["id"]: self.go(key))
    (anchor, self.anchor), (other, self.other) = (self.anchor, ""), (self.other, False)
    if anchor:
      self.go(anchor)
    elif other:
      self.last = None
      self.panes.to_top()
    elif back and self.last in self.parts:
      self.scroll_to(self.parts[self.last], back=True)
    self.shown = seq

  def go(self, key):
    """To a part: a rule, a category, "" the top"""
    part = self.parts.get(key)
    if part is not None:
      self.last = key
      self.scroll_to(part)

  def scroll_to(self, part, back=False):
    self.panes.to_element(part, back)

  def searched(self, text, go=False):
    """The search changed (as typed, or Enter: go): only the rules that match it, a single match shown, else from the top
    (the terminal's)"""
    from nicegui import background_tasks
    text = text or ""
    matches = checks.rules_search(text)
    single = matches[0] if len(matches) == 1 else ""
    if text == self.query:
      if go and single:
        self.go(single)
      return
    self.query, self.anchor, self.other = text, single, not single
    background_tasks.create(self.draw(), name="rule catalogue", context=self.panel.view.client)

  def show_rule(self, rule_id):
    """Opened again, at a rule: one the search hides shows all of them again, at that rule"""
    from nicegui import background_tasks
    self.rule_id = rule_id if rule_id in checks.RULES else ""
    self.title.text = self.title_text()
    if not self.rule_id:
      return
    if self.query.strip() and not checks.rule_matches(checks.RULES[self.rule_id], self.query):
      self.query, self.anchor, self.other = "", self.rule_id, False
      self.search.set_value("") # (its on_change: the same, already done)
      background_tasks.create(self.draw(), name="rule catalogue", context=self.panel.view.client)
    elif self.anchor or not self.parts: # (not drawn yet: there once it is)
      self.anchor = self.rule_id
    else:
      self.go(self.rule_id)

  def clicked(self, e):
    """A link: a rule (here), a guide (the guides there)"""
    from .guides import open_guides
    kind, arg = target(e.args)
    if kind == "rule":
      self.show_rule(arg)
    elif kind == "guides":
      open_guides(self.panel, arg)
