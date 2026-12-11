"""The fake core's part for a job's diagnostics, its shared memory watch, its progress file, Run on the nodes (nicekit.FakeCore): the commands of ui/webcore_diagnostics.py, recorded in self.calls

They change the core's shared state (the memory watches, the progress files, the patterns of arrays: cluster/details.py,
cluster/jobs.py, for the tab's name) as the app's do, here at once instead of on Textual's loop."""

import time


class FakeDiagnosticCommands:
  def tab_key(self, uid):
    cluster = self.cluster(uid)
    return (cluster.destination or "Local") if cluster is not None else None

  async def memory_watch(self, uid, jid, job):
    from slurp.cluster import details
    self.calls.append(("memory_watch", uid, jid))
    return details.memory_watch(jid, job, tab=self.tab_key(uid)) if self.cluster(uid) is not None else None

  async def set_memory_every(self, uid, jid, every):
    from slurp.cluster import details
    self.calls.append(("set_memory_every", uid, jid, every))
    w = details.MEMORY.get((self.tab_key(uid), jid))
    if w is not None and w["every"] != every:
      w["every"], w["misses"], w["due"] = every, 0, time.monotonic()

  async def record_memory(self, uid, jid, result):
    from slurp.cluster import details
    self.calls.append(("record_memory", uid, jid))
    w = details.MEMORY.get((self.tab_key(uid), jid))
    if w is not None:
      details.record_memory(w, result)

  async def set_progress_file(self, uid, jid, path):
    from slurp.cluster import jobs
    self.calls.append(("set_progress_file", uid, jid, path))
    jobs.set_progress_file(jid, path, tab=self.tab_key(uid))

  async def set_array_pattern(self, uid, array_id, pattern):
    from slurp.cluster import jobs
    self.calls.append(("set_array_pattern", uid, array_id, pattern))
    jobs.set_array_pattern(array_id, pattern, tab=self.tab_key(uid))
