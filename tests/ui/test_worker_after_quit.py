"""A worker that delivers its result to an app whose loop no longer runs (a test's app that quit meanwhile) drops it
and ends: it waited for that loop forever, and the test process did not exit (scheduler: ui/workers.py)"""
import asyncio
import threading
import time

from textual.app import App

from slurp.ui.workers import TextualScheduler


def test_the_loop_stops_while_a_worker_delivers(check):
  app, delivered = App(), []
  worker = threading.Thread(target=lambda: TextualScheduler(app).deliver(lambda: delivered.append(1)), daemon=True)
  async def main():
    async with app.run_test():
      worker.start()
      time.sleep(0.5) # (the loop held: the worker's result waits for it)
      asyncio.get_running_loop().stop() # (it stops before it ran the result)
      await asyncio.sleep(30)
  loop = asyncio.new_event_loop()
  task = loop.create_task(main())
  loop.run_forever()
  worker.join(5) # (it hung here: the test itself does not, the thread is a daemon)
  check("the worker ended", not worker.is_alive())
  check("its result dropped", delivered == [], delivered)
  task.cancel() # (the app ends)
  loop.run_until_complete(asyncio.gather(task, return_exceptions=True))
  loop.close()
  check("not run later either", delivered == [], delivered)

def test_a_worker_delivers_after_the_app_ended(check):
  app, delivered, errors = App(), [], []
  async def main():
    async with app.run_test():
      pass
  asyncio.run(main())
  def deliver():
    try:
      TextualScheduler(app).deliver(lambda: delivered.append(1))
    except Exception as e: # (Textual's: "App is not running")
      errors.append(e)
  worker = threading.Thread(target=deliver, daemon=True)
  worker.start()
  worker.join(5)
  check("the worker ended", not worker.is_alive())
  check("its result dropped silently", delivered == [] and errors == [], (delivered, errors))

def test_a_worker_delivers_while_the_app_runs(check):
  app, delivered, got = App(), [], []
  async def main():
    async with app.run_test() as pilot:
      worker = threading.Thread(target=lambda: got.append(TextualScheduler(app).deliver(lambda: delivered.append(
        threading.current_thread() is threading.main_thread()))), daemon=True)
      worker.start()
      while worker.is_alive():
        await pilot.pause(0.05)
  asyncio.run(main())
  check("delivered on the app's loop", delivered == [True], delivered)
  check("the worker ended", got == [None], got)
