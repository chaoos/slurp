"""Text to this browser's clipboard: a page may put it there only in a secure context (https, localhost); elsewhere a
dialog shows it to copy by hand"""
import json

COPY = "if (window.isSecureContext && navigator.clipboard) return navigator.clipboard.writeText(%s).then(() => true, () => false); return false;"


async def copy_text(text, label, caption=None):
  """text to the clipboard, said so ("copied {label}"); the browser does not let the page: the dialog -> whether it
  was copied"""
  from nicegui import ui
  try:
    took = await ui.run_javascript(COPY % json.dumps(text), timeout=5)
  except TimeoutError:
    took = None
  if took:
    ui.notify(f"copied {label} (the browser's clipboard)", caption=caption, timeout=4000)
    return True
  with ui.dialog() as dialog, ui.card().style("width: min(100ch, 95vw); max-width: 95vw"):
    ui.label(f"Copy {label}").classes("text-weight-bold")
    ui.label("This browser does not let the page put it on the clipboard here (it does over https and on localhost): "
             "select it and copy it.").classes("text-grey-7")
    ui.textarea(value=text).props("readonly outlined autogrow").classes("w-full").style("max-height: 50vh; overflow-y: auto")
    with ui.row().classes("w-full justify-end"):
      ui.button("Close", on_click=dialog.close).props("flat no-caps")
  await dialog # (open until it is closed)
  if not dialog.is_deleted:
    dialog.delete()
  return False
