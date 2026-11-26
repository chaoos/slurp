"""The transfer wizard of the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab. See
web_wizard_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_wizard_scenarios as wws # noqa: E402


def test_web_wizard(ui, check, browser_name):
  wws.BROWSER = browser_name
  ui(wws.t_web_wizard, check)
