"""An HDF5 file in a browser (the terminal's H5Screen, ui/screens/hdf5.py), in a subtab of the tab's: the line of the
file (its size, what was read over SSH), its tree (web/h5tree.py: a group's members listed when it is first expanded,
that group's only, at most H5_MEMBERS, never the tree again whole), the item chosen (its description and attributes,
a scalar's value; a string dataset named *.md rendered), a page of a dataset (H5_ROWS × H5_COLS at most, values
shortened: never a whole dataset) with the terminal's paging and selection, Reload. An external link opens its file in
a subtab of its own, at the link's target.

The file is opened and read in slurp's process (ui/webcore_h5.py: in workers bound to the tab's connection, one h5py
call at a time per file); this view asks one thing at a time, and what a newer choice replaced before it was asked is
not asked. The file is closed when the subtab or the page goes. Without h5py on the machine slurp runs on: h5dump -H's
text in the pager (the terminal's file window), as the terminal."""

import asyncio
import os

from . import pull, theme
from .. import h5view as HV
from . import files, panes
from .help import help_button
from .job_actions import STYLES, show_parts, tell
from .busy import busy_click
from .viewbox import FILL

PAGING = [("Rows ↑", -1, 0), ("Rows ↓", 1, 0), ("Cols ←", 0, -1), ("Cols →", 0, 1)] # (the terminal's bindings' words)
MORE = "\0more" # (the key of a group's line "… n more members not listed")
FAILED = "\0error" # (the key of the line of a group that cannot be listed)
# a click on a link of a rendered *.md: a web address in a new browser tab, #… the heading of that name; none takes
# slurp's page away (markdownview.py's, without paths: the terminal opens none from an HDF5 file)
LINK = """(e) => { const a = e.target.closest('a'); if (!a) return; e.preventDefault();
  const href = a.getAttribute('href') || '';
  if (/^https?:/i.test(href)) { window.open(a.href, '_blank', 'noopener'); return; }
  if (href.startsWith('#')) {
    const slug = (t) => t.trim().toLowerCase().replace(/[^\\w\\- ]+/g, '').replace(/ /g, '-');
    const name = slug(decodeURIComponent(href.slice(1)));
    const h = [...e.currentTarget.querySelectorAll('h1, h2, h3, h4, h5, h6')].find((h) => slug(h.textContent) === name);
    if (h) h.scrollIntoView({block: 'start'}); } }"""


def node_parts(parts):
  return [{"t": text, "c": STYLES.get(style, "")} for text, style in parts if text]

def failed(answer):
  """What a command of the core said failed (None: it did not)"""
  return answer["error"] if isinstance(answer, dict) and isinstance(answer.get("error"), str) else None

def link_target(path, filename):
  """The file of an external link as the page says it (a name with ~ is expanded on the cluster, when it is opened)"""
  return filename if filename.startswith("~") else HV.h5_link_target(path, filename)


