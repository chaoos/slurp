"""The dialogs a page has open in a tab's panel when another view closes the tab (NiceGUI's simulated browser, the
app's own tab commands over the stand-in app): Notes…, Categorize…, Cancel job, Restart job of a job's view, the
picker of its progress file. They are made in the panel and go with it, as closed without an answer, as the dialogs
the page opens of a tab (web/tabs.py's closes_with_tab): the page hears who closed the tab and nothing more; a click
of theirs that comes after does nothing, raises nothing, and nothing is done to another tab."""
import logging
from datetime import datetime

import pytest

from endpointkit import dialogs
from tabskit import notes, opened, until, with_tabs
from test_actions import button, job, no_loads, open_job  # noqa: F401 (no_loads: a fixture)
from test_tabsbar import errors

pytest.importorskip("nicegui")

ASKED = ("change_categories", "cancel", "restart", "set_progress_file")


@pytest.mark.parametrize("what", ["Notes…", "Categorize…", "Cancel job", "Restart job", "Progress file…"])
def test_a_dialog_of_the_panel_goes_with_its_tab(check, core, no_loads, monkeypatch, caplog, what):  # noqa: F811
  from nicegui import ui
  from nicekit import emit
  from slurp import jobactions
  from slurp.cluster.categories import Store
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  monkeypatch.setattr(jobactions, "restart_options", lambda job, args: (None, "not an array task", {"env": {}, "script": "#!/bin/sh\n", "script_arg": 1}))
  local, daint, jureca = with_tabs(core)
  done = job("9001")
  done.rec.update(StdOut="/w/slurm-9001.out", StdErr="/w/slurm-9001.err")
  local.jobs = {"9001": done}
  local.loaded, local.updated = True, datetime(2026, 11, 16, 10, 30)
  local.categories = Store("lab")
  core.rows[0] = dict(core.rows[0], in_tui=True)
  async def scenario(user, server):
    view = await opened(user, server, core)
    await user.should_see("1 queued")
    await open_job(user, "9001")
    emit(button(user, what), "click", {})
    await until(core, lambda: len(dialogs(user)) == 1, 3)
    opened_dialog = dialogs(user)[0] if dialogs(user) else None
    check(f"{what} of the job's view of the local tab: its dialog open", opened_dialog is not None, len(dialogs(user)))
    inner = [b for b in opened_dialog.descendants() if isinstance(b, ui.button)] if opened_dialog is not None else []
    count = len(notes(user))
    await core.tab_close(10, by="w2")
    ok = await until(core, lambda: 10 not in view.rows and not dialogs(user), 3)
    check("the tab closed by another view: the dialog went with its panel, as closed without an answer; the page shows another tab", ok
          and opened_dialog.is_deleted and view.shown == 11, (len(dialogs(user)), view.shown))
    check("…the page hears who closed the tab, and nothing more", notes(user)[count:] == ["tab Local closed from a browser (through web link w2)"], notes(user)[count:])
    for b in inner: # (clicks of the dialog that come after: nothing is done, of this tab or another)
      emit(b, "click", {})
    await until(core, lambda: False, 0.3)
    check("…a click of it that comes after does nothing", not [c for c in core.calls if c[0] in ASKED] and not dialogs(user), [c for c in core.calls if c[0] in ASKED])
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)
