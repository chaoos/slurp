"""ui/workers.py's call_from_thread: an error of the call reaches the calling thread once, also a TimeoutError (it was
taken for the wait's own: the thread asked again and again while the app ran, at full speed, and hung after it ended)"""
import asyncio
import threading

import pytest
from textual.app import App

from slurp.ui.workers import call_from_thread


def calls(fn):
  """fn called from a thread while an app runs -> (what the thread got, whether it ended while the app ran)"""
  app, got = App(), []
  def thread():
    try:
      got.append(("result", call_from_thread(app, fn)))
    except BaseException as e:
      got.append(("error", e))
  t = threading.Thread(target=thread, daemon=True)
  async def main():
    async with app.run_test() as pilot:
      t.start()
      for _ in range(100):
        if not t.is_alive():
          break
        await pilot.pause(0.05)
  asyncio.run(main())
  ended = not t.is_alive()
  t.join(2)
  return got, ended

@pytest.mark.parametrize("error", [TimeoutError, ValueError])
def test_an_error_of_the_call(check, error):
  def fn():
    raise error("the call's")
  got, ended = calls(fn)
  check("the thread ended while the app ran", ended)
  check("it got the error, once", len(got) == 1 and got[0][0] == "error" and type(got[0][1]) is error
        and str(got[0][1]) == "the call's", got)

def test_a_result(check):
  got, ended = calls(lambda: 42)
  check("the thread ended", ended)
  check("it got the result", got == [("result", 42)], got)
