"""The action bar of a job (the TUI's #job-actions, ui/screens/job.py): Cancel job, Restart job, Run array, Array,
Shell…, Notes…, and Categorize… (the TUI has only the key c: the web needs a control), each shown or enabled by the
job's state as the TUI's show_job decides. Their dialogs are NiceGUI dialogs, with the TUI's texts (slurp/jobactions.py
decides what they offer and say). What they do on the cluster runs in workers bound to the tab the page shows (never
the TUI's); a job's notes and categories are the tab's, shared by every view: they change through the app, and every
view of the tab shows the change at once (Categorize… of the job list is here too)."""

import asyncio
import contextlib
import re
import shlex

from . import theme
from .. import jobactions
from ..categoryview import notes_note
from ..cluster import remote
from ..cluster.jobs import array_task_id, restart_args, with_array_spec
from .joblist import STYLE_CLASS
from .help import help_corner
from .toast import toast

SEVERITY = {"information": None, "warning": "warning", "error": "negative"} # (the TUI's severities: ui.notify's types)
STYLES = {**STYLE_CLASS, "dim italic": "text-grey-6 text-italic"}
NOTES_NOTE = notes_note("in the job view", web=True) # (the TUI's, without its key: Ctrl+S saves)
INTEGER = re.compile(r"[-+]?(?:\d*|\d+_)*") # (what Textual's Input(type="integer") lets be typed)
OPEN = set() # (page, kind): the dialogs of only_one that are open
TREE_NODE = '<span v-for="p in props.node.parts" :class="p.c" style="white-space: pre">{{ p.t }}</span>'


def sym(name, text):
  """A label of a concept: its words (its icon, when it has one: the control's, theme.icon)"""
  return text

def tell(message, severity="information", caption=None, timeout=None, position=None):
  """A notification on this page (the TUI's notify: its severity, its title as the caption, its timeout in seconds;
  position: where, None: NiceGUI's, at the bottom)"""
  kw = {"caption": caption} if caption else {}
  if position:
    kw["position"] = position
  if timeout:
    kw["timeout"] = int(timeout * 1000)
  toast(message, type=SEVERITY.get(severity), multi_line=len(message) > 80, **kw)

def in_worker(scheduler, connection, work, group, name, exclusive=True):
  """work() in a worker of the page bound to a tab's connection (exclusive: a newer one of its group aborts it, as the
  TUI's) -> an awaitable of its result on the page; None when it failed (the page says so) or was aborted"""
  result = asyncio.get_running_loop().create_future()
  def body():
    value = None
    try:
      value = work()
    finally: # (also after an error or an abort: the page does not wait for good)
      scheduler.call_soon(lambda: result.done() or result.set_result(value))
    return value
  remote.start_worker(scheduler, body, group, exclusive=exclusive, connection=connection, name=name)
  return result

def show_parts(box, parts):
  """Texts with style names [(text, style)] in box, in a line (a new line where a text has one); an "icon" part (the
  transfers': "icon <style>"): the icon of the concept its text names"""
  from nicegui import ui
  box.clear()
  with box:
    for text, style in parts:
      style = style or ""
      if style == "icon" or style.startswith("icon "):
        if theme.icon(text):
          ui.icon(theme.icon(text)).classes("slurp-pi " + STYLES.get(style[5:], ""))
        continue
      ui.label(text).classes(STYLES.get(style, "")).style("display: inline; white-space: pre-wrap")

def command_editor(text):
  """A command to submit, in an editor (bash: the TUI's bash_editor)"""
  from nicegui import ui
  return ui.codemirror(text, language="Shell", line_wrapping=True).classes("w-full").style("height: 7rem")

def integer_input(label, value, **kw):
  """A field that takes only an integer, as the TUI's Input(type="integer"): what is typed that is none (2.5, two) is
  refused, the field keeps what it had"""
  from nicegui import ui
  field = ui.input(label, value=value, **kw).props("inputmode=numeric") # (a phone's keyboard: digits)
  kept = [value]
  def typed(e):
    if INTEGER.fullmatch(e.value or ""):
      kept[0] = e.value
    elif e.value != kept[0]:
      field.value = kept[0]
      field.update() # (a value set while the browser's is taken in is not sent by itself)
      field.run_method("updateValue") # (the browser's value prop has not changed: its field shown takes it again)
  field.on_value_change(typed)
  return field

