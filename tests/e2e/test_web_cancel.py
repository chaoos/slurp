"""Cancelling in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser
firefox --browser webkit before a release), through the session holder, against the lab. See web_cancel_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_cancel_scenarios as ws # noqa: E402


def test_web_cancel(ui, check, browser_name):
  ws.BROWSER = browser_name
  ui(ws.t_web_cancel, check)
