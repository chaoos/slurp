"""One browser tab's view of slurp (the TUI's ViewState, per browser): the app's tabs, the one it shows, and per tab
its panel: the state of its connection, Connect, its login when this browser is to see it, its job list and the
subtabs this browser opened on it. First in the header, always: the Transfers tab (web/transfers.py: its panel).
The tabs themselves, their connections and logins, and the transfers are the app's, shared by every view."""
import re

from . import away, pull, tabmove, theme, viewbox
from .toast import toast

TRANSFERS = "transfers" # (the name of the Transfers tab in the header; a cluster tab's: its id)
WHOSE = re.compile(r"^((?:● )?SSH \S+(?::| ·)) ") # (the start of a connection's words: remote.connection_status)


def tab_dot(row):
  """The dot of a tab in the header: its connection's mark (remote.connection_status's first word) as a class"""
  if not row.get("destination"):
    return "none"
  mark = (row.get("connection") or "").split(" ", 1)[0]
  if mark == "●":
    return row.get("level") if row.get("level") in ("good", "warn", "bad") else "good"
  return "busy" if mark == "◌" else "idle"


class PathLabel(str):
  """A subtab's label that is a path, shortened, and the whole path: on a phone its end is the label (many begin alike)"""

  def __new__(cls, label, path):
    self = super().__new__(cls, label)
    self.path = path
    return self

def name_tab(tab, label):
  """Another label of a subtab (new_subtab's)"""
  if tab.label != label:
    tab.label = str(label)
    tab.update()
  tab.path.text = getattr(label, "path", "")


