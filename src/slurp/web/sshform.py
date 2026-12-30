"""The SSH form in a browser (the TUI's AddClusterScreen, SiteClusterScreen and SshCheckScreen; slurp/sshform.py says
what they show): a new tab (Add) or a tab's SSH settings (Save), with From a site (the chooser of the site packs'
clusters: web/sitepick.py), the full settings, Browse… for an identity file on the machine slurp runs on
(web/sshbrowse.py: names only), Run before login, what applies (~/.ssh/config, ssh -G), and Test: the check of the
connection in a terminal of this page (web/sshcheck.py).

The form asks: only its buttons and Esc close it. What it shows and what its values make is the app's
(ui/webcore_tabs.py: core.ssh_form, ssh_site, ssh_marks, ssh_validate, ssh_config, ssh_check; everything that looks at
the machine slurp runs on is asked there), and Add and Save are the app's too (core.tab_add, core.tab_save, with the
web link the page came through: the app logs it and says to every view who did it, with a command typed here). What the
app refuses (a port that is none, a name another tab has, settings another view saved meanwhile, …) is said in the
form, which stays open with what was typed. A tab's form goes when another view closes its tab. Nothing secret is typed here: the paths of the identity files, the command
before the login and the ssh options are settings; a passphrase or a password is asked by the check's terminal or the
tab's login. A reload loses a form that is not saved."""

import asyncio

from . import theme
from .. import sshform as SF
from .help import help_corner

# what the web says in its own way (drafts, for Roman's OK): the terminal shows what applies without a title of its own
# (it is its machine's), and says nowhere that a ProxyCommand runs where ssh runs
APPLIES = "What applies on the machine slurp runs on"
OPTIONS_NOTE = "ssh runs on the machine slurp runs on: a ProxyCommand is a command there"
ADDING, SAVING = "adding the tab…", "saving…"
FIELD = "dense outlined stack-label"
WIDE = "width: min(104ch, 96vw); max-width: 96vw"
MARKS = {"": "", "required": "outline: 2px solid var(--s-warn); border-radius: 4px", # (the terminal's yellow and red borders)
         "missing": "outline: 2px solid var(--s-err); border-radius: 4px"}
MARKS_AFTER = 0.25  # seconds the typing pauses before the marks are asked (the app looks whether the identity files are there)
CONFIG_AFTER = 0.6  # …before what applies is asked (as the terminal)
CONFIG_KEYS = ("destination", "host", "user", "port", "jump", "identities", "options") # (what ssh -G is asked with)