def choices(options, value, disabled=()):
  """Radio buttons (QOptionGroup) of which those in disabled (their values) cannot be chosen, as the TUI's disabled
  radio buttons"""
  from nicegui import ui
  class Choices(ui.radio):
    def _update_options(self):
      super()._update_options()
      for option in self._props["options"]:
        if self._values[option["value"]] in disabled:
          option["disable"] = True
  return Choices(options, value=value)

async def answer_of(dialog):
  """The dialog's answer (None: closed without one); then it is gone"""
  answer = await dialog
  if not dialog.is_deleted:
    dialog.delete()
  return answer

def middle():
  """(with it) What is between a dialog's title and what is said over its buttons: on a phone it is the part that scrolls, so
  that an error is seen beside the button it is about; on a wide page it is not there (web/narrow.py: DIALOGS)"""
  from nicegui import ui
  return ui.element("div").classes("slurp-contents slurp-dialog-body")

def buttons(dialog, label, on_click):
  """The buttons of a dialog: Cancel, and the one that answers"""
  from nicegui import ui
  with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
    ui.button("Cancel", on_click=lambda: dialog.submit(None)).props("flat no-caps")
    ui.space() # (Cancel at the left, the actions at the right)
    return ui.button(label, on_click=on_click).props("no-caps unelevated")

@contextlib.contextmanager
def only_one(view, kind):
  """One dialog of a kind on a page, as the terminal's modal screen takes a second key: yields True to open it, False
  while one is open (a double click's second click comes before the first one's dialog is there)"""
  key = (view.client.id, kind)
  if key in OPEN:
    yield False
    return
  OPEN.add(key)
  try:
    yield True
  finally:
    OPEN.discard(key)

def asking():
  """A dialog that asks (something typed or picked in it): only its buttons and Esc (the TUI's) close it, not a click
  beside it (what was typed would be lost)"""
  from nicegui import ui
  return ui.dialog().props("no-backdrop-dismiss") # (QDialog's persistent would take Esc too)


# ---- the dialogs (each the TUI's, with its texts)
async def restart_dialog(jid, default_args, retry_args, retry_label, original):
  """Restart's dialog (the TUI's RestartScreen): the command as it was submitted, the array ids to retry, or one typed;
  the environment and the batch script Slurm kept -> its answer ({"args", "same_env", "same_script"}) or None"""
  from nicegui import ui
  default = shlex.join(default_args)
  retry = shlex.join(retry_args) if retry_args else default
  typed = [default] # (Custom's command: kept while another one is shown)
  def chosen(e):
    if e.value == 2:
      command.value = typed[0]
      command.enable()
    else:
      command.disable()
      command.value = default if e.value == 0 else retry
  def edited(e):
    if choice.value == 2:
      typed[0] = e.value
  def submit():
    answer, why = jobactions.restart_choice(choice.value, default_args, retry_args, command.value, same_env.value, same_script.value)
    if why:
      tell(*why)
      return
    dialog.submit(answer)
  with asking() as dialog, ui.card().classes("w-full max-w-4xl"):
    help_corner("RestartScreen")
    ui.label(f"Restart job {jid}").classes("text-weight-bold")
    choice = choices({0: jobactions.RESTART_CURRENT, 1: retry_label, 2: jobactions.RESTART_CUSTOM}, 0,
                     () if retry_args else (1,))
    ui.label(jobactions.RESTART_COMMAND)
    command = command_editor(default)
    command.disable()
    env = original["env"]
    same_env = ui.checkbox(jobactions.restart_env_label(env), value=bool(env))
    same_env.enabled = bool(env)
    label, usable = jobactions.restart_script_label(original)
    same_script = ui.checkbox(label, value=usable)
    same_script.enabled = usable
    buttons(dialog, "Submit job", submit)
  choice.on_value_change(chosen)
  command.on_value_change(edited)
  return await answer_of(dialog)

async def run_array_dialog(parent, args, states, ids):
  """Run array's dialog (the TUI's RunArrayScreen): a range (start, stop, step), the tasks of the array it would run
  again, which ids it gives, the command (written again at each change of the range) -> the argv to submit, or None"""
  from nicegui import ui
  start, stop = (min(ids), max(ids)) if ids else (0, 0)
  def update():
    parts, spec = jobactions.run_array_check(states, *(f.value for f in fields))
    show_parts(warning, parts)
    if spec is not None:
      command.value = shlex.join(with_array_spec(args, spec))
  def submit():
    argv, why = jobactions.array_command(command.value)
    if why:
      tell(why, "error")
      return
    dialog.submit(argv)
  with asking() as dialog, ui.card().classes("w-full max-w-4xl"):
    help_corner("RunArrayScreen")
    ui.label(f"Run the array of job {parent} with another range").classes("text-weight-bold")
    with ui.row().classes("items-center gap-4"):
      fields = [ui.input(label, value=str(value), on_change=update).props("dense " + (theme.AUTOFOCUS if label == "start" else ""))
                .classes("w-28") for label, value in (("start", start), ("stop", stop), ("step", 1))]
    warning = ui.element("div").classes("w-full")
    command = command_editor("")
    buttons(dialog, "Submit array", submit)
  update()
  return await answer_of(dialog)