class SubtabPanel:
  """A panel with subtabs (this browser's): those that stay (fixed: name -> its box; HOME: the one shown when the one
  shown closes), and what this browser opened beside them (views: one each, with ✕). Its class makes self.view (the
  BrowserView), self.subtabs (the ui.tabs, with its fixed ui.tab's, its on_change: show_subtab) and self.area (where
  the boxes of the views go)"""
  HOME = "jobs"
  CLOSE_TIP = "close it"

  def init_subtabs(self):
    self.fixed = {} # subtab name -> the box of a subtab that stays
    self.fixed_views = {} # subtab name -> the view of a subtab that stays, if it has one (told when it is shown: tell_shown)
    self.views = {} # subtab name ("job <id>", "array <id>", "shell <n>", …) -> (its tab, its box, the view)
    self.told_shown = {} # subtab name -> what its view was told last (shown_changed)
    self.pending = set() # subtab names opened first, their view not made yet (open_pending)
    self.history = [] # the subtabs shown, the last one most recently (one that closes: back to the one before, as the terminal)

  def home(self):
    """The subtab shown when the one shown closes: HOME"""
    return self.HOME

  def new_subtab(self, name, label=None, icon=None):
    """A subtab of that name (with its ✕; icon: a concept's, in front of its label) and its box -> (its tab, its box)"""
    from nicegui import ui
    with self.subtabs:
      with ui.tab(name=name, label=str(label or name), icon=theme.icon(icon) or None) as tab:
        tab.path = ui.label(getattr(label, "path", "")).classes("q-tab__label slurp-narrow slurp-end") # (web/narrow.py: instead of the label)
        ui.button(icon="close").props('flat dense round size=xs aria-label="close"').on("click.stop", lambda: self.close_view(name)) \
          .tooltip(self.CLOSE_TIP) # (.stop: the click does not choose the tab it closes)
    with self.area:
      box = ui.column().classes("w-full " + viewbox.BOX)
    return tab, box

  def open_view(self, name, make, label=None, icon=None):
    """Show the subtab of that name (its label: the name, unless given; icon: a concept's), made the first time:
    make(box) -> its view"""
    if name not in self.views:
      tab, box = self.new_subtab(name, label, icon)
      self.views[name] = (tab, box, make(box))
    self.subtabs.set_value(name)
    self.show_subtab(name)

  def open_pending(self, name, label=None, icon=None):
    """Open first, then fill: the subtab of that name shown at once, a spinner in it until fill_view() makes its view
    (what it shows is still asked) -> whether it is new (False: open already, shown)"""
    from nicegui import ui
    new = name not in self.views
    if new:
      tab, box = self.new_subtab(name, label, icon)
      with box:
        with ui.column().classes("w-full gap-2 q-pa-md").props('data-testid="subtab-pending"'):
          ui.spinner(size="md")
          for width in ("60%", "45%", "52%"):
            ui.skeleton("text").style(f"width: {width}")
      self.views[name] = (tab, box, None) # (no view yet)
      self.pending.add(name)
    self.subtabs.set_value(name)
    self.show_subtab(name)
    return new

  def is_pending(self, name):
    return name in self.pending and name in self.views

  def fill_view(self, name, make, label=None, icon=None):
    """The view of a subtab opened by open_pending (its spinner goes): make(box) -> the view; its label as given ->
    whether it was (the subtab was closed meanwhile: not opened again)"""
    if not self.is_pending(name):
      return False
    tab, box, _ = self.views[name]
    box.clear()
    if label is not None:
      name_tab(tab, label)
    if icon is not None and theme.icon(icon) != tab.props.get("icon"):
      tab.props["icon"] = theme.icon(icon)
      tab.update()
    self.pending.discard(name)
    self.views[name] = (tab, box, make(box))
    self.told_shown.pop(name, None)
    self.show_subtab(self.subtabs.value)
    return True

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
    self.pending.discard(name)
    self.told_shown.pop(name, None)
    if tab is None:
      return
    end_view(view)
    if name in self.history:
      self.history.remove(name)
    if self.subtabs.value == name:
      self.subtabs.set_value(self.home())
    self.subtabs.remove(tab)
    box.delete()
    self.show_subtab(self.subtabs.value)

  def ended(self):
    """The panel goes (its tab closed, its page gone): the work of its views stops"""
    for _, _, view in self.views.values():
      end_view(view)
    for view in self.fixed_views.values():
      end_view(view)

  def show_subtab(self, name):
    for key, box in self.fixed.items():
      box.visible = key == name
    for key, (_, box, _) in self.views.items():
      box.visible = key == name
    if name in self.fixed or name in self.views:
      if name in self.history:
        self.history.remove(name)
      self.history.append(name)
    self.tell_shown()

  def tell_shown(self):
    """The views whose being shown changed are told (a view with shown_changed(shown): e.g. what it asks of the
    cluster only while it is shown): one is shown while its subtab is and its panel is (the page shows its tab)"""
    panel = getattr(self, "box", None)
    shown = [(key, (None, self.fixed[key], view)) for key, view in self.fixed_views.items()] + list(self.views.items())
    for key, (_, box, view) in shown:
      tell = getattr(view, "shown_changed", None)
      shown = bool(box.visible and (panel is None or panel.visible))
      if tell is not None and self.told_shown.get(key) != shown:
        self.told_shown[key] = shown
        try:
          tell(shown)
        except Exception:
          from ..state import log
          log.exception("telling a view that it is shown or hidden")


