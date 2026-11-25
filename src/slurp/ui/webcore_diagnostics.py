"""The app's side of the web UI, for a job's diagnostics, its shared memory watch, its progress file, Run on the nodes: commands of WebCore (ui/webui.py), each an async method that runs
its work on Textual's loop through self.call(...) where it changes the app's shared state.

The memory watches, the progress files and the patterns of an array's files are the app's, one per job (or array) of a
tab, the TUI's and every browser's: kept under the tab's name (cluster/details.py, cluster/jobs.py), which the TUI
takes from the tab its code works for (tab_name()). On Textual's loop that is the TUI's tab: these commands name the
tab of the browser's view. The app measures the watches when they are due (Slurp.run_memory_watches)."""

import time

from ..cluster import details, jobs


def tab_key(cluster):
  """The name the shared state of a tab is kept under (the TUI's tab_name() in its workers): its destination, Local"""
  return cluster.destination or "Local"


class DiagnosticCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""

  async def memory_watch(self, uid, jid, job):
    """The memory watch of a job of the tab (made the first time, with the measurements kept in its file; it keeps the
    Job of the latest view that asked) -> the watch, None without the tab. The page only reads it."""
    return await self.call(self.on_tab, uid, lambda cluster: details.memory_watch(jid, job, tab=tab_key(cluster)))

  async def set_memory_every(self, uid, jid, every):
    """How often the watch queries the job's memory (seconds, 0: no repeat), for every view: the first query at once"""
    def change(cluster):
      w = details.MEMORY.get((tab_key(cluster), jid))
      if w is not None and w["every"] != every:
        w["every"], w["misses"] = every, 0
        w["due"] = time.monotonic() # (the first query now)
    await self.call(self.on_tab, uid, change)

  async def record_memory(self, uid, jid, result):
    """A query of the job's memory by hand (the runtime diagnostics of all its nodes): kept as a measurement of its
    watch, written to its file"""
    def record(cluster):
      w = details.MEMORY.get((tab_key(cluster), jid))
      if w is not None:
        details.record_memory(w, result)
    await self.call(self.on_tab, uid, record)

  async def set_progress_file(self, uid, jid, path):
    """The file the progress of a job of the tab is read from (None: its output), kept in the config"""
    await self.call(self.on_tab, uid, lambda cluster: jobs.set_progress_file(jid, path, tab=tab_key(cluster)))

  async def set_array_pattern(self, uid, array_id, pattern):
    """The pattern of the progress files of the tasks of an array of the tab (jobs.progress_pattern), kept in the
    config: the job list looks for the files of its tasks at every load"""
    await self.call(self.on_tab, uid, lambda cluster: jobs.set_array_pattern(array_id, pattern, tab=tab_key(cluster)))
