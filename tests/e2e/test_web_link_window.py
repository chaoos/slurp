"""A link's window of the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab. See
web_link_window_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_link_window_scenarios as wlw # noqa: E402


def test_web_link_window(ui, check, browser_name):
  wlw.BROWSER = browser_name
  ui(wlw.t_web_link_window, check)
