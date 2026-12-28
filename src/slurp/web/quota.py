"""Quota of a tab in a browser (the terminal's QuotaScreen, ui/screens/storage.py; slurp/storageview.py says what it
shows): a dialog with the user's and the user's groups' quotas on the cluster's filesystems (lfs quota per Lustre mount,
quota, the site's own command), how full each is as a bar, the storage directories and what failed; Reload and Close.

It is the page's own ask (core.quota: in a worker bound to the tab's connection), made when it opens and by Reload,
aborted when it closes or its page goes (core.quota_stop). It only shows: Close, Esc and a click beside it close it;
it goes when another view closes its tab."""

import html

from . import pull, theme
from .. import storageview as SV
from . import tabs as T
from .help import help_corner
from .overview import show_parts
from .busy import busy_click

BAR = {"red": "red-8", "yellow": "amber-8", "green": "green-8"} # (a usage's level -> the bar's colour)


async def open_quota(panel):
  """Quota of the panel's tab: its dialog (the menu's Quota, the overview's Quota), until it is closed; one per page"""
  from .job_actions import only_one
  with only_one(panel.view, "quota") as ok:
    if ok:
      await QuotaWindow(panel).show()


class QuotaWindow:
  """The dialog of one tab in one page, until it is closed"""

  def __init__(self, panel):
    self.panel, self.view, self.core, self.uid = panel, panel.view, panel.view.core, panel.uid
    self.client = panel.view.client
    self.viewer = (self.client.id, "quota")
    self.name = self.view.rows.get(self.uid, {}).get("name", "")
    self.dialog = None
    self.fetching = False
    self.done_title = "" # the title of the last answer (its time)

  async def show(self):
    from nicegui import background_tasks, ui
    from .hub import when_gone
    from .job_actions import answer_of
    if self.uid not in self.view.rows:
      T.tell(T.GONE, "warning")
      return
    with self.view.area: # (the page's: not the overview's box, which may be hidden)
      with ui.dialog() as self.dialog, ui.card().classes("gap-2").style("width: min(130ch, 98vw); max-width: 98vw; max-height: 85dvh") \
          .props('data-testid="quota-window"'):
        help_corner("QuotaScreen")
        self.title = ui.label("").classes("text-weight-bold q-pr-lg").props('data-testid="quota-title"')
        with ui.scroll_area().classes("slurp-dialog-body slurp-dialog-fill").style("height: min(60dvh, 40rem)"):
          self.body = ui.column().classes("w-full gap-1").props('data-testid="quota-info"')
        with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
          reload = ui.button("Reload", icon=theme.icon("reload"), on_click=busy_click(self.reload)).props('no-caps data-testid="quota-reload"')
          pull.reloads(reload, self.reload, lambda: self.fetching)
          ui.button("Close", on_click=self.dialog.close).props("no-caps flat")
    ends = [T.closes_with_tab(self.view, self.uid, self.dialog),
            when_gone(self.client, lambda: background_tasks.create(self.stop(), name="quota gone"))]
    try:
      self.dialog.open()
      background_tasks.create(self.reload(), name="quota", context=self.client)
      await answer_of(self.dialog)
    finally:
      for end in ends:
        end()
      await self.stop()

  @property
  def closed(self):
    return self.dialog is None or self.dialog.is_deleted or not self.dialog.value or self.client.is_deleted

  async def stop(self):
    """Its ask aborted (it closed, its page went)"""
    try:
      await self.core.quota_stop(self.viewer)
    except RuntimeError: # (slurp is ending)
      pass

  def set_title(self):
    title = SV.quota_title(self.name, True, None) if self.fetching else self.done_title or SV.quota_title(self.name, False, None)
    self.title.text = title

  async def reload(self):
    """Reload (and at the start): the quotas asked in the background (not while an ask runs)"""
    if self.fetching or self.closed:
      return
    self.fetching = True
    self.set_title()
    shown = bool(self.done_title) # (an answer is shown: it stays, dimmed, until the new one is there)
    if shown:
      self.body.classes("slurp-busy")
    else:
      self.show_body([[(SV.QUOTA_ASKING, "dim")]])
    try:
      answer = await self.core.quota(self.uid, self.viewer)
    except RuntimeError: # (slurp is ending)
      return
    finally:
      self.fetching = False
      if not self.body.is_deleted:
        self.body.classes(remove="slurp-busy")
    if self.closed:
      return
    if answer is None: # (its tab is closed: the dialog goes with it)
      self.dialog.close()
      return
    if "rows" in answer:
      self.done_title = answer["title"]
    self.set_title()
    if "not_connected" in answer:
      self.show_body([[(answer["not_connected"], "bold yellow")]])
    elif "error" in answer:
      self.show_body([[(answer["error"], "red")]])
    elif "rows" in answer:
      self.show_body(answer["notes"], answer)

  def show_body(self, notes, answer=None):
    """The table of an answer (none: no table), then the notes (each parts)"""
    from nicegui import ui
    self.body.clear()
    with self.body:
      if answer is not None and answer["rows"]:
        quota_table(answer["columns"], answer["rows"])
      after_output = False
      for parts in notes:
        if after_output and len(parts) == 1: # (the site's command's output, as it printed it: its columns line up)
          ui.html(f"<pre class='slurp-output'>{html.escape(parts[0][0].rstrip())}</pre>", sanitize=False) \
            .classes("w-full").props('data-testid="quota-output"')
        else:
          show_parts(ui.element("div").classes("w-full").style("overflow-wrap: anywhere"), parts)
        after_output = SV.is_output_title(parts)
      if answer is not None and answer.get("space"): # (the space of the storage directories' filesystems: always)
        with ui.row().classes("items-baseline gap-2 q-mt-md"):
          ui.label(SV.SPACE_TITLE).classes("text-weight-bold")
          ui.label(SV.SPACE_NOTE).classes("text-caption").style("opacity: 0.75")
        space_table(answer["space_columns"], answer["space"])


