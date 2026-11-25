"""A web page's workers (web/workers.py): the result on NiceGUI's loop, in the page's context, only while the page is
there; an error told on that page; a loop that does not run any more holds no worker for good; a page that goes
stops its workers' commands."""
import asyncio
import threading
import time

import pytest

pytest.importorskip("nicegui")

from slurp.cluster import remote  # noqa: E402
from slurp.web import workers  # noqa: E402
from slurp.web.workers import PageScheduler  # noqa: E402


class Client:
  def __init__(self):
    self.is_deleted = False
    self.inside = threading.local()
  def __enter__(self):
    self.inside.yes = True
  def __exit__(self, *exc):
    self.inside.yes = False


@pytest.fixture
def nicegui_loop(monkeypatch):
  """NiceGUI's loop (on a thread here)"""
  from nicegui import core
  loop = asyncio.new_event_loop()
  thread = threading.Thread(target=loop.run_forever, daemon=True)
  thread.start()
  monkeypatch.setattr(core, "loop", loop)
  yield loop
  loop.call_soon_threadsafe(loop.stop)
  thread.join(5)


def wait_for(cond, t=5):
  end = time.monotonic() + t
  while time.monotonic() < end and not cond():
    time.sleep(0.02)
  return cond()


def test_results_on_the_page(check, nicegui_loop):
  client = Client()
  sched = PageScheduler(client)
  got = []
  def done(result):
    got.append((result, threading.current_thread() is not threading.main_thread(), getattr(client.inside, "yes", False),
                asyncio.get_running_loop() is nicegui_loop))
  remote.in_background(sched, lambda: 6 * 7, done, group="g", connection=None)
  check("the result: on NiceGUI's loop, in the page's context", wait_for(lambda: got) and got == [(42, True, True, True)], got)
  client.is_deleted = True
  got.clear()
  worker = remote.in_background(sched, lambda: 1, done, group="g", connection=None)
  worker.wait(5)
  time.sleep(0.1)
  check("a page that is gone gets no result", got == [], got)


def test_an_error_is_told_on_the_page(check, nicegui_loop, monkeypatch):
  client = Client()
  sched = PageScheduler(client)
  told = []
  monkeypatch.setattr(sched, "notify_error", lambda tab, message: told.append((tab, message)))
  def work():
    raise RuntimeError("no squeue here")
  got = []
  remote.in_background(sched, work, got.append, group="g", name="loading the jobs", connection=None)
  check("an error: told on the page, the result None", wait_for(lambda: told and got) and told == [("Local", "loading the jobs failed: no squeue here")]
        and got == [None], (told, got))


def test_a_stopped_loop_holds_no_worker(check, monkeypatch):
  from nicegui import core
  loop = asyncio.new_event_loop() # (one that does not run: slurp ending)
  monkeypatch.setattr(core, "loop", loop)
  monkeypatch.setattr(workers, "DELIVER_WAIT", 0.3)
  sched = PageScheduler(Client())
  worker = remote.in_background(sched, lambda: 1, lambda result: None, group="g", connection=None)
  check("the worker ends (its result undelivered) instead of waiting for good", wait_for(lambda: not worker.is_running, 3))
  loop.close()


def test_a_page_that_goes_stops_its_commands(check, nicegui_loop):
  sched = PageScheduler(Client())
  started = threading.Event()
  def work():
    started.set()
    end = time.monotonic() + 5
    while time.monotonic() < end and not remote._thread.cancel.is_set(): # (as a command waits: run_cmd checks it)
      time.sleep(0.02)
    return remote._thread.cancel.is_set()
  worker = remote.start_worker(sched, work, "g", connection=None)
  started.wait(5)
  sched.close()
  check("closing the page aborts its workers' waiting", wait_for(lambda: not worker.is_running) and worker.result is True, worker.result)
