"""The fake core's part for M5's stage 4 (nicekit.FakeCore): the updates are the app's own commands (ui/webcore_docs.py's
update_info, update_check, update_skip, as they are) over the stand-in app (fake_transfers.TransferApp, an UpdateApp
too: the real app's skip_version and update_changed); the overview's and Health's snapshots are the app's own functions
(ui/webcore_overview.py) over the core's ClusterState objects; what asks a cluster (the overview's load, Quota, the
scratch search, an HDF5 file, the facts) answers from the test's knobs.

A test's knobs:
  core.start               what a tab shows first ("jobs": the web tests' default, as before the overview; "overview")
  core.overview_loads      the tabs whose overview load was started ([uid]); core.overview_done(uid, info): its answer
                           (clusterinfo's info dict; None: no answer), published as the app does ("overview")
  core.quota_answer        what quota() answers ({"title", "columns", "rows", "notes", "time"} or {"not_connected": …});
                           core.quota_hold: an asyncio.Event quota() waits for (None: at once)
  core.scratch_snap        {uid: scratch_snapshot}: what scratch_view/scratch answer; core.push_scratch(uid) publishes it
  core.h5_answers          {"open": …, "show": …, "page": …, "list": …, "reload": …, "link": …}: what the h5_* commands answer
  core.facts               {uid: checks.Facts}: what tab_facts answers (none: None)
  core.about_facts         what about() answers (about.FACTS' keys)
  core.calls               ("overview", uid), ("overview_reload", uid), ("health", uid, reload), ("quota", uid, viewer),
                           ("quota_stop", viewer), ("scratch_view", uid, viewer), ("scratch_unview", viewer),
                           ("scratch_search", uid, directory, by), ("scratch_abort", uid, by, page),
                           ("scratch_touch", uid, which, paths, exclude, by, page), ("h5_open", uid, path, viewer, start),
                           ("h5_close", handle), …, ("tab_facts", uid), ("about", uid)
PyPI: monkeypatch update.urllib.request.urlopen (tests/unit/test_update.py's fake_pypi), or core.pypi (a version: the
fake PyPI answers it; None: offline)."""
import asyncio
import io
import json
import time

from slurp import overviewview as OV
from slurp import update
from slurp.ui.app import Slurp
from slurp.ui.webcore_docs import DocCommands
from slurp.ui.webcore_overview import health_snapshot, overview_snapshot


class UpdateApp:
  """The app, as the updates' commands ask it (a base of fake_transfers.TransferApp: its notify and webui are that
  one's)"""
  new_version = None
  skip_version = Slurp.skip_version # (the real app's: kept, logged with who, the terminal told, every page told)
  update_changed = Slurp.update_changed