def quota_table(columns, rows):
  """The rows of storageview.quota_rows in a grid of its columns: a usage as a bar coloured by how full, then its share"""
  from nicegui import ui
  right = [justify == "right" for _, justify in columns]
  # (a long path of a filesystem wraps, as the terminal's table: the bars stay in sight)
  with ui.element("div").style(f"display: grid; grid-template-columns: minmax(10ch, 36ch) repeat({len(columns) - 1}, max-content); column-gap: 1.5ch; "
                               "align-items: center; max-width: 100%; overflow-x: auto").props('data-testid="quota-table"'):
    for (column, _), r in zip(columns, right):
      ui.label(column).classes("text-weight-bold" + (" text-right" if r else ""))
    for row in rows:
      cells = [row["filesystem"], row["of"], row["space_used"], row["space_limit"], ("bar", row["space"]), ("share", row["space"]),
               row["files_used"], row["files_limit"], ("bar", row["files"]), ("share", row["files"])]
      for cell, r in zip(cells, right):
        if isinstance(cell, tuple) and cell[0] == "bar":
          box = ui.element("div").style("width: 16ch")
          if cell[1] is not None:
            with box:
              ui.linear_progress(min(cell[1][0], 1.0), show_value=False, size="10px", color=BAR.get(cell[1][1], "primary")) \
                .props(f'data-testid="quota-bar" data-level="{cell[1][1]}"')
        elif isinstance(cell, tuple) and cell[0] == "share":
          show_parts(ui.element("div").classes("text-right"), SV.usage_parts(cell[1]))
        else:
          wrap = "overflow-wrap: anywhere" if isinstance(cell, list) else "white-space: nowrap" # (the filesystem: parts)
          show_parts(ui.element("div").classes("text-right" if r else "").style(wrap), cell if isinstance(cell, list) else [(cell, "")])


def space_table(columns, rows):
  """The rows of storageview.space_rows (df) in a grid of its columns: how full as a bar, then its share"""
  from nicegui import ui
  right = [justify == "right" for _, justify in columns]
  with ui.element("div").style(f"display: grid; grid-template-columns: minmax(10ch, 36ch) repeat({len(columns) - 1}, max-content); column-gap: 1.5ch; "
                               "align-items: center; max-width: 100%; overflow-x: auto").props('data-testid="quota-space"'):
    for (column, _), r in zip(columns, right):
      ui.label(column).classes("text-weight-bold" + (" text-right" if r else ""))
    for row in rows:
      for cell, r in zip([row["filesystem"], row["of"], row["size"], row["used"], row["free"]], right):
        ui.label(cell).classes("text-right" if r else "").style("overflow-wrap: anywhere" if not r else "white-space: nowrap")
      box = ui.element("div").style("width: 16ch")
      if row["space"] is not None:
        with box:
          ui.linear_progress(min(row["space"][0], 1.0), show_value=False, size="10px", color=BAR.get(row["space"][1], "primary")) \
            .props(f'data-testid="quota-bar" data-level="{row["space"][1]}"')
      show_parts(ui.element("div").classes("text-right"), SV.usage_parts(row["space"]))
