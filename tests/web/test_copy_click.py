"""A copy that the page begins during the click (web/clipboard.py: on_copy): the click brings the number of what was begun
there, slurp's answer goes into it, once; nothing to copy after all: it is over. What the page does with it:
tests/e2e/test_web_views.py"""
import json
import os
import sys

import pytest

pytest.importorskip("nicegui")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_pages import simulate, until  # noqa: E402


def test_the_answer_goes_into_the_copy_that_the_click_began(check, core, monkeypatch):
  import nicegui
  from nicegui import ui
  from slurp.web import clipboard
  from slurp.web.busy import is_busy
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    sent = [] # (the scripts, as they are sent; the browser answers that it took them)
    def run_javascript(code, timeout=1):
      sent.append(code)
      async def took(): return "slurpCopy.put(" in code or "writeText(" in code
      return took()
    monkeypatch.setattr(ui, "run_javascript", run_javascript)
    monkeypatch.setattr(user.client, "run_javascript", sent.append)
    said = lambda: [m["message"] if isinstance(m, dict) else m for m in user.notify.messages]  # noqa: E731
    def click(button, number=None):
      """As the page sends it: with the number of the copy begun (none: a browser that began nothing)"""
      listener = next(i for i, l in button._event_listeners.items() if l.type == "click")
      user.client.handle_event({"id": button.id, "client_id": user.client.id, "listener_id": listener, "args": [json.dumps(number)]})
    async def twice():
      return await clipboard.copy_text("one", "the first") and await clipboard.copy_text("two", "the second")
    async def gone():
      return False
    async def failing():
      raise RuntimeError("the link is gone")
    with user.client:
      text = clipboard.copy_button(lambda: clipboard.copy_text('a "text"', "it"), "copy it")
      both, none, fails = clipboard.copy_button(twice, "both"), clipboard.copy_button(gone, "none"), clipboard.copy_button(failing, "fails")
      secret = clipboard.copy_button(lambda: clipboard.copy_secret("pass word", "the password"), "a secret")
      path = clipboard.on_copy(ui.label("runs/a"), lambda: clipboard.copy_text("s3://runs/a", "its address"))
    check("a click begins the copy in the page and brings its number", all(l.js_handler == clipboard.BEGIN for b in (text, path) for l in b._event_listeners.values() if l.type == "click"))
    click(text, 7)
    ok = await until(lambda: "slurp-copied" in text.classes)
    check("the answer goes into the copy that the click began; its button says so", ok and sent == ['return window.slurpCopy.put(7, "a \\"text\\"");']
          and "copied it (the browser's clipboard)" in said(), (sent, said()))
    sent.clear()
    click(text)
    ok = await until(lambda: len(sent) == 1)
    check("a click that began none: written as a page may at any time", ok and sent == [clipboard.COPY % json.dumps('a "text"')], sent)
    sent.clear()
    click(both, 8)
    ok = await until(lambda: len(sent) == 2)
    check("used once: a second text of the same click does not go into it", ok and sent == ['return window.slurpCopy.put(8, "one");', clipboard.COPY % '"two"'], sent)
    sent.clear()
    click(none, 9)
    ok = await until(lambda: sent == ["window.slurpCopy.drop(9);"])
    check("nothing to copy after all: over at once, nothing said", ok and "slurp-copied" not in none.classes, sent)
    sent.clear()
    raised = []
    monkeypatch.setattr(nicegui.core.app, "handle_exception", raised.append)
    click(fails, 10)
    ok = await until(lambda: raised)
    check("…also when asking for it fails", ok and str(raised[0]) == "the link is gone" and sent == ["window.slurpCopy.drop(10);"], (raised, sent))
    sent.clear()
    click(secret, 11)
    ok = await until(lambda: len(sent) == 1)
    check("a secret the same", ok and sent == ['return window.slurpCopy.put(11, "pass word");'] and not any("pass word" in m for m in said()), sent)
    sent.clear()
    click(path, 12)
    click(path, 12) # (begin gives a second click on the same, meanwhile, the number of the first)
    ok = await until(lambda: len(sent) >= 1 and not is_busy(path))
    check("a path whose address is copied (no button) the same; a second tap at once is that copy", ok and sent == ['return window.slurpCopy.put(12, "s3://runs/a");'], sent)
    click(path, 13)
    ok = await until(lambda: len(sent) == 2)
    check("…tapped again later: copied again", ok and sent[1] == 'return window.slurpCopy.put(13, "s3://runs/a");', sent)
  simulate(core, scenario)


def test_a_secret_without_an_answer_is_withdrawn_from_the_copy_too(check):
  """(run_secret looks for its script by its text: put's too)"""
  import types
  from slurp.web import clipboard
  code = clipboard.PUT % (3, json.dumps("SECRET"))
  waiting = {"code": code}
  clipboard.withdraw(types.SimpleNamespace(outbox=types.SimpleNamespace(messages=[("c", "run_javascript", waiting)], message_history=[])), code)
  check("its script fills nothing any more: the page drops the copy after some seconds", waiting == {"code": "return false;"} and f"this.drop(id), {clipboard.WAIT * 1000})" in clipboard.JS)
