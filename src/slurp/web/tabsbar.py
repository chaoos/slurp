"""Adding and closing tabs in a browser (the TUI's + and the ✕ of a tab, with its question): + in the header (the form
of a new tab: web/sshform.py; the new tab is shown in this browser, with its login), ✕ in each tab (the terminal's
question with who else shows the tab; refused while slurp's terminal has unsaved edits in it), and what a page without
tabs says.

web/view.py calls add_button once, in the header after the tabs, and tab_made for each tab's ui.tab when it is made.
The tabs are the app's, shared by every view: a tab added or closed here is added or closed for slurp's terminal and
every browser (core.tab_add, core.tab_close: ui/webcore_tabs.py). The question's text is the app's
(core.tab_close_question); who added or closed a tab the app says to every browser itself (the topic "tab-notice":
BrowserView shows it, in this browser too: it is its answer). This page says only what the app refused. A page loses a
closed tab by the topic "tabs" (BrowserView.update: its panel ends, it shows another tab, or NO_TABS); the dialogs of
that tab which the page has open go with it (closes_with_tab: the close question, where a shell opens, Open a
directory…, Map a directory, the setup of a link to it)."""

import weakref

# (the TUI's words; its + is above too: in the header)
NO_TABS = "No tabs. The + button above adds a connection (blank for the machine slurp runs on, or an SSH destination)."
ADD_TIP = "Add a local or SSH cluster" # (the TUI's)
CLOSE_TIP = "close the tab"            # (the TUI's)
ENDING = "slurp is ending"

busy = weakref.WeakKeyDictionary() # a page's view -> what it asks now ("add", a tab's uid: its close question): each once


def add_button(view):
  """+ in the header (built in the current slot: after the tabs) -> its element"""
  from nicegui import ui
  async def clicked():
    await add_tab(view)
  return ui.button("+", on_click=clicked).props('flat dense no-caps text-color=white data-testid="tab-add"').tooltip(ADD_TIP)

def tab_made(view, uid, item):
  """A tab's ui.tab was made (item): its ✕, built in it"""
  from nicegui import ui
  async def clicked():
    await close_tab(view, uid)
  with item: # (.stop: the click does not choose the tab it closes)
    ui.button("✕").props('flat dense size=xs text-color=white data-testid="tab-close"').on("click.stop", clicked).tooltip(CLOSE_TIP)

def once(view, key):
  """This page asks that now (+'s form, a tab's close question: a second click while the app is asked opens no second
  one) -> the function that ends it, None: it does already"""
  asked = busy.setdefault(view, set())
  if key in asked:
    return None
  asked.add(key)
  return lambda: asked.discard(key)

async def add_tab(view):
  """+: the form of a new tab (sshform.new_tab); added: this browser shows it, with its login (tabs.show_new; the
  terminal and the other browsers keep showing what they show) -> its uid, None: none added"""
  from .sshform import new_tab
  from .tabs import show_new
  done = once(view, "add")
  if done is None:
    return None
  try:
    uid = await new_tab(view)
    if uid is not None and not view.client.is_deleted:
      await show_new(view, uid)
    return uid
  finally:
    done()

async def close_tab(view, uid):
  """✕ of a tab: asked (core.tab_close_question: the terminal's question and who else shows the tab; refused: said),
  then closed (core.tab_close: it looks again) -> whether it was closed"""
  from .tabs import GONE, by, tell
  done = once(view, uid)
  if done is None:
    return False
  try:
    if uid not in view.rows:
      tell(GONE, "warning")
      return False
    try:
      asked = await view.core.tab_close_question(uid, view.client.id)
    except RuntimeError:
      asked = {"error": ENDING}
    if view.client.is_deleted:
      return False
    if "question" not in asked: # (its tab is closed; unsaved edits in slurp's terminal: nothing is asked)
      tell(asked.get("refused") or asked.get("error") or GONE, "warning", timeout=10 if "refused" in asked else None)
      return False
    if not await ask(view, uid, *asked["question"]) or view.client.is_deleted:
      return False
    try:
      why = await view.core.tab_close(uid, by=by(view))
    except RuntimeError:
      why = ENDING
    if view.client.is_deleted: # (the page's tab is gone by now, with its panel: nothing of it is touched)
      return False
    if why:
      tell(why, "warning", timeout=10)
    return not why
  finally:
    done()

async def ask(view, uid, title, message, label):
  """The close question (the TUI's ConfirmScreen: No, or the button that closes): it asks, so only its buttons and Esc
  close it -> whether it was confirmed. Its tab closed by another view meanwhile: it goes (every browser is told who
  closed the tab: nothing more is said)"""
  from nicegui import ui
  from .job_actions import answer_of, asking
  with asking() as dialog, ui.card().classes("w-full max-w-2xl").props('data-testid="tab-close-question"'):
    ui.label(title).classes("text-weight-bold")
    ui.label(message).style("white-space: pre-wrap")
    with ui.row().classes("w-full justify-end gap-2"):
      ui.button("No", on_click=lambda: dialog.submit(False)).props("flat no-caps")
      ui.button(label, color="negative", on_click=lambda: dialog.submit(True)).props("no-caps")
  end = closes_with_tab(view, uid, dialog)
  try:
    return bool(await answer_of(dialog))
  finally:
    end()

def closes_with_tab(view, uid, dialog):
  """A dialog of a tab (it asks about the tab, or for something on it) goes when its tab is closed by another view,
  as closed without an answer -> the function that ends this (call it when the dialog closes). Every browser is told
  who closed the tab: nothing more is said"""
  def tabs_changed(rows):
    if all(row["id"] != uid for row in rows) and not dialog.is_deleted:
      dialog.submit(None)
  return view.hub.subscribe(view.client, None, "tabs", tabs_changed)
