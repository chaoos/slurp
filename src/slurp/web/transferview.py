"""A transfer in a browser (the TUI's TransferScreen): its state, its endpoints, how its data flows, its progress, its
check, its runs, its log, and what acts on it.

NOT THERE YET, but for its name, its state and the picture of how its data flows (a stub with the signature the
Transfers panel calls)."""

from .. import transferlist as TL, transferview as TV
from ..transfer import model as M


class TransferView:
  """The transfer with the id tid, in the box of its subtab. panel: the TransfersPanel (web/transfers.py): it gives the
  snapshot's entry of the transfer (panel.entry(tid): its details too, while its subtab is the one shown: None when
  it is made and while another subtab or a cluster tab is shown) and tells of a new
  one (panel.subscribe: ended in ended(), which the panel calls when the subtab closes or the page goes)"""

  def __init__(self, panel, tid, box):
    from nicegui import ui
    from .flow import flow_picture
    self.panel, self.tid, self.box = panel, tid, box
    with box:
      self.head = ui.element("div")
      self.flow = flow_picture(self.flow_data())
      ui.label("The rest of a transfer's view is not there yet in the web UI: it is in slurp's terminal.").classes("text-grey-7")
    self.refresh()
    self.end = panel.subscribe(lambda ids: self.refresh() if ids is None or tid in ids else None)

  def ended(self):
    """Its subtab goes (view.end_view): it no longer hears of the snapshot"""
    self.end()

  def flow_data(self):
    entry = self.panel.entry(self.tid)
    if entry is None:
      return None
    t, (src, dst) = entry["t"], entry["ends"]
    kinds = {e["id"]: e["kind"] for e in (entry["details"] or {}).get("endpoints", ())}
    return TV.flow(t.route, t.runs_on, src, dst, t.source_name, t.dest_name, t.run.get("job", ""),
                   src_kind=kinds.get(t.source.get("endpoint", ""), ""), dst_kind=kinds.get(t.dest.get("endpoint", ""), ""),
                   login=M.login_of(t) if t.route in TV.DIRECT else "")

  def refresh(self):
    from .job_actions import show_parts
    from .joblist import symbol
    entry = self.panel.entry(self.tid)
    if entry is None or self.box.is_deleted:
      return
    t = entry["t"]
    show_parts(self.head, TV.with_icons(TL.note_parts(t)[:-1], symbol)) # (its name, its state and why; not its paths)
    self.flow.update(self.flow_data(), moving=0 if t.state == "running" else None) # (not its rate: drawn anew each second)
