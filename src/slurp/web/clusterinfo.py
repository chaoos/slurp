"""Health of a tab in a browser (the terminal's ClusterInfoScreen, ui/screens/clusterinfo.py; slurp/clusterinfo.py says
what it shows): a dialog with the cluster's health and why, reservations, occupancy, partitions, node topology, its
border coloured by the health (healthy, degraded, unhealthy), Reload and Close.

What it shows is the tab's one load of the overview (the app's load_overview, shared with the terminal's overview and
Health and every page): its last answer at once, asked again when it opens and by Reload (one that runs is joined),
followed from the tab's topic "overview" while it is open. A tab that is not connected: said, as the terminal's. It
only shows: Close, Esc and a click beside it close it; it goes when another view closes its tab."""

from . import pull, theme
from . import tabs as T
from .help import help_corner
from .overview import show_parts
from .busy import busy_click

BORDER = {"good": "var(--s-ok)", "warn": "var(--s-warn)", "bad": "var(--s-err)", None: "var(--s-accent)"} # (the terminal's $success, $warning, $error; else $accent)


async def open_health(panel):
  """Health of the panel's tab: its dialog (the menu's Health, the overview's Health), until it is closed; one per page"""
  from .job_actions import only_one
  with only_one(panel.view, "health") as ok:
    if ok:
      await HealthWindow(panel).show()


class HealthWindow:
  """The dialog of one tab in one page, until it is closed"""

  def __init__(self, panel):
    self.panel, self.view, self.core, self.uid = panel, panel.view, panel.view.core, panel.uid
    self.client = panel.view.client
    self.dialog = None
    self.snap = None
    self.shown_body = self.shown_level = NOT_YET
    self.asking = False

  async def show(self):
    from nicegui import ui
    from .job_actions import answer_of
    try:
      snap = await self.core.health(self.uid, reload=True) # (the last answer at once; asked again, as the terminal's at its start)
    except RuntimeError: # (slurp is ending)
      return
    if self.client.is_deleted:
      return
    if snap is None:
      T.tell(T.GONE, "warning")
      return
    with self.view.area: # (the page's: not the overview's box, which may be hidden)
      with ui.dialog() as self.dialog, ui.card().classes("gap-2").style("width: min(120ch, 98vw); max-width: 98vw; max-height: 90dvh") \
          .props('data-testid="health-window"') as self.card:
        help_corner("ClusterInfoScreen")
        self.title = ui.element("div").classes("q-pr-lg").props('data-testid="health-title"')
        with ui.scroll_area().classes("slurp-dialog-body slurp-dialog-fill").style("height: min(70dvh, 48rem)"):
          self.body = ui.column().classes("w-full gap-0").props('data-testid="health-info"')
        with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
          self.reload_button = ui.button("Reload", icon=theme.icon("reload"), on_click=busy_click(self.reload)).props('no-caps data-testid="health-reload"')
          pull.reloads(self.reload_button, self.reload, lambda: self.snap is not None and self.snap["fetching"])
          ui.button("Close", on_click=self.dialog.close).props("no-caps flat")
    ends = [self.view.hub.subscribe(self.client, self.uid, "overview", self.overview_said), T.closes_with_tab(self.view, self.uid, self.dialog)]
    try:
      self.draw(snap)
      self.dialog.open()
      await answer_of(self.dialog)
    finally:
      for end in ends:
        end()

  @property
  def closed(self):
    return self.dialog is None or self.dialog.is_deleted or not self.dialog.value or self.client.is_deleted

  async def ask(self, reload=False):
    if self.asking and not reload:
      return
    self.asking = True
    try:
      snap = await self.core.health(self.uid, reload=reload)
    except RuntimeError: # (slurp is ending)
      return
    finally:
      self.asking = False
    if snap is not None and not self.closed:
      self.draw(snap)

  def overview_said(self, _data=None):
    """The tab's load started or ended: Health asked again"""
    if not self.closed:
      from nicegui import background_tasks
      background_tasks.create(self.ask(), name="health", context=self.client)

  async def reload(self):
    """Reload: the tab's load now (not while one runs: it is joined)"""
    if self.snap is not None and self.snap["fetching"]:
      return
    await self.ask(reload=True)

  def draw(self, snap):
    from nicegui import ui
    self.snap = snap
    show_parts(self.title, [(f"Health of {snap['name']}", "bold"), *snap["title"]])
    level = snap["level"] if snap["level"] in BORDER else None
    if level != self.shown_level:
      self.shown_level = level
      self.card.style(f"border-left: 4px solid {BORDER[level]}")
      self.card.props(f'data-level="{level or ""}"')
    body = (("not_connected", snap["not_connected"]) if snap["not_connected"] else ("failed", snap["failed"]) if snap["failed"]
            else ("pending", True) if not snap["sections"] and snap["fetching"] else ("sections", snap["sections"]))
    if body == self.shown_body:
      return
    self.shown_body = body
    self.body.clear()
    with self.body:
      if body[0] == "not_connected":
        show_parts(self.line(), [(body[1], "bold yellow")])
      elif body[0] == "failed":
        show_parts(self.line(), body[1])
      elif body[0] == "pending": # (no answer yet, one is asked: where it goes, as a skeleton)
        with ui.column().classes("w-full gap-2 q-pt-sm").props('data-testid="health-pending"'):
          for width in ("30%", "70%", "60%", "30%", "80%", "50%"):
            ui.skeleton("text").style(f"width: {width}")
      elif body[1]:
        info_grid(body[1])

  def line(self):
    from nicegui import ui
    return ui.element("div").classes("w-full")


NOT_YET = object() # (what nothing was drawn with)


def info_grid(sections):
  """clusterinfo.info_sections as one grid, as the terminal's: a title row each (bold, underlined), the labels bold, a
  table in the value column with its header bold"""
  from nicegui import ui
  with ui.grid(columns="max-content 1fr").classes("gap-x-4 gap-y-0 w-full").props('data-testid="health-grid"'):
    for i, section in enumerate(sections):
      if section["title"]:
        ui.label(section["title"]).classes("text-weight-bold" + (" q-mt-md" if i else "")) \
          .classes("slurp-section").style("grid-column: 1 / -1")
      for row in section["rows"]:
        if row[0] == "row":
          show_parts(ui.element("div").classes("text-weight-bold").style("white-space: nowrap"), row[1])
          show_parts(ui.element("div").style("min-width: 0; overflow-wrap: anywhere"), row[2])
          continue
        ui.element("div")
        columns = row[1]
        with ui.element("div").style(f"display: grid; grid-template-columns: repeat({len(columns)}, max-content); column-gap: 1ch; "
                                     "overflow-x: auto").props('data-testid="health-table"'):
          for column, justify in columns:
            ui.label(column).classes("text-weight-bold" + (" text-right" if justify == "right" else ""))
          for cells in row[2]:
            for (_, justify), cell in zip(columns, cells):
              show_parts(ui.element("div").classes("text-right" if justify == "right" else ""), cell)
