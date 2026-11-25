"""One browser tab's view of slurp (the TUI's ViewState, per browser): the app's tabs, the one it shows, and per tab
its panel: the state of its connection, Connect, its login when this browser is to see it, and (next) its job list.
The tabs themselves, their connections and logins are the app's, shared by every view."""


class TabPanel:
  """An app tab, as one browser shows it"""

  def __init__(self, view, uid):
    from nicegui import ui
    from .joblist import JobList
    from .login import LoginView
    self.view, self.uid = view, uid
    self.row = {}
    self.login_shown_for = None # the login this browser shows (it connected, or the login waited for input): it stays
                                # shown until the tab is ready (a failed one: its messages can be read)
    self.asked = False          # this browser clicked Connect: the next login is shown at once
    with ui.column().classes("w-full gap-2") as self.box:
      with ui.row().classes("items-center gap-3") as self.connect_bar:
        self.connect_note = ui.markdown("")
        self.connect_button = ui.button("Connect", on_click=self.connect).props("no-caps")
      self.login = LoginView(view.core, view.hub, view.client, uid, on_change=self.refresh)
      self.login.card.visible = False
      # the subtabs: the job list, and what this browser opened on the tab (a job, an array): one each; its shells
      with ui.row().classes("items-center w-full no-wrap gap-2"):
        self.subtabs = ui.tabs(value="jobs", on_change=lambda e: self.show_subtab(e.value)).props("dense inline-label no-caps align=left") \
          .classes("min-w-0")
        from .shells import SHELL_ICON
        ui.button(f"{SHELL_ICON} Shell on the cluster", on_click=self.open_shell).props("no-caps dense flat") \
          .tooltip("a shell of this browser's on the tab (on this machine for a local tab), in a subtab")
        from ..resources.icons import ICONS
        ui.button(f"{ICONS['folder'][0]} Open a directory…", on_click=self.open_directory).props("no-caps dense flat") \
          .tooltip("your home, $SCRATCH, $PROJECT, … or a path: in a new subtab")
      with self.subtabs:
        ui.tab(name="jobs", label="Jobs")
      self.area = ui.column().classes("w-full")
      with self.area:
        self.jobs = JobList(self)
      self.jobs.on_open = self.row_opened
      self.views = {} # subtab name ("job <id>", "array <id>", "shell <n>") -> (its tab, its box, the view)
      from .shells import panel_made
      panel_made(self) # (this browser's shells of the tab come into their subtabs: once its page knows its browser tab)

  def update(self, row):
    self.row = row
    self.refresh()

  def refresh(self):
    row = self.row
    login = row.get("login")
    where = row.get("destination") or ""
    idle = bool(row.get("needs_login")) and (row.get("state") in ("new", "closed") or not row.get("wanted"))
    connecting = row.get("state") == "connecting"
    # the login: shown when this browser asked for it, or it waits for input (sticky for that login); ended: only
    # where it was shown; the tab ready: hidden (as the TUI's login_visible, per browser)
    session = login["session"] if login else None
    if login and (self.asked or login["may_need_user"]) and not row.get("ready"):
      self.login_shown_for, self.asked = session, False
    shown = bool(login) and not row.get("ready") and self.login_shown_for == session and (connecting or login["done"])
    if shown and self.login.session != session:
      from nicegui import background_tasks
      background_tasks.create(self.login.attach(), name="login view")
    self.login.card.visible = shown
    # the note (the TUI's connect panel): not connected, with Connect (in place of the list when it has no jobs, else a
    # bar above the jobs it lists from before); connecting
    cluster = self.view.core.cluster(self.uid)
    center = idle and not (cluster is not None and cluster.jobs)
    if idle:
      self.connect_note.content = (f"**Not connected to {where}**  \nthe jobs are listed once you are logged in" if center else
                                   f"**Not connected to {where}** · the jobs below are from before")
    elif connecting and shown:
      self.connect_note.content = f"**Connecting to {where} …**  \nlog in below"
    self.connect_bar.visible = bool(row.get("destination")) and (idle or connecting and shown)
    self.connect_button.visible = idle
    self.jobs.centred = center # (its table and notes give way to Connect; its controls stay: since and scope can be set)
    self.jobs.refresh_status()

  async def connect(self):
    self.asked = True
    if not await self.view.core.connect(self.uid):
      self.asked = False

  # ---- subtabs (this browser's)
  def row_opened(self, row):
    """A row of the job list opened: its job, or its array"""
    if row.get("kind") == "array":
      self.open_array(row["array"])
    elif row.get("key"):
      self.open_job(row["key"])

  def open_job(self, jid):
    from .jobview import JobView
    self.open_view(f"job {jid}", lambda box: JobView(self, jid, box))

  def open_array(self, array_id):
    from .arrayview import ArrayView
    self.open_view(f"array {array_id}", lambda box: ArrayView(self, array_id, box))

  def open_shell(self):
    """This browser's shell on the tab (its own, not the TUI's): Shell on the cluster, asked where as in the TUI ->
    the task that opens it (it ends with the Shell, None: none opened)"""
    from nicegui import background_tasks
    from .shells import open_tab_shell
    return background_tasks.create(open_tab_shell(self), name="shell", context=self.view.client)

  def open_node_shell(self, job):
    """This browser's shell on a node of a running job (Shell… of the job view; job: the job, or its JobView): on
    which node, as in the TUI -> the task that opens it"""
    from nicegui import background_tasks
    from .shells import open_node_shell
    return background_tasks.create(open_node_shell(self, job), name="node shell", context=self.view.client)

  def open_directory(self):
    """Open a directory… (the TUI's d): a place of the tab or a path, asked -> the task that opens it, in a new subtab
    each time"""
    from nicegui import background_tasks
    from .dirview import open_directory
    return background_tasks.create(open_directory(self), name="open a directory", context=self.view.client)

  def open_path(self, path, **how):
    """A file or a directory of the tab in its view, in a subtab (web/files.py)"""
    from .files import open_path
    open_path(self, path, **how)

  def open_view(self, name, make, label=None):
    """Show the subtab of that name (its label: the name, unless given), made the first time"""
    from nicegui import ui
    if name not in self.views:
      with self.subtabs:
        with ui.tab(name=name, label=label or name) as tab:
          ui.button("✕").props("flat dense size=xs").on("click.stop", lambda: self.close_view(name)) \
            .tooltip("close it") # (.stop: the click does not choose the tab it closes)
      with self.area:
        box = ui.column().classes("w-full")
      self.views[name] = (tab, box, make(box))
    self.subtabs.set_value(name)
    self.show_subtab(name)

  def close_view(self, name, asked=False):
    """✕ of a subtab: it goes; a view with closing() (a coroutine -> whether it may go: unsaved changes) is asked first"""
    view = self.views.get(name, (None, None, None))[2]
    if not asked and getattr(view, "closing", None) is not None:
      from nicegui import background_tasks
      async def ask():
        if await view.closing():
          self.close_view(name, asked=True)
      background_tasks.create(ask(), name="closing a subtab", context=self.view.client)
      return
    tab, box, view = self.views.pop(name, (None, None, None))
    if tab is None:
      return
    end_view(view)
    if self.subtabs.value == name:
      self.subtabs.set_value("jobs")
    self.subtabs.remove(tab)
    box.delete()
    self.show_subtab(self.subtabs.value)

  def ended(self):
    """The panel goes (its tab closed, its page gone): the work of its views stops"""
    for _, _, view in self.views.values():
      end_view(view)
    if getattr(self, "file_scheduler", None) is not None:
      self.file_scheduler.close()

  def show_subtab(self, name):
    self.jobs.box.visible = name == "jobs"
    for key, (_, box, _) in self.views.items():
      box.visible = key == name


