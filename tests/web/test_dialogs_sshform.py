"""Which of the SSH form's dialogs a click beside them closes (NiceGUI's simulated browser: the props Quasar's QDialog
gets; as test_dialogs.py): the form of a new tab and of a tab's settings, the chooser of a site's cluster and Browse…
ask, so they close only by their buttons and Esc, and what was typed stays; the check's dialog only by its buttons (Esc
is its terminal's)."""
import pytest

from endpointkit import button, click, closed, dialogs, field, opened, top, type_in
from tabskit import ssh_home, until, with_tabs
from tabskit import opened as page
from test_sshform_check import checks  # noqa: F401 (a fixture)
from test_sshform_page import labels, start
from test_transfer_login import simulate, written  # noqa: F401 (written: a fixture)

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_the_ssh_forms_dialogs(check, core, monkeypatch, tmp_path, written, checks):  # noqa: F811
  from slurp.web import sshform
  checks[1].append("echo asks; sleep 30")
  ssh_home(tmp_path, monkeypatch)
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    def asks(what, dialog):
      check(f"{what}: a click beside it does not close it (its buttons and Esc do)", dialog.props.get(KEEP) is True and "persistent" not in dialog.props
            and "no-esc-dismiss" not in dialog.props, dialog.props)
      check(f"{what}: …with a button that closes it without an answer", button(dialog, "Cancel") is not None, labels(dialog))
    task = start(view, sshform.edit_settings, 11)
    form = await opened(user, core)
    asks("the SSH settings of a tab", form)
    click(button(form, "Cancel"))
    check("…Cancel: closed, nothing saved", await task is False and dialogs(user) == [])
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    asks("the form of a new tab", form)
    type_in(field(form, "SSH destination"), "eiger")
    for opens, what in (("Choose…", "the chooser of a site's cluster"), ("Browse…", "Browse…")):
      click(button(form, opens))
      dialog = await opened(user, core, 2)
      asks(what, dialog)
      click(button(dialog, "Cancel"))
      await closed(user, core, 1)
      check(f"{what}: its Cancel closes it alone: the form is still there, with what was typed", top(user) is form and field(form, "SSH destination").value == "eiger")
    click(button(form, "Test"))
    await until(core, lambda: len(dialogs(user)) == 2 and any(p.running for p in server.shells.ptys), 5)
    dialog = top(user)
    running = [p for p in server.shells.ptys if p.running] # (the check's: once ended it leaves the set)
    check("the check: neither a click beside it nor Esc closes it (Esc goes to its terminal): only Again and Close are its buttons",
          dialog.props.get("persistent") is True and dialog.props.get(KEEP) is True and dialog.props.get("no-esc-dismiss") is True and labels(dialog) == ["Again", "Close"],
          dialog.props)
    click(button(dialog, "Close"))
    await closed(user, core, 1)
    check("…its Close closes it alone: the form is still there, with what was typed", top(user) is form and field(form, "SSH destination").value == "eiger")
    await until(core, lambda: all(p.done for p in running), 5)
    check("…the check's command ran, and ended with its dialog", len(running) == 1 and all(p.done for p in running), running)
    click(button(form, "Cancel"))
    check("the form's Cancel: no tab", await task is None and dialogs(user) == [] and len(core.rows) == 3)
  simulate(core, scenario)
