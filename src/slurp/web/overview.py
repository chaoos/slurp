"""The overview of a tab in a browser (the terminal's OverviewScreen, ui/screens/overview.py; slurp/overviewview.py says
what it shows): the first subtab of every tab, always there. In a card: the tab's name, what the cluster is, its
health (connected only), the SSH session (not connected: why; connecting: "log in below" where this page shows the
login; a host key that changed, said plainly), the tab's transfers (a click: Transfers), Jobs with how many run and
wait (or "No Slurm available"), Quota, Health, Connect, Disconnect (Abort before the login answers), SSH settings…, the
site's pack and its status page and docs (in a new browser tab).

What it shows of the cluster is the tab's one load (the app's load_overview, shared with the terminal's overview and
Health and every page): asked when the overview is shown and every few seconds while it is (the app starts the load
when the last answer is older than overviewview.STALE), followed from the tab's topic "overview" (each load's start and
end), "jobs" (Jobs' counts) and the tab's row (its connection, its login: TabPanel.update). Nothing is asked while it is
hidden."""

from . import pull, theme
from .. import overviewview as OV
from ..clusterinfo import HEALTH_STYLES
from .away import away
from .help import help_button
from .busy import busy_click

ASK_EVERY = 5 # seconds between the asks while it is shown (the app loads again when the answer is older than STALE)
RELOAD_TIP = "ask the cluster again now" # (the terminal's r: a button here, a draft)
# the words of a style (Rich's names) as classes of a label
WORDS = {"bold": "text-weight-bold", "dim": "text-grey-6", "italic": "text-italic", "red": "text-red-8", "yellow": "text-amber-9",
         "green": "text-green-8", "blue": "text-blue-8", "magenta": "text-purple-7", "cyan": "text-cyan-8"}
NEVER = object() # (what no line was drawn with)


def style_classes(style):
  """The classes and the CSS of a style of parts ("bold red", "bold underline", …)"""
  words = (style or "").split()
  return " ".join(WORDS[w] for w in words if w in WORDS), "text-decoration: underline; " if "underline" in words else ""

def show_parts(box, parts):
  """Parts [(text, style)] in box, in a line (a new line where a text has one); a "link <url>" part: a link that opens
  a new browser tab (the page stays); an "icon" part (the transfers': "icon <style>"): the icon of the concept its
  text names"""
  from nicegui import ui
  from .theme import icon
  box.clear()
  with box:
    for text, style in parts:
      style = style or ""
      if style == "icon" or style.startswith("icon "):
        name = icon(text)
        if name:
          ui.icon(name).classes("slurp-pi " + style_classes(style[5:])[0])
        continue
      url = style[5:] if style.startswith("link ") else ""
      if url.startswith(("https://", "http://")):
        ui.link(text, url, new_tab=True).props('rel="noopener noreferrer"').style("overflow-wrap: anywhere")
        continue
      classes, css = style_classes(style)
      ui.label(text).classes(classes).style(f"display: inline; white-space: pre-wrap; {css}")

def status_style(row):
  """The colour of the SSH session's state, as the terminal's footer has it (remote.connection_status)"""
  state = row.get("state")
  if row.get("ready"):
    return HEALTH_STYLES.get(row.get("level"), "")
  if state in (None, "new"):
    return "dim"
  if state in ("closed", "connecting"):
    return "yellow"
  return "bold red" if row.get("wanted") else "red"


# the keys of the overview's facts (the terminal's overview has its lines without them: drafts, for Roman's OK)
FACT_KEYS = {"about": "Cluster", "health": "Health", "ssh": "SSH", "transfers": "Transfers"}

