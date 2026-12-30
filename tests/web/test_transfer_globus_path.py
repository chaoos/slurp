"""A path of a Globus collection in a transfer's subtab of the web UI: its folder opens in Globus's web app, in a new
tab of the browser that cannot get at slurp's page (no window.opener, no referrer: the page's address)"""
import pytest

from transferkit import to_transfers, until, with_tabs

pytest.importorskip("nicegui")

from slurp.transfer import endpoints as E, model as M  # noqa: E402


def test_a_folder_at_globus_opens_without_an_opener(check, core, monkeypatch):
  from nicegui import ui
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  m = core.manager
  m.endpoint_store.add(E.EndpointDef("g1", "CSCS", "globus", {"collection": "c0ffee"}))
  m.endpoint_store.add(E.EndpointDef("g2", "JSC", "globus", {"collection": "beef"}))
  t = M.Transfer(M.new_id(), "by Globus", {"endpoint": "g1", "name": "CSCS", "paths": ["/data/run 1/out.h5"]},
                 {"endpoint": "g2", "name": "JSC", "path": "/in"}, route="globus", runs_on="globus")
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
    path = view.cards["src"][1].default_slot.children[0]
    url = "https://app.globus.org/file-manager?origin_id=c0ffee&origin_path=/data/run%201"
    check("a path of a Globus collection: a link to its folder in Globus's web app, in a new tab (the browser opens it: slurp's answer would open a "
          "popup)", isinstance(path, ui.link) and path.text == "/data/run 1/out.h5" and path._props["href"] == url and path._props["target"] == "_blank"
          and not path._event_listeners, (path.tag, dict(path._props)))
    check("…which gets neither at this page nor its address (noopener, noreferrer)", path._props["rel"] == "noopener noreferrer", dict(path._props))
  simulate(core, scenario)
