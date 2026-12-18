"""The HDF5 viewer"""

import os
import threading

from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import (
  DataTable, Input, Markdown, Static, Tree
)


from ...cluster.remote import (
  command_exists, conn, fs_getsize, fs_isfile, in_background, RemoteFile, run
)
from ...cluster.paths import is_hdf5
from ..widgets import crumb_title
from .base import SplitScreen
from .files import FileScreen, register_file_view
from ... import h5view
from ...h5view import ( # noqa: F401 (moved to slurp/h5view.py, for both frontends: their names here as before)
  H5_COLS, H5_MEMBERS, H5_ROWS, MARKDOWN_SUFFIXES, h5_label, h5_link_target, h5_value, list_group, markdown_value, open_h5,
  parse_selection, read_scalar, window
)

def open_hdf5(app, crumbs, path, bases=(), env=None):
  """Browse an HDF5 file, or without h5py show its structure as printed by h5dump -H (runs in a worker)"""
  try:
    import h5py # noqa: F401
  except ImportError:
    if command_exists(h5view.FALLBACK[0]):
      cmd = h5view.fallback_command(path)
      text = run(cmd)
      def show():
        app.open_window(FileScreen([*crumbs, os.path.basename(path)], text=text, refresher=lambda: run(cmd), bases=bases, env=env))
        app.notify(h5view.FALLBACK_NOTE, severity="warning")
      return show
    return lambda: app.notify(h5view.no_h5py(path), severity="warning")
  return lambda: app.open_window(H5Screen(crumbs, path, bases=bases, env=env))

def describe_item(file, path, kind):
  """Info text of a group, dataset or named type"""
  return Text.assemble(*h5view.describe_item(file, path, kind))

def dataset_page(file, path, text, row0, col0):
  """The rows and columns of a page of a dataset, read from the file (only that part):
  {"shape", "nfields", "rows", "columns", "status"} (rows None: nothing to show in a table)"""
  page = h5view.dataset_page(file, path, text, row0, col0)
  return dict(page, status=Text.assemble(*page["status"]))

