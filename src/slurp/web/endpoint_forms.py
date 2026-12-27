"""The endpoints' dialogs in a browser (the TUI's connect_endpoint, edit_endpoint and its forms, GlobusLoginScreen):
Connect and Test of an endpoint that is no tab, New endpoint… (which kind), New and Edit… of an S3, SMB, WebDAV or
Globus endpoint, a tab's Globus link, the Globus login. slurp/endpointview.py decides their fields, their texts and
what they check; the app checks again and saves (ui/webcore_endpoints.py). A save that is refused: the form stays
open and says why.

SECRETS. What is typed into a secret's field (S3 keys, a password, a token, the code of the Globus login) goes from the
page to the app and into the keyring of the machine slurp runs on. A secret's field is built once and never updated by
the page (an update would send its value back to the browser): the result line and the buttons are elements of their
own. Its value is read when Test, Save or Log in is clicked, handed to the app's command, and kept nowhere here: not in
a label, a notification or the view's state. A stored secret never comes to a page: the form of an endpoint there is
says that the keyring has it. A page that came through a Cloudflare web link says that Cloudflare carries what is
typed (the form of a kind with secrets, the Globus login)."""

from .. import endpointview as EV
from . import theme
from .clipboard import copy_button
from .joblist import STYLE_CLASS
from .help import help_corner

# what the terminal says with its keys, or of its own medium, and the web says in its own way (drafts, for Roman's OK)
DEVELOPERS_OPENED = f"opened in a new browser tab (nothing opened? Copy its link with ⧉: {EV.DEVELOPERS})"
LOGIN_OPENED = "opened in a new browser tab (nothing opened? Copy its link with ⧉ into a browser)"
SECRET = 'dense outlined stack-label autocomplete="new-password"' # (a secret's field: no browser's password manager offers to keep it)
FIELD = "dense outlined stack-label"
WIDE = "width: min(100ch, 96vw); max-width: 96vw"


def panel_of(view):
  """The Transfers panel of the page (made if needed: a form may open from a cluster tab's view)"""
  return view.transfers()

async def through_cloudflare(view):
  """Did this page come through a Cloudflare web link (the app knows the links; the server, which one a page came
  through)?"""
  try:
    return await view.core.link_is_cloudflare(view.server.pages.get(view.client.id, ""))
  except RuntimeError: # (slurp is ending)
    return False

def cloudflare_note():
  from nicegui import ui
  return ui.label(EV.CLOUDFLARE).classes("text-amber-9").props('data-testid="cloudflare-note"')

def say(line, words, style=""):
  """words in a form's result line, in a style of the view models"""
  line.text = words
  line.classes(replace=STYLE_CLASS.get(style, ""))

def find(snapshot, eid):
  return next((e for e in snapshot["endpoints"] or () if e["id"] == eid), None)

def definitions(snapshot):
  """The defined endpoints of the snapshot (for a form's check of its name; the app checks again)"""
  return [EV.definition_of(e["definition"]) for e in snapshot["endpoints"] or () if e["definition"] is not None]


# ---- Connect, Test
async def follow(view, eid, step, quiet):
  """What the app answered to a Connect or a Test (endpointview.connect_step): the page shows what comes first"""
  if step is None:
    return
  if step[0] == "edit": # (its secrets are missing: its form; saved: tested)
    await edit_endpoint(view, eid, step[1])
  elif step[0] == "login":
    if await globus_login(view, step[1], step[2]): # (then its test: its state is of before the login)
      await follow(view, eid, await view.core.endpoint_connect(eid, panel_of(view).tell, quiet, logged_in_now=True), quiet)
  elif step[0] == "tab": # (a tab: its own login, in its tab)
    tab = view.show_cluster(step[1]) if step[1] is not None else None
    if tab is not None:
      await tab.connect()

async def connect_endpoint(view, eid, quiet=True):
  """Connect (Log in) of the endpoint with that id (no tab): its form while it is not set up, the Globus login while
  there is none, else a test; quiet: its result is said only when it is not connected. view: the BrowserView"""
  await follow(view, eid, await view.core.endpoint_connect(eid, panel_of(view).tell, quiet), quiet)

async def test_endpoint(view, eid):
  """Test: as Connect, its result said either way (a tab: how it is)"""
  await follow(view, eid, await view.core.endpoint_test(eid, panel_of(view).tell), False)


