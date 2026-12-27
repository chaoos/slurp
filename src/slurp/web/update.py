"""A newer slurp in a browser (the terminal's ⬆ in its title bar and UpdateScreen, ui/screens/dialogs.py; decision L4.7
of M5): ⬆ slurp <version> in the header while the app knows a newer slurp (the topic "update", of no tab), a click shows
how to update it: what changed, the command that updates it as it was installed on the machine slurp runs on, with
Copy, and that slurp must be started again there (a browser cannot quit slurp: decision R3), Skip this version. Check
for updates (the ☰ menu) asks PyPI now (the app, in a thread). The words are update.py's (web=True)."""

from .. import update
from .busy import busy_click


def add_update_button(view):
  """⬆ slurp <version> in the header (hidden while no newer slurp is known), following the topic "update" -> it"""
  from nicegui import background_tasks, ui
  view.update_button = ui.button("", on_click=lambda: background_tasks.create(open_update(view), name="update", context=view.client)) \
    .props('flat dense no-caps data-testid="update"').classes("slurp-update").tooltip("a newer slurp is there: how to update")
  view.update_version = None
  shown(view, None)
  view.hub.subscribe(view.client, None, "update", lambda data: update_changed(view, data))
  async def known():
    try:
      shown(view, (await view.core.update_info())["version"])
    except RuntimeError: # (slurp is ending)
      pass
  background_tasks.create(known(), name="update known", context=view.client)
  return view.update_button

def add_update_entry(view):
  """Its twin on a phone: the first entry of ☰ (in the current slot: the menu; shown() follows for both)"""
  from nicegui import background_tasks
  from .menu import entry
  view.update_entry = entry("", None, lambda: background_tasks.create(open_update(view), name="update", context=view.client), "menu-update") \
    .classes("slurp-narrow text-primary")
  view.update_entry.visible = False

def shown(view, version):
  """The header's ⬆ for that version, and ☰'s (None: hidden)"""
  view.update_version = version
  view.update_button.visible = view.update_entry.visible = bool(version)
  if version:
    view.update_button.text = f"⬆ slurp {version}"
    view.update_entry.default_slot.children[-1].text = view.update_button.text

def update_changed(view, data):
  """The app found a newer slurp, or one was skipped (in any view: said with who did it, but in the page that did,
  which says its own words): the header follows"""
  from ..optionsview import where_text
  from .links import said
  data = data or {}
  if data.get("skipped") and data.get("page") != view.client.id:
    said(update.skipped_text(data["skipped"], where_text(data.get("by"))), "information", update.CHECK_TITLE, 6)
  shown(view, data.get("version"))

async def check_updates(view):
  """Check for updates: PyPI asked now (by the app); a newer slurp: its dialog, else said"""
  from .tabs import tell
  tell(update.ASKING, timeout=4)
  answer = await view.core.update_check()
  if answer["newer"]:
    await open_update(view, answer["version"])
  else:
    tell(answer["said"], answer["severity"], update.CHECK_TITLE, 8 if answer["severity"] == "warning" else 6)

async def open_update(view, version=None):
  """How to update to the newer slurp (version; None: the one the app knows): its dialog, which only shows"""
  from nicegui import ui
  from .clipboard import copy_box, copy_text
  from .help import help_corner
  from .tabs import by, tell
  info = await view.core.update_info()
  version = version or info["version"]
  if not version:
    return
  with ui.dialog() as dialog, ui.card().style("width: min(100ch, 96vw); max-width: 96vw").props('data-testid="update-dialog"'):
    help_corner("UpdateScreen")
    ui.label(update.title(version, info["current"])).classes("text-weight-bold")
    with ui.row().classes("gap-0 items-baseline"):
      for text, style in update.changed_parts():
        if style.startswith("link "):
          ui.link(text, style[5:], new_tab=True)
        else:
          ui.label(text).style("white-space: pre-wrap")
    ui.label(update.installed(info["how"], web=True))
    copy_box(info["command"], lambda: copy_text(info["command"], "the update command"), "copy the command", testid="update-command")
    ui.label(update.restart(web=True))
    with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
      async def skip():
        await view.core.update_skip(version, by=by(view), page=view.client.id)
        dialog.close()
        tell(update.skipped_text(version), timeout=5)
      ui.button(update.SKIP, on_click=busy_click(skip)).props("no-caps flat").tooltip(update.SKIP_TIP)
      ui.button("Close", on_click=dialog.close).props("no-caps flat")
  dialog.open()
  await dialog
  dialog.delete()
