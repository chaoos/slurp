"""The app's side of the web UI, for the HDF5 viewer (web/h5view.py): commands of WebCore (ui/webui.py).

A page's HDF5 view opens a file of a tab (h5_open: on a cluster through a RemoteFile over the tab's SSH session, only
the parts read; never copied); the open file is kept here, in slurp's process, under a handle, until its view closes it
(h5_close), or its page is gone (h5_pages, each second). Every h5py call runs in a worker bound to the tab's
connection, one at a time per open file (its lock), never on a loop; what comes back is plain data (slurp/h5view.py):
a group's members (at most H5_MEMBERS), an item's description, a page of a dataset (H5_ROWS × H5_COLS at most, values
shortened): never a whole dataset. Without h5py on the machine slurp runs on: h5dump -H on the cluster, its text."""

import asyncio
import itertools
import threading

from .. import h5view as H
from ..cluster import remote

_handles = itertools.count(1)


class OpenFile:
  """A file a page's view has open"""

  def __init__(self, uid, path, viewer, connection):
    self.uid, self.path, self.viewer, self.connection = uid, path, tuple(viewer), connection
    self.lock = threading.Lock() # (h5py calls, one at a time)
    self.file = self.fobj = self.size = None
    self.closed = False

  def close(self):
    """(a thread: a worker may hold the lock while it waits for the cluster)"""
    self.closed = True
    def close():
      with self.lock:
        if self.file is not None:
          try:
            self.file.close()
          except Exception:
            pass
          self.file = None
        if self.fobj is not None:
          self.fobj.close()
          self.fobj = None
    threading.Thread(target=close, daemon=True, name="closing an HDF5 file").start()

  def status(self):
    return H.status_text(self.path, self.size, self.fobj, web=True)


