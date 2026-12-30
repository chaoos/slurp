"""Open on a phone in a browser (web/phones.py), in NiceGUI's simulated browser over the real codes, numbers and phones
(fake_phones.py): a code and the number that the phone shows, typed; Copy link, and the code nowhere in the page; the phones
signed in, Remove with its question (which stays while the list changes), also of the phone the page is on; why there is no
address or no code, the command to copy, Another port; a page that is away asks nothing."""
import asyncio
import time

import pytest

from endpointkit import by_testid, click, dialogs, seen, text_of, top, type_in
from endpointkit import button as button_in
from test_link_window import Browser
from weblinkkit import came_through, notes, opened, until, with_tabs

pytest.importorskip("nicegui")

from nicegui import background_tasks  # noqa: E402
from slurp import phoneview as PV  # noqa: E402
from slurp.web import phones as web_phones  # noqa: E402


async def open_dialog(user, server, core, monkeypatch, through=None):
  """The page (come through this web link), its dialog -> (its view, the dialog, its browser)"""
  monkeypatch.setattr(web_phones, "EVERY", 0.1)
  with_tabs(core)
  view = await opened(user, server, core)
  if through:
    came_through(user, server, through)
  browser = Browser(user)
  background_tasks.create(web_phones.open_phones(view), context=user.client)
  assert await until(core, lambda: top(user) is not None and by_testid(top(user), "phones-list").default_slot.children, 3)
  return view, top(user), browser

def words(d, name):
  part = by_testid(d, name)
  return getattr(part, "text", None) or text_of(part)

def shown(d, name):
  return seen(by_testid(d, name))


def test_a_phone_comes_in(check, core, monkeypatch):
  from test_pages import simulate
  async def scenario(user, server):
    view, d, browser = await open_dialog(user, server, core, monkeypatch, "ab12")
    ok = await until(core, lambda: by_testid(d, "phone-qr").default_slot.children, 3)
    code = core.phone_codes[-1]["code"]
    check("the three steps, a code of this page's own", ok and all(step in text_of(d) for step in PV.HOW) and ("phone_code", "ab12") in core.calls, core.calls)
    check("nobody is signed in", "No phone is signed in." in words(d, "phones-list"))
    again = background_tasks.create(web_phones.open_phones(view), context=user.client)
    await asyncio.sleep(0.3)
    check("one at a time", again.done() and len(dialogs(user)) == 1)
    click(button_in(d, "Copy link"))
    ok = await until(core, lambda: browser.copied, 2)
    check("Copy link", ok and browser.copied == [f"https://box.tail1234.ts.net:8500/phone#{code}"], browser.copied)
    check("…the code is no text in the page", browser.leaks(code) == [])
    field = by_testid(d, "phone-number")
    keyboard = lambda: sum(f"getHtmlElement({field.id})?.focus()" in data for kind, data in browser.sent if kind == "run_javascript")
    check("the field has the keyboard", keyboard() == 1, keyboard())
    number = core.phone_scans(code)
    ok = await until(core, lambda: "scanned it" in words(d, "phone-state"), 2)
    check("who scanned it", ok and words(d, "phone-state") == "iPhone, Safari scanned it: type its number.", words(d, "phone-state"))
    await asyncio.sleep(0.4)
    check("…the field has the keyboard again, once: a button was pressed last", keyboard() == 2, keyboard())
    type_in(field, number[:3])
    await asyncio.sleep(0.2)
    check("three digits: not yet", not [c for c in core.calls if c[0] == "phone_number"])
    type_in(field, number)
    ok = await until(core, lambda: "iPhone, Safari" in words(d, "phones-list"), 2)
    check("its number: in the list, with what it came through", ok and "let in by web link ab12" in words(d, "phones-list"), words(d, "phones-list"))
    check("said; the field is empty for the next", "iPhone, Safari is signed in." == words(d, "phone-state") and field.value == "", words(d, "phone-state"))
    core.phone_scans(agent="iPhone Safari", icon=True)
    ok = await until(core, lambda: "waits without a code" in words(d, "phone-state"), 2)
    check("one without a code: said", ok, words(d, "phone-state"))
    type_in(field, "12x4")
    await asyncio.sleep(0.1)
    type_in(field, wrong := f"{(int(next(iter(core.phone_store.waits.values()))['number']) + 1) % 10000:04}")
    ok = await until(core, lambda: any("No phone that waits shows" in n for n in notes(user)), 2)
    check("a wrong number: said", ok, notes(user))
    check("…only four digits are sent", [c[1] for c in core.calls if c[0] == "phone_number"] == [number, wrong], core.calls)
    type_in(field, "12")
    click(button_in(d, "New code"))
    ok = await until(core, lambda: len(core.phone_codes) == 2 and field.value == "", 2)
    check("New code; what was typed for the old one is gone", ok and core.phone_codes[-1]["code"] != code, field.value)
    click(button_in(d, "Close"))
    ok = await until(core, lambda: not dialogs(user), 2)
    asked = len([c for c in core.calls if c[0] == "phones"])
    await asyncio.sleep(0.4)
    check("Close: it asks no more", ok and len([c for c in core.calls if c[0] == "phones"]) == asked)
  simulate(core, scenario)


