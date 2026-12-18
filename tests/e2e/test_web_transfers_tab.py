"""The Transfers tab of the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab. See
web_transfers_tab_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_transfers_tab_scenarios as wts # noqa: E402


def test_web_transfers_tab(ui, check, browser_name):
  wts.BROWSER = browser_name
  ui(wts.t_web_transfers_tab, check)
