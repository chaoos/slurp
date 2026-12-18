"""An endpoint rclone reaches: S3 (AWS or S3-compatible: Ceph, MinIO, …), an SMB share (Windows, Samba), WebDAV
(Nextcloud, ownCloud, SharePoint, …): its settings, and its secrets (keys, a password, a token), which go to the
keyring only (never to a file of slurp); Test lists it, and with "as a destination" also writes a marker and deletes it"""

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Select, Static

from ...cluster.remote import in_background
from ... import endpointview as EV
from ...transfer import rclone as RC, secrets as S

# Its fields, its texts, what it checks and what Save makes of it are decided in slurp/endpointview.py (the web UI's
# form is the same): here the TUI's names for them
FIELDS, SECRET_FIELDS, TITLES, NOTES, DEFAULTS = EV.FIELDS, EV.SECRET_FIELDS, EV.TITLES, EV.NOTES, EV.DEFAULTS

class RcloneEndpointScreen(ModalScreen):
  """New or Edit… of an S3, SMB or WebDAV endpoint: dismissed with {"definition": EndpointDef, "keys": {name: value}}
  (keys: only those typed: an empty field keeps the one in the keyring), or None"""
  DEFAULT_CSS = """
  RcloneEndpointScreen { align: center middle; }
  #rc-dialog { width: 100; max-width: 96%; height: 90%; border: thick $accent; background: $surface; padding: 1 2; }
  #rc-title { text-style: bold; margin-bottom: 1; height: auto; }
  .rc-note { color: $text-muted; height: auto; }
  .rc-row { height: auto; margin-top: 1; }
  .rc-row Label { width: 18; }
  .rc-row Input, .rc-row Select { width: 1fr; }
  #rc-result { height: auto; margin-top: 1; }
  #rc-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #rc-buttons Button, #rc-buttons Checkbox { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, store, kind="s3", endpoint=None):
    super().__init__()
    self.store, self.endpoint = store, endpoint
    self.definition = endpoint.definition if endpoint is not None else None
    self.kind = self.definition.kind if self.definition is not None else kind

  def compose(self) -> ComposeResult:
    d = self.definition
    s = d.settings if d else {}
    have = set(d.secrets) - set(S.missing(d)) if d else set()
    with Vertical(id="rc-dialog"):
      yield Static(EV.rclone_title(self.kind, d.name if d else ""), id="rc-title")
      with VerticalScroll():
        yield Static(EV.rclone_note(self.kind, EV.ELSEWHERE), classes="rc-note")
        with Horizontal(classes="rc-row"):
          yield Label("Name")
          yield Input(d.name if d else "", placeholder=EV.NAME_HINT, id="rc-name")
        for key, label, hint, _required in FIELDS[self.kind]:
          with Horizontal(classes="rc-row"):
            yield Label(label)
            if isinstance(hint, list):
              yield Select([(v, v) for v in hint], value=s.get(key) or EV.default_of(key, hint), allow_blank=False, id=f"rc-{key}", compact=True)
            else:
              yield Input(str(s.get(key, "")), placeholder=hint, id=f"rc-{key}")
        for name, label, required in SECRET_FIELDS[self.kind]:
          with Horizontal(classes="rc-row"):
            yield Label(label)
            yield Input(password=True, placeholder=EV.secret_hint(name in have, required), id=f"rc-{name}")
        yield Static(id="rc-result")
      with Horizontal(id="rc-buttons"):
        yield Checkbox(EV.WRITE_LABEL, id="rc-write", compact=True, tooltip=EV.WRITE_TIP)
        yield Button("Test", id="rc-test", compact=True)
        yield Button("Cancel", id="rc-cancel", compact=True)
        yield Button("Save" if d else "Add", id="rc-save", variant="primary", compact=True)

  def on_mount(self):
    ok, why = RC.available()
    if not ok:
      self.say(why, "red")
    self.query_one("#rc-name", Input).focus()

  def say(self, words, style=""):
    self.query_one("#rc-result", Static).update(Text(words, style=style))

  def values(self, fields):
    """What the fields hold, by their keys"""
    return {field[0]: str(self.query_one(f"#rc-{field[0]}").value) for field in fields}

  def settings(self):
    return EV.rclone_settings(self.kind, self.values(FIELDS[self.kind]))

  def missing_setting(self, s):
    return EV.missing_setting(self.kind, s)

  def typed_keys(self):
    return EV.typed_keys(self.kind, self.values(SECRET_FIELDS[self.kind]))

  def keys(self):
    """The secrets to test with: those typed, else those in the keyring"""
    out = {}
    if self.definition is not None:
      out = {n: S.get(S.user(self.definition.id, n)) for n in self.definition.secrets}
    out.update(self.typed_keys())
    return {k: v for k, v in out.items() if v}

  def missing_secret(self, have):
    return EV.missing_secret(self.kind, have)

  @on(Button.Pressed, "#rc-test")
  def test(self, event):
    event.stop()
    s, keys = self.settings(), self.keys()
    refused = EV.test_refusal(self.kind, s, keys)
    if refused:
      self.say(refused, "yellow")
      return
    write = self.query_one("#rc-write", Checkbox).value
    self.say(EV.ASKING, "yellow")
    in_background(self, lambda: EV.rclone_test(self.kind, s, keys, write), lambda result: self.say(*EV.test_result(result)),
                  group="rc-test", name="the test", connection=None)

  @on(Button.Pressed, "#rc-save")
  def save(self, event):
    event.stop()
    keys = self.typed_keys()
    have = set(self.definition.secrets) - set(S.missing(self.definition)) if self.definition else set()
    definition, refused = EV.rclone_draft(self.kind, self.query_one("#rc-name", Input).value, self.settings(), keys, self.definition,
                                          self.store.defs, have, S.available())
    if refused:
      self.say(*refused)
      return
    self.dismiss({"definition": definition, "keys": keys})

  @on(Button.Pressed, "#rc-cancel")
  def cancel_pressed(self, event):
    event.stop()
    self.dismiss(None)

  def action_cancel(self):
    self.dismiss(None)
