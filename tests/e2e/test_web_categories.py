"""The categories window in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab. See
web_categories_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_categories_scenarios as wcs # noqa: E402


def test_web_categories(ui, check, browser_name):
  wcs.BROWSER = browser_name
  ui(wcs.t_web_categories, check)
