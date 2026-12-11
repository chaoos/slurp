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


@pytest.fixture(autouse=True)
def no_system_tailscale(monkeypatch):
  """The machine's own Tailscale is not asked (what its links say does not depend on it): as if it were not
  installed, unless a test sets "tailscale" in the config (tests/fake_tailscale.py)"""
  import shutil
  from slurp.links import tailscale
  which = shutil.which
  monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "tailscale" else which(name, *a, **k))
  monkeypatch.setattr(tailscale, "MAC_APP", "/nonexistent/Tailscale")


@pytest.fixture
def core():
  return FakeCore(TABS)
