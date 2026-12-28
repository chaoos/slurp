"""The workers of cluster/remote.py in the Textual app: a widget, a screen or the app is the receiver of a worker
(start_worker(self, ...)); TextualScheduler is the scheduler of cluster/workers.py for it"""
import asyncio
import concurrent.futures
import inspect
import threading

from textual.css.query import NoMatches
from textual.dom import DOMNode

from ..cluster import remote
from ..cluster.remote import register_scheduler
from ..cluster.workers import Scheduler


def loop_runs(app, loop):
  return app._loop is loop and loop is not None and loop.is_running() and not loop.is_closed()

def gone(node):
  """Whether a widget's window is closed. It is there for a moment then, the last of it in parts: what still came for it went to the tab
  shown by then (a Save into the file of that name there), or did not find its place (an error that was shown)"""
  return not node.is_attached or node._pruning or getattr(node.screen, "closed", None) is not None

_calls = set() # the tasks of call_from_thread under way

def call_from_thread(app, fn, *args, **kwargs):
  """From a thread: fn(*args, **kwargs) on the app's loop, its result, as app.call_from_thread; but only while that loop runs:
  once it stopped or closed (the app ended; a test's app that quit) fn is dropped, None (Textual's waits for a loop
  that does not run any more forever, and leaves its coroutine never awaited when the loop is closed); so is a call
  cancelled on the loop (the app ends: asyncio cancels its tasks; Textual's raised CancelledError), and what finds no
  place in a window that is closed. fn's error is raised here, as by Textual's."""
  loop = app._loop
  if not loop_runs(app, loop):
    return None
  if app._thread_id == threading.get_ident():
    raise RuntimeError("call_from_thread must run in a different thread from the app")
  future = concurrent.futures.Future()
  async def call():
    try:
      with app._context():
        result = fn(*args, **kwargs)
        future.set_result(await result if inspect.isawaitable(result) else result)
    except asyncio.CancelledError: # (finished(): dropped)
      raise
    except NoMatches as e:
      node = getattr(fn, "__self__", None)
      if not isinstance(node, DOMNode) or node is app or not gone(node):
        future.set_exception(e)
    except BaseException as e:
      future.set_exception(e)
  def finished(task):
    _calls.discard(task)
    if not future.done(): # (cancelled, maybe before it began: the app ends, asyncio cancels its tasks; dropped, None)
      future.set_result(None)
  def start(): # (on the loop: the coroutine is made here, only to run)
    if future.set_running_or_notify_cancel():
      task = asyncio.ensure_future(call())
      _calls.add(task) # (the loop keeps only a weak reference to a task)
      task.add_done_callback(finished)
  try:
    loop.call_soon_threadsafe(start)
  except RuntimeError: # (closed meanwhile)
    return None
  while True:
    done, _ = concurrent.futures.wait([future], timeout=0.1) # (not future.result(timeout): fn's own TimeoutError is not a wait's)
    if done:
      return future.result() # (fn's error: raised here, once)
    if not loop_runs(app, loop) and (future.cancel() or not future.done()): # (not started: it never will)
      return None


class TextualScheduler(Scheduler):
  """Workers of a Textual node: Textual's thread workers of the node (its group; exclusive: Textual cancels the
  others), results through call_from_thread above, only while the node is attached, errors as notifications"""

  def __init__(self, node):
    self.node, self.app = node, node.app

  def connection(self, shown):
    """That of the tab whose subtab the node is in, also while another one is shown: a Save whose tab was left in the middle of it wrote
    into the file of that name on the other cluster"""
    tab = self.app.tab_of(self.node) if hasattr(self.app, "tab_of") else None
    return shown if tab is None or tab is self.app.cluster else tab.connection

  def submit(self, body, group, exclusive, name):
    return self.node.run_worker(body, thread=True, group=group, exclusive=exclusive, exit_on_error=False, name=name)

  def call_soon(self, fn):
    call_from_thread(self.app, fn) # (an app whose loop ended: dropped)

  def alive(self):
    return self.node is self.app or not gone(self.node)

  def notify_error(self, tab, message):
    self.app.notify(message, title=tab, severity="error", timeout=10)

  def cancel_group(self, group):
    for w in list(self.app.workers):
      if w.node is self.node and w.group == group and hasattr(w, "abort"):
        w.abort.set()

  def running(self, group=None):
    return [w for w in list(self.app.workers) if w.node is self.node and group in (None, w.group) and not w.is_finished]


register_scheduler(DOMNode, TextualScheduler)


def look(node, fn):
  """What a timer of a view calls: fn(), while the view's tab can be asked. One that waits for a session (up to 5 minutes) keeps one of the
  few threads that all tabs share"""
  def due():
    connection = remote.scheduler_of(node).connection(remote.ssh_connection)
    if connection is None or connection.ready:
      fn()
  return due
