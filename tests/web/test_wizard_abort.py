"""What the app asks a tab for a wizard or its path picker (the count of the sources: minutes on a big folder, a
listing, your accounts, the places) stops when the wizard or the picker closes, and when its page goes: the command
its thread waits for is given up and killed (remote.run_with's abort), not left to its timeout"""
import time

import pytest

from transferkit import to_transfers, until, view_of
from wizardkit import button, click, enter, opened, tabs

pytest.importorskip("nicegui")

from slurp.cluster import remote  # noqa: E402


def waits(started, ended):
  """A stand-in for a tab's long work: a command that takes half a minute, as the tab's thread runs it"""
  def work(*a, **kw):
    started.append(time.monotonic())
    try:
      remote.run_cmd(["sleep", "30"])
      ended.append("by itself")
    except BaseException as e:
      ended.append(type(e).__name__)
      raise
    return {}
  return work


def test_the_count_stops_with_the_wizard(check, core, monkeypatch, tmp_path):
  from test_pages import simulate
  from slurp.transfer import plan as P
  tabs(core)
  started, ended = [], []
  monkeypatch.setattr(P, "count", waits(started, ended))
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await to_transfers(user, core)
    answers = []
    w = await opened(user, core, answers)
    enter(w.src_path, str(tmp_path))
    ok = await until(core, lambda: started)
    check("a source: the app counts it on its end", ok and not ended and not w.abort.is_set(), (started, ended))
    click(button(w.dialog, "Cancel"))
    ok = await until(core, lambda: ended, 3)
    check("the wizard closed: the count is stopped at once (its command killed), not left to end by itself", ok and ended == ["Cancelled"]
          and time.monotonic() - started[0] < 10 and answers == [None], (ended, answers))
    # ---- its page gone
    w = await opened(user, core, answers)
    enter(w.src_path, str(tmp_path))
    ok = await until(core, lambda: len(started) == 2)
    view_of(user).client.delete()
    ok = ok and await until(core, lambda: len(ended) == 2, 3)
    check("its page gone: stopped too", ok and ended == ["Cancelled", "Cancelled"], ended)
  simulate(core, scenario)


def test_a_listing_stops_with_the_picker(check, core, monkeypatch, tmp_path):
  from test_pages import simulate
  from test_pathpick import local_end, opened as picker_opened, press
  from slurp.cluster import listing as L
  tabs(core)
  started, ended = [], []
  monkeypatch.setattr(L, "listing", waits(started, ended))
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    end = await local_end(user, core)
    answers = []
    picker = await picker_opened(user, core, end, str(tmp_path), True, answers)
    ok = await until(core, lambda: started)
    check("the picker lists its folder", ok and not ended, (started, ended))
    handlers = len(picker.client.delete_handlers)
    press(picker, "Cancel")
    ok = await until(core, lambda: ended, 3)
    check("the picker closed: the listing is stopped", ok and ended == ["Cancelled"] and answers == [None], (ended, answers))
    check("…and the page no longer keeps the picker for its own end", len(picker.client.delete_handlers) == handlers - 1,
          (handlers, len(picker.client.delete_handlers)))
  simulate(core, scenario)
