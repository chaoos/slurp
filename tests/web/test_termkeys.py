"""The page's terminals under a finger (web/termkeys.py), as far as they can be seen without a browser: each of the four (a
shell, a tab's login, the SSH check, a transfer's login) has the bar of keys under it and takes the keys through the page's
script, none takes the focus by itself but by that script; Paste's dialog, whose text the server never gets; Copy of a
shell; the check and the transfer's login start at the size their terminal has in the page. What a finger does:
tests/e2e/test_web_termkeys.py."""
import asyncio
import re

import pytest

from nicekit import emit

pytest.importorskip("nicegui")

from categorykit import opened, until  # noqa: E402
from slurp.web import termkeys, theme  # noqa: E402
from test_shells import daint, open_shell, shells_of, simulate, terms, written  # noqa: E402, F401 (daint, written: fixtures)

ALL = [key for key, _, _ in termkeys.KEYS]


def bar_of(term):
  """(the bar under a terminal, its keys)"""
  from nicegui import ui
  frame = term.parent_slot.parent
  bar = next(e for e in frame if isinstance(e, ui.html))
  assert "slurp-term" in frame.classes and list(frame)[0] is term and bar.props["data-term"] == str(term.id)
  return bar, re.findall(r'data-key="([^"]+)"', bar.content)

def script_of(element, kind):
  return next(e.js_handler for e in element._event_listeners.values() if e.type == kind)

def words(element):
  return [e.text for e in element.descendants() if getattr(e, "text", "")]

def the_dialog(user, testid=None):
  from nicegui import ui
  return next((d for d in user.client.elements.values() if isinstance(d, ui.dialog) and d.value
               and (testid is None or any(e.props.get("data-testid") == testid for e in d.descendants()))), None)


def test_the_page_has_it(check):
  head = theme.head()
  check("the bar's style and script are in the page's head, its script before the terminals' one that calls it",
        termkeys.CSS in head and 0 < head.index("window.slurpKeys = ") < head.index("window.slurpTerminalTheme"))
  check("the keys: each once, all of them in the wide row's order too", len(set(ALL)) == len(ALL) == 14 and sorted(ALL) == sorted(termkeys.ONE_ROW))
  check("…the arrows are over one another", ALL.index("down") - ALL.index("up") == 7)


