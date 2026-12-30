"""Shells and drives for the user's own terminal: the choice of the Shell buttons, the setup panel of a link and its
view (commands, password, state)"""

import socket

from rich.table import Table
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Markdown, RadioButton, RadioSet, Select, Static, Switch, TabbedContent, TabPane, TextArea
from ...resources import icons

from ...links import share
from ...links import linux as linhelper
from ...links.windows import winhelper
from ...config import load_config
from .dialogs import ConfirmScreen, copy_text

# what both frontends show of links (the terminal here, the web UI in web/link*.py): linkview.py. The names the
# screens and the tests use stay here
from ... import linkview as LV
from ...linkview import (CLOUDFLARE_NOTE, DIRECT_NOTE, EXTEND_CHOICES, HELPER_DOES, HELPER_TEXT, LINUX_TEXT, OTHER_PLACE, # noqa: F401
                         OWN_NOTE, PUBLIC_INTRO, PUBLIC_POINTS, RELAYS, WEB_INTRO, WEB_INTRO_CLOUDFLARE, WEB_UI_INTRO,
                         WEB_UI_INTRO_CLOUDFLARE, WEB_UI_STEP, clock, direct_setting, end_text, machine, relay_choice,
                         relay_setting, span, web_intro)

def rich(parts):
  """Parts (linkview.py: [(text, style)]) as a Text; one part: a Text of that style"""
  parts = list(parts)
  return Text(parts[0][0], style=parts[0][1]) if len(parts) == 1 else Text.assemble(*parts)

def web_ui_on(app):
  """The app's web UI runs (W started it): a web link's URL opens it (else the terminal page)"""
  return bool(getattr(getattr(app, "webui", None), "running", False))

def warning_text(relay, kind):
  return rich(LV.warning_text(relay, kind))