class FakeStage4Commands:
  update_info = DocCommands.update_info # (the app's own, with self.call at once)
  update_check = DocCommands.update_check
  update_skip = DocCommands.update_skip

  def setup_stage4(self):
    self.start = "jobs"
    self.overview_loads = []
    self.quota_answer, self.quota_hold = {"not_connected": "Not connected"}, None
    self.scratch_snap = {}
    self.h5_answers = {}
    self.facts = {}
    self.about_facts = {"version": "9.9.9", "number": "9.9.9", "host": "slurp-host.example", "user": "me (uid 1000)",
                        "view": "the web UI, in a browser", "config": "/home/me/.config/slurp/config.json"}

  def start_page(self):
    return self.start

  # ---- the overview and Health
  async def overview(self, uid, ask=True):
    self.calls.append(("overview", uid))
    cluster = self.cluster(uid)
    if cluster is None:
      return None
    d = OV.data(cluster)
    if ask and OV.reachable(cluster) and not cluster.no_slurm and not d.get("loading") and OV.due(d):
      self.start_overview(cluster)
    return overview_snapshot(self.xfer, cluster)

  def start_overview(self, cluster):
    OV.data(cluster)["loading"] = True
    self.overview_loads.append(cluster.uid)
    self.push_overview(cluster.uid)

  async def overview_reload(self, uid):
    self.calls.append(("overview_reload", uid))
    cluster = self.cluster(uid)
    if cluster is None or not OV.reachable(cluster):
      return False
    if not OV.data(cluster).get("loading"):
      self.start_overview(cluster)
    return True

  def overview_done(self, uid, info):
    """(the test) The tab's load has its answer"""
    d = OV.data(self.cluster(uid))
    d.update(loading=False, info=info, info_at=time.time())
    self.push_overview(uid)

  def push_overview(self, uid):
    if self.server is not None:
      self.server.push(uid, "overview", overview_snapshot(self.xfer, self.cluster(uid)))

  async def health(self, uid, reload=False):
    self.calls.append(("health", uid, reload))
    cluster = self.cluster(uid)
    if cluster is None:
      return None
    if reload and OV.reachable(cluster) and not OV.data(cluster).get("loading"):
      self.start_overview(cluster)
    return health_snapshot(cluster, bool(OV.data(cluster).get("loading")))

  # ---- Quota
  async def quota(self, uid, viewer):
    self.calls.append(("quota", uid, tuple(viewer)))
    if self.cluster(uid) is None:
      return None
    if self.quota_hold is not None:
      await self.quota_hold.wait()
    return self.quota_answer

  async def quota_stop(self, viewer):
    self.calls.append(("quota_stop", tuple(viewer)))

  # ---- Old files in scratch
  async def scratch_view(self, uid, viewer):
    self.calls.append(("scratch_view", uid, tuple(viewer)))
    return self.scratch_snap.get(uid) if self.cluster(uid) is not None else None

  async def scratch_unview(self, viewer):
    self.calls.append(("scratch_unview", tuple(viewer)))

  async def scratch(self, uid):
    return self.scratch_snap.get(uid)

  async def scratch_search(self, uid, directory, by):
    self.calls.append(("scratch_search", uid, directory, by))
    return True

  async def scratch_abort(self, uid, by="", page=None):
    self.calls.append(("scratch_abort", uid, by, page))
    return True

  async def scratch_touch(self, uid, which, paths=(), exclude="", by="", page=None, directory=None):
    self.calls.append(("scratch_touch", uid, which, list(paths), exclude, by, page))
    return None

  def push_scratch(self, uid):
    """(the test) The tab's search changed: published as the app does"""
    if self.server is not None:
      self.server.push(uid, "scratch", self.scratch_snap.get(uid))

  # ---- HDF5
  async def h5_open(self, uid, path, viewer, start="/"):
    self.calls.append(("h5_open", uid, path, tuple(viewer), start))
    return self.h5_answers.get("open", {"error": "no such file"}) if self.cluster(uid) is not None else None

  async def h5_list(self, handle, groups):
    self.calls.append(("h5_list", handle, sorted(groups)))
    return self.h5_answers.get("list", {})

  async def h5_show(self, handle, path, kind, selection="", row0=0, col0=0):
    self.calls.append(("h5_show", handle, path, kind, selection, row0, col0))
    return self.h5_answers.get("show", {"info": [], "page": None, "markdown": None, "status": ""})

  async def h5_page(self, handle, path, selection="", row0=0, col0=0):
    self.calls.append(("h5_page", handle, path, selection, row0, col0))
    return self.h5_answers.get("page", {"rows": None, "columns": (), "status": []})

  async def h5_reload(self, handle, expanded=(), target="/"):
    self.calls.append(("h5_reload", handle, sorted(expanded), target))
    return self.h5_answers.get("reload", {"status": "", "listings": {}})

  async def h5_status(self, handle):
    return self.h5_answers.get("status", "")

  async def h5_link(self, uid, path, filename):
    self.calls.append(("h5_link", uid, path, filename))
    return self.h5_answers.get("link")

  async def h5_close(self, handle):
    self.calls.append(("h5_close", handle))

  # ---- the documents
  async def tab_facts(self, uid, ask=True):
    self.calls.append(("tab_facts", uid))
    cluster = self.cluster(uid)
    if cluster is None:
      return None
    return {"name": cluster.name, "where": cluster.destination or "Local", "facts": self.facts.get(uid)}

  async def about(self, uid=None):
    self.calls.append(("about", uid))
    await asyncio.sleep(0)
    return dict(self.about_facts)


def fake_pypi(monkeypatch, version):
  """PyPI answers version (None: offline), as tests/unit/test_update.py's"""
  def urlopen(request, timeout=None):
    if version is None:
      raise OSError("offline")
    return io.BytesIO(json.dumps({"info": {"version": version}, "releases": {version: [{}]}}).encode())
  monkeypatch.setattr(update.urllib.request, "urlopen", urlopen)