class OverviewView:
  """The overview of the panel's tab, made in its box (web/view.py's TabPanel, its fixed subtab "overview"): told
  shown_changed(shown) each time it is shown or hidden, ended() when its panel goes"""

  def __init__(self, panel, box):
    from nicegui import ui
    self.panel, self.view, self.core, self.uid = panel, panel.view, panel.view.core, panel.uid
    self.client = panel.view.client
    self.snap = None    # the tab's overview as the app said it last (core.overview, the topic "overview")
    self.shown = False  # its subtab is shown (shown_changed)
    self.done = False   # its panel went
    self.asking = False # an ask runs
    self.again = False  # …and another is wanted after it (the tab's jobs changed meanwhile)
    self.ticks = 0
    self.drawn = {}     # a line's key -> what it shows (drawn again only when it changes)
    flat = "no-caps dense outline"
    with box:
      with ui.column().classes("w-full items-center q-pa-md"):
        with ui.card().classes("gap-1 items-center").style("width: min(72ch, 96vw)").props('flat bordered data-testid="overview"') as self.card:
          with ui.row().classes("w-full items-center no-wrap gap-1"):
            ui.space()
            self.name_icon = ui.icon(theme.icon("cluster"), size="20px").classes("text-grey-7")
            self.name = ui.label("").classes("text-weight-bold text-center").props('data-testid="overview-name"')
            ui.space()
            reload = ui.button("Reload", icon=theme.icon("reload"), on_click=busy_click(self.reload)).props('no-caps dense flat data-testid="overview-reload"').tooltip(RELOAD_TIP)
            pull.reloads(reload, self.reload, lambda: (self.snap or {}).get("loading"))
            help_button("OverviewScreen")
          self.lines, self.keys = {}, {}
          # (its facts as a grid: a muted key, its value; a fact with nothing to say goes with its key)
          with ui.grid(columns="max-content 1fr").classes("w-full gap-x-4 gap-y-1 q-mt-xs items-baseline q-px-sm"):
            for key, classes in (("about", "text-grey-7"), ("health", ""), ("ssh", ""), ("transfers", "cursor-pointer")):
              self.keys[key] = ui.label(FACT_KEYS[key]).classes("text-grey-7 text-weight-medium").style("font-size: 12.5px")
              self.lines[key] = ui.element("div").classes(classes).props(f'data-testid="overview-{key}"')
          self.lines["transfers"].on("click", self.transfers_clicked)
          # (until the app's first answer: the facts' places, as a skeleton)
          with ui.column().classes("w-full gap-2 q-px-sm q-mt-xs").props('data-testid="overview-pending"') as self.pending:
            for width in ("55%", "80%", "40%"):
              ui.skeleton("text").style(f"width: {width}")
          with ui.row().classes("justify-center items-center gap-2 q-mt-sm") as self.links:
            self.jobs = ui.button("Jobs", icon=theme.icon("jobs"), on_click=self.jobs_pressed).props('no-caps unelevated data-testid="overview-jobs"') \
              .tooltip(OV.tip("jobs", web=True))
            self.no_slurm = ui.label(OV.NO_SLURM).classes("text-amber-9").props('data-testid="overview-no-slurm"')
            ui.button("Quota", icon=theme.icon("quota"), on_click=busy_click(self.quota_pressed)).props(f'{flat} data-testid="overview-quota"') \
              .tooltip(OV.tip("quota", web=True))
            ui.button("Health", icon=theme.icon("health"), on_click=busy_click(self.health_pressed)).props(f'{flat} data-testid="overview-info"') \
              .tooltip(OV.tip("health", web=True))
          self.connect = ui.button("Connect", icon=theme.icon("connect"), on_click=self.connect_pressed).props('no-caps data-testid="overview-connect"') \
            .classes("q-mt-sm").tooltip(OV.tip("connect", web=True))
          self.disconnect = ui.button("Disconnect", icon=theme.icon("disconnect"), on_click=busy_click(self.disconnect_pressed)) \
            .props('no-caps dense flat color=negative data-testid="overview-disconnect"').classes("q-mt-sm")
          with self.disconnect:
            self.disconnect_tip = ui.tooltip(OV.tip("disconnect", web=True))
          self.config = ui.button("SSH settings…", icon=theme.icon("options"), on_click=busy_click(self.config_pressed)) \
            .props(f'{flat} data-testid="overview-config"').classes("q-mt-sm").tooltip(OV.tip("config", web=True))
          self.site = ui.element("div").classes("text-center text-grey-7 q-mt-sm").props('data-testid="overview-site"')
      self.timer = ui.timer(1.0, self.tick, active=False)
    self.ends = [self.view.hub.subscribe(self.client, self.uid, "overview", self.overview_said),
                 self.view.hub.subscribe(self.client, self.uid, "jobs", self.jobs_said)]
    self.draw()

  # ---- what it is told
  def shown_changed(self, shown):
    self.shown = shown
    self.timer.active = shown and not self.done
    if shown and not self.done:
      self.ticks = 0
      self.draw()
      self.start(ask=True)

  def row_changed(self, row):
    """The tab's row changed (its connection, its login: web/view.py's TabPanel.update): drawn; ready now: asked"""
    ready = bool(row.get("ready"))
    was = self.drawn.get("ready")
    self.draw()
    if self.shown and ready and was is False:
      self.start(ask=True)

  def overview_said(self, data):
    """The tab's overview loads, or has its answer (the topic "overview")"""
    if isinstance(data, dict) and not self.done:
      self.snap = data
      self.draw()

  def jobs_said(self, _data=None):
    """The tab's jobs changed: Jobs' counts (asked again while shown; once shown again else)"""
    if self.shown and not self.done:
      self.start(ask=False)

  def tick(self):
    """(each second while shown) Drawn (the login this page shows comes and goes); every few seconds asked"""
    if self.done or self.client.is_deleted or away(self.client):
      return
    self.ticks += 1
    self.draw()
    if self.ticks % ASK_EVERY == 0:
      self.start(ask=True)

  def ended(self):
    self.done = True
    self.timer.active = False
    self.timer.cancel()
    for end in self.ends:
      end()

  # ---- asking
  def start(self, ask):
    from nicegui import background_tasks
    if self.asking:
      self.again = True
      return
    background_tasks.create(self.ask(ask), name="overview", context=self.client)

  async def ask(self, ask=True):
    """The tab's overview, asked of the app (ask: its load starts when it is due)"""
    if self.asking or self.done:
      return
    self.asking = True
    try:
      snap = await self.core.overview(self.uid, ask=ask)
    except RuntimeError: # (slurp is ending)
      return
    finally:
      self.asking = False
    if snap is not None and not self.done and not self.client.is_deleted:
      self.snap = snap
      self.draw()
      if self.again and self.shown:
        self.again = False
        self.start(ask=False)

  # ---- what it shows
  def connect_state(self, row):
    """As overviewview.connect_state, from the tab's row: "idle" (Connect), "connecting" (this page shows the login),
    else None"""
    if not row.get("destination") or row.get("ready"):
      return None
    if row.get("state") == "connecting":
      return "connecting" if self.panel.login.card.visible else None
    return "idle" if row.get("needs_login") and (row.get("state") in ("new", "closed") or not row.get("wanted")) else None

  def ssh_parts(self, row, state, live):
    snap = self.snap or {}
    destination = row.get("destination") or ""
    status = row.get("status_login") if self.panel.login.card.visible and row.get("status_login") else row.get("status")
    connection = [(status or row.get("connection") or "", status_style(row))]
    url = row.get("status_page")
    if url:
      connection += [(" · check ", "red"), (url.split("://", 1)[-1].rstrip("/"), f"link {url}")]
    return OV.ssh(destination, state, live, connection, snap.get("said") or [], snap.get("idle_why", "") if state == "idle" else "", web=True)

  def draw(self):
    if self.done or self.client.is_deleted:
      return
    row = self.panel.row or self.view.rows.get(self.uid, {})
    snap = self.snap or {}
    destination = row.get("destination") or snap.get("destination") or ""
    state = self.connect_state(row)
    live = not destination or bool(row.get("ready"))
    connected = state is None and live
    no_slurm = bool(snap.get("no_slurm"))
    name = row.get("name") or snap.get("name") or ""
    self.put("name", name, lambda v: setattr(self.name, "text", v))
    self.put("name_icon", theme.icon("cluster" if destination else "local"), lambda v: setattr(self.name_icon, "name", v))
    lines = {"about": [(snap["about"], "")] if snap.get("about") else [],
             "health": list(snap.get("health") or []) if connected and snap else [],
             "ssh": self.ssh_parts(row, state, live) if destination else [],
             "transfers": [(snap["transfers"], "cyan")] if snap.get("transfers") else []}
    for key, parts in lines.items():
      self.put(key, parts, lambda v, key=key: self.show_line(self.lines[key], v, self.keys[key]))
    self.put("site", list(snap.get("site") or []), lambda v: self.show_line(self.site, v))
    self.put("pending", self.snap is None, lambda v: setattr(self.pending, "visible", v))
    self.put("links", connected, lambda v: setattr(self.links, "visible", v))
    self.put("no_slurm", no_slurm, lambda v: (setattr(self.jobs, "visible", not v), setattr(self.no_slurm, "visible", v)))
    self.put("jobs", snap.get('jobs') or 'Jobs', lambda v: setattr(self.jobs, "text", v))
    self.put("connect", state == "idle", lambda v: setattr(self.connect, "visible", v))
    self.put("disconnect", bool(destination) and row.get("state") not in (None, "new", "closed", "local") and state != "idle",
             lambda v: setattr(self.disconnect, "visible", v))
    self.put("live", live, self.label_disconnect)
    self.put("config", bool(destination), lambda v: setattr(self.config, "visible", v))
    self.drawn["ready"] = bool(row.get("ready"))

  def put(self, key, value, show):
    if self.drawn.get(key, NEVER) != value:
      self.drawn[key] = value
      show(value)

  def show_line(self, box, parts, key=None):
    show_parts(box, parts)
    box.visible = any(text.strip() for text, _ in parts) # (no empty lines)
    if key is not None:
      key.visible = box.visible

  def label_disconnect(self, live):
    """Disconnect while the session answers; before: Abort (the login is given up)"""
    self.disconnect.text = "Disconnect" if live else "Abort"
    self.disconnect_tip.text = OV.tip("disconnect" if live else "abort", web=True)

  # ---- its controls
  async def reload(self):
    """Reload (the terminal's r): the tab's load now (one that runs is joined)"""
    try:
      await self.core.overview_reload(self.uid)
    except RuntimeError: # (slurp is ending)
      return
    await self.ask(ask=False)

  def jobs_pressed(self):
    if not (self.snap or {}).get("no_slurm"):
      self.panel.show_jobs()

  async def quota_pressed(self):
    from .quota import open_quota
    await open_quota(self.panel)

  async def health_pressed(self):
    from .clusterinfo import open_health
    await open_health(self.panel)

  async def connect_pressed(self):
    """Connect: its spinner turns until the tab shows connecting (Connect goes) or the app refused"""
    from .busy import busy
    async with busy(self.connect, until=lambda: not self.connect.visible or not self.panel.asked) as first:
      if first:
        await self.panel.connect()
        self.draw()

  async def disconnect_pressed(self):
    """Disconnect (Abort while it logs in): the session ends (the views showing the tab are told by the app)"""
    from . import tabs as T
    why = await T.disconnect(self.view, self.uid)
    if why and not self.client.is_deleted:
      name = self.panel.row.get("name", "")
      T.tell(f"{name}: {why}" if name and not why.startswith(name) else why, "warning")
    self.draw()

  async def config_pressed(self):
    from .sshform import edit_settings
    with self.view.area: # (the form is the page's: it goes with the tab itself)
      await edit_settings(self.view, self.uid)

  def transfers_clicked(self):
    if (self.snap or {}).get("transfers"):
      self.view.show_transfers()
