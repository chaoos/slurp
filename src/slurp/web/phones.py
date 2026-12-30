"""Open on a phone in a browser (the terminal's: ui/screens/phones.py; the words: phoneview.py): the QR code of slurp's
address in the tailnet, the field for the number the phone shows, the phones signed in with their Remove. The code is drawn
as a picture made here. Its link lets a phone ask for a number for two minutes: it is no text in the page, Copy link puts it
on the clipboard. On a phone (web/narrow.py: PHONES) the phones signed in come first: it cannot scan its own screen."""

from .. import phoneview as PV
from ..links.phones import PHONE

EVERY = 1.5 # seconds between looks at who waits and who is signed in, while the dialog is open
FOCUS = "if (!matchMedia('(pointer: coarse)').matches) getHtmlElement(%d)?.focus()" # (a finger's keyboard would cover the list)


async def open_phones(view):
  """The menu's Open on a phone…, one at a time on a page"""
  from .job_actions import only_one
  with only_one(view, "phones") as free:
    if free:
      await PhonesDialog(view).show()


class PhonesDialog:
  def __init__(self, view):
    from .links import page_link
    self.view, self.client, self.core = view, view.client, view.core
    self.by = page_link(view)
    self.data = None   # what the app said last (phoneview's docstring)
    self.code = None   # the code shown: {code, ref, for}
    self.address = ""  # ... of this address
    self.rows = None   # the list as it is drawn…
    self.says = []     # …(name, what is said of it) of each
    self.missing = ""  # the command that is shown, for what is missing
    self.busy = False

  def gone(self):
    return self.client.is_deleted or self.dialog.is_deleted

  async def show(self):
    from nicegui import ui
    from .clipboard import copy_button
    from .help import help_corner
    with ui.dialog() as self.dialog, ui.card().style("width: min(36rem, 96vw); max-width: 96vw").props('data-testid="phones-dialog"'):
      help_corner("PhonesScreen")
      ui.label(PV.TITLE).classes("text-weight-bold")
      # (it scrolls, not the dialog: Close stays in view, however many phones there are. On a phone: narrow.py)
      with ui.element("div").classes("w-full slurp-dialog-body").style("max-height: calc(100dvh - 180px); overflow: hidden auto"), \
           ui.column().classes("w-full gap-3 slurp-phones"):
        with ui.column().classes("w-full gap-2") as self.way:
          with ui.column().classes("gap-0"):
            for step in PV.HOW:
              ui.label(step)
          self.picture = ui.element("div").classes("self-center").style("width: 13rem; height: 13rem") \
            .props('data-testid="phone-qr" role="img" aria-label="QR code"')
          self.without = ui.label("").classes("text-grey-7")
        self.state = ui.label("").props('data-testid="phone-state" role="status"')
        with ui.row().classes("w-full items-center gap-2") as self.ask:
          self.number = ui.input(PV.NUMBER).classes("w-52").props('inputmode=numeric autocomplete=off maxlength=4 data-testid="phone-number"')
          self.number.on_value_change(self.typed)
          ui.button(PV.NEW_CODE, on_click=lambda: self.new_code(asked=True)).props("no-caps flat")
          copy_button(self.copy_link, PV.COPY_LINK_TIP, PV.COPY_LINK, "no-caps flat")
        self.command = ui.element("div").classes("w-full").props('data-testid="phone-command"')
        self.another = ui.button(PV.ANOTHER, on_click=self.another_port).props('no-caps flat data-testid="phone-another"')
        with ui.column().classes("w-full gap-1 slurp-phones-list"):
          ui.label(PV.SIGNED_IN).classes("text-weight-bold")
          self.people = ui.column().classes("w-full gap-1").props('data-testid="phones-list"')
          ui.label(PV.STAY).classes("text-grey-7")
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("Close", on_click=self.dialog.close).props("no-caps")
      timer = ui.timer(EVERY, self.look, immediate=False)
    for part in (self.way, self.ask, self.another):
      part.visible = False
    self.dialog.open()
    await self.refresh()
    if not self.gone():
      await self.dialog
      timer.cancel()
    if not self.dialog.is_deleted:
      self.dialog.delete()

  # ---- what it shows
  async def look(self):
    if self.client.has_socket_connection: # (the page is away: nobody looks at it, and the way in need not stay for it)
      await self.refresh()

  async def refresh(self):
    if self.busy or self.gone():
      return
    self.busy = True
    try:
      data = await self.core.phones(self.code["ref"] if self.code else None)
      if self.gone():
        return
      self.data = data
      self.draw()
    finally:
      self.busy = False
    if self.address and self.code is None:
      await self.new_code()

  def draw(self):
    from nicegui import ui
    data, here = self.data, bool(self.data["address"])
    new = data["address"] != self.address
    if new:
      self.address, self.code = data["address"], None
      self.picture.clear()
      self.without.text = PV.WITHOUT.format(address=self.address)
    text, bad = PV.state_text(data)
    news, self.state.text = text != self.state.text, text
    self.state.visible = bool(text)
    self.state.classes(add="text-red-8" if bad else "", remove="" if bad else "text-red-8")
    self.way.visible = self.ask.visible = here
    if here and (new or news and (data["waiting"] or (data.get("code") or {}).get("scanned"))): # (typed there, whatever button was pressed last)
      self.client.run_javascript(FOCUS % self.number.id)
    self.show_command("" if here else PV.command(data["why"]))
    self.another.visible = not here and data["another"]
    rows = PV.rows(data, self.by, self.rows)
    if rows == self.rows: # (a list drawn anew under a finger: the tap would hit what comes there)
      return
    same, self.rows = rows and [row[0] for row in rows] == [row[0] for row in self.rows or []], rows
    if same: # (only what is said of them: their buttons stay, with a tap that comes just then, or the keyboard)
      for says, (_pid, *texts) in zip(self.says, rows):
        for label, text in zip(says, texts):
          label.text = text
      return
    self.people.clear()
    self.says = []
    with self.people:
      if not rows:
        ui.label(PV.NONE_YET)
      for pid, name, what in rows:
        with ui.row().classes("w-full items-center gap-2 no-wrap"):
          with ui.column().classes("gap-0 col-grow"):
            self.says.append((ui.label(name), ui.label(what).classes("text-grey-7")))
          ui.button(PV.REMOVE, on_click=lambda _e, pid=pid: self.remove(pid)).props("no-caps flat color=negative")

  def show_command(self, command):
    """What one types once on the machine slurp runs on, for the phones' address, to copy it"""
    if command == self.missing:
      return
    from .clipboard import copy_box
    self.missing = command
    self.command.clear()
    if command:
      with self.command:
        copy_box(command, self.copy_command, PV.COPY_COMMAND)

  # ---- what one does in it
  async def new_code(self, asked=False):
    """asked: by its button (else why there is none is not said each time: it is asked for again)"""
    from nicegui import ui
    from ..links import qr
    from .links import tell
    answer = await self.core.phone_code(self.by)
    if self.gone():
      return
    if answer.get("error"):
      if asked:
        tell(answer["error"], "error")
      return
    self.code = answer
    self.picture.clear()
    with self.picture:
      ui.html(qr.svg(self.link()), sanitize=False).classes("w-full h-full") # (slurp's own drawing)
    self.number.value = ""
    await self.refresh()

  def link(self):
    return f"{self.address}/phone#{self.code['code']}"

  async def copy_link(self):
    from .clipboard import copy_secret
    return self.code is not None and await copy_secret(self.link(), PV.COPIED, parent=self.dialog)

  async def copy_command(self):
    from .clipboard import copy_text
    from .links import SAID
    return await copy_text(self.missing, PV.COPIED_COMMAND, parent=self.dialog, position=SAID)

  async def typed(self, e):
    from .links import tell
    digits = "".join(c for c in e.value or "" if c.isdecimal()) # (all four: they are sent)
    if len(digits) < 4:
      return
    self.number.value = ""
    answer = await self.core.phone_number(digits, self.by)
    if self.gone():
      return
    if answer.get("error"):
      tell(answer["error"], "warning")
    await self.refresh()

  async def asked(self, title, message, label, color):
    """A question, a child of this dialog (one of a row would go with it when the list is drawn anew)"""
    from nicegui import ui
    from .help import help_corner
    from .job_actions import answer_of, asking, show_parts
    with self.dialog, asking() as sure, ui.card().classes("w-full max-w-xl").props('data-testid="phone-question"'):
      help_corner("ConfirmScreen")
      ui.label(title).classes("text-weight-bold")
      show_parts(ui.element("div"), message)
      with ui.row().classes("w-full justify-end gap-2 slurp-dialog-buttons"):
        ui.button("No", on_click=lambda: sure.submit(False)).props("flat no-caps")
        ui.space() # (No at the left, the action at the right)
        ui.button(label, color=color, on_click=lambda: sure.submit(True)).props("no-caps")
    return bool(await answer_of(sure))

  async def remove(self, pid):
    from .links import tell
    phone = next((p for p in self.data["phones"] if p["id"] == pid), None)
    if phone is None or not await self.asked(*PV.remove_question(phone, self.data, self.by == f"{PHONE}{pid}"), "negative") or self.gone():
      return
    answer = await self.core.phone_remove(pid, self.by)
    if self.gone(): # (this phone removed itself: its page said "Session ended.")
      return
    if answer.get("error"):
      tell(answer["error"], "error")
    await self.refresh()

  async def another_port(self):
    from .links import tell
    if await self.asked(PV.ANOTHER, [(PV.ANOTHER_SAID, "")], PV.ANOTHER, "primary") and not self.gone():
      why = await self.core.phone_another()
      if not self.gone():
        if why:
          tell(why, "warning")
        await self.refresh()
