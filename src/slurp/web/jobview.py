"""One job in a browser (a subtab of the tab's panel): the TUI's job window (slurp/jobview.py decides what its rows
and texts say). Loaded with the tab's connection (never remote.CURRENT, the TUI's tab), on threads, its results on this
page (web/workers.py); its own countdown to the next automatic reload, as the TUI's job window."""

import time

from .. import joblist, jobview
from ..notes import linked
from ..cluster import remote
from ..cluster.paths import is_binary
from ..state import TAIL_BYTES
from .joblist import STYLE_CLASS, with_symbol

TEXT_TAIL = TAIL_BYTES # (the end of a file shown: as the TUI's file window shows a large one)
SECTION = "text-subtitle1 text-primary text-weight-bold q-mt-sm" # (a section's title: the TUI's .section)


LINKS = ("array", "job") # (the links the web follows in M1; the categories' and the guides' come with their windows)
# a click on a link in notes: a web address in a new browser tab; any other (a path: with the file windows) nowhere.
# The page itself stays (its subtabs, its dialogs; a relative link would go to the holder, which has no such page)
NEW_TAB = """(e) => { const a = e.target.closest('a'); if (!a) return; e.preventDefault();
  if (/^https?:/i.test(a.getAttribute('href') || '')) window.open(a.href, '_blank', 'noopener'); }"""


def parts_html(parts):
  """jobview's parts as (text, classes, link target) for the page; a link the web does not follow yet: plain text,
  without its tip ("→ a click: …")"""
  out, plain = [], False
  for p in parts:
    if plain and len(p) == 2 and p[0].lstrip().startswith("→ a click"):
      plain = False
      continue
    plain = len(p) == 3 and p[2].partition(":")[0] not in LINKS
    if len(p) == 3 and not plain:
      out.append((p[0], "text-primary cursor-pointer underline", p[2]))
    else:
      out.append((p[0], "" if len(p) == 3 else STYLE_CLASS.get(p[1], ""), None))
  return out


class TextView:
  """A text of the job (a file's end, a step's fields, sacct's): read only, in a dialog over the job; made in parent
  (a box no reload of the view clears: else the dialog goes with it), gone when it is closed. Plain text: a file's end
  through Markdown and Pygments would hold every browser for seconds (on NiceGUI's loop)"""

  def __init__(self, title, parent=None):
    from nicegui import ui
    from contextlib import nullcontext
    with parent if parent is not None else nullcontext():
      with ui.dialog() as self.dialog, ui.card().classes("w-full max-w-5xl"):
        with ui.row().classes("items-center w-full no-wrap"):
          ui.label(title).classes("font-bold")
          ui.space()
          ui.button("✕", on_click=self.dialog.close).props("flat dense")
        self.note = ui.label("").classes("text-grey-7")
        self.text = ui.label("").classes("w-full q-pa-sm bg-grey-2 rounded-borders") \
          .style("white-space: pre; font-family: monospace; max-height: 70vh; overflow: auto")
    self.dialog.on_value_change(lambda e: e.value or self.dialog.is_deleted or self.dialog.delete())
    self.dialog.open()

  def show(self, text, note=""):
    if self.dialog.is_deleted: # (closed before its text came)
      return
    self.text.text = text
    self.note.text = note


