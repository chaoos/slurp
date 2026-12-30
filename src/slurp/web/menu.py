"""The ☰ menu of a page (the terminal's ☰ Menu, ui/screens/menu.py; decision L2.5 of M5): first in the header, a list
under its button whose entries open the web UI's windows for the tab shown, in the terminal's order and groups. It has
what the web UI has of the terminal's menu (New job script also has a button above the job list, where the terminal
has its key n: decision L3.1 of M5): an entry the web UI does not have yet is not there (no entry that says "not
there"); the stages of M5 add theirs to ITEMS and ACTIONS.

An entry that acts on a tab (CLUSTER: the terminal's CLUSTER_ACTIONS) shows the tab first when the page shows
Transfers (the tab it showed before), as the terminal; with no tab it cannot be chosen. A click beside the list closes
it (it asks nothing)."""

from . import theme


# (action, label, icon of resources/icons.py); None: a line between groups. The terminal's order (its job list, Health,
# Quota, … group; its shell, directory, drive, transfer, … group; Categories, This slurp in your browser; Guides, Rule
# catalogue, Options, Check for updates, About), with what the web UI has
ITEMS = [
  ("job_list", "Job list", "jobs"),
  ("cluster_info", "Health", "health"),
  ("quota", "Quota", "quota"),
  ("scratch", "Old files in scratch", "scratch"),
  None,
  ("interactive_job", "Interactive job", "interactive"),
  ("new_script", "New job script", "new_script"),
  None,
  ("categories", "Categories", "categories"),
  ("phones", "Open on a phone…", "web"),
  None,
  ("guides", "Guides", "docs"),
  ("rule_catalogue", "Rule catalogue", "rules"),
  ("options", "Options", "options"),
  ("check_updates", "Check for updates", "reload"),
  ("about", "About slurp", "about"),
] # (no Quit: a browser cannot quit slurp, decision R3 of M5)
# (they act on the tab shown; the guides and the catalogue too: they are the tab's subtabs, with its cluster's facts)
CLUSTER = ("job_list", "cluster_info", "quota", "scratch", "interactive_job", "new_script", "categories", "guides", "rule_catalogue")


# (on a phone they are not in the header: here, after the entry named; not in ITEMS, whose words are the tooltip's)
NARROW_ITEMS = {"categories": [("web_view", "This slurp in your browser…", "web")]}


def entries():
  """ITEMS without a line at the start, at the end or after another"""
  out = []
  for item in ITEMS:
    if item is None and (not out or out[-1] is None):
      continue
    out.append(item)
  while out and out[-1] is None:
    out.pop()
  return out

def tip():
  """The button's tooltip: what is in it (the terminal's names them too, with its key)"""
  return ", ".join(label[0].lower() + label[1:].rstrip("…") for _action, label, _icon in filter(None, entries()))

def label(action):
  """An entry's label (its icon: the entry's, icon_of)"""
  return next(i for i in ITEMS if i and i[0] == action)[1]

def icon_of(action):
  """An entry's icon (Material Symbols) of its concept in resources/icons.py ("": none)"""
  return theme.icon(next(i for i in ITEMS if i and i[0] == action)[2])


# ---- what the entries do (each with the page's view; the parts' entry points, imported when called: a test stands in
# for them by name)
def shown_panel(view):
  """The panel of the tab the page shows; from Transfers: that tab is shown first (as the terminal); None: no tab"""
  if view.in_transfers and view.shown in view.rows:
    view.show_cluster(view.shown)
  if view.in_transfers or view.shown not in view.rows:
    return None
  return view.panels.get(view.shown)

async def categories(view):
  """Categories: the categories window of the tab shown, in a subtab (web/categories.py)"""
  from .categories import open_categories
  panel = shown_panel(view)
  if panel is not None:
    open_categories(panel)

async def interactive_job(view):
  """Interactive job: its dialog for the tab shown, then sbatch (web/interactive.py)"""
  from .interactive import open_interactive_job
  panel = shown_panel(view)
  if panel is not None:
    await open_interactive_job(panel)

async def new_script(view):
  """New job script: its dialog for the tab shown, then the script in its view (web/newscript.py)"""
  from .newscript import open_new_script
  panel = shown_panel(view)
  if panel is not None:
    await open_new_script(panel)

