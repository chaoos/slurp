"""Test of the SSH form and the check of a connection in the web UI (web/sshform.py, web/sshcheck.py; NiceGUI's
simulated browser): what Test refuses said in the form, "nothing to check" for the machine slurp runs on, the check's
dialog with a terminal of the page's own (a real pseudo terminal on this machine; the app's command, here stood in for
by one that asks as a login does): its output in the terminal, the keys typed going to the pseudo terminal and nowhere
else (no element, no notification, no log), its state, Again, Close ending a check that runs, the page gone ending it,
only its buttons closing it (Esc is the terminal's), the note of a page that came through a Cloudflare web link, and
Check… of a tab (web/tabs.py's check_tab)."""
import logging

import pytest

from endpointkit import button, by_testid, click, closed, dialogs, field, opened, text_of, top, type_in
from nicekit import emit
from tabskit import came_through, notes, ssh_home, until, with_tabs
from tabskit import opened as page
from test_sshform_page import everything, labels, mark, result, start, tips
from test_transfer_login import simulate, typed, written  # noqa: F401 (written: a fixture; simulate: it kills what was left running)

pytest.importorskip("nicegui")

from slurp import sshform as SF  # noqa: E402

SECRET = "hunter2-passphrase"
# (as ssh asks: no echo of what is typed)
ASKS = 'echo checking; stty -echo; printf "Enter passphrase: "; read answer; stty echo; echo; echo "got ${#answer} characters"; echo verdict-$((40+2))'


@pytest.fixture
def checks(monkeypatch):
  """The check's command, stood in for: what the app made it of ([(destination, settings, pre_login, fallback)]), and
  the commands that run in its stead (the last one)"""
  made, commands = [], [ASKS]
  def check_argv(destination, full=None, pre_login="", pre_login_fallback=False):
    made.append((destination, full or None, pre_login, pre_login_fallback))
    return ["sh", "-c", commands[-1]]
  monkeypatch.setattr(SF, "check_argv", check_argv)
  return made, commands

def terminal(dialog):
  from nicegui import ui
  return next((x for x in dialog.descendants() if isinstance(x, ui.xterm)), None)

def status(dialog):
  label = by_testid(dialog, "ssh-check-status")
  return label.text, " ".join(label.classes)


