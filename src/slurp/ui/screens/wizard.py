"""New job script: pick a kind of job, get a commented script with the cluster's real numbers, checked (what it
shows, fills in, writes: slurp/newscript.py, also the web UI's)"""

from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static, TextArea

from ... import newscript as NS
from ...cluster.remote import cluster_work

class NewScriptScreen(ModalScreen):
  """Dismisses with the path of the new script (or None)"""
  DEFAULT_CSS = """
  NewScriptScreen { align: center middle; }
  #ns-dialog { width: 120; max-width: 98%; height: 94%; border: thick $accent; background: $surface; padding: 0 1; }
  #ns-title { text-style: bold; margin: 1 0 0 0; }
  .ns-row { height: auto; margin-top: 1; }
  .ns-row Label { padding: 1 1 0 0; width: auto; }
  #ns-kind { width: 60; }
  #ns-account, #ns-partition { width: 26; margin-right: 2; }
  #ns-nodes, #ns-tpn, #ns-cpt, #ns-gpn { width: 9; margin-right: 1; }
  #ns-time { width: 15; margin-right: 1; }
  #ns-name { width: 22; margin-right: 2; }
  #ns-path { width: 1fr; }
  #ns-preview { height: 1fr; margin-top: 1; }
  #ns-note { height: auto; }
  #ns-buttons { height: auto; align-horizontal: right; margin: 1 0; }
  #ns-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, directory):
    super().__init__()
    self.directory = directory
    self.facts = None

  def compose(self):
    with Vertical(id="ns-dialog"):
      yield Static(NS.title(), id="ns-title")
      yield Static(Text(NS.INTRO, style="dim"))
      with Horizontal(classes="ns-row"):
        yield Label("kind")
        yield Select(NS.kinds(), value=NS.KIND, allow_blank=False, id="ns-kind")
      with Horizontal(classes="ns-row"):
        yield Label("account")
        yield Select([], prompt="default", id="ns-account")
        yield Label("partition")
        yield Select([], prompt="default", id="ns-partition")
        yield Label("time")
        yield Input(NS.TIME, id="ns-time")
      with Horizontal(classes="ns-row"):
        yield Label("nodes")
        yield Input("1", id="ns-nodes", type="integer")
        yield Label("tasks/node")
        yield Input("1", id="ns-tpn", type="integer")
        yield Label("CPUs/task")
        yield Input("1", id="ns-cpt", type="integer")
        yield Label("GPUs/node")
        yield Input("0", id="ns-gpn", type="integer")
      with Horizontal(classes="ns-row"):
        yield Label("name")
        yield Input(NS.NAME, id="ns-name")
        yield Label("file")
        yield Input(NS.first_path(self.directory), id="ns-path")
      yield Static(Text(NS.ASKING, style="dim"), id="ns-note")
      yield TextArea(id="ns-preview", read_only=True, show_line_numbers=True, soft_wrap=False)
      with Horizontal(id="ns-buttons"):
        yield Button("Cancel", id="ns-cancel", compact=True)
        yield Button("Create", id="ns-create", variant="primary", compact=True)

  def on_mount(self):
    self.load_facts()
    self.refresh_preview()

  @cluster_work("facts")
  def load_facts(self):
    facts = NS.load_facts()
    self.app.call_from_thread(self.facts_loaded, facts)

  def facts_loaded(self, facts):
    if self not in self.app.screen_stack: # (closed before they came)
      return
    self.facts = facts
    accounts = NS.account_choices(facts)
    self.query_one("#ns-account", Select).set_options(accounts)
    if accounts:
      self.query_one("#ns-account", Select).value = accounts[0][1]
    parts = NS.partition_choices(facts)
    self.query_one("#ns-partition", Select).set_options(parts)
    if parts:
      self.query_one("#ns-partition", Select).value = parts[0][1]
    self.apply_defaults()

  def partition(self):
    return NS.partition(self.facts, self.query_one("#ns-partition", Select).value)

  def apply_defaults(self):
    values, note = NS.defaults(self.query_one("#ns-kind", Select).value, self.facts, self.query_one("#ns-partition", Select).value)
    for wid, key in (("#ns-nodes", "nodes"), ("#ns-tpn", "ntasks_per_node"), ("#ns-cpt", "cpus_per_task"), ("#ns-gpn", "gpus_per_node")):
      self.query_one(wid, Input).value = values[key]
    self.query_one("#ns-time", Input).value = values["time"]
    self.query_one("#ns-note", Static).update(Text.assemble(*note))
    self.refresh_preview()

  @on(Select.Changed, "#ns-kind")
  @on(Select.Changed, "#ns-partition")
  def kind_changed(self, event):
    self.apply_defaults()

  @on(Input.Changed)
  @on(Select.Changed, "#ns-account")
  def changed(self, event):
    if getattr(event, "input", None) is not None and event.input.id == "ns-name":
      path = self.query_one("#ns-path", Input)
      path.value = NS.named_path(path.value, event.value, self.directory)
    self.refresh_preview()

  def text(self):
    value = lambda wid: self.query_one(wid).value
    return NS.script(self.facts, value("#ns-kind"), value("#ns-name"), value("#ns-account"), value("#ns-partition"), value("#ns-nodes"),
                     value("#ns-tpn"), value("#ns-cpt"), value("#ns-gpn"), value("#ns-time"), value("#ns-path"), self.directory)

  def refresh_preview(self):
    try:
      self.query_one("#ns-preview", TextArea).load_text(self.text())
    except Exception:
      pass

  @on(Button.Pressed, "#ns-create")
  def create_pressed(self, event):
    event.stop()
    self.create(NS.full_path(self.query_one("#ns-path", Input).value, self.directory), self.text()) # (typed relative: in the home)

  @cluster_work("create")
  def create(self, path, text):
    try:
      NS.create(path, text)
    except OSError as e:
      self.app.call_from_thread(self.notify, str(e), severity="error")
      return
    self.app.call_from_thread(self.dismiss, path)

  @on(Button.Pressed, "#ns-cancel")
  def action_cancel(self):
    self.dismiss(None)
