"""The links of the web UI as one user's way through them, in a real browser (Playwright: Chromium on every run, all
of --browser chromium --browser firefox --browser webkit before a release), through the session holder, against the
lab. See web_links_flow_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_links_flow_scenarios as wlf # noqa: E402


def test_web_links_flow(ui, check, browser_name):
  wlf.BROWSER = browser_name
  ui(wlf.t_web_links_flow, check)
