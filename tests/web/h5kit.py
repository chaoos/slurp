"""Helpers of the HDF5 view's web tests (test_h5view_page.py): an HDF5 file of the test's (as the lab's,
tests/e2e/web_stage4_lab.py's h5_file), and the fake core answering the h5_* commands from such files as the app does
(ui/webcore_h5.py over slurp/h5view.py's reading, here in the test's process), recorded in core.calls as
fake_stage4.py's; hold: an asyncio.Event they wait for (None: they answer at once)."""
import itertools
import os

from slurp import h5view as HV


def h5_file(path):
  """An HDF5 file: a group with an attribute, a 300 × 60 dataset, a compound one, a scalar, a string named notes.md, an
  external link (other.h5:/x, there), one to a file that is not there -> its path"""
  import h5py
  import numpy as np
  path = str(path)
  with h5py.File(path, "w") as f:
    f["results/big"] = np.arange(300 * 60, dtype="int64").reshape(300, 60)
    f["results"].attrs["unit"] = "m"
    f["results/table"] = np.array([(i, i * 0.5) for i in range(10)], dtype=[("step", "i4"), ("energy", "f8")])
    f["one"] = 42
    f["notes.md"] = "# Run notes\n\nall **fine**, see [the wiki](https://wiki.example.org/runs) and [x](javascript:alert(1))"
    f["other"] = h5py.ExternalLink("other.h5", "/x")
    f["gone"] = h5py.ExternalLink("gone.h5", "/y")
  with h5py.File(os.path.join(os.path.dirname(path), "other.h5"), "w") as f:
    f["x"] = np.arange(5)
  return path


class Reader:
  """The core's h5_* commands, answered from the files themselves (the app's reading)"""

  def __init__(self, core):
    self.core = core
    self.handles = itertools.count(7)
    self.files = {} # handle -> (path, h5py file)
    self.hold = None
    self.closed = []
    for name in ("h5_open", "h5_list", "h5_show", "h5_page", "h5_reload", "h5_status", "h5_link", "h5_close"):
      setattr(core, name, getattr(self, name))

  async def wait(self):
    if self.hold is not None:
      await self.hold.wait()

  def status(self, handle):
    path, _ = self.files[handle]
    return HV.status_text(path, os.path.getsize(path), web=True)

  async def h5_open(self, uid, path, viewer, start="/"):
    self.core.calls.append(("h5_open", uid, path, tuple(viewer), start))
    await self.wait()
    if self.core.cluster(uid) is None:
      return None
    try:
      file = HV.open_h5(path)
    except OSError as e:
      return {"error": f"opening an HDF5 file failed: {e}"}
    handle = next(self.handles)
    self.files[handle] = (path, file)
    return {"handle": handle, "status": self.status(handle), "listings": HV.listings_of(file, HV.groups_to(start))}

  def file(self, handle):
    return self.files[handle][1] if handle in self.files else None

  async def h5_list(self, handle, groups):
    self.core.calls.append(("h5_list", handle, sorted(groups)))
    await self.wait()
    file = self.file(handle)
    return {"error": "the file is not open"} if file is None else HV.listings_of(file, set(groups))

  async def h5_show(self, handle, path, kind, selection="", row0=0, col0=0):
    self.core.calls.append(("h5_show", handle, path, kind, selection, row0, col0))
    await self.wait()
    file = self.file(handle)
    if file is None:
      return {"error": "the file is not open"}
    page = HV.dataset_page(file, path, selection, row0, col0, web=True) if kind == "dataset" else None
    markdown = HV.markdown_value(file, path) if kind == "dataset" else None
    return {"info": list(HV.describe_item(file, path, kind)), "page": page, "markdown": markdown, "status": self.status(handle)}

  async def h5_page(self, handle, path, selection="", row0=0, col0=0):
    self.core.calls.append(("h5_page", handle, path, selection, row0, col0))
    await self.wait()
    file = self.file(handle)
    return {"error": "the file is not open"} if file is None else HV.dataset_page(file, path, selection, row0, col0, web=True)

  async def h5_reload(self, handle, expanded=(), target="/"):
    self.core.calls.append(("h5_reload", handle, sorted(expanded), target))
    await self.wait()
    if handle not in self.files:
      return {"error": "the file is not open"}
    path, file = self.files[handle]
    file.close()
    file = HV.open_h5(path)
    self.files[handle] = (path, file)
    return {"status": self.status(handle), "listings": HV.listings_of(file, HV.groups_to(target, expanded))}

  async def h5_status(self, handle):
    return self.status(handle) if handle in self.files else ""

  async def h5_link(self, uid, path, filename):
    import h5py
    self.core.calls.append(("h5_link", uid, path, filename))
    await self.wait()
    target = HV.h5_link_target(path, filename)
    return target if os.path.isfile(target) and h5py.is_hdf5(target) else None

  async def h5_close(self, handle):
    self.core.calls.append(("h5_close", handle))
    path_file = self.files.pop(handle, None)
    if path_file is not None:
      path_file[1].close()
      self.closed.append(handle)

  def close_all(self):
    for _, file in self.files.values():
      file.close()
    self.files.clear()


def calls(core, name):
  """The core's calls of that command (without the name)"""
  return [c[1:] for c in core.calls if c[0] == name]
