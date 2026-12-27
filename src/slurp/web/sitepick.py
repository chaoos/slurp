"""The chooser of a site's cluster in a browser (the TUI's SiteClusterScreen; slurp/sshform.py says what it shows): the
clusters of the site packs, to choose one for a new SSH connection: a search (each word must match the cluster, its
site, host or pack; jülich, juelich and julich are one), the list, how many match, and how the chosen one logs in and
what it needs on the machine slurp runs on (core.ssh_site: it looks for the commands there). As the web's lists: a
click chooses a row, Choose takes it."""

from .. import sshform as SF
from . import theme
from .help import help_corner


class SitePick:
  """The dialog of one choice: ask() -> the id of the cluster taken, None: cancelled"""

  def __init__(self, view, clusters, chosen=None):
    self.view, self.core, self.clusters, self.chosen = view, view.core, list(clusters or ()), chosen
    self.shown, self.asked = [], 0

  async def ask(self):
    from .job_actions import answer_of
    self.build()
    self.populate()
    if self.chosen in [c["id"] for c in self.shown]: # (the one chosen before)
      self.row.id = self.chosen
      self.row.follow(self.table.rows)
      self.show_info()
    self.dialog.open()
    return await answer_of(self.dialog)

  def build(self):
    from nicegui import ui
    from .chosenrow import ChosenRow
    from .job_actions import asking
    with asking() as self.dialog, ui.card().classes("w-full max-w-5xl").props('data-testid="site-pick"'):
      help_corner("SiteClusterScreen")
      ui.label(SF.SITE_TITLE).classes("text-weight-bold")
      self.search = ui.input(placeholder=SF.web_words(SF.SITE_SEARCH), on_change=lambda: self.populate()) \
        .props("dense outlined clearable " + theme.AUTOFOCUS).classes("w-full")
      columns = [{"name": key, "label": label, "field": key, "align": "left"} for key, label in SF.SITE_COLUMNS]
      columns[0]["classes"] = "text-weight-bold"
      self.table = ui.table(columns=columns, rows=[], row_key="id", pagination={"rowsPerPage": 0}) \
        .classes("w-full slurp-dialog-body slurp-dialog-fill").props('flat dense virtual-scroll hide-bottom table-style="height: 38dvh"')
      theme.sortable(self.table) # (a click on a header sorts; the order slurp gives first)
      theme.row_height(self.table, 40)
      self.count = ui.label("").classes("text-grey-7").props('data-testid="site-pick-count"')
      self.info = ui.element("div").classes("w-full q-pa-sm rounded-borders slurp-dialog-note").props('data-testid="site-pick-info"') \
        .style("border: 1px solid var(--s-line); height: 11em; overflow-y: auto")
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
        ui.space() # (Cancel at the left, the actions at the right)
        self.ok = ui.button("Choose", on_click=self.choose, color="primary").props("no-caps")
    self.row = ChosenRow(self.table, self.show_info)

  def populate(self):
    """The clusters the search finds; a new search: its first match is the one chosen"""
    search = self.search.value or ""
    self.shown = SF.site_matches(self.clusters, search)
    rows = []
    for c in self.shown:
      cells = SF.site_row(c)
      rows.append({"id": c["id"], "title": c["title"], **{key: cell for (key, _label), cell in zip(SF.SITE_COLUMNS, cells)}})
    self.table.rows = rows
    self.row.id, self.row.index = None, 0
    self.row.follow(rows)
    self.count.text = SF.site_count(len(self.shown), len(self.clusters), search)
    self.ok.set_enabled(bool(self.shown))
    self.show_info()

  def current(self):
    return next((c for c in self.shown if c["id"] == self.row.id), None)

  def show_info(self):
    """How the chosen cluster logs in and what it needs: asked of the app (it looks at the machine slurp runs on)"""
    import asyncio
    from .job_actions import show_parts
    entry = self.current()
    self.asked += 1
    if entry is None:
      show_parts(self.info, [(SF.NO_MATCH, "dim")])
      return
    asyncio.ensure_future(self.ask_info(entry["id"], self.asked))

  async def ask_info(self, site_id, asked):
    from .job_actions import show_parts
    try:
      site = await self.core.ssh_site(site_id)
    except RuntimeError as e: # (slurp is ending)
      site = {"error": str(e)}
    if asked != self.asked or self.dialog.is_deleted or self.view.client.is_deleted: # (another one is chosen meanwhile)
      return
    with self.view.client:
      show_parts(self.info, [(site["error"], "red")] if "error" in site else site["info"])
      self.info.props(f'data-site="{site_id}"')

  def choose(self):
    entry = self.current()
    if entry is not None:
      self.dialog.submit(entry["id"])


async def choose_site(view, clusters, chosen=None):
  """The chooser of a site's cluster (clusters: core.ssh_form's "sites"; chosen: the id of the one chosen before), in
  a dialog -> its id, None: cancelled"""
  return await SitePick(view, clusters, chosen).ask()
