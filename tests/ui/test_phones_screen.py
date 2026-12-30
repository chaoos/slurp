"""Open on a phone in slurp's terminal (ui/screens/phones.py), over the real codes, numbers and phones (tests/web/
fake_phones.py): the QR code drawn, the number typed, Copy link, Remove with its question, why there is no code or no address,
with the command to copy, Another port; the menu's entry; what the app does for the phones' way in."""
import asyncio
import os
import sys
import time
import types

import pytest
from rich.text import Text
from textual.app import App
from textual.widgets import Button, Input, Static

from slurp import phoneview as PV
from slurp.links import qr, tailscale
from slurp.ui.app import Slurp
from slurp.ui.screens import dialogs, phones as screens
from slurp.ui.screens.dialogs import ConfirmScreen
from slurp.ui.screens.phones import PhonesScreen

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web"))
from fake_phones import FakePhoneCommands # noqa: E402


class Core(FakePhoneCommands):
  server = None
  def __init__(self):
    self.calls = []

class Host(App):
  CSS = Slurp.CSS # (without it a dialog's ? takes no columns, and the window has three more for the code than in slurp)
  def __init__(self, core):
    super().__init__()
    self.webui = types.SimpleNamespace(core=core)
    self.said = []
  def on_mount(self):
    self.push_screen(PhonesScreen())
  def notify(self, message, **k):
    self.said.append(message)

def text(screen, selector):
  return "\n".join(str(w.render()) for w in screen.query(selector) if isinstance(w, Static))

def in_app(monkeypatch, core, scenario, size=(110, 60), app=None):
  """app: slurp's own (else a small one)"""
  monkeypatch.setattr(screens, "EVERY", 0.1)
  if app:
    monkeypatch.setattr(PhonesScreen, "core", core)
  async def main(app=app and app() or Host(core)):
    async with app.run_test(size=size) as pilot:
      if isinstance(app, Slurp):
        await pilot.pause(0.3)
        await app.run_action("phones")
      async def until(cond, t=4):
        for _ in range(int(t / 0.05)):
          if cond():
            return True
          await pilot.pause(0.05)
        return bool(cond())
      await until(lambda: app.screen.query("#ph-list *"))
      await scenario(app, pilot, until)
  asyncio.run(main())


def test_a_phone_comes_in(check, monkeypatch):
  core, copied = Core(), []
  monkeypatch.setattr(dialogs, "copy_text", lambda app, text, what: copied.append((text, what)))
  async def scenario(app, pilot, until):
    screen = app.screen
    await until(lambda: getattr(core, "phone_codes", None) and str(screen.query_one("#ph-qr", Static).render()).strip())
    code = core.phone_codes[-1]["code"]
    link = f"https://box.tail1234.ts.net:8500/phone#{code}"
    drawn = [l for l in str(screen.query_one("#ph-qr", Static).render()).splitlines()]
    check("the QR code of the link, in full", drawn == Text.from_ansi(qr.terminal(link)).plain.splitlines(), len(drawn))
    check("the three steps, each a line", text(screen, "#ph-how") == "\n".join(PV.HOW))
    check("asked in slurp's terminal", ("phone_code", None) in core.calls)
    check("no phone yet; the field has the keyboard", PV.NONE_YET in text(screen, "#ph-list Static") and app.focused is screen.query_one("#ph-number"))
    number = core.phone_scans(code)
    ok = await until(lambda: "scanned it" in text(screen, "#ph-state"))
    check("who scanned it", ok, text(screen, "#ph-state"))
    await pilot.press(*number)
    ok = await until(lambda: "iPhone, Safari" in text(screen, "#ph-list Static"))
    check("its number typed: in the list", ok and "is signed in" in text(screen, "#ph-state") and screen.query_one("#ph-number", Input).value == "",
          text(screen, "#ph-list Static"))
    await pilot.press("0", "0", "0", "0")
    ok = await until(lambda: app.said)
    check("a number of nobody: said", ok and "No phone waits any more." in app.said[-1], app.said)
    screen.query_one("#ph-copy", Button).press()
    ok = await until(lambda: copied)
    check("Copy link", ok and copied == [(link, PV.COPIED)], copied)
    screen.query_one("#ph-new", Button).press()
    check("New code", await until(lambda: len(core.phone_codes) == 2))
    await pilot.press("escape")
    check("Esc closes it", await until(lambda: app.screen is not screen))
  in_app(monkeypatch, core, scenario)


