"""The setup of a link in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab: a shell link made
in the browser and used by a real ssh, a web link made in the browser and opened with its own token. See
web_link_setup_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_link_setup_scenarios as wls # noqa: E402


def test_web_link_setup(ui, check, browser_name):
  wls.BROWSER = browser_name
  ui(wls.t_web_link_setup, check)
