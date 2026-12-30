"""Open on a phone in slurp's terminal (the web UI's: web/phones.py; the words: phoneview.py)"""

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static

from ... import phoneview as PV

EVERY = 1.5 # seconds between looks at who waits and who is signed in, while the window is open
BESIDE, BELOW = 13, 3 # columns and lines of the window that the code does not get: the border, the space beside it, a scroll bar and the ?; the border and the buttons


class Code(Static):
  """The QR code. In view once it has its place: what is called after a refresh may come before that, on a busy machine"""
  def on_resize(self):
    self.screen.look()


class PhonesScreen(ModalScreen):
  """The QR code of slurp's address in the tailnet, the number the phone shows, the phones signed in"""
  DEFAULT_CSS = """
  PhonesScreen { align: center middle; }
  #ph-dialog { width: 88; max-width: 96%; height: auto; max-height: 96%; border: thick $accent; background: $surface; padding: 0 2; }
  #ph-body { height: auto; }
  #ph-title, #ph-signed-in { text-style: bold; }
  #ph-qr { width: auto; height: auto; margin: 0 2; }
  .ph-row, #ph-ask, #ph-missing, #ph-buttons, #ph-list { height: auto; }
  .ph-row Static { width: 1fr; }
  #ph-ask Button { margin-left: 1; }
  #ph-number { width: 26; }
  #ph-state { height: auto; min-height: 1; }
  #ph-signed-in { margin-top: 1; }
  #ph-buttons { align-horizontal: right; }
  """
  BINDINGS = [Binding("escape", "close", "Close")]

  def __init__(self):
    super().__init__()
    self.data = None  # what the app said last (phoneview's docstring)
    self.code = None  # the code shown: {code, ref, for}
    self.address = "" # ... of this address
    self.rows = None  # the list as it is drawn
    self.said = ""    # what is said over the field
    self.columns = self.lines = 0 # what is in view at most
    self.busy = False

  def compose(self) -> ComposeResult:
    with Vertical(id="ph-dialog"):
      with VerticalScroll(id="ph-body"):
        yield Static(PV.TITLE, id="ph-title", markup=False)
        yield Static("\n".join(PV.HOW), id="ph-how", markup=False)
        yield Code("", id="ph-qr", markup=False)
        yield Static("", id="ph-without", markup=False)
        yield Static("", id="ph-state", markup=False)
        with Horizontal(id="ph-ask"):
          yield Input(placeholder=PV.NUMBER, type="integer", max_length=4, id="ph-number", compact=True)
          yield Button(PV.NEW_CODE, id="ph-new", compact=True)
          yield Button(PV.COPY_LINK, id="ph-copy", compact=True)
        with Horizontal(id="ph-missing"):
          yield Button("Copy the command", id="ph-command", compact=True, tooltip=PV.COPY_COMMAND)
          yield Button(PV.ANOTHER, id="ph-another", compact=True)
        yield Static(PV.SIGNED_IN, id="ph-signed-in", markup=False)
        yield Vertical(id="ph-list")
        yield Static(PV.STAY, markup=False)
      with Horizontal(id="ph-buttons"):
        yield Button("Close", id="ph-close", compact=True)

  def on_mount(self):
    from .help import add_help_button
    add_help_button(self) # (now: the app's comes after the first drawing, and what is above the code may wrap by it)
    for name in ("#ph-how", "#ph-qr", "#ph-without", "#ph-ask", "#ph-missing"):
      self.query_one(name).display = False
    self.on_resize()
    self.set_interval(EVERY, self.refresh_phones)
    self.call_later(self.refresh_phones)

  def on_resize(self):
    size = self.size or self.app.size # (no size yet: just opened)
    columns, lines = min(size.width * 96 // 100, 88) - BESIDE, max(size.height * 96 // 100 - BELOW, 5)
    if (columns, lines) != (self.columns, self.lines):
      self.columns, self.lines = columns, lines
      self.query_one("#ph-body").styles.max_height = lines
      if self.code:
        self.draw_code()
        self.look()

  @property
  def core(self):
    return self.app.webui.core

  # ---- what it shows
  async def refresh_phones(self):
    if self.busy:
      return
    self.busy = True
    try:
      data = await self.core.phones(self.code["ref"] if self.code else None)
      if self.is_attached:
        self.data = data
        await self.draw()
    finally:
      self.busy = False
    if self.is_attached and self.address and self.code is None:
      await self.new_code()

  async def draw(self):
    data, here = self.data, bool(self.data["address"])
    new = data["address"] != self.address
    if new:
      self.address, self.code = data["address"], None
      self.query_one("#ph-qr", Static).update("")
      self.query_one("#ph-without", Static).update(PV.WITHOUT.format(address=self.address))
    text, bad = PV.state_text(data)
    self.query_one("#ph-state", Static).update(Text(text, style="red" if bad else ""))
    for name in ("#ph-how", "#ph-qr", "#ph-without", "#ph-ask"):
      self.query_one(name).display = here
    command = self.query_one("#ph-command")
    another = self.query_one("#ph-another")
    command.display, another.display = not here and bool(PV.command(data["why"])), not here and data["another"]
    self.query_one("#ph-missing").display = command.display or another.display
    news, self.said = text != self.said and here, text
    if news and text:
      self.look()
    if new and here or news and (data["waiting"] or (data.get("code") or {}).get("scanned")): # (typed there, whatever button was pressed last)
      self.query_one("#ph-number").focus(scroll_visible=False)
    rows = PV.rows(data, drawn=self.rows)
    if rows != self.rows:
      people, says = self.query_one("#ph-list"), [Text.assemble((name, "bold"), f"  {what}") for _pid, name, what in rows]
      same, self.rows = rows and [row[0] for row in rows] == [row[0] for row in self.rows or []], rows
      if same: # (only what is said of them: their buttons stay, one of which may have the keyboard, or is just being clicked on)
        for said, text in zip(people.query(Static), says):
          said.update(text)
      else:
        await people.remove_children()
        await people.mount(*([Horizontal(Static(text), Button(PV.REMOVE, name=str(row[0]), compact=True), classes="ph-row")
                              for row, text in zip(rows, says)] or [Static(PV.NONE_YET, markup=False)]))

  def look(self, code=False):
    """What counts, in a low terminal: the code; once something is said, that and the field under it (code: the code all the same)"""
    top = code or not self.said
    body, *parts = (self.query_one(name) for name in (("#ph-body", "#ph-qr") if top else ("#ph-body", "#ph-state", "#ph-ask")))
    self.call_after_refresh(lambda: body.scroll_to_region(parts[0].virtual_region.union(parts[-1].virtual_region), top=top, animate=False))

  # ---- what one does in it
  def link(self):
    return f"{self.address}/phone#{self.code['code']}"

  def draw_code(self):
    """As large as the terminal lets it be in view as a whole (of a part of it, or of one whose lines wrap, a phone reads nothing)"""
    from ...links import qr
    says, code = self.query_one("#ph-qr", Static), Text.from_ansi(qr.terminal(self.link(), self.lines, self.columns))
    rows = code.plain.splitlines()
    high, wide = len(rows), len(rows[0]) - qr.QUIET + 1 # (of the white at its right one column is enough; without any no reader finds the code)
    fits = high <= self.lines and wide <= self.columns
    says.styles.max_width = None if fits else "100%" # (words wrap)
    says.update(code if fits else PV.TOO_SMALL.format(columns=-(-(wide + BESIDE) * 100 // 96), lines=-(-(high + BELOW) * 100 // 96))) # (as on_resize counts them)

  async def new_code(self, asked=False):
    """asked: by its button (else why there is none is not said each time: it is asked for again)"""
    answer = await self.core.phone_code()
    if not self.is_attached:
      return
    if answer.get("error"):
      if asked:
        self.notify(answer["error"], severity="error")
      return
    self.code = answer
    self.draw_code()
    await self.refresh_phones()
    if self.is_attached:
      self.look(code=asked)

  @on(Input.Changed, "#ph-number")
  async def typed(self, event):
    event.stop()
    if len(event.value) < 4: # (all four: they are sent)
      return
    event.input.value = ""
    answer = await self.core.phone_number(event.value)
    if answer.get("error"):
      self.notify(answer["error"], severity="warning")
    if self.is_attached:
      await self.refresh_phones()

  @on(Button.Pressed)
  async def pressed(self, event):
    event.stop()
    from .dialogs import ConfirmScreen, copy_text
    what = event.button.id
    if what == "ph-close":
      self.dismiss()
    elif what == "ph-new":
      await self.new_code(asked=True)
    elif what == "ph-copy" and self.code:
      copy_text(self.app, self.link(), PV.COPIED)
    elif what == "ph-command":
      copy_text(self.app, PV.command(self.data["why"]), PV.COPIED_COMMAND)
    elif what == "ph-another":
      self.app.push_screen(ConfirmScreen(PV.ANOTHER, PV.ANOTHER_SAID, PV.ANOTHER, variant="primary"), self.another_port)
    elif event.button.name:
      pid = int(event.button.name)
      phone = next((p for p in self.data["phones"] if p["id"] == pid), None)
      if phone is not None:
        title, message, label = PV.remove_question(phone, self.data)
        self.app.push_screen(ConfirmScreen(title, Text.assemble(*message), label), lambda yes: self.remove_phone(pid) if yes else None)

  async def remove_phone(self, pid):
    self.told((await self.core.phone_remove(pid)).get("error"), "error")

  async def another_port(self, yes):
    if yes:
      self.told(await self.core.phone_another(), "warning")

  def told(self, why, severity):
    if why:
      self.app.notify(why, severity=severity)
    if self.is_attached:
      self.call_later(self.refresh_phones)

  def action_close(self):
    self.dismiss()
