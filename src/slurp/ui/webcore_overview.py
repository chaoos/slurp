"""The app's side of the web UI, for a tab's overview and Health (web/overview.py, web/clusterinfo.py): commands of
WebCore (ui/webui.py), each an async method that runs its work on Textual's loop through self.call(...).

What the overview loads of a tab's cluster (cluster_info) is the tab's: ONE load per tab whoever asks (the terminal's
overview and Health, any browser's), the app's load_overview, again when the last answer is older than STALE and a view
shows the overview. Each load's start and end is published on the tab's topic "overview" (overview_snapshot: plain data,
no secrets); Health reads the same answer (health: its sections as parts) and asks again with its Reload."""

from .. import clusterinfo as CI
from .. import overviewview as OV
from .. import storageview as SV


def overview_snapshot(app, cluster):
  """(on Textual's loop) What a page shows of the tab's overview: plain data (no secrets: what ssh printed last, two
  lines at most, as the terminal's overview shows them)"""
  d = OV.data(cluster)
  info = d.get("info")
  level, why = OV.level(info)
  pack = OV.find_pack(cluster)
  said = OV.ssh_said(cluster) if cluster.destination else []
  counts = OV.job_counts(cluster)
  return {"uid": cluster.uid, "name": cluster.name, "destination": cluster.destination or "", "no_slurm": bool(cluster.no_slurm),
          "reachable": OV.reachable(cluster), "loading": bool(d.get("loading")), "asked": "info" in d, "info_at": d.get("info_at"),
          "failed": bool(info and info.get("failed")), "level": level, "why": why,
          "slurm": (info or {}).get("slurm", "") if info and not info.get("failed") else "",
          "nodes": (info or {}).get("nodes", 0) if info and not info.get("failed") else 0,
          "partitions": [p["name"].rstrip("*") for p in (info or {}).get("partitions", [])] if info and not info.get("failed") else [],
          "about": OV.about(cluster, info, pack), "health": OV.health(cluster, d, info, web=True),
          "jobs": OV.jobs_text(cluster), "counts": counts, "loaded": counts is not None,
          "said": said[-2:], "host_key_changed": OV.host_key_changed(said), "idle_why": OV.idle_why(cluster) if cluster.destination else "",
          "transfers": app.transfers.summary_for(cluster) if getattr(app, "transfers", None) is not None else "",
          "site": OV.site(cluster, pack),
          "pack": {"name": pack.get("name", ""), "version": pack.get("version", ""), "yours": bool(pack) and not pack.get("_builtin")}}

def health_snapshot(cluster, fetching):
  """(on Textual's loop) What Health shows of the tab: {"name", "destination", "not_connected": why it cannot be asked
  (None: it can), "fetching", "level", "title": parts after "Health of <name>", "failed": parts (Slurm did not answer),
  "sections": clusterinfo.info_sections (web=True), "time": "HH:MM:SS" of the answer}"""
  info = OV.data(cluster).get("info")
  level, _ = OV.level(info)
  return {"uid": cluster.uid, "name": cluster.name, "destination": cluster.destination or "", "not_connected": SV.not_connected(cluster),
          "fetching": fetching, "level": level, "title": CI.title_parts(info, fetching),
          "failed": CI.failed_parts(info) if info and info.get("failed") else [],
          "sections": CI.info_sections(info, web=True) if info and not info.get("failed") else [],
          "time": f"{info['time']:%H:%M:%S}" if info else ""}


class OverviewCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab are WebCore's)"""

  async def overview(self, uid, ask=True):
    """A page shows the tab's overview (call it when it is shown, and every few seconds while it is): its snapshot
    (overview_snapshot), None: the tab is closed; ask: the tab's load starts when it is due (as the terminal's overview
    asks when it is shown: the cluster can be asked, Slurm is there, the last answer is older than STALE)"""
    def look(cluster):
      if ask:
        self.app.load_overview(cluster)
      return overview_snapshot(self.app, cluster)
    return await self.call(self.on_tab, uid, look)

  async def overview_reload(self, uid):
    """Reload of the overview: the tab's load now (one that runs is joined; without Slurm none, as the terminal's r)
    -> whether one runs"""
    return await self.call(self.on_tab, uid, lambda cluster: not cluster.no_slurm and self.app.load_overview(cluster, force=True))

  async def health(self, uid, reload=False):
    """Health of the tab (as the terminal's window: the overview's last answer at once; reload: asked again, the tab's
    one load, which a running one joins; its end comes as the tab's "overview") -> health_snapshot, None: the tab is
    closed"""
    def look(cluster):
      fetching = bool(OV.data(cluster).get("loading"))
      if reload and SV.not_connected(cluster) is None:
        fetching = self.app.load_overview(cluster, force=True)
      return health_snapshot(cluster, fetching)
    return await self.call(self.on_tab, uid, look)

  def start_page(self):
    """What a tab of a page shows first: "overview" or "jobs" (Options: At the start a tab shows; slurp's setting, the
    terminal's too; a small local file read)"""
    return "jobs" if self.app.start_page() == "_default" else "overview"