def test_no_code(check, monkeypatch):
  """There is an address, but the session holder gives no code: asked for again by itself, said to who presses New code"""
  core, asked = Core(), []
  code = core.phone_code
  async def refused(by=None):
    asked.append(by)
    return {"error": "the session holder did not answer: try again"}
  core.phone_code = refused
  async def scenario(app, pilot, until):
    ok = await until(lambda: len(asked) > 2)
    check("asked for again and again, nothing is said", ok and app.said == [], app.said)
    app.screen.query_one("#ph-new", Button).press()
    ok = await until(lambda: app.said)
    check("New code: why there is none", ok and app.said == ["the session holder did not answer: try again"], app.said)
    core.phone_code = code
    check("it answers: the code", await until(lambda: str(app.screen.query_one("#ph-qr", Static).render()).strip()))
    ok = await until(lambda: app.screen.query_one("#ph-qr").region.y == app.screen.query_one("#ph-body").region.y)
    check("…in view, in a low terminal", ok, app.screen.query_one("#ph-qr").region)
  in_app(monkeypatch, core, scenario, size=(80, 24))


def test_remove(check, monkeypatch):
  core = Core()
  core.phone_in()
  core.phone_in("Android Mobile Chrome", ["phone-1"])
  async def scenario(app, pilot, until):
    screen = app.screen
    await until(lambda: len(screen.query("#ph-list Button")) == 2)
    drawn, asked = list(screen.query("#ph-list Button")), len(core.calls)
    await until(lambda: len(core.calls) > asked + 2)
    check("looked at again, nothing new: not drawn anew under a click", list(screen.query("#ph-list Button")) == drawn)
    drawn[1].focus()
    order = sorted((1, 2), key=lambda pid: -core.phone_store.phone(pid)["seen"])
    for pid, ago in zip(order, (7200, 600)): # (the one that stands first is seen last now: the other one opens slurp)
      core.phone_store.phone(pid)["seen"] = time.time() - ago
    ok = await until(lambda: "10 min ago" in text(screen, "#ph-list Static"))
    check("…only what is said of them, and who was seen last: that, their buttons stay in their places, one with the keyboard", ok and list(screen.query("#ph-list Button")) == drawn
          and app.focused is drawn[1], (text(screen, "#ph-list Static"), app.focused))
    row = next(b for b in screen.query("#ph-list Button").results(Button) if b.name == "1")
    row.press()
    await until(lambda: isinstance(app.screen, ConfirmScreen))
    asks = text(app.screen, "Static")
    check("Remove asks, and names what came in through it", "Remove iPhone, Safari" in asks and "It let in Android phone, Chrome" in asks, asks)
    app.screen.query_one("#confirm-yes", Button).press()
    ok = await until(lambda: "since" in text(screen, "#ph-list Static") and len(screen.query("#ph-list Button")) == 1)
    check("removed", ok and ("phone_remove", 1, None) in core.calls, core.calls[-3:])
    screen.query("#ph-list Button").first(Button).press()
    await until(lambda: isinstance(app.screen, ConfirmScreen))
    core.phone_store.remove(2) # (elsewhere, meanwhile)
    app.screen.query_one("#confirm-yes", Button).press()
    check("signed out already: said", await until(lambda: PV.GONE in app.said), app.said)
  in_app(monkeypatch, core, scenario)


def test_no_address(check, monkeypatch):
  core, copied = Core(), []
  monkeypatch.setattr(dialogs, "copy_text", lambda app, text, what: copied.append((text, what)))
  core.phone_address, core.phone_why = "", tailscale.NOT_OPERATOR
  async def scenario(app, pilot, until):
    screen = app.screen
    shown = lambda name: screen.query_one(name).display
    await until(lambda: "operator" in text(screen, "#ph-state"))
    check("why, and the command; no code, no field", shown("#ph-command") and shown("#ph-missing")
          and not any(map(shown, ("#ph-qr", "#ph-ask", "#ph-how", "#ph-another"))))
    check("…in red", str(screen.query_one("#ph-state", Static).content.style) == "red", screen.query_one("#ph-state", Static).content)
    screen.query_one("#ph-command", Button).press()
    ok = await until(lambda: copied)
    check("…to copy", ok and copied == [(PV.command(tailscale.NOT_OPERATOR), PV.COPIED_COMMAND)], copied)
    core.phone_why, core.phone_other = "port 8500 … is taken …", True
    check("its port is another's: Another port", await until(lambda: shown("#ph-another") and not shown("#ph-command")))
    screen.query_one("#ph-another", Button).press()
    await until(lambda: isinstance(app.screen, ConfirmScreen))
    check("…says what that means", PV.ANOTHER_SAID in text(app.screen, "Static"))
    app.screen.query_one("#confirm-yes", Button).press()
    ok = await until(lambda: shown("#ph-qr") and ":8501" in text(screen, "#ph-without"))
    check("…the new address", ok and ("phone_another",) in core.calls and not shown("#ph-missing"), text(screen, "#ph-without"))
    await until(lambda: getattr(core, "phone_codes", None))
    core.phone_address, core.phone_why = "", "Tailscale is not running"
    check("lost: no code any more", await until(lambda: not shown("#ph-qr")))
    core.phone_address, core.phone_why = "https://box.tail1234.ts.net:8501", ""
    ok = await until(lambda: shown("#ph-qr") and len(core.phone_codes) == 2)
    check("there again: a new code", ok, len(core.phone_codes))
  in_app(monkeypatch, core, scenario)