class H5Screen(SplitScreen):
  """HDF5 browser: tree of groups and datasets, info and attributes of the selected one, and a table of its data.
  The file is read where it is: on a cluster only the parts shown, over the SSH session (a RemoteFile), never copied.
  Every h5py call runs in a worker (one at a time); the UI shows the results."""
  icon_name = "hdf5" # (of its subtab)
  SHOW_BACK = True
  BINDINGS = [
    Binding("escape", "back", "Back"),
    Binding("s", "selection", "Selection"),
    Binding("left_square_bracket", "page(-1, 0)", "Rows ↑", key_display="["),
    Binding("right_square_bracket", "page(1, 0)", "Rows ↓", key_display="]"),
    Binding("left_curly_bracket", "page(0, -1)", "Cols ←", key_display="{"),
    Binding("right_curly_bracket", "page(0, 1)", "Cols →", key_display="}"),
    Binding("r", "reload", "Reload"),
  ]

  def __init__(self, crumbs, path, start="/", bases=(), env=None):
    super().__init__()
    self.path = path
    self.crumbs = [*crumbs, os.path.basename(path)]
    self.start = start
    self.bases, self.env = list(bases), env
    self.file = None
    self.fobj = None      # the RemoteFile of a file on a cluster
    self.connection = None
    self.lock = threading.Lock() # h5py calls, one at a time
    self.listings = {}    # group path -> (items, not listed)
    self.current = None   # data of the selected tree node
    self.page = None      # the last page read of the selected dataset
    self.dataset_selections = {} # dataset path -> selection text typed for it
    self.row0 = self.col0 = 0
    self.file_size = None

  def compose_left(self):
    yield Static(id="hstatus")
    with Horizontal(id="hbody"):
      yield Tree(os.path.basename(self.path), id="htree", data={"path": "/", "kind": "group"})
      with Vertical(id="hright"):
        with VerticalScroll(id="hinfo"):
          yield Static(id="hinfotext")
        yield Markdown(id="hmarkdown")
        yield Input(id="hslice", placeholder=h5view.SELECTION_PLACEHOLDER)
        yield Static(id="hpage")
        yield DataTable(id="hdata", zebra_stripes=True)

  def on_mount(self):
    self.sub_title = crumb_title(self.crumbs)
    self.connection = conn()
    self.query_one("#htree", Tree).show_root = True
    self.action_reload(first=True)
    self.query_one("#htree").focus()

  def on_unmount(self):
    # in a thread: a worker may hold the lock while it waits for the cluster
    threading.Thread(target=self.close_file, daemon=True).start()

  def close_file(self):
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

  def h5(self, task, done, group="h5"):
    """task(file) in a worker, h5py calls one at a time; done(result) on the UI thread"""
    def run_it():
      with self.lock:
        if self.file is None:
          raise OSError("the file is not open")
        return task(self.file)
    in_background(self, run_it, done, group=group, connection=self.connection)

  def status_text(self, extra=""):
    return h5view.status_text(self.path, self.file_size, self.fobj, extra)

  # --------------------------------------------------------------- tree
  def action_reload(self, first=False):
    """(Re)open the file and rebuild the tree with the same groups expanded and the same item selected"""
    tree = self.query_one("#htree", Tree)
    expanded = set()
    if not first:
      stack = [tree.root]
      while stack:
        node = stack.pop()
        if node.is_expanded and node.data and node.data["kind"] == "group":
          expanded.add(node.data["path"])
        stack.extend(node.children)
    target = self.start if first else (self.current or {}).get("path", "/")
    self.query_one("#hstatus", Static).update(f"{self.path} · opening …")
    connection = self.connection
    def open_and_list():
      """open the file (on a cluster: through a RemoteFile) and list the groups to show"""
      import h5py
      self.close_file()
      with self.lock:
        size = fs_getsize(self.path)
        if connection is not None:
          fobj = RemoteFile(connection, self.path, size)
          try:
            file = h5py.File(fobj, "r")
          except Exception as e:
            raise OSError(f"cannot read the HDF5 file over SSH ({e}); run slurp on the cluster to inspect it") from None
        else:
          fobj, file = None, open_h5(self.path)
        self.file, self.fobj, self.file_size = file, fobj, size
        listings = {}
        wanted = {"/", *expanded}
        parts = [p for p in (target or "/").split("/") if p]
        wanted.update("/" + "/".join(parts[:i]) for i in range(len(parts)))
        for gpath in sorted(wanted, key=lambda p: p.count("/")):
          try:
            if isinstance(file.get(gpath, getlink=False), h5py.Group):
              listings[gpath] = list_group(file, gpath)
          except Exception as e:
            listings[gpath] = ([{"path": gpath, "kind": "error", "error": str(e), "label": h5_label("cannot list", "error", f": {e}")}], 0)
        return listings
    def opened(listings):
      if listings is None:
        self.query_one("#hstatus", Static).update(Text(f"{self.path} · cannot open", style="red"))
        self.show_message(Text(f"cannot open {self.path}", style="red"))
        return
      self.listings = listings
      tree.clear()
      tree.root.data = {"path": "/", "kind": "group"}
      self.add_children(tree.root)
      tree.root.expand()
      for p in sorted(expanded, key=lambda p: p.count("/")):
        node = self.find_node(p)
        if node is not None:
          self.add_children(node)
          node.expand()
      self.goto(target)
      self.query_one("#hstatus", Static).update(self.status_text())
    in_background(self, open_and_list, opened, group="h5-open", connection=connection)

  def add_children(self, node):
    """Tree nodes for the members of a group, from its listing (listed before, in a worker)"""
    data = node.data
    if not data or data["kind"] != "group" or data.get("loaded") or data["path"] not in self.listings:
      return False
    data["loaded"] = True
    items, more = self.listings[data["path"]]
    for item in items:
      label = Text.assemble(*item["label"])
      if item["kind"] == "group":
        node.add(label, data=dict(item))
      else:
        node.add_leaf(label, data=dict(item))
    if more:
      node.add_leaf(Text(f"… {more} more members not listed", style="dim"), data=None)
    return True

  def load_children(self, node):
    """The members of a group: from its listing, or listed in a worker first"""
    data = node.data
    if not data or data["kind"] != "group" or data.get("loaded"):
      return
    if self.add_children(node):
      return
    gpath = data["path"]
    node.set_label(Text.assemble(*h5_label(data.get("name", gpath), "group", "  listing …")))
    def listed(result):
      if result is None:
        return
      self.listings[gpath] = result
      node.set_label(Text.assemble(*h5_label(data.get("name", "") or os.path.basename(self.path), "group")) if gpath != "/" else
                     Text(os.path.basename(self.path)))
      self.add_children(node)
      self.query_one("#hstatus", Static).update(self.status_text())
    self.h5(lambda f: list_group(f, gpath), listed, group=f"h5-list-{gpath}")

  def find_node(self, path, expand=False):
    """Tree node of a path (from the groups listed so far); with expand, the groups on the way are expanded"""
    node = self.query_one("#htree", Tree).root
    for name in [p for p in path.split("/") if p]:
      self.add_children(node)
      if expand:
        node.expand()
      child = next((c for c in node.children if c.data and c.data.get("name") == name), None)
      if child is None:
        return node if expand else None
      node = child
    return node

  def goto(self, path):
    """Select a path in the tree; groups on the way that are not listed yet are listed first (in a worker)"""
    import h5py
    parts = [p for p in (path or "/").split("/") if p]
    missing = [g for g in ("/" + "/".join(parts[:i]) for i in range(len(parts))) if g not in self.listings]
    if missing:
      def list_them(file):
        found = {}
        for g in missing:
          if isinstance(file.get(g, getlink=False), h5py.Group):
            found[g] = list_group(file, g)
        return found
      def listed(found):
        if found:
          self.listings.update(found)
          self.goto(path)
      self.h5(list_them, listed, group="h5-goto")
      return
    node = self.find_node(path or "/", expand=True)
    tree = self.query_one("#htree", Tree)
    self.call_after_refresh(lambda: tree.move_cursor(node))
    self.show(node.data)

  @on(Tree.NodeExpanded, "#htree")
  def expanded(self, event):
    event.stop()
    self.load_children(event.node)

  @on(Tree.NodeHighlighted, "#htree")
  def highlighted(self, event):
    event.stop()
    if event.node.data and event.node.data is not self.current:
      self.show(event.node.data)

  @on(Tree.NodeSelected, "#htree")
  def selected(self, event):
    event.stop()
    data = event.node.data
    if data and data["kind"] == "external":
      target = h5_link_target(self.path, data["file"])
      def checked(ok):
        if ok:
          self.app.in_new_subtab(lambda: self.app.open_window(H5Screen(self.crumbs, target, start=data["target"], bases=self.bases,
                                                                       env=self.env)))
        elif ok is not None:
          self.notify(f"{target} of the external link does not exist or is no HDF5 file", severity="warning")
      in_background(self, lambda: fs_isfile(target) and is_hdf5(target), checked, group="link")
    elif data and data["kind"] == "dataset":
      self.query_one("#hdata").focus()

  # --------------------------------------------------------------- info and data
  def show_message(self, text):
    self.query_one("#hinfotext", Static).update(text)
    self.query_one("#hmarkdown").display = False
    self.show_table(None)

  def show(self, data):
    self.current, self.row0, self.col0, self.page = data, 0, 0, None
    if not data:
      return
    kind = data["kind"]
    if kind == "error":
      return self.show_message(Text(f"{data['path']}\n{data['error']}", style="red"))
    if kind == "external":
      target = h5_link_target(self.path, data["file"])
      return self.show_message(Text.assemble(*h5view.external_parts(data, target)))
    self.query_one("#hinfotext", Static).update(Text(f"{data['path']}\nreading …", style="dim"))
    if kind == "dataset":
      self.query_one("#hslice", Input).value = self.dataset_selections.get(data["path"], "")
    text = self.query_one("#hslice", Input).value if kind == "dataset" else ""
    row0, col0 = self.row0, self.col0
    def read(file):
      info = describe_item(file, data["path"], kind)
      page = dataset_page(file, data["path"], text, row0, col0) if kind == "dataset" else None
      markdown = markdown_value(file, data["path"]) if kind == "dataset" else None
      return info, page, markdown
    def shown(result):
      if result is None or self.current is not data:
        return
      info, page, markdown = result
      self.query_one("#hinfotext", Static).update(info)
      md = self.query_one("#hmarkdown", Markdown)
      md.display = markdown is not None
      if markdown is not None: # a string named *.md: rendered
        md.update(markdown)
      self.show_page(page)
      self.query_one("#hstatus", Static).update(self.status_text())
    self.h5(read, shown, group="h5-show")

  def show_page(self, page):
    self.page = page
    if page is None or page["rows"] is None:
      return self.show_table(None)
    self.show_table(page["rows"], page["columns"], page["status"])

  def show_table(self, rows, columns=(), status=""):
    table = self.query_one("#hdata", DataTable)
    table.clear(columns=True)
    sliced = rows is not None and self.current and self.current["kind"] == "dataset"
    self.query_one("#hslice", Input).display = bool(sliced and self.page and self.page["shape"])
    self.query_one("#hpage", Static).update(status)
    self.query_one("#hpage", Static).display = bool(status)
    table.display = rows is not None
    if rows is None:
      return
    for c in columns:
      table.add_column(c)
    for label, cells in rows:
      table.add_row(*cells, label=label)

  def show_data(self):
    """Read the current page of the selected dataset (in a worker) and show it"""
    data = self.current
    if not data or data["kind"] != "dataset":
      return self.show_table(None)
    text, row0, col0 = self.query_one("#hslice", Input).value, self.row0, self.col0
    self.query_one("#hpage", Static).update(Text("reading …", style="dim"))
    def shown(page):
      if page is not None and self.current is data:
        self.show_page(page)
        self.query_one("#hstatus", Static).update(self.status_text())
    self.h5(lambda f: dataset_page(f, data["path"], text, row0, col0), shown, group="h5-page")

  @on(Input.Submitted, "#hslice")
  def selection_submitted(self, event):
    event.stop()
    if self.current:
      self.dataset_selections[self.current["path"]] = event.value
    self.row0 = self.col0 = 0
    self.show_data()
    self.query_one("#hdata").focus()

  def action_selection(self):
    inp = self.query_one("#hslice", Input)
    if inp.display:
      inp.focus()

  def action_page(self, rows, cols):
    if not self.current or self.current["kind"] != "dataset" or not self.page:
      return
    self.row0 = max(0, self.row0 + rows * H5_ROWS)
    self.col0 = max(0, self.col0 + cols * H5_COLS)
    page = self.page # do not page past the end (sizes of the selection from the last page read)
    if page.get("nrows"):
      self.row0 = min(self.row0, max(0, (page["nrows"] - 1) // H5_ROWS * H5_ROWS))
    ncols = page.get("ncols") or page.get("nfields") or 0
    self.col0 = min(self.col0, max(0, (ncols - 1) // H5_COLS * H5_COLS)) if ncols else 0
    self.show_data()

  def action_back(self):
    if self.focused is self.query_one("#hslice"):
      self.query_one("#htree").focus()
    else:
      self.pop_back()


register_file_view("HDF5", is_hdf5, open_hdf5)
