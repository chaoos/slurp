"""The rules of the categories in the web UI in a real browser (Playwright: Chromium on every run, all of --browser
chromium --browser firefox --browser webkit before a release), through the session holder, against the lab: a rule
made in the page, Apply now puts the lab's matching jobs in, the categories' file on the cluster each time. See
web_category_rules_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_category_rules_scenarios as wcr # noqa: E402


def test_web_category_rules(ui, check, browser_name):
  wcr.BROWSER = browser_name
  ui(wcr.t_web_category_rules, check)