MACHINES = ["box.tail1234", "laptop.tail1a2b3c", "christophers-macbook-pro.tailwhale-gecko"] # (codes of 41, 45 and 49 columns)

@pytest.mark.parametrize("machine", MACHINES)
def test_a_small_terminal(check, monkeypatch, machine):
  """80x24: the QR code is in view as a whole, whatever the machine's name (a smaller one, with less white around it); what
  follows scrolls, Close stays. A higher terminal: as large as ever"""
  core = Core()
  core.phone_address = f"https://{machine}.ts.net:8500"
  async def scenario(app, pilot, until):
    screen = app.screen
    await until(lambda: getattr(core, "phone_codes", None))
    await pilot.pause(0.2)
    link = f"{core.phone_address}/phone#{core.phone_codes[-1]['code']}"
    drawn = lambda: str(screen.query_one("#ph-qr", Static).render()).splitlines()
    in_lines = lambda n: Text.from_ansi(qr.terminal(link, n)).plain.splitlines()
    close, code, body = (screen.query_one(name).region for name in ("#ph-close", "#ph-qr", "#ph-body"))
    check("Close is on the screen", 0 < close.y < 24 and close.right <= 80, close)
    check("the whole QR code is there", code.y == body.y and code.bottom <= body.bottom and code.right < body.right, (body, code))
    check("…as it is drawn for that many lines", drawn() == in_lines(body.height), drawn())
    await pilot.resize_terminal(80, 40)
    check("the terminal gets higher: with all the white around it", await until(lambda: drawn() == in_lines(99)) and in_lines(99) != in_lines(20), drawn())
    await pilot.resize_terminal(80, 24)
    check("…and lower", await until(lambda: drawn() == in_lines(20)), drawn())
    core.phone_scans(core.phone_codes[-1]["code"])
    ok = await until(lambda: body.contains_region(screen.query_one("#ph-ask").region))
    check("a phone shows its number: the field, which has the keyboard", ok and app.focused is screen.query_one("#ph-number"),
          screen.query_one("#ph-ask").region)
  in_app(monkeypatch, core, scenario, size=(80, 24))


@pytest.mark.parametrize("machine", MACHINES)
def test_a_terminal_that_is_too_small(check, monkeypatch, machine):
  """No phone reads a part of a code, one whose lines wrap or one with no white at its right: how large the terminal must be
  stands in its place, with the way without it below"""
  core = Core()
  core.phone_address = f"https://{machine}.ts.net:8500"
  async def scenario(app, pilot, until):
    screen = app.screen
    await until(lambda: getattr(core, "phone_codes", None))
    await pilot.pause(0.3)
    says, body = screen.query_one("#ph-qr", Static), screen.query_one("#ph-body")
    words = " ".join(str(says.render()).split())
    columns, lines = ([int(w) for w in words.split() if w.isdigit()] + [0, 0])[:2]
    check("44x18: it says what the code needs, in view, with the address and the field", words == PV.TOO_SMALL.format(columns=columns, lines=lines)
          and 50 < columns < 66 and 20 < lines <= 26 and all(body.region.contains_region(screen.query_one(n).region) for n in ("#ph-qr", "#ph-without", "#ph-ask")),
          (words, [screen.query_one(n).region for n in ("#ph-body", "#ph-qr", "#ph-without", "#ph-ask")]))
    def whole(): # (each of its lines in one line of the terminal, all of it in view but some of the white at its right)
      drawn, at, view = str(says.render()).splitlines(), says.region, body.scrollable_content_region
      return "▀" in str(says.render()) and at.height == len(drawn) and view.y <= at.y and at.bottom <= view.bottom and view.x <= at.x \
        and at.right - qr.QUIET < view.right and at.width == len(drawn[0])
    for size, what in (((columns, lines - 1), "one line less than that"), ((columns - 1, lines), "one column less"), ((columns - 1, 60), "…in a high one too")):
      await pilot.resize_terminal(*size)
      await pilot.pause(0.3)
      check(f"{what}: no code", "▀" not in str(says.render()) and "too small" in str(says.render()), (size, says.region))
    for size, what in (((columns, lines), "as large as it says: the whole code"), ((columns, 60), "…and in a high one"), ((110, 60), "…and in a large one")):
      await pilot.resize_terminal(*size)
      check(what, await until(whole), (size, says.region, body.scrollable_content_region))
  in_app(monkeypatch, core, scenario, size=(44, 18), app=Slurp)