def test_test_and_the_check(check, core, monkeypatch, tmp_path, written, checks, caplog):  # noqa: F811
  from slurp.web import sshcheck, sshform
  made, commands = checks
  ssh_home(tmp_path, monkeypatch)
  with_tabs(core)
  caplog.set_level(logging.DEBUG)
  async def scenario(user, server):
    view = await page(user, server, core)
    came_through(user, server, "ssh1")
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    # ---- what Test refuses
    click(button(form, "Test"))
    await until(core, lambda: SF.NOTHING_TO_CHECK in notes(user), 3)
    check("Test of an empty form: the machine slurp runs on has nothing to check: said, no check", notes(user)[-1] == "the machine slurp runs on: nothing to check (no SSH)"
          and dialogs(user) == [form] and made == [] and button(form, "Test").enabled, notes(user))
    type_in(field(form, "Host"), "h.example")
    type_in(field(form, "Port"), "x")
    click(button(form, "Test"))
    await until(core, lambda: result(form), 3)
    check("a port that is none: said in the form, no check", result(form) == "the port x is no port number (1 to 65535)" and dialogs(user) == [form] and made == [], result(form))
    type_in(field(form, "Port"), "")
    type_in(field(form, "Name"), "daint")
    type_in(field(form, "Identity files"), "~/.ssh/nope")
    await until(core, lambda: mark(form, "Identity files")[0], 3)
    click(button(form, "Test"))
    await until(core, lambda: result(form), 3)
    check("an identity file that is not there: said as Test's, \"Test anyway\"; a name another tab has does not keep Test (it is Add's)",
          result(form) == "Test: ~/.ssh/nope does not exist on the machine slurp runs on (marked red). Test anyway: click it again"
          and labels(form)[-3:] == ["Cancel", "Test anyway", "Add anyway"] and dialogs(user) == [form] and made == [], (result(form), labels(form)))
    # ---- the check
    type_in(field(form, "Run before login"), "sign-key")
    await until(core, lambda: False, 0.4)
    click(button(form, "Test anyway"))
    await until(core, lambda: len(dialogs(user)) == 2 and "Enter passphrase: " in typed(written), 5)
    dialog = top(user)
    check("Test anyway: the check, in a dialog over the form, which stays as typed", dialog is not form and form.value and field(form, "Host").value == "h.example"
          and terminal(dialog) is not None, dialogs(user))
    check("…its command is the app's, of the form's values (never built in the page)", made == [("", {"name": "daint", "host": "h.example", "identities": ["~/.ssh/nope"]}, "sign-key", False)], made)
    check("…titled with what it checks; its state: running, with what ends it (no key of the terminal's)", text_of(dialog).startswith("Check of the connection to daint")
          and status(dialog) == ("running · answer what it asks in the terminal · Close ends it", "text-amber-9"), (text_of(dialog)[:60], status(dialog)))
    check("…only its buttons close it: neither a click beside it nor Esc (the terminal's)", dialog.props.get("persistent") is True and dialog.props.get("no-backdrop-dismiss") is True
          and dialog.props.get("no-esc-dismiss") is True and labels(dialog) == ["Again", "Close"], dialog.props)
    check("…their tooltips, without the terminal's key", tips(button(dialog, "Again")) == [SF.CHECK_AGAIN_TIP] and tips(button(dialog, "Close")) == ["close"], tips(dialog))
    check("…no note of Cloudflare: the page came through an SSH web link", by_testid(dialog, "cloudflare-note") is None)
    check("the check's output is in the terminal", "checking" in typed(written), typed(written))
    term = terminal(dialog)
    emit(term, "data", "\x1b")
    await until(core, lambda: False, 0.2)
    check("Esc goes to the terminal: the dialog stays, the check runs on", top(user) is dialog and status(dialog)[0].startswith("running"))
    count = len(notes(user))
    emit(term, "data", "\x7f" + SECRET + "\r") # (the Esc typed before: taken back)
    await until(core, lambda: "verdict-42" in typed(written), 5)
    check("a passphrase typed in the terminal goes to the check (which got it)", f"got {len(SECRET)} characters" in typed(written), typed(written))
    await until(core, lambda: status(dialog)[0].startswith("done"), 5)
    check("the check ended: its state says so, with what to do (a page's words)", status(dialog) == ("done · Again checks once more, Close closes", "text-green-8"), status(dialog))
    check("…its terminal shows no cursor any more (nothing is typed there now: the terminal's draws none either)", written[-1] == sshcheck.HIDE_CURSOR, written[-3:])
    await until(core, lambda: False, 1.5)
    check("…the dialog stays: its findings are to be read", top(user) is dialog and len(dialogs(user)) == 2)
    all_of_it = everything(user) + "\n".join(notes(user)) + "\n" + typed(written) + "\n" + caplog.text
    check("what was typed went to the pseudo terminal and NOWHERE else: no element's text, value or prop, no notification, not the terminal's own text, no log",
          SECRET not in all_of_it and "hunter2" not in all_of_it and len(notes(user)) == count, [line for line in all_of_it.splitlines() if "hunter2" in line][:3])
    # ---- Again
    del written[:]
    click(button(dialog, "Again"))
    await until(core, lambda: "Enter passphrase: " in typed(written), 5)
    check("Again: the check from the start, in the same terminal (reset); running again", ("reset",) in written and status(dialog)[0].startswith("running")
          and len(made) == 1 and top(user) is dialog, (written, status(dialog)))
    first = server.shells.ptys.copy()
    click(button(dialog, "Again"))
    await until(core, lambda: typed(written).count("Enter passphrase: ") == 2 and all(p.done for p in first), 5)
    check("Again while it runs: the one that ran is ended, one check runs", all(p.done for p in first) and len([p for p in server.shells.ptys if not p.done]) == 1,
          (first, server.shells.ptys))
    # ---- Close
    running = [p for p in server.shells.ptys if not p.done]
    click(button(dialog, "Close"))
    await closed(user, core, 1)
    await until(core, lambda: all(p.done for p in running), 5)
    check("Close: a check that runs is ended; the form is there as it was, Test can be clicked again", all(p.done for p in running) and top(user) is form
          and field(form, "Run before login").value == "sign-key" and button(form, "Test anyway").enabled and len(core.rows) == 3, running)
    # ---- the form closed under a check
    commands.append("echo second; sleep 30")
    del written[:]
    click(button(form, "Test anyway"))
    await until(core, lambda: len(dialogs(user)) == 2 and "second" in typed(written), 5)
    dialog = top(user)
    running = [p for p in server.shells.ptys if not p.done]
    check("Test again: a new check", len(running) == 1 and len(made) == 2, made)
    click(button(form, "Cancel"))
    await task
    await until(core, lambda: False, 0.2)
    check("the form closed under it: the check stays, with its terminal, until its Close", dialogs(user) == [dialog] and not running[0].done)
    # ---- the page goes
    user.client.delete()
    await until(core, lambda: running[0].done, 5)
    check("the page gone: its check is ended with it", running[0].done, running)
  simulate(core, scenario)


