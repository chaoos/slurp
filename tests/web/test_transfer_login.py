"""Your login of a direct route in the web UI (NiceGUI's simulated browser; web/transfer_login.py): a terminal of this
browser's own in a dialog (a real pseudo terminal, here on this machine: the command the app names runs in it), the
state of the login over it, Again and Close; logged in: it closes itself and the app is told; Esc and a click beside it
do not close it (Esc is the terminal's). From a transfer's Establish connection and Run now, and for a draft (the
wizard's)."""
import asyncio

import pytest

from nicekit import emit
from transferkit import until, view_of, with_tabs

pytest.importorskip("nicegui")

from slurp.transfer import model as M  # noqa: E402

ASKS = 'printf "Password: "; read answer; echo "got $answer"; test "$answer" = secret'


def click(element):
  emit(element, "click", {})

async def press(core, button):
  """A click on a button of the transfer's, once what its last click began has ended (until then it takes none: web/busy.py)"""
  from slurp.web.busy import is_busy
  await until(core, lambda: not is_busy(button))
  click(button)

@pytest.fixture
def written(monkeypatch):
  """What the page's terminals were sent: texts, and their methods run (("reset",), …)"""
  from nicegui import ui
  sent = []
  monkeypatch.setattr(ui.xterm, "write", lambda self, data: sent.append(data))
  monkeypatch.setattr(ui.xterm, "run_terminal_method", lambda self, name, *args, **kw: sent.append((name, *args)))
  return sent

def simulate(core, scenario):
  """scenario(user, server) against the web UI's pages; what it left running is killed after it"""
  servers = []
  async def run():
    from nicegui.testing.user_simulation import user_simulation
    from slurp.web import pages
    from slurp.web.server import WebServer
    async with user_simulation() as user:
      server = WebServer(core)
      servers.append(server)
      pages.build(server)
      await scenario(user, server)
  try:
    asyncio.run(run())
  finally:
    for server in servers:
      server.shells.reap()

def dialogs(user):
  """The login dialogs that are open (those with a terminal)"""
  from nicegui import ui
  return [d for d in user.client.elements.values() if isinstance(d, ui.dialog) and d.value
          and any(isinstance(x, ui.xterm) for x in d.descendants())]

def part(dialog, kind, text=None):
  return next(x for x in dialog.descendants() if isinstance(x, kind) and (text is None or x.text == text))

def typed(written):
  return "".join(x for x in written if isinstance(x, str))


