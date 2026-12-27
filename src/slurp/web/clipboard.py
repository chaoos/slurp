"""Text to this browser's clipboard: a page may put it there only in a secure context (https, localhost); elsewhere a
dialog shows it to copy by hand; a secret (a link's password, a URL with its token: copy_secret) is shown nowhere.

What a button copies is slurp's answer to its click (on_copy), and an iPhone's browser lets a page write only during the
tap (Safari up to iOS 26; later ones, as the other browsers, some seconds after it too). So the page begins the copy
during the click with a promise of the text, and the answer fills it (JS)"""
import contextvars
import json
import logging
from .toast import toast

log = logging.getLogger("slurp")

COPY = "if (window.isSecureContext && navigator.clipboard) return navigator.clipboard.writeText(%s).then(() => true, () => false); return false;"

# begin: during a click -> its number (null: no clipboard here, or none that takes a promise); put: the text of that click,
# used once; what was not begun, or failed, or is over is written as a page may at any time; drop: nothing to copy after
# all. A copy without its text after WAIT seconds is over: it does not land on the clipboard long after the click. A
# second click on the same button meanwhile is the same copy (Safari ends the first when a second begins)
WAIT = 5
JS = """<script>
window.slurpCopy = {
  begun: new Map(), last: 0,
  begin(on) {
    if (!(window.isSecureContext && navigator.clipboard && navigator.clipboard.write && window.ClipboardItem)) return null;
    for (const [id, copy] of this.begun) if (copy.on === on) return id;
    const copy = {on}, text = new Promise((fill, refuse) => { copy.fill = fill; copy.refuse = refuse; });
    text.catch(() => {});
    try {
      copy.done = navigator.clipboard.write([new ClipboardItem({"text/plain": text})]).then(() => true, () => false);
    } catch (e) { return null; }
    const id = ++this.last;
    copy.over = setTimeout(() => this.drop(id), WAIT);
    this.begun.set(id, copy);
    return id;
  },
  take(id) {
    const copy = this.begun.get(id);
    if (copy) { this.begun.delete(id); clearTimeout(copy.over); }
    return copy;
  },
  drop(id) { this.take(id)?.refuse(new Error("nothing to copy")); },
  async put(id, text) {
    const copy = this.take(id);
    if (copy) {
      copy.fill(new Blob([text], {type: "text/plain"}));
      if (await copy.done) return true;
    }
    return window.isSecureContext && navigator.clipboard ? navigator.clipboard.writeText(text).then(() => true, () => false) : false;
  },
};
</script>""".replace("WAIT", str(WAIT * 1000))
BEGIN = "(e) => emit(window.slurpCopy.begin(e.currentTarget))"
PUT = "return window.slurpCopy.put(%d, %s);"
DROP = "window.slurpCopy.drop(%d);"

begun = contextvars.ContextVar("slurp_copy_begun", default=()) # (the number of the click that runs, in a list: the first copy takes it)

def script(text):
  """What puts text on the clipboard of the page: into the copy that the click began there, else as COPY does"""
  mine = begun.get()
  return PUT % (mine.pop(), json.dumps(text)) if mine else COPY % json.dumps(text)

def on_copy(element, work):
  """A click on element (a button: busy meanwhile) copies: work() (async) with copy_text or copy_secret in it. The page
  begins the copy during the click; when work copies nothing after all, that is over at once"""
  from nicegui import ui
  from .busy import busy_click
  def clicked(event):
    mine = [event.args] if isinstance(event.args, int) else []
    async def run():
      begun.set(mine)
      try:
        return await work()
      finally:
        if mine and not element.is_deleted:
          element.client.run_javascript(DROP % mine.pop())
    return busy_click(run)(event) if isinstance(element, ui.button) else run()
  return element.on("click", clicked, js_handler=BEGIN)


