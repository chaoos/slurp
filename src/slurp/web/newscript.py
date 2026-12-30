"""New job script in a browser (the TUI's NewScriptScreen, ui/screens/wizard.py; slurp/newscript.py says what it shows,
fills in and writes): one dialog, as the terminal's (decision L3.3 of M5), for the tab the page shows: the kind of
job, account, partition (the cluster's, asked in the page's worker with the tab's connection), time, nodes, tasks,
CPUs and GPUs (integers only, as the terminal's; a kind or a partition chosen fills them in, the partition's numbers
under them), the job's name (the file follows it), the file, the script as it will be written (its preview follows
every field). Create writes it in
a worker bound to the tab (never over a file: said in the dialog, which stays with what was typed; a write that fails
likewise) with logs/ next to it, then the script opens in its view in a subtab of this browser's (also when the
dialog was closed while it wrote: the writing is not stopped halfway).

It asks: only its buttons and Esc close it. A local tab's is titled "on the machine slurp runs on": it writes there
(decision L3.2). It goes when its tab is closed (web/tabs.py's closes_with_tab)."""

from .. import newscript as NS
from ..cluster import remote
from ..files import home_of
from .files import connection
from .job_actions import answer_of, asking, in_worker, integer_input, middle, only_one, show_parts, tell
from .help import help_corner

WIDE = "width: min(120ch, 96vw); max-width: 96vw"
FIELD = "dense outlined stack-label"
DEFAULT = "default" # (the account and the partition while none is chosen: the cluster's, as the terminal's prompt)
NUMBERS = (("nodes", "nodes"), ("ntasks_per_node", "tasks/node"), ("cpus_per_task", "CPUs/task"), ("gpus_per_node", "GPUs/node"))


