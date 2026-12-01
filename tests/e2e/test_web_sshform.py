"""The SSH form of the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser
firefox --browser webkit before a release), through the session holder, against the lab's sshd: a tab added from the
browser with full settings, checked in a terminal of the page (the passphrase typed there), logged in in the browser;
its settings changed and saved; a refused save. See web_sshform_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_sshform_scenarios as wsf # noqa: E402


def test_web_sshform(ui, check, browser_name):
  wsf.BROWSER = browser_name
  ui(wsf.t_web_sshform, check)
