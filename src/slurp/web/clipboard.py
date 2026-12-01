"""Text to this browser's clipboard: a page may put it there only in a secure context (https, localhost); elsewhere a
dialog shows it to copy by hand; a secret (a link's password, a URL with its token: copy_secret) is shown nowhere"""
import json
import logging

log = logging.getLogger("slurp")

COPY = "if (window.isSecureContext && navigator.clipboard) return navigator.clipboard.writeText(%s).then(() => true, () => false); return false;"


async def copy_text(text, label, caption=None, parent=None, position="bottom"):
  """text to the clipboard, said so ("copied {label}"; position: where on the page); the browser does not let the
  page: the dialog, in parent (a box no reload clears; else where the click was) -> whether it was copied"""
  from contextlib import nullcontext
  from nicegui import ui
  try:
    took = await ui.run_javascript(COPY % json.dumps(text), timeout=5)
  except TimeoutError:
    took = None
  if took:
    ui.notify(f"copied {label} (the browser's clipboard)", caption=caption, timeout=4000, position=position)
    return True
  if parent is not None and parent.is_deleted: # (its view closed meanwhile)
    return False
  with parent if parent is not None else nullcontext(), ui.dialog() as dialog, \
       ui.card().style("width: min(100ch, 95vw); max-width: 95vw"):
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


NOT_HERE = ("This browser does not let the page put it on the clipboard here (it does over https and on localhost), and "
            "the page does not show it: open slurp at such an address, or copy it in slurp's terminal.")

NOT_CONNECTED = "This page is not connected to slurp at the moment: nothing was sent to it. Again once it is."
NO_ANSWER = "This browser did not answer in time. Again, if it is not there."

class NotConnected(Exception):
  """The page's socket is down: a script with a secret is not sent (it would wait in NiceGUI's outbox and run when
  the socket is back: a password on the clipboard long after the page said that it was not copied)"""

def withdraw(client, code):
  """A script with a secret got no answer in time: what NiceGUI still holds of it (not sent yet, or sent and kept
  to send again when the page's socket comes back) runs nothing any more"""
  try:
    box = client.outbox
    for message in list(box.messages) + [entry[2] for entry in box.message_history]:
      if message[1] == "run_javascript" and message[2].get("code") == code:
        message[2]["code"] = "return false;"
  except Exception: # (NiceGUI's own: another version keeps them elsewhere)
    log.exception("the web UI: a script that got no answer could not be withdrawn")

async def run_secret(code, timeout=5):
  """A script that carries a secret (a Copy, the helper's link), in the page of the moment -> its answer; None: none
  in time (the script is withdrawn: it does not run later). NotConnected: the page has no socket now, nothing sent"""
  from nicegui import ui
  client = ui.context.client
  if not client.has_socket_connection:
    raise NotConnected()
  try:
    return await ui.run_javascript(code, timeout=timeout)
  except TimeoutError:
    withdraw(client, code)
    return None

async def copy_secret(text, label, caption=None, parent=None):
  """A secret (a link's password, a URL with its token) to the clipboard, said so ("copied {label}"): never shown, also
  not where the browser does not let the page (said instead: no dialog with the text) -> whether it was copied. It is
  said at the bottom left of the page (web/links.py: SAID): a secret is copied in a link's window, whose buttons are
  at the bottom right. Not sent to a page whose socket is down, and withdrawn when no answer comes (run_secret): what
  the page said was not copied does not land on the clipboard later"""
  from nicegui import ui
  from .links import SAID
  try:
    took = await run_secret(COPY % json.dumps(text))
    why = NOT_HERE if took is False else NO_ANSWER
  except NotConnected:
    took, why = False, NOT_CONNECTED
  if took:
    ui.notify(f"copied {label} (the browser's clipboard)", caption=caption, timeout=4000, position=SAID)
    return True
  if parent is None or not parent.is_deleted:
    ui.notify(f"{label}: not copied. {why}", type="warning", multi_line=True, timeout=12000, position=SAID)
  return False
