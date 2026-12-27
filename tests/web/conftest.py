"""Tests of the web UI (slurp/web, NiceGUI), no cluster and no Textual: its pages in NiceGUI's simulated browser (User:
no JavaScript, no sockets), and the session holder in front of the real web UI (NiceGUI on its thread, its socket),
with requests as a browser makes them. Each module skips itself without nicegui (pip install -e ".[all,dev]").

The browser end to end (JavaScript, the holder's proxy with real tokens and tickets, against the lab):
tests/e2e/test_web_*.py, with Playwright."""

import sys

import pytest

from nicekit import FakeCore, TABS


FIRST = {} # the first copy of each of slurp's modules in this run: the one every test is to find


def slurps_own():
  """slurp's modules as the run first had them: those that went (or were imported anew) back, and one imported
  meanwhile is its package's again (it was imported onto a second copy of the package)"""
  for name, module in list(sys.modules.items()):
    if name == "slurp" or name.startswith("slurp."):
      FIRST.setdefault(name, module)
  for name, module in FIRST.items():
    if sys.modules.get(name) is not module:
      sys.modules[name] = module
  for name, module in FIRST.items():
    parent, _, child = name.rpartition(".")
    if parent in FIRST and not hasattr(FIRST[parent], child):
      setattr(FIRST[parent], child, module)


@pytest.fixture(autouse=True)
def keep_modules():
  """NiceGUI's simulated user drops the modules of the page functions (slurp.web.pages, and with it slurp) from
  sys.modules after a test: they go back, else slurp is imported anew with a second copy of its state. Also before
  each test: when that dropping came after the last test's end, the next test's own copy of sys.modules had no
  slurp: imported anew, it stayed (CI: module 'slurp' has no attribute 'web' in the tests after)"""
  slurps_own()
  saved = dict(sys.modules)
  yield
  for name, module in saved.items():
    if sys.modules.get(name) is not module:
      sys.modules[name] = module
  slurps_own()


@pytest.fixture(autouse=True)
def no_system_tailscale(monkeypatch):
  """The machine's own Tailscale is not asked (what its links say does not depend on it): as if it were not
  installed, unless a test sets "tailscale" in the config (tests/fake_tailscale.py)"""
  import shutil
  from slurp.links import tailscale
  which = shutil.which
  monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "tailscale" else which(name, *a, **k))
  monkeypatch.setattr(tailscale, "MAC_APP", "/nonexistent/Tailscale")


@pytest.fixture(autouse=True)
def no_script_answers(monkeypatch, keep_modules):
  """The simulated browser runs no script: a terminal in a dialog is not waited for long to say its size (it has the one
  it is made for then: web/termkeys.py)"""
  from slurp.web import termkeys
  monkeypatch.setattr(termkeys, "SIZE_WAIT", 0.05)


@pytest.fixture
def core():
  return FakeCore(TABS)
