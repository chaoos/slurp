"""One job in a browser (a subtab of the tab's panel): the TUI's job window (slurp/jobview.py decides what its rows
and texts say). Loaded with the tab's connection (never remote.CURRENT, the TUI's tab), on threads, its results on this
page (web/workers.py); its own countdown to the next automatic reload, as the TUI's job window."""

import time

from . import pull, theme
from .. import joblist, jobview
from ..notes import candidates, linked
from ..cluster import remote
from ..cluster.paths import job_vars, resolve_path
from .away import away
from .joblist import STYLE_CLASS, badge, state_part
from .help import help_button
from .toast import toast

SECTION = "text-subtitle1 text-primary text-weight-bold q-mt-sm" # (a section's title: the TUI's .section)


CANCEL_CELL = ('<q-td :props="props"><q-btn v-if="props.row.cancel" flat dense no-caps size="sm" color="negative" label="Cancel" '
               ':icon="props.row.cancel_i" :aria-label="\'Cancel step \' + props.row.step" '
               '@click.stop="$parent.$parent.$emit(\'cancel\', props.row.key)"><q-tooltip>this step only (asks first)</q-tooltip></q-btn></q-td>')

LINKS = ("array", "job", "category", "guides") # (the links the web follows)
# a click on a link in notes: a web address in a new browser tab; any other (a path) to slurp, which opens it. The page
# itself stays (its subtabs, its dialogs; a relative link would go to the holder, which has no such page)
NEW_TAB = """(e) => { const a = e.target.closest('a'); if (!a) return; e.preventDefault(); const href = a.getAttribute('href') || '';
  if (/^https?:/i.test(href)) window.open(a.href, '_blank', 'noopener'); else if (href) emit(href); }"""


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


def open_asked_job(panel, jid, title=None):
  """A job's view in the panel's tab, also when the job is not in the tab's list as it was loaded (a transfer's job:
  just submitted, or the list is not loaded yet): Slurm is asked for the job itself, in a worker with the tab's
  connection, as the TUI's open_transfer_job; a job Slurm does not know (any more): said so (title: the caption,
  the transfer's name)"""
  from .. import transferview as TV
  from ..cluster.jobs import annotate, load_jobs
  from .files import connection, reachable, scheduler
  from .job_actions import tell
  cluster = panel.view.core.cluster(panel.uid)
  if cluster is None:
    return
  if f"job {jid}" in panel.views or (cluster.loaded and cluster.jobs.get(jid) is not None):
    panel.open_job(jid)
    return
  if not reachable(panel):
    return
  def loaded(jobs):
    found = next((j for j in jobs or [] if j.jid == jid), None)
    if found is None:
      tell(TV.job_unknown(jid, cluster.name), "warning", title)
    elif not panel.box.is_deleted:
      panel.open_view(f"job {jid}", lambda box: JobView(panel, jid, box, job=found))
  remote.in_background(scheduler(panel), lambda: annotate(load_jobs(None, jids=[jid])), loaded, group="transfer-job", name=f"job {jid}",
                       connection=connection(panel))


