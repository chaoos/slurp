"""About slurp in a browser (the terminal's AboutScreen, ui/screens/help.py, slurp/about.py): what slurp is, its version,
the machine it runs on and this slurp (the facts the terminal shows: the app asks them in a thread, core.about), Copy
details (them as text, for a bug report), Guides and Rule catalogue (of the tab shown), Close. A dialog that only shows
(Close, Esc, a click beside it), one at a time in a page, without a ? (as the terminal's)."""

from . import theme
from .clipboard import copy_button
from .. import about
from ..state import log

COPY_TIP = "the version and the machine, as text (for a bug report)" # (the terminal's)
COPIED = "the details of slurp and the machine it runs on" # (the terminal's)
SUBTITLE = "jobs, files and nodes of Slurm clusters, in a terminal or a browser" # (the terminal's)

OPEN = set() # the pages whose About is open (or asked for): one at a time, as the terminal's


async def open_about(view):
  """About slurp: its dialog (the menu's About slurp, the header's ? slurp)"""
  from nicegui import ui
  from ..resources import logo
  from .guides import LINK
  from .help import catalogue, guides
  client = view.client
  if client.id in OPEN:
    return
  OPEN.add(client.id)
  try: # (the facts, then the dialog until it closes: a second one meanwhile is none)
    try:
      facts = await view.core.about(view.shown)
    except Exception as e: # (slurp ends)
      log.debug(f"About: no facts: {e!r}")
      return
    if not facts or client.is_deleted:
      return
    text = about.about_markdown(facts, about.web_about()[0])
    details = about.about_text(facts)
    with ui.dialog() as dialog, ui.card().style("width: min(110ch, 96vw); max-width: 96vw").props('data-testid="about-dialog"'):
      with ui.row().classes("items-center gap-3 no-wrap"):
        ui.html(logo.svg(size=56, boxed=True), sanitize=False) # (slurp's own drawing)
        with ui.column().classes("gap-0"):
          ui.label("slurp").classes("text-weight-bold")
          ui.label(logo.TAGLINE).classes("text-grey-7")
          ui.label(SUBTITLE).classes("text-grey-7")
      doc = ui.markdown(text).classes("w-full slurp-dialog-body").style("max-height: 65dvh; overflow: auto")
      doc.on("click", lambda: None, js_handler=LINK) # (a web address in a new browser tab: the page stays)
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        copy_button(lambda: copy(details, dialog), COPY_TIP, "Copy details", "no-caps flat")
        shown = view.shown is not None # (Guides and the catalogue are a tab's: none without one)
        ui.button("Guides", icon=theme.icon("docs"), on_click=lambda: (dialog.close(), guides(view))).props("no-caps flat") \
          .set_enabled(shown)
        ui.button("Rule catalogue", icon=theme.icon("rules"), on_click=lambda: (dialog.close(), catalogue(view, ""))).props("no-caps flat") \
          .set_enabled(shown)
        ui.button("Close", on_click=dialog.close).props("no-caps")
    dialog.on_value_change(lambda e: None if e.value else OPEN.discard(client.id)) # (closed: another may open at once)
    dialog.open()
    await dialog
    if not dialog.is_deleted:
      dialog.delete()
  finally:
    OPEN.discard(client.id)

async def copy(details, dialog):
  """Copy details: the facts as text, to this browser's clipboard (where it lets the page: else to copy by hand)"""
  from .clipboard import copy_text
  return await copy_text(details, COPIED, parent=dialog)
