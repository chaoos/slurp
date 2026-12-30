"""The setup of a link in a browser (the TUI's LinkSetupScreen; slurp/linkview.py says what it shows): a shell or a
drive for the user's own terminal, or a web link (this slurp in a browser), with its relay and what that means, logins,
expiry, a password or a key, a drive read only; Create link makes it in the app (core.link_setup, core.link_create:
ui/webcore_links.py) and opens its window (web/linkwindow.py).

The dialog asks: only Cancel, Esc and a link made close it. What the app refuses (a relay that is not valid, a key that
is none, log in first, the session holder's refusal, …) is said in the dialog, which stays open with what was typed.
Nothing secret is typed or shown here: the link's password and the token of its URL are made by the app when the link
is, and only its window hands them out (Copy). A reload loses a setup that is not created yet."""

import asyncio

from .. import linkview as LV
from .help import help_corner

# what the terminal says of its own medium ("this terminal", "this very screen", "it shows an address"), and the web
# says in its own way (drafts, for Roman's OK): the third step of a web link's intro, and the intro of one through
# Cloudflare
WEB_STEP = ("  3. Open the URL in your browser: slurp's web UI, as this page (beside slurp's terminal: both work at the "
            "same time). With /terminal in place of / it shows slurp's terminal itself instead: one view of that is "
            "active at a time, so while another one is, the browser shows a lock screen with Take over.")
WEB_CLOUDFLARE = ("This slurp in your browser, from anywhere, through Cloudflare: once the link is made, its window has "
                  "an https:// address to copy; open it in any browser: slurp's web UI, as this page (beside slurp's "
                  "terminal: both work at the same time). With /terminal in place of / it shows slurp's terminal itself "
                  "instead: one view of that is active at a time, so while another one is, the browser shows a lock "
                  "screen with Take over.")
WEB_TAILSCALE = ("This slurp in your browser, on your devices in your tailnet: once the link is made, its window has an "
                 "address to copy; open it in a browser on such a device: slurp's web UI, as this page (beside slurp's "
                 "terminal: both work at the same time). With /terminal in place of / it shows slurp's terminal itself "
                 "instead: one view of that is active at a time, so while another one is, the browser shows a lock "
                 "screen with Take over.")
WEB_LOCAL = ("This slurp in a browser on this very machine (the one slurp runs on): once the link is made, its window "
             "has an address at localhost: Open opens it in this browser, or copy it into another one on this machine: "
             "slurp's web UI, as this page (beside slurp's terminal: both work at the same time). With /terminal in "
             "place of / it shows slurp's terminal itself instead: one view of that is active at a time, so while "
             "another one is, the browser shows a lock screen with Take over.")
CREATING = "creating the link…"
FIELD = "dense outlined stack-label"
WIDE = "width: min(104ch, 96vw); max-width: 96vw"
OPEN = set() # the pages (their client ids) with a setup open or being opened
BORDERS = {True: "1px solid var(--s-warn)", False: "1px solid var(--s-line)"} # (the warning's box: a relay of a third party, any other)


def web_intro(intro, cloudflare):
  """What the setup of a web link says about how it goes, in a browser: the terminal's (intro: core.link_setup's,
  through a relay) with the web's own third step, or the web's text for Cloudflare (cloudflare True), for Tailscale
  (cloudflare "tailscale"), for the same machine ("local")"""
  if cloudflare == "local":
    return WEB_LOCAL
  if cloudflare == "tailscale":
    return WEB_TAILSCALE
  if cloudflare:
    return WEB_CLOUDFLARE
  head, step, _ = intro.partition("  3. ")
  return head + WEB_STEP if step else intro

def relay_labels(relays):
  """The relay choices as the radio buttons say them: {id: its name and what it is in short}"""
  return {rid: f"{label}: {short}" for rid, label, short in relays}