def test_no_code(check, core, monkeypatch):
  """There is an address, but the session holder gives no code: asked for again by itself, said to who taps New code"""
  from test_pages import simulate
  code, asked = core.phone_code, []
  async def refused(by=None):
    asked.append(by)
    return {"error": "the session holder did not answer: try again"}
  core.phone_code = refused
  async def scenario(user, server):
    _, d, _ = await open_dialog(user, server, core, monkeypatch, "ab12")
    ok = await until(core, lambda: len(asked) > 2, 2)
    check("asked for again and again, nothing is said", ok and notes(user) == [], notes(user))
    click(button_in(d, "New code"))
    ok = await until(core, lambda: notes(user), 2)
    check("New code: why there is none", ok and notes(user) == ["the session holder did not answer: try again"], notes(user))
    core.phone_code = code
    check("it answers: the code", await until(core, lambda: by_testid(d, "phone-qr").default_slot.children, 2))
  simulate(core, scenario)


def test_remove(check, core, monkeypatch):
  from test_pages import simulate
  core.phone_in()
  core.phone_in("Android Mobile Chrome", ["phone-1"])
  core.phone_links = [("cd34", "this slurp on box", "web", ("phone-1",))]
  async def scenario(user, server):
    _, d, _ = await open_dialog(user, server, core, monkeypatch, "phone-1")
    text = words(d, "phones-list")
    check("this page's phone is marked, and open now", "iPhone, Safari (this one)" in text and "open now" in text and "let in by iPhone, Safari" in text, text)
    drawn, asked = list(by_testid(d, "phones-list").default_slot.children), len(core.calls)
    await until(core, lambda: len(core.calls) > asked + 2, 2)
    check("looked at again, nothing new: not drawn anew under a finger", list(by_testid(d, "phones-list").default_slot.children) == drawn)
    order = sorted((1, 2), key=lambda pid: -core.phone_store.phone(pid)["seen"])
    for pid, ago in zip(order, (7200, 600)): # (the one that stands first is seen last now: the other one opens slurp)
      core.phone_store.phone(pid)["seen"] = time.time() - ago
    ok = await until(core, lambda: "last seen 2 h ago" in words(d, "phones-list"), 2)
    check("…only what is said of them, and who was seen last: that, their buttons stay, and in their places",
          ok and list(by_testid(d, "phones-list").default_slot.children) == drawn, words(d, "phones-list"))
    remove = lambda row: button_in(by_testid(d, "phones-list").default_slot.children[row], "Remove")
    rows = [r for r in range(2) if "this one" in text_of(by_testid(d, "phones-list").default_slot.children[r])]
    click(remove(rows[0]))
    ok = await until(core, lambda: len(dialogs(user)) == 2, 2)
    question = top(user)
    text = text_of(question)
    check("Remove asks: what came in through it, the links made on it, that this page is open on it", ok and "Remove iPhone, Safari" in text
          and "It let in Android phone, Chrome" in text and "web link cd34 (this slurp on box)" in text and "This page is open on it" in text, text)
    core.phone_in("Macintosh Safari") # (the list is drawn anew under the question)
    ok = await until(core, lambda: "Mac, Safari" in words(d, "phones-list"), 2)
    check("the question stays while the list changes", ok and not question.is_deleted and question.value, text_of(d))
    click(button_in(question, "No"))
    ok = await until(core, lambda: len(dialogs(user)) == 1, 2)
    check("No: nothing", ok and not [c for c in core.calls if c[0] == "phone_remove"])
    rows = [r for r in range(3) if "this one" in text_of(by_testid(d, "phones-list").default_slot.children[r])]
    click(remove(rows[0]))
    await until(core, lambda: len(dialogs(user)) == 2, 2)
    click(button_in(top(user), "Remove"))
    ok = await until(core, lambda: "(this one)" not in words(d, "phones-list"), 2)
    check("Remove: gone from the list, by this phone", ok and ("phone_remove", 1, "phone-1") in core.calls, core.calls[-3:])
    click(remove(0))
    await until(core, lambda: len(dialogs(user)) == 2, 2)
    for phone in core.phone_store.listed(): # (elsewhere, meanwhile)
      core.phone_store.remove(phone["id"])
    click(button_in(top(user), "Remove"))
    check("signed out already: said", await until(core, lambda: PV.GONE in notes(user), 2), notes(user))
  simulate(core, scenario)