class ExtendScreen(ModalScreen[int | None]):
  """How much longer a link lives: a choice of durations, added to its end (from now, if it ended); dismissed with
  the seconds, or None"""
  DEFAULT_CSS = """
  ExtendScreen { align: center middle; }
  #ex-dialog { width: 70; max-width: 95%; height: auto; border: thick $accent; background: $surface; padding: 1 2; }
  #ex-title { text-style: bold; margin-bottom: 1; }
  #ex-row { height: auto; }
  #ex-row Label { padding: 1 1 0 0; }
  #ex-for { width: 1fr; }
  #ex-until { height: auto; margin-top: 1; }
  #ex-buttons { height: auto; align-horizontal: right; margin-top: 1; }
  #ex-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, link):
    super().__init__()
    self.link = link

  def compose(self) -> ComposeResult:
    with Vertical(id="ex-dialog"):
      yield Static(LV.extend_title(self.link), id="ex-title", markup=False)
      with Horizontal(id="ex-row"):
        yield Label("Longer by")
        yield Select(EXTEND_CHOICES, value=3600, allow_blank=False, id="ex-for")
      yield Static(id="ex-until")
      with Horizontal(id="ex-buttons"):
        yield Button("Cancel", id="ex-cancel", compact=True)
        yield Button("Extend", id="ex-ok", variant="primary", compact=True)

  def on_mount(self):
    self.show_until()
    self.query_one("#ex-for", Select).focus()

  @on(Select.Changed, "#ex-for")
  def show_until(self, event=None):
    seconds = self.query_one("#ex-for", Select).value
    self.query_one("#ex-until", Static).update(rich(LV.extend_text(self.link, seconds)))

  @on(Button.Pressed, "#ex-ok")
  def ok(self, event):
    event.stop()
    self.dismiss(self.query_one("#ex-for", Select).value)

  @on(Button.Pressed, "#ex-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)

def extend_link(screen, link, done=None):
  """Ask how much longer, then extend the link (and done())"""
  def chosen(seconds):
    if not seconds:
      return
    if not screen.app.link_manager.extend(link, seconds):
      screen.app.notify(LV.not_extended_text(link), severity="warning", timeout=8)
      return
    screen.app.notify(LV.extended_text(link), timeout=5)
    if done is not None:
      done()
  screen.app.push_screen(ExtendScreen(link), chosen)

class WebEndingScreen(ModalScreen):
  """A web link ends in a few minutes: it ends then, with its browsers (Extend lifetime…), or its relay ends its tunnel
  (pinggy's free hour: the web view gets a new address; nothing to extend)"""
  DEFAULT_CSS = """
  WebEndingScreen { align: center middle; }
  #we-dialog { width: 80; max-width: 95%; height: auto; border: thick $warning; background: $surface; padding: 1 2; }
  #we-title { text-style: bold; margin-bottom: 1; }
  #we-text { height: auto; margin-bottom: 1; }
  #we-buttons { height: auto; align-horizontal: right; }
  #we-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close")]

  def __init__(self, link, what, left):
    super().__init__()
    self.link, self.what, self.left = link, what, left

  def compose(self) -> ComposeResult:
    texts = LV.ending_texts(self.link, self.what, self.left)
    with Vertical(id="we-dialog"):
      yield Static(texts["title"], id="we-title", markup=False)
      yield Static(texts["text"], id="we-text", markup=False)
      with Horizontal(id="we-buttons"):
        yield Button(texts["close"], id="we-close", compact=True)
        yield Button(texts["window"], id="we-window", compact=True)
        if texts["extend"]:
          yield Button(texts["extend"], id="we-extend", variant="primary", compact=True)

  def on_mount(self):
    self.query_one("#we-extend" if self.what == "expiry" else "#we-close", Button).focus()

  @on(Button.Pressed, "#we-extend")
  def extend(self, event):
    event.stop()
    def done(seconds):
      if not seconds:
        return
      if not self.app.link_manager.extend(self.link, seconds):
        self.app.notify(LV.not_extended_text(self.link, web=True), severity="warning", timeout=8)
        self.dismiss()
        return
      self.app.notify(LV.extended_text(self.link, web=True), timeout=5)
      self.dismiss()
    self.app.push_screen(ExtendScreen(self.link), done)

  @on(Button.Pressed, "#we-window")
  def window(self, event):
    event.stop()
    self.dismiss()
    self.app.push_screen(LinkScreen(self.link))

  @on(Button.Pressed, "#we-close")
  def action_close(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss()

class ShellChoiceScreen(ModalScreen):
  """Where a shell opens: in slurp, or in the user's own terminal (a link). Asked every time. With nodes (a job's):
  also on which one (radio buttons; node: the one chosen first); dismissed with (where, node) then, else where."""
  DEFAULT_CSS = """
  ShellChoiceScreen { align: center middle; }
  #choice-dialog { width: 76; max-width: 95%; height: auto; border: thick $accent; background: $surface; padding: 1 2; }
  #choice-title { text-style: bold; margin-bottom: 1; }
  #choice-text { height: auto; margin-bottom: 1; }
  #choice-nodes { height: auto; max-height: 12; width: 1fr; margin-bottom: 1; }
  #choice-buttons { height: auto; align-horizontal: right; }
  #choice-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, title, nodes=None, node=None):
    super().__init__()
    self.title_text = title
    self.nodes = list(nodes) if nodes else None
    self.node = node if node in (self.nodes or []) else (self.nodes or [None])[0]

  def compose(self) -> ComposeResult:
    missing = share.available()
    with Vertical(id="choice-dialog"):
      yield Static(self.title_text, id="choice-title", markup=False)
      if self.nodes:
        yield Static(f"The node ({len(self.nodes)} of the job):", markup=False)
        with RadioSet(id="choice-nodes"):
          for name in self.nodes:
            yield RadioButton(name, value=name == self.node, name=name)
      yield Static(LV.shell_choice_text(missing), id="choice-text", markup=False)
      with Horizontal(id="choice-buttons"):
        yield Button("Cancel", id="choice-cancel", compact=True)
        yield Button("From your own terminal…", id="choice-own", disabled=bool(missing), compact=True)
        yield Button("In slurp", id="choice-slurp", variant="primary", compact=True)

  def on_mount(self):
    if self.nodes and len(self.nodes) > 1:
      nodes = self.query_one("#choice-nodes", RadioSet)
      try: # (the keys start at the node chosen, not at the first: Textual has no public way to say so)
        nodes._selected = self.nodes.index(self.node)
      except (AttributeError, ValueError):
        pass
      nodes.focus()
    else:
      self.query_one("#choice-slurp").focus()

  @on(RadioSet.Changed, "#choice-nodes")
  def node_changed(self, event):
    event.stop()
    self.node = event.pressed.name

  def result(self, where):
    return (where, self.node) if self.nodes else where

  @on(Button.Pressed, "#choice-slurp")
  def slurp_pressed(self, event):
    event.stop()
    self.dismiss(self.result("slurp"))

  @on(Button.Pressed, "#choice-own")
  def own_pressed(self, event):
    event.stop()
    self.dismiss(self.result("own"))

  @on(Button.Pressed, "#choice-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)

class LinkSetupScreen(ModalScreen):
  """The setup panel of a link: relay (with its warning), uses, expiry, password or key; for a drive read only.
  Dismissed with the link it started (or None)."""
  DEFAULT_CSS = """
  LinkSetupScreen { align: center middle; }
  #setup-dialog { width: 100; max-width: 98%; height: auto; max-height: 95%; border: thick $accent; background: $surface; padding: 0 1; }
  #setup-title { text-style: bold; margin: 1 0; }
  #setup-body { height: auto; max-height: 70vh; } /* (the buttons stay in view; the rest scrolls) */
  .setup-row { height: auto; margin-bottom: 1; }
  .setup-row Label { width: 14; padding-top: 1; }
  .setup-row Input, .setup-row Select { width: 1fr; }
  #setup-relays { width: 1fr; height: auto; border: none; padding: 0; }
  #setup-relays RadioButton { width: 1fr; }
  #setup-warning { height: auto; margin-bottom: 1; padding: 0 1; border: round $warning; }
  #setup-key { height: 5; display: none; }
  #setup-buttons { height: auto; align-horizontal: right; margin: 1 0; }
  #setup-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "cancel", "Cancel")]

  def __init__(self, kind, title, tab, argv, path="", read_only_argv=None, web=None):
    """kind "shell", "drive" or "web"; argv: () -> argv of a session; a drive: read_only_argv the same read only
    (None: not possible here); a web link: web = (port, token) of the web view"""
    super().__init__()
    self.kind, self.what, self.tab, self.argv, self.path, self.read_only_argv = kind, title, tab, argv, path, read_only_argv
    self.web = web

  def compose(self) -> ComposeResult:
    with Vertical(id="setup-dialog"):
      yield Static(LV.setup_title(self.kind, self.what), id="setup-title", markup=False)
      with VerticalScroll(id="setup-body"):
        if self.kind == "web":
          yield Static(web_intro(False, web_ui_on(self.app)), markup=False, classes="setup-row", id="setup-web-intro")
        if self.kind == "drive":
          yield Static(LV.drive_intro(self.path), markup=False, classes="setup-row")
          with Horizontal(classes="setup-row"):
            yield Label("Read only")
            yield Switch(value=False, id="setup-ro", disabled=self.read_only_argv is None,
                         tooltip=None if self.read_only_argv else LV.NO_READ_ONLY)
        chosen, text = relay_choice(relay_setting(self.kind))
        stored = load_config()
        with Horizontal(classes="setup-row"):
          yield Label("Relay")
          with RadioSet(id="setup-relays"):
            for rid, label, short in LV.relay_choices(self.kind):
              yield RadioButton(Text.assemble((label.ljust(19), "bold"), (short, "dim")), value=rid == chosen, id=f"setup-relay-{rid}")
        with Horizontal(classes="setup-row setup-for-custom"):
          yield Label(LV.FIELDS["custom"][0])
          yield Input(text if chosen == "custom" else str(stored.get("link_relay_custom") or ""), id="setup-relay",
                      placeholder=LV.FIELDS["custom"][1], tooltip=LV.FIELDS["custom"][2])
        with Horizontal(classes="setup-row setup-for-sshreach"):
          yield Label(LV.FIELDS["sshreach"][0])
          yield Input(text if chosen == "sshreach" else str(stored.get("link_sshreach") or ""), id="setup-sshreach",
                      placeholder=LV.FIELDS["sshreach"][1], tooltip=LV.FIELDS["sshreach"][2])
        if self.kind == "web": # (Tailscale: the way of a web link)
          with Horizontal(classes="setup-row setup-for-tailscale"):
            yield Label(LV.TAILSCALE_FIELD[0])
            ways = LV.tailscale_ways()
            way = text if chosen == "tailscale" and text in [v for v, _ in ways] else ""
            yield Select([(label, value) for value, label in ways], value=way, allow_blank=False, id="setup-tailscale",
                         tooltip=LV.TAILSCALE_FIELD[1])
        host, port = direct_setting()
        with Horizontal(classes="setup-row setup-for-direct"):
          yield Label(LV.FIELDS["host"][0])
          yield Input(host, id="setup-direct-host", placeholder=socket.getfqdn(), tooltip=LV.FIELDS["host"][2])
        with Horizontal(classes="setup-row setup-for-direct"):
          yield Label(LV.FIELDS["port"][0])
          yield Input(port, id="setup-direct-port", type="integer", placeholder=LV.FIELDS["port"][1], tooltip=LV.FIELDS["port"][2])
        yield Static(id="setup-warning")
        with Horizontal(classes="setup-row setup-ssh-only"):
          yield Label("Logins")
          yield Select(LV.USES, value=LV.default_uses(self.kind), allow_blank=False, id="setup-uses")
        with Horizontal(classes="setup-row"):
          yield Label("Expires after")
          yield Select(LV.expiry_choices(), value=share.DEFAULT_EXPIRY, allow_blank=False, id="setup-expiry")
        with Horizontal(classes="setup-row setup-ssh-only"):
          yield Label("Login with")
          with RadioSet(id="setup-auth"):
            for label, auth in LV.AUTH:
              yield RadioButton(label, value=auth == "password", id=f"setup-auth-{auth}")
        yield TextArea("", id="setup-key")
      with Horizontal(id="setup-buttons"):
        yield Button("Cancel", id="setup-cancel", compact=True)
        yield Button("Create link", id="setup-create", variant="primary", compact=True)

  def on_mount(self):
    self.show_warning()
    self.query_one("#setup-create", Button).focus()

  def chosen(self):
    """The id of the relay chosen (direct, sshj, serveo, pinggy, sshreach, custom)"""
    pressed = self.query_one("#setup-relays", RadioSet).pressed_button
    return pressed.id.removeprefix("setup-relay-") if pressed is not None else "sshj"

  def fields(self):
    """The texts of the relay choices' fields"""
    way = self.query("#setup-tailscale")
    return {"custom": self.query_one("#setup-relay", Input).value, "sshreach": self.query_one("#setup-sshreach", Input).value,
            "host": self.query_one("#setup-direct-host", Input).value, "port": self.query_one("#setup-direct-port", Input).value,
            "tailscale": way.first(Select).value if way else ""}

  def relay(self):
    """The relay setting of the link to make (direct: with the host and port of the fields); ValueError if not valid"""
    return LV.relay_from(self.chosen(), **self.fields())

  @on(RadioSet.Changed, "#setup-relays")
  @on(Input.Changed, "#setup-relay")
  @on(Input.Changed, "#setup-sshreach")
  @on(Input.Changed, "#setup-direct-host")
  @on(Input.Changed, "#setup-direct-port")
  @on(Select.Changed, "#setup-tailscale")
  def show_warning(self, event=None):
    if isinstance(event, Input.Changed) and event.input.id == "setup-relay" and event.input.has_focus and event.value.strip():
      # (typing ssh-j.com, direct://host:port ... into the custom field: that choice)
      target, host, port = LV.choice_typed(event.value)
      if host is not None:
        self.query_one("#setup-direct-host", Input).value, self.query_one("#setup-direct-port", Input).value = host, port
      button = self.query_one(f"#setup-relay-{target}", RadioButton)
      if not button.value:
        button.value = True
    chosen = self.chosen()
    shown = LV.shown_fields(chosen, self.kind)
    for rid in ("direct", "sshreach", "custom", "tailscale"):
      for row in self.query(f".setup-for-{rid}"):
        row.display = shown[rid]
    for row in self.query(".setup-ssh-only"): # (Cloudflare: no logins, no password; the address is the key)
      row.display = shown["ssh"]
    self.query_one("#setup-key", TextArea).display = shown["ssh"] and self.query_one("#setup-auth-key", RadioButton).value
    if self.kind == "web":
      self.query_one("#setup-web-intro", Static).update(web_intro(chosen if chosen in ("tailscale", "local") else chosen == "cloudflare", web_ui_on(self.app)))
    widget = self.query_one("#setup-warning", Static)
    parts, public, _relay = LV.setup_warning(self.kind, chosen, **self.fields()) # (not valid: what the choice is, then what is wrong)
    widget.update(rich(parts))
    widget.styles.border = ("round", "yellow" if public else "gray")

  @on(RadioSet.Changed, "#setup-auth")
  def auth_changed(self, event):
    self.query_one("#setup-key", TextArea).display = event.pressed.id == "setup-auth-key"

  @on(Button.Pressed, "#setup-create")
  def create(self, event):
    event.stop()
    try:
      relay = self.relay()
    except ValueError as e:
      self.notify(str(e), severity="error")
      return
    if LV.needs_download(relay): # (nothing is downloaded without asking)
      def answered(yes):
        if yes:
          self.make_link(relay)
      title, message, button = LV.download_question()
      self.app.push_screen(ConfirmScreen(title, message, button, variant="primary"), answered)
      return
    self.make_link(relay)

  def make_link(self, relay):
    uses = self.query_one("#setup-uses", Select).value
    expiry = self.query_one("#setup-expiry", Select).value
    try:
      link = LV.new_link(self.kind, self.what, self.tab, self.argv, self.read_only_argv, relay=relay, uses=uses, expiry=expiry,
                         by_key=self.query_one("#setup-auth-key", RadioButton).value, key=self.query_one("#setup-key", TextArea).text,
                         path=self.path, read_only=self.kind == "drive" and self.query_one("#setup-ro", Switch).value, web=self.web)
    except ValueError as e: # (no public key)
      self.notify(str(e), severity="error")
      return
    LV.keep_relay(self.kind, self.chosen(), relay) # (the relay is a setting: the next link uses it too)
    webui = getattr(self.app, "webui", None)
    if self.kind != "web" or webui is None:
      self.create_link(link)
      return
    # a web link: a token of its own first (before its URL shows anywhere: once the link ended, its URL opens nothing)
    create = self.query_one("#setup-create", Button)
    create.disabled = True
    def answered(result):
      token, why = result if result is not None else (None, "the request failed (see the log)")
      create.disabled = False
      if why is not None:
        self.notify(LV.no_link(why), severity="error")
        return
      if token:
        link.web_token = token
      self.create_link(link)
    from ...cluster.remote import in_background
    in_background(self, lambda: webui.link_token(link), answered, group="web-link", connection=None)

  def create_link(self, link):
    try:
      self.app.link_manager.create(link)
    except Exception as e:
      self.notify(LV.no_link(e), severity="error")
      return
    if link.local: # (the same machine: opened in a browser here at once; its window has it too)
      open_here(self.app, link)
    self.dismiss(link)

  @on(Button.Pressed, "#setup-cancel")
  def action_cancel(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)

def open_here(app, link):
  """A web link on the same machine, opened in a desktop browser on this machine (linkview.open_here): said when not"""
  from ...cluster.remote import in_background
  url = link.url()
  def done(why):
    if why:
      app.notify(LV.NOT_OPENED.format(why=why), severity="warning", timeout=10)
  in_background(app, lambda: LV.open_here(url), done, group="web-link", connection=None)

def link_times(link, now=None):
  """(started, valid) of a link in words (linkview.link_times), as Texts"""
  started, valid = LV.link_times(link, now)
  return Text(*started), Text(valid[0], style=valid[1])

def link_state(link, now=None):
  """(relay, logins): the state of a link in words (linkview.link_state), as Texts"""
  relay, logins = LV.link_state(link, now)
  return Text(relay[0], style=relay[1]), Text(logins[0], style=logins[1])

class LinkScreen(ModalScreen):
  """A link: its state, the commands for the user's terminal with copy buttons, the password, the host key; New
  password, Extend, Revoke"""
  DEFAULT_CSS = """
  LinkScreen { align: center middle; }
  #lv-dialog { width: 110; max-width: 98%; height: 92%; border: thick $accent; background: $surface; padding: 0 1; }
  #lv-title { text-style: bold; margin: 1 0 0 0; }
  #lv-body { height: 1fr; }
  #lv-state { height: auto; margin: 1 0; }
  #lv-warning { height: auto; padding: 0 1; border: round $warning; margin-bottom: 1; }
  #lv-commands, .lv-commands { height: auto; }
  .lv-command { height: auto; margin-bottom: 1; }
  .lv-command-title { text-style: bold; }
  .lv-command-text { background: $boost; padding: 0 1; width: 1fr; }
  .lv-command-note { color: $text-muted; }
  .lv-command Horizontal { height: auto; }
  .lv-command Button { min-width: 10; margin-left: 1; }
  #lv-helper { height: auto; border: round $accent; padding: 0 1; margin-bottom: 1; }
  #lv-helper Horizontal { height: auto; margin-top: 1; }
  #lv-helper Button { margin-right: 1; }
  #lv-buttons { height: auto; align-horizontal: right; margin: 1 0; }
  #lv-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close")]

  def __init__(self, link):
    super().__init__()
    self.link = link
    self.shown_commands = None

  def compose(self) -> ComposeResult:
    link = self.link
    with Vertical(id="lv-dialog"):
      yield Static(LV.link_title(link), id="lv-title", markup=False)
      with VerticalScroll(id="lv-body"):
        yield Static(id="lv-state")
        if share.is_public(link.relay):
          yield Static(warning_text(link.relay, link.kind), id="lv-warning")
        yield Vertical(id="lv-commands")
      with Horizontal(id="lv-buttons"):
        if link.auth == "password":
          yield Button("New password", id="lv-password", tooltip=LV.TIPS["password"], compact=True)
        yield Button("Extend lifetime…", id="lv-extend", compact=True, tooltip=LV.TIPS["extend"])
        yield Button(icons.label("revoke", "Revoke"), id="lv-revoke", variant="error", tooltip=LV.TIPS["revoke"], compact=True)
        yield Button("Close", id="lv-close", variant="primary", tooltip=LV.TIPS["close"], compact=True)

  def on_mount(self):
    self.refresh_view()
    self.set_interval(1, self.refresh_view)

  def refresh_view(self):
    if not self.is_mounted:
      return
    link = self.link
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold", no_wrap=True)
    grid.add_column()
    for label, parts in LV.link_rows(link, this_view=link.cloudflare and link.ready() and self.app.this_view_link(link),
                                     session_here=any(self.app.this_view(s) for s in link.live_sessions)):
      grid.add_row(label, rich(parts))
    extend = self.query("#lv-extend")
    if extend:
      extend.first().display = LV.can_extend(link)
    self.query_one("#lv-state", Static).update(grid)
    if link.auth == "password":
      self.query_one("#lv-password", Button).display = link.open()
    self.query_one("#lv-revoke", Button).disabled = link.finished
    # the commands, once the relay is ready (an own relay gives its port only then)
    key = LV.commands_key(link)
    if key == self.shown_commands:
      return
    self.shown_commands = key
    box = self.query_one("#lv-commands", Vertical)
    box.remove_children()
    if not link.ready():
      box.mount(Static(Text(LV.COMMANDS_WAIT, style="yellow")))
      return
    widgets = []
    if LV.helper_possible(link):
      widgets.append(Vertical(
        Static(LV.HELPER_TITLE, classes="lv-command-title"),
        Static(LV.helper_note(link), classes="lv-command-note"),
        Horizontal(Button("Open on my computer", id="lv-helper-open", variant="primary", compact=True),
                   Button(icons.label("copy", "Copy helper link"), id="lv-helper-copy", compact=True),
                   Button("Set up the helper…", id="lv-helper-setup", compact=True)),
        id="lv-helper"))
    for what, title, shown, note in LV.link_commands(link, web_ui_on(self.app)):
      widgets.append(Vertical(Static(title, classes="lv-command-title", markup=False),
                              Horizontal(Static(shown, classes="lv-command-text", markup=False),
                                         *([Button("Open", classes="lv-open", name=what, compact=True, tooltip=LV.OPEN_TIP)]
                                           if link.local and what.startswith("command ") else []),
                                         Button(icons.label("copy", "Copy"), classes="lv-copy", name=what, compact=True)),
                              *([] if what == "password" else [Static(note, classes="lv-command-note", markup=False)]), classes="lv-command"))
    box.mount(Vertical(*widgets, classes="lv-commands")) # (in a box of their own: those of before are there for a moment more, and two of
    # one name in a box ended slurp, at New password)

  @on(Button.Pressed, ".lv-copy")
  def copy_pressed(self, event):
    event.stop()
    found = LV.copy_text(self.link, event.button.name, web_ui_on(self.app))
    if found is not None:
      copy_text(self.app, *found)

  @on(Button.Pressed, ".lv-open")
  def open_pressed(self, event):
    """Open of a web link on the same machine: its address in a browser on this machine"""
    event.stop()
    found = LV.copy_text(self.link, event.button.name, web_ui_on(self.app))
    if found is not None:
      from ...cluster.remote import in_background
      def done(why):
        self.app.notify(LV.NOT_OPENED.format(why=why) if why else LV.OPENED, severity="warning" if why else "information", timeout=10)
      in_background(self.app, lambda: LV.open_here(found[0]), done, group="web-link", connection=None)

  @on(Button.Pressed, "#lv-helper-open")
  def helper_open(self, event):
    event.stop()
    url = winhelper.link_url(self.link)
    def done(ok, why):
      if ok:
        self.app.notify(LV.HELPER_OPENED, timeout=10)
      else:
        copy_text(self.app, url, LV.helper_label(self.link, why))
    self.app.open_on_client(url, done)

  @on(Button.Pressed, "#lv-helper-copy")
  def helper_copy(self, event):
    event.stop()
    copy_text(self.app, winhelper.link_url(self.link), LV.helper_label(self.link))

  @on(Button.Pressed, "#lv-helper-setup")
  def helper_setup(self, event):
    event.stop()
    self.app.push_screen(HelperSetupScreen())

  @on(Button.Pressed, "#lv-password")
  def new_password(self, event):
    event.stop()
    self.app.link_manager.new_password(self.link)
    self.refresh_view()

  @on(Button.Pressed, "#lv-extend")
  def extend(self, event):
    event.stop()
    extend_link(self, self.link, self.refresh_view)

  @on(Button.Pressed, "#lv-revoke")
  def revoke(self, event):
    event.stop()
    def done(yes):
      if yes:
        self.app.link_manager.revoke(self.link)
        self.refresh_view()
    title, message, button = LV.revoke_question(self.link, self.app.this_view_link(self.link), phones=self.app.webui.core.phones_known())
    self.app.push_screen(ConfirmScreen(title, Text.assemble(*message), button), done)

  @on(Button.Pressed, "#lv-close")
  def action_close(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss()

class HelperSetupScreen(ModalScreen):
  """How to set up the slurp helper on Windows or Linux: download the setup (web view) or copy the setup command"""
  DEFAULT_CSS = """
  HelperSetupScreen { align: center middle; }
  #hs-dialog { width: 110; max-width: 98%; height: 90%; border: thick $accent; background: $surface; padding: 0 1; }
  #hs-title { text-style: bold; margin: 1 0 0 0; }
  #hs-tabs { height: 1fr; }
  #hs-tabs TabPane { padding: 0; }
  .hs-body { height: 1fr; }
  .hs-buttons { height: auto; align-horizontal: right; margin: 1 0 0 0; }
  .hs-buttons Button { margin-left: 1; }
  #hs-buttons { height: auto; align-horizontal: right; margin: 1 0; }
  """
  BINDINGS = [Binding("escape", "close", "Close")]

  def compose(self) -> ComposeResult:
    with Vertical(id="hs-dialog"):
      yield Static(LV.HELPER_SETUP_TITLE, id="hs-title")
      with TabbedContent(id="hs-tabs"):
        for system, text, prefix, name, where in (("Windows", HELPER_TEXT, "hs", winhelper.SETUP_NAME, "PowerShell"),
                                                  ("Linux", LINUX_TEXT, "hs-linux", linhelper.SETUP_NAME, "a terminal")):
          with TabPane(system, id=f"{prefix}-tab"):
            with VerticalScroll(classes="hs-body"):
              yield Markdown(text.replace("{fingerprint}", share.host_fingerprint()).replace("{alias}", share.host_alias()))
            with Horizontal(classes="hs-buttons"):
              yield Button(icons.label("copy", "Copy the setup command"), id=f"{prefix}-copy", compact=True, tooltip=f"to paste into {where}")
              yield Button("Download the setup", id=f"{prefix}-download", variant="primary",
                           tooltip=f"{name}, in the browser that shows slurp now", compact=True)
      with Horizontal(id="hs-buttons"):
        yield Button("Close", id="hs-close", compact=True)

  def on_mount(self):
    for button in self.query(".hs-buttons Button").results(Button):
      if button.id.endswith("-download"):
        button.disabled = not self.app.on_client()

  @on(Button.Pressed, "#hs-download")
  def download(self, event):
    event.stop()
    def done(ok, why):
      if ok:
        self.app.notify(LV.helper_setup("Windows")["downloading"], timeout=10)
      else:
        self.app.notify(LV.no_download(why), severity="warning", timeout=10)
    self.app.deliver_to_client(winhelper.SETUP_NAME, winhelper.setup_file(), done)

  @on(Button.Pressed, "#hs-copy")
  def copy_command(self, event):
    event.stop()
    copy_text(self.app, winhelper.setup_command(), LV.helper_setup("Windows")["copied"])

  @on(Button.Pressed, "#hs-linux-download")
  def download_linux(self, event):
    event.stop()
    def done(ok, why):
      if ok:
        self.app.notify(LV.helper_setup("Linux")["downloading"], timeout=10)
      else:
        self.app.notify(LV.no_download(why), severity="warning", timeout=10)
    self.app.deliver_to_client(linhelper.SETUP_NAME, linhelper.setup_file(), done)

  @on(Button.Pressed, "#hs-linux-copy")
  def copy_linux_command(self, event):
    event.stop()
    copy_text(self.app, linhelper.setup_command(), LV.helper_setup("Linux")["copied"])

  @on(Button.Pressed, "#hs-close")
  def action_close(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss()

class DriveScreen(ModalScreen):
  """Map a directory: a directory of the tab's cluster as a drive. On this machine (where slurp runs: sshfs through
  the tab's session; the directory chosen from the tab's places, home, scratch, project, …, or typed in, and the
  mount point, remembered per tab) or on the user's own machine (a link). Dismissed with "link" for the latter."""
  DEFAULT_CSS = """
  DriveScreen { align: center middle; }
  #drive-dialog { width: 96; max-width: 98%; height: auto; max-height: 95%; border: thick $accent; background: $surface; padding: 0 1; }
  #drive-title { text-style: bold; margin: 1 0; }
  .drive-section { text-style: bold underline; margin-top: 1; }
  .drive-text { height: auto; margin-bottom: 1; }
  .drive-row { height: auto; margin-bottom: 1; }
  .drive-row Label { width: 12; padding-top: 1; }
  .drive-row Input { width: 1fr; }
  #drive-place { width: 24; margin-right: 1; }
  #drive-state { height: auto; margin-bottom: 1; }
  #drive-keep { margin-left: 12; }
  #drive-keep-text { height: auto; margin: 0 0 1 16; color: $text-muted; }
  .drive-buttons { height: auto; align-horizontal: right; margin-bottom: 1; }
  .drive-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close")]

  def __init__(self, cluster, home, local_reason=None):
    super().__init__()
    self.cluster, self.home, self.local_reason = cluster, home, local_reason

  def compose(self) -> ComposeResult:
    drive = self.app.drive_of(self.cluster)
    with Vertical(id="drive-dialog"):
      yield Static(icons.label("drive", LV.drive_title(self.cluster.name)), id="drive-title", markup=False)
      yield Static(LV.drive_here_title(), classes="drive-section", markup=False)
      yield Static(LV.drive_here_text(self.local_reason), classes="drive-text", markup=False)
      with Horizontal(classes="drive-row"):
        yield Label("Directory")
        yield Select([("Home", self.home), (OTHER_PLACE, OTHER_PLACE)], id="drive-place", allow_blank=False,
                     value=OTHER_PLACE if drive.remote and drive.remote != self.home else self.home,
                     disabled=bool(self.local_reason), tooltip=LV.DRIVE_FIELD_TIPS["place"])
        yield Input(drive.remote or self.home, id="drive-remote", disabled=bool(self.local_reason),
                    tooltip=LV.DRIVE_FIELD_TIPS["remote"])
      with Horizontal(classes="drive-row"):
        yield Label("Mount at")
        yield Input(drive.path, id="drive-path", disabled=bool(self.local_reason), tooltip=LV.DRIVE_FIELD_TIPS["path"])
      with Horizontal(classes="drive-row"):
        yield Label("Read only")
        yield Switch(value=drive.read_only, id="drive-ro", disabled=bool(self.local_reason))
      yield Checkbox(LV.DRIVE_KEEP_LABEL, value=drive.keep, id="drive-keep", disabled=bool(self.local_reason), compact=True)
      yield Static(LV.DRIVE_KEEP_TEXT, id="drive-keep-text", markup=False)
      yield Static(id="drive-state")
      with Horizontal(classes="drive-buttons"):
        yield Button("Unmount", id="drive-unmount", variant="error", compact=True)
        yield Button("Mount here", id="drive-mount", variant="primary", disabled=bool(self.local_reason), compact=True)
      yield Static(LV.DRIVE_OWN_TITLE, classes="drive-section")
      yield Static(LV.DRIVE_OWN_TEXT, classes="drive-text", markup=False)
      with Horizontal(classes="drive-buttons"):
        yield Button("Close", id="drive-close", compact=True)
        yield Button("Make a link…", id="drive-link", disabled=share.available() is not None,
                     tooltip=share.available(), compact=True)

  def on_mount(self):
    self.show_state()
    self.set_interval(0.5, self.show_state)
    if not self.local_reason:
      from .files import with_places
      with_places(self, self.cluster, self.show_places)

  places = ()

  def show_places(self, places):
    """The places of the tab (home, $SCRATCH, $PROJECT, …) in the list; the path shown picks its entry"""
    self.places = [(label, path) for label, path in places if path] or [("Home", self.home)]
    with self.prevent(Select.Changed): # (set by the program: no choice of the user, the path stays)
      self.query_one("#drive-place", Select).set_options([*self.places, (OTHER_PLACE, OTHER_PLACE)])
    self.match_place()

  def match_place(self):
    """The list shows the place of the path typed in, or Other"""
    select = self.query_one("#drive-place", Select)
    value = LV.place_of(self.query_one("#drive-remote", Input).value, self.places, self.home)
    if select.value != value:
      with self.prevent(Select.Changed): # (only what the user chooses changes the path; a flag cleared after the
        select.value = value             # next refreshes dropped a choice made before them)

  @on(Select.Changed, "#drive-place")
  def place_chosen(self, event):
    if event.value == OTHER_PLACE:
      self.query_one("#drive-remote", Input).focus()
    elif event.value != Select.BLANK:
      self.query_one("#drive-remote", Input).value = event.value

  @on(Input.Changed, "#drive-remote")
  def remote_changed(self, event):
    self.match_place()

  def show_state(self):
    if not self.is_mounted:
      return
    drive = self.app.drive_of(self.cluster)
    text = drive_state_text(drive)
    self.query_one("#drive-state", Static).update(text)
    ours = LV.drive_ours(LV.drive_data(drive))
    self.query_one("#drive-unmount", Button).display = ours
    self.query_one("#drive-mount", Button).display = not ours
    for widget in self.query("#drive-place, #drive-remote, #drive-path, #drive-keep"): # (what is mounted: changed after Unmount)
      widget.disabled = ours or bool(self.local_reason)

  @on(Button.Pressed, "#drive-mount")
  def mount_pressed(self, event):
    event.stop()
    path = self.query_one("#drive-path", Input).value.strip()
    if not path:
      self.notify(LV.NO_PATH, severity="error")
      return
    from .files import expand_path
    from ...cluster.remote import fs_isdir, in_background
    remote = expand_path(self.query_one("#drive-remote", Input).value or "~", self.home)
    read_only, cluster = self.query_one("#drive-ro", Switch).value, self.cluster
    keep = self.query_one("#drive-keep", Checkbox).value
    def checked(isdir):
      if isdir:
        self.app.mount_drive(cluster, path, read_only, remote, keep=keep)
      elif isdir is not None:
        self.notify(LV.no_directory(remote, cluster.name), severity="error")
    in_background(self, lambda: fs_isdir(remote), checked, group="drive-check",
                  connection=cluster.connection if cluster.destination else None)

  @on(Button.Pressed, "#drive-unmount")
  def unmount_pressed(self, event):
    event.stop()
    self.app.unmount_drive(self.cluster)

  @on(Button.Pressed, "#drive-link")
  def link_pressed(self, event):
    event.stop()
    self.dismiss("link")

  @on(Button.Pressed, "#drive-close")
  def action_close(self, event=None):
    if event is not None:
      event.stop()
    self.dismiss(None)

def drive_state_text(drive):
  """The state of a drive on this machine in words (linkview.drive_state_text), as a Text"""
  return rich(LV.drive_state_text(LV.drive_data(drive)))
