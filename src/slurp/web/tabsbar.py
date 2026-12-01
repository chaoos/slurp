"""Adding and closing tabs in a browser (the TUI's + and the ✕ of a tab, with its question): + in the header (the form
of a new tab: web/sshform.py; the new tab is shown, with its login), ✕ in each tab (the terminal's question with who
else shows the tab; refused while slurp's terminal has unsaved edits in it), and what a page without tabs says.

A STUB of the foundation: part B of M5's stage 1 fills it (the signatures stay). web/view.py calls add_button once,
in the header after the tabs, and tab_made for each tab's ui.tab when it is made."""

# (the TUI's words: "No tabs. The + button above adds a connection (…)")
NO_TABS = "No tabs. The + button above adds a connection (blank for the machine slurp runs on, or an SSH destination)."


def add_button(view):
  """+ in the header (built in the current slot: after the tabs) -> its element"""
  from nicegui import ui
  async def clicked():
    await add_tab(view)
  return ui.button("+", on_click=clicked).props('flat dense no-caps text-color=white data-testid="tab-add"').tooltip("add a tab")

def tab_made(view, uid, item):
  """A tab's ui.tab was made (item): what belongs in it (its ✕), built in it"""
  from nicegui import ui
  async def clicked():
    await close_tab(view, uid)
  with item: # (.stop: the click does not choose the tab it closes)
    ui.button("✕").props('flat dense size=xs data-testid="tab-close"').on("click.stop", clicked).tooltip("close the tab")

async def add_tab(view):
  """+: the form of a new tab (sshform.new_tab); added: this browser shows it, with its login (tabs.show_new) -> its
  uid, None: none added"""
  from .sshform import new_tab
  from .tabs import show_new
  uid = await new_tab(view)
  if uid is not None and not view.client.is_deleted:
    await show_new(view, uid)
  return uid

async def close_tab(view, uid):
  """✕ of a tab: asked (core.tab_close_question: the terminal's question and who else shows it; refused: said), then
  closed (core.tab_close) -> whether it was closed"""
  from .tabs import GONE, not_there, tell
  row = view.rows.get(uid)
  if row is None:
    tell(GONE, "warning")
    return False
  not_there(f"closing the tab {row['name']}")
  return False
