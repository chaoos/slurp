"""Globus in the Transfers tab: the login (Globus's page in the browser, its code pasted back), a Globus endpoint (a
collection: searched by name or its id, a default folder, Test), and the link of a tab to a collection (which folder
of the tab is which folder of the collection)"""

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static

from ...cluster.remote import in_background
from ... import endpointview as EV
from ...transfer import globus as G
from ..widgets import ClickTable
from .dialogs import copy_text

# The texts, the steps and what the forms make are decided in slurp/endpointview.py (the web UI's dialogs are the same)
attempt = EV.attempt

class GlobusLoginScreen(ModalScreen):
  """Log in to Globus: its page in the browser, the code it shows pasted here; the refresh token goes to the keyring.
  Dismissed with True when logged in"""
  DEFAULT_CSS = """
  GlobusLoginScreen { align: center middle; }
  #gl-dialog { width: 100; max-width: 96%; height: auto; max-height: 90%; border: thick $accent; background: $surface; padding: 1 2; }
  #gl-title { text-style: bold; margin-bottom: 1; }
  .gl-note { color: $text-muted; height: auto; margin-bottom: 1; }
  .gl-row { height: auto; margin-bottom: 1; }
  .gl-row Input { width: 1fr; }
  .gl-row Button { margin-left: 1; }
  #gl-url { height: auto; margin-bottom: 1; }
  #gl-status { height: auto; }
  #gl-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #gl-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, collections=(), why=""):
    super().__init__()
    self.collections, self.why = list(collections), why
    self.login = None
    self.had_client = bool(G.client_id()) # (the app was there already: the login is not "step 2")

  def compose(self) -> ComposeResult:
    with Vertical(id="gl-dialog"):
      yield Static(EV.LOGIN_TITLE, id="gl-title")
      if self.why:
        yield Static(self.why, classes="gl-note")
      # step 1 (once): the Globus app slurp logs in as, its client id
      with Vertical(id="gl-step-client"):
        yield Static(Text.assemble(*EV.STEP_CLIENT), classes="gl-note")
        with Horizontal(classes="gl-row"):
          yield Button("Open the Globus developers page", id="gl-dev-open", compact=True)
          yield Button("Copy its link", id="gl-dev-copy", compact=True)
        with Horizontal(id="gl-client-row", classes="gl-row"):
          yield Input(G.client_id(), placeholder=EV.CLIENT_HINT, id="gl-client")
          yield Button("Use it", id="gl-client-use", variant="primary", compact=True)
      # step 2: the login
      with Vertical(id="gl-step-login"):
        yield Static(Text.assemble(*EV.login_note(machine=EV.ELSEWHERE)), id="gl-login-note", classes="gl-note")
        yield Static(id="gl-url")
        with Horizontal(classes="gl-row"):
          yield Button("Open the login page", id="gl-open", variant="primary", compact=True)
          yield Button("Copy its link", id="gl-copy", compact=True)
          yield Button("Another app…", id="gl-client-change", compact=True, tooltip=EV.OTHER_APP_TIP)
        with Horizontal(classes="gl-row"):
          yield Input(placeholder=EV.CODE_HINT, id="gl-code", password=True)
      yield Static(id="gl-status")
      with Horizontal(id="gl-buttons"):
        yield Button("Cancel", id="gl-cancel", compact=True)
        yield Button("Log in", id="gl-done", variant="primary", compact=True)

  DEVELOPERS = EV.DEVELOPERS

  def on_mount(self):
    self.prepare()

  def prepare(self, change=False):
    """Step 1 while there is no client id (or change: another one), else step 2: the login page of that app"""
    have = bool(G.client_id()) and not change
    q = self.query_one
    q("#gl-step-client").display = not have
    q("#gl-step-login").display = q("#gl-done").display = have
    q("#gl-title", Static).update(EV.LOGIN_TITLE if have else EV.LOGIN_TITLE_APP)
    if not have:
      self.login = None
      self.status("")
      q("#gl-client", Input).focus()
      return
    try:
      self.login = G.Login(self.collections)
    except G.GlobusError as e:
      self.status(e.words, "red")
      return
    url = self.login.url()
    q("#gl-login-note", Static).update(Text.assemble(*EV.login_note(change or not self.had_client, EV.ELSEWHERE)))
    q("#gl-url", Static).update(Text.assemble(("The login page: ", "bold"), (url, "underline")))
    self.status(EV.consent_words(len(self.login.collections)), "dim")
    q("#gl-open", Button).focus()

  def status(self, words, style=""):
    self.query_one("#gl-status", Static).update(Text(words, style=style))

  @on(Button.Pressed, "#gl-client-use")
  @on(Input.Submitted, "#gl-client")
  def client_set(self, event):
    event.stop()
    value = self.query_one("#gl-client", Input).value.strip()
    if not G.collection_id(value):
      self.status(EV.CLIENT_REFUSAL, "red")
      return
    G.set_client_id(G.collection_id(value))
    self.prepare()

  @on(Button.Pressed, "#gl-client-change")
  def client_change(self, event):
    event.stop()
    self.had_client = False
    self.prepare(change=True)

  @on(Button.Pressed, "#gl-dev-open")
  def dev_open(self, event):
    event.stop()
    self.app.open_url(self.DEVELOPERS)
    self.status(EV.DEVELOPERS_OPENED, "dim")

  @on(Button.Pressed, "#gl-dev-copy")
  def dev_copy(self, event):
    event.stop()
    copy_text(self.app, self.DEVELOPERS, "the link of the Globus developers page")

  @on(Button.Pressed, "#gl-open")
  def open_pressed(self, event):
    event.stop()
    if self.login is not None:
      self.app.open_url(self.login.url())
      self.status(EV.LOGIN_OPENED, "dim")
      self.query_one("#gl-code", Input).focus()

  @on(Button.Pressed, "#gl-copy")
  def copy_pressed(self, event):
    event.stop()
    if self.login is not None:
      copy_text(self.app, self.login.url(), "the login link")

  @on(Button.Pressed, "#gl-done")
  @on(Input.Submitted, "#gl-code")
  def done_pressed(self, event):
    event.stop()
    code = self.query_one("#gl-code", Input).value.strip()
    if self.login is None or not code:
      self.status(EV.NO_CODE, "yellow")
      return
    self.status(EV.LOGGING_IN, "yellow")
    login = self.login
    def finished(result):
      ok, why = result or (None, "?")
      if why:
        self.status(why, "red")
        return
      message, _severity, title, seconds = EV.LOGGED_IN
      self.app.notify(message, title=title, timeout=seconds)
      self.dismiss(True)
    in_background(self, attempt(lambda: login.finish(code)), finished, group="gl-login", name="the Globus login", connection=None)

  @on(Button.Pressed, "#gl-cancel")
  def cancel_pressed(self, event):
    event.stop()
    self.dismiss(False)

  def action_cancel(self):
    self.dismiss(False)


class GlobusEndpointScreen(ModalScreen):
  """A Globus endpoint (new or edited: its name, its collection, its default folder), or the link of a tab to a
  collection (tab: the tab's endpoint). Dismissed with {"definition": EndpointDef} / {"link": dict | None (removed)},
  or None"""
  DEFAULT_CSS = """
  GlobusEndpointScreen { align: center middle; }
  #ge-dialog { width: 110; max-width: 96%; height: 92%; border: thick $accent; background: $surface; padding: 1 2; }
  #ge-title { text-style: bold; margin-bottom: 1; height: auto; }
  .ge-note { color: $text-muted; height: auto; }
  .ge-row { height: auto; margin-top: 1; }
  .ge-row Label { width: 22; padding-top: 0; }
  .ge-row Input { width: 1fr; }
  .ge-row Button { margin-left: 1; }
  #ge-results { height: 8; margin-top: 1; }
  #ge-login-text { width: 1fr; height: auto; }
  #ge-chosen, #ge-test-result, #ge-suggest { height: auto; margin-top: 1; }
  #ge-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #ge-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, store, endpoint=None, tab=None, suggestion=""):
    super().__init__()
    self.store, self.endpoint, self.tab = store, endpoint, tab
    d = endpoint.definition if endpoint is not None else None
    self.link = dict(store.links.get(tab.id) or {}) if tab is not None else {}
    settings = d.settings if d is not None else self.link
    self.collection = EV.collection_of(settings)
    self.suggestion, self.suggestion_parts = EV.suggestion(suggestion)
    self.suggestion_text = suggestion
    self.found = []

  def compose(self) -> ComposeResult:
    d = self.endpoint.definition if self.endpoint is not None else None
    with Vertical(id="ge-dialog"):
      yield Static(EV.globus_title(self.tab.name if self.tab is not None else None, d.name if d else ""), id="ge-title")
      with VerticalScroll():
        yield Static(EV.GLOBUS_NOTE + (EV.GLOBUS_TAB_NOTE if self.tab is not None else ""), classes="ge-note")
        with Horizontal(classes="ge-row"):
          yield Static(id="ge-login-text")
          yield Button("Log in to Globus", id="ge-login", compact=True)
        if self.tab is None:
          with Horizontal(classes="ge-row"):
            yield Label("Name")
            yield Input(d.name if d else "", placeholder=EV.GLOBUS_NAME_HINT, id="ge-name")
        with Horizontal(classes="ge-row"):
          yield Label(EV.SEARCH_LABEL)
          yield Input(placeholder=EV.SEARCH_HINT, id="ge-search")
          yield Button("Search", id="ge-search-go", compact=True)
        yield ClickTable(id="ge-results", cursor_type="row", zebra_stripes=True)
        yield Static(id="ge-suggest", classes="ge-note")
        yield Static(id="ge-chosen")
        if self.tab is None:
          with Horizontal(classes="ge-row"):
            yield Label("Its folder")
            yield Input((d.settings.get("path") if d else "") or "", placeholder=EV.FOLDER_HINT, id="ge-path")
        else:
          with Horizontal(classes="ge-row"):
            yield Label(f"A folder on {self.tab.name}")
            yield Input(self.link.get("tab_path", ""), placeholder=EV.TAB_FOLDER_HINT, id="ge-tab-path")
          with Horizontal(classes="ge-row"):
            yield Label(EV.COLLECTION_FOLDER_LABEL)
            yield Input(self.link.get("collection_path", ""), placeholder=EV.COLLECTION_FOLDER_HINT, id="ge-coll-path")
          yield Static(EV.LINK_NOTE, classes="ge-note")
        yield Static(id="ge-test-result")
      with Horizontal(id="ge-buttons"):
        yield Button("Test", id="ge-test", compact=True, tooltip=EV.GLOBUS_TEST_TIP)
        if self.tab is not None and self.link:
          yield Button(EV.UNLINK, id="ge-unlink", variant="error", compact=True)
        yield Button("Cancel", id="ge-cancel", compact=True)
        yield Button("Save" if d or self.link else "Add", id="ge-save", variant="primary", compact=True)

  def on_mount(self):
    table = self.query_one("#ge-results", ClickTable)
    for key, label in EV.RESULT_COLUMNS:
      table.add_column(label, key=key)
    table.display = False
    if self.suggestion_parts and not self.collection:
      self.query_one("#ge-suggest", Static).update(Text.assemble(*self.suggestion_parts))
      if self.suggestion:
        self.query_one("#ge-search", Input).value = self.suggestion
    self.show_login()
    self.show_chosen()
    self.query_one("#ge-name" if self.tab is None else "#ge-search", Input).focus()

  def show_login(self):
    ok, why = G.available()
    text = self.query_one("#ge-login-text", Static)
    button = self.query_one("#ge-login", Button)
    parts, label = EV.globus_login_row(ok, why, ok and G.logged_in())
    text.update(Text.assemble(*parts))
    if label is None:
      button.display = False
    else:
      button.label = label

  def show_chosen(self):
    c = self.collection
    self.query_one("#ge-chosen", Static).update(Text.assemble(*EV.chosen_parts(c, G.consented() if c and c.get("needs_consent") else ())))

  @on(Button.Pressed, "#ge-login")
  def login_pressed(self, event):
    event.stop()
    self.app.push_screen(GlobusLoginScreen(EV.wanted_consents(self.collection)), lambda ok: self.show_login() or self.show_chosen())

  @on(Button.Pressed, "#ge-search-go")
  @on(Input.Submitted, "#ge-search")
  def search(self, event):
    event.stop()
    text = self.query_one("#ge-search", Input).value.strip()
    if not text:
      return
    result_box = self.query_one("#ge-test-result", Static)
    result_box.update(Text(EV.ASKING_GLOBUS, style="yellow"))
    def found(result):
      collections, why = result or (None, "?")
      if why:
        result_box.update(Text(why, style="red"))
        return
      result_box.update("" if collections else Text(EV.NOTHING_FOUND, style="yellow"))
      self.found = collections
      table = self.query_one("#ge-results", ClickTable)
      table.clear()
      for c in collections:
        row = EV.result_row(c)
        table.add_row(Text(row["name"], style="bold"), row["type"], row["owner"], row["id"], key=c["id"])
      table.display = bool(collections)
      if len(collections) == 1:
        self.choose(collections[0])
    in_background(self, attempt(lambda: G.search(G.client(), text)), found, group="ge-search", name="the Globus search", connection=None)

  @on(ClickTable.RowSelected, "#ge-results")
  def picked(self, event):
    event.stop()
    c = next((c for c in self.found if c["id"] == event.row_key.value), None)
    if c is not None:
      self.choose(c)

  def choose(self, c):
    self.collection = EV.chosen(c)
    if self.tab is None:
      name = self.query_one("#ge-name", Input)
      if not name.value.strip():
        name.value = c["name"][:40]
    self.show_chosen()

  def settings(self):
    if self.tab is None:
      return EV.globus_settings(self.collection, {"path": self.query_one("#ge-path", Input).value})
    return EV.globus_settings(self.collection, {"tab_path": self.query_one("#ge-tab-path", Input).value,
                                                "collection_path": self.query_one("#ge-coll-path", Input).value}, tab=True)

  @on(Button.Pressed, "#ge-test")
  def test(self, event):
    event.stop()
    s = self.settings()
    box = self.query_one("#ge-test-result", Static)
    if not s["collection"]:
      box.update(Text(EV.CHOOSE_FIRST, style="yellow"))
      return
    box.update(Text(EV.ASKING_GLOBUS, style="yellow"))
    def tested(result):
      value, why = result or (None, "?")
      if why:
        box.update(Text(f"✗ {why}", style="red"))
        return
      info, n = value
      self.collection.update(name=info["name"], needs_consent=info["needs_consent"])
      self.show_chosen()
      box.update(Text(EV.globus_tested(info, EV.globus_folder(s), n), style="green"))
    in_background(self, attempt(lambda: EV.globus_test(s)), tested, group="ge-test", name="the Globus test", connection=None)

  @on(Button.Pressed, "#ge-save")
  def save(self, event):
    event.stop()
    s = self.settings()
    box = self.query_one("#ge-test-result", Static)
    if not s["collection"]:
      box.update(Text(EV.CHOOSE_TO_SAVE, style="yellow"))
      return
    if self.tab is not None:
      self.dismiss({"link": s})
      return
    definition, refused = EV.globus_draft(self.query_one("#ge-name", Input).value, s, self.endpoint.definition if self.endpoint is not None else None,
                                          self.store.defs)
    if refused:
      box.update(Text(refused[0], style=refused[1]))
      return
    self.dismiss({"definition": definition})

  @on(Button.Pressed, "#ge-unlink")
  def unlink(self, event):
    event.stop()
    self.dismiss({"link": None})

  @on(Button.Pressed, "#ge-cancel")
  def cancel_pressed(self, event):
    event.stop()
    self.dismiss(None)

  def action_cancel(self):
    self.dismiss(None)
