"""Options in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser
firefox --browser webkit before a release), through the session holder, against the lab: Options from the ☰ menu, the
terminal's look shown as the terminal's, the progress warning as typed, the browser shells' minutes and a muted rule
saved into slurp's config, said in slurp's terminal. See web_options_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_options_scenarios as wop # noqa: E402


def test_web_options(ui, check, browser_name):
  wop.BROWSER = browser_name
  ui(wop.t_web_options, check)