def test_the_check_says_cloudflare_and_check_of_a_tab(check, core, monkeypatch, tmp_path, written, checks):  # noqa: F811
  from slurp.web import sshform, tabs
  made, commands = checks
  commands.append("echo asks; sleep 30")
  ssh_home(tmp_path, monkeypatch)
  local, daint, jureca = with_tabs(core)
  jureca.pre_login, jureca.pre_login_fallback = "sign", True
  core.cloudflare = frozenset({"cf1"})
  async def scenario(user, server):
    view = await page(user, server, core)
    came_through(user, server, "cf1")
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    type_in(field(form, "SSH destination"), "eiger")
    click(button(form, "Test"))
    await until(core, lambda: len(dialogs(user)) == 2 and "asks" in typed(written), 5)
    dialog = top(user)
    note = by_testid(dialog, "cloudflare-note")
    check("a page that came through a Cloudflare web link: said over the check's terminal (a passphrase, a password, a code is typed there)",
          note is not None and note.visible and note.text.startswith("This page came through a Cloudflare web link: Cloudflare carries what is typed here")
          and text_of(dialog).index(note.text) < text_of(dialog).index("running"), text_of(dialog))
    click(button(dialog, "Close"))
    await closed(user, core, 1)
    click(button(form, "Cancel"))
    await task
    # ---- Check… of a tab (the connection window's)
    del written[:]
    task = start(view, tabs.check_tab, 12)
    await until(core, lambda: len(dialogs(user)) == 1 and "asks" in typed(written), 5)
    dialog = top(user)
    running = [p for p in server.shells.ptys if p.running] # (the check's: once ended it leaves the set)
    check("Check… of a tab: the check of its settings as they are, the app's command; the note here too", text_of(dialog).startswith("Check of the connection to jureca")
          and made[-1] == ("jureca", None, "sign", True) and by_testid(dialog, "cloudflare-note") is not None and terminal(dialog) is not None, made)
    click(button(dialog, "Close"))
    await task
    check("…Close: closed, its check (it ran) ended", dialogs(user) == [] and len(running) == 1 and await until(core, lambda: all(p.done for p in running), 5),
          running)
    count = len(notes(user))
    await start(view, tabs.check_tab, 10)
    check("…the local tab: refused, said", dialogs(user) == [] and notes(user)[count:] == ["Local is the machine slurp runs on: it has no SSH connection"], notes(user)[count:])
  simulate(core, scenario)
