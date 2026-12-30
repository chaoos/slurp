"""Old files in scratch: the search of a tab's scratch directory (one find over all of it, minutes) is ONE per tab, the
app's, shared by every view that shows it (the terminal's window, the browsers'): a second view joins the search that
runs or ran instead of starting another find; Abort stops it for all (said so, with who did it); it is kept while a
view shows it, and stopped (on the cluster too) when the last one goes. Touch is the tab's too: logged with who did it,
told to every view, then the search runs again. Everything here runs on Textual's loop; the work in workers bound to
the tab's connection (cluster/storage.py)."""

import time

from .. import storageview as SV
from ..cluster.remote import in_background
from ..cluster.storage import oldest_files, scratch_dir, touch_files
from ..links.share import which_phone
from ..optionsview import where_text
from ..state import log


class ScratchSearch:
  """The search of one tab (app.scratch_searches[uid])"""

  def __init__(self, app, cluster):
    self.app, self.cluster = app, cluster
    self.directory, self.by = "", "atime"
    self.state = "dir" # dir: $SCRATCH is looked up · idle: no directory yet · searching · done · aborted
    self.result = None # the last result (oldest_files' answer, with "seconds"): kept while a new search runs
    self.worker = None # the find's worker, while it runs
    self.touching = False
    self.said = (SV.LOOKING, "") # what the views say while no result says it: (text, style)
    self.aborted = None # (by, page) of the last Abort: None (slurp's terminal) or a web link's id, a page's client id
    self.viewers = {} # a view (the terminal's window, or (a page's client id, a name)) -> changed() (None: none)
    self.seq = 0 # each change: one more
    self.ended = False

  def connection(self):
    return self.cluster.connection if self.cluster.destination else None

  def group(self, what):
    return f"scratch-{what}-{self.cluster.uid}"

  def changed(self):
    self.seq += 1
    for fn in list(self.viewers.values()):
      if fn is not None:
        try:
          fn()
        except Exception:
          log.exception("showing the scratch search")
    self.app.scratch_changed(self.cluster)

  def look_up(self):
    """$SCRATCH of the tab, then the search in it (the window's start)"""
    self.state, self.said = "dir", (SV.LOOKING, "")
    def got(directory):
      if self.ended:
        return
      self.directory = directory or ""
      if directory:
        self.search(directory, self.by)
      else:
        self.state, self.said = "idle", (SV.NO_SCRATCH, "")
        self.changed()
    in_background(self.app, scratch_dir, got, group=self.group("dir"), connection=self.connection())

  def search(self, directory, by):
    """The search of the user's oldest files in directory (by "atime" or "mtime") -> whether it started (not while
    one runs: Abort first)"""
    directory = (directory or "").strip()
    if not directory or self.worker is not None or self.ended:
      return False
    self.directory, self.by = directory, by if by in ("atime", "mtime") else "atime"
    started = time.monotonic()
    self.state, self.said, self.aborted = "searching", (SV.searching(directory), "yellow"), None
    def found(result):
      if self.worker is not worker or self.ended:
        return
      self.worker = None
      if result is not None:
        result["seconds"] = time.monotonic() - started
        self.result = result
      self.state = "done" if self.result is not None else "idle"
      self.changed()
    by_ = self.by
    worker = self.worker = in_background(self.app, lambda: oldest_files(directory, by_), found, group=self.group("search"),
                                         connection=self.connection())
    self.changed()
    return True

  def abort(self, by=None, page=None):
    """Abort the search that runs, for every view (the find is stopped on the cluster) -> whether one ran"""
    if self.worker is None:
      return False
    self.worker.abort.set()
    self.worker = None
    self.state, self.said, self.aborted = "aborted", (SV.ABORTED, "yellow"), (by, page)
    if by is not None:
      log.info(f"{self.cluster.name}: the search of old files in {self.directory} aborted {where_text(by)}{which_phone(by)}")
    self.changed()
    return True

  def touch(self, paths, what, directory=None, exclude="", by=None, page=None):
    """Touch the paths (directory: every file of the user there, without those exclude matches): logged with who did
    it, told to every view, then the search runs again"""
    self.touching = True
    self.changed()
    name = self.cluster.name # (where: the directory of the result touched; the search's may be another's new one)
    where = directory if directory is not None else (self.result or {}).get("directory") or self.directory
    def done(result):
      self.touching = False
      if result is not None:
        count, error = result
        text, severity = SV.touched_text(count, error)
        log.info(f"{name}: {text} in {where} {where_text(by)}{which_phone(by)}" + (f" (all, except those matching {exclude})" if directory is not None and exclude else
                                                                  " (all)" if directory is not None else ""))
        self.app.scratch_touched(self.cluster, text, severity, by, page)
      if self.ended:
        return
      self.changed()
      if result is not None:
        self.search(self.directory, self.by)
    in_background(self.app, lambda: touch_files(paths, what, directory, exclude), done, group=self.group("touch"),
                  connection=self.connection())

  def end(self):
    """No view shows it any more: the find stops (on the cluster too)"""
    self.ended = True
    if self.worker is not None:
      self.worker.abort.set()
      self.worker = None

  def status(self, own_abort=False):
    """(text, style) the views say while no result says it; an Abort of another view: with who did it"""
    if self.touching:
      return SV.TOUCHING, "yellow"
    if self.state == "aborted" and self.aborted is not None and not own_abort:
      return f"{SV.ABORTED} {where_text(self.aborted[0])}", "yellow"
    return self.said
