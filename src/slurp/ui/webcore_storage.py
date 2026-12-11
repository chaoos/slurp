"""The app's side of the web UI, for Quota and Old files in scratch (web/quota.py, web/scratch.py): commands of WebCore
(ui/webui.py), each an async method that runs its work on Textual's loop through self.call(...).

Quota is a page's own: quota_info in a worker bound to the tab's connection (lfs quota per Lustre mount, quota, the
site's command), a newer ask of the same page, or quota_stop, aborts the one before. Old files in scratch is the tab's
(ui/scratchsearch.py): ONE search per tab, shared by every view that shows it (the terminal's too), published on the
tab's topic "scratch" (scratch_snapshot); a page joins it (scratch_view) and leaves it (scratch_unview: the last view
gone, the find stops on the cluster); Abort and Touch are the tab's, said to every view with who did it."""

import asyncio

from .. import storageview as SV
from ..cluster import remote


def scratch_snapshot(app, cluster):
  """(on Textual's loop) What a page shows of the tab's search: {"uid", "directory", "by", "state" ("dir", "idle",
  "searching", "done", "aborted"), "running", "touching", "seq" (one more each change), "status": (text, style) while no
  result says it (an Abort with who did it), "aborted": {"by", "page"} of the last Abort or None, "result": the last
  result (cluster/storage.py's oldest_files, with "seconds"; read only) or None}; None: no view shows it"""
  s = (app.scratch_searches or {}).get(cluster.uid)
  if s is None:
    return None
  return {"uid": cluster.uid, "directory": s.directory, "by": s.by, "state": s.state, "running": s.worker is not None,
          "touching": s.touching, "seq": s.seq, "status": s.status(), "own_status": s.status(own_abort=True),
          "aborted": {"by": s.aborted[0], "page": s.aborted[1]} if s.aborted is not None else None, "result": s.result}


class StorageCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab are WebCore's)"""

  # ---- Quota (a page's own)
  async def quota(self, uid, viewer):
    """Quota of the tab for a page's dialog (viewer: (its client id, a name)) -> {"title", "columns": SV.QUOTA_COLUMNS,
    "rows": SV.quota_rows, "notes": SV.quota_notes, "space_columns": SV.SPACE_COLUMNS, "space": SV.space_rows (df),
    "time": "HH:MM:SS"}, {"not_connected": why}, {"aborted": True} (a newer
    ask of the viewer, quota_stop), {"error": what failed}; None: the tab is closed"""
    from .webcore_actions import ChangeFor
    from ..cluster.storage import quota_info
    def start(cluster):
      why = SV.not_connected(cluster)
      if why:
        return why
      asker = ChangeFor(self.app)
      def work():
        info = quota_info()
        remote.check_cancelled()
        asker.finish(True, (cluster.name, info))
        return info
      remote.start_worker(asker, work, quota_group(viewer), exclusive=True, connection=cluster.connection if cluster.destination else None,
                          name="quota")
      return asker.answer
    answer = await self.call(self.on_tab, uid, start)
    if answer is None:
      return None
    if isinstance(answer, str):
      return {"not_connected": answer}
    answer = await asyncio.wrap_future(answer)
    if not answer["done"]:
      return {"error": answer["notices"][0][0]} if answer["notices"] else {"aborted": True}
    name, info = answer["result"]
    return {"title": SV.quota_title(name, False, info), "columns": SV.QUOTA_COLUMNS, "rows": SV.quota_rows(info),
            "notes": SV.quota_notes(info), "space_columns": SV.SPACE_COLUMNS, "space": SV.space_rows(info),
            "time": f"{info['time']:%H:%M:%S}"}

  async def quota_stop(self, viewer):
    """The page's Quota closed (or the page gone): its ask is aborted"""
    from .workers import TextualScheduler
    await self.call(lambda: TextualScheduler(self.app).cancel_group(quota_group(viewer)))

  # ---- Old files in scratch (the tab's one search)
  async def scratch_view(self, uid, viewer):
    """A page shows the tab's old files in scratch (viewer: (its client id, a name)): it joins the tab's search (one
    starts, with $SCRATCH looked up, when none is there) -> scratch_snapshot; None: the tab is closed"""
    viewer = tuple(viewer)
    def join(cluster):
      self.scratch_viewers[viewer] = cluster.uid
      self.app.scratch_join(cluster, viewer)
      return scratch_snapshot(self.app, cluster)
    return await self.call(self.on_tab, uid, join)

  async def scratch_unview(self, viewer):
    """The page shows it no more (its subtab closed, the page gone): the last view gone, the search stops"""
    viewer = tuple(viewer)
    def leave():
      uid = self.scratch_viewers.pop(viewer, None)
      if uid is not None:
        self.app.scratch_leave(uid, viewer)
    await self.call(leave)

  async def scratch(self, uid):
    """The tab's search as it is now (scratch_snapshot), None: no view shows it, or the tab is closed"""
    return await self.call(self.on_tab, uid, lambda cluster: scratch_snapshot(self.app, cluster))

  async def scratch_search(self, uid, directory, by):
    """Search (again), in directory, by "atime" or "mtime": the tab's search, for every view -> whether it started (not
    while one runs: Abort first; not without a view of it)"""
    def search(cluster):
      s = (self.app.scratch_searches or {}).get(cluster.uid)
      return s is not None and s.search(str(directory or ""), by)
    return bool(await self.call(self.on_tab, uid, search))

  async def scratch_abort(self, uid, by="", page=None):
    """Abort of the tab's search, for every view (the find stopped on the cluster; every view says it, with who did it:
    by, the page's web link; page: its client id, which says its own words) -> whether one ran"""
    return bool(await self.call(self.on_tab, uid, lambda cluster: self.app.scratch_abort(cluster, by or "", page)))

  async def scratch_touch(self, uid, which, paths=(), exclude="", by="", page=None, directory=None):
    """Touch (after the terminal's question, SV.touch_question, asked in the page): which "touch-selected" /
    "touch-listed" (paths: those of the search's result) or "touch-all" (every file of the user in the search's
    directory, without those the exclude regex matches; directory: the one the page asked about); logged with who did
    it, told to every view, then the search runs again -> None, or why not (no result, a path the result does not
    have, a result of another directory, an exclude that is no regex)"""
    paths = [p for p in paths or [] if isinstance(p, str)]
    def touch(cluster):
      s = (self.app.scratch_searches or {}).get(cluster.uid)
      if s is None or s.result is None or s.result["error"]:
        return SV.SEARCH_FIRST
      if which == "touch-all":
        if directory is not None and directory != s.result["directory"]: # (another view searched elsewhere meanwhile)
          return SV.CHANGED
        if exclude and SV.exclude(exclude)[1]:
          return SV.exclude(exclude)[1]
        s.touch([], SV.touch_what(s.result), s.result["directory"], exclude or "", by or "", page)
        return None
      known = {f["path"] for f in s.result["files"]}
      if not paths or any(p not in known for p in paths):
        return SV.CHANGED
      s.touch(paths, SV.touch_what(s.result), None, "", by or "", page)
      return None
    return await self.call(self.on_tab, uid, touch)

  def storage_pages(self, pages):
    """(on Textual's loop, each second) The scratch views of pages that are gone leave (a page's own end says it too)"""
    for viewer in [v for v in self.scratch_viewers if v[0] not in pages]:
      self.app.scratch_leave(self.scratch_viewers.pop(viewer), viewer)


def quota_group(viewer):
  """The workers' group of a page's Quota"""
  return f"quota {tuple(viewer) if isinstance(viewer, (tuple, list)) else viewer!r}"
