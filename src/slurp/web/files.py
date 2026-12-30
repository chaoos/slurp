"""Files and directories in a browser (the TUI's ui/screens/files.py and its file views): a path opens in the fitting
view, in a subtab of this browser's on the tab (one per path: open already, its subtab is shown), decided in a worker
with the tab's connection (slurp/files.py's path_kind: on a cluster that takes round trips); a text that is not a file
(sacct's fields, a step's, a command's output) opens in the pager too.

The views (each in its module, made in its subtab's box: View(panel, box, path, **how)):
  dir       web/dirview.py       DirView       the directory window: listing, places, search, Shell here, downloads
  text      web/pager.py         Pager         the file window: a large file read in parts, follow, search, go to
  markdown  web/markdownview.py  MarkdownView  a Markdown file, rendered
  script    web/scriptview.py    ScriptView    a job script: its findings, Explain, Edit, Test, Submit
  core      web/coreview.py      CoreView      an ELF core dump: what it is from, GDB
  hdf5      web/h5view.py        H5View        an HDF5 file: its tree, an item, a page of a dataset (start: a path in it)
A text: Pager(panel, box, None, text=..., refresher=..., title=...).
how: crumbs (where it was opened from), bases and env (to resolve relative paths in it: a job's directory and
variables), follow (a log of a running job), at_end (a log: at its end), search (a directory: its search open)."""

import os

from .. import files
from .toast import toast
from .view import PathLabel

VIEWS = {"dir": ("dirview", "DirView"), "text": ("pager", "Pager"), "markdown": ("markdownview", "MarkdownView"),
         "script": ("scriptview", "ScriptView"), "core": ("coreview", "CoreView"), "hdf5": ("h5view", "H5View")}


def view_class(kind):
  import importlib
  module, name = VIEWS[kind]
  return getattr(importlib.import_module(f"{__package__}.{module}"), name)

class Unreachable:
  """The connection of a tab that cannot be reached (closed, not logged in): what is asked of it fails, said so (None
  would mean this machine: a path of the cluster read here instead)"""
  def __init__(self, destination, why):
    self.destination, self.why = destination, why

  def __getattr__(self, name):
    if name.startswith("__"):
      raise AttributeError(name)
    raise OSError(self.why)

def connection(panel):
  """The connection of the panel's tab (None: this machine); the tab's own, never the TUI's (remote.CURRENT); a tab
  closed meanwhile, or not connected: Unreachable"""
  cluster = panel.view.core.cluster(panel.uid)
  if cluster is None:
    return Unreachable((getattr(panel, "row", None) or {}).get("destination") or "its tab", "its tab is closed")
  if not cluster.destination:
    return None
  return cluster.connection or Unreachable(cluster.destination, f"not connected to {cluster.destination}")

def reachable(panel):
  """Whether the panel's tab can be reached now (else said so: its work would run on this machine)"""
  cluster = panel.view.core.cluster(panel.uid)
  if cluster is None:
    return False
  if cluster.destination and cluster.connection is None:
    toast(f"not connected to {cluster.destination}", type="warning", caption=cluster.name)
    return False
  return True

def ready(panel):
  """The panel's tab answers now (quietly: for what runs by itself, a poll, a follow): its connection there and ready
  (one that reconnects would hold a poll's worker for minutes, a closed one fails each time)"""
  cluster = panel.view.core.cluster(panel.uid)
  if cluster is None:
    return False
  return not cluster.destination or cluster.connection is not None and cluster.connection.ready

def scheduler(panel):
  """The workers of the panel (one scheduler per panel: they end with its page)"""
  from .workers import PageScheduler
  if getattr(panel, "file_scheduler", None) is None:
    panel.file_scheduler = PageScheduler(panel.view.client, panel.box)
  return panel.file_scheduler

def key_of(path):
  return f"path {os.path.normpath(path)}"

def icon_of(path, kind=None):
  """A subtab's icon: the concept of its kind of file (a directory: a folder)"""
  from ..resources.icons import file_kind
  if kind == "dir":
    return "folder"
  return {"hdf5": "hdf5", "markdown": "markdown", "script": "script", "core": "core"}.get(kind) or file_kind(os.path.basename(path))