class SshForm:
  """The form of one tab in one page: ask() -> a new tab's uid (None: none added), or whether a tab's settings were
  saved. data: core.ssh_form's"""

  def __init__(self, view, data):
    self.view, self.core, self.data, self.uid = view, view.core, data, data["uid"]
    self.mark = data["mark"]           # (a tab's settings as the form opened with them: Save looks again)
    self.sites = data["sites"]
    self.site = None                   # the site's cluster chosen in From a site (its pack's entry)
    self.site_user = ""                # the user the site's jump host and command followed last
    self.red = set()                   # the fields marked red now
    self.anyway = False                # Add (Save) and Test say "… anyway": the next click goes on
    self.busy = False
    self.timers, self.asked = {}, {"marks": 0, "config": 0}
    self.user_wanted, self.user_runs = None, False

  async def ask(self):
    from .job_actions import answer_of
    self.build()
    end = None
    if self.uid is not None: # (its tab closed while the form is open: said, the form goes)
      end = self.view.hub.subscribe(self.view.client, None, "tabs", lambda _rows=None: self.tabs_changed())
    self.dialog.open()
    try:
      return await answer_of(self.dialog)
    finally:
      if end is not None:
        end()
      for timer in self.timers.values():
        timer.cancel()
      self.timers.clear()

  # ---- what it shows
  def build(self):
    from nicegui import ui
    from .job_actions import asking, show_parts
    data, values = self.data, self.data["values"]
    tab = self.uid is not None
    self.fields, self.hints = {}, {}
    def field(key, label, placeholder, **kw):
      self.fields[key] = ui.input(label, value=values[key], placeholder=placeholder, **kw).props(FIELD + ' spellcheck="false"').classes("col-grow")
      self.fields[key].on_value_change(lambda _e, key=key: self.changed(key))
      return self.fields[key]
    def hint(key):
      self.hints[key] = ui.label("").classes("text-red-8 q-ml-sm").props(f'data-testid="ssh-hint-{key}"')
      self.hints[key].visible = False
    with asking() as self.dialog, ui.card().style(WIDE).props('data-testid="ssh-form"') as self.card:
      help_corner("AddClusterScreen")
      ui.label(data["title"]).classes("text-weight-bold")
      with ui.column().classes("w-full gap-2 slurp-dialog-body").style("max-height: 72dvh; overflow-y: auto; flex-wrap: nowrap"): # (the buttons stay in view)
        ui.label(SF.NOTE).classes("text-grey-7")
        self.site_name = self.site_info = self.clear_button = None
        if self.sites:
          with ui.row().classes("w-full items-center no-wrap gap-2"):
            ui.label(SF.SITE_LABEL).classes("text-grey-7")
            self.site_name = ui.element("div").classes("col-grow").props('data-testid="ssh-site"')
            ui.button("Choose…", on_click=self.pick_site).props("no-caps dense flat").tooltip(SF.site_choose_tip(len(self.sites)))
            self.clear_button = ui.button("Clear", on_click=self.clear_site).props("no-caps dense flat").tooltip(SF.SITE_CLEAR_TIP)
            self.clear_button.visible = False
          show_parts(self.site_name, SF.site_name_parts(None))
          self.site_info = ui.element("div").classes("w-full q-pa-sm").style("border-left: 4px solid var(--s-accent)").props('data-testid="ssh-site-info"')
          self.site_info.visible = False
        with ui.row().classes("w-full"):
          field("name", *SF.NAME).props(theme.AUTOFOCUS if not data["full"] else "")
        with ui.row().classes("w-full"):
          field("destination", *SF.DESTINATION, autocomplete=list(data["hosts"]))
        ui.label(data["hint"]).classes("text-grey-7").props('data-testid="ssh-hosts-hint"')
        with ui.expansion(SF.FULL_TITLE, value=bool(data["full"])).classes("w-full").props("dense") as self.full, ui.column().classes("w-full gap-2"):
          for label, key, placeholder in SF.FIELDS:
            with ui.row().classes("w-full items-center no-wrap gap-2"):
              field(key, label, placeholder).props(theme.AUTOFOCUS if data["full"] and key == "host" else "")
              if key == "identities":
                ui.button("Browse…", on_click=self.browse_identity).props("no-caps dense flat").tooltip(SF.BROWSE_TIP)
            hint(key)
          ui.label(SF.OPTIONS_LABEL).classes("text-grey-7")
          self.options = ui.textarea(value=values["options"], on_change=lambda: self.changed("options")) \
            .props('dense outlined spellcheck="false" input-style="font-family: monospace; white-space: pre; min-height: 5.5em"').classes("w-full")
          ui.label(OPTIONS_NOTE).classes("text-grey-7").props('data-testid="ssh-options-note"')
        with ui.row().classes("w-full"):
          field("pre_login", *SF.PRE_LOGIN).tooltip(SF.web_words(SF.PRE_LOGIN_TIP))
        hint("pre_login")
        self.fallback = ui.checkbox(SF.FALLBACK_LABEL, value=bool(values["pre_login_fallback"])).props("dense")
        self.config = None
        if tab:
          ui.label(APPLIES).classes("text-grey-7 text-weight-bold")
          self.config = ui.element("div").classes("w-full q-pa-sm rounded-borders").style("border: 1px solid var(--s-line); font-family: monospace") \
            .props('data-testid="ssh-config"')
          show_parts(self.config, data.get("config") or [])
      self.result = ui.label("").classes("text-red-8").style("white-space: pre-wrap").props('data-testid="ssh-form-result"')
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"): # (as the endpoints' forms: Cancel; Test, Add)
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("flat no-caps")
        ui.space() # (Cancel at the left, the actions at the right)
        self.test_button = ui.button("Test", on_click=self.test).props("flat no-caps").tooltip(SF.TEST_TIP)
        self.confirm_label = "Save" if tab else "Add"
        self.confirm_button = ui.button(self.confirm_label, on_click=self.confirm, color="primary").props("no-caps") \
          .tooltip(SF.SAVE_TIP if tab else SF.ADD_TIP)
    for key in ("name", "destination"): # (as the terminal: Enter in them is Add, or Save)
      self.fields[key].on("keydown.enter", self.confirm)
    if tab and data["full"]: # (an identity file of its settings that is not there (any more): red at once)
      self.later("marks", 0, self.ask_marks)

  def values(self):
    """The form as filled in (sshform.py's values; the app checks all of it again)"""
    return {**{key: field.value or "" for key, field in self.fields.items()}, "options": self.options.value or "",
            "pre_login_fallback": bool(self.fallback.value)}

  def say(self, words, style="red"):
    """The form's line over its buttons: what was refused"""
    from .joblist import STYLE_CLASS
    self.result.text = words
    self.result.classes(replace=STYLE_CLASS.get(style, ""))

  def gone(self):
    return self.dialog.is_deleted or self.view.client.is_deleted

  async def call(self, name, *args, **kw):
    """A command of the app -> its answer ({"error": why} when slurp is ending)"""
    try:
      return await getattr(self.core, name)(*args, **kw)
    except RuntimeError as e:
      return {"error": str(e) or "slurp is ending"}

  def later(self, what, seconds, work):
    """work() (a coroutine function) once the typing paused for that long; asked again meanwhile: from then"""
    timer = self.timers.pop(what, None)
    if timer is not None:
      timer.cancel()
    def run():
      self.timers.pop(what, None)
      if not self.gone():
        asyncio.ensure_future(work())
    self.timers[what] = asyncio.get_running_loop().call_later(seconds, run)

  def working(self, on):
    self.busy = on
    for button in (self.test_button, self.confirm_button):
      button.set_enabled(not on)

  def tabs_changed(self):
    """(a tab's form) Its tab was closed meanwhile, in some view: the form goes, with what is open over it, as closed
    without an answer (every browser is told who closed the tab: nothing more is said, as of every dialog of a tab)"""
    from nicegui import ui
    if self.dialog.is_deleted or self.uid in self.view.rows:
      return
    for inner in [e for e in self.card.descendants() if isinstance(e, ui.dialog) and e.value]: # (Browse…)
      inner.submit(None)
    self.dialog.submit(False)

  # ---- what is typed
  def changed(self, key):
    """A field changed: what was refused is of what was typed before; a field to fill in: its mark follows (emptied:
    yellow again, red only after the next Add or Test; an identity file: red at once while it is not there); the user
    of a site's cluster: its jump host and command follow; a tab's: what applies follows"""
    if not self.busy:
      self.say("")
    if key in self.hints and (self.site is not None or key == "identities"):
      if not (self.fields[key].value or "").strip():
        self.red.discard(key)
      self.later("marks", MARKS_AFTER, self.ask_marks)
    if key == "user" and self.site is not None:
      self.user_wanted = (self.fields["user"].value or "").strip()
      if not self.user_runs:
        asyncio.ensure_future(self.follow_user())
    if self.config is not None and key in CONFIG_KEYS:
      self.later("config", CONFIG_AFTER, self.ask_config)

  async def ask_marks(self):
    """The marks of the fields to fill in, as the form is now"""
    self.asked["marks"] += 1
    asked = self.asked["marks"]
    found = await self.call("ssh_marks", self.values(), (self.site or {}).get("id"), red=sorted(self.red))
    if asked == self.asked["marks"] and not self.gone(): # (else: typed on meanwhile, a newer answer comes)
      self.show_marks(found)

  def show_marks(self, found):
    """The fields to fill in: yellow while empty, red after Add or Test without it or when wrong, with what to fill in
    or what is wrong below a red one -> the keys marked. None marked any more: the buttons as they were"""
    marks = found.get("marks") or {}
    for key, hint in self.hints.items():
      marked, red, text = marks.get(key, (False, False, ""))
      state = "missing" if red else "required" if marked else ""
      self.red.discard(key)
      if red:
        self.red.add(key)
      self.fields[key].style(replace=MARKS[state])
      self.fields[key].props(f'data-mark="{state}"')
      hint.text = text
      hint.visible = bool(text)
    missing = list(found.get("missing") or [])
    if not missing and self.anyway:
      self.set_anyway(False)
    return missing

  def set_anyway(self, on):
    """Add (Save) and Test as "Add anyway", "Test anyway" (red): the marks are only advice, the next click goes on"""
    self.anyway = on
    for button, label in ((self.test_button, "Test"), (self.confirm_button, self.confirm_label)):
      button.text = SF.anyway_label(label, on)
      button.props(f'color={"negative" if on else "primary"}')

  async def follow_user(self):
    """(a form filled in from a site) The jump host and the command before the login that want the user too follow
    the user typed, unless they were changed by hand; one at a time, the last one typed counts"""
    self.user_runs = True
    try:
      while self.user_wanted is not None and self.site is not None and not self.gone():
        user, self.user_wanted = self.user_wanted, None
        new = await self.call("ssh_site_user", self.site["id"], self.values(), self.site_user, user)
        if self.gone() or self.site is None:
          return
        for key in ("jump", "pre_login"):
          if isinstance(new.get(key), str):
            self.fields[key].value = new[key]
        self.site_user = user
    finally:
      self.user_runs = False

  async def ask_config(self):
    """(a tab's form) What applies to the destination as typed: the blocks of ~/.ssh/config, what ssh makes of it all"""
    from .job_actions import show_parts
    self.asked["config"] += 1
    asked = self.asked["config"]
    parts = await self.call("ssh_config", self.values())
    if asked != self.asked["config"] or self.gone():
      return
    show_parts(self.config, [(parts["error"], "red")] if isinstance(parts, dict) else parts)

  # ---- From a site
  async def pick_site(self):
    """Choose…: the chooser of the sites' clusters; the one chosen fills in the form"""
    chosen = await choose_site(self.view, self.sites, (self.site or {}).get("id"))
    if chosen is not None and not self.gone():
      await self.site_chosen(chosen)

  async def site_chosen(self, site_id):
    """A site's cluster: its login fills in the form (the full settings, the command before the login; the user stays
    as typed), and what it needs and what to do once is said; the fields it needs are marked"""
    from .job_actions import show_parts
    user = (self.fields["user"].value or "").strip()
    site = await self.call("ssh_site", site_id, user)
    if self.gone():
      return
    if "error" in site:
      self.say(site["error"])
      return
    entry, fill = site["entry"], site["fill"]
    self.site, self.site_user = entry, user
    show_parts(self.site_name, site["name"])
    show_parts(self.site_info, site["info"])
    self.site_info.visible = self.clear_button.visible = True
    for key in ("name", "destination", "host", "port", "jump", "identities", "pre_login"):
      self.fields[key].value = fill[key]
    self.options.value = fill["options"]
    self.fallback.value = bool(fill["pre_login_fallback"])
    self.full.value = True
    self.fields["user"].props["placeholder"] = site["user_placeholder"]
    self.fields["user"].update()
    self.say("")
    await self.ask_marks()
    if self.gone():
      return
    first = next((key for key in entry.get("required", []) if key in self.fields and not (self.fields[key].value or "").strip()), None)
    if first:
      self.fields[first].run_method("focus")

  async def clear_site(self):
    """Clear: no site, the form as it is filled in (nothing it needs is marked any more)"""
    from .job_actions import show_parts
    self.site = None
    show_parts(self.site_name, SF.site_name_parts(None))
    self.site_info.visible = self.clear_button.visible = False
    await self.ask_marks()

  # ---- Browse…
  async def browse_identity(self):
    """A private key on the machine slurp runs on to choose (its name: nothing of it is read or shown)"""
    text = await browse(self.view, self.fields["identities"].value or "")
    if text is not None and not self.gone():
      self.fields["identities"].value = text
      self.fields["identities"].run_method("focus")

  # ---- Test, Add, Save
  async def refused(self, action):
    """Add, Save or Test was clicked: what keeps the form from being taken is said; fields marked (empty ones a site
    needs, identity files that are not there): they turn red, said, and the buttons say "… anyway" (the next click
    goes on) -> whether it stops here"""
    found = await self.call("ssh_validate", self.values(), action, uid=self.uid, site_id=(self.site or {}).get("id"), red=sorted(self.red))
    if self.gone():
      return True
    errors = [found["error"]] if "error" in found else found["errors"]
    if errors:
      self.say("; ".join(errors))
      return True
    was = self.anyway
    missing = self.show_marks(found)
    if not missing or was:
      return False
    if missing[0] != "pre_login":
      self.full.value = True
    self.fields[missing[0]].run_method("focus")
    self.set_anyway(True)
    self.say(found["said"])
    return True

  async def test(self):
    """Test: the check in a dialog with a terminal, as the login goes (it may ask: a passphrase, a password, a code);
    the form stays under it"""
    from .tabs import tell
    if self.busy or self.gone():
      return
    self.working(True)
    try:
      if await self.refused("Test"):
        return
      self.say("")
      check = await self.call("ssh_check", self.values())
      if self.gone():
        return
      if "error" in check:
        self.say(check["error"])
      elif "nothing" in check:
        tell(check["nothing"], timeout=4)
      else:
        await open_check(self.view, check if self.uid is None else {**check, "uid": self.uid}) # (a tab's: it goes with its tab)
    finally:
      if not self.gone():
        self.working(False)

  async def confirm(self):
    """Add: the app adds the tab (it logs in; the page that asked shows it: the caller); Save: the tab takes the
    settings, if no other view saved them since the form opened. Refused: said here, the form stays as it is typed"""
    from .tabs import by
    if self.busy or self.gone():
      return
    self.working(True)
    try:
      if await self.refused("Add"):
        return
      self.say(SAVING if self.uid is not None else ADDING, "dim")
      if self.uid is None:
        answer = await self.call("tab_add", self.values(), by=by(self.view))
      else:
        answer = await self.call("tab_save", self.uid, self.values(), self.mark, by=by(self.view))
      if self.gone(): # (closed meanwhile: what was added or saved all the same is said to every view by the app)
        return
      if "error" in answer:
        self.say(answer["error"])
      else:
        self.dialog.submit(answer["uid"] if self.uid is None else True)
    finally:
      if not self.gone():
        self.working(False)


