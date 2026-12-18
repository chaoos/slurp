"""M5 stage 2 in one course in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab: the menu, the
categories window, a rule, Options, a second browser. See web_stage2_flow_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_stage2_flow_scenarios as wsf # noqa: E402


def test_web_stage2_flow(ui, check, browser_name):
  wsf.BROWSER = browser_name
  ui(wsf.t_web_stage2_flow, check)
