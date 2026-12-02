"""An HDF5 file in a browser (the terminal's H5Screen, ui/screens/hdf5.py): its tree, an item's description and a page
of a dataset (the terminal's limits), read in slurp's process (ui/webcore_h5.py). (M5 stage 4, part C fills this stub:
its signature stays.)"""

STUB = "{path}: an HDF5 file; its view comes with M5's stage 4" # (the stub's words: part C's view replaces them)


class H5View:
  """The HDF5 file at path in a subtab of the panel's tab (web/files.py's VIEWS["hdf5"]: made in its box as every file
  view: View(panel, box, path, **how)); start: the path in the file to show first (an external link's target)"""

  def __init__(self, panel, box, path, start="/", crumbs=(), bases=(), env=None, **how):
    from nicegui import ui
    self.panel, self.path, self.start = panel, path, start
    with box:
      ui.label(STUB.format(path=path)).classes("text-grey-7")

  def ended(self):
    pass
