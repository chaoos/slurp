"""Tests of the web UI (slurp/web, NiceGUI), no cluster and no Textual: its pages in NiceGUI's simulated browser (User:
no JavaScript, no sockets), and the session holder in front of the real web UI (NiceGUI on its thread, its socket),
with requests as a browser makes them. Each module skips itself without nicegui (pip install -e ".[all,dev]").

The browser end to end (JavaScript, the holder's proxy with real tokens and tickets, against the lab):
tests/e2e/test_web_*.py, with Playwright."""

import sys

import pytest

from nicekit import FakeCore, TABS


@pytest.fixture(autouse=True)
def keep_modules():
  """NiceGUI's simulated user drops the modules of the page functions (slurp.web.pages, and with it slurp) from
  sys.modules after a test: they go back, else slurp is imported anew with a second copy of its state"""
  saved = dict(sys.modules)
  yield
  for name, module in saved.items():
    if sys.modules.get(name) is not module:
      sys.modules[name] = module


@pytest.fixture
def core():
  return FakeCore(TABS)
