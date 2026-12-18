"""A transfer's subtab of the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab. See
web_transfer_view_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_transfer_view_scenarios as wtv # noqa: E402


def test_web_transfer_view(ui, check, browser_name):
  wtv.BROWSER = browser_name
  ui(wtv.t_web_transfer_view, check)
