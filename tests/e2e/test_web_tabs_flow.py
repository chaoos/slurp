"""A tab's whole course in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab: added with the SSH
form, logged in in the page, its connection window, its SSH settings saved, Disconnect, Reconnect, closed from a second
browser. See web_tabs_flow_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_tabs_flow_scenarios as wtf # noqa: E402


def test_web_tabs_flow(ui, check, browser_name):
  wtf.BROWSER = browser_name
  ui(wtf.t_web_tabs_flow, check)