class TabPanel(SubtabPanel):
  """An app tab, as one browser shows it"""

  def __init__(self, view, uid):
    from nicegui import ui
    from .joblist import JobList
    from .login import LoginView
    from .menu import entry
    self.view, self.uid = view, uid
    self.row = {}
    self.login_shown_for = None # the login this browser shows (it connected, or the login waited for input): it stays
                                # shown until the tab is ready (a failed one: its messages can be read)
    self.asked = False          # this browser clicked Connect: the next login is shown at once
    self.asked_over = None      # …the login there was then (one before: not the next, it stays hidden)
    self.attached_for = None    # the login of the row the login view was last asked to show (asked once)
    self.init_subtabs()
    with ui.column().classes("w-full gap-2 " + viewbox.PANEL) as self.box:
      with ui.row().classes("items-center gap-3") as self.connect_bar:
        self.connect_note = ui.markdown("")
        self.connect_button = ui.button("Connect", on_click=lambda e: self.connect(e)).props("no-caps") # (e: the click, its sender spins)
      from .tabs import through_cloudflare # (a passphrase, a password, a code is typed in it: said in a page that came through Cloudflare)
      self.login = LoginView(view.core, view.hub, view.client, uid, on_change=self.refresh, cloudflare=lambda: through_cloudflare(view))
      self.login.card.visible = False
      # the subtabs: the job list, and what this browser opened on the tab (a job, an array): one each; its shells
      # (what it shows first: its overview, or its job list (Options: At the start a tab shows), as the terminal)
      self.jobs_open = view.core.start_page() == "jobs"
      first = "jobs" if self.jobs_open else "overview"
      with ui.row().classes("slurp-subnav items-center w-full no-wrap gap-2"):
        self.subtabs = ui.tabs(value=first, on_change=lambda e: self.show_subtab(e.value)).props("dense inline-label no-caps align=left") \
          .classes("min-w-0")
        tabmove.movable(self.subtabs) # (moved with the mouse: this page's order)
        ui.space()
        SIDE = "no-caps dense outline color=grey-8"
        ui.button("Shell on the cluster", icon="terminal", on_click=self.open_shell).props(SIDE).classes("q-px-sm slurp-wide") \
          .tooltip("a shell of this browser's on the tab (on the machine slurp runs on for a local tab), in a subtab")
        ui.button("Open a directory…", icon="folder_open", on_click=self.open_directory).props(SIDE).classes("q-px-sm slurp-wide") \
          .tooltip("your home, $SCRATCH, $PROJECT, … or a path: in a new subtab")
        ui.button("Map a directory…", icon="storage", on_click=self.map_directory).props(SIDE).classes("q-px-sm slurp-wide") \
          .tooltip("a directory of the cluster as a drive: on the machine slurp runs on, or on your own (a link)")
        # (on a phone the three are in a menu: beside them the subtabs had 75 of its 390px)
        with ui.button(icon="more_vert").props('flat round dense aria-label="Shell, directories" data-testid="tab-actions"').classes("slurp-narrow"):
          with ui.menu().props("anchor='bottom right' self='top right'"):
            entry("Shell on the cluster", "terminal", self.open_shell, "tab-action-shell")
            entry("Open a directory…", "folder_open", self.open_directory, "tab-action-directory")
            entry("Map a directory…", "storage", self.map_directory, "tab-action-drive")
      with self.subtabs: # (the overview, the first, always there; Jobs with ✕: the menu and the overview open it again)
        with tabmove.pinned(ui.tab(name="overview", label="Overview").props('data-testid="subtab-overview"')):
          ui.tooltip(OVERVIEW_TIP)
        with ui.tab(name="jobs", label="Jobs").props('data-testid="subtab-jobs"') as self.jobs_tab:
          ui.button(icon="close").props('flat dense round size=xs aria-label="close" data-testid="close-jobs"').on("click.stop", self.close_jobs).tooltip(JOBS_CLOSE_TIP)
        self.jobs_tab.visible = self.jobs_open
      self.area = ui.column().classes("w-full")
      with self.area:
        from .overview import OverviewView
        overview_box = ui.column().classes("w-full " + viewbox.BOX)
        with overview_box:
          self.overview = OverviewView(self, overview_box)
        self.jobs = JobList(self)
      self.jobs.on_open = self.row_opened
      self.fixed["overview"] = overview_box
      self.fixed_views["overview"] = self.overview
      self.fixed["jobs"] = self.jobs.box.classes(viewbox.BOX)
      self.fixed_views["jobs"] = self.jobs # (told when it is shown: a hidden list is not drawn again)
      from .shells import panel_made
      panel_made(self) # (this browser's shells of the tab come into their subtabs: once its page knows its browser tab)
      self.show_subtab(first)

  def update(self, row):
    self.row = row
    self.refresh()
    changed = getattr(self.overview, "row_changed", None) # (the overview follows the tab's row: its connection)
    if changed is not None:
      changed(row)

  def refresh(self):
    row = self.row
    login = row.get("login")
    where = row.get("destination") or ""
    idle = bool(row.get("needs_login")) and (row.get("state") in ("new", "closed") or not row.get("wanted"))
    connecting = row.get("state") == "connecting"
    # the login: shown when this browser asked for it, or it waits for input (sticky for that login); ended: only
    # where it was shown; the tab ready: hidden (as the TUI's login_visible, per browser)
    session = login["session"] if login else None
    if login and (self.asked and session != self.asked_over or login["may_need_user"]) and not row.get("ready"):
      self.login_shown_for, self.asked = session, False
    if login and self.login_shown_for not in (None, session) and row.get("wanted") and not row.get("ready"):
      self.login_shown_for = session # (the app's next login of the tab while this browser shows one: the one with the
                                     # command before the login after one without it failed, …: it shows that, at once)
    if row.get("ready") or not row.get("wanted") and not self.asked: # (its login did its part, or Disconnect ended it: it
      self.login_shown_for = None                                     # does not come back, ended, as the TUI's show_login)
    # (broken, not done: its session ended, its terminal is about to. The app saw it in that moment and looks again a second later)
    shown = (bool(login) and not row.get("ready") and self.login_shown_for == session
             and (connecting or login["done"] or row.get("state") == "broken"))
    if shown and self.login.session != session and self.attached_for != session:
      # (once per login of the row: the app may have a newer one already, which attach draws, and the row names it with
      # its next update; asking again on each redraw (its on_change) drew the login anew hundreds of times a second)
      from nicegui import background_tasks
      self.attached_for = session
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

  async def connect(self, event=None):
    """Connect (here or the overview's: the clicked button's spinner turns until the tab shows connecting)"""
    from .busy import busy
    async with busy(getattr(event, "sender", None), until=lambda: not self.connect_button.visible or not self.asked) as first:
      if not first:
        return
      self.asked, self.asked_over = True, (self.row.get("login") or {}).get("session")
      if not await self.view.core.connect(self.uid):
        self.asked = False

  def show_jobs(self, filter=None):
    """The job list (its subtab, opened again if it was closed: the menu's Job list, the overview's Jobs, the terminal's
    l of the categories window); filter: its filter set to that (a category's: cat:a/b)"""
    self.jobs_open = self.jobs_tab.visible = True
    self.subtabs.set_value("jobs")
    self.show_subtab("jobs")
    if filter is not None:
      self.jobs.filter_input.value = filter # (its on_change: the list filtered)

  def close_jobs(self):
    """✕ of Jobs: its subtab goes (its list stays loaded, the tab's); the subtab shown before it, or the overview"""
    self.jobs_open = self.jobs_tab.visible = False
    if "jobs" in self.history:
      self.history.remove("jobs")
    if self.subtabs.value == "jobs":
      self.subtabs.set_value(self.home())
      self.show_subtab(self.subtabs.value)

  def show_overview(self):
    """The overview (its subtab, always there)"""
    self.subtabs.set_value("overview")
    self.show_subtab("overview")

  def home(self):
    """What the tab shows when the subtab shown goes (the terminal's home_mode): the one shown before it that is still
    open (the overview always is; Jobs while open), else Jobs if open, else the last subtab, else the overview"""
    for name in reversed(self.history):
      if name == "overview" or name == "jobs" and self.jobs_open or name in self.views:
        return name
    if self.jobs_open:
      return "jobs"
    return list(self.views)[-1] if self.views else "overview"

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

  def map_directory(self):
    """Map a directory… (the TUI's F): the tab's drive on the machine slurp runs on, or a link for the user's own
    (web/drive.py) -> the task that shows its window"""
    from nicegui import background_tasks
    from .drive import open_drive
    return background_tasks.create(open_drive(self.view, self.uid), name="map a directory", context=self.view.client)

  def open_path(self, path, **how):
    """A file or a directory of the tab in its view, in a subtab (web/files.py)"""
    from .files import open_path
    open_path(self, path, **how)

  def ended(self):
    """The panel goes (its tab closed, its page gone): the work of its views stops"""
    super().ended()
    if getattr(self, "file_scheduler", None) is not None:
      self.file_scheduler.close()


