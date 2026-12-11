"""An HDF5 file in the web UI in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser
firefox --browser webkit before a release), through the session holder, against the lab: the tree, a dataset paged,
notes.md, an external link, the files closed with their subtabs. See web_h5_scenarios.py."""
import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")
pytest.importorskip("h5py")

import web_h5_scenarios as wh5 # noqa: E402


def test_web_h5(ui, check, browser_name):
  wh5.BROWSER = browser_name
  ui(wh5.t_web_h5, check)