def test_the_bar_of_a_shell(check, core, daint, written, monkeypatch):  # noqa: F811
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await user.should_see("Shell on the cluster", retries=30)
    scripts = []
    run = user.client.run_javascript
    monkeypatch.setattr(user.client, "run_javascript", lambda code, **k: scripts.append(code) or run(code, **k))
    term = await open_shell(user, server, 1)
    bar, keys = bar_of(term)
    check("a shell: the bar of keys under its terminal, with Copy", keys == ALL, keys)
    check("…its keys are buttons no keyboard's Tab goes to, those with a sign have a name", bar.content.count('type="button" tabindex="-1"') == 14
          and all(f'aria-label="{name}"' in bar.content for name in ("Escape", "Tab", "Control, for the next key", "Control C", "up", "down", "left", "right", "paste", "copy the screen")))
    check("what is typed goes through the bar's Ctrl", f"window.slurpKeys.typed({term.id}, d)" in script_of(term, "data"), script_of(term, "data"))
    check("Paste and Copy are done in the page, by a click (the clipboard needs one), of this terminal",
          f"window.slurpKeys.paste({term.id}, emit)" in script_of(bar, "click") and f"slurpShells || {{}})[{term.id}]" in script_of(bar, "click") and "ID" not in script_of(bar, "click"),
          script_of(bar, "click"))
    check("its height is the stylesheet's", "slurp-shell" in term.classes and "height" not in term.style)
    check("it takes the focus only through the page's script (which a touch screen's does not)", (term.id, ("focus",)) not in written
          and any(f"window.slurpKeys.focus({term.id})" in s for s in scripts) and not any(".focus()" in s for s in scripts), scripts)
    # ---- Copy
    emit(bar, "click", {"result": "copied"})
    ok = await until(core, lambda: "copied the screen of the terminal" in user.notify.messages, 3)
    emit(bar, "click", {"result": "empty"})
    ok = ok and await until(core, lambda: "the screen is empty" in user.notify.messages, 3)
    check("Copy: copied, or nothing there: said", ok, user.notify.messages)
    emit(bar, "click", [{"result": "failed", "text": "line one\nline two"}])
    await until(core, lambda: the_dialog(user), 3)
    check("…not copied: the text to copy by hand, as Copy the screen", "line one\nline two" in words(the_dialog(user)) and "Copy the screen of the terminal" in words(the_dialog(user)))
    text = next(e for e in the_dialog(user).descendants() if getattr(e, "text", "") == "line one\nline two")
    check("…a line of it that is wider than a phone wraps there (a finger could not select it)", "slurp-pre" in text.classes and "white-space" not in text.style, (text.classes, text.style))
    the_dialog(user).close()
    await until(core, lambda: not the_dialog(user), 3)
    # ---- Paste
    emit(bar, "click", {"result": "ask"})
    await until(core, lambda: the_dialog(user, "paste"), 3)
    dialog = the_dialog(user, "paste")
    check("Paste where the browser does not let the page read the clipboard: a field", words(dialog) == ["Paste into the terminal",
          "your browser did not let slurp read the clipboard: paste it here", "Cancel", "Paste"], words(dialog))
    field = next(e for e in dialog.descendants() if e.tag == "textarea")
    check("…of which the page sends nothing (it may be a password)", not field._event_listeners and not isinstance(field, ui.textarea) and field.props.get("autocorrect") == "off", field.props)
    button = next(e for e in dialog.descendants() if isinstance(e, ui.button) and e.text == "Paste")
    check("…Paste puts it into the terminal in the page, and says only that", f"window.slurpKeys.put({term.id}, field.value)" in script_of(button, "click")
          and script_of(button, "click").rstrip().endswith("emit();\n      }"), script_of(button, "click"))
    emit(button, "click", None)
    check("…the dialog goes", await until(core, lambda: dialog.is_deleted, 3))
    emit(bar, "click", {"result": "nothing"})
    check("Paste with no text on the clipboard: said, no field to paste into", await until(core, lambda: "there is no text on the clipboard" in user.notify.messages, 3)
          and the_dialog(user, "paste") is None, user.notify.messages)
    # ---- on a phone the line over it has the shell's name alone
    status = next(e for e in user.client.elements.values() if isinstance(e, ui.label) and e.text == "shell on me@daint")
    rest = list(status.parent_slot.parent)[1]
    check("the line over a shell: its name, and what a mouse and a browser's keys do for the wide page alone", "slurp-wide" in rest.classes and rest.text ==
          " · the keys go to the shell, but the browser's own (Ctrl+W closes the browser tab) · ✕ of the subtab closes it · ⓘ: copy, paste", (rest.text, rest.classes))
    emit(term, "data", "exit 255\r")
    await user.should_see("ended (exit code 255)", retries=30)
    check("…the keyboard goes then: it covers what says so, and Start again", any(f"window.slurpKeys.rest({term.id})" in s for s in scripts), scripts[-3:])
    check("…ended: said on a phone too", status.text == "shell on me@daint · ended (exit code 255) · Start again: a new one · ✕ of the subtab: close" and not rest.text, (status.text, rest.text))
  simulate(core, scenario)


def test_the_bar_of_a_login(check, core, written):  # noqa: F811
  from slurp.web.login import LoginView
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      login = LoginView(core, view.hub, view.client, 11)
    bar, keys = bar_of(login.term)
    check("a tab's login: the bar, without Copy", keys == [k for k in ALL if k != "copy"], keys)
    check("…it keeps its size, in a frame", login.term._props["options"]["cols"] == 100 and "slurp-term-fixed" in login.term.classes and "slurp-login" in login.card.classes)
    login.session, login.uid = "s", 11
    emit(login.term, "data", "abc")
    ok = await until(core, lambda: ("login_write", 11, b"abc") in core.calls, 3)
    check("…what is typed goes to the login", ok, core.calls[-3:])
  simulate(core, scenario)


def dialog_of(kind, view, command):
  """The SSH check's or a transfer's login's dialog, opened with that command"""
  from slurp.web.sshcheck import CheckTerminal
  from slurp.web.transfer_login import LoginTerminal
  with view.area:
    if kind == "check":
      return CheckTerminal(view, {"title": "Check", "argv": ["sh", "-c", command]})
    return LoginTerminal(view, "Log in", "a note", ["sh", "-c", command])