# ---- New endpoint…
async def new_endpoint(view):
  """New endpoint…: which kind, then its form -> the id of the endpoint added (None: none)"""
  from nicegui import ui
  from .job_actions import answer_of, asking, buttons, choices
  panel = panel_of(view)
  try:
    snapshot = await panel.need_endpoints("new endpoint")
    offered = EV.kind_choices(snapshot["kinds"] or {})
    first = next((kind for kind, _, why in offered if not why), None)
    with asking() as dialog, ui.card().classes("w-full max-w-2xl"):
      help_corner("NewEndpointScreen")
      ui.label(EV.NEW_TITLE).classes("text-weight-bold")
      kinds = choices({kind: words for kind, words, _ in offered}, first, [kind for kind, _, why in offered if why])
      ui.label(EV.NEW_NOTE).classes("text-grey-7")
      go = buttons(dialog, "Next", lambda: dialog.submit(kinds.value))
      go.props("color=primary")
      go.set_enabled(first is not None)
    kind = await answer_of(dialog)
  finally:
    panel.release_endpoints("new endpoint")
  if kind == "ssh": # (SSH: a cluster, which opens as a tab: the form of a new tab, as the terminal's)
    from .tabsbar import add_tab
    await add_tab(view)
    return None
  return await edit_endpoint(view, None, kind) if kind else None


async def edit_endpoint(view, eid, kind):
  """New (eid None) or Edit… of an endpoint of that kind ("s3", "smb", "webdav", "globus"; "tab": a tab's Globus
  link, eid: the tab's endpoint id), in its form; saved, it is tested (a Globus one: after the login it needs)
  -> its id (None: not saved)"""
  from .job_actions import tell
  if kind in EV.FIELDS:
    saved = await RcloneForm(view, kind, eid).ask()
    if saved:
      await connect_endpoint(view, saved) # (tested at once, quietly)
    return saved
  if kind == "globus":
    saved = await GlobusForm(view, eid=eid).ask()
    if saved and await consent(view, saved["settings"], saved["name"]):
      await connect_endpoint(view, saved["id"])
    return saved["id"] if saved else None
  if kind == "tab" and eid is not None:
    saved = await GlobusForm(view, tab=eid).ask()
    if saved and saved["link"] is not None:
      await consent(view, saved["link"], saved["name"])
    return eid if saved else None
  tell(f"endpoints of the kind {kind} are not there yet", "warning", EV.TITLE)
  return None

async def consent(view, settings, name):
  """After a Globus endpoint or a link was saved: a collection that needs a consent the login does not have (or no
  login at all): the login, with it -> whether one can go on (logged in, or nothing was needed)"""
  globus = (await view.core.endpoint_facts())["globus"]
  step = EV.consent_step(settings, name, globus["logged_in"], globus["consented"])
  return step is None or await globus_login(view, *step)


