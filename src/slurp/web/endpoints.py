"""The Endpoints subtab of the Transfers tab in a browser (the TUI's EndpointsScreen): this machine, the cluster tabs,
and the defined ones (S3, Globus, SMB, WebDAV), with their states and what acts on the one chosen.

NOT THERE YET (a stub with the signature the Transfers panel calls)."""


class EndpointsView:
  """The endpoints, in the box of the panel's Endpoints subtab (made when it is first shown). panel: the
  TransfersPanel (web/transfers.py); the endpoints are in the snapshot while the subtab is shown
  (panel.snapshot()["endpoints"]). It is made BEFORE the snapshot has them (the panel tells the app after: None at
  first): it draws empty and fills when the snapshot is a new one (panel.subscribe: ids None)"""

  def __init__(self, panel, box):
    from nicegui import ui
    self.panel, self.box = panel, box
    with box:
      ui.label("The endpoints are not there yet in the web UI: they are in slurp's terminal (Transfers → Endpoints).") \
        .classes("q-pa-lg text-grey-7")
