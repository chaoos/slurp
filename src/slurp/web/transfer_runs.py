"""The runs of a transfer in a browser (the TUI's TransferRunsScreen and TransferRunScreen; slurp/transferview.py
decides what they say): the list, the last run first, and one run (when and how long, how it ended, what it copied,
where it ran, rsync's statistics, its errors, its events). Both show inside the transfer's subtab, in place of its
details: ← Back returns (a run: to the list; the list: to the transfer), as the directory view's Back (the terminal:
windows over the transfer's, Esc goes back)."""

from . import pull, theme
from .. import transferview as TV
from .joblist import STYLE_CLASS
from .help import help_button
from .busy import busy_click

RESULT_CELL = '<q-td :props="props" :class="props.row.result_c">{{ props.value }}</q-td>'


class RunsView:
  """The runs of the transfer of a TransferView (owner), in box (shown in place of the details: owner.show_mode)"""

  def __init__(self, owner, box):
    from nicegui import ui
    from .transferview import RUNS_HINT, SECTION, TEXT
    self.owner, self.box = owner, box
    self.started = None # the run shown (its start), None: none
    self.drawn = {}
    self.hint = RUNS_HINT
    with box:
      pull.without_button(owner.reload) # (its button is with the details, which are not shown then)
      with ui.column().classes("w-full gap-1") as self.list_box:
        with ui.row().classes("items-center gap-2 w-full slurp-bar"):
          ui.button("← Back", on_click=lambda: owner.show_mode("details")).props("no-caps dense flat").tooltip("back to the transfer")
          self.title = ui.element("div").classes("slurp-under").props('data-testid="runs-title"')
          help_button("TransferRunsScreen")
        columns = [{"name": key, "label": label, "field": key, "align": "left"} for key, label in TV.RUN_COLUMNS]
        self.table = ui.table(columns=theme.row_classes(columns, "n", "result", last=("message",), labels=("started", "ended", "took", "bytes", "files", "rate", "how", "where")),
                              rows=[], row_key="key", pagination={"rowsPerPage": 0}).props("flat dense hide-bottom").classes("w-full cursor-pointer slurp-rows")
        theme.sortable(self.table) # (a click on a header sorts; the order slurp gives first)
        self.table.add_slot("body-cell-result", RESULT_CELL)
        self.table.on("rowClick", lambda e: self.open_run(e.args[1]["key"]) if len(e.args) > 1 and e.args[1] else None, [[], ["key"], None])
      with ui.column().classes("w-full gap-1") as self.run_box:
        with ui.row().classes("items-center gap-2 w-full slurp-bar"):
          ui.button("← Back", on_click=lambda: owner.show_mode("runs")).props("no-caps dense flat").tooltip("back to its runs")
          self.head = ui.element("div").classes("slurp-under").props('data-testid="run-head"')
          help_button("TransferRunScreen")
        with ui.row():
          self.job = ui.button("Its job", icon=theme.icon("jobs"), on_click=busy_click(self.open_job)).props("no-caps dense outline").classes("q-px-sm") \
            .tooltip(TV.tip("run-job"))
        self.facts = ui.grid(columns="auto 1fr").classes("gap-x-6 gap-y-0 items-baseline slurp-facts")
        self.stats_title = ui.label("rsync's statistics").classes(SECTION)
        self.stats = ui.grid(columns="auto 1fr").classes("gap-x-6 gap-y-0 items-baseline slurp-facts")
        self.no_stats = ui.label(TV.NO_STATS).classes("text-grey-6")
        self.errors_title = ui.label("Errors").classes(SECTION)
        self.errors = ui.label("").classes("text-amber-9").style(TEXT)
        self.events_title = ui.label("Events").classes(SECTION)
        self.events = ui.label("").classes("text-grey-6").style(TEXT)

  def show(self, mode):
    """Which of them the subtab shows ("details": neither)"""
    self.list_box.visible = mode == "runs"
    self.run_box.visible = mode == "run"

  def open(self):
    """The list of its runs, in place of the details"""
    self.owner.show_mode("runs")
    self.refresh(self.owner.transfer())

  def open_run(self, key):
    """A click on a run: its details, in place of the list"""
    try:
      self.started = float(key)
    except (TypeError, ValueError):
      return
    self.owner.show_mode("run")
    self.refresh(self.owner.transfer())

  async def open_job(self):
    r = TV.run_of(self.owner.transfer(), self.started)
    if r is not None and r.get("job"):
      await self.owner.open_job(r["job"])

  def refresh(self, t):
    """Drawn again from the transfer's copy (None: it is gone); only the one of the two that is shown"""
    if self.box.is_deleted:
      return
    put = self.owner.put
    if self.owner.mode == "runs":
      if t is None:
        put(self.title, [(TV.DELETED, "dim")])
        return
      put(self.title, TV.runs_title(t, self.hint))
      rows = [{**row, "result": row["result"][0], "result_c": STYLE_CLASS.get(row["result"][1], "")} for row in TV.run_rows(t)]
      if rows != self.drawn.get("rows"): # (sent only when a run came)
        self.table.rows = self.drawn["rows"] = rows
    elif self.owner.mode == "run":
      r = TV.run_of(t, self.started)
      shown = r is not None
      for element in (self.facts, self.stats_title, self.events_title, self.events):
        element.visible = shown
      if not shown: # (also when the transfer was deleted, or 50 newer runs pushed it out)
        put(self.head, [(TV.RUN_GONE, "dim")])
        self.job.visible = self.stats.visible = self.no_stats.visible = self.errors_title.visible = self.errors.visible = False
        return
      put(self.head, TV.run_head(t, r))
      self.job.visible = bool(r.get("job"))
      self.grid(self.facts, [(label, value, STYLE_CLASS.get(style, "")) for label, value, style in TV.run_facts(r)], "text-weight-bold")
      stats = TV.run_stats(r) if r.get("stats") else None
      self.stats.visible, self.no_stats.visible = stats is not None, stats is None
      self.grid(self.stats, [(label, value, "") for label, value in stats or []], "text-grey-6")
      errors = TV.run_errors(r)
      self.errors_title.visible = self.errors.visible = bool(errors)
      self.owner.say(self.errors, errors)
      self.owner.say(self.events, TV.run_events(r) or "none")

  def grid(self, grid, rows, label_class):
    """Rows of a label and a value, drawn again only when they changed"""
    from nicegui import ui
    if self.drawn.get(grid.id) == rows:
      return
    self.drawn[grid.id] = rows
    grid.clear()
    with grid:
      for label, value, classes in rows:
        ui.label(label).classes(label_class)
        ui.label(value).classes(classes).style("white-space: pre-wrap; word-break: break-word")
