"""The transfers' threads call into the app (Manager.from_thread) also as it ends: once its loop no longer runs, the call
is dropped, without a "coroutine … was never awaited" RuntimeWarning (Textual's call_from_thread made its coroutine,
then failed on the closed loop) and without an error"""
import asyncio
import gc
import threading
import warnings

from slurp.ui.app import Slurp


def test_from_thread_after_the_app_ended(check):
  app, ran, errors = Slurp(), [], []
  async def main():
    async with app.run_test(size=(120, 40)) as pilot:
      await pilot.pause(0.2)
  asyncio.run(main()) # (its loop closed now)
  def call():
    try:
      app.transfers.from_thread(lambda *a: ran.append(a), 1, 2)
    except BaseException as e:
      errors.append(e)
  with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    t = threading.Thread(target=call, daemon=True)
    t.start()
    t.join(5)
    gc.collect() # (an unawaited coroutine warns when it is collected)
  unawaited = [str(w.message) for w in caught if issubclass(w.category, RuntimeWarning)]
  check("it returned", not t.is_alive())
  check("no RuntimeWarning", unawaited == [], unawaited)
  check("nothing raised", errors == [], errors)
  check("not run", ran == [], ran)

def test_the_apps_calls_from_a_thread(check):
  """(while it runs: as Textual's, with keyword arguments; the result returned)"""
  app, got = Slurp(), []
  async def main():
    async with app.run_test(size=(120, 40)) as pilot:
      fn = lambda a, b=0: (a, b, threading.current_thread() is threading.main_thread())
      t = threading.Thread(target=lambda: got.append(app.call_from_thread(fn, 1, b=2)), daemon=True)
      t.start()
      while t.is_alive():
        await pilot.pause(0.05)
  asyncio.run(main())
  check("run on the app's loop, its result", got == [(1, 2, True)], got)
