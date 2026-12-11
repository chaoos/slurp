"""The fake core's part for a job's actions: Restart, Run array, Notes, Categorize (also from the job list) (nicekit.FakeCore): the commands of ui/webcore_actions.py, recorded in self.calls"""


class FakeActionCommands:
  """change_categories as the app makes it, at once: the change on the tab's categories (a copy, as the app reads it
  from the cluster), its views told (self.server, if a test gives it: the app's jobs_changed); category_answer: what it
  answers instead (a test's: the cluster cannot be reached, an error)"""
  category_answer = None
  server = None

  async def change_categories(self, uid, op, what):
    from slurp import joblist
    from slurp.cluster import categories as cat
    self.calls.append(("change_categories", uid, op, what))
    if self.category_answer is not None:
      return self.category_answer
    cluster = self.clusters[uid]
    store = cat.Store(cluster.categories.cluster, cluster.categories.to_data())
    result = cat.apply_op(store, op)
    cluster.categories = store
    joblist.assign_categories(cluster)
    if self.server is not None:
      self.server.push(uid, "jobs")
    return {"done": True, "result": result, "notices": []}