class JobView:
  """A job's view in one browser"""

  def __init__(self, panel, jid, box):
    from nicegui import ui
    from .workers import PageScheduler
    self.panel, self.core, self.uid, self.jid = panel, panel.view.core, panel.uid, jid
    self.client = panel.view.client
    cluster = self.cluster()
    self.job = cluster.jobs.get(jid) if cluster is not None else None
    self.details = {"files": [], "sstat": {}, "nodes": []}
    self.loading = False
    self.generation = 0 # (of the loads: a newer one replaces the one that runs, as the TUI's exclusive load)
    self.last_refresh = time.time()
    self.outer = box # (its subtab's box: hidden while another subtab, or another tab, is shown)
    with box:
      self.box = ui.column().classes("w-full gap-2")
    self.scheduler = PageScheduler(self.client, self.box)
    from .job_actions import ActionsBar
    from .job_checks import ChecksSection
    from .job_diagnostics import DiagnosticsSection
    from .job_nodes import NodesSection
    from .job_progress import ProgressSection
    with self.box: # (the TUI's job window, in its order)
      with ui.row().classes("items-center gap-2 w-full"):
        self.reload_button = ui.button("↻ Reload", on_click=lambda: self.load(refresh_job=True)).props("no-caps dense") \
          .tooltip("the job's state, times, files and progress again")
        self.actions = ActionsBar(self) # (Cancel job, Restart job, Run array, Array, Shell…, Notes…, Categorize…)
        ui.space()
        self.countdown = ui.button("⟳", on_click=self.panel.jobs.toggle_auto_refresh).props("flat dense no-caps") \
          .tooltip("the next automatic refresh of this view (a click: automatic refreshing off, or on again)")
      self.info = ui.grid(columns="auto 1fr").classes("gap-x-6 gap-y-0 items-baseline")
      self.notes = ui.markdown("").classes("w-full q-pa-sm rounded-borders").style("border: 1px solid #ccc")
      self.notes.on("click", js_handler=NEW_TAB)
      self.checks = ChecksSection(self)
      self.diagnostics = DiagnosticsSection(self)
      self.progress = ProgressSection(self)
      ui.label("Files").classes(SECTION)
      self.files = ui.column().classes("w-full gap-0")
      ui.label("Steps").classes(SECTION)
      self.steps = ui.table(columns=[{"name": k, "label": label, "field": k, "align": "left"} for k, label in jobview.STEP_COLUMNS],
                            rows=[], row_key="key", pagination={"rowsPerPage": 0}).props("flat dense hide-bottom").classes("w-full")
      self.steps.add_slot("body-cell-state", '<q-td :props="props" :class="props.row.state_c">{{ props.value }}</q-td>')
      self.steps.on("rowClick", lambda e: self.step_opened(e.args[1] if len(e.args) > 1 else None))
      self.nodes = NodesSection(self)
      ui.timer(1.0, self.tick) # (in its box: it ends with the subtab)
    self.sections = [self.actions, self.checks, self.diagnostics, self.progress, self.nodes]
    if self.job is not None:
      self.show_job()
      self.load()
    else:
      self.info.clear()
      with self.info:
        ui.label(f"job {jid} is not in the job list (any more: its 'finished since' may be too short)").classes("text-amber-9")

  def cluster(self):
    return self.core.cluster(self.uid)

  def connection(self):
    """The connection of the tab this view shows (None: this machine); the work waits for it while it is not ready"""
    cluster = self.cluster()
    return cluster.connection if cluster is not None and cluster.destination else None

  # ---- loading (the TUI's load: the job asked again, then its details)
  def load(self, refresh_job=False):
    """The job again (refresh_job: also its state, times, …) and its details; a load that runs is replaced (it may
    have started before a change, e.g. a cancel, that this one is to show)"""
    if self.job is None:
      return
    cluster = self.cluster()
    if cluster is None or cluster.destination and cluster.connection is None:
      return
    from ..cluster.details import load_details
    from ..cluster.jobs import annotate, load_jobs
    job = self.job
    if self.loading:
      self.scheduler.cancel_group("details")
    self.generation += 1
    generation = self.generation
    self.loading = True
    self.reload_button.text, self.reload_button.enabled = "Reloading …", False
    def work():
      j = job
      if refresh_job:
        jobs = annotate(load_jobs(None, jids=[j.jid]))
        j = next((x for x in jobs if x.jid == j.jid), j)
      return j, load_details(j)
    def done(result):
      if generation != self.generation: # (replaced by a newer load)
        return
      self.loading = False
      self.reload_button.text, self.reload_button.enabled = "↻ Reload", True
      self.last_refresh = time.time()
      if result is None:
        return
      self.job, self.details = result
      self.job.progress = self.details.get("progress")
      self.show_job()
    remote.in_background(self.scheduler, work, done, group="details", name="load", connection=self.connection())

  def tick(self):
    """Each second: the countdown to the automatic reload (counted from this view's last reload), the reload when due;
    the sections' own (the progress' age, the memory watch)"""
    if not (self.outer.visible and self.panel.box.visible):
      return
    for section in self.sections:
      section.tick()
    on, every = joblist.auto_refresh(), joblist.refresh_seconds()
    now = time.time()
    if on and not self.loading and self.last_refresh + every - now <= 0:
      self.last_refresh = now
      self.load(refresh_job=True)
    self.countdown.text = joblist.countdown(on, every, self.last_refresh, now, None)

  # ---- what it shows
  def show_job(self):
    from nicegui import ui
    job = self.job
    cluster = self.cluster()
    store = cluster.categories if cluster is not None else None
    category = store.category_of(job.jid) if store else ""
    cancelled = store.cancel_reason_of(job.jid) if store else None
    self.info.clear()
    with self.info:
      for key, value in jobview.details_rows(job, category, cancelled):
        if key == "State" and isinstance(value, list) and value: # (with its symbol in front, as everywhere in the TUI)
          value = [(with_symbol(value[0][0]), *value[0][1:]), *value[1:]]
        ui.label(key).classes("text-weight-bold")
        if isinstance(value, list):
          with ui.row().classes("gap-0 items-baseline"):
            for text, classes, target in parts_html(value):
              label = ui.label(text).classes(classes).style("white-space: pre")
              if target is not None:
                label.on("click", lambda _, t=target: self.link(t))
        else:
          ui.label(value).style("white-space: pre-wrap")
    notes = store.job_notes_of(job.jid) if store else ""
    self.notes.content = linked(notes) if notes else "" # (its web addresses as links; paths: with the file windows)
    self.notes.visible = bool(notes)
    self.show_files()
    self.steps.rows = [dict(r, state=with_symbol(r["state"]) if r.get("state") else r.get("state"),
                            state_c=STYLE_CLASS.get(joblist.state_style(r["state"]), "") if r.get("state") else "")
                       for r in jobview.step_rows(job, self.details["sstat"])]
    for section in self.sections: # (each shows what it has of the job, as the TUI's show_job does)
      section.update()

  def show_files(self):
    from nicegui import ui
    self.files.clear()
    with self.files:
      if not self.details["files"]:
        ui.label("loading ...").classes("text-grey-6")
      for e in self.details["files"]:
        entry = jobview.file_entry(e, self.job)
        with ui.row().classes("gap-2 items-baseline no-wrap" + (" cursor-pointer" if entry["openable"] else "")) as row:
          ui.label(f"{entry['kind']:<10}").classes("text-weight-bold").style("white-space: pre; font-family: monospace")
          ui.label(entry["label"]).classes("" if entry["openable"] else "text-grey-6")
          if entry["note"]:
            ui.label(entry["note"]).classes("text-grey-6")
          if entry["error"]:
            ui.label("!").classes("text-red-8 text-weight-bold")
        if entry["openable"]:
          row.on("click", lambda _, e=e: self.open_entry(e))

  def link(self, target):
    """A click on a link of the details: the array, the job a kept reason names (its view; an array's: the array's)"""
    from nicegui import ui
    from ..cancel import find_job
    kind, _, arg = target.partition(":")
    if kind == "array":
      self.panel.open_array(self.jid.partition("_")[0])
    elif kind == "job":
      cluster = self.cluster()
      found = find_job(cluster.jobs, arg) if cluster is not None else None
      if found is None:
        ui.notify(f"job {arg} is not in the job list (any more: its 'finished since' may be too short)", type="warning",
                  caption=cluster.name if cluster is not None else None)
      elif found[0] == "array":
        self.panel.open_array(arg)
      else:
        self.panel.open_job(found[1].jid)

  # ---- the texts of the job (read only; the file windows are M2's)
  def open_entry(self, e):
    from ..cluster.details import sacct_all
    job = self.job
    view = TextView(f"{job.jid} · {e.label}", self.box)
    if e.kind == "sacct":
      view.show("", "loading …")
      remote.in_background(self.scheduler, lambda: sacct_all(job), lambda text: view.show(text or "", ""), group="sacct",
                           name="sacct", connection=self.connection())
    elif e.path:
      path = e.path
      def work():
        if remote.fs_isdir(path): # (its window comes with Files: its entries, as text)
          from ..cluster.listing import listing
          _, entries = listing(path)
          names = sorted(x["name"] + ("/" if x["dir"] else "") for x in entries)
          return "dir", 0, len(names), "\n".join(names)
        if is_binary(path):
          return "binary", 0, 0, ""
        size = remote.fs_getsize(path)
        start = max(0, size - TEXT_TAIL)
        return "file", start, size, remote.fs_read(path, start, TEXT_TAIL).decode("utf-8", errors="replace")
      def done(result):
        if result is None:
          view.show("", "cannot be read")
          return
        what, start, size, text = result
        if what == "binary":
          view.show("", f"{path} is a binary file")
        elif what == "dir":
          view.show(text, f"{path} · {size} entries (its window, with sizes and opening them, comes with Files)")
        else:
          view.show(text, f"{path} · its end: the last {size - start} of {size} bytes" if start else path)
      view.show("", "reading …")
      remote.in_background(self.scheduler, work, done, group="file", name="reading the file", connection=self.connection())
    elif e.text is not None:
      view.show(e.text, e.note)

  def step_opened(self, row):
    step = next((s for s in self.job.steps if row and s["JobID"] == row.get("key")), None)
    if step:
      TextView(f"{self.job.jid} · step {step['JobID']}", self.box).show(jobview.step_text(step))