class H5View:
  """The HDF5 file at path in a subtab of the panel's tab (web/files.py's VIEWS["hdf5"]: made in its box as every file
  view: View(panel, box, path, **how)); start: the path in the file to show first (an external link's target)"""

  def __init__(self, panel, box, path, start="/", crumbs=(), bases=(), env=None, **how):
    from nicegui import background_tasks, ui
    from .hub import when_gone
    self.panel, self.path, self.start = panel, path, start or "/"
    self.core, self.client = panel.view.core, panel.view.client
    self.crumbs = [*crumbs, os.path.basename(path)]
    self.bases, self.env = list(bases), env
    self.viewer = (self.client.id, f"hdf5 {path} {self.start}")
    self.handle = None     # the file open in slurp's process (ui/webcore_h5.py)
    self.over = False      # the view ended (its subtab closed, its page gone)
    self.lock = asyncio.Lock() # (one question of the file at a time)
    self.seq = 0           # (the choice the right side shows: what an older one asked is dropped)
    self.items = {}        # tree key -> the item (h5view.list_group's) of every node sent
    self.expanded = []     # the keys of the groups expanded in the browser
    self.tree = None
    self.current = None    # the item chosen
    self.page = None       # the last page read of the dataset chosen
    self.row0 = self.col0 = 0
    self.selections = {}   # dataset path -> the selection applied to it
    self.pager = None      # without h5py: h5dump -H's text in the pager
    self.opening = False   # (the file is being opened: Reload waits for it)
    self.panes = panes.Panes() # (a phone shows the tree, with the group chosen under it; any other item in its place)
    with box:
      with ui.column().classes(f"w-full gap-1 {FILL}") as self.box:
        with ui.row().classes("items-center gap-2 w-full no-wrap slurp-bar"):
          with ui.element("div").classes("slurp-line"): # (the status sets its own classes)
            self.status = ui.label("").style("word-break: break-all")
          self.panes.contents()
          ui.space()
          self.reload_button = ui.button("Reload", icon=theme.icon("reload"), on_click=busy_click(self.reload)).props("no-caps dense flat") \
            .tooltip("open the file again (e.g. while a job writes it)")
          pull.reloads(self.reload_button, self.reload, lambda: self.opening)
          help_button("H5Screen")
        with self.panes.row() as self.body:
          self.tree_box = ui.column().classes(f"shrink-0 gap-0 {panes.LIST}") \
            .style("width: 24rem; max-width: 40%; max-height: 75dvh; overflow: auto; border: 1px solid var(--s-line); border-radius: 4px")
          with self.tree_box: # (until the file is open: the tree's place, as a skeleton; its tree replaces it)
            with ui.column().classes("w-full gap-2 q-pa-sm").props('data-testid="h5-pending"'):
              for width in ("50%", "70%", "65%", "80%", "45%"):
                ui.skeleton("text").style(f"width: {width}")
          with ui.column().classes(f"grow min-w-0 gap-1 {panes.DOC}"):
            self.info = ui.element("div").classes("w-full").style("max-height: 30dvh; overflow: auto")
            self.doc = ui.markdown("").classes("w-full").style("max-height: 40dvh; overflow: auto")
            self.doc.on("click", js_handler=LINK)
            self.doc.visible = False
            with ui.row().classes("items-center gap-2 w-full no-wrap") as self.selection_row:
              self.selection = ui.input(placeholder=HV.SELECTION_PLACEHOLDER).props("dense clearable").classes("grow")
              self.selection.on("keydown.enter", self.apply_selection)
              ui.button("Apply", on_click=busy_click(self.apply_selection)).props("no-caps dense flat")
            self.selection_row.visible = False
            with ui.row().classes("items-center gap-2 w-full") as self.paging:
              self.page_status = ui.element("div").classes("grow")
              self.paging_buttons = {label: ui.button(label, on_click=lambda _, r=r, c=c: self.page_by(r, c)).props("no-caps dense flat")
                                     for label, r, c in PAGING}
            self.paging.visible = False
            self.table_box = ui.column().classes("w-full")
    self.forget = when_gone(self.client, self.ended) # (its page gone: the file is closed)
    self.set_status(f"{path} · opening …")
    background_tasks.create(self.open_file(), name="opening an HDF5 file", context=self.client)

  def ended(self):
    """The subtab closed or the page gone: the file is closed"""
    from nicegui import background_tasks
    if self.over:
      return
    self.over = True
    self.forget()
    if self.pager is not None:
      from .view import end_view
      end_view(self.pager)
    handle, self.handle = self.handle, None
    if handle is not None:
      background_tasks.create(self.core.h5_close(handle), name="closing an HDF5 file")

  def caption(self):
    cluster = self.core.cluster(self.panel.uid)
    return cluster.name if cluster is not None else None

  def set_status(self, text, style=""):
    self.status.text = text
    self.status.classes(replace=STYLES.get(style, ""))

  async def ask(self, call, seq=None):
    """call() (a command of the core), one at a time; seq: of a choice: not asked, and its answer dropped, once a newer
    one was made -> its answer, None: dropped or the view ended"""
    async with self.lock:
      if self.over or self.handle is None or seq is not None and seq != self.seq:
        return None
      answer = await call()
    return None if self.over or seq is not None and seq != self.seq else answer

  async def update_status(self):
    if self.handle is not None:
      status = await self.core.h5_status(self.handle)
      if status and not self.over:
        self.set_status(status)

  # ---- the file
  async def open_file(self):
    self.opening = True
    try:
      answer = await self.core.h5_open(self.panel.uid, self.path, self.viewer, start=self.start)
    finally:
      self.opening = False
    if self.over or answer is None: # (ended meanwhile: a file it opened is closed; None: the tab is closed)
      if isinstance(answer, dict) and answer.get("handle") is not None:
        await self.core.h5_close(answer["handle"])
      return
    with self.box:
      if answer.get("handle") is not None:
        self.handle = answer["handle"]
        await self.build(answer["listings"], (), self.start, answer.get("status", ""))
      elif "fallback" in answer:
        self.fallback(answer)
      elif "missing" in answer:
        self.box.clear()
        with self.box:
          from nicegui import ui
          ui.label(answer["missing"]).classes("text-grey-7")
        tell(answer["missing"], "warning", caption=self.caption())
      else:
        self.cannot_open(failed(answer) or "")

  def fallback(self, answer):
    """No h5py on the machine slurp runs on: the structure printed by h5dump -H on the cluster, in the pager (run again
    by its Run again: in its worker, with the tab's connection), as the terminal's file window"""
    from nicegui import ui
    from ..cluster import remote
    from .pager import Pager
    command = list(answer["command"])
    self.box.clear()
    self.box.classes(remove=FILL) # (the pager under the note fills the screen)
    with self.box:
      ui.label(answer["note"]).classes("text-amber-9")
    self.pager = Pager(self.panel, self.box, None, text=answer["fallback"], refresher=lambda: remote.run(command),
                       title=os.path.basename(self.path), crumbs=self.crumbs[:-1], bases=self.bases, env=self.env)
    tell(answer["note"], "warning", caption=self.caption())

  def cannot_open(self, error):
    """(the terminal's words)"""
    self.set_status(f"{self.path} · cannot open", "red")
    self.tree_box.clear() # (no tree: nor its skeleton)
    self.message([(f"cannot open {self.path}", "red")])
    self.panes.show("both") # (the tree is empty)
    if error:
      tell(error, "error", caption=self.caption())

  async def reload(self):
    """Reload: the file opened again, the same groups expanded, the same item chosen (the terminal's r), or the one that
    was tapped meanwhile"""
    if self.over or self.pager is not None or self.opening:
      return
    if self.handle is None: # (it could not be opened: again)
      self.set_status(f"{self.path} · opening …")
      self.start = (self.current or {}).get("path", self.start)
      await self.open_file()
      return
    expanded = [k for k in self.expanded if (self.items.get(k) or {}).get("kind") == "group"]
    target = (self.current or {}).get("path", "/")
    self.seq += 1 # (what was asked before is dropped)
    self.set_status(f"{self.path} · opening …")
    answer = await self.ask(lambda: self.core.h5_reload(self.handle, expanded, target))
    if answer is None:
      return
    with self.box:
      if failed(answer) is not None:
        self.cannot_open(failed(answer))
        return
      await self.build(answer["listings"], expanded, (self.current or {}).get("path", "/"), answer.get("status", ""))

  # ---- the tree
  def nodes_of(self, listings, gpath):
    """The nodes of a group's members (its listed groups with theirs), each item kept by its key"""
    items, more = listings[gpath]
    nodes = []
    for item in items:
      key = item["path"] if item["path"] != gpath else gpath + FAILED
      self.items[key] = item
      node = {"id": key, "label": "".join(t for t, _ in item["label"]), "parts": node_parts(item["label"])}
      if item["kind"] == "group":
        if item["path"] in listings and item["path"] != gpath:
          node["children"] = self.nodes_of(listings, item["path"])
        else:
          node["lazy"] = True
      nodes.append(node)
    if more:
      text = f"… {more} more members not listed"
      nodes.append({"id": gpath + MORE, "label": text, "parts": node_parts([(text, "dim")]), "selectable": False})
    return nodes

  async def build(self, listings, expanded, target, status):
    """The tree anew (opened, reloaded): the listed groups, the expanded ones open, target chosen and shown"""
    from .h5tree import H5Tree
    name = os.path.basename(self.path)
    self.items = {"/": {"path": "/", "name": "", "kind": "group"}}
    root = {"id": "/", "label": name, "parts": node_parts([(name, "")])}
    if "/" in listings:
      root["children"] = self.nodes_of(listings, "/")
    else:
      root["lazy"] = True
    key, on_the_way = "/", []
    for part in [p for p in (target or "/").split("/") if p]: # (the deepest item of target that is there)
      deeper = key.rstrip("/") + "/" + part
      if deeper not in self.items:
        on_the_way.append(key) # (the terminal's: the last group found is open)
        break
      on_the_way.append(key)
      key = deeper
    self.expanded = list(dict.fromkeys(["/", *(k for k in expanded if k in self.items), *on_the_way]))
    self.tree_box.clear()
    with self.tree_box:
      self.tree = H5Tree([root], self.expanded, key).classes("w-full")
      self.tree.on("load", self.load)
      self.tree.on("pick", self.pick)
      self.tree.on("expanded", self.expanded_changed)
    if status:
      self.set_status(status)
    tree = self.current is not None and self.panes.shows == "list" # (reloaded where a phone shows the tree: it still does)
    self.current = None
    await self.show(self.items[key], pane=not tree)

  async def load(self, e):
    """A group expanded the first time: its members listed and sent (only its)"""
    key = (e.args or {}).get("key") if isinstance(e.args, dict) else None
    tree, item = self.tree, self.items.get(key)
    if item is None or item["kind"] != "group":
      if tree is not None and isinstance(key, str):
        tree.members(key, [])
      return
    gpath = item["path"]
    answer = await self.ask(lambda: self.core.h5_list(self.handle, [gpath]))
    if answer is None or tree is not self.tree or tree.is_deleted:
      return
    if failed(answer) is not None:
      tree.failed(key)
      tell(failed(answer), "error", caption=self.caption())
      return
    tree.members(key, self.nodes_of(answer, gpath) if gpath in answer else [])
    await self.update_status()

  def expanded_changed(self, e):
    keys = (e.args or {}).get("keys") if isinstance(e.args, dict) else None
    if isinstance(keys, list):
      self.expanded = [k for k in keys if isinstance(k, str)]

  async def pick(self, e):
    """A click on an item: it is shown (an external link: its file opens)"""
    key = (e.args or {}).get("key") if isinstance(e.args, dict) else None
    item = self.items.get(key) if isinstance(key, str) else None
    if item is None:
      return
    if item is self.current and item["kind"] != "external": # (on a phone: from the tree back to it)
      return self.show_pane(item)
    await self.show(item)
    if item["kind"] == "external": # (only by a click, as the terminal's Enter: a reload leads nowhere else)
      await self.follow_link(item)

  # ---- the item chosen
  def show_pane(self, item):
    self.panes.show("both" if item["kind"] == "group" else "doc")

  def message(self, parts):
    show_parts(self.info, parts)
    self.doc.visible = False
    self.show_table(None)

  async def show(self, item, pane=True):
    self.current, self.row0, self.col0, self.page = item, 0, 0, None
    self.seq += 1
    seq, kind, path = self.seq, item["kind"], item["path"]
    if pane:
      self.show_pane(item)
    if kind == "error":
      return self.message([(f"{path}\n{item['error']}", "red")])
    if kind == "external":
      return self.message(HV.external_parts(item, link_target(self.path, item["file"]), web=True))
    show_parts(self.info, [(f"{path}\nreading …", "dim")])
    if kind == "dataset":
      self.selection.value = self.selections.get(path, "")
    text = (self.selection.value or "") if kind == "dataset" else ""
    answer = await self.ask(lambda: self.core.h5_show(self.handle, path, kind, text, 0, 0), seq)
    if answer is None:
      return
    if failed(answer) is not None:
      show_parts(self.info, [(f"{path}\n{failed(answer)}", "red")])
      tell(failed(answer), "error", caption=self.caption())
      return
    show_parts(self.info, answer["info"])
    await self.show_markdown(answer.get("markdown"), seq)
    self.show_page(answer.get("page"))
    if answer.get("status"):
      self.set_status(answer["status"])

  async def show_markdown(self, text, seq):
    """A string named *.md: rendered (in a thread: not on the loop that serves every browser), sanitized in the
    browser (ui.markdown's)"""
    from .markdownview import render
    self.doc.visible = False
    if text is None:
      return
    html, _ = await asyncio.to_thread(render, text)
    if self.over or seq != self.seq:
      return
    self.doc._props["innerHTML"] = html # (ui.markdown's prop of the rendered text: its content stays empty)
    self.doc.update()
    self.doc.visible = True

  async def follow_link(self, item):
    """An external link chosen: its file (there, and an HDF5 file) in a subtab of its own, at the link's target"""
    target = await self.core.h5_link(self.panel.uid, self.path, item["file"])
    if self.over:
      return
    if failed(target) is not None:
      tell(failed(target), "error", caption=self.caption())
    elif target is None:
      tell(f"{link_target(self.path, item['file'])} of the external link does not exist or is no HDF5 file", "warning",
           caption=self.caption())
    else:
      start, panel = item["target"], self.panel
      panel.open_view(f"{files.key_of(target)} {start}", lambda box: H5View(panel, box, target, start=start, crumbs=self.crumbs,
                                                                         bases=self.bases, env=self.env),
                      label=files.label_of(target))

  # ---- a page of a dataset
  def show_page(self, page):
    self.page = page
    if page is None or page.get("rows") is None:
      return self.show_table(None)
    self.show_table(page["rows"], page.get("columns", ()), page.get("status", []))

  def show_table(self, rows, columns=(), status=()):
    """The page (rows None: no table: a group, a type, a scalar), its line (the rows and columns shown, or what is
    wrong with the selection) and the paging"""
    from nicegui import ui
    dataset = (self.current or {}).get("kind") == "dataset"
    self.selection_row.visible = bool(rows is not None and dataset and self.page and self.page.get("shape"))
    show_parts(self.page_status, status)
    self.paging.visible = rows is not None
    self.enable_paging()
    self.table_box.clear()
    if not rows:
      return
    head = [{"name": "_row", "label": "", "field": "_row", "align": "right", "classes": "text-grey-7"}]
    head += [{"name": f"c{i}", "label": str(c), "field": f"c{i}", "align": "left"} for i, c in enumerate(columns)]
    data = [{"_row": label, **{f"c{i}": cell for i, cell in enumerate(cells)}} for label, cells in rows]
    with self.table_box:
      self.table = ui.table(columns=head, rows=data, row_key="_row").props("dense flat bordered virtual-scroll separator=cell") \
        .style("max-height: 60dvh; max-width: 100%; width: fit-content")
      theme.sortable(self.table) # (the rows of this page, by a column's values; the order of the dataset first)

  def limits(self):
    """How far the page may go: (the last first row, the last first column) of the selection (None: not known)"""
    page = self.page or {}
    last_row = max(0, (page["nrows"] - 1) // HV.H5_ROWS * HV.H5_ROWS) if page.get("nrows") else None
    ncols = page.get("ncols") or page.get("nfields") or 0
    return last_row, max(0, (ncols - 1) // HV.H5_COLS * HV.H5_COLS) if ncols else 0

  def enable_paging(self):
    """(a button that would not move the page: off)"""
    last_row, last_col = self.limits()
    on = {"Rows ↑": self.row0 > 0, "Rows ↓": last_row is not None and self.row0 < last_row, "Cols ←": self.col0 > 0,
          "Cols →": self.col0 < last_col}
    for label, button in self.paging_buttons.items():
      button.set_enabled(bool(self.page and self.page.get("rows") is not None and on[label]))

  async def page_by(self, rows, cols):
    """Rows ↑ ↓, Cols ← →: the page before or after (the terminal's [ ] { }), not past the end"""
    if not self.current or self.current["kind"] != "dataset" or not self.page:
      return
    last_row, last_col = self.limits()
    row0 = max(0, self.row0 + rows * HV.H5_ROWS)
    row0 = min(row0, last_row) if last_row is not None else row0
    col0 = min(max(0, self.col0 + cols * HV.H5_COLS), last_col)
    if (row0, col0) == (self.row0, self.col0):
      return
    self.row0, self.col0 = row0, col0
    await self.show_data()

  async def apply_selection(self):
    """Enter or Apply in the selection: the dataset's page from its start, of what it selects"""
    if not self.current or self.current["kind"] != "dataset":
      return
    self.selections[self.current["path"]] = self.selection.value or ""
    self.row0 = self.col0 = 0
    await self.show_data()

  async def show_data(self):
    """The current page of the dataset chosen, read and shown"""
    item = self.current
    text, row0, col0 = self.selection.value or "", self.row0, self.col0
    self.seq += 1
    seq = self.seq
    show_parts(self.page_status, [("reading …", "dim")])
    for button in self.paging_buttons.values():
      button.set_enabled(False)
    self.table_box.classes("slurp-busy") # (the page shown dims until the next one replaces it)
    try:
      page = await self.ask(lambda: self.core.h5_page(self.handle, item["path"], text, row0, col0), seq)
    finally:
      if not self.table_box.is_deleted:
        self.table_box.classes(remove="slurp-busy")
    if page is None:
      return
    if failed(page) is not None:
      show_parts(self.page_status, [(failed(page), "red")])
      tell(failed(page), "error", caption=self.caption())
      return
    self.show_page(page)
    await self.update_status()