class H5Commands:
  """(a part of WebCore: self.app, self.call, self.on_tab are WebCore's; self.h5_files: handle -> OpenFile)"""

  async def in_tab_worker(self, uid, work, group, name):
    """work() in a worker bound to the tab's connection (never on a loop) -> {"done", "result", "notices"}, None: the
    tab is closed"""
    from .webcore_actions import ChangeFor
    def start(cluster):
      asker = ChangeFor(self.app)
      def body():
        result = work()
        asker.finish(True, result)
        return result
      remote.start_worker(asker, body, group, exclusive=False, connection=cluster.connection if cluster.destination else None, name=name)
      return asker.answer
    answer = await self.call(self.on_tab, uid, start)
    return None if answer is None else await asyncio.wrap_future(answer)

  async def h5_open(self, uid, path, viewer, start="/"):
    """Open an HDF5 file of the tab for a page's view (viewer: (its client id, a name)): {"handle", "status": the line
    over its tree, "listings": {group path: (members, how many not listed)} of the groups to start (start: the path to
    show)}; without h5py on the machine slurp runs on: {"fallback": h5dump -H's text, "note", "command"} (the cluster has
    h5dump) or {"missing": what to say}; {"error": what failed}; None: the tab is closed"""
    if not await asyncio.to_thread(H.has_h5py): # (its first import takes a while: never on NiceGUI's loop)
      def fallback():
        if not remote.command_exists(H.FALLBACK[0]):
          return {"missing": H.no_h5py(path)}
        command = H.fallback_command(path)
        return {"fallback": remote.run(command), "note": H.FALLBACK_NOTE, "command": command}
      answer = await self.in_tab_worker(uid, fallback, "h5-fallback", "h5dump -H")
      return None if answer is None else answer["result"] if answer["done"] else {"error": error_of(answer)}
    cluster = self.cluster(uid)
    if cluster is None:
      return None
    opened = OpenFile(uid, path, viewer, cluster.connection if cluster.destination else None)
    def open_it():
      with opened.lock:
        size = remote.fs_getsize(path)
        file, fobj = H.open_file(path, opened.connection, size)
        opened.file, opened.fobj, opened.size = file, fobj, size
        return H.listings_of(file, H.groups_to(start))
    answer = await self.in_tab_worker(uid, open_it, f"h5-open {path}", "opening an HDF5 file")
    if answer is None or not answer["done"]:
      opened.close()
      return None if answer is None else {"error": error_of(answer)}
    handle = next(_handles)
    self.h5_files[handle] = opened
    return {"handle": handle, "status": opened.status(), "listings": answer["result"]}

  async def h5_call(self, handle, task, name):
    """task(file) for the open file: one h5py call at a time, in a worker bound to its tab's connection -> its result,
    or {"error": what failed} (the file was closed: "the file is not open")"""
    opened = self.h5_files.get(handle)
    if opened is None or opened.closed:
      return {"error": "the file is not open"}
    def work():
      with opened.lock:
        if opened.file is None:
          raise OSError("the file is not open")
        return task(opened.file)
    answer = await self.in_tab_worker(opened.uid, work, f"h5 {handle}", name)
    if answer is None:
      return {"error": "its tab is closed"}
    return answer["result"] if answer["done"] else {"error": error_of(answer)}

  async def h5_list(self, handle, groups):
    """The members of groups (paths): {group path: (members, how many not listed)}"""
    return await self.h5_call(handle, lambda file: H.listings_of(file, set(groups)), "listing a group of an HDF5 file")

  async def h5_show(self, handle, path, kind, selection="", row0=0, col0=0):
    """An item chosen: {"info": its description (parts), "page": a page of a dataset (h5view.dataset_page, web=True; None
    for a group or a type), "markdown": the text of a string dataset named *.md (None: none), "status": the line over the
    tree}"""
    opened = self.h5_files.get(handle)
    def read(file):
      info = H.describe_item(file, path, kind)
      page = H.dataset_page(file, path, selection, row0, col0, web=True) if kind == "dataset" else None
      markdown = H.markdown_value(file, path) if kind == "dataset" else None
      return {"info": list(info), "page": page, "markdown": markdown, "status": opened.status() if opened else ""}
    return await self.h5_call(handle, read, "reading an HDF5 file")

  async def h5_page(self, handle, path, selection="", row0=0, col0=0):
    """A page of a dataset (h5view.dataset_page, web=True)"""
    return await self.h5_call(handle, lambda file: H.dataset_page(file, path, selection, row0, col0, web=True), "reading an HDF5 file")

  async def h5_reload(self, handle, expanded=(), target="/"):
    """Reload: the file opened again (a job may write it), its groups listed (the expanded ones and those on the way to
    target) -> {"status", "listings"} or {"error"}"""
    opened = self.h5_files.get(handle)
    if opened is None or opened.closed:
      return {"error": "the file is not open"}
    def reopen():
      with opened.lock:
        for old in (opened.file, opened.fobj):
          try:
            if old is not None:
              old.close()
          except Exception:
            pass
        opened.file = opened.fobj = None
        size = remote.fs_getsize(opened.path)
        file, fobj = H.open_file(opened.path, opened.connection, size)
        opened.file, opened.fobj, opened.size = file, fobj, size
        return H.listings_of(file, H.groups_to(target, expanded))
    answer = await self.in_tab_worker(opened.uid, reopen, f"h5 {handle}", "opening an HDF5 file")
    if answer is None or not answer["done"]:
      return {"error": "its tab is closed" if answer is None else error_of(answer)}
    return {"status": opened.status(), "listings": answer["result"]}

  async def h5_status(self, handle):
    """The line over the tree (the file, its size, what was read over SSH)"""
    opened = self.h5_files.get(handle)
    return opened.status() if opened is not None else ""

  async def h5_link(self, uid, path, filename):
    """An external link of the file at path: its file (relative to path), if it is there and an HDF5 file -> its
    path, None (said by the page: "… does not exist or is no HDF5 file"), {"error"}"""
    from ..cluster.paths import is_hdf5
    def check():
      target = H.h5_link_target(path, filename)
      return target if remote.fs_isfile(target) and is_hdf5(target) else None
    answer = await self.in_tab_worker(uid, check, "h5-link", "an external link")
    if answer is None:
      return {"error": "its tab is closed"}
    return answer["result"] if answer["done"] else {"error": error_of(answer)}

  async def h5_close(self, handle):
    """The view of the file closed: the file too"""
    opened = self.h5_files.pop(handle, None)
    if opened is not None:
      opened.close()

  def h5_pages(self, pages):
    """(each second) The files of pages that are gone are closed (a view's own end closes its file too)"""
    for handle, opened in list(self.h5_files.items()):
      if opened.viewer[0] not in pages:
        self.h5_files.pop(handle, None)
        opened.close()


def error_of(answer):
  """What a worker that failed said (its notice), or that it was aborted"""
  return answer["notices"][0][0] if answer.get("notices") else "aborted"
