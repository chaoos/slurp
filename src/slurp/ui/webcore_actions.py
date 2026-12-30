"""The app's side of the web UI, for a job's actions: Restart, Run array, Notes, Categorize (also from the job list),
and the categories window and its rules (web/categories.py, web/category_rules.py): commands of WebCore (ui/webui.py),
each an async method that runs its work on Textual's loop through self.call(...) where it changes the app's shared
state.

Restart and Run array change nothing of the app's: the page runs them on the cluster itself, in workers bound to its
tab (web/job_actions.py). A job's notes and the categories are the tab's, shared by every view: they change here, the
way the TUI changes them (change_categories: on the cluster in a worker, or kept here while it cannot be reached), and
every view of the tab gets the change at once.

The categories window of a browser reads the tab's categories and jobs (category_facts: one snapshot, made on
Textual's loop), changes them with change_categories (every op of categories.OPS: add, rename, delete, note, hide,
set_rule, drop_rule, apply_rule, …), reads them again from the cluster (categories_reload), and asks Slurm for the jobs
of the category it shows (category_jobs: sacct -j in chunks, in a worker bound to the tab's connection, never
remote.CURRENT; per page: a newer ask of the same page, or its stop, aborts the one before)."""

import asyncio
import concurrent.futures

from ..cluster import remote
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

  def write_pending_categories(self, cluster, before):
    self.app.write_pending_categories(cluster, before)

  def notify(self, message, *, title="", severity="information", timeout=None, markup=True):
    self.notices.append((message, severity, title, timeout))

  # ---- the scheduler of its worker: the app's, on Textual's loop; its error goes to the browser
  def submit(self, body, group, exclusive, name):
    """(exclusive: start_worker has aborted the group's others already; Textual is not asked to cancel them, which
    drops one whose thread has not started yet: its answer never came)"""
    self.started = True
    def run():
      try:
        return body()
      finally: # (aborted: nothing was said, the browser does not wait for good)
        self.finish(False)
    return self.workers.submit(run, group, False, name)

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

  # ---- the categories window of a browser (web/categories.py) and its rules (web/category_rules.py)
  async def category_facts(self, uid):
    """What the window of a tab's categories reads, at once, made on Textual's loop -> {"name", "store": the tab's
    categories (cluster/categories.py Store, read only; an empty one before they are read), "read": they are read
    (with the job list), "jobs": the jobs of the job list ([Job], read only), "loose": the jobs in no category
    (categoryview.uncategorized), "pairs": the jobs as the rules see them (categoryview.job_pairs), "since": the tab's
    "finished since" (datetime or None), "offline": the cluster cannot be reached now}, None: its tab is closed"""
    return await self.call(self.on_tab, uid, lambda cluster: category_facts(self.app, cluster))

  async def categories_reload(self, uid):
    """Reload of a categories window: the categories read again from the cluster (another slurp may have changed
    them), in a worker bound to the tab's connection; every view of the tab gets them (jobs_changed) -> {"done":
    whether they were read, "notices": what it says, for that browser}; the cluster cannot be reached: nothing is
    read, {"done": False, "offline": the terminal's words}"""
    from .. import categoryview as CV
    def start(cluster):
      if self.app.offline(cluster): # (no connection: the commands would run on the machine slurp runs on)
        return CV.RELOAD_OFFLINE
      change = ChangeFor(self.app)
      def work():
        cluster.told_categories = False # (one has asked: said again if they cannot be read)
        self.app.load_categories(cluster)
        def done():
          self.app.jobs_changed(cluster)
          change.finish(True)
        self.app.call_from_thread(done)
        return True
      remote.start_worker(change, work, "categories", exclusive=False, connection=cluster.connection, name="reading the categories")
      return change.answer
    answer = await self.call(self.on_tab, uid, start)
    if answer is None:
      return {"done": False, "notices": []}
    if isinstance(answer, str):
      return {"done": False, "offline": answer, "notices": []}
    answer = await asyncio.wrap_future(answer)
    return {"done": answer["done"], "notices": answer["notices"]}

  async def category_jobs(self, uid, ids, viewer):
    """The jobs of a category from Slurm, for the window of a page (viewer: (its client id, a name of the view)):
    sacct -j in chunks (categoryview.fetch_jobs), in a worker bound to the tab's connection; a newer ask of the same
    viewer, or category_jobs_stop, aborts it -> {"found": {job id of ids: [Job]} (read only), "asked": ids}, or
    {"found": None, "offline": True} (the cluster cannot be reached: nothing asked), {"found": None, "notices": what
    it said} (it failed, or was aborted: notices empty), None: its tab is closed"""
    from .. import categoryview as CV
    ids = [jid for jid in (ids or []) if isinstance(jid, str) and jid and len(jid) < 64 and all(c.isalnum() or c in "_[]-+" for c in jid)]
    def start(cluster):
      if self.app.offline(cluster):
        return "offline"
      asker = ChangeFor(self.app)
      def work():
        found = CV.fetch_jobs(ids)
        remote.check_cancelled() # (aborted meanwhile: no answer but None)
        asker.finish(True, found)
        return found
      remote.start_worker(asker, work, category_group(viewer), exclusive=True, connection=cluster.connection,
                          name="loading the jobs of the categories")
      return asker.answer
    answer = await self.call(self.on_tab, uid, start)
    if answer is None:
      return None
    if answer == "offline":
      return {"found": None, "offline": True}
    answer = await asyncio.wrap_future(answer)
    if not answer["done"]:
      return {"found": None, "notices": answer["notices"]}
    return {"found": answer["result"], "asked": ids}

  async def category_jobs_stop(self, viewer):
    """The page shows the category no more (its subtab hidden or closed, the page gone): its ask of Slurm is aborted"""
    from .workers import TextualScheduler
    await self.call(lambda: TextualScheduler(self.app).cancel_group(category_group(viewer)))


def category_facts(app, cluster):
  """(on Textual's loop) What the categories window of a page reads of the tab (ActionCommands.category_facts)"""
  from .. import categoryview as CV
  store = CV.store_of(cluster)
  jobs = list(cluster.jobs.values())
  return {"name": cluster.name, "store": store, "read": cluster.categories is not None, "jobs": jobs,
          "loose": CV.uncategorized(store, jobs), "pairs": CV.job_pairs(cluster), "since": cluster.since,
          "offline": app.offline(cluster)}

def category_group(viewer):
  """The workers' group of a page's ask for a category's jobs"""
  return f"category-jobs {tuple(viewer) if isinstance(viewer, (tuple, list)) else viewer!r}"