class JobView:
  """A job's view in one browser. job: the job, where it is not in the tab's list (open_asked_job)"""

  def __init__(self, panel, jid, box, job=None):
    from nicegui import ui
    from .workers import PageScheduler
    self.panel, self.core, self.uid, self.jid = panel, panel.view.core, panel.uid, jid
    self.client = panel.view.client
    cluster = self.cluster()
    self.job = (cluster.jobs.get(jid) if cluster is not None else None) or job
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
      with ui.row().classes("items-center gap-2 w-full slurp-job-bar"):
        self.reload_button = ui.button("Reload", icon=theme.icon("reload"), on_click=self.reload).props("no-caps dense").classes("slurp-reload") \
          .tooltip("the job's state, times, files and progress again")
        pull.reloads(self.reload_button, self.reload, lambda: self.scheduler.running("details"))
        self.actions = ActionsBar(self) # (Cancel job, Restart job, Run array, Array, Shell…, Notes…, Categorize…)
        ui.space()
        self.countdown = ui.button("", icon=theme.icon("reload"), on_click=self.panel.jobs.toggle_auto_refresh).props("flat dense no-caps").classes("slurp-countdown") \
          .tooltip("the next automatic refresh of this view (a click: automatic refreshing off, or on again)")
        help_button("JobScreen")
      self.info = ui.grid(columns="auto 1fr").classes("gap-x-6 gap-y-0 items-baseline slurp-facts")
      self.notes = ui.markdown("").classes("w-full q-pa-sm rounded-borders").style("border: 1px solid var(--s-line)")
      self.notes.on("click", self.note_link, js_handler=NEW_TAB)
      self.notes_shown = None # (the notes shown, their paths looked up for them)
      self.checks = ChecksSection(self)
      self.diagnostics = DiagnosticsSection(self)
      self.progress = ProgressSection(self)
      ui.label("Files").classes(SECTION)
      self.files = ui.column().classes("w-full gap-0")
      ui.label("Steps").classes(SECTION)
      columns = [{"name": k, "label": label, "field": k, "align": "left"} for k, label in jobview.STEP_COLUMNS]
      state = next(i for i, c in enumerate(columns) if c["name"] == "state")
      columns.insert(state + 1, {"name": "cancel", "label": "", "field": "cancel", "align": "left"}) # (a button, while it runs)
      columns = theme.row_classes(columns, "name", "state", act="cancel", more=("exit", "tasks", "nodes", "total"), last=("cmd",), labels=("maxrss",))
      self.steps = ui.table(columns=columns,
                            rows=[], row_key="key", pagination={"rowsPerPage": 0}).props("flat dense hide-bottom").classes("w-full slurp-rows")
      theme.sortable(self.steps) # (a click on a header sorts; the order slurp gives first)
      self.steps.add_slot("body-cell-state", '<q-td :props="props"><span v-if="props.value" :class="props.row.state_c">'
                          '<q-icon v-if="props.row.state_i" :name="props.row.state_i" class="slurp-pi"/>{{ props.value }}</span></q-td>')
      self.steps.add_slot("body-cell-cancel", CANCEL_CELL)
      self.steps.on("cancel", lambda e: self.cancel_step(e.args))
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
  def reload(self):
    from .job_diagnostics import not_connected, work_connection
    if self.job is not None and not work_connection(self)[0]:
      not_connected(self)
    else:
      self.load(refresh_job=True)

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
      self.reload_button.text, self.reload_button.enabled = "Reload", True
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
    if not (self.outer.visible and self.panel.box.visible) or away(self.client):
      return
    for section in self.sections:
      section.tick()
    on, every = joblist.auto_refresh(), joblist.refresh_seconds()
    now = time.time()
    if on and not self.loading and self.last_refresh + every - now <= 0:
      self.last_refresh = now
      self.load(refresh_job=True)
    theme.show_countdown(self.countdown, on, every, self.last_refresh, now, None)

  # ---- what it shows
  def show_job(self):
    from nicegui import ui
    job = self.job
    cluster = self.cluster()
    store = cluster.categories if cluster is not None else None
    category = store.category_of(job.jid) if store else ""
    cancelled = store.cancel_reason_of(job.jid) if store else None
    def draw(key, value):
      ui.label(key).classes("text-weight-bold")
      if isinstance(value, list):
        with ui.row().classes("gap-0 items-baseline"):
          if key == "State" and value: # (a badge with its icon, as the job list's: the TUI's symbol in front)
            badge(value[0][0]).classes("q-mr-sm")
            value = value[1:]
          for text, classes, target in parts_html(value):
            label = ui.label(text).classes(f"{classes} slurp-pre")
            if target is not None:
              label.on("click", lambda _, t=target: self.link(t))
      else:
        ui.label(value).style("white-space: pre-wrap")
    if getattr(self, "info_grid", None) is None:
      from .grid import RowGrid
      self.info_grid = RowGrid(self.info)
    self.info_grid.show(jobview.details_rows(job, category, cancelled), draw) # (only the rows that changed are made again)
    self.show_notes(store.job_notes_of(job.jid) if store else "")
    self.show_files()
    self.steps.rows = [dict(r, state_c=state_part(r["state"])["c"] if r.get("state") else "",
                            state_i=state_part(r["state"])["i"] if r.get("state") else "", cancel_i=theme.icon("cancel_job"))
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
        with ui.row().classes("gap-2 items-baseline no-wrap slurp-file" + (" cursor-pointer" if entry["openable"] else "")) as row:
          ui.label(f"{entry['kind']:<10}").classes("text-weight-bold").style("white-space: pre; font-family: monospace")
          ui.label(entry["label"]).classes("slurp-file-path" if entry["openable"] else "text-grey-6")
          if entry["note"]:
            ui.label(entry["note"]).classes("text-grey-6")
          if entry["error"]:
            ui.label("!").classes("text-red-8 text-weight-bold")
        if entry["openable"]:
          row.on("click", lambda _, e=e: self.open_entry(e))

  def link(self, target):
    """A click on a link of the details: the array, the job a kept reason names (its view; an array's: the array's),
    the job's category (the categories window there, in a subtab of its own: web/categories.py), the guides at a
    heading (a kept reason's: web/guides.py)"""
    from ..cancel import find_job
    kind, _, arg = target.partition(":")
    if kind == "array":
      self.panel.open_array(self.jid.partition("_")[0])
    elif kind == "category":
      from .categories import open_categories
      cluster = self.cluster()
      store = cluster.categories if cluster is not None else None
      category = store.category_of(self.jid) if store is not None else ""
      if category:
        open_categories(self.panel, category)
    elif kind == "guides":
      from .guides import open_guides
      open_guides(self.panel, arg)
    elif kind == "job":
      cluster = self.cluster()
      found = find_job(cluster.jobs, arg) if cluster is not None else None
      if found is None:
        toast(f"job {arg} is not in the job list (any more: its 'finished since' may be too short)", type="warning",
                  caption=cluster.name if cluster is not None else None)
      elif found[0] == "array":
        self.panel.open_array(arg)
      else:
        self.panel.open_job(found[1].jid)

  # ---- notes (the TUI's ui/notes.py: their web addresses as links at once, then the paths in them that exist)
  def note_bases(self):
    """Relative paths in the notes: from the job's directory, else the home directory"""
    from ..files import home_of
    cluster = self.cluster()
    home = home_of(cluster) if cluster is not None else ""
    return [b for b in (self.job.rec.get("WorkDir"), home) if b and b not in ("(null)", "None")]

  def show_notes(self, text):
    self.notes.visible = bool(text)
    if text == self.notes_shown:
      return
    self.notes_shown = text
    self.notes.content = linked(text) if text else ""
    words = candidates(text) if text else []
    if not words:
      return
    bases, env = self.note_bases(), job_vars(self.job)
    def work():
      return {w: p for w in words if (p := resolve_path(w, bases, env))}
    def looked_up(found):
      if found and self.notes_shown == text:
        self.notes.content = linked(text, found)
    remote.in_background(self.scheduler, work, looked_up, group="notes-paths", name="looking up the paths of the notes",
                         connection=self.connection())

  def note_link(self, e):
    """A click on a link of the notes that is not a web address: the path (as written, looked up again) in slurp"""
    import re
    from .pager import open_resolved
    href = (e.args if isinstance(e.args, str) else "").strip().strip("<>")
    if href and not re.match(r"\w+:", href):
      open_resolved(self.panel, href, ["Jobs", self.jid], self.note_bases(), job_vars(self.job), quiet=False)

  # ---- the texts of the job, in the pager (web/pager.py), each in a subtab of its own
  def context(self):
    """Base directories and variables to resolve paths in texts of this job"""
    return [self.job.rec.get("WorkDir")], job_vars(self.job)

  def open_entry(self, e):
    """A file of the job in its view (a log at its end, followed while the job runs; other files at their top), sacct's
    fields (run again by Run again, Watch), a text"""
    from ..cluster.details import sacct_all
    from .files import open_text, reachable
    job, panel = self.job, self.panel
    bases, env = self.context()
    crumbs = ["Jobs", job.jid]
    key, title = f"{job.jid} {e.kind} {e.label}", f"{job.jid} · {e.label}"
    if e.kind == "sacct":
      if not reachable(panel):
        return
      def got(text):
        if text is not None:
          open_text(panel, key, title, text, refresher=lambda: sacct_all(job), crumbs=crumbs, bases=bases, env=env)
      remote.in_background(self.scheduler, lambda: sacct_all(job), got, group="sacct", name="sacct", connection=self.connection())
    elif e.path:
      log = e.kind in ("stdout", "stderr", "progress")
      panel.open_path(e.path, crumbs=crumbs, bases=bases, env=env, follow=log and job.running, at_end=log)
    elif e.text is not None:
      open_text(panel, key, title, e.text, crumbs=crumbs, bases=bases, env=env)

  def step_opened(self, row):
    from .files import open_text
    step = next((s for s in self.job.steps if row and s["JobID"] == row.get("key")), None)
    if step:
      bases, env = self.context()
      open_text(self.panel, f"{self.job.jid} step {step['JobID']}", f"{self.job.jid} · step {step['JobID']}",
                jobview.step_text(step), crumbs=["Jobs", self.job.jid], bases=bases, env=env)

  async def cancel_step(self, key):
    """Cancel in a step's row: asks, then scancel of that step alone"""
    from .cancel import cancel_step
    step = next((s for s in self.job.steps if s["JobID"] == key), None)
    if step is not None:
      await cancel_step(self, step)
