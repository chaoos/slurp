"""The endpoints of the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab. See
web_endpoints_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_endpoints_scenarios as wes # noqa: E402


def test_web_endpoints(ui, check, browser_name):
  wes.BROWSER = browser_name
  ui(wes.t_web_endpoints, check)
