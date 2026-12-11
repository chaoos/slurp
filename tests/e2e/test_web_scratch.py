"""M5 stage 4 in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser
firefox --browser webkit before a release), through the session holder, against the lab: Quota and Old files in
scratch from the ☰ menu, the scratch search in two browsers (Abort, Touch). See web_scratch_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_scratch_scenarios as wsc # noqa: E402


def test_web_scratch(ui, check, browser_name):
  wsc.BROWSER = browser_name
  ui(wsc.t_web_scratch, check)
