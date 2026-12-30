"""The web UI at a phone's size, view by view, in a real browser (Playwright: Chromium on every run, all of --browser
chromium --browser firefox --browser webkit before a release), through the session holder, against the lab: the page not
wider than the screen, a low header, tabs a finger does not close by accident, dialogs whose buttons stay in reach, words
that are whole; each upright and held sideways. See web_phone_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")
pytest.importorskip("h5py")

import web_phone_scenarios as wph # noqa: E402


def test_web_phone_jobs(ui, check, browser_name):
  wph.BROWSER = browser_name
  ui(wph.t_web_phone_jobs, check)


def test_web_phone_documents(ui, check, browser_name):
  wph.BROWSER = browser_name
  ui(wph.t_web_phone_documents, check)


def test_web_phone_transfers(ui, check, browser_name):
  wph.BROWSER = browser_name
  ui(wph.t_web_phone_transfers, check)