async def notes_dialog(jid, text, what=None, shown="in the job view"):
  """Notes' dialog (the TUI's NotesScreen): the job's notes in Markdown (what: of what else, e.g. a category's path;
  shown: where they are shown) -> the text ("": none), or None"""
  from nicegui import ui
  with asking() as dialog, ui.card().classes("w-full max-w-4xl"):
    help_corner("NotesScreen")
    ui.label(f"Notes of {what}" if what else f"Notes of job {jid}").classes("text-weight-bold")
    ui.label(notes_note(shown, web=True)).classes("text-grey-7")
    editor = ui.textarea(value=text).props(f'outlined {theme.AUTOFOCUS} {theme.PROSE} input-style="min-height: 18rem"').classes("w-full")
    buttons(dialog, "Save", lambda: dialog.submit(editor.value))
  return await answer_of(dialog)

def tree_nodes(nodes):
  """jobactions.category_nodes for ui.tree: its id the path, its label the text, its parts the page's"""
  return [{"id": n["path"], "label": "".join(t for t, _ in n["parts"]), "parts": [{"t": t, "c": STYLES.get(s, "")} for t, s in n["parts"]],
           "children": tree_nodes(n["children"])} for n in nodes]

async def categorize_dialog(store, jids, describe):
  """Categorize's dialog (the TUI's CategorizeScreen): where the jobs are now, the categories as a tree (a click on one
  picks it), the category typed (a new name makes it) -> ("assign", path), ("remove", None) or None"""
  from nicegui import ui
  from ..cluster.categories import normalize
  now, current = jobactions.categorize_now(store, jids)
  def picked(e):
    if e.value:
      path.value = e.value
  def ok():
    try:
      chosen = normalize(path.value)
    except ValueError as e:
      error.text = str(e)
      return
    dialog.submit(("assign", chosen))
  with asking() as dialog, ui.card().classes("w-full max-w-3xl"):
    help_corner("CategorizeScreen")
    ui.label(f"Categorize {describe}").classes("text-weight-bold")
    ui.label(now).classes("text-grey-7")
    tree = ui.tree(tree_nodes(jobactions.category_nodes(store)), on_select=picked).classes("w-full slurp-dialog-body") \
      .style("max-height: 18rem; overflow: auto")
    tree.add_slot("default-header", TREE_NODE)
    tree.expand()
    if len(current) == 1:
      tree.select(current[0])
    tree.visible = bool(store.paths)
    path = ui.input(value=current[0] if len(current) == 1 else "", placeholder=jobactions.CATEGORIZE_PLACEHOLDER) \
      .props(theme.AUTOFOCUS).classes("w-full slurp-path")
    path.on("keydown.enter", ok)
    ui.label(jobactions.CATEGORIZE_NOTE).classes("text-grey-7")
    error = ui.label("").classes("text-red-8")
    with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
      ui.button("Cancel", on_click=lambda: dialog.submit(None)).props("flat no-caps")
      ui.space() # (Cancel at the left, the actions at the right)
      ui.button("Take out of its category", color="warning", on_click=lambda: dialog.submit(("remove", None))) \
        .props("no-caps").set_enabled(bool(current))
      ui.button("Put in the category", on_click=ok).props("no-caps")
  return await answer_of(dialog)


# ---- notes and categories: the tab's (through the app: shared by every view)
async def change_categories(core, uid, cluster, op, what):
  """A change of the tab's categories (a job's notes, jobs in a category: categories.OPS) through the app, on the
  cluster (kept here while it cannot be reached) -> whether it was made; what it says, on this page"""
  answer = await core.change_categories(uid, op, what)
  for message, severity, title, timeout in answer["notices"]:
    tell(message, severity, title or cluster.name, timeout)
  return answer["done"]

