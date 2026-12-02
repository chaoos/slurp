"""M5 stage 4's documents in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium
--browser firefox --browser webkit before a release), through the session holder, against the lab: the guides and the
rule catalogue of the lab's tab from the ☰ menu, a rule's link, the search, About with the lab machine's host name, the
? of the job list. See web_documents_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

import web_documents_scenarios as wd # noqa: E402


def test_web_documents(ui, check, browser_name):
  wd.BROWSER = browser_name
  ui(wd.t_web_documents, check)