def test_the_login_terminal(check, core, monkeypatch, written):
  from nicegui import ui
  from test_transfer_page import opened, text_of
  local, daint, jureca = with_tabs(core)
  t = core.transfer("with my login", local, daint, route="direct-push", runs_on="detached", options={"login": "you"})
  m = core.manager
  commands, asked, done, runs = [ASKS], [], [], []
  logins = [(False, "")]
  def login_state(transfer, answer):
    m.logins[transfer.id] = (logins[-1], 1e12)
    answer(logins[-1])
  monkeypatch.setattr(m, "login_state", login_state)
  monkeypatch.setattr(m, "run_now", lambda transfer, tell=None: runs.append(transfer.id))
  async def login_parts(transfer):
    asked.append(transfer)
    if not commands:
      return {"error": "connect Local first", "severity": "warning"}
    return {"uid": 10, "cluster": "Local", "command": ["sh", "-c", commands[-1]], "other": "daint"}
  monkeypatch.setattr(core, "transfer_login_parts", login_parts)
  told = core.transfer_login_done
  async def login_done(transfer, ok):
    done.append((transfer, ok))
    await told(transfer, ok)
  monkeypatch.setattr(core, "transfer_login_done", login_done)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel, view = await opened(user, core, t)
    await until(core, lambda: view.buttons["login"].visible)
    # ---- Establish connection: the terminal, the login that asks
    await press(core, view.buttons["login"])
    ok = await until(core, lambda: len(dialogs(user)) == 1 and "Password: " in typed(written))
    dialog = dialogs(user)[0]
    texts = [x.text for x in dialog.descendants() if isinstance(x, ui.label)]
    check("Establish connection: a dialog with a terminal, in which the login asks", ok and asked == [t.id], (asked, typed(written)))
    check("…its title and the terminal's note", texts[0] == "Log in from Local to daint" and texts[1] ==
          "A terminal on Local (the login node slurp is connected to; rsync runs there too): it logs in to daint. Answer what it asks; slurp "
          "keeps no password or code. The connection stays open there until 2h unused, or Disconnect.", texts[:2])
    check("…its state: logging in, with what ends it (no key of the terminal's)", texts[2] == "logging in · answer what it asks in the terminal · Close ends it"
          and "text-amber-9" in part(dialog, ui.label, texts[2]).classes, texts[2])
    check("…only its buttons close it: neither a click beside it nor Esc (the terminal's)", dialog.props.get("persistent") is True
          and dialog.props.get("no-backdrop-dismiss") is True and dialog.props.get("no-esc-dismiss") is True
          and [b.text for b in dialog.descendants() if isinstance(b, ui.button)] == ["Again", "Close"], dialog.props)
    term = part(dialog, ui.xterm)
    emit(term, "data", "\x1b")
    await until(core, lambda: False, 0.2)
    check("Esc goes to the terminal: the dialog stays, the login goes on", dialogs(user) == [dialog] and done == [])
    emit(term, "data", "\x7fsecret\r") # (the Esc typed before: taken back)
    ok = await until(core, lambda: "✓ connected" in [x.text for x in dialog.descendants() if isinstance(x, ui.label)], 5)
    check("answered: the keys go to the login; it ended with 0: connected", ok and "got " in typed(written), typed(written))
    ok = await until(core, lambda: done == [(t.id, True)] and dialogs(user) == [], 5)
    check("…a moment later the dialog closes itself; the app is told: your login is looked at anew, in the transfer's log", ok
          and t.log[-1][1] == "your login to daint opened on Local", (done, t.log[-1:]))
    logins.append((True, "login03"))
    m.logins.pop(t.id, None)
    m.changed(t)
    ok = await until(core, lambda: view.buttons["logout"].visible)
    check("…the transfer's view: open, Disconnect", ok and "open on login03" in text_of(view.route), text_of(view.route))
    # ---- Run now with a login that is not open, and does not work
    logins.append((False, ""))
    commands.append("echo denied; exit 3")
    del written[:]
    await press(core, view.buttons["run"])
    ok = await until(core, lambda: len(dialogs(user)) == 1 and "denied" in typed(written))
    dialog = dialogs(user)[0]
    said = lambda: [x.text for x in dialog.descendants() if isinstance(x, ui.label)][2]
    ok = ok and await until(core, lambda: said().startswith("✗"), 5)
    check("Run now, your login not open: the terminal first; a login that did not work: said, with its code", ok and
          said() == "✗ the login did not work (it ended with 3): Again, or Close" and "text-red-8" in part(dialog, ui.label, said()).classes, said())
    await until(core, lambda: False, 1.5)
    check("…the dialog stays; nothing runs", dialogs(user) == [dialog] and runs == [] and len(done) == 1)
    commands.append("echo second; sleep 30")
    click(part(dialog, ui.button, "Again"))
    ok = await until(core, lambda: typed(written).count("denied") == 2 and said().startswith("✗"), 5)
    check("Again: the login once more, in the same terminal (reset)", ok and ("reset",) in written, (written, said()))
    click(part(dialog, ui.button, "Close"))
    ok = await until(core, lambda: dialogs(user) == [] and len(done) == 2)
    check("Close: closed without a login: no run; the app is told so", ok and done[-1] == (t.id, False) and runs == [], (done, runs))
    # ---- a login that is closed while it runs
    await press(core, view.buttons["run"])
    ok = await until(core, lambda: len(dialogs(user)) == 1 and "second" in typed(written))
    dialog = dialogs(user)[0]
    ptys = list(server.shells.ptys)
    check("a login that runs is one of the web UI's commands (killed with it)", ok and len(ptys) == 1 and ptys[0].running, ptys)
    click(part(dialog, ui.button, "Close"))
    ok = await until(core, lambda: dialogs(user) == [] and ptys[0].done, 6)
    check("Close while it runs: the login is ended, no run", ok and done[-1] == (t.id, False) and runs == [] and not server.shells.ptys, (done, runs))
    # ---- with it open: the run
    commands.append("echo 'slurp: the connection is open already'")
    await press(core, view.buttons["run"])
    ok = await until(core, lambda: runs == [t.id], 6)
    check("a login that opens: the dialog closes itself, then the run", ok and done[-1] == (t.id, True) and dialogs(user) == [], (done, runs))
    # ---- what the app refuses; a draft
    del commands[:]
    await press(core, view.buttons["login"])
    await user.should_see("connect Local first", retries=20)
    check("the cluster that runs rsync is not connected: said, no terminal", dialogs(user) == [] and len(done) == 4)
    commands.append("exit 0")
    draft = M.Transfer(M.new_id(), "a draft", dict(t.source), dict(t.dest), route="direct-push", runs_on="detached", options={"login": "you"})
    from slurp.web.transfer_login import log_in
    with view.box:
      ok = await log_in(view_of(user), draft)
    check("a draft (the wizard's Log in now…): the same terminal; it is the draft the app is asked about and told of", ok is True
          and asked[-1] is draft and done[-1] == (draft, True) and core.manager.get(draft.id) is None, done[-1])
  simulate(core, scenario)
