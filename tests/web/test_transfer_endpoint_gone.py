"""Connect on the card of a transfer whose endpoint was deleted, in the web UI: said, as the terminal says it (the
click did nothing)"""
import pytest

from nicekit import emit
from transferkit import text_of, to_transfers, until, with_tabs

pytest.importorskip("nicegui")

from slurp.transfer import model as M  # noqa: E402


def test_connect_of_a_deleted_endpoint_says_so(check, core, monkeypatch):
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  m = core.manager
  t = M.Transfer(M.new_id(), "to the cloud", {"endpoint": "local", "tab": M.tab_ref(local), "paths": ["/x"]},
                 {"endpoint": "gone", "name": "cloud", "path": "/in"}, route="rclone-here")
  m.add(t)
  monkeypatch.setattr(m, "ensure_tested", lambda e: None)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    panel.open_transfer(t.id)
    await until(core, lambda: (panel.entry(t.id) or {}).get("details") is not None)
    view = panel.views[f"transfer {t.id}"][2]
    view.refresh()
    text, _, button = view.cards["dst"]
    check("the card of an end whose endpoint was deleted: said, with a button", "this endpoint was deleted" in text_of(text) and button.visible, text_of(text))
    emit(button, "click", {})
    ok = await until(core, lambda: user.notify.contains("this endpoint was deleted"), 3)
    check("its button: this browser is told that it was deleted", ok, user.notify.messages)
  simulate(core, scenario)