def label_of(path, kind=None):
  """A subtab's label, as the TUI's: a file's name; a directory's whole path with its slash (two run1/ apart), 40
  characters at most (on a phone its end, as much as fits)"""
  if kind == "dir":
    path = os.path.normpath(path).rstrip("/") + "/"
    return PathLabel(path[:40], path)
  return (os.path.basename(os.path.normpath(path)) or path)[:40]

def open_path(panel, path, then=None, **how):
  """Open the path in its view (a subtab of this browser's on the panel's tab; open already: shown). Its subtab is
  shown at once, a spinner in it while what the path is is found out in a worker (open first, then fill); missing or
  binary: said so, the subtab goes. then(): after it opened, or said why not."""
  from ..cluster import remote
  if not reachable(panel):
    return
  key = key_of(path)
  if not panel.open_pending(key, label_of(path)): # (open already: shown)
    if then is not None:
      then()
    return
  def opened(kind):
    try:
      if kind in (None, "missing", "binary"):
        if panel.is_pending(key):
          panel.close_view(key)
      if kind is None: # (the worker failed: said so)
        return
      if kind == "missing":
        toast(f"{path} does not exist (yet)", type="warning")
      elif kind == "binary":
        toast(f"{path} is a binary file", type="warning")
      else:
        show(panel, kind, path, **how)
    finally:
      if then is not None:
        then()
  remote.in_background(scheduler(panel), lambda: files.path_kind(path), opened, group="open", name=f"opening {path}",
                       connection=connection(panel))

def show(panel, kind, path, **how):
  """The view of that kind for the path, in its subtab (made the first time; opened first: filled, unless it was
  closed meanwhile)"""
  cls = view_class(kind)
  key, label, icon = key_of(path), label_of(path, kind), icon_of(path, kind)
  make = lambda box: cls(panel, box, path, **how)
  if panel.is_pending(key):
    panel.fill_view(key, make, label=label, icon=icon)
  elif key not in panel.views:
    panel.open_view(key, make, label=label, icon=icon)

def open_transfer_path(panel, path, crumbs=()):
  """A path of a transfer in the panel's tab (the TUI's open_transfer_path; where: transferview.path_place): a folder
  in a directory view, a file in its view (one that cannot be shown: its folder, searched for it), a pattern (*.log)
  as its folder searched for it, a path that is not there (yet: a destination) as the nearest folder that is: said so.
  Its subtab is shown at once (open first, then fill); the place found elsewhere: that one's instead"""
  from .. import transferview as TV
  from ..cluster import remote
  if not reachable(panel):
    return
  first = key_of(path)
  if not panel.open_pending(first, label_of(path)): # (open already: shown)
    return
  def work():
    kinds = {}
    def shown(p):
      kinds[p] = files.path_kind(p)
      return kinds[p] != "binary"
    return TV.path_place(path, shown), kinds.get(path, "dir")
  def found(result):
    if panel.box.is_deleted:
      return
    if not panel.is_pending(first): # (closed meanwhile)
      return
    if result is None:
      panel.close_view(first)
      return
    (place, where, search), kind = result
    if place == "path":
      if key_of(where) != first:
        panel.close_view(first)
      show(panel, kind, where, crumbs=list(crumbs))
      return
    notice = TV.path_notice(path, where, search)
    if notice:
      cluster = panel.view.core.cluster(panel.uid)
      toast(notice, caption=cluster.name if cluster is not None else None, timeout=5000)
    cls = view_class("dir")
    key = key_of(where) + (f" {search}" if search else "")
    make = lambda box: cls(panel, box, where, crumbs=list(crumbs), search=search)
    if key == first:
      panel.fill_view(key, make, label=label_of(where, "dir"), icon="folder")
      return
    panel.close_view(first)
    panel.open_view(key, make, label=label_of(where, "dir"), icon="folder")
  remote.in_background(scheduler(panel), work, found, group="open", name=f"opening {path}", connection=connection(panel))

def open_text(panel, key, title, text, refresher=None, **how):
  """A text that is not a file (sacct's fields, a step's, a command's output: refresher() runs it again) in the pager,
  in a subtab of its own (key: one per text)"""
  cls = view_class("text")
  panel.open_view(f"text {key}", lambda box: cls(panel, box, None, text=text, refresher=refresher, title=title, **how),
                  label=title)

def download(panel, path):
  """The file to this browser's computer (Download): streamed from the cluster with the tab's connection
  (web/download.py)"""
  from .download import start
  start(panel, path)
