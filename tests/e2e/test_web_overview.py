"""M5 stage 4's overview, Health and Quota in the web UI in a real browser (Playwright: Chromium on every run, all of
--browser chromium --browser firefox --browser webkit before a release), through the session holder, against the lab.
See web_overview_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_overview_scenarios as wov # noqa: E402


def test_web_overview(ui, check, browser_name):
  wov.BROWSER = browser_name
  ui(wov.t_web_overview, check)
