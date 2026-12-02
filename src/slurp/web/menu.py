"""The ☰ menu of a page (the terminal's ☰ Menu, ui/screens/menu.py; decision L2.5 of M5): first in the header, a list
under its button whose entries open the web UI's windows for the tab shown, in the terminal's order and groups. It has
what the web UI has of the terminal's menu (New job script also has a button above the job list, where the terminal
has its key n: decision L3.1 of M5): an entry the web UI does not have yet is not there (no entry that says "not
there"); the stages of M5 add theirs to ITEMS and ACTIONS.

An entry that acts on a tab (CLUSTER: the terminal's CLUSTER_ACTIONS) shows the tab first when the page shows
Transfers (the tab it showed before), as the terminal; with no tab it cannot be chosen. A click beside the list closes
it (it asks nothing)."""

from ..resources.icons import ICONS

# (action, label, icon of resources/icons.py); None: a line between groups. The terminal's order (its job list, Health,
# Quota, … group; its shell, directory, drive, transfer, … group; Categories, This slurp in your browser; Guides, Rule
# catalogue, Options, Check for updates, About), with what the web UI has
ITEMS = [
  ("interactive_job", "Interactive job", "interactive"),
  ("new_script", "New job script", "new_script"),
  None,
  ("categories", "Categories", "categories"),
  None,
  ("options", "Options", "options"),
]
CLUSTER = ("interactive_job", "new_script", "categories") # (they act on the tab shown)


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
  return ", ".join(label[0].lower() + label[1:] for _action, label, _icon in filter(None, entries()))

def label(action):
  """An entry's label with its icon in front (the TUI's plain symbol)"""
  item = next(i for i in ITEMS if i and i[0] == action)
  return f"{ICONS[item[2]][0]} {item[1]}" if item[2] in ICONS else item[1]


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

ACTIONS = {"interactive_job": interactive_job, "new_script": new_script, "categories": categories, "options": options}


async def run(view, action):
  """An entry chosen"""
  try:
    await ACTIONS[action](view)
  except RuntimeError as e: # (slurp is ending)
    if "slurp is ending" not in str(e):
      raise

def add_menu(view):
  """☰ Menu, built in the current slot (the header, first): its entries -> the button"""
  from nicegui import background_tasks, ui
  def chosen(action):
    background_tasks.create(run(view, action), name=f"menu: {action}", context=view.client)
  with ui.button("☰ Menu").props('flat dense no-caps text-color=white data-testid="menu"') as button:
    ui.tooltip(tip())
    with ui.menu().props('data-testid="menu-list"') as view.menu:
      view.menu_items = {}
      for item in entries():
        if item is None:
          ui.separator()
          continue
        action = item[0]
        view.menu_items[action] = ui.menu_item(label(action), on_click=lambda _e=None, a=action: chosen(a)) \
          .props(f'data-testid="menu-{action}"')
  return button

def update(view):
  """What can be chosen, as the page is now (an entry for a tab: while the page has one)"""
  for action, item in view.menu_items.items():
    if action in CLUSTER:
      item.enabled = bool(view.rows)