async def copy_text(text, label, caption=None, parent=None, position="bottom"):
  """text to the clipboard, said so ("copied {label}"; position: where on the page); the browser does not let the
  page: the dialog, in parent (a box no reload clears; else where the click was) -> whether it was copied"""
  from contextlib import nullcontext
  from nicegui import ui
  try:
    took = await ui.run_javascript(script(text), timeout=5)
  except TimeoutError:
    took = None
  if took:
    toast(f"copied {label} (the browser's clipboard)", caption=caption, timeout=4000, position=position)
    return True
  if parent is not None and parent.is_deleted: # (its view closed meanwhile)
    return False
  with parent if parent is not None else nullcontext(), ui.dialog() as dialog, \
       ui.card().style("width: min(100ch, 95vw); max-width: 95vw"):
    ui.label(f"Copy {label}").classes("text-weight-bold")
    ui.label("This browser does not let the page put it on the clipboard here (it does over https and on localhost): "
             "select it and copy it.").classes("text-grey-7")
    ui.textarea(value=text).props("readonly outlined autogrow").classes("w-full slurp-dialog-body").style("max-height: 50dvh; overflow-y: auto")
    with ui.row().classes("w-full justify-end slurp-dialog-buttons"):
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
  from .links import SAID
  try:
    took = await run_secret(script(text))
    why = NOT_HERE if took is False else NO_ANSWER
  except NotConnected:
    took, why = False, NOT_CONNECTED
  if took:
    toast(f"copied {label} (the browser's clipboard)", caption=caption, timeout=4000, position=SAID)
    return True
  if parent is None or not parent.is_deleted:
    toast(f"{label}: not copied. {why}", type="warning", multi_line=True, timeout=12000, position=SAID)
  return False


# ---- the copy buttons: an icon (with its tooltip) where what it copies is shown, a few words where it is not; each
# says it copied with a check mark for a few seconds (copied by hand from a dialog: not)
COPIED_SECONDS = 2.5
COPIED_ICON = "sym_o_check"
ICON_ONLY = "flat round dense size=sm" # (an icon beside the text it copies)


def show_copied(button, seconds=COPIED_SECONDS):
  """A copy button says that it copied: a green check mark for its icon, its own again after a few seconds"""
  import asyncio
  if button is None or button.is_deleted:
    return
  if not hasattr(button, "slurp_icon"):
    button.slurp_icon = button.icon
  button.icon = COPIED_ICON
  button.classes(add="slurp-copied")
  def back():
    if not button.is_deleted:
      button.icon = button.slurp_icon
      button.classes(remove="slurp-copied")
  if getattr(button, "slurp_back", None) is not None:
    button.slurp_back.cancel()
  button.slurp_back = asyncio.get_running_loop().call_later(seconds, back)


def copy_button(work, tip, label="", props=None, testid=None):
  """A copy button: work() (async) -> whether it was copied; label "": an icon alone (beside what it copies), its
  tooltip tip; else the words with the icon"""
  from nicegui import ui
  from . import theme
  async def clicked():
    if await work():
      show_copied(button)
  button = on_copy(ui.button(label, icon=theme.icon("copy")), clicked)
  button.props(props if props is not None else ICON_ONLY if not label else "no-caps dense outline")
  if testid:
    button.props(f'data-testid="{testid}"')
  if tip:
    button.tooltip(tip)
  if not label: # (an icon alone has no name for a screen reader, nor for a test: its tooltip's words)
    button._props["aria-label"] = tip or "copy"
  return button


def copy_box(text, work, tip, testid=None):
  """A command (or another text to copy) in a code box with its copy button at its right"""
  from nicegui import ui
  with ui.row().classes("w-full items-start no-wrap gap-1 bg-grey-2 rounded-borders q-pl-sm") as row:
    ui.label(text).classes("grow q-py-xs").style("font-family: monospace; white-space: pre-wrap; word-break: break-all") \
      .props(f'data-testid="{testid}"' if testid else "")
    copy_button(work, tip).style("flex-shrink: 0")
  return row