def end_view(view):
  """A view's subtab goes: what it runs on the cluster stops (a search of the subdirectories, a line count, a search in
  a file: they ran on until done, their results dropped): its scheduler's workers are aborted (not view.close(): a
  shell's ends the shell, which outlives its page a while)"""
  close = getattr(getattr(view, "scheduler", None), "close", None)
  if close is not None:
    try:
      close()
    except Exception:
      from ..state import log
      log.exception("ending a view")


class BrowserView:
  """The page of one browser tab: the app's tabs in the header, the panel of the one it shows"""

  def __init__(self, server, client):
    self.server, self.core, self.hub, self.client = server, server.core, server.hub, client
    self.panels = {}  # uid -> TabPanel (made when the tab is first shown; kept while the page is there)
    self.tab_items = {} # uid -> its ui.tab
    self.rows = {}
    self.shown = None

  def build(self):
    from nicegui import ui
    from ..resources import logo
    with ui.header().classes("items-center gap-3 py-1"):
      ui.html(logo.svg(size=32, boxed=True), sanitize=False) # (slurp's own drawing)
      ui.label("slurp").classes("text-xl font-bold")
      self.tabs = ui.tabs(on_change=lambda e: self.show(e.value)).props("dense inline-label no-caps")
      ui.space()
      self.connection = ui.label("").classes("text-sm").props('data-testid="connection"')
      self.status_page = ui.link("", "#", new_tab=True).classes("text-sm text-white") # (its site's, while the login fails)
      self.status_page.visible = False
    self.area = ui.column().classes("w-full")
    with self.area: # (the TUI's words; a browser adds no tabs: a draft, for Roman's OK)
      self.no_tabs = ui.label("No tabs. The + button in slurp's terminal adds a connection (blank for this machine, or an "
                              "SSH destination).").classes("q-pa-lg text-grey-7")
    self.update(self.core.tabs())
    self.hub.subscribe(self.client, None, "tabs", self.update) # (the app pushes them when they change)
    self.hub.subscribe(self.client, None, "notice", self.notice, every_tab=True)
    self.client.on_delete(lambda: [panel.ended() for panel in list(self.panels.values())]) # (the page gone: its work stops)

  SEVERITY = {"warning": "warning", "error": "negative"}

  def notice(self, uid, data):
    """A notification nobody caused (an automatic reconnect, "connected to", a link event, a warning of slurp's): shown
    while this browser shows its tab"""
    from nicegui import ui
    if uid != self.shown:
      return
    title, message, severity = data
    ui.notify(message, caption=title or None, type=self.SEVERITY.get(severity, "info"), multi_line=True)

  def update(self, rows):
    from nicegui import ui
    self.rows = {r["id"]: r for r in rows}
    for uid in [u for u in self.tab_items if u not in self.rows]: # (a tab closed in the TUI)
      self.tabs.remove(self.tab_items.pop(uid))
      panel = self.panels.pop(uid, None)
      if panel is not None:
        panel.ended()
        panel.box.delete()
    for row in rows:
      label = f"{row['name']} {row['connection'].split(' ', 1)[0]}" if row.get("destination") else row["name"]
      if row.get("loading"): # (its list loads: as the TUI's tab)
        label += " ⟳"
      item = self.tab_items.get(row["id"])
      if item is None:
        with self.tabs:
          item = self.tab_items[row["id"]] = ui.tab(name=str(row["id"]), label=label)
      elif item.label != label:
        item.label = label
        item.update()
    if self.shown not in self.rows and rows: # (at first the tab the TUI shows; the one shown closed: the first one)
      first = next((r for r in rows if r.get("in_tui")), rows[0]) if self.shown is None else rows[0]
      self.tabs.value = str(first["id"])
      self.show(str(first["id"]))
    for uid, panel in self.panels.items():
      panel.update(self.rows[uid])
    self.no_tabs.visible = not rows
    if not rows:
      self.shown = None
    self.show_connection()

  def show(self, name):
    from nicegui import ui
    try:
      uid = int(name)
    except (TypeError, ValueError):
      return
    if uid not in self.rows:
      return
    self.shown = uid
    if uid not in self.panels:
      with self.area:
        self.panels[uid] = TabPanel(self, uid)
      self.panels[uid].update(self.rows[uid])
    for u, panel in self.panels.items():
      panel.box.visible = u == uid
    self.show_connection()
    ui.page_title(f"slurp · {self.rows[uid]['name']}")

  def show_connection(self):
    """The state of the shown tab's connection, as the TUI's footer says it (the app says it in the tab's row, each
    second while it changes: a reconnect counts down)"""
    row = self.rows.get(self.shown)
    panel = self.panels.get(self.shown)
    if row is None:
      self.connection.text = ""
    elif "status" in row:
      self.connection.text = row["status_login"] if panel is not None and panel.login.card.visible else row["status"]
    else:
      self.connection.text = f"{row['where']} · {row['connection']}"
    url = (row or {}).get("status_page")
    self.status_page.visible = bool(url)
    if url and self.status_page.props.get("href") != url:
      self.status_page.text = f"check {url.split('://', 1)[-1].rstrip('/')}"
      self.status_page.props["href"] = url
      self.status_page.update()