# ---- the form of an S3, SMB or WebDAV endpoint
class RcloneForm:
  """New or Edit… of an S3, SMB or WebDAV endpoint (the TUI's RcloneEndpointScreen): ask() -> the id of the endpoint
  saved, or None"""

  def __init__(self, view, kind, eid=None):
    self.view, self.core, self.kind, self.eid = view, view.core, kind, eid
    self.who = f"endpoint form {eid or 'new'}"
    self.busy = False

  async def ask(self):
    from .job_actions import answer_of, tell
    panel = panel_of(self.view)
    try:
      snapshot = await panel.need_endpoints(self.who) # (it opens: what the keyring has is read again)
      e = find(snapshot, self.eid) if self.eid else None
      if self.eid and (e is None or e["definition"] is None):
        tell(EV.GONE, "warning", EV.TITLE)
        return None
      self.build(e["definition"] if e else None, (snapshot["kinds"] or {}).get(self.kind, ""), await through_cloudflare(self.view))
      return await answer_of(self.dialog)
    finally:
      panel.release_endpoints(self.who)

  def build(self, d, why_not, cloudflare):
    from nicegui import ui
    from .job_actions import asking, middle
    kind = self.kind
    s = d["settings"] if d else {}
    have = d["secrets"] if d else {} # (name -> whether the keyring has it: never its value)
    with asking() as self.dialog, ui.card().style(WIDE):
      help_corner("RcloneEndpointScreen")
      ui.label(EV.rclone_title(kind, d["name"] if d else "")).classes("text-weight-bold")
      with middle():
        ui.label(EV.rclone_note(kind, EV.ELSEWHERE)).classes("text-grey-7")
        if cloudflare:
          cloudflare_note()
        self.name = ui.input("Name", value=d["name"] if d else "", placeholder=EV.NAME_HINT).props(FIELD + " " + theme.AUTOFOCUS).classes("w-full")
        self.fields, self.secrets = {}, {}
        for key, label, hint, _required in EV.FIELDS[kind]:
          if isinstance(hint, list):
            value = s.get(key) if s.get(key) in hint else EV.default_of(key, hint)
            self.fields[key] = ui.select(hint, label=label, value=value).props(FIELD).classes("w-full")
          else:
            self.fields[key] = ui.input(label, value=str(s.get(key, "")), placeholder=hint).props(FIELD).classes("w-full")
        for name, label, required in EV.SECRET_FIELDS[kind]: # (built once, never updated: an update would send what was typed back)
          self.secrets[name] = ui.input(label, password=True, placeholder=EV.secret_hint(bool(have.get(name)), required)) \
            .props(SECRET).classes("w-full")
      self.result = ui.label("").props('data-testid="endpoint-form-result"').style("white-space: pre-wrap")
      with ui.row().classes("w-full justify-end items-center gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("no-caps flat")
        ui.space() # (Cancel at the left, the actions at the right)
        self.write = ui.checkbox(EV.WRITE_LABEL).props("dense")
        with self.write:
          ui.tooltip(EV.WRITE_TIP)
        self.test_button = ui.button("Test", on_click=self.test).props("no-caps flat")
        self.save_button = ui.button("Save" if d else "Add", on_click=self.save, color="primary").props("no-caps")
    if why_not: # (no rclone, or no keyring, on the machine slurp runs on)
      say(self.result, why_not, "red")

  def values(self):
    return {key: field.value or "" for key, field in self.fields.items()}

  def typed(self):
    """What the secrets' fields hold now (read for a click, handed to the app, kept nowhere)"""
    return {name: field.value or "" for name, field in self.secrets.items()}

  def working(self, on):
    self.busy = on
    for button in (self.test_button, self.save_button):
      button.set_enabled(not on)

  async def test(self):
    """Test: asked by the app (the secrets the keyring has are added there), rclone on the machine slurp runs on"""
    if self.busy:
      return
    self.working(True)
    say(self.result, EV.ASKING, "yellow")
    try:
      ok, words = await self.core.endpoint_form_test(self.kind, self.values(), self.typed(), self.eid, self.write.value)
    finally:
      if not self.dialog.is_deleted:
        self.working(False)
    if self.dialog.is_deleted:
      return
    if ok is None: # (something is missing first)
      say(self.result, words, "yellow")
    else:
      say(self.result, *EV.test_result((ok, words)))

  async def save(self):
    """Save (Add): checked here as the terminal's form checks it, then by the app, which saves; refused: said here"""
    if self.busy:
      return
    snapshot = panel_of(self.view).snapshot()
    values, typed = self.values(), self.typed()
    s = EV.rclone_settings(self.kind, values)
    e = find(snapshot, self.eid) if self.eid else None
    old = EV.definition_of(e["definition"]) if e is not None and e["definition"] is not None else None
    if self.eid and old is None: # (deleted in another view while the form was open)
      say(self.result, EV.GONE, "red")
      return
    have = {name for name, there in (e["definition"]["secrets"] if old is not None else {}).items() if there}
    refused = EV.userinfo_refusal(self.kind, s)
    refused = (refused, "yellow") if refused else EV.rclone_draft(self.kind, self.name.value or "", s, EV.typed_keys(self.kind, typed), old,
                                                                 definitions(snapshot), have)[1]
    if refused:
      say(self.result, *refused)
      return
    self.working(True)
    try:
      eid, why = await self.core.endpoint_save(self.kind, self.name.value or "", values, typed, self.eid)
    finally:
      if not self.dialog.is_deleted:
        self.working(False)
    if self.dialog.is_deleted:
      return
    if why:
      say(self.result, why, "red")
    else:
      self.dialog.submit(eid)


# ---- the form of a Globus endpoint, and of a tab's link to a collection
RESULT_NAME = '<q-td :props="props"><span class="text-weight-bold">{{ props.value }}</span></q-td>'


class GlobusForm:
  """A Globus endpoint (new or edited: eid), or the link of a tab to a collection (tab: the tab's endpoint id) (the
  TUI's GlobusEndpointScreen): ask() -> {"id", "name", "settings"} of the endpoint saved, {"link": its settings or
  None (removed), "name": the tab's}, or None"""

  def __init__(self, view, eid=None, tab=None):
    self.view, self.core, self.eid, self.tab = view, view.core, eid, tab
    self.who = f"globus form {tab or eid or 'new'}"
    self.collection = None
    self.found = ()
    self.busy = False

  async def ask(self):
    from .job_actions import answer_of, tell
    panel = panel_of(self.view)
    try:
      snapshot = await panel.need_endpoints(self.who)
      e = find(snapshot, self.tab or self.eid) if self.tab or self.eid else None
      if self.tab and (e is None or e["kind"] != "tab"):
        tell(EV.not_open(self.tab[4:] if self.tab.startswith("tab:") else self.tab), "warning", EV.TITLE)
        return None
      if self.eid and (e is None or e["definition"] is None):
        tell(EV.GONE, "warning", EV.TITLE)
        return None
      self.facts = (await self.core.endpoint_facts())["globus"]
      suggestion = await self.core.endpoint_site_globus(self.tab) if self.tab else ""
      self.build(e, suggestion)
      return await answer_of(self.dialog)
    finally:
      panel.release_endpoints(self.who)

  def build(self, e, suggestion):
    from nicegui import ui
    from .job_actions import asking, middle
    tab = self.tab is not None
    d = e["definition"] if e is not None and not tab else None
    self.link = dict(e["link"] or {}) if tab else {}
    self.tab_name = e["name"] if tab else None
    settings = d["settings"] if d else self.link
    self.collection = EV.collection_of(settings)
    suggested, suggestion_parts = EV.suggestion(suggestion)
    with asking() as self.dialog, ui.card().style("width: min(110ch, 96vw); max-width: 96vw"):
      help_corner("GlobusEndpointScreen")
      ui.label(EV.globus_title(self.tab_name, d["name"] if d else "")).classes("text-weight-bold")
      with middle():
        ui.label(EV.GLOBUS_NOTE + (EV.GLOBUS_TAB_NOTE if tab else "")).classes("text-grey-7")
        with ui.row().classes("w-full items-center gap-2"):
          self.login_text = ui.element("div").props('data-testid="globus-login-state"')
          ui.space()
          self.login_button = ui.button("Log in to Globus", on_click=self.login).props("no-caps dense outline")
        self.name = None
        if not tab:
          self.name = ui.input("Name", value=d["name"] if d else "", placeholder=EV.GLOBUS_NAME_HINT).props(FIELD + " " + theme.AUTOFOCUS).classes("w-full")
        with ui.row().classes("w-full items-center gap-2 no-wrap"):
          self.search_field = ui.input(EV.SEARCH_LABEL, placeholder=EV.SEARCH_HINT, value=suggested if not self.collection else "") \
            .props(FIELD + (" " + theme.AUTOFOCUS if tab else "")).classes("col-grow").on("keydown.enter", self.search)
          self.search_button = ui.button("Search", on_click=self.search).props("no-caps dense outline")
        columns = [{"name": key, "label": label, "field": key, "align": "left"} for key, label in EV.RESULT_COLUMNS]
        self.results = ui.table(columns=columns, rows=[], row_key="id", pagination={"rowsPerPage": 0}) \
          .classes("w-full cursor-pointer").props('flat dense hide-bottom table-style="max-height: 14rem"')
        theme.sortable(self.results) # (a click on a header sorts; the order slurp gives first)
        self.results.add_slot("body-cell-name", RESULT_NAME)
        self.results.on("rowClick", lambda event: self.picked((event.args[1] or {}).get("id") if len(event.args) > 1 else None))
        self.results.visible = False
        self.suggest = ui.element("div").classes("text-grey-7")
        self.suggestion_parts = suggestion_parts
        self.chosen = ui.element("div").props('data-testid="globus-chosen"')
        self.paths = {}
        if not tab:
          self.paths["path"] = ui.input("Its folder", value=(settings.get("path") if d else "") or "", placeholder=EV.FOLDER_HINT).props(FIELD).classes("w-full slurp-path")
        else:
          self.paths["tab_path"] = ui.input(f"A folder on {self.tab_name}", value=self.link.get("tab_path", ""), placeholder=EV.TAB_FOLDER_HINT) \
            .props(FIELD).classes("w-full slurp-path")
          self.paths["collection_path"] = ui.input(EV.COLLECTION_FOLDER_LABEL, value=self.link.get("collection_path", ""),
                                                   placeholder=EV.COLLECTION_FOLDER_HINT).props(FIELD).classes("w-full slurp-path")
          ui.label(EV.LINK_NOTE).classes("text-grey-7")
      self.result = ui.label("").props('data-testid="globus-form-result"').style("white-space: pre-wrap")
      with ui.row().classes("w-full justify-end items-center gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(None)).props("no-caps flat")
        ui.space() # (Cancel at the left, the actions at the right)
        self.test_button = ui.button("Test", on_click=self.test).props("no-caps flat").tooltip(EV.GLOBUS_TEST_TIP)
        if tab and self.link:
          ui.button(EV.UNLINK, on_click=self.unlink, color="negative").props("no-caps flat")
        self.save_button = ui.button("Save" if d or self.link else "Add", on_click=self.save, color="primary").props("no-caps")
    self.show_login()
    self.show_chosen()

  def show_login(self):
    from .job_actions import show_parts
    g = self.facts
    words, label = EV.globus_login_row(g["ok"], g["why"], g["logged_in"])
    show_parts(self.login_text, words)
    self.login_button.visible = label is not None
    if label is not None:
      self.login_button.text = label

  def show_chosen(self):
    from .job_actions import show_parts
    show_parts(self.chosen, EV.chosen_parts(self.collection, self.facts["consented"]))
    show_parts(self.suggest, self.suggestion_parts if not self.collection else [])

  def settings(self):
    return EV.globus_settings(self.collection, {key: field.value or "" for key, field in self.paths.items()}, self.tab is not None)

  def working(self, on):
    self.busy = on
    for button in (self.test_button, self.save_button, self.search_button):
      button.set_enabled(not on)

  async def asked(self, ask):
    """ask(), a command of the app that asks Globus, while the form's buttons wait -> its answer (None: the form
    closed meanwhile)"""
    self.working(True)
    try:
      answer = await ask
    finally:
      if not self.dialog.is_deleted:
        self.working(False)
    return None if self.dialog.is_deleted else answer

  async def login(self):
    """Log in to Globus (again), in its dialog over the form: with the consent the collection chosen needs"""
    await globus_login(self.view, EV.wanted_consents(self.collection), "")
    if not self.dialog.is_deleted:
      self.facts = (await self.core.endpoint_facts())["globus"]
      if not self.dialog.is_deleted:
        self.show_login()
        self.show_chosen()

  async def search(self):
    text = (self.search_field.value or "").strip()
    if not text or self.busy:
      return
    say(self.result, EV.ASKING_GLOBUS, "yellow")
    answer = await self.asked(self.core.globus_search(text))
    if answer is None:
      return
    found, why = answer
    if why:
      say(self.result, why, "red")
      return
    say(self.result, "" if found else EV.NOTHING_FOUND, "yellow")
    self.found = found
    self.results.rows = [EV.result_row(c) for c in found]
    self.results.visible = bool(found)
    if len(found) == 1:
      self.choose(found[0])

  def picked(self, cid):
    c = next((c for c in self.found if c["id"] == cid), None)
    if c is not None:
      self.choose(c)

  def choose(self, c):
    self.collection = EV.chosen(c)
    if self.name is not None and not (self.name.value or "").strip():
      self.name.value = c["name"][:40]
    self.show_chosen()

  async def test(self):
    s = self.settings()
    if not s["collection"]:
      say(self.result, EV.CHOOSE_FIRST, "yellow")
      return
    if self.busy:
      return
    say(self.result, EV.ASKING_GLOBUS, "yellow")
    answer = await self.asked(self.core.globus_test(s, self.tab is not None))
    if answer is None:
      return
    info, n, why = answer
    if why:
      say(self.result, f"✗ {why}", "red")
      return
    self.collection.update(name=info["name"], needs_consent=info["needs_consent"])
    self.show_chosen()
    say(self.result, EV.globus_tested(info, EV.globus_folder(s), n), "green")

  async def save(self):
    if self.busy:
      return
    s = self.settings()
    if not s["collection"]:
      say(self.result, EV.CHOOSE_TO_SAVE, "yellow")
      return
    if self.tab is not None:
      why = await self.asked(self.core.endpoint_link(self.tab, s, panel_of(self.view).tell))
      if why:
        say(self.result, why, "red")
      elif why is not None:
        self.dialog.submit({"link": s, "name": self.tab_name})
      return
    snapshot = panel_of(self.view).snapshot()
    e = find(snapshot, self.eid) if self.eid else None
    old = EV.definition_of(e["definition"]) if e is not None and e["definition"] is not None else None
    if self.eid and old is None: # (deleted in another view while the form was open)
      say(self.result, EV.GONE, "red")
      return
    name = self.name.value or ""
    refused = EV.globus_draft(name, s, old, definitions(snapshot))[1]
    if refused:
      say(self.result, *refused)
      return
    answer = await self.asked(self.core.endpoint_save_globus(name, s, self.eid))
    if answer is None:
      return
    gid, why = answer
    if why:
      say(self.result, why, "red")
    else:
      self.dialog.submit({"id": gid, "name": name.strip(), "settings": s})

  async def unlink(self):
    why = await self.asked(self.core.endpoint_link(self.tab, None, panel_of(self.view).tell))
    if why:
      say(self.result, why, "red")
    elif why is not None:
      self.dialog.submit({"link": None, "name": self.tab_name})


# ---- the Globus login
async def globus_login(view, collections, why):
  """The Globus login, in a dialog (the TUI's GlobusLoginScreen): with the consent to these collections, why: said in
  it. Globus's login page is a link that opens in a new tab of this browser; the code it shows is pasted back here and
  goes to the app, which keeps the login in the keyring of the machine slurp runs on -> whether it logged in"""
  return await GlobusLogin(view, collections, why).ask()


class GlobusLogin:
  def __init__(self, view, collections=(), why=""):
    self.view, self.core, self.collections, self.why = view, view.core, list(collections), why
    self.handle = None  # the login the app began for this dialog (its verifier stays there)
    self.url = ""
    self.busy = False

  async def ask(self):
    from .job_actions import answer_of
    self.had_client = bool(await self.core.globus_client()) # (the app was there already: the login is not "step 2")
    self.build(await through_cloudflare(self.view))
    try:
      await self.prepare()
      return bool(await answer_of(self.dialog))
    finally:
      if self.handle is not None:
        try:
          await self.core.globus_login_drop(self.handle)
        except RuntimeError: # (slurp is ending)
          pass

  def build(self, cloudflare):
    from nicegui import ui
    from .job_actions import asking, middle, show_parts
    with asking() as self.dialog, ui.card().style(WIDE):
      help_corner("GlobusLoginScreen")
      self.title = ui.label(EV.LOGIN_TITLE).classes("text-weight-bold")
      with middle():
        if self.why:
          ui.label(self.why).classes("text-grey-7")
        if cloudflare:
          cloudflare_note()
        # step 1 (once): the Globus app slurp logs in as, its client id
        with ui.column().classes("w-full gap-2") as self.step_client:
          show_parts(ui.element("div").classes("text-grey-8"), EV.STEP_CLIENT)
          with ui.row().classes("items-center gap-2"):
            self.link(ui, "Open the Globus developers page", EV.DEVELOPERS, button=True).on("click", lambda: self.status(DEVELOPERS_OPENED, "dim"))
            copy_button(lambda: self.copy(EV.DEVELOPERS, "the link of the Globus developers page"), "copy its link")
          with ui.row().classes("w-full items-center gap-2 no-wrap"):
            self.client = ui.input(placeholder=EV.CLIENT_HINT).props(FIELD).classes("col-grow").on("keydown.enter", self.use_client)
            ui.button("Use it", on_click=self.use_client, color="primary").props("no-caps dense")
        # step 2: the login
        with ui.column().classes("w-full gap-2") as self.step_login:
          self.note = ui.element("div").classes("text-grey-8")
          self.page = ui.element("div").props('data-testid="globus-login-page"').style("overflow-wrap: anywhere") # (its links: made anew for each login)
          with ui.row().classes("items-center gap-2"):
            self.open_box = ui.element("span")
            copy_button(lambda: self.copy(self.url, "the login link"), "copy its link")
            ui.button("Another app…", on_click=self.other_app).props("no-caps dense flat").tooltip(EV.OTHER_APP_TIP)
          # (the code: a secret's field, built once, never updated)
          self.code = ui.input(placeholder=EV.CODE_HINT, password=True).props('dense outlined autocomplete="off"').classes("w-full") \
            .on("keydown.enter", self.log_in)
      self.status_line = ui.label("").props('data-testid="globus-login-status"').style("white-space: pre-wrap")
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Cancel", on_click=lambda: self.dialog.submit(False)).props("no-caps flat")
        ui.space() # (Cancel at the left, the actions at the right)
        self.done = ui.button("Log in", on_click=self.log_in, color="primary").props("no-caps")

  @staticmethod
  def link(ui, text, url, button=False):
    """A link that opens in a new tab of this browser (a click of the user's: no popup blocker; the page it opens
    does not get at this one, nor its address)"""
    link = ui.link(text, url, new_tab=True).props('rel="noopener noreferrer"')
    if button:
      link.classes("q-btn q-btn--outline q-btn--dense q-px-sm text-primary").style("text-decoration: none; text-transform: none")
    return link

  def status(self, words, style=""):
    say(self.status_line, words, style)

  async def copy(self, text, label):
    from .clipboard import copy_text
    if text:
      return await copy_text(text, label)

  async def prepare(self, change=False):
    """Step 1 while there is no client id (or change: another one), else step 2: the login page of that app"""
    from nicegui import ui
    from .job_actions import show_parts
    if self.handle is not None: # (a login begun before: another one now)
      await self.core.globus_login_drop(self.handle)
      self.handle, self.url = None, ""
    begun = {"client": ""} if change else await self.core.globus_login_start(self.collections)
    if self.dialog.is_deleted:
      return
    have = "client" not in begun
    self.step_client.visible = not have
    self.step_login.visible = self.done.visible = have
    self.title.text = EV.LOGIN_TITLE if have else EV.LOGIN_TITLE_APP
    if not have:
      self.client.value = await self.core.globus_client()
      self.status("")
      return
    show_parts(self.note, EV.login_note(not self.had_client, EV.ELSEWHERE))
    self.page.clear()
    self.open_box.clear()
    if "error" in begun:
      self.status(begun["error"], "red")
      return
    self.handle, self.url = begun["login"], begun["url"]
    with self.page:
      ui.label("The login page: ").classes("text-weight-bold").style("display: inline")
      self.link(ui, self.url, self.url).on("click", lambda: self.status(LOGIN_OPENED, "dim"))
    with self.open_box:
      self.link(ui, "Open the login page", self.url, button=True).on("click", lambda: self.status(LOGIN_OPENED, "dim"))
    self.status(EV.consent_words(begun["consents"]), "dim")

  async def use_client(self):
    why = await self.core.globus_set_client(self.client.value or "")
    if self.dialog.is_deleted:
      return
    if why:
      self.status(why, "red")
      return
    await self.prepare() # (its step was shown: the login is "step 2 of 2")

  async def other_app(self):
    self.had_client = False
    await self.prepare(change=True)

  async def log_in(self):
    """Log in: the code pasted goes to the app, which exchanges it at Globus and keeps the login in the keyring"""
    from .job_actions import tell
    if self.busy:
      return
    code = (self.code.value or "").strip() # (read for the click, handed to the app, kept nowhere)
    if self.handle is None or not code:
      self.status(EV.NO_CODE, "yellow")
      return
    self.status(EV.LOGGING_IN, "yellow")
    self.busy = True
    self.done.set_enabled(False)
    try:
      why = await self.core.globus_login_finish(self.handle, code)
    finally:
      self.busy = False
      if not self.dialog.is_deleted:
        self.done.set_enabled(True)
    if self.dialog.is_deleted:
      return
    if why:
      self.status(why, "red")
      return
    self.handle = None
    tell(*EV.LOGGED_IN)
    self.dialog.submit(True)
