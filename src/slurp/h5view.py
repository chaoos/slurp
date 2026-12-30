"""The HDF5 viewer's reading, for both frontends (the TUI: ui/screens/hdf5.py's H5Screen; the web UI: web/h5view.py):
open a file read-only (on a cluster through a RemoteFile over the tab's SSH session: only the parts read), list a
group (at most H5_MEMBERS), describe an item, read a page of a dataset (H5_ROWS × H5_COLS at most, values shortened by
h5_value): never a whole dataset. Every function here calls h5py: one at a time per open file, in a worker (never on a
UI's loop). No Textual, no Rich: a text with a style is parts, [(text, style)] with Rich's style names. Without h5py on
the machine slurp runs on, h5dump -H on the cluster prints the structure (FALLBACK)."""

import os

import humanize

from .cluster.remote import fs_expanduser

ROWS_HINT = {False: ", [ ]: page", True: ", Rows ↑ ↓: page"} # (the terminal's keys; the web: its buttons)
COLS_HINT = {False: ", { }: page", True: ", Cols ← →: page"}
SELECTION_PLACEHOLDER = "selection, e.g. [0, :, 10:20] or [..., 3] (Enter: apply)"
FALLBACK = ["h5dump", "-H"] # (the command: its path after it)
FALLBACK_NOTE = "h5py is not installed: showing the structure printed by h5dump -H"

def fallback_command(path):
  return [*FALLBACK, path]

def no_h5py(path):
  """What is said of an HDF5 file without h5py here and h5dump there"""
  return f"{path} is an HDF5 file: install h5py to browse it"

def has_h5py():
  """h5py can be imported on the machine slurp runs on"""
  try:
    import h5py # noqa: F401
  except ImportError:
    return False
  return True

H5_ROWS = 200       # rows of a dataset shown at a time
H5_COLS = 50        # columns (or fields of a compound type) shown at a time
H5_MEMBERS = 5000   # members of a group listed at most

def open_h5(path):
  """Open read-only without file locking, so files that a running job writes can be read too"""
  import h5py
  try:
    return h5py.File(path, "r", locking=False)
  except TypeError: # h5py < 3.5
    return h5py.File(path, "r")

def parse_selection(text, shape):
  """'[3, :, 10:20]' -> tuple with an int or a slice for every axis ('...' and missing trailing axes: all)"""
  text = text.strip()
  if text.startswith("[") and text.endswith("]"):
    text = text[1:-1]
  parts = [p.strip() for p in text.split(",")] if text.strip() else []
  if parts.count("...") > 1:
    raise ValueError("only one ... allowed")
  if "..." in parts:
    i = parts.index("...")
    parts[i:i + 1] = [":"] * max(0, len(shape) - len(parts) + 1)
  if len(parts) > len(shape):
    raise ValueError(f"the dataset has {len(shape)} dimensions, not {len(parts)}")
  parts += [":"] * (len(shape) - len(parts))
  sel = []
  for p, n in zip(parts, shape):
    items = p.split(":")
    try:
      nums = [int(x) if x.strip() else None for x in items]
    except ValueError:
      nums = None
    if nums is None or len(nums) > 3 or (len(nums) == 1 and nums[0] is None):
      raise ValueError(f"'{p}' is not an index or a slice like 10:20 or ::2")
    if len(nums) == 1:
      if not -n <= nums[0] < n:
        raise ValueError(f"index {nums[0]} is out of range for size {n}")
      sel.append(nums[0] % n)
    else:
      nums += [None] * (3 - len(nums))
      if nums[2] is not None and nums[2] < 1:
        raise ValueError(f"only positive steps are supported: '{p}'")
      sel.append(slice(*nums))
  return tuple(sel)