ABOUT_TIP = "about slurp: how it works, its version, the machine it runs on" # (the terminal's)
OVERVIEW_TIP = "the cluster at a glance: the first subtab of every tab, always there" # (the terminal's)
JOBS_CLOSE_TIP = "close the job list" # (the terminal's, without its key: Ctrl-W)


def end_view(view):
  """A view's subtab goes: what it runs on the cluster stops (a search of the subdirectories, a line count, a search in
  a file: they ran on until done, their results dropped): its scheduler's workers are aborted (not view.close(): a
  shell's ends the shell, which outlives its page a while). A view with ended() is told: there it ends what it began
  itself (a subscription of the hub, a timer: else it is kept, and called, until the page is gone)"""
  for end in (getattr(getattr(view, "scheduler", None), "close", None), getattr(view, "ended", None)):
    if end is not None:
      try:
        end()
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
    self.shown = None # the cluster tab it shows (while it shows Transfers: the one shown before, to go back to)
    self.history = [] # the tabs this page showed, the last one most recently (the one shown closed: back to the one before, as the terminal)
    self.in_transfers = False # it shows the Transfers tab
    self.transfers_panel = None # web/transfers.py's TransfersPanel (made when first shown)
    self.begun = False # the tabs were shown once (what it starts on is decided)
    self.links = None # web/links.py's LinksControl: the header's words of the links and the drive, the countdown
    self.menu, self.menu_items = None, {} # the ☰ menu's list and its entries {action: ui.menu_item} (web/menu.py)

  def build(self):
    from nicegui import ui
    from ..resources import logo
    self.client.slurp_view = self # (what the page's views reach it by: the ? of each view, web/help.py)
    from ..config import load_config
    from .theme import dark
    self.dark = ui.dark_mode(dark(load_config())) # (Options' "Light or dark in the web UI": every page follows it)
    with ui.header().classes("slurp-header items-center gap-2 py-1 px-3"):
      from . import menu
      menu.add_menu(self) # (☰ Menu, first: as the terminal's)
      ui.html(logo.svg(size=32, boxed=True), sanitize=False) # (slurp's own drawing)
      ui.label("slurp").classes("slurp-brand")
      from .. import VERSION_TEXT
      ui.label(VERSION_TEXT).classes("slurp-version").props('data-testid="version"') # (as the terminal's title)
      from .update import add_update_button
      add_update_button(self) # (⬆ slurp <version>: while a newer one is known, as the terminal's title bar)
      self.tabs = ui.tabs(on_change=lambda e: self.show(e.value)).props("dense inline-label no-caps align=left").classes("slurp-nav q-ml-sm")
      tabmove.movable(self.tabs) # (moved with the mouse: this page's order, the app's stays)
      tabmove.listen(self.client)
      with self.tabs: # (always there, first, as the terminal's: New transfer and the endpoints are in it)
        with ui.tab(name=TRANSFERS, label=self.transfers_label(), icon=theme.icon("transfer")).classes("q-mr-md " + tabmove.PINNED) as self.transfers_tab:
          ui.tooltip("the transfers of data between the tabs") # (in the tab: beside it, it would be a child of the tabs)
      from . import tabsbar
      tabsbar.add_button(self) # (+: a new tab, as the terminal's)
      ui.button(icon="info_outline", on_click=self.open_about).props('flat dense round size=sm aria-label="About slurp" data-testid="about"') \
        .tooltip(ABOUT_TIP) # (as the terminal's ? slurp, after +)
      ui.space()
      from .links import LinksControl
      self.links = LinksControl(self) # (the footer's words of links and drives, ⏱: of the tab shown)
      # (the state of the shown tab's connection; a click: its connection window, as on the terminal's footer)
      with ui.element("div").classes("slurp-pill cursor-pointer") as self.connection_pill: # (its words take the click)
        self.connection_dot = ui.element("span").classes("slurp-dot none")
        self.connection = ui.label("").props('data-testid="connection"').on("click", self.open_connection)
        ui.tooltip("the connection of the tab shown: a click opens its window")
      self.status_page = ui.link("", "#", new_tab=True).classes("text-sm text-primary slurp-status") # (its site's, while the login fails)
      self.status_page.visible = False
    pull.without_button(lambda: None).classes(pull.PAGE) # (what has nothing to load again: an answer of slurp's)
    self.area = ui.column().classes("w-full")
    with self.area: # (the TUI's words)
      with ui.column().classes("w-full items-center q-pa-xl gap-3 text-center").props('data-testid="no-tabs"') as self.no_tabs: # (an empty state)
        ui.icon(theme.icon("cluster"), size="48px").classes("text-grey-6")
        self.no_tabs_label = ui.label(tabsbar.NO_TABS).classes("text-grey-7").style("max-width: 60ch")
        async def add():
          await tabsbar.add_tab(self)
        ui.button(tabsbar.ADD_LABEL, icon="add", on_click=add).props("no-caps unelevated color=primary")
    self.update(self.core.tabs())
    self.hub.subscribe(self.client, None, "tabs", self.update) # (the app pushes them when they change)
    self.hub.subscribe(self.client, None, "notice", self.notice, every_tab=True)
    self.hub.subscribe(self.client, None, "transfers", self.transfers_changed)
    self.hub.subscribe(self.client, None, "transfer-notice", self.transfer_notice)
    self.hub.subscribe(self.client, None, "link-notice", self.link_notice)
    self.hub.subscribe(self.client, None, "tab-notice", self.link_notice) # (what someone did to a tab: shown the same way)
    self.hub.subscribe(self.client, None, "options", self.options_saved) # (a view saved Options, muted a rule)
    self.client.on_delete(self.ended) # (the page gone: its work stops)

  def ended(self):
    for panel in [*self.panels.values(), *([self.transfers_panel] if self.transfers_panel is not None else [])]:
      panel.ended()
    if self.links is not None:
      self.links.ended()

  async def open_about(self):
    """? slurp: About slurp (web/about.py)"""
    from .about import open_about
    await open_about(self)

  async def open_connection(self):
    """A click on the header's words of the connection: the connection window of the tab shown (web/connwindow.py);
    none while it shows Transfers or no tab"""
    if self.in_transfers or self.shown not in self.rows:
      return
    from .connwindow import open_connection
    await open_connection(self, self.shown)

  def link_notice(self, data):
    """What someone did to a link (made, extended, revoked, a new password), what a web link says, and what someone
    did to a tab (added, its SSH settings saved, closed): every browser shows it, whatever it shows, titled with the
    tab"""
    from .links import said
    title, message, severity, seconds = data
    if away.unheard(self.client, severity):
      return
    said(message, severity, title, seconds) # (clear of the buttons of a link's window, which may be open)

  async def look_changed(self):
    """Options' "Light or dark in the web UI" was saved: this page takes it"""
    import asyncio

    from ..config import load_config
    from .theme import dark
    value = dark(await asyncio.to_thread(load_config))
    if not self.client.is_deleted:
      self.dark.value = value

  def options_saved(self, data):
    """A view saved Options or muted a rule: every browser but the page that did it (it says its own answer) is told,
    whatever it shows; then what the page shows follows (web/options.py)"""
    from .links import said
    from .options import options_changed
    if data.get("said") and data.get("page") != self.client.id and not away.unheard(self.client, "information"):
      said(data.get("said_web") or data["said"], "information", "Options", 6)
    options_changed(self, data)

  SEVERITY = {"warning": "warning", "error": "negative"}

  def notice(self, uid, data):
    """A notification nobody caused (an automatic reconnect, "connected to", a link event, a warning of slurp's): shown
    while this browser shows its tab"""
    if uid != self.shown or self.in_transfers:
      return
    title, message, severity = data
    if away.unheard(self.client, severity):
      return
    from .links import SAID # (a link's login or loss is among them: where the links' notifications are, clear of their dialogs' buttons)
    toast(message, caption=title or None, type=self.SEVERITY.get(severity, "info"), multi_line=True, position=SAID)

  # ---- the Transfers tab
  def transfers_label(self):
    """The tab's label as the terminal's (how many run, or wait); its symbol: the tab's icon"""
    from .. import transferview as TV
    return TV.plain(self.core.transfers()["label"])

  def transfers_changed(self, _ids=None):
    """The app published the transfers: the tab's label, and what runs in the header's words (on every tab)"""
    label = self.transfers_label()
    if self.transfers_tab.label != label:
      self.transfers_tab.label = label
      self.transfers_tab.update()
    self.show_connection()

  def transfer_notice(self, data):
    """What a transfer says that nobody caused (a run ended: done, failed: …, paused): every browser shows it,
    whatever it shows, titled with the transfer's name"""
    from .cancel import notify
    _tid, name, message, severity, seconds = data
    if away.unheard(self.client, severity):
      return
    notify(message, severity, name, seconds)

  def transfers(self):
    """The panel of the Transfers tab (made the first time; shown or not)"""
    if self.transfers_panel is None:
      from .transfers import TransfersPanel
      with self.area:
        self.transfers_panel = TransfersPanel(self)
      self.transfers_panel.box.visible = self.in_transfers
    return self.transfers_panel

  def show_transfers(self, sub=None):
    """Show the Transfers tab: what it showed last, or sub: "list", "endpoints", a transfer's id (its subtab) -> its
    panel"""
    from nicegui import ui
    panel = self.transfers()
    self.in_transfers = True
    if self.tabs.value != TRANSFERS:
      self.tabs.value = TRANSFERS
    for other in self.panels.values():
      other.box.visible = False
      other.tell_shown()
    panel.box.visible = True
    panel.tell_shown()
    self.no_tabs.visible = False
    if sub is not None:
      panel.show(sub)
    panel.shown()
    self.show_connection()
    ui.page_title("slurp · Transfers")
    return panel

  def show_cluster(self, uid):
    """Show a cluster tab (from the Transfers tab: a transfer's job, a path, its login) -> its panel; None: it is gone"""
    if uid not in self.rows:
      return None
    self.tabs.value = str(uid)
    self.show(str(uid))
    return self.panels.get(uid)

  def tab_order(self):
    """The cluster tabs' uids in the order this page shows them (moved with the mouse: its own)"""
    at = {id(item): uid for uid, item in self.tab_items.items()}
    return [at[id(c)] for c in self.tabs.default_slot.children if id(c) in at]

  def update(self, rows):
    from nicegui import ui
    order = self.tab_order() # (where the tabs were: one closed that this page never left goes to the one in its place)
    self.rows = {r["id"]: r for r in rows}
    self.history = [uid for uid in self.history if uid in self.rows]
    for uid in [u for u in self.tab_items if u not in self.rows]: # (a tab closed in the TUI)
      self.tabs.remove(self.tab_items.pop(uid))
      panel = self.panels.pop(uid, None)
      if panel is not None:
        panel.ended()
        panel.box.delete()
    for row in rows:
      label = row["name"]
      # (the state of its connection, as the terminal's mark after the name: connected (●) a dot of its level,
      # connecting (◌) a pulsing ring, not connected (○) a ring; a spinner while its list loads, as the TUI's ⟳)
      dot = "slurp-dot " + tab_dot(row)
      item = self.tab_items.get(row["id"])
      if item is None:
        with self.tabs:
          item = self.tab_items[row["id"]] = ui.tab(name=str(row["id"]), label=label)
          with item:
            item.slurp_dot = ui.element("span").classes(dot).props('data-testid="tab-dot"').style("margin-left: 6px")
            item.slurp_spin = ui.spinner(size="12px").props('data-testid="tab-loading"').style("margin-left: 4px")
        from . import tabsbar
        tabsbar.tab_made(self, row["id"], item) # (its ✕)
      elif item.label != label:
        item.label = label
        item.update()
      if item.slurp_dot.classes != dot.split():
        item.slurp_dot.classes(replace=dot)
      item.slurp_spin.visible = bool(row.get("loading"))
    if self.shown not in self.rows and rows: # (at first the tab the TUI shows; the one shown closed: the one shown before it, as the terminal)
      if self.shown is None:
        first = next((r for r in rows if r.get("in_tui")), rows[0])
      elif self.history:
        first = self.rows[self.history[-1]]
      else: # (it showed no other one: the tab in its place, the last one if it was the last, as the terminal)
        first = rows[min(order.index(self.shown) if self.shown in order else 0, len(rows) - 1)]
      if self.in_transfers or self.shown is None and self.tabs.value is None and self.core.transfers().get("in_tui"):
        self.shown = first["id"] # (it shows Transfers, at first as the terminal does: the tab to go back to)
        if not self.in_transfers:
          self.show_transfers()
      else:
        self.tabs.value = str(first["id"])
        self.show(str(first["id"]))
    elif not rows and not self.begun and not self.in_transfers and self.core.transfers().get("in_tui"):
      self.show_transfers() # (at first, no cluster tab at all: Transfers too while the terminal shows its own)
    self.begun = True
    for uid, panel in self.panels.items():
      panel.update(self.rows[uid])
    self.no_tabs.visible = not rows and not self.in_transfers
    if not rows:
      self.shown = None
    from . import menu
    menu.update(self) # (an entry for a tab: while there is one)
    self.show_connection()

  def show(self, name):
    from nicegui import ui
    if name == TRANSFERS:
      if not self.in_transfers:
        self.show_transfers()
      return
    try:
      uid = int(name)
    except (TypeError, ValueError):
      return
    if uid not in self.rows:
      return
    self.shown = uid
    if uid in self.history:
      self.history.remove(uid)
    self.history.append(uid)
    self.in_transfers = False
    if self.transfers_panel is not None:
      self.transfers_panel.box.visible = False
      self.transfers_panel.hidden()
      self.transfers_panel.tell_shown()
    if uid not in self.panels:
      with self.area:
        self.panels[uid] = TabPanel(self, uid)
      self.panels[uid].update(self.rows[uid])
    for u, panel in self.panels.items():
      panel.box.visible = u == uid
      panel.tell_shown()
    self.show_connection()
    ui.page_title(f"slurp · {self.rows[uid]['name']}")

  def show_connection(self):
    """The state of the shown tab's connection, as the TUI's footer says it (the app says it in the tab's row, each
    second while it changes: a reconnect counts down), then what the transfers do (the manager's footer: ⇅ 1 · 42 % ·
    1.2 MB/s), on every tab, as the terminal's status line"""
    row = self.rows.get(self.shown) if not self.in_transfers else None
    panel = self.panels.get(self.shown)
    if self.in_transfers: # (the Transfers tab has no connection of its own: its name)
      words = "Transfers"
    elif row is None:
      words = ""
    elif "status" in row: # (whose it is, a new line, how it is: two lines on a phone, web/narrow.py; a wide page shows a space)
      words = WHOSE.sub("\\1\n", row["status_login"] if panel is not None and panel.login.card.visible else row["status"])
    else:
      words = f"{row['where']} · {row['connection'].split(' ', 1)[-1]}" # (its dot: the pill's, in the level's colour)
    text = " · ".join(part for part in (words, self.core.transfers()["footer"]) if part)
    # (which tab this page shows: the app says who else shows a tab when one is closed, ui/webcore_tabs.py)
    self.server.showing[self.client.id] = None if self.in_transfers else self.shown
    if self.connection.text != text:
      self.connection.text = text
      # (a good or slow connection's words begin with a ● of their own, in the text's colour: the pill's says the level)
      dotted = text.startswith("●")
      self.connection.classes(add="slurp-dotted" if dotted else "", remove="" if dotted else "slurp-dotted")
    level = (row or {}).get("level")
    dot = f"slurp-dot {level if level in ('good', 'warn', 'bad') else 'none'}"
    if self.connection_dot.classes != dot.split():
      self.connection_dot.classes(replace=dot)
    self.connection_pill.visible = bool(text)
    if self.links is not None: # (of the tab shown now)
      self.links.refresh()
    url = (row or {}).get("status_page")
    self.status_page.visible = bool(url)
    if url and self.status_page.props.get("href") != url:
      self.status_page.text = f"check {url.split('://', 1)[-1].rstrip('/')}"
      self.status_page.props["href"] = url
      self.status_page.update()