async def categorize_jobs(core, uid, cluster, jids, arrays=(), after=None):
  """Categorize… (the TUI's categorize_jobs, for this browser): the dialog for the jobs (ids; arrays: those that are
  whole arrays), then the change; after() once it is made, then what it says"""
  if cluster.categories is None:
    tell("the categories are not read yet (they come with the job list)", "warning", cluster.name)
    return
  names, describe = jobactions.categorize_request(cluster.jobs, jids, arrays)
  answer = await categorize_dialog(cluster.categories, jids, describe)
  if not answer:
    return
  what, path = answer
  op = ["assign", list(jids), path, names] if what == "assign" else ["unassign", list(jids)]
  if await change_categories(core, uid, cluster, op, "categorizing jobs"):
    if after is not None:
      after()
    tell(jobactions.categorized_text(len(jids), what, path), caption=cluster.name)

def clear_marks(jobs):
  """This browser's marks of a tab's job list (web/joblist.py's JobList) are gone, as the TUI's after Categorize"""
  jobs.marked = set()
  jobs.table.selected = []
  jobs.refresh()


class ActionsBar:
  """(built in its place of the job view; update() after the job or its details changed; tick() each second)"""

  def __init__(self, view):
    from nicegui import ui
    from .workers import PageScheduler
    self.view = view
    self.shown = None # (what the tab's categories said of the job when it was shown: its category, notes, why it was
                      # cancelled)
    self.results = PageScheduler(view.client) # (what Restart and Run array submit: said also once the view is closed)
    from .busy import busy_click
    def button(label, on_click, tooltip=None, until=None, **kw): # (its spinner turns while it asks and does)
      b = ui.button(label, on_click=busy_click(on_click, until=until), **kw).props("no-caps dense" if kw.keys() - {"icon"} else "no-caps dense outline")
      return b.tooltip(tooltip) if tooltip else b
    def cancelled(done): # (Cancel job: until the job shows it, no longer queued or running)
      job = view.job
      return not done or job is None or not (job.queued or job.running)
    with ui.row().classes("items-center gap-2 slurp-loose") as self.row:
      self.cancel = button("Cancel job", self.cancel_pressed, until=cancelled, color="negative", icon=theme.icon("cancel_job"))
      self.restart = button("Restart job", self.restart_pressed, color="primary", icon=theme.icon("restart"))
      self.run_array = button("Run array", self.run_array_pressed, "submit the array again with another range", icon=theme.icon("restart"))
      self.array = button("Array", self.array_pressed, "all tasks of the array by state, to copy or cancel", icon=theme.icon("array"))
      self.shell = button("Shell…", self.shell_pressed, "an interactive shell on a node of the job (you choose the node)", icon=theme.icon("shell"))
      self.notes = button("Notes…", self.notes_pressed, "notes of the job, in Markdown")
      self.categorize = button("Categorize…", self.categorize_pressed, "the job in a category, another or a new one")
    self.row.visible = view.job is not None
    self.unsubscribe = view.panel.view.hub.subscribe(view.client, view.uid, "jobs", lambda _: self.categories_changed())

  def update(self):
    """What is shown and can be done, by the job's state (the TUI's show_job)"""
    job = self.view.job
    if job is None:
      return
    args, task = restart_args(job), array_task_id(job)
    self.row.visible = True
    self.cancel.enabled = bool(job.queued or job.running)
    self.restart.enabled = args is not None
    self.run_array.visible = task is not None and args is not None
    self.array.visible = task is not None
    self.shell.visible = job.running
    self.shown = self.kept()

  def tick(self):
    pass

  # ---- the view
  def kept(self):
    """What the tab's categories say of the job: (its category, its notes, why it was cancelled); None before they are
    read"""
    cluster, job = self.view.cluster(), self.view.job
    store = cluster.categories if cluster is not None else None
    if store is None or job is None:
      return None
    return store.category_of(job.jid), store.job_notes_of(job.jid), store.cancel_reason_of(job.jid)

  def categories_changed(self):
    """The tab's job list changed (the app pushes it): if the job's category, notes or the reason it was cancelled
    changed (in another view, or in this one), the view shows them again"""
    if self.view.box.is_deleted:
      self.unsubscribe()
    elif self.view.job is not None and self.kept() != self.shown:
      self.view.show_job()

  def gone(self):
    return self.view.box.is_deleted or self.view.client.is_deleted

  def caption(self):
    cluster = self.view.cluster()
    return cluster.name if cluster is not None else None

  def reachable(self):
    """Work on the cluster can start: an SSH tab has its connection (its commands wait for it while it is not ready),
    else it says so (never this machine in its place)"""
    cluster = self.view.cluster()
    if cluster is None:
      return False
    if cluster.destination and cluster.connection is None:
      tell(f"not connected to {cluster.destination}", "warning", cluster.name)
      return False
    return True

  def work(self, work, group, name, scheduler=None):
    """work() in a worker bound to the tab this view shows -> an awaitable of its result (None: it failed, said on the
    page, or a newer one of its group took over)"""
    return in_worker(scheduler or self.view.scheduler, self.view.connection(), work, group, name)

  # ---- the buttons
  async def cancel_pressed(self):
    from .cancel import cancel_job
    return await cancel_job(self.view)

  async def restart_pressed(self):
    """Restart job: what Slurm kept of the submission and the array ids to retry, the dialog, then sbatch again (with
    the kept environment and script if chosen)"""
    job = self.view.job
    args = restart_args(job) if job is not None else None
    if args is None:
      tell("The original sbatch command is not available for this job", "warning", self.caption())
      return
    if not self.reachable():
      return
    options = await self.work(lambda: jobactions.restart_options(job, args), "restart-options", "prepare_restart_options")
    if options is None or self.gone():
      return
    retry_args, retry_label, original = options
    choice = await restart_dialog(job.jid, args, retry_args, retry_label, original)
    if not choice:
      return
    cwd = job.rec.get("WorkDir")
    argv, script, env = jobactions.restart_plan(choice, original)
    if script is None and env is None:
      result = await self.work(lambda: jobactions.job_command(argv, cwd), "job-action", "run_job_action", self.results)
    else:
      result = await self.work(lambda: jobactions.resubmit(job.jid, argv, script, original["script_arg"], env, cwd), "job-action",
                               "restart_with_original", self.results)
    if result is not None:
      message, severity = jobactions.restarted_text(job.jid, *result)
      tell(message, severity, self.caption())

  async def run_array_pressed(self):
    """Run array: the states of the array's tasks and its range as submitted, the dialog, then sbatch again"""
    job = self.view.job
    args = restart_args(job) if job is not None else None
    if args is None or array_task_id(job) is None or not self.reachable():
      return
    def work():
      return (*jobactions.run_array_options(job), remote.tab_name())
    options = await self.work(work, "array-options", "prepare_run_array")
    if options is None or self.gone():
      return
    states, ids, warning, tab = options
    if warning:
      tell(warning, "warning", tab)
    argv = await run_array_dialog(job.jid.partition("_")[0], args, states, ids)
    if not argv:
      return
    result = await self.work(lambda: jobactions.job_command(argv, job.rec.get("WorkDir")), "job-action", "run_job_action", self.results)
    if result is not None:
      message, severity = jobactions.restarted_text(job.jid, *result)
      tell(message, severity, self.caption())

  def array_pressed(self):
    """Array: this browser's view of the task's array"""
    job = self.view.job
    if job is not None and array_task_id(job) is not None:
      self.view.panel.open_array(job.jid.partition("_")[0])

  def shell_pressed(self):
    """Shell…: this browser's shell on a node of the job"""
    if self.view.job is not None:
      self.view.panel.open_node_shell(self.view.job)

  async def notes_pressed(self):
    """Notes…: the job's notes in an editor; saved with the tab's categories (on the cluster)"""
    cluster, job = self.view.cluster(), self.view.job
    if cluster is None or job is None:
      return
    if cluster.categories is None:
      tell("the notes are read with the job list: load it first (Reload in the job list)", "warning", cluster.name)
      return
    text = await notes_dialog(job.jid, cluster.categories.job_notes_of(job.jid))
    if text is None or cluster.categories is None or text.strip() == cluster.categories.job_notes_of(job.jid):
      return
    if await change_categories(self.view.core, self.view.uid, cluster, ["job_note", job.jid, text], "writing notes"):
      self.refresh()

  async def categorize_pressed(self):
    """Categorize…: the job (an array task: the task) in a category, or out of its own"""
    cluster, job = self.view.cluster(), self.view.job
    if cluster is None or job is None:
      return
    def after():
      clear_marks(self.view.panel.jobs) # (this browser's marks, as the TUI's)
      self.refresh()
    await categorize_jobs(self.view.core, self.view.uid, cluster, [job.jid], after=after)

  def refresh(self):
    """The view shows what the tab's categories say of the job now (once: the app's push may have come first)"""
    if not self.gone() and self.kept() != self.shown:
      self.view.show_job()