def test_a_phone_that_removes_itself(check, core, monkeypatch, caplog):
  """Its page ends while the app's answer is on its way: nothing of the page is touched after"""
  from test_pages import simulate
  import logging
  caplog.set_level(logging.WARNING)
  core.phone_in()
  async def scenario(user, server):
    _, d, _ = await open_dialog(user, server, core, monkeypatch, "phone-1")
    remove = core.phone_remove
    async def ended(pid, by=None):
      answer = await remove(pid, by)
      user.client.delete()
      return answer
    core.phone_remove = ended
    click(button_in(by_testid(d, "phones-list"), "Remove"))
    await until(core, lambda: len(dialogs(user)) == 2, 2)
    click(button_in(top(user), "Remove"))
    await asyncio.sleep(0.5)
    check("removed", core.phone_store.listed() == [])
    errors = [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR]
    check("no error", not errors, errors)
  simulate(core, scenario)


def test_no_address(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.links import tailscale
  core.phone_address, core.phone_why = "", ""
  core.phone_in()
  async def scenario(user, server):
    _, d, browser = await open_dialog(user, server, core, monkeypatch, "ab12")
    check("it is being made: said; no code, no field; who is signed in is there", words(d, "phone-state") == PV.STARTING and not shown(d, "phone-qr")
          and not shown(d, "phone-number") and "iPhone, Safari" in words(d, "phones-list") and "phone-command" not in text_of(d))
    core.phone_why = tailscale.NOT_OPERATOR
    ok = await until(core, lambda: "operator" in words(d, "phone-state"), 2)
    command = PV.command(tailscale.NOT_OPERATOR)
    check("why there is none, in red, with the command that helps", ok and "text-red-8" in by_testid(d, "phone-state").classes
          and words(d, "phone-command").startswith(command), words(d, "phone-command"))
    from nicegui import ui
    click(next(e for e in by_testid(d, "phone-command").descendants() if isinstance(e, ui.button)))
    ok = await until(core, lambda: browser.copied, 2)
    check("…to copy", ok and browser.copied == [command], browser.copied)
    check("Another port is not offered for that", not shown(d, "phone-another"))
    core.phone_why, core.phone_other = "port 8500 of the machine's name, the phones' address, is taken in Tailscale's serve configuration", True
    ok = await until(core, lambda: shown(d, "phone-another"), 2)
    check("its port is another's: Another port, no command", ok and words(d, "phone-command") == "")
    click(by_testid(d, "phone-another"))
    await until(core, lambda: len(dialogs(user)) == 2, 2)
    check("…it says what that means first", PV.ANOTHER_SAID in text_of(top(user)), text_of(top(user)))
    another = core.phone_another
    async def none():
      return "no port of the machine's name is free"
    core.phone_another = none
    click(button_in(top(user), "Another port"))
    check("…none: said", await until(core, lambda: "no port of the machine's name is free" in notes(user), 2), notes(user))
    core.phone_another = another
    click(by_testid(d, "phone-another"))
    await until(core, lambda: len(dialogs(user)) == 2, 2)
    click(button_in(top(user), "Another port"))
    ok = await until(core, lambda: shown(d, "phone-qr") and by_testid(d, "phone-qr").default_slot.children, 2)
    check("…then the new address", ok and ("phone_another",) in core.calls and ":8501" in text_of(d) and not shown(d, "phone-another"), text_of(d))
    core.phone_address, core.phone_why = "", "Tailscale is not running"
    ok = await until(core, lambda: not shown(d, "phone-qr"), 2)
    check("lost: no code any more", ok)
    core.phone_address, core.phone_why = "https://box.tail1234.ts.net:8501", ""
    ok = await until(core, lambda: shown(d, "phone-qr") and by_testid(d, "phone-qr").default_slot.children, 2)
    check("there again: a new code", ok and len(core.phone_codes) == 2, len(core.phone_codes))
  simulate(core, scenario)


def test_a_page_that_is_away_asks_nothing(check, core, monkeypatch):
  """(the way in is kept for the phones signed in, or while someone looks)"""
  from test_pages import simulate
  async def scenario(user, server):
    await open_dialog(user, server, core, monkeypatch, "ab12")
    asked = lambda: len([c for c in core.calls if c[0] == "phones"])
    check("there: asked again and again", await until(core, lambda: asked() > 4, 3), asked())
    monkeypatch.setattr(type(user.client), "has_socket_connection", property(lambda self: False))
    await asyncio.sleep(0.3)
    before = asked()
    await asyncio.sleep(0.5)
    check("away: not asked", asked() == before, (before, asked()))
  simulate(core, scenario)
