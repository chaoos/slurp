"""The web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser firefox
--browser webkit before a release), against the lab: a session holder, the app logged in to the lab, web links through
the lab's relay with the user's ssh -L. See web_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_scenarios as ws # noqa: E402


def test_web_link(ui, check, browser_name):
  ws.BROWSER = browser_name
  ui(ws.t_web_link, check)


def test_web_cloudflare_link(ui, check, browser_name):
  if browser_name == "webkit":
    pytest.skip("WebKit cannot find a host name at this machine (the lab's stand-in for Cloudflare's address)")
  ws.BROWSER = browser_name
  ui(ws.t_web_cloudflare_link, check)
