"""A job script in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser
firefox --browser webkit before a release), through the session holder, against the lab. See web_script_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_script_scenarios as ws # noqa: E402


def test_web_script(ui, check, browser_name):
  ws.BROWSER = browser_name
  ui(ws.t_web_script, check)