async def open_setup(view, kind, uid=None, job=None, node=None):
  """The setup of a link, asked in a dialog: kind "shell" (of the tab uid; job, node: on that node of the running
  job), "drive" (of the tab uid) or "web" (this slurp; uid: the tab the page shows, None: none) -> the id of the link
  made (its window is open then), None: none made. One at a time in a page: a second click while the first one's
  setup is asked of the app or open does nothing (two dialogs, and the first to close said for the page that no web
  link's setup is open any more: the web view could stop under the second)"""
  key = view.client.id
  if key in OPEN:
    return None
  OPEN.add(key)
  try:
    made = await LinkSetup(view, kind, uid, job, node).ask()
  finally:
    OPEN.discard(key)
  if made is None or view.client.is_deleted:
    return made
  from .linkwindow import open_link
  await open_link(view, made)
  return made


class LinkSetup:
  """The setup of one link in one page: ask() -> the id of the link made, or None"""

  def __init__(self, view, kind, uid=None, job=None, node=None):
    self.view, self.core, self.kind, self.uid, self.job, self.node = view, view.core, kind, uid, job, node
    self.busy = False
    self.cloudflare = None # (a web link: what its box says of Cloudflare: looked up once, it has no fields)
    self.tailscale = {}    # what its box says of Tailscale, for each way (a shell's, a drive's: ""): asked once

  async def ask(self):
    from .job_actions import answer_of
    from .links import tell
    client = self.view.client
    web = self.kind == "web"
    try:
      if web: # (the web view does not stop while its setup is open, as under the terminal's)
        await self.core.web_setup_open(client.id)
      from .busy import opening
      data, closed = await opening(self.view, self.core.link_setup(self.uid, self.kind, self.job, self.node))
      if client.is_deleted or closed:
        return None
      if "error" in data:
        tell(data["error"], "warning")
        return None
      if any(rid == "cloudflare" for rid, _, _ in data["relays"]): # (it looks at files: not on this loop)
        self.cloudflare = await asyncio.to_thread(LV.setup_warning, self.kind, "cloudflare")
        if client.is_deleted:
          return None
      if any(rid == "tailscale" for rid, _, _ in data["relays"]): # (it asks Tailscale: not on this loop)
        ways = [v for v, _ in data.get("tailscale_ways") or [("", "")]] if web else [""]
        self.tailscale = await asyncio.to_thread(lambda: {w: LV.setup_warning(self.kind, "tailscale", tailscale=w) for w in ways})
        if client.is_deleted:
          return None
      self.build(data)
      end = None
      if not web and self.uid is not None: # (a link to a tab's shell or drive: its tab closed by another view, the setup goes with it)
        from .tabs import closes_with_tab
        end = closes_with_tab(self.view, self.uid, self.dialog)
      try:
        return await answer_of(self.dialog)
      finally:
        if end is not None:
          end()
    finally:
      if web:
        try:
          await self.core.web_setup_open(client.id, on=False)
        except RuntimeError: # (slurp is ending)
          pass

  def build(self, data):
    from nicegui import ui
    from .job_actions import asking
    kind, values = self.kind, data["values"]
    self.data, self.fqdn = data, values["fqdn"]
    offered = [rid for rid, _, _ in data["relays"]]
    chosen = values["chosen"] if values["chosen"] in offered else "sshj"
    with asking() as self.dialog, ui.card().style(WIDE).props('data-testid="link-setup"'):
      help_corner("LinkSetupScreen")
      ui.label(data["title"]).classes("text-weight-bold")
      with ui.column().classes("w-full gap-2 slurp-dialog-body").style("max-height: 72dvh; overflow-y: auto; flex-wrap: nowrap"): # (the buttons stay in view)
        self.intro = None
        if kind == "web":
          self.intro = ui.label(web_intro(data["intro"][0], self.address_kind(chosen))).style("white-space: pre-wrap") \
            .props('data-testid="link-setup-intro"')
        self.read_only = None
        if kind == "drive":
          ui.label(LV.drive_intro(data["path"]))
          self.read_only = ui.switch("Read only", value=False).props("dense")
          if not data["read_only"]: # (said beside it too: a switch that is disabled may show no tooltip)
            self.read_only.disable()
            self.read_only.tooltip(LV.NO_READ_ONLY)
            ui.label(f"Read only: {LV.NO_READ_ONLY}").classes("text-grey-7")
        ui.label("Relay").classes("text-grey-7")
        self.relays = ui.radio(relay_labels(data["relays"]), value=chosen, on_change=self.changed).props("dense").mark("link-relay")
        self.fields = {}
        for name in ("custom", "sshreach", "host", "port"):
          label, placeholder, tip = LV.FIELDS[name]
          self.fields[name] = ui.input(label, value=values[name], placeholder=self.fqdn if name == "host" else placeholder) \
            .props(FIELD).classes("w-full").tooltip(tip)
        ways = dict(data.get("tailscale_ways") or [("", "automatic")])
        self.way = ui.select(ways, label=LV.TAILSCALE_FIELD[0], value=values.get("tailscale") if values.get("tailscale") in ways else "",
                             on_change=self.changed).props(FIELD).classes("w-full").tooltip(LV.TAILSCALE_FIELD[1]).mark("link-way")
        self.warning = ui.element("div").classes("w-full q-pa-sm").style("border-radius: 4px").props('data-testid="link-setup-warning"')
        self.uses = ui.select({uses: label for label, uses in LV.USES}, label="Logins", value=data["uses"]).props(FIELD).classes("w-full")
        self.expiry = ui.select({seconds: label for label, seconds in LV.expiry_choices()}, label="Expires after", value=data["expiry"]) \
          .props(FIELD).classes("w-full")
        self.auth_label = ui.label("Login with").classes("text-grey-7")
        self.auth = ui.radio({auth: label for label, auth in LV.AUTH}, value="password", on_change=self.changed).props("dense").mark("link-auth")
        self.key = ui.textarea("Your public key", placeholder="ssh-ed25519 AAAA…").props(FIELD + ' autocomplete="off" spellcheck="false"') \
          .classes("w-full")
      self.result = ui.label("").classes("text-red-8").style("white-space: pre-wrap").props('data-testid="link-setup-result"')
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
        ui.space() # (Cancel at the left, the actions at the right)
        self.create_button = ui.button("Create link", on_click=self.create, color="primary").props("no-caps")
    self.fields["custom"].on_value_change(self.typed)
    for name in ("sshreach", "host", "port"):
      self.fields[name].on_value_change(self.changed)
    self.changed()
    self.dialog.open()

  # ---- what is chosen and typed
  def chosen(self):
    return self.relays.value or "sshj"

  def texts(self):
    """The texts of the relay choices' fields (Tailscale: the way of a web link)"""
    return {**{name: field.value or "" for name, field in self.fields.items()},
            "tailscale": (self.way.value or "") if self.kind == "web" else ""}

  def address_kind(self, chosen):
    """What the web intro is of: True (Cloudflare), "tailscale", "local" (the same machine), False (an SSH relay)"""
    return chosen if chosen in ("tailscale", "local") else chosen == "cloudflare"

  def relay_warning(self):
    """(parts, public, the relay or "": not valid) of the relay chosen and its fields (linkview.setup_warning)"""
    chosen = self.chosen()
    if chosen == "cloudflare" and self.cloudflare is not None:
      return self.cloudflare
    if chosen == "tailscale":
      return self.tailscale.get(self.texts()["tailscale"]) or ([("Tailscale: not asked", "red")], False, "")
    return LV.setup_warning(self.kind, chosen, **self.texts(), fqdn=self.fqdn)

  def typed(self, event=None):
    """Typing ssh-j.com, direct://host:port … into the custom relay's field: that choice"""
    text = (self.fields["custom"].value or "").strip()
    if text and self.chosen() == "custom":
      target, host, port = LV.choice_typed(text)
      if target != "custom" and target in self.relays.options:
        if host is not None:
          self.fields["host"].value, self.fields["port"].value = host, port
        self.relays.value = target # (its change shows the rest)
        return
    self.changed()

  def changed(self, event=None):
    """The rows of the relay chosen, the web link's intro and the box that says what the relay means"""
    from .job_actions import show_parts
    chosen = self.chosen()
    shown = LV.shown_fields(chosen, self.kind)
    self.way.visible = shown["tailscale"]
    self.fields["custom"].visible = shown["custom"]
    self.fields["sshreach"].visible = shown["sshreach"]
    self.fields["host"].visible = self.fields["port"].visible = shown["direct"]
    for element in (self.uses, self.auth_label, self.auth): # (Cloudflare, Tailscale's web link, the same machine: no logins, no password; the address is the key)
      element.visible = shown["ssh"]
    self.key.visible = shown["ssh"] and self.auth.value == "key"
    if self.intro is not None:
      self.intro.text = web_intro(self.data["intro"][0], self.address_kind(chosen))
    parts, public, _relay = self.relay_warning()
    show_parts(self.warning, parts)
    self.warning.style(f"border: {BORDERS[bool(public)]}")
    self.warning.props(f'data-public="{"yes" if public else "no"}"')
    if not self.busy: # (what was refused is of what was chosen and typed before)
      self.say("")

  def options(self, download=False):
    """What Create link sends (the app checks all of it again)"""
    by_key = self.auth.value == "key" and LV.shown_fields(self.chosen(), self.kind)["ssh"]
    return {"chosen": self.chosen(), **self.texts(), "fqdn": self.fqdn, "uses": self.uses.value, "expiry": self.expiry.value,
            "by_key": by_key, "key": (self.key.value or "") if by_key else "",
            "read_only": bool(self.read_only is not None and self.read_only.value), "download": download}

  def refusal(self):
    """Why Create link cannot go on with what is chosen and typed ("": it can; the app checks again)"""
    parts, _public, relay = self.relay_warning()
    if not relay: # (what is wrong is the box's last text)
      return parts[-1][0] if parts else LV.NO_RELAY
    if self.auth.value == "key" and LV.shown_fields(self.chosen(), self.kind)["ssh"]:
      return LV.key_refusal((self.key.value or "").strip())
    return ""

  def say(self, words, style="red"):
    from .joblist import STYLE_CLASS
    self.result.text = words
    self.result.classes(replace=STYLE_CLASS.get(style, ""))

  # ---- Create link
  async def create(self):
    """Create link: checked here, then made by the app (cloudflared that is not there: asked first, nothing is
    downloaded without); refused: said here, the dialog stays"""
    from .links import page_link
    from .scriptview import confirm
    if self.busy or self.dialog.is_deleted:
      return
    why = self.refusal()
    if why:
      self.say(why)
      return
    self.busy = True
    self.create_button.disable()
    self.say(CREATING, "dim")
    answer = {"error": "no answer"}
    try:
      download = False
      while True:
        try:
          answer = await self.core.link_create(self.uid, self.kind, self.options(download), by=page_link(self.view),
                                               job=self.job, node=self.node)
        except RuntimeError as e: # (slurp is ending)
          answer = {"error": str(e)}
        if self.view.client.is_deleted:
          return
        if self.dialog.is_deleted: # (closed meanwhile; a link made all the same is slurp's: its window, so that it is seen)
          if answer.get("link"):
            from .linkwindow import open_link
            with self.view.client:
              await open_link(self.view, answer["link"])
          return
        if answer.get("ask") != "download" or download:
          break
        if not await confirm(*answer["question"], color="primary"):
          answer = None # (declined: the setup stays, another relay can be chosen)
          break
        if self.dialog.is_deleted:
          return
        download = True
    finally:
      self.busy = False
      if not self.dialog.is_deleted:
        self.create_button.enable()
    if answer is None:
      self.say("")
    elif "link" in answer:
      self.dialog.submit(answer["link"])
    else:
      self.say(answer.get("error") or LV.no_link("no answer"))
