"""The web UI's command to Textual's loop (WebCore.call) when that loop closed just before (slurp ends): the same error
as before, without a "coroutine … was never awaited" RuntimeWarning (its coroutine was made, then not scheduled)"""
import asyncio
import gc
import warnings

from slurp.ui.webui import WebCore


class App:
  clusters = ()


def test_textuals_loop_closed_meanwhile(check):
  textual = asyncio.new_event_loop()
  textual.close()
  textual.is_closed = lambda: False # (closed after call() looked: as the app ends at that moment)
  core = WebCore(App())
  core.loop = textual
  ran, errors = [], []
  async def nicegui():
    try:
      await core.call(lambda: ran.append(1))
    except Exception as e:
      errors.append((type(e), str(e))) # (not the error: its traceback would keep the coroutine)
  with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    asyncio.run(nicegui())
    gc.collect() # (an unawaited coroutine warns when it is collected)
  del textual.is_closed # (as it is again: closed)
  unawaited = [str(w.message) for w in caught if issubclass(w.category, RuntimeWarning)]
  check("the error as before", errors == [(RuntimeError, "Event loop is closed")], errors)
  check("no RuntimeWarning", unawaited == [], unawaited)
  check("not run", ran == [], ran)