class NewScriptForm:
  """The dialog of one tab in one page: ask() -> the path of the script it wrote (None: none)"""

  def __init__(self, panel, directory, local):
    self.panel, self.view = panel, panel.view
    self.directory, self.local = directory, local
    self.facts = None
    self.creating = False
    self.setting = False # (the fields are set here: one preview after them, not one each)

  def build(self):
    from nicegui import ui
    from .workers import PageScheduler
    with self.panel.box: # (it goes with the panel: its tab closed, its page gone)
      with asking() as self.dialog, ui.card().style(WIDE).props('data-testid="newscript"'):
        help_corner("NewScriptScreen")
        ui.label(NS.title(self.local, web=True)).classes("text-weight-bold").props('data-testid="newscript-title"')
        with middle():
          ui.label(NS.INTRO).classes("text-grey-7")
          self.kind = ui.select({kind: label for label, kind in NS.kinds()}, value=NS.KIND, label="kind") \
            .props(f'{FIELD} options-dense data-testid="newscript-kind"').classes("w-full").style("max-width: 64ch")
          with ui.row().classes("items-center gap-2 w-full"):
            self.account = ui.select({"": DEFAULT}, value="", label="account").props(f'{FIELD} options-dense data-testid="newscript-account"') \
              .classes("w-48")
            self.partition = ui.select({"": DEFAULT}, value="", label="partition") \
              .props(f'{FIELD} options-dense data-testid="newscript-partition"').classes("w-80")
            self.time = ui.input("time", value=NS.TIME).props(f'{FIELD} data-testid="newscript-time"').classes("w-36")
          with ui.row().classes("items-center gap-2 w-full"):
            self.numbers = {key: integer_input(label, "1" if key != "gpus_per_node" else "0").props(f'{FIELD} data-testid="newscript-{key}"')
                            .classes("w-24") for key, label in NUMBERS}
          with ui.row().classes("items-center gap-2 w-full no-wrap slurp-wrap"):
            self.name = ui.input("name", value=NS.NAME).props(f'{FIELD} data-testid="newscript-name"').classes("w-48")
            self.path = ui.input("file", value=NS.first_path(self.directory)).props(f'{FIELD} data-testid="newscript-path"').classes("col-grow slurp-path")
          self.note = ui.element("div").classes("w-full").props('data-testid="newscript-note"')
          show_parts(self.note, [(NS.ASKING, "dim")])
          self.preview = ui.codemirror("", language="Shell").classes("w-full").style("height: 32dvh").props('data-testid="newscript-preview"')
          self.preview.disable() # (read only: what Create writes)
        self.result = ui.label("").classes("text-red-8").style("white-space: pre-wrap").props('data-testid="newscript-result"')
        with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
          ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
          ui.space() # (Cancel at the left, the actions at the right)
          self.create_button = ui.button("Create", on_click=self.create).props('no-caps data-testid="newscript-create"')
    self.scheduler = PageScheduler(self.view.client, self.dialog)
    self.kind.on_value_change(lambda _: self.apply_defaults())
    self.partition.on_value_change(lambda _: self.apply_defaults())
    self.name.on_value_change(self.name_changed)
    for field in (self.account, self.time, self.path, *self.numbers.values()):
      field.on_value_change(lambda _: self.changed())
    self.refresh_preview()

  async def ask(self):
    from .tabs import closes_with_tab
    self.build()
    end = closes_with_tab(self.view, self.panel.uid, self.dialog)
    remote.in_background(self.scheduler, NS.load_facts, self.facts_loaded, group="facts", name="gather_facts",
                         connection=connection(self.panel))
    try:
      return await answer_of(self.dialog)
    finally:
      end()
      self.scheduler.close() # (what it asks of the cluster stops with it)

  # ---- the fields
  def facts_loaded(self, facts):
    if facts is None or self.dialog.is_deleted:
      return
    self.facts = facts
    self.setting = True
    try:
      accounts = NS.account_choices(facts)
      self.account.set_options({"": DEFAULT, **{value: label for label, value in accounts}}, value=accounts[0][1] if accounts else "")
      parts = NS.partition_choices(facts)
      self.partition.set_options({"": DEFAULT, **{value: label for label, value in parts}}, value=parts[0][1] if parts else "")
    finally:
      self.setting = False
    self.apply_defaults()

  def apply_defaults(self):
    """A kind or a partition chosen: the numbers and the time it gives, the partition's note"""
    if self.setting:
      return
    values, note = NS.defaults(self.kind.value, self.facts, self.partition.value)
    self.setting = True
    try:
      for key, field in self.numbers.items():
        field.value = values[key]
      self.time.value = values["time"]
    finally:
      self.setting = False
    show_parts(self.note, note)
    self.changed()

  def name_changed(self, e):
    """The job's name typed: the file follows it (in the file's directory)"""
    self.path.value = NS.named_path(self.path.value, e.value, self.directory)
    self.changed() # (the name is in the script too: "" and "job" give the same file)

  def changed(self):
    if self.setting:
      return
    self.say("") # (what was refused is of what was typed before)
    self.refresh_preview()

  def text(self):
    n = {key: field.value for key, field in self.numbers.items()}
    return NS.script(self.facts, self.kind.value, self.name.value, self.account.value, self.partition.value, n["nodes"], n["ntasks_per_node"],
                     n["cpus_per_task"], n["gpus_per_node"], self.time.value, self.path.value, self.directory)

  def refresh_preview(self):
    text = self.text()
    if self.preview.value != text:
      self.preview.value = text

  def say(self, why):
    self.result.text = why

  # ---- Create
  async def create(self):
    """Create: the file written in a worker bound to the tab (refused: said here, the dialog stays), then closed with
    its path"""
    if self.creating:
      return
    path, text = NS.full_path(self.path.value, self.directory), self.text() # (typed relative: in the home, as the terminal)
    self.creating = True
    self.create_button.disable()
    self.say("")
    def work():
      try:
        NS.create(path, text)
      except OSError as e:
        return str(e)
      return ""
    from .workers import PageScheduler
    # (the page's, not the dialog's: Esc or Cancel meanwhile does not stop it halfway, the file written, logs/ not)
    why = await in_worker(PageScheduler(self.view.client), connection(self.panel), work, "create", "create", exclusive=False)
    if self.dialog.is_deleted: # (closed meanwhile: said or opened all the same, as the terminal)
      if why and not self.view.client.is_deleted:
        with self.view.client: # (the button's slot went with the dialog)
          tell(why, "error")
      elif why == "" and not self.panel.box.is_deleted and self.view.core.cluster(self.panel.uid) is not None:
        with self.panel.box:
          self.panel.open_path(path)
      return
    self.creating = False
    self.create_button.enable()
    if why is None: # (it failed otherwise: said by the worker)
      return
    if why:
      self.say(why)
      return
    self.dialog.submit(path)


async def open_new_script(panel):
  """New job script for the panel's tab (the TUI's action_new_script): the dialog, then the script it wrote in its view,
  in a subtab of this browser's; one at a time in a page"""
  view = panel.view
  cluster = view.core.cluster(panel.uid)
  if cluster is None:
    return
  if cluster.destination and not (cluster.connection and cluster.connection.ready):
    tell(NS.LOG_IN_FIRST, "warning", cluster.name)
    return
  with only_one(view, "new_script") as first:
    if not first:
      return
    path = await NewScriptForm(panel, home_of(cluster) or ".", not cluster.destination).ask()
  if path and not panel.box.is_deleted and view.core.cluster(panel.uid) is not None:
    panel.open_path(path)
