"""The pager and the Markdown view of the web UI in a real browser (Playwright: Chromium on every run, all of --browser
chromium --browser firefox --browser webkit before a release), through the session holder, against the lab. See
web_pager_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_pager_scenarios as wps # noqa: E402


def test_web_pager(ui, check, browser_name):
  wps.BROWSER = browser_name
  ui(wps.t_web_pager, check)