async def options(view):
  """Options: the dialog (web/options.py)"""
  from .options import open_options
  await open_options(view)

async def job_list(view):
  """Job list: the tab's job list, its subtab opened again if it was closed (web/view.py)"""
  panel = shown_panel(view)
  if panel is not None:
    panel.show_jobs()

async def cluster_info(view):
  """Health: its dialog for the tab shown (web/clusterinfo.py)"""
  from .clusterinfo import open_health
  panel = shown_panel(view)
  if panel is not None:
    await open_health(panel)

async def quota(view):
  """Quota: its dialog for the tab shown (web/quota.py)"""
  from .quota import open_quota
  panel = shown_panel(view)
  if panel is not None:
    await open_quota(panel)

async def scratch(view):
  """Old files in scratch: its subtab of the tab shown (web/scratch.py)"""
  from .scratch import open_scratch
  panel = shown_panel(view)
  if panel is not None:
    open_scratch(panel)

async def guides(view):
  """Guides: their subtab of the tab shown (web/guides.py)"""
  from .guides import open_guides
  panel = shown_panel(view)
  if panel is not None:
    open_guides(panel)

async def rule_catalogue(view):
  """Rule catalogue: its subtab of the tab shown (web/catalogue.py)"""
  from .catalogue import open_catalogue
  panel = shown_panel(view)
  if panel is not None:
    open_catalogue(panel, "")

async def check_updates(view):
  """Check for updates: PyPI asked now; a newer slurp: how to update it (web/update.py)"""
  from .update import check_updates
  await check_updates(view)

async def phones(view):
  """Open on a phone…: its dialog (web/phones.py)"""
  from .phones import open_phones
  await open_phones(view)

async def about(view):
  """About slurp: its dialog (web/about.py)"""
  from .about import open_about
  await open_about(view)

async def web_view(view):
  """This slurp in your browser…: the header's own, on a phone (web/links.py; looked up now: made after the menu)"""
  await view.links.web_setup()

ACTIONS = {"job_list": job_list, "cluster_info": cluster_info, "quota": quota, "scratch": scratch, "interactive_job": interactive_job,
           "new_script": new_script, "categories": categories, "guides": guides, "rule_catalogue": rule_catalogue, "options": options,
           "check_updates": check_updates, "about": about, "phones": phones, "web_view": web_view}


async def run(view, action):
  """An entry chosen"""
  try:
    await ACTIONS[action](view)
  except RuntimeError as e: # (slurp is ending)
    if "slurp is ending" not in str(e):
      raise

def entry(text, icon, on_click, testid):
  """An entry of a menu, its icon before its words (in the current slot: a ui.menu) -> its element"""
  from nicegui import ui
  with ui.menu_item(on_click=on_click).props(f'data-testid="{testid}"') as item:
    with ui.item_section().props("avatar").style("min-width: 32px"):
      if icon:
        ui.icon(icon, size="20px").classes("text-grey-7")
    ui.item_section(text)
  return item

def add_menu(view):
  """☰ Menu, built in the current slot (the header, first): its entries -> the button"""
  from nicegui import background_tasks, ui
  from .update import add_update_entry
  def chosen(action):
    background_tasks.create(run(view, action), name=f"menu: {action}", context=view.client)
  with ui.button(icon="menu").props('flat dense round aria-label="Menu" data-testid="menu"') as button:
    ui.tooltip(tip())
    with ui.menu().props('data-testid="menu-list"') as view.menu:
      view.menu_items, view.narrow_items = {}, {}
      add_update_entry(view) # (⬆ slurp <version>, on a phone: first, as it is the header's)
      for item in entries():
        if item is None:
          ui.separator()
          continue
        action = item[0]
        view.menu_items[action] = entry(label(action), icon_of(action), lambda _e=None, a=action: chosen(a), f"menu-{action}")
        for narrow, text, icon in NARROW_ITEMS.get(action, []):
          view.narrow_items[narrow] = entry(text, theme.icon(icon), lambda _e=None, a=narrow: chosen(a), f"menu-{narrow}").classes("slurp-narrow")
  return button

def update(view):
  """What can be chosen, as the page is now (an entry for a tab: while the page has one)"""
  for action, item in view.menu_items.items():
    if action in CLUSTER:
      item.enabled = bool(view.rows)