def test_the_code_has_its_place_late(check, monkeypatch):
  """What is called after a refresh comes too early on a busy machine: the code is in view all the same (80x24)"""
  core = Core()
  monkeypatch.setattr(PhonesScreen, "call_after_refresh", lambda self, fn, *args: fn(*args))
  async def scenario(app, pilot, until):
    code, body = app.screen.query_one("#ph-qr"), app.screen.query_one("#ph-body")
    check("it is scrolled to", await until(lambda: code.region.height > 10 and code.region.y == body.region.y), (code.region, body.region, body.scroll_y))
  in_app(monkeypatch, core, scenario, size=(80, 24))


def test_what_counts_is_in_view(check, monkeypatch):
  """80x24: the code; what is said once something is, with the field under it, which has the keyboard once a phone shows its
  number; after New code the code again"""
  core = Core()
  monkeypatch.setattr(dialogs, "copy_text", lambda app, text, what: None)
  async def scenario(app, pilot, until):
    screen = app.screen
    seen = lambda *names: all(screen.query_one("#ph-body").region.contains_region(screen.query_one(n).region) for n in names)
    said = lambda what: what in text(screen, "#ph-state") and seen("#ph-state", "#ph-ask")
    await until(lambda: getattr(core, "phone_codes", None) and seen("#ph-qr"))
    for code in core.phone_store.codes.values():
      code["until"] = 0
    check("the code is too old: said, with New code", await until(lambda: said("too old")), text(screen, "#ph-state"))
    screen.query_one("#ph-new", Button).focus().press()
    check("New code: that one", await until(lambda: len(core.phone_codes) == 2 and seen("#ph-qr")), screen.query_one("#ph-qr").region)
    await pilot.resize_terminal(80, 40)
    await until(lambda: seen("#ph-qr", "#ph-ask"))
    await pilot.resize_terminal(80, 24)
    await pilot.pause(0.2)
    check("the terminal got lower: the code", seen("#ph-qr"), screen.query_one("#ph-qr").region)
    screen.query_one("#ph-copy", Button).focus().press()
    number = core.phone_scans(core.phone_codes[-1]["code"])
    check("a phone shows its number: said, with the field", await until(lambda: said("scanned it")), text(screen, "#ph-state"))
    await pilot.resize_terminal(60, 24)
    await pilot.pause(0.2)
    check("…also as the terminal gets narrower, and what is above it longer", said("scanned it"), screen.query_one("#ph-ask").region)
    await pilot.press(*number)
    check("…which has the keyboard, though a button was pressed last", await until(lambda: said("is signed in")), app.focused)
  in_app(monkeypatch, core, scenario, size=(80, 24))


def test_in_the_app(check, monkeypatch):
  """60x24, in the app itself, which gives its dialogs a ?: a line above the code wraps by it, the code is in view all the same"""
  from slurp.ui.screens.help import ViewHelpScreen
  core = Core()
  monkeypatch.setattr(screens.PhonesScreen, "core", core)
  async def main():
    app = Slurp()
    async with app.run_test(size=(60, 24)) as pilot:
      await pilot.pause(0.3)
      await app.run_action("phones")
      await pilot.pause(0.5)
      code, body, corner = (app.screen.query_one(name).region for name in ("#ph-qr", "#ph-body", ".help-corner"))
      check("the whole code", code.height == 20 and code.y == body.y and code.bottom == body.bottom, (code, body))
      check("and the ? beside it", corner.y == body.y and corner.x >= body.right, corner)
      field = app.focused
      await pilot.press("question_mark")
      await pilot.pause(0.3)
      check("the ? key, though the field for the number has the keyboard", field.id == "ph-number" and isinstance(app.screen, ViewHelpScreen), app.screen)
      await pilot.press("escape")
      await pilot.pause(0.2)
      await pilot.click(".help-corner")
      await pilot.pause(0.3)
      asked = isinstance(app.screen, ViewHelpScreen)
      await pilot.press("escape")
      await pilot.pause(0.2)
      check("a click on the ?: the help, and then the field has the keyboard as before", asked and app.focused is field, (asked, app.focused))
  asyncio.run(main())


