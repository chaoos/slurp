"""The list of links and the drive of the web UI in a real browser (Playwright: Chromium on every run, all of
--browser chromium --browser firefox --browser webkit before a release), through the session holder, against the lab.
See web_link_list_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_link_list_scenarios as wls # noqa: E402


def test_web_link_list(ui, check, browser_name):
  wls.BROWSER = browser_name
  ui(wls.t_web_link_list, check)
