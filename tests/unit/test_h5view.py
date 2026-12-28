"""h5view (neutral, both frontends): an HDF5 file read in pages (the terminal's limits), its groups listed, an item
described, the paging named by keys (terminal) or by buttons (web)"""
import pytest

from slurp import h5view as H

h5py = pytest.importorskip("h5py")


def test_reading(check, tmp_path):
  import numpy as np
  path = str(tmp_path / "t.h5")
  with h5py.File(path, "w") as f:
    f["data/big"] = np.arange(300 * 60).reshape(300, 60)
    f["data"].attrs["unit"] = "m"
    f["notes.md"] = "# Hello"
    f["one"] = 7
    f["ext"] = h5py.ExternalLink("other.h5", "/x")
  f = H.open_h5(path)
  items, more = H.list_group(f, "/")
  check("the members, kinds and labels", [(i["name"], i["kind"]) for i in items] == [("data", "group"), ("ext", "external"), ("notes.md", "dataset"), ("one", "dataset")]
        and more == 0, items)
  page = H.dataset_page(f, "/data/big", "", 0, 0)
  check("a page: 200 rows × 50 columns at most", len(page["rows"]) == H.H5_ROWS and len(page["columns"]) == H.H5_COLS and page["nrows"] == 300)
  check("…its status names the terminal's keys", "[ ]: page" in page["status"][0][0] and "{ }: page" in page["status"][0][0], page["status"])
  web = H.dataset_page(f, "/data/big", "", 200, 50, web=True)
  check("…the web's buttons; the last page", "Rows ↑ ↓: page" in web["status"][0][0] and len(web["rows"]) == 100 and web["columns"] == [str(i) for i in range(50, 60)],
        web["status"])
  check("a bad selection: red", H.dataset_page(f, "/data/big", "[1, 2, 3]", 0, 0)["status"][0][1] == "red")
  info = H.describe_item(f, "/data", "group")
  check("a description as parts", info[0] == ("/data", "bold") and any("unit" in t for t, _ in info), info)
  check("a markdown string", H.markdown_value(f, "/notes.md") == "# Hello")
  check("listings to a path", set(H.listings_of(f, H.groups_to("/data/big"))) == {"/", "/data"})
  check("values shortened", len(H.h5_value("x" * 1000)) == 300)
  check("the status line: the terminal's key, the web's words", "r: reload" in H.status_text(path, 10) and "reload it (e.g." in H.status_text(path, 10, web=True))
  f.close()


def test_the_terminal_keeps_its_names(check):
  from slurp.ui.screens import hdf5 as T
  check("parse_selection, window, h5_value, … from the terminal's module", T.parse_selection is H.parse_selection and T.H5_ROWS == 200
        and T.H5_COLS == 50 and T.H5_MEMBERS == 5000 and T.list_group is H.list_group)
  check("the fallback without h5py: h5dump -H", H.fallback_command("/a.h5") == ["h5dump", "-H", "/a.h5"])
