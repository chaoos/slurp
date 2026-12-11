"""Which dialogs of the overview's part a click beside them closes (NiceGUI's simulated browser: the props Quasar's
QDialog gets; as test_dialogs.py): Health and Quota only show (the terminal's windows), so a click beside them closes
them too, and Esc; Close closes them."""
import pytest

from categorykit import choose, opened, until
from endpointkit import button, dialogs, top
from overviewkit import with_tabs

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


@pytest.mark.parametrize("which", ["cluster_info", "quota"])
def test_the_dialogs_only_show(check, core, which):
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    choose(user, which)
    await until(core, lambda: dialogs(user), 2)
    dialog = top(user)
    check(f"{which}: a click beside it closes it (it only shows)", dialog is not None and KEEP not in dialog.props
          and "persistent" not in dialog.props and "no-esc-dismiss" not in dialog.props, dialog and dialog.props)
    check("…with Close", button(dialog, "Close") is not None)
    dialog.value = False # (a click beside it, Esc: QDialog's model value)
    check("…it closes", await until(core, lambda: not dialogs(user) and dialog.is_deleted, 2))
  simulate(core, scenario)
