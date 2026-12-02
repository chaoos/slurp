"""The app's side of an HDF5 file in a browser (ui/webcore_h5.py) where the page's view (web/h5view.py) meets it,
against the real app: without h5py on the machine slurp runs on, h5dump -H's text from the tab (and why not, without
h5dump there); a file that is no HDF5 file, said as what failed; a group of more than H5_MEMBERS members listed in the
terminal's limit, the rest counted; an external link to a file that is there; the file read by one page while another
page's file of it is closed."""
import asyncio
import os

import pytest

from slurp import h5view
from slurp.ui.app import Slurp

from test_web_core_tabs import until, web_runs


def on_a_loop():
  try:
    asyncio.get_running_loop()
  except RuntimeError:
    return False
  return True


def test_without_h5py(check, monkeypatch, tmp_path):
  looked = [] # (whether h5py was looked for on a loop: its import, never there)
  monkeypatch.setattr(h5view, "has_h5py", lambda: looked.append(on_a_loop()) or False)
  bin_dir = tmp_path / "bin"
  bin_dir.mkdir()
  dump = bin_dir / "h5dump"
  dump.write_text('#!/bin/sh\necho "HDF5 \\"$2\\" {"\necho "GROUP \\"/\\" {"\necho "}"\necho "}"\n')
  dump.chmod(0o755)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, _server = web_runs(app)
      local = app.clusters[0]
      monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
      answer = await core.h5_open(local.uid, "/x/data.h5", ("p1", "hdf5 /x/data.h5 /"))
      check("no h5py: h5dump -H's text of the tab's machine, the note, the command (the pager runs it again)",
            answer == {"fallback": 'HDF5 "/x/data.h5" {\nGROUP "/" {\n}\n}\n', "note": h5view.FALLBACK_NOTE, "command": ["h5dump", "-H", "/x/data.h5"]}
            and not core.h5_files, answer)
      monkeypatch.setenv("PATH", "/nonexistent")
      answer = await core.h5_open(local.uid, "/x/data.h5", ("p1", "hdf5 /x/data.h5 /"))
      check("…and no h5dump there: why not", answer == {"missing": h5view.no_h5py("/x/data.h5")}, answer)
      check("h5py looked for off the loop (its first import takes a while)", looked == [False, False], looked)
  asyncio.run(main())


def test_what_the_view_meets(check, tmp_path):
  h5py = pytest.importorskip("h5py")
  import numpy as np
  path, other, bad = str(tmp_path / "data.h5"), str(tmp_path / "other.h5"), str(tmp_path / "bad.h5")
  with h5py.File(path, "w") as f:
    many = f.create_group("many")
    for i in range(h5view.H5_MEMBERS + 3):
      many.create_group(f"g{i:05d}")
    f["link"] = h5py.ExternalLink("other.h5", "/x")
  with h5py.File(other, "w") as f:
    f["x"] = np.arange(5)
  with open(bad, "w") as f:
    f.write("not an HDF5 file\n")
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, server = web_runs(app)
      local = app.clusters[0]
      answer = await core.h5_open(local.uid, bad, ("p1", f"hdf5 {bad} /"))
      check("a file that is no HDF5 file: what failed, nothing kept open", set(answer) == {"error"} and "opening an HDF5 file failed" in answer["error"]
            and not core.h5_files, answer)
      opened = await core.h5_open(local.uid, path, ("p1", f"hdf5 {path} /"))
      handle = opened["handle"]
      listed = await core.h5_list(handle, ["/many"])
      items, more = listed["/many"]
      check("a group of thousands: the terminal's limit listed, the rest counted", len(items) == h5view.H5_MEMBERS and more == 3
            and items[0]["path"] == "/many/g00000", (len(items), more))
      check("an external link to a file that is there: its path", await core.h5_link(local.uid, path, "other.h5") == other)
      second = (await core.h5_open(local.uid, path, ("p2", f"hdf5 {path} /")))["handle"]
      server.pages.pop("p2", None) # (the second page gone)
      await until(pilot, lambda: second not in core.h5_files, 3)
      shown = await core.h5_show(handle, "/many", "group")
      check("…one page's file closed with its page: the other's reads on", second not in core.h5_files
            and "group with 5003 members" in "".join(t for t, _ in shown["info"]), shown)
      await core.h5_close(handle)
      check("closed by its view", not core.h5_files)
  asyncio.run(main())
