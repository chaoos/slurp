"""The web UI in a real browser (Playwright: --browser), against the lab: a tab connected from the browser, its login
typed there, its job list; two browsers and the TUI on three tabs at once. See web_login_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_login_scenarios as wl # noqa: E402


def test_web_login_and_views(ui, check, browser_name):
  wl.BROWSER = browser_name
  ui(wl.t_web_login_and_views, check)