def window(sel, shape, row0=0, col0=0):
  """Restrict the (at most two) sliced axes of a selection to the rows and columns shown.
  Returns the new selection and for each sliced axis (indices shown, number of indices selected)."""
  sel = list(sel)
  axes = [k for k, s in enumerate(sel) if isinstance(s, slice)]
  if len(axes) > 2:
    raise ValueError(f"{len(axes)} dimensions selected: fix all but two with an index, e.g. [0, :, :]")
  shown = []
  for k, start, limit in zip(axes, (row0, col0), (H5_ROWS, H5_COLS)):
    full = range(*sel[k].indices(shape[k]))
    part = full[start:start + limit]
    sel[k] = slice(part[0], part[-1] + 1, part.step) if len(part) else slice(0, 0)
    shown.append((part, len(full)))
  return tuple(sel), shown

def h5_value(v, width=300):
  """Short text for a value of an attribute or a cell"""
  import numpy as np
  if isinstance(v, bytes):
    s = v.decode("utf-8", errors="replace")
  elif isinstance(v, np.ndarray):
    if v.dtype.kind == "S":
      v = np.char.decode(v, "utf-8", errors="replace")
    s = np.array2string(v, threshold=20, edgeitems=3, max_line_width=10**6)
  else:
    s = str(v)
  s = s.replace("\n", " ")
  return s if len(s) <= width else s[:width - 1] + "…"

def h5_link_target(path, filename):
  """File name of an external link, relative to the file that has the link"""
  return os.path.normpath(os.path.join(os.path.dirname(path), fs_expanduser(filename)))

def h5_label(name, kind, extra=""):
  """The parts (text, style) of the label of a tree item"""
  if kind == "external":
    return [(name, "bold magenta"), (extra, "dim")]
  if kind == "error":
    return [(name, "red"), (extra or "  (cannot open)", "dim")]
  if kind == "group":
    return [(name + "/", "bold blue"), (extra, "dim")]
  return [(name, ""), (extra, "dim")]

def list_group(file, gpath):
  """The members of a group as plain data: ([{path, name, kind, label, ...}], members not listed)"""
  import h5py
  group = file[gpath]
  names = list(group)
  items = []
  for name in names[:H5_MEMBERS]:
    path = gpath.rstrip("/") + "/" + name
    item = {"path": path, "name": name}
    try:
      link = group.get(name, getlink=True)
    except Exception:
      link = None
    if isinstance(link, h5py.ExternalLink):
      item.update(kind="external", file=link.filename, target=link.path,
                  label=h5_label(name, "external", f"  ⇢ {link.filename}:{link.path}"))
      items.append(item)
      continue
    soft = f"  → {link.path}" if isinstance(link, h5py.SoftLink) else ""
    try:
      obj = group[name]
    except Exception as e:
      item.update(kind="error", error=f"broken link{soft}: {e}", label=h5_label(name, "error", soft))
      items.append(item)
      continue
    if isinstance(obj, h5py.Group):
      item.update(kind="group", label=h5_label(name, "group", soft))
    elif isinstance(obj, h5py.Dataset):
      shape = "scalar" if obj.shape == () else "empty" if obj.shape is None else "×".join(map(str, obj.shape))
      item.update(kind="dataset", label=h5_label(name, "dataset", f"{soft}  {shape} {obj.dtype}"))
    else:
      item.update(kind="datatype", label=h5_label(name, "datatype", f"{soft}  type"))
    items.append(item)
  return items, max(0, len(names) - H5_MEMBERS)

MARKDOWN_SUFFIXES = (".md", ".markdown", ".mdown", ".mkd")

def markdown_value(file, path):
  """The text of a scalar string dataset whose name ends in .md (or .markdown, ...), None for anything else"""
  import h5py
  if not path.lower().endswith(MARKDOWN_SUFFIXES):
    return None
  ds = file[path]
  if not isinstance(ds, h5py.Dataset) or ds.shape != () or h5py.check_string_dtype(ds.dtype) is None and ds.dtype.kind not in "SUO":
    return None
  value = ds.asstr()[()] if h5py.check_string_dtype(ds.dtype) else ds[()]
  if isinstance(value, bytes):
    value = value.decode("utf-8", errors="replace")
  return value if isinstance(value, str) else None

