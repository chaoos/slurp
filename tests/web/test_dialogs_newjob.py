"""Which dialogs of the job wizard a click beside them closes (NiceGUI's simulated browser: the props Quasar's QDialog
gets; as test_dialogs.py): New job script and Interactive job ask (their fields), so they close only by their buttons
and Esc, and what was typed stays."""
import pytest

from endpointkit import button, dialogs, top, type_in
from tabskit import opened, until
from test_interactive_job_page import open_form as open_interactive, slurm, tabs  # noqa: F401 (slurm: a fixture)
from test_newscript_page import cluster_side, open_form as open_new_script  # noqa: F401 (cluster_side: a fixture)

pytest.importorskip("nicegui")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


@pytest.mark.parametrize("which", ["New job script", "Interactive job"])
def test_the_dialogs_ask(check, core, cluster_side, slurm, which):  # noqa: F811
  from test_pages import simulate
  tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    form = await (open_new_script(user, core, view, 11) if which == "New job script" else open_interactive(user, core, view, 11))
    if isinstance(form, tuple):
      form = form[1]
    dialog = top(user)
    check(f"{which}: a click beside it does not close it (its buttons and Esc do)", dialog is not None and dialog.props.get(KEEP) is True
          and "persistent" not in dialog.props and "no-esc-dismiss" not in dialog.props, dialog and dialog.props)
    check("…with a button that closes it without an answer", button(dialog, "Cancel") is not None)
    type_in(form.name, "typed")
    check("…what was typed stays while it is open", top(user) is dialog and form.name.value == "typed")
    dialog.value = False # (Esc: QDialog's model value)
    check("Esc closes it", await until(core, lambda: not dialogs(user) and dialog.is_deleted, 2))
  simulate(core, scenario)