@pytest.mark.parametrize("kind", ["check", "login"])
def test_the_bar_of_a_dialogs_terminal(check, core, written, monkeypatch, kind):  # noqa: F811
  async def scenario(user, server):
    view = await opened(user, server, core)
    scripts = []
    run = user.client.run_javascript
    monkeypatch.setattr(user.client, "run_javascript", lambda code, **k: scripts.append(code) or run(code, **k))
    dialog = dialog_of(kind, view, "read answer; echo got $answer; exit 3")
    bar, keys = bar_of(dialog.term)
    check("the bar is under it, without Copy", keys == [k for k in ALL if k != "copy"], keys)
    check("it takes the focus only through the page's script (which a touch screen's does not)", (dialog.term.id, ("focus",)) not in written
          and any(f"window.slurpKeys.focus({dialog.term.id})" in s for s in scripts), scripts)
    await until(core, lambda: server.shells.ptys, 5)
    emit(dialog.term, "data", "yes\r")
    ok = await until(core, lambda: any(f"window.slurpKeys.rest({dialog.term.id})" in s for s in scripts), 5)
    check("what is typed goes to its command; it ended: the keyboard goes, the buttons are under it", ok
          and "got yes" in "".join(d for _, d in written if isinstance(d, str)), (scripts, written))
    dialog.close() if kind == "check" else dialog.finish(False)
  simulate(core, scenario)

@pytest.mark.parametrize("kind", ["check", "login"])
def test_a_dialogs_terminal_starts_at_its_size(check, core, written, monkeypatch, kind):  # noqa: F811
  text = lambda: "".join(d for _, d in written if isinstance(d, str))
  answers = [] # (futures: what the page says of the size)
  asked = []
  async def script(term, cols, rows):
    asked.append((term.id, cols, rows))
    answers.append(asyncio.get_running_loop().create_future())
    return await answers[-1]
  fitted = termkeys.fitted
  async def scenario(user, server):
    view = await opened(user, server, core)
    ptys = server.shells.ptys
    rows = 30 if kind == "check" else 28
    # ---- no answer: the size it is made for
    dialog = dialog_of(kind, view, "stty size; sleep 30")
    ok = await until(core, lambda: f"{rows} 100" in text(), 5)
    check("no answer of the page: it starts at the size it is made for", ok, text())
    dialog.close() if kind == "check" else dialog.finish(False)
    await until(core, lambda: not ptys, 5)
    # ---- the answer
    user.javascript_rules[re.compile(r"return window\.slurpKeys\.fitted\(\d+, 100, \d+\)")] = lambda m: [52, 41]
    monkeypatch.setattr(termkeys, "SIZE_WAIT", 5)
    del written[:]
    dialog = dialog_of(kind, view, "stty size; sleep 1; stty size; sleep 30")
    ok = await until(core, lambda: "41 52" in text(), 5)
    check("it starts at the size its terminal has in the page", ok and "100" not in text(), text())
    emit(dialog.term, "resize", {"cols": 52, "rows": 25})
    emit(dialog.term, "resize", {"cols": "x", "rows": 7})
    ok = await until(core, lambda: "25 52" in text(), 5)
    check("…and follows it (the keyboard came)", ok, text())
    dialog.close() if kind == "check" else dialog.finish(False)
    await until(core, lambda: not ptys, 5)
    # ---- before the answer: Close; Again twice
    monkeypatch.setattr(termkeys, "fitted", script)
    del written[:]
    dialog = dialog_of(kind, view, "echo ran; sleep 30")
    await until(core, lambda: answers, 3)
    check("nothing runs before the page said the size", not ptys and asked == [(dialog.term.id, 100, rows)], (ptys, asked))
    dialog.close() if kind == "check" else dialog.finish(False)
    answers[0].set_result((52, 41))
    await asyncio.sleep(0.3)
    check("closed before that: nothing starts", not ptys and "ran" not in text(), ptys)
    dialog = dialog_of(kind, view, "echo ran; sleep 30")
    dialog.again()
    dialog.again()
    await until(core, lambda: len(answers) == 4, 3)
    for a in answers[1:]:
      a.set_result((52, 41))
    await until(core, lambda: "ran" in text(), 5)
    await asyncio.sleep(0.3)
    check("Again, twice, before that: it runs once", len(ptys) == 1 and text().count("ran") == 1, (ptys, text()))
    dialog.close() if kind == "check" else dialog.finish(False)
    monkeypatch.setattr(termkeys, "fitted", fitted)
    check("…closed: it ends", await until(core, lambda: not ptys, 5), ptys)
  simulate(core, scenario)