class Parts(list):
  """Parts, appended as Rich's Text is"""
  def append(self, text, style=""):
    super().append((text, style))

def describe_item(file, path, kind):
  """Info text of a group, dataset or named type (parts)"""
  obj = file[path]
  t = Parts()
  t.append(obj.name, style="bold")
  if kind == "group":
    t.append(f"\ngroup with {len(obj)} members")
  elif kind == "dataset":
    shape = "scalar" if obj.shape == () else "empty (no dataspace)" if obj.shape is None else " × ".join(map(str, obj.shape))
    t.append(f"\ndataset  {shape}  {obj.dtype}")
    if obj.dtype.names:
      t.append("\nfields: " + ", ".join(f"{n} {obj.dtype.fields[n][0]}" for n in obj.dtype.names))
    layout = f"chunks {obj.chunks}" if obj.chunks else "contiguous"
    filters = [f for f in (obj.compression and f"{obj.compression}" + (f"({obj.compression_opts})" if obj.compression_opts is not None else ""),
                           obj.shuffle and "shuffle", obj.fletcher32 and "fletcher32", obj.scaleoffset and "scaleoffset") if f]
    t.append(f"\n{layout}" + (", " + ", ".join(filters) if filters else ""))
    try:
      stored = obj.id.get_storage_size()
      t.append(f"\n{humanize.naturalsize(obj.nbytes)} of data, {humanize.naturalsize(stored)} on disk")
      if stored and obj.nbytes:
        t.append(f" (ratio {obj.nbytes / stored:.2g})")
    except Exception:
      pass
    if obj.fillvalue is not None and obj.shape:
      t.append(f"\nfill value {h5_value(obj.fillvalue)}")
    try:
      dims = [", ".join(d.keys()) or (d.label if d.label else "") for d in obj.dims]
      if any(dims):
        t.append("\ndimensions: " + " × ".join(d or "-" for d in dims))
    except Exception:
      pass
    if obj.shape == ():
      t.append("\nvalue: ", style="bold")
      t.append(read_scalar(obj))
  else:
    t.append(f"\nnamed datatype {obj.dtype}")
  try:
    attrs = list(obj.attrs)
  except Exception as e:
    t.append(f"\ncannot list the attributes: {e}", style="red")
    return t
  t.append(f"\n\n{len(attrs)} attribute{'s' if len(attrs) != 1 else ''}" + (":" if attrs else ""), style="bold" if attrs else "dim")
  for name in attrs:
    t.append(f"\n  {name}", style="bold")
    try:
      t.append(f" = {h5_value(obj.attrs[name])}")
    except Exception as e:
      t.append(f" (cannot read: {e})", style="red")
  return t

def read_scalar(obj):
  import h5py
  try:
    ds = obj.asstr() if h5py.check_string_dtype(obj.dtype) else obj
    return h5_value(ds[()], width=2000)
  except Exception as e:
    return f"cannot read: {e}"

