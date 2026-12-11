"""The transfers of the web UI from end to end in a real browser (Playwright: Chromium on every run, all of --browser
chromium --browser firefox --browser webkit before a release), through the session holder, against the lab: the
endpoints, New transfer in the wizard, its view, Run now, its runs, Edit…, the list, Delete, on one page. See
web_transfers_flow_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_transfers_flow_scenarios as wfs # noqa: E402


def test_web_transfers_flow(ui, check, browser_name):
  wfs.BROWSER = browser_name
  ui(wfs.t_web_transfers_flow, check)
