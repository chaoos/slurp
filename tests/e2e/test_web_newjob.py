"""M5 stage 3 in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser
firefox --browser webkit before a release), through the session holder, against the lab: New job script (Create, the
script view, Test, Submit) and Interactive job from the ☰ menu. See web_newjob_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_newjob_scenarios as wnj # noqa: E402


def test_web_newjob(ui, check, browser_name):
  wnj.BROWSER = browser_name
  ui(wnj.t_web_newjob, check)
