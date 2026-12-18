"""+ and ✕ of the header's tabs in the web UI in a real browser (Playwright: Chromium on every run, all of --browser
chromium --browser firefox --browser webkit before a release), through the session holder, against the lab: a tab
added and closed from a browser while slurp's terminal shows it, a second browser following. See
web_tabsbar_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_tabsbar_scenarios as wtb # noqa: E402


def test_web_tabsbar(ui, check, browser_name):
  wtb.BROWSER = browser_name
  ui(wtb.t_web_tabsbar, check)
