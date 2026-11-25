"""The workers of a page (cluster/workers.py's scheduler protocol, for NiceGUI): remote work on threads, its results on
NiceGUI's loop, in the page's client context, only while the page (and the element, if one is given) is there; an
error is told on that page. Always start them with the connection of the tab the page shows (never remote.CURRENT:
that is the TUI's active tab)."""

import threading

from ..cluster.workers import Scheduler, Worker
from ..state import log

DELIVER_WAIT = 30 # seconds a worker waits for its result to be shown (a loop that does not run any more, slurp ending,
                  # does not hold it for good)


class PageScheduler(Scheduler):
  """For one receiver: a page (its NiceGUI client), or one element of it"""

  def __init__(self, client, element=None):
    self.client, self.element = client, element
    self.workers = []
    self.lock = threading.Lock()

  def submit(self, body, group, exclusive, name):
    worker = Worker(self, body, group, name)
    with self.lock:
      self.workers.append(worker)
    worker.thread.start()
    return worker

  def finished(self, worker):
    with self.lock:
      if worker in self.workers:
        self.workers.remove(worker)

  def call_soon(self, fn):
    """From a worker thread: fn() on NiceGUI's loop, in the page's context (waits until it ran)"""
    from nicegui import core
    loop = core.loop
    if loop is None or loop.is_closed():
      return
    ran = threading.Event()
    def run():
      try:
        with self.client:
          fn()
      except Exception:
        log.exception("a result of a web page's worker failed")
      finally:
        ran.set()
    try:
      loop.call_soon_threadsafe(run)
    except RuntimeError: # (the loop ended meanwhile)
      return
    ran.wait(DELIVER_WAIT)

  def alive(self):
    return not self.client.is_deleted and (self.element is None or not self.element.is_deleted)

  def notify_error(self, tab, message):
    from nicegui import ui
    if not self.client.is_deleted:
      with self.client:
        ui.notify(message, type="negative", caption=tab or None, multi_line=True, timeout=10000)

  def cancel_group(self, group):
    with self.lock:
      for w in self.workers:
        if w.group == group:
          w.abort.set()

  def running(self, group=None):
    with self.lock:
      return [w for w in self.workers if group is None or w.group == group]

  def close(self):
    """The page is gone: its workers stop waiting for their commands (their results would be dropped anyway)"""
    with self.lock:
      for w in self.workers:
        w.abort.set()