async def new_tab(view):
  """The form of a new tab, in a dialog, until it is closed -> the new tab's uid (Add: core.tab_add), None: cancelled"""
  from .tabs import tell
  from .busy import opening
  try:
    data, closed = await opening(view, view.core.ssh_form())
  except RuntimeError as e: # (slurp is ending)
    data, closed = {"error": str(e)}, False
  if view.client.is_deleted or closed:
    return None
  if "error" in data:
    tell(data["error"], "warning")
    return None
  return await SshForm(view, data).ask()

async def edit_settings(view, uid):
  """The SSH settings of the tab with that uid, in the form, until it is closed -> whether they were saved (Save:
  core.tab_save with the mark the form opened with)"""
  from .tabs import GONE, tell
  row = view.rows.get(uid)
  if row is None:
    tell(GONE, "warning")
    return False
  from .busy import opening
  try:
    data, closed = await opening(view, view.core.ssh_form(uid))
  except RuntimeError as e:
    data, closed = {"error": str(e)}, False
  if view.client.is_deleted or closed:
    return False
  if "error" in data: # (closed meanwhile; the local tab has no SSH settings)
    tell(data["error"], "warning", row["name"])
    return False
  return bool(await SshForm(view, data).ask())

async def choose_site(view, clusters, chosen=None):
  """The chooser of a site's cluster (clusters: core.ssh_form's "sites"; chosen: the id of the one chosen before), in
  a dialog -> its id, None: cancelled"""
  from . import sitepick
  return await sitepick.choose_site(view, clusters, chosen)

async def browse(view, field):
  """Browse…: an identity file of the machine slurp runs on to choose (names only: core.ssh_browse), for the identity
  files' field as typed -> the field's new text (core.ssh_browse_chosen), None: cancelled"""
  from . import sshbrowse
  return await sshbrowse.browse(view, field)

async def open_check(view, check):
  """The check of a connection (check: core.ssh_check's or core.tab_check's {"what", "title", "argv"}) in a terminal
  of this page, in a dialog that only its buttons close (Again, Close), until it is closed"""
  from . import sshcheck
  await sshcheck.open_check(view, check)
