"""Which dialogs a click beside them closes (NiceGUI's simulated browser: the props Quasar's QDialog gets): those that
ask (something typed or picked in them) close only by their buttons and Esc, as the TUI's windows, and what was typed
stays; read-only ones close also by a click beside them. (The browser's side: tests/e2e/web_cancel_scenarios.py.)"""
import asyncio
from types import SimpleNamespace

import pytest

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_dialogs_that_ask_stay_open_on_a_click_beside(check):
  from nicegui import context, ui
  from nicegui.testing.user_simulation import user_simulation
  from slurp import cancel as texts
  from slurp.cluster.categories import Store
  from slurp.web import cancel, filepick, job_actions, shells, termkeys
  from slurp.web import help
  from slurp.web.job_diagnostics import DiagnosticsSection
  job = SimpleNamespace(jid="9001", stdout_path=lambda: "/w/slurm-9001.out")
  box = {}
  asks = { # (each opens its dialog)
    "Notes…": lambda: job_actions.notes_dialog("9001", "## Run 1\n"),
    "Categorize…": lambda: job_actions.categorize_dialog(Store("lab"), ["9001"], "job 9001"),
    "Restart job": lambda: job_actions.restart_dialog("9001", ["sbatch", "job1.sh"], None, "Retry array IDs",
                                                      {"env": {}, "script": None, "script_arg": None}),
    "Run array": lambda: job_actions.run_array_dialog("9000", ["sbatch", "--array=0-3", "a.sh"], {}, [0, 1, 2, 3]),
    "Cancel job": lambda: cancel.CancelDialog("Cancel job 9001?", "It is running.", "Cancel job").ask(),
    "Progress file…": lambda: filepick.pick_file(picker_panel(), "The progress file of job 9001", "/w"), # (the file picker)
    "Shell…": lambda: shells.ask_where("Shell on job 9001", ["nid001", "nid002"]),
    "Paste into the terminal": lambda: termkeys.paste_dialog(SimpleNamespace(id=1, client=context.client)),
    "Runtime diagnostics…": lambda: DiagnosticsSection.choose_node(SimpleNamespace(box=box["it"]), job, ["nid001", "nid002"]),
  }
  shows = { # (read only)
    "Copy the screen (by hand)": lambda: shells.text_dialog("Copy the screen of the terminal", "$ ls", "select it", box["it"]),
    "Array help": lambda: help.open_help("ArrayScreen"), # (the ? of every view: web/help.py)
  }
  def root():
    box["it"] = ui.column()
    for label, opens in {**asks, **shows}.items():
      ui.button(label, on_click=opens)
  async def run():
    async with user_simulation(root) as user:
      await user.open("/")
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
        check(f"{label}: a click beside it does not close it (its buttons and Esc do)", dialog.props.get(KEEP) is True, dialog.props)
        closes = [b.text for b in dialog.descendants() if isinstance(b, ui.button)]
        check(f"{label}: …with a button that closes it without an answer", "Cancel" in closes or texts.BACK in closes, closes)
      for label in shows:
        dialog = opened[label]
        check(f"{label}: its dialog opens", dialog is not None)
        check(f"{label} (read only): a click beside it closes it", dialog is not None and KEEP not in dialog.props
              and "persistent" not in dialog.props, dialog and dialog.props)
  asyncio.run(run())


def picker_panel():
  """A local tab's panel, as the file picker needs it"""
  from nicegui import context
  from slurp.state import ClusterState
  core = SimpleNamespace(cluster=lambda uid: ClusterState("Local"))
  return SimpleNamespace(uid=10, view=SimpleNamespace(core=core, client=context.client))


def dialogs(user):
  """The page's dialogs (open or not)"""
  from nicegui import ui
  try:
    return set(user.find(ui.dialog).elements)
  except AssertionError: # (none)
    return set()


async def click(user, label):
  """A click on the page's button with the label, then a moment for its dialog to open"""
  from nicegui import ui
  from nicekit import emit
  emit([b for b in user.find(ui.button).elements if b.text == label][0], "click", {})
  await asyncio.sleep(0.1)
