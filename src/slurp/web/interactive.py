"""Interactive job in a browser (the TUI's InteractiveJobScreen, ui/screens/dialogs.py, and ui/app.py's
action_interactive_job and submit_job; slurp/jobactions.py says what it shows, writes and answers): one dialog for the
tab the page shows, as the terminal's: the account (typed, with the tab's accounts to complete it, or picked from
them), the partition (sinfo's, asked in the page's worker with the tab's connection), the time (the terminal's time
limits complete it), nodes, GPUs per node (integers only, as the terminal's) and the job's name write the command,
which stays editable and must start with sbatch (else said in the dialog, which stays). Submit closes it and runs
sbatch once, in a worker bound to the tab (never sent again: not after a reconnect, not for a second click), in the
login directory; its answer is said on this page and the tab's job list (the tab this browser acted on) loads again.
A local tab's is titled "on the machine slurp runs on": it submits there (decision L3.2).

It asks: only its buttons and Esc close it. It goes when its tab is closed (web/tabs.py's closes_with_tab)."""

import subprocess

from . import theme
from .. import jobactions
from ..cluster import remote
from ..files import home_of
from ..newscript import LOG_IN_FIRST
from .files import connection
from .job_actions import answer_of, asking, command_editor, in_worker, integer_input, middle, only_one, tell
from .help import help_corner
from .busy import busy_click

WIDE = "width: min(110ch, 96vw); max-width: 96vw"
FIELD = "dense outlined stack-label"
DEFAULT, PICK = "default", "pick" # (the terminal's prompts: the partition while none is chosen, the list of accounts)


class InteractiveJobForm:
  """The dialog of one tab in one page: ask() -> the argv to submit (None: none)"""

  def __init__(self, panel, cluster):
    self.panel, self.view = panel, panel.view
    self.name_of_tab, self.accounts = cluster.name, list(cluster.accounts or [])
    self.local = not cluster.destination
    self.sent = False # (Submit answered once: a second click does nothing)

  def build(self):
    from nicegui import ui
    from .workers import PageScheduler
    with self.panel.box: # (it goes with the panel: its tab closed, its page gone)
      with asking() as self.dialog, ui.card().style(WIDE).props('data-testid="interactive-job"'):
        help_corner("InteractiveJobScreen")
        ui.label(jobactions.interactive_title(self.name_of_tab, self.local, web=True)).classes("text-weight-bold") \
          .props('data-testid="interactive-title"')
        with middle():
          ui.label(jobactions.INTERACTIVE_EXPLANATION)
          with ui.row().classes("items-center gap-2 w-full"):
            self.account = ui.input("account", placeholder=DEFAULT, autocomplete=self.accounts) \
              .props(f'{FIELD} data-testid="interactive-account"').classes("w-40")
            self.pick = ui.select({"": PICK, **{a: a for a in self.accounts}}, value="", label="accounts") \
              .props(f'{FIELD} options-dense data-testid="interactive-accounts"').classes("w-44")
            self.partition = ui.select({"": DEFAULT}, value="", label="partition") \
              .props(f'{FIELD} options-dense data-testid="interactive-partition"').classes("w-48")
          with ui.row().classes("items-center gap-2 w-full"):
            self.time = ui.input("time", value="01:00:00", autocomplete=jobactions.TIME_LIMITS) \
              .props(f'{FIELD} {theme.AUTOFOCUS} data-testid="interactive-time"').classes("w-36")
            self.nodes = integer_input("nodes", "1").props(f'{FIELD} data-testid="interactive-nodes"').classes("w-24")
            self.gpus = integer_input("GPUs/node", "", placeholder="-").props(f'{FIELD} data-testid="interactive-gpus"').classes("w-24")
            self.name = ui.input("name", value="interactive").props(f'{FIELD} data-testid="interactive-name"').classes("w-44")
          self.command = command_editor(jobactions.interactive_job_command()).props('data-testid="interactive-command"')
        self.result = ui.label("").classes("text-red-8").style("white-space: pre-wrap").props('data-testid="interactive-result"')
        with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
          ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
          ui.space() # (Cancel at the left, the actions at the right)
          self.submit_button = ui.button("Submit", on_click=busy_click(self.submit)).props('no-caps data-testid="interactive-submit"')
    self.scheduler = PageScheduler(self.view.client, self.dialog)
    self.pick.on_value_change(self.picked)
    for field in (self.account, self.partition, self.time, self.nodes, self.gpus, self.name):
      field.on_value_change(lambda _: self.fields_changed())
    self.command.on_value_change(lambda _: self.say(""))

  async def ask(self):
    from .tabs import closes_with_tab
    self.build()
    end = closes_with_tab(self.view, self.panel.uid, self.dialog)
    remote.in_background(self.scheduler, jobactions.interactive_partitions, self.partitions_found, group="partitions",
                         name="partitions", connection=connection(self.panel))
    try:
      return await answer_of(self.dialog)
    finally:
      end()
      self.scheduler.close()

  def partitions_found(self, partitions):
    if partitions and not self.dialog.is_deleted:
      self.partition.set_options({"": DEFAULT, **{p: p for p in partitions}})

  def picked(self, e):
    """An account picked from the list: into the account's field (it writes the command)"""
    if e.value:
      self.account.value = e.value

  def fields_changed(self):
    """A field changed: the command written again from them (what was typed in it goes, as in the terminal)"""
    value = lambda field: (field.value or "").strip()
    self.command.value = jobactions.interactive_job_command(value(self.name), value(self.nodes), value(self.time), self.partition.value or "",
                                                            value(self.account), value(self.gpus))

  def say(self, why):
    self.result.text = why

  def submit(self):
    """Submit: the command checked (refused: said here, the dialog stays), then closed with it, once"""
    if self.sent:
      return
    args, why = jobactions.array_command(self.command.value) # (the terminal's check: a command that starts with sbatch)
    if why:
      self.say(why)
      return
    self.sent = True
    self.submit_button.disable()
    self.dialog.submit(args)


