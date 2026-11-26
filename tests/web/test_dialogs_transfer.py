"""Which of a transfer's dialogs a click beside them closes (NiceGUI's simulated browser: the props Quasar's QDialog
gets; as test_dialogs.py): its questions (Pause of a transfer job, Delete) close only by their buttons and Esc; the
login terminal's dialog only by its buttons (Esc is the terminal's); Copy as a command shown to copy by hand is read
only: a click beside it closes it."""
import asyncio
import re
import types

import pytest

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_a_transfers_dialogs(check, monkeypatch):
  from nicegui import ui
  from nicegui.testing.user_simulation import user_simulation
  from slurp import transferlist as TL
  from slurp.transfer import model as M
  from slurp.web import clipboard, scriptview, transfer_login
  from test_dialogs import click, dialogs
  monkeypatch.setattr(ui.xterm, "write", lambda self, data: None)
  monkeypatch.setattr(ui.xterm, "run_terminal_method", lambda self, name, *args, **kw: None)
  ref = {"endpoint": "tab:daint", "name": "daint", "tab": {"destination": "daint", "name": "daint"}}
  t = M.Transfer(M.new_id(), "results", {**ref, "paths": ["/data/run"]}, {**ref, "path": "/scratch/in"}, route="same-fs", runs_on="job",
                 state="running", run={"job": "9201"})
  box, terminals = {}, []
  def login():
    view = types.SimpleNamespace(client=ui.context.client, server=types.SimpleNamespace(shells=types.SimpleNamespace(ptys=set())))
    terminals.append(transfer_login.LoginTerminal(view, "Log in from daint to jureca", "A terminal on daint", ["sh", "-c", "sleep 30"]))
  asks = { # (each opens its dialog)
    "Pause": lambda: scriptview.confirm(*TL.pause_question(t, "daint"), color="warning"),
    "Delete": lambda: scriptview.confirm(*TL.delete_question(t)),
    "Establish connection": login,
  }
  shows = {"Copy as a command (by hand)": lambda: clipboard.copy_text("rsync -a a b", "the command", parent=box["it"])} # (read only)
  def root():
    box["it"] = ui.column()
    for label, opens in {**asks, **shows}.items():
      ui.button(label, on_click=opens)
  async def run():
    async with user_simulation(root) as user:
      await user.open("/")
      user.javascript_rules[re.compile(r".*navigator\.clipboard", re.S)] = lambda m: False # (a page not served over https)
      opened = {}
      for label in {**asks, **shows}:
        before = dialogs(user)
        await click(user, label)
        new = [d for d in dialogs(user) if d.value and d not in before]
        opened[label] = new[0] if len(new) == 1 else None
      for label in asks:
        dialog = opened[label]
        check(f"{label}: its dialog opens", dialog is not None)
        if dialog is None:
          continue
        check(f"{label}: a click beside it does not close it", dialog.props.get(KEEP) is True, dialog.props)
        closes = [b.text for b in dialog.descendants() if isinstance(b, ui.button)]
        check(f"{label}: …with a button that closes it without doing it", "No" in closes or "Close" in closes, closes)
      for label in ("Pause", "Delete"):
        dialog = opened[label]
        check(f"{label}: Esc closes it (as the terminal's question)", dialog is not None and "persistent" not in dialog.props
              and "no-esc-dismiss" not in dialog.props, dialog and dialog.props)
      dialog = opened["Establish connection"]
      check("Establish connection: Esc does not close it either (it goes to the terminal): only Again and Close are its buttons",
            dialog is not None and dialog.props.get("persistent") is True and dialog.props.get("no-esc-dismiss") is True
            and [b.text for b in dialog.descendants() if isinstance(b, ui.button)] == ["Again", "Close"], dialog and dialog.props)
      for label in shows:
        dialog = opened[label]
        check(f"{label}: its dialog opens", dialog is not None)
        check(f"{label} (read only): a click beside it closes it", dialog is not None and KEEP not in dialog.props
              and "persistent" not in dialog.props, dialog and dialog.props)
      for terminal in terminals: # (the login that runs ends with its dialog)
        terminal.close()
      await asyncio.sleep(0.2)
      check("the login's command ends with its dialog", all(x.pty.fd is None for x in terminals))
      for terminal in terminals:
        terminal.pty.reap()
  asyncio.run(run())
