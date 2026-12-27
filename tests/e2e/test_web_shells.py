"""A browser's own shells in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser
firefox --browser webkit before a release), against the lab: the shell in the page's terminal, a reload of the same
browser tab gets it back, its web link's end ends it; and one by finger, at a phone's size. See web_shells_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_shells_scenarios as wss # noqa: E402


def test_web_shell(ui, check, browser_name):
  wss.BROWSER = browser_name
  ui(wss.t_web_shell, check)


def test_web_shell_on_a_phone(ui, check, browser_name):
  wss.BROWSER = browser_name
  ui(wss.t_web_shell_on_a_phone, check)