def dataset_page(file, path, text, row0, col0, web=False):
  """The rows and columns of a page of a dataset, read from the file (only that part):
  {"shape", "nfields", "rows", "columns", "status": parts} (rows None: nothing to show in a table); web: the paging
  named by its buttons (the terminal's: its keys)"""
  import h5py
  ds = file[path]
  page = {"shape": ds.shape, "nfields": len(ds.dtype.names or ()), "rows": None, "columns": (), "status": []}
  if not ds.shape: # scalar or empty: shown in the info
    return page
  try:
    sel = parse_selection(text, ds.shape)
    sel, shown = window(sel, ds.shape, row0, col0)
  except ValueError as e:
    return dict(page, rows=[], status=[(str(e), "red")])
  if any(not len(part) for part, _ in shown):
    return dict(page, rows=[], status=[("nothing selected", "")])
  try:
    src = ds.asstr() if h5py.check_string_dtype(ds.dtype) else ds
    values = src[sel]
  except Exception as e:
    return dict(page, rows=[], status=[(f"cannot read: {e}", "red")])
  names = ds.dtype.names
  status = []
  if len(shown) == 0: # every axis fixed by an index: a single value
    return dict(page, rows=[("", [h5_value(values)])], columns=["value"])
  rows_part, nrows = shown[0]
  page["nrows"] = nrows
  status.append(f"rows {rows_part[0]}–{rows_part[-1]} ({len(rows_part)} of {nrows}" + ((ROWS_HINT[web]) if len(rows_part) < nrows else "") + ")")
  if len(shown) == 2:
    cols_part, ncols = shown[1]
    page["ncols"] = ncols
    columns = [str(i) for i in cols_part]
    status.append(f"columns {cols_part[0]}–{cols_part[-1]} ({len(cols_part)} of {ncols}" + ((COLS_HINT[web]) if len(cols_part) < ncols else "") + ")")
    rows = [(str(i), [h5_value(v, 60) for v in row]) for i, row in zip(rows_part, values)]
  elif names: # one axis of a compound type: a column per field
    fields = names[col0:col0 + H5_COLS]
    columns = list(fields)
    if len(names) > H5_COLS:
      status.append(f"fields {col0}–{col0 + len(fields) - 1} of {len(names)}{COLS_HINT[web]}")
    rows = [(str(i), [h5_value(v[f], 60) for f in fields]) for i, v in zip(rows_part, values)]
  else:
    columns = ["value"]
    rows = [(str(i), [h5_value(v, 200)]) for i, v in zip(rows_part, values)]
  return dict(page, rows=rows, columns=columns, status=[(" · ".join(status), "")] if status else [])


def status_text(path, size, fobj=None, extra="", web=False):
  """The line over the tree: the file, its size, how much was read over SSH, how to read it again"""
  size = humanize.naturalsize(size) if size is not None else "?"
  where = f" · read over SSH: {fobj.round_trips} reads, {humanize.naturalsize(fobj.bytes_read)}" if fobj is not None else ""
  again = "reload it" if web else "r: reload"
  return f"{path}  {size}{where} · {again} (e.g. while a job writes it){extra}"

def external_parts(data, target, web=False):
  """What an external link says of itself (parts)"""
  return [(data["path"], "bold"), ("\nexternal link to ", ""), (f"{data['target']}", "bold"), (" in ", ""), (target, "bold"),
          ("\na click opens it" if web else "\nEnter or click: open it", "")]

def open_file(path, connection, size):
  """The file opened (h5py), read-only: on a cluster (connection) through a RemoteFile -> (h5py file, the RemoteFile or
  None); OSError when it cannot be read"""
  import h5py
  from .cluster.remote import RemoteFile
  if connection is not None:
    fobj = RemoteFile(connection, path, size)
    try:
      return h5py.File(fobj, "r"), fobj
    except Exception as e:
      fobj.close()
      raise OSError(f"cannot read the HDF5 file over SSH ({e}); run slurp on the cluster to inspect it") from None
  return open_h5(path), None

def listings_of(file, wanted):
  """The groups of wanted that are groups, listed: {group path: list_group()}, an error as a listing of its own"""
  import h5py
  listings = {}
  for gpath in sorted(wanted, key=lambda p: p.count("/")):
    try:
      if isinstance(file.get(gpath, getlink=False), h5py.Group):
        listings[gpath] = list_group(file, gpath)
    except Exception as e:
      listings[gpath] = ([{"path": gpath, "kind": "error", "error": str(e), "label": h5_label("cannot list", "error", f": {e}")}], 0)
  return listings

def groups_to(path, expanded=()):
  """The groups to list to show path (and the expanded ones)"""
  wanted = {"/", *expanded}
  parts = [p for p in (path or "/").split("/") if p]
  wanted.update("/" + "/".join(parts[:i]) for i in range(len(parts)))
  return wanted
