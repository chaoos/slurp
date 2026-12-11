"""The tree of an HDF5 file in the page (h5tree.js; web/h5view.py's): Quasar's tree, kept in the browser. It is sent
once, as it is made (the groups listed then); a group not listed yet asks for its members when it is first expanded
("load"), and gets that one group's (members(): at most H5_MEMBERS), never the tree again whole (NiceGUI's ui.tree sends
all its nodes again at each change: a click, an expansion, with every group listed so far, up to 5000 members each).
A click on an item says it ("pick"); the expanded groups come back as they change ("expanded")."""

from nicegui.element import Element


class H5Tree(Element, component="h5tree.js"):

  def __init__(self, nodes, expanded=(), selected=None):
    """nodes: the tree as it starts ([{"id", "label", "parts": [{"t", "c"}], "lazy": a group not listed, "children",
    "selectable"}]), expanded: the keys of the groups open, selected: the key of the item chosen"""
    super().__init__()
    self._props["nodes"] = nodes
    self._props["expanded"] = list(expanded)
    self._props["selected"] = selected

  def members(self, key, children):
    """The members of the group that asked for them (load)"""
    self.run_method("members", key, children)

  def failed(self, key):
    """Its members could not be listed: it can be expanded again"""
    self.run_method("failed", key)
