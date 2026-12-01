"""The links and their sessions in a browser (the links part of the TUI's connection window; slurp/linkview.py says
what it shows): a dialog with the drive of the tab shown (web/drive.py: its section) and the table of the tab's links
and the web links with their sessions and health; a link's row opens its window (web/linkwindow.py), a session's
asks to disconnect it.

A STUB of the foundation: part D of M4 fills it (open_links' signature stays)."""


async def open_links(view):
  """The list of links and sessions of the tab the view shows (Transfers: the web links), with that tab's drive, in a
  dialog, until it is closed"""
  from nicegui import ui
  from .. import linkview as LV
  from .job_actions import asking
  uid = None if view.in_transfers else view.shown
  name = view.rows.get(uid, {}).get("name")
  links = LV.shown_links(view.core.links()["links"], name) if name is not None else [l for l in view.core.links()["links"] if l.kind == "web"]
  with asking() as dialog, ui.card().classes("q-pa-md"):
    ui.label(LV.LINKS_TITLE.replace(" (click one)", "") if links else LV.NO_LINKS).classes("text-weight-bold")
    ui.label(f"{len(links)} link{'s' if len(links) != 1 else ''}: the list is not there yet, see it in slurp's terminal (the tab's status).") \
      .classes("text-grey-7")
    with ui.row().classes("w-full justify-end"):
      ui.button("Close", on_click=lambda: dialog.submit(None)).props("flat no-caps")
  await dialog
  if not dialog.is_deleted:
    dialog.delete()
