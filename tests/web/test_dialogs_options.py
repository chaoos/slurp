"""Which dialogs of Options a click beside them closes (NiceGUI's simulated browser: the props Quasar's QDialog gets; as
test_dialogs.py): Options asks (its fields), so it closes only by its buttons and Esc, and what was typed stays."""
import pytest

from categorykit import opened, until, with_categories
from endpointkit import button, click, dialogs, top, type_in
from test_options_page import open_dialog

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_the_options_dialog(check, core):
  from test_pages import simulate
  with_categories(core)
  async def scenario(user, server):
    await opened(user, server, core)
    d = await open_dialog(user, core)
    dialog = top(user)
    check("Options: a click beside it does not close it (its buttons and Esc do)", dialog.props.get(KEEP) is True and "persistent" not in dialog.props
          and "no-esc-dismiss" not in dialog.props, dialog.props)
    check("…with a button that closes it without an answer", button(dialog, "Cancel") is not None)
    type_in(d.fields["link_relay"], "pinggy")
    check("…what was typed stays while it is open", top(user) is dialog and d.fields["link_relay"].value == "pinggy")
    click(button(dialog, "Cancel"))
    check("Cancel closes it", await until(core, lambda: not dialogs(user), 2))
  simulate(core, scenario)