def test_from_the_menu(check, monkeypatch):
  """The app's own: the menu's entry opens it; without the session holder it says why nothing can come in; its ? opens its help"""
  from slurp.ui.screens.help import ViewHelpScreen
  from slurp.ui.webcore_phones import NO_HOLDER
  async def main():
    app = Slurp()
    async with app.run_test(size=(120, 50)) as pilot:
      await pilot.pause(0.5)
      app.action_menu()
      await pilot.pause(0.3)
      check("the menu has it", "Open on a phone…" in "\n".join(str(w.render()) for w in app.screen.walk_children() if hasattr(w, "render")) or
            any("Open on a phone…" in str(getattr(o, "prompt", "")) for l in app.screen.query("OptionList") for o in l._options), app.screen)
      app.pop_screen()
      await app.run_action("phones")
      for _ in range(60):
        await pilot.pause(0.05)
        if isinstance(app.screen, PhonesScreen) and "session holder" in text(app.screen, "#ph-state"):
          break
      check("its window; no session holder here", isinstance(app.screen, PhonesScreen) and text(app.screen, "#ph-state") == NO_HOLDER, app.screen)
      window = app.screen
      await pilot.pause(0.3) # (laid out with what it says)
      for how in ("mouse", "Enter", "?"):
        if how == "mouse":
          await pilot.click(".help-corner")
        else:
          window.query_one(".help-corner" if how == "Enter" else "#ph-close").focus()
          await pilot.press("enter" if how == "Enter" else "question_mark")
        await pilot.pause(0.3)
        check(f"the ? in its corner explains it ({how})", isinstance(app.screen, ViewHelpScreen) and "# Open on a phone" in app.screen.markdown, app.screen)
        if app.screen is not window:
          await pilot.press("escape")
          await pilot.pause(0.1)
      await app.run_action("phones")
      await pilot.pause(0.1)
      check("one at a time", len([s for s in app.screen_stack if isinstance(s, PhonesScreen)]) == 1)
  asyncio.run(main())


def test_the_app_and_the_way_in(check, monkeypatch):
  """The app keeps the web view while the phones have their way in, hands them what happens to it, and ends it before the web
  view, however slurp ends: whoever takes the web view's port then would get what a phone sends there, its key"""
  from slurp.links import share
  done, asked = [], []
  async def main():
    app = Slurp()
    async with app.run_test(size=(120, 50)) as pilot:
      await pilot.pause(0.5)
      core, on = app.webui.core, [True]
      async def phones_end():
        done.append("the phones' address")
      for name, stand_in in (("phones_end", phones_end), ("phones_on", lambda: on[0]), ("phones_check", lambda: asked.append("check")),
                             ("phones_event", lambda kind, link: asked.append((kind, link.id)))):
        monkeypatch.setattr(core, name, stand_in)
      monkeypatch.setattr(type(app.webui), "active", True)
      monkeypatch.setattr(app.webui, "stop", lambda *a: done.append("the web view"))
      app.web_port = 45678
      await pilot.pause(2.5)
      check("no web link, but the phones: the web view stays; the way in is looked at again and again", app.web_port == 45678 and done == []
            and "check" in asked, (done, asked))
      link = share.Link("web", "", "", lambda: [], phones=True, id="PH")
      link.relay_state, link.relay_error, said = "broken", "no answer", len(app._notifications)
      app.link_event("relay", link, None, "")
      check("what happens to it is said in its dialog, nowhere else", asked[-1] == ("relay", "PH") and len(app._notifications) == said, asked[-1])
      on[0] = False
      app.stop_web_if_unused()
      for _ in range(60):
        if done:
          break
        await pilot.pause(0.05)
      check("neither: it stops", app.web_port is None and done == ["the web view"], done)
      done.clear()
      await app.end_links_and_drives()
      check("Quit: the phones' address first", done == ["the phones' address", "the web view"], done)
      done.clear()
    check("slurp ends without Quit (its terminal was closed): so too", done[:2] == ["the phones' address", "the web view"], done)
  asyncio.run(main())
