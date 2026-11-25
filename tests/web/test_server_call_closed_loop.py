"""WebServer.call (a coroutine to NiceGUI's loop, from another thread) when that loop is closed or gone: the same error
as before, without a "coroutine … was never awaited" RuntimeWarning (the caller's coroutine was not scheduled)"""
import asyncio
import gc
import warnings

import pytest

from nicekit import FakeCore, TABS

pytest.importorskip("nicegui")


@pytest.mark.parametrize("closed", [True, False], ids=["closed", "none"])
def test_nicegui_loop_closed(check, monkeypatch, closed):
  from nicegui import core
  from slurp.web.server import WebServer
  loop = None
  if closed:
    loop = asyncio.new_event_loop()
    loop.close()
  monkeypatch.setattr(core, "loop", loop)
  server, ran, errors = WebServer(FakeCore(TABS)), [], []
  async def work():
    ran.append(1)
  with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    try:
      server.call(work(), 1)
    except Exception as e:
      errors.append(type(e)) # (not the error: its traceback would keep the coroutine)
    gc.collect() # (an unawaited coroutine warns when it is collected)
  unawaited = [str(w.message) for w in caught if issubclass(w.category, RuntimeWarning)]
  expected = RuntimeError if closed else AttributeError
  check("the error as before", errors == [expected], errors)
  check("no RuntimeWarning", unawaited == [], unawaited)
  check("not run", ran == [], ran)
