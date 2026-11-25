"""The app's side of the web UI, for a job's actions: Restart, Run array, Notes, Categorize (also from the job list): commands of WebCore (ui/webui.py), each an async method that runs
its work on Textual's loop through self.call(...) where it changes the app's shared state.

Restart and Run array change nothing of the app's: the page runs them on the cluster itself, in workers bound to its
tab (web/job_actions.py). A job's notes and the categories are the tab's, shared by every view: they change here, the
way the TUI changes them (change_categories: on the cluster in a worker, or kept here while it cannot be reached), and
every view of the tab gets the change at once."""

import asyncio
import concurrent.futures

from ..cluster.workers import Scheduler


class ChangeFor(Scheduler):
  """What change_categories (ui/screens/categories.py) needs of the app, for a change a browser asked for: the app's
  own (whether the cluster can be reached, its workers, its job lists), but what it says goes to that browser (its
  notices, the error of its worker), with whether it was made (answer)"""

  def __init__(self, app):
    from .workers import TextualScheduler
    self.app, self.workers = app, TextualScheduler(app)
    self.notices = [] # (message, severity, title, timeout)
    self.started = False
    self.answer = concurrent.futures.Future()

  def finish(self, done, result=None):
    try:
      self.answer.set_result({"done": done, "result": result, "notices": list(self.notices)})
    except concurrent.futures.InvalidStateError: # (it has its answer: the first one)
      pass

  # ---- the app, as change_categories asks it
  def offline(self, cluster):
    return self.app.offline(cluster)

  def jobs_changed(self, cluster):
    self.app.jobs_changed(cluster)

  def notify(self, message, *, title="", severity="information", timeout=None, markup=True):
    self.notices.append((message, severity, title, timeout))

  # ---- the scheduler of its worker: the app's, on Textual's loop; its error goes to the browser
  def submit(self, body, group, exclusive, name):
    self.started = True
    def run():
      try:
        return body()
      finally: # (aborted: nothing was said, the browser does not wait for good)
        self.finish(False)
    return self.workers.submit(run, group, exclusive, name)

  def call_soon(self, fn):
    self.workers.call_soon(fn)

  def alive(self):
    return True

  def notify_error(self, tab, message):
    self.notices.append((message, "error", tab, 10))
    self.finish(False)

  def cancel_group(self, group):
    self.workers.cancel_group(group)


class ActionCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""

  async def change_categories(self, uid, op, what):
    """A change of the tab's categories that a browser asked for (["job_note", jid, text], ["assign", jids, path,
    names], ["unassign", jids]: categories.OPS), made as the TUI makes it (change_categories: written to the cluster in
    a worker, kept here while it cannot be reached; what: the name of its work, as its error says it) -> {"done":
    whether it was made, "result", "notices": what it says, for that browser: [(message, severity, title, timeout)]}.
    Every view of the tab gets the change: the browsers' job lists and job views (jobs_changed), the TUI's job list."""
    def start(cluster):
      from .screens.categories import change_categories
      change = ChangeFor(self.app)
      def done(store, result):
        if cluster is self.app.cluster and self.app.main is not None:
          self.app.populate()
        change.finish(True, result)
      change_categories(change, cluster, op, done, what)
      if not change.started: # (it ended here: the cluster cannot be reached and none of its categories are kept, a change refused)
        change.finish(False)
      return change.answer
    answer = await self.call(self.on_tab, uid, start)
    if answer is None: # (the tab closed meanwhile)
      return {"done": False, "result": None, "notices": []}
    return await asyncio.wrap_future(answer)