async def submit(panel, args):
  """sbatch of the interactive job for the panel's tab, once, in a worker bound to it (never on NiceGUI's loop, never
  the terminal's tab); its answer said on this page; submitted: the tab's job list loads again"""
  core, uid = panel.view.core, panel.uid
  cluster = core.cluster(uid)
  if cluster is None: # (closed meanwhile: the dialog went with it)
    return
  from .workers import PageScheduler
  home, caption = home_of(cluster), cluster.name
  def work():
    try:
      return jobactions.submit_interactive(args, home)
    except (OSError, subprocess.TimeoutExpired) as e: # (the tab's connection went)
      return e
  res = await in_worker(PageScheduler(panel.view.client), connection(panel), work, "submit", "submit", exclusive=False)
  if res is None:
    return
  # (the terminal's words: its worker's failure, "submit failed: …"; sbatch's own: "sbatch failed: …")
  message, severity = (f"submit failed: {res}", "error") if isinstance(res, Exception) else jobactions.submitted_text(res)
  if not panel.view.client.is_deleted:
    tell(message, severity, caption, 12 if severity == "error" else 6)
  if severity != "error" and core.cluster(uid) is not None: # (also with the page gone: the list is every view's)
    await core.reload(uid)

async def open_interactive_job(panel):
  """Interactive job for the panel's tab (the TUI's action_interactive_job): the dialog (one at a time in a page), then
  sbatch"""
  cluster = panel.view.core.cluster(panel.uid)
  if cluster is None:
    return
  if cluster.destination and not (cluster.connection and cluster.connection.ready):
    tell(LOG_IN_FIRST, "warning", cluster.name)
    return
  with only_one(panel.view, "interactive_job") as first:
    if not first:
      return
    args = await InteractiveJobForm(panel, cluster).ask()
  if args:
    await submit(panel, args)
