"""ui/workers.py's call_from_thread, a call that awaits: its task is kept until it ends (the loop keeps a weak reference
only: one that awaits a future nobody else holds was collected, the thread never got its result), and one that the
loop cancels (the app ends) is dropped, None, as one after the app's loop (the thread got asyncio.CancelledError, a
BaseException that start_worker's `except Exception` lets pass)"""
import asyncio
import gc
import threading
import weakref

from textual.app import App

from slurp.ui.workers import call_from_thread


def in_thread(app, fn, got):
  def thread():
    try:
      got.append(("result", call_from_thread(app, fn)))
    except BaseException as e:
      got.append(("error", e))
  t = threading.Thread(target=thread, daemon=True)
  t.start()
  return t

def test_a_call_that_awaits_is_kept(check):
  app, got, waits = App(), [], []
  async def fn():
    fut = asyncio.get_running_loop().create_future() # (only this call holds it)
    waits.append(weakref.ref(fut))
    return await fut
  async def main():
    async with app.run_test() as pilot:
      t = in_thread(app, fn, got)
      while not waits:
        await pilot.pause(0.05)
      gc.collect()
      fut = waits[0]()
      check("its task kept", fut is not None)
      if fut is not None:
        fut.set_result(42)
      for _ in range(100):
        if not t.is_alive():
          break
        await pilot.pause(0.05)
      check("the thread ended", not t.is_alive())
  asyncio.run(main())
  check("it got the result", got == [("result", 42)], got)

def test_a_call_cancelled_as_the_app_ends(check):
  app, got, began = App(), [], threading.Event()
  async def fn():
    began.set()
    await asyncio.sleep(60)
  async def main():
    async with app.run_test() as pilot:
      t = in_thread(app, fn, got)
      while not began.is_set():
        await pilot.pause(0.05)
    return t
  t = asyncio.run(main()) # (it cancels the tasks left: the call's)
  t.join(5)
  check("the thread ended", not t.is_alive())
  check("dropped: None, no error", got == [("result", None)], got)

def test_a_call_cancelled_before_it_began(check, monkeypatch):
  """(its task cancelled before its first step: also None, at once, not after the loop stopped)"""
  app, got, began = App(), [], []
  made = asyncio.ensure_future
  def ensure_future(coro, **kwargs):
    task = made(coro, **kwargs)
    if getattr(coro, "__qualname__", "").startswith("call_from_thread"):
      task.cancel()
    return task
  monkeypatch.setattr(asyncio, "ensure_future", ensure_future)
  async def main():
    async with app.run_test() as pilot:
      t = in_thread(app, lambda: began.append(1), got)
      for _ in range(100):
        if not t.is_alive():
          break
        await pilot.pause(0.05)
      check("the thread ended while the app ran", not t.is_alive())
  asyncio.run(main())
  check("not run", began == [], began)
  check("dropped: None", got == [("result", None)], got)
