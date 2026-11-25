"""Files and directories in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab. See
web_files_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_files_scenarios as wfs # noqa: E402


def test_web_files(ui, check, browser_name):
  wfs.BROWSER = browser_name
  ui(wfs.t_web_files, check)
