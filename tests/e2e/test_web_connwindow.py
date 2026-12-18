"""The connection window of a tab in the web UI in a real browser (Playwright: Chromium on every run, all of --browser
chromium --browser firefox --browser webkit before a release), through the session holder, against the lab: the lab's
tab's window with its rows, Disconnect, Reconnect with the login typed in the page. See web_connwindow_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_connwindow_scenarios as wcw # noqa: E402


def test_web_connection_window(ui, check, browser_name):
  wcw.BROWSER = browser_name
  ui(wcw.t_web_connection_window, check)
