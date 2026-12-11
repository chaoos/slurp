"""The fake core's part for the categories window (nicekit.FakeCore): what the window reads of a tab at once is the
app's own code (ui/webcore_actions.py: category_facts, over the core's ClusterState objects); what asks the cluster is
answered from the test's knobs. A change of the categories: fake_actions.py (applied at once, the pages told).

A test's knobs:
  core.sacct: {job id: [Job]} what Slurm knows of the jobs of the categories (category_jobs answers from it)
  core.sacct_hold: an asyncio.Event: category_jobs waits for it ("asking Slurm …" shows meanwhile); None: at once
  core.categories_file: {uid: Store} what the cluster's file has (categories_reload reads it; none: the tab's as it is)
  core.calls: ("category_jobs", uid, ids, viewer), ("category_jobs_stop", viewer), ("categories_reload", uid)
The cluster cannot be reached: the tab's connection is not ready (joblist.offline), as the app says it."""
import asyncio

from slurp import categoryview as CV, joblist
from slurp.cluster import categories as cat
from slurp.ui.webcore_actions import ActionCommands


class FakeCategoryCommands:
  category_facts = ActionCommands.category_facts # (the app's own, with self.call at once)

  def setup_categories(self):
    self.sacct, self.sacct_hold, self.categories_file = {}, None, {}
    self.stopped = set() # (the viewers whose ask was stopped while it waited)

  def on_tab(self, uid, fn, *args):
    cluster = self.cluster(uid)
    return fn(cluster, *args) if cluster is not None else None

  async def categories_reload(self, uid):
    self.calls.append(("categories_reload", uid))
    cluster = self.cluster(uid)
    if cluster is None:
      return {"done": False, "notices": []}
    if joblist.offline(cluster):
      return {"done": False, "offline": CV.RELOAD_OFFLINE, "notices": []}
    kept = self.categories_file.get(uid)
    if kept is not None:
      cluster.categories = cat.Store(kept.cluster, kept.to_data())
    joblist.assign_categories(cluster)
    if self.server is not None:
      self.server.push(uid, "jobs")
    return {"done": True, "notices": []}

  async def category_jobs(self, uid, ids, viewer):
    self.calls.append(("category_jobs", uid, list(ids), viewer))
    cluster = self.cluster(uid)
    if cluster is None:
      return None
    if joblist.offline(cluster):
      return {"found": None, "offline": True}
    self.stopped.discard(viewer)
    if self.sacct_hold is not None:
      await self.sacct_hold.wait()
      await asyncio.sleep(0)
    if viewer in self.stopped:
      return {"found": None, "notices": []}
    return {"found": {jid: list(self.sacct[jid]) for jid in ids if jid in self.sacct}, "asked": list(ids)}

  async def category_jobs_stop(self, viewer):
    self.calls.append(("category_jobs_stop", viewer))
    self.stopped.add(viewer)
