"""The transfers of the app: it runs them (the relay in slurp; detached runs and transfer jobs on a cluster), follows
them (their progress, their end), pauses and continues them. A transfer runs only when the user says so (Run now):
there are no schedules (Copy as a command gives the command for scrontab or cron).

It needs of the app: clusters (the tabs), notify(message, title=, severity=, timeout=), call_from_thread(fn, *args)
and login_visible(cluster) (is a tab's login shown: endpoints.tab_state). Everything that waits for a cluster runs in
threads of its own; tick() (every second, on the UI thread) only looks at the state.

Several views show it (the terminal's, each browser's): what changed goes to listeners; what a click causes is said to
who clicked (say with tell); what nobody caused (a run's end) to the app and to notices (announce)."""

import math
import os
import posixpath
import re
import subprocess
import threading
import time
import types

from ..state import log
from . import endpoints as E, globus as G, model as M, plan as P, rclone as RC, relay as RL, rsync as R, runner as RN, secrets as S
from .host import Host, NotConnected

POLL_SHOWN = 3      # seconds between looks at a run on a cluster while its transfer is shown
POLL_HIDDEN = 15    # … while it is not
RATE_POINTS = 120   # points of the rate kept for the sparkline

QUEUED_STATES = ("PENDING", "RUNNING", "CONFIGURING", "COMPLETING", "SUSPENDED", "REQUEUED", "REQUEUE_HOLD",
                 "REQUEUE_FED", "RESIZING", "SIGNALING", "STAGE_OUT", "STOPPED", "PREEMPTED")

def job_gone(code, out, err=""):
  """Has a job ended, by squeue -h -j ID -o %T? Not listed, listed as ended (COMPLETED, TIMEOUT, … for a while
  after its end), or no longer known (squeue: Invalid job id)"""
  state = (out or "").strip().split()[0] if (out or "").strip() else ""
  if code == 0:
    return state not in QUEUED_STATES
  return "Invalid job id" in (err or "")

def client_side(route):
  """Which end runs rsync: "source" or "dest" """
  return "dest" if route == "direct-pull" else "source"

SETTINGS = ("name", "source", "dest", "route", "runs_on", "options", "plan", "secrets_to") # (what the wizard sets of a transfer)
RUNNING = "pause it first: a running transfer cannot be changed" # (why its settings are not saved; Edit… says it too)
CHECKED = "wait for its check to end: a transfer that is being checked cannot be changed" # (a check of it under way: Check
                                                              # again, Run now's check first; Edit… says it too)
CHECKED_DELETE = "wait for its check to end" # (why it is not deleted now)
GONE = "it was deleted meanwhile: its settings are not saved"
VERIFIED = "wait for its Verify to end" # (why it does not run and is not deleted now: Verify compares the two sides as
                                        # they are, with the transfer's settings as they are)
VERIFIED_SAVE = "wait for its Verify to end: a transfer that is being verified cannot be changed"

class Shown:
  """The ids of the transfers whose details are shown, counted: several views (the terminal's, each browser's) show
  the same transfer, and it is shown until the last of them goes. As a set to its users: add, discard, in"""
  def __init__(self):
    self.views = {} # id -> how many views show it

  def add(self, tid):
    self.views[tid] = self.views.get(tid, 0) + 1

  def discard(self, tid):
    left = self.views.get(tid, 0) - 1
    if left > 0:
      self.views[tid] = left
    else:
      self.views.pop(tid, None)

  def __contains__(self, tid):
    return tid in self.views

  def __iter__(self):
    return iter(list(self.views))

  def __len__(self):
    return len(self.views)

class Manager:
  def __init__(self, app, store=None, endpoints=None):
    self.app = app
    self.store = store or M.Store()
    self.endpoint_store = endpoints or E.EndpointStore()
    self.endpoint_status = {} # id of a defined endpoint -> (state, words) of this session
    self.endpoint_events = {} # id (a tab's Globus link: link:<id>) -> [(time, text, state)]: its tests, for its window
    self.endpoint_tested = {} # id -> (when, seconds it took) of its last test
    self.relays = {}        # id -> Relay (runs in slurp)
    self.rclones = {}       # id -> the rclone process of a run on this machine
    self.stopping = set()   # ids of runs on this machine being paused
    self.followed = {}      # id -> next time to look at its run on the cluster
    self.polling = set()    # ids being looked at now
    self.shown = Shown()    # ids whose details are shown (counted: by each view of them): looked at more often
    self.listeners = []     # fn(transfer or None) on the UI thread when something changed
    self.notices = []       # fn(transfer, message, severity, seconds) on the UI thread: what a transfer says that nobody
                            # caused (a run's end), for the frontends besides the app (announce)
    self.checking = set()   # ids being checked again (their details: Check again)
    self.verifying = set()  # ids being verified (their details: Verify): one at a time, whichever view started it
    self.logins = {}        # id -> ((open, login node) or (None, why), when looked): your login of a direct route
    self.keys_looked = {}   # id -> when to look again after its keys on a cluster (inf: they are being removed)
    self.reloaded = {}      # id (None: all of them) -> when a view last reloaded it (Reload): the views' automatic
                            # reloads share it (reload_due)
    self.lock = threading.RLock()
    for t in self.store.transfers: # (runs that went on without slurp: followed again)
      if t.run and t.runs_on in ("detached", "job", "globus"):
        self.followed[t.id] = 0

  # ---- the transfers
  @property
  def transfers(self):
    return self.store.transfers

  def get(self, tid):
    return self.store.get(tid)

  def ends(self, t):
    """(source tab, destination tab): the tabs (this machine: the local tab, or its stand-in) of its endpoints; None
    for a tab that is not open, or an endpoint that is no tab"""
    return self.end_cluster(t.source), self.end_cluster(t.dest)

  def end_cluster(self, ref):
    eid = E.ref_id(ref)
    if eid == E.LOCAL:
      return E.this_machine(self.app.clusters)
    if eid.startswith("tab:"):
      return M.find_tab(self.app.clusters, ref.get("tab") or {"destination": eid[4:]})
    return None

  def hosts(self, t):
    src, dst = self.ends(t)
    if src is None or dst is None:
      missing = M.tab_name(t.source.get("tab")) if src is None else M.tab_name(t.dest.get("tab"))
      raise NotConnected(f"the tab {missing} is not open")
    return Host(src), Host(dst)

  def not_ready(self, t):
    """The ends that are not connected: [cluster or None (not open)] (a Globus transfer and rclone on this machine
    need no tab; rclone on a cluster needs that tab only)"""
    if t.route == "globus":
      return []
    if t.route == "rclone-here": # (a tab it reaches over slurp's SSH: that one)
      tabs = [ref for ref in (t.source, t.dest) if E.is_tab(E.ref_id(ref))]
      clusters = [self.end_cluster(ref) for ref in tabs]
      return [c for c in clusters if c is None or (c.destination and not (c.connection and c.connection.ready))]
    if t.route == "rclone-cluster":
      c = self.end_cluster(self.tab_end(t))
      return [c] if c is None or (c.destination and not (c.connection and c.connection.ready)) else []
    src, dst = self.ends(t)
    return [c for c in (src, dst) if c is None or (c.destination and not (c.connection and c.connection.ready))]

  def changed(self, t=None, save=True, progress_only=False):
    if save:
      self.store.save(progress_only=progress_only)
    for fn in list(self.listeners):
      try:
        fn(t)
      except Exception as e:
        log.debug(f"transfer listener: {e!r}")

  def from_thread(self, fn, *args):
    try:
      self.app.call_from_thread(fn, *args)
    except RuntimeError: # (the app is gone)
      pass

  def say(self, t, message, severity="information", timeout=8, tell=None, title=None):
    """What a transfer says to who caused it (a click): tell(message, severity, title, seconds), called on the UI
    thread (a browser's click: that browser, which hands it over); None: the app's notification (the terminal's).
    Titled with the transfer's name (or title)"""
    if tell is not None:
      tell(message, severity, title or t.name, timeout)
    else:
      self.app.notify(message, title=title or t.name, severity=severity, timeout=timeout)

  def announce(self, t, message, severity="information", timeout=8):
    """What a transfer says that nobody caused (a run ended: done, failed: …, paused): the app's notification, and
    the notices (every other frontend shows it too, whatever it shows)"""
    self.app.notify(message, title=t.name, severity=severity, timeout=timeout)
    for fn in list(self.notices):
      try:
        fn(t, message, severity, timeout)
      except Exception as e:
        log.debug(f"transfer notice: {e!r}")

  def to_everyone(self, t):
    """A tell (as say's) for what no one view caused: announced"""
    return lambda message, severity, title, seconds: self.announce(t, message, severity, seconds)

  def add(self, t):
    self.store.add(t)
    self.changed(t)

  def delete(self, t):
    if t.active:
      raise ValueError("pause it first")
    if t.id in self.checking: # (its check ends with a run, after Run now: of a transfer that is gone)
      raise ValueError(CHECKED_DELETE)
    if t.id in self.verifying: # (its Verify reads it, and says its result of a transfer that is gone)
      raise ValueError(VERIFIED)
    if M.login_of(t) == "you" and t.route in ("direct-push", "direct-pull"):
      self.close_login(t) # (your login: not left open)
    self.store.remove(t)
    self.followed.pop(t.id, None)
    self.changed(None)

  # ---- the wizard's Add and Save, and Delete: the store's part (a view does its own after: its subtab opened, closed)
  def save_transfer(self, new, tid=None):
    """The wizard's result into the store: Add (tid None: new, not started: it runs on Run now; a draft whose id is
    stored already was added before: that one is returned as it is, nothing is added or changed), or Save of the
    transfer tid: its settings become new's (its state, its runs and its log stay). Save looks again, the transfer may
    have changed while the wizard was open (another view's click): one that runs or is being checked (Check again, Run
    now's check: its result is for the settings as they were) or verified is not changed, one deleted not put back;
    else the last Save wins. -> (the stored transfer, "") or (None, why not)"""
    if tid is None:
      stored = self.get(new.id)
      if stored is not None: # (added already: Add clicked twice, a page's copy of the same draft sent again)
        return stored, ""
      new.state, new.message = "new", ""
      new.event("set up")
      self.add(new)
      return new, ""
    t = self.get(tid)
    if t is None:
      return None, GONE
    if t.active:
      return None, RUNNING
    if t.id in self.checking:
      return None, CHECKED
    if t.id in self.verifying:
      return None, VERIFIED_SAVE
    for key in SETTINGS:
      setattr(t, key, getattr(new, key))
    t.event("settings changed")
    self.changed(t)
    return t, ""

  def delete_transfer(self, tid):
    """Delete of the transfer tid from the store -> "" (it is gone: also one deleted before), or why not (it runs: pause
    it first; it is being checked or verified)"""
    t = self.get(tid)
    if t is None:
      return ""
    try:
      self.delete(t)
    except ValueError as e:
      return str(e)
    return ""

  # ---- starting a run
  def start(self, t):
    """A run now. Ends that are not connected: it waits for them (they log in in their tabs)"""
    if t.active:
      return
    if t.route == "globus":
      self.start_globus(t)
      return
    if t.route == "rclone-cluster" and not self.secrets_agreed(t):
      t.state, t.message = "failed", ("its run sends the secrets of its endpoint (keys, a password) to the cluster: agree to it first "
                                      "(Edit…, Route), or run it through the machine slurp runs on")
      t.event(t.message)
      self.changed(t)
      return
    missing = self.not_ready(t)
    if missing:
      names = ", ".join(c.name if c else "a closed tab" for c in missing)
      t.state, t.message = "waiting", f"waiting for {names} (not connected)"
      t.pending = {}
      self.changed(t)
      return
    t.pending = None
    t.state, t.message, t.errors = "starting", "", []
    total = t.plan.get("remaining_bytes") if not t.runs else None
    last = t.runs[-1] if t.runs else {}
    if last.get("result") == "paused" and t.progress.get("total"): # (going on: what was left)
      total = max(t.progress["total"] - t.progress.get("bytes", 0), 0) or None
    t.progress = {"total": total, "files_total": t.plan.get("remaining_files") if not t.runs else None, "history": []}
    t.run = {"kind": t.runs_on, "started": time.time(), "route": t.route}
    t.event(f"run started ({M.ROUTES.get(t.route, t.route)}, {M.RUNS_ON.get(t.runs_on, t.runs_on)})")
    if t.route == "rclone-cluster":
      self.keys_there(t)
    self.changed(t)
    target = (self.run_rclone_here if t.route == "rclone-here" else self.run_rclone_cluster if t.route == "rclone-cluster"
              else self.run_relay if t.runs_on == "slurp" else self.run_on_cluster)
    threading.Thread(target=target, args=(t,), daemon=True, name=f"transfer {t.name}").start()

  # ---- Globus: a task that Globus runs (slurp submits it and follows it)
  def globus_ends(self, t):
    """(source collection, its paths there, destination collection, the destination there): GlobusError if an end
    has no collection, or a path is outside the folder of a linked tab"""
    src_cid, src_map = E.collection_of(self.endpoint_store, t.source)
    dst_cid, dst_map = E.collection_of(self.endpoint_store, t.dest)
    for cid, ref in ((src_cid, t.source), (dst_cid, t.dest)):
      if cid is None:
        raise G.GlobusError("failed", f"{ref.get('name') or E.ref_id(ref)} has no Globus collection (a tab: link it, Endpoints → Globus link…)")
    paths = []
    for p in R.sources(t):
      mapped = src_map(p)
      if mapped is None:
        raise G.GlobusError("failed", f"{p} is outside the folder linked to the collection")
      paths.append(mapped)
    dest = dst_map(t.dest.get("path", ""))
    if dest is None:
      raise G.GlobusError("failed", f"{t.dest.get('path')} is outside the folder linked to the collection")
    return src_cid, paths, dst_cid, dest

  def start_globus(self, t):
    t.pending = None
    t.state, t.message, t.errors = "starting", "submitting to Globus …", []
    t.progress = {"total": t.plan.get("remaining_bytes") if not t.runs else None, "history": []}
    t.run = {"kind": "globus", "started": time.time(), "route": "globus"}
    t.event("run started (a Globus transfer)")
    self.changed(t)
    def work():
      try:
        src_cid, paths, dst_cid, dest = self.globus_ends(t)
        task_id = G.submit(G.client(), t, src_cid, dst_cid, paths, dest)
      except Exception as e:
        self.from_thread(self.ended, t, None, f"the transfer was not submitted to Globus: {getattr(e, 'words', None) or e}")
        return
      self.from_thread(self.globus_submitted, t, task_id)
    threading.Thread(target=work, daemon=True, name=f"globus {t.name}").start()

  def globus_submitted(self, t, task_id):
    t.run["task"] = task_id
    t.event(f"submitted to Globus: task {task_id}")
    self.followed[t.id] = 0
    if t.state == "pausing": # (paused while it was submitted)
      self.pause_globus(t, "queued", tell=self.to_everyone(t)) # (who paused it is not known any more)
      return
    t.state, t.message = "queued", "submitted to Globus"
    self.changed(t)

  def poll_globus(self, t):
    try:
      doc = G.task(G.client(), t.run["task"])
      errors = G.task_errors(G.client(), t.run["task"]) if doc.get("status") == "SUCCEEDED" and doc.get("subtasks_skipped_errors") else []
    except G.GlobusError as e:
      self.from_thread(self.unreachable, t, f"Globus: {e.words}")
      return
    except Exception as e:
      self.from_thread(self.unreachable, t, f"Globus: {e}")
      return
    finally:
      self.polling.discard(t.id)
    self.from_thread(self.polled_globus, t, doc, errors)

  def polled_globus(self, t, doc, errors=()):
    if not t.run:
      return
    state, words = G.state_of(doc)
    p = G.progress_of(doc)
    if p["files_total"]:
      t.progress["files_total"] = p["files_total"]
    if p["bytes"] or p["files"]:
      self.progress(t, {"bytes": p["bytes"], "rate": p["rate"], "percent": p["percent"]}, files=p["files"],
                    errors=list(errors) or t.errors, error_count=p["skipped"])
    t.progress["phase"] = "copying"
    if state in ("queued", "running", "waiting"):
      if t.state != "pausing":
        t.state, t.message = state, words
      self.changed(t, save=False)
      return
    self.followed.pop(t.id, None)
    if errors:
      t.errors = list(errors)
    if state == "canceled":
      self.ended(t, None, "" if t.state == "pausing" else f"canceled at Globus ({words})", stopped=True)
    elif state in ("done", "done-errors"):
      self.ended(t, 0 if state == "done" else 23, words if state == "done-errors" else "")
    else:
      self.ended(t, None, f"Globus: {words}")

  def pause_globus(self, t, prev, message="submitted to Globus", tell=None):
    def work():
      try:
        G.cancel(G.client(), t.run["task"])
      except Exception as e:
        self.from_thread(self.pause_failed, t, prev, message, getattr(e, "words", None) or e, tell)
        return
      self.followed[t.id] = 0
    threading.Thread(target=work, daemon=True).start()

  def pause_failed(self, t, prev, message, why, tell=None):
    """A pause that did not work: said (to who asked for it), and the run is what it was (its state and words before
    the pause)"""
    if t.state == "pausing":
      t.state, t.message = prev, message
      self.changed(t)
    self.say(t, f"pausing did not work: {why}", "error", tell=tell)

  def endpoint_event(self, key, text, state=""):
    """A line of an endpoint's course (its window shows them): a test began or ended"""
    events = self.endpoint_events.setdefault(key, [])
    events.append((time.time(), text, state))
    del events[:-100]

  def endpoint_finished(self, key, started, result, what):
    """A test ended: its state, the course, when and how long"""
    took = time.monotonic() - started
    self.endpoint_status[key] = result
    self.endpoint_tested[key] = (time.time(), took)
    self.endpoint_event(key, f"{what}: {result[0]}" + (f" ({result[1]})" if result[1] else "") + f" · {took:.1f} s", result[0])

  def test_globus(self, endpoint, done=None):
    """Connect/Test of a Globus endpoint (or of the link of a tab): the login, the collection, its folder listed (in a
    thread); its status of this session, then done(state, words) on the UI thread"""
    d = endpoint.definition
    if d is not None:
      cid, base = d.settings.get("collection"), d.settings.get("path") or "/~/"
    else:
      link = self.endpoint_store.links.get(endpoint.id) or {}
      cid, base = link.get("collection"), link.get("collection_path") or "/~/"
    key = endpoint.id if d is not None else f"link:{endpoint.id}"
    self.endpoint_status[key] = ("connecting", "asking Globus")
    self.endpoint_event(key, f"testing: the Globus login, the collection {cid or '?'}, its folder {base} listed", "connecting")
    started = time.monotonic()
    self.changed(None, save=False)
    def work():
      try:
        if not cid:
          raise G.GlobusError("not set up", "no collection chosen: Edit…")
        tc = G.client()
        info = G.collection(tc, cid)
        G.ls(tc, cid, base)
        result = ("connected", info["name"])
      except G.GlobusError as e:
        result = (e.state, e.words)
      except Exception as e:
        result = ("failed", str(e))
      def finish():
        self.endpoint_finished(key, started, result, "Globus")
        self.changed(None, save=False)
        if done is not None:
          done(*result)
      self.from_thread(finish)
    threading.Thread(target=work, daemon=True, name=f"globus test {endpoint.name}").start()

  def reload(self, transfers=None):
    """Ask again now (Reload): the runs on clusters and at Globus of these transfers (None: all), and the S3 and Globus
    endpoints they use (None: all of them) tested again"""
    S.forget() # (what the keyring has: read again)
    chosen = list(self.transfers if transfers is None else transfers)
    now = time.time()
    self.reloaded.update({None: now} if transfers is None else {t.id: now for t in chosen})
    for t in chosen:
      if t.id in self.followed:
        self.followed[t.id] = 0 # (looked at at the next tick)
    used = None if transfers is None else {E.ref_id(r) for t in chosen for r in (t.source, t.dest)}
    for d in self.endpoint_store.defs:
      if d.kind in ("s3", "smb", "webdav", "globus") and (used is None or d.id in used) and self.endpoint_status.get(d.id, ("",))[0] != "connecting":
        self.endpoint_status.pop(d.id, None)
        self.ensure_tested(E.resolve(self.app, self.endpoint_store, {"endpoint": d.id}, self.endpoint_status))
    self.changed(None, save=False)

  def last_reload(self, tid=None):
    """When the transfer tid (None: all of them) was last reloaded, by any view (0: not in this session)"""
    return max(self.reloaded.get(None, 0.0), self.reloaded.get(tid, 0.0))

  def reload_due(self, seconds, tids=None):
    """A view's automatic reload: of these transfers (None: all) those not reloaded within the seconds, by any view
    (several views that show the same do not each ask again: a Reload tests every endpoint) -> whether any was"""
    now = time.time()
    if tids is None:
      if now - self.last_reload() < seconds:
        return False
      self.reload()
      return True
    due = [t for t in (self.get(tid) for tid in tids) if t is not None and now - self.last_reload(t.id) >= seconds]
    if due:
      self.reload(due)
    return bool(due)

  def ensure_tested(self, endpoint):
    """A Globus, S3, SMB or WebDAV endpoint not tested yet in this session (that can be): tested now, once"""
    if endpoint.id in self.endpoint_status or endpoint.state != "not connected":
      return
    if endpoint.kind == "globus" and G.logged_in():
      self.test_globus(endpoint)
    elif endpoint.kind in E.RCLONE_KINDS:
      self.test_s3(endpoint)

  def test_s3(self, endpoint, done=None, write=False):
    """Connect/Test of an S3, SMB or WebDAV endpoint (in a thread): its folder listed (write: also a marker written and deleted);
    its status of this session, then done(state, words) on the UI thread"""
    d = endpoint.definition
    self.endpoint_status[endpoint.id] = ("connecting", "asking it")
    self.endpoint_event(endpoint.id, f"testing: its folder {d.settings.get('path') or '/'} listed with rclone" + (", a marker written and deleted" if write else ""),
                        "connecting")
    started = time.monotonic()
    self.changed(None, save=False)
    def work():
      try:
        e = RC.Endpoint(d)
        words = RC.test(e.env, e.path(d.settings.get("path", "/")), write=write)
        result = ("connected", words)
      except RC.RcloneError as err:
        result = ("not set up" if "keyring has no" in str(err) else "failed", str(err))
      except Exception as err:
        result = ("failed", str(err))
      def finish():
        self.endpoint_finished(endpoint.id, started, result, "rclone")
        self.changed(None, save=False)
        if done is not None:
          done(*result)
      self.from_thread(finish)
    threading.Thread(target=work, daemon=True, name=f"s3 test {endpoint.name}").start()

  def globus_check(self, t, report):
    """The check of a Globus transfer (in a thread): the login, both collections, the sources (each match of a
    pattern) and the destination; what remains is not known before (Globus compares at the run)"""
    plan = {"steps": {}, "routes": {}, "mover": "globus"}
    def step(state, text):
      plan["steps"]["globus"] = {"state": state, "text": text}
      report(_copy(plan))
    try:
      step("running", "asking Globus …")
      src_cid, paths, dst_cid, dest = self.globus_ends(t)
      tc = G.client()
      src, dst = G.collection(tc, src_cid), G.collection(tc, dst_cid)
      found = G.items(tc, src_cid, paths, dest)
      kind = G.kind_of(tc, dst_cid, dest)
      if kind == "file":
        raise G.GlobusError("failed", f"{dest} is a file in {dst['name']}, not a folder")
      words = f"Globus: {src['name']} → {dst['name']}: {len(found)} item{'s' if len(found) != 1 else ''}" + (
        "" if kind else " (the destination folder is created)")
      plan["globus_items"] = [list(i) for i in found]
      plan["collections"] = {"source": src, "dest": dst}
      plan["routes"]["globus"] = {"ok": True, "runs_on": ["globus"]}
      plan["recommended"] = "globus"
      step("ok", words)
    except G.GlobusError as e:
      plan["routes"]["globus"] = {"ok": False, "why": e.words, "runs_on": ["globus"], "state": e.state}
      step("bad", f"Globus: {e.words}")
    plan["done"] = True
    return plan

  # ---- the relay (in slurp)
  def run_relay(self, t):
    try:
      source, dest = self.hosts(t)
      facts = P.facts(source)
      relay = RL.Relay(source, dest, R.sources(t), t.dest["path"], t.options, facts.get("version")).start()
    except Exception as e:
      self.from_thread(self.ended, t, None, f"the run did not start: {e}")
      return
    self.relays[t.id] = relay
    self.from_thread(self.set_state, t, "running")
    while relay.poll() is None:
      time.sleep(1)
      self.from_thread(self.relay_progress, t, relay)
    code = relay.wait(30)
    self.relays.pop(t.id, None)
    self.from_thread(self.relay_progress, t, relay)
    self.from_thread(self.relay_ended, t, relay, code)

  def set_state(self, t, state, message=None):
    if t.state in ("pausing",) and state == "running":
      return
    t.state = state
    if message is not None:
      t.message = message
    self.changed(t)

  def relay_progress(self, t, relay):
    with relay.lock:
      p, out = dict(relay.output.progress), relay.output
      current, errors, error_count, files = out.current, list(out.errors), out.error_count, out.files
    t.progress["phase"] = "copying" if p or current else "comparing"
    if not p and not current:
      self.changed(t, save=False)
    self.progress(t, p, current=current, files=files, errors=errors, error_count=error_count, transport=relay.rate)

  def relay_ended(self, t, relay, code):
    message = relay.error
    if code not in (0, 23, 24) and not relay.stopped and not message:
      message = "; ".join(relay.output.errors[-2:])
    lost = not relay.stopped and code in (12, 255, None) and self.not_ready(t)
    if lost: # (a tab's connection broke: the run goes on when it is back)
      t.event(f"the connection broke ({message or code}): going on when both are connected")
      M.record_run(t, "interrupted", message or f"rsync ended with {code}")
      t.state, t.message = "waiting", "the connection broke: it goes on when both tabs are connected"
      t.pending = {"resume": True}
      self.changed(t)
      return
    self.ended(t, code, message, stats=relay.output.stats, stopped=relay.stopped)

  # ---- runs on a cluster (detached, transfer job)
  # ---- rclone (S3): on this machine, or on the cluster of a tab
  def tab_end(self, t):
    """The end of an rclone transfer that is a tab (or this machine)"""
    return t.source if E.is_tab(E.ref_id(t.source)) else t.dest

  def s3_of(self, ref, keys=None):
    """The rclone endpoint (S3, SMB, WebDAV) of an end (None: not one); keys None: from the keyring, else placeholders"""
    d = self.endpoint_store.get(E.ref_id(ref))
    return RC.Endpoint(d, keys, placeholder=keys is not None) if d is not None and d.kind in E.RCLONE_KINDS else None

  def rc_end(self, ref, keys=None, placeholder=False):
    """The rclone remote of an end: an S3, SMB or WebDAV endpoint; a cluster tab, reached over slurp's SSH (the
    route rclone here); None: this machine (its paths as they are). placeholder: for Copy as a command"""
    found = self.s3_of(ref, keys if placeholder else None)
    if found is not None or not E.is_tab(E.ref_id(ref)):
      return found
    cluster = self.end_cluster(ref)
    if cluster is None:
      if not placeholder:
        raise NotConnected(f"the tab {M.tab_name(ref.get('tab'))} is not open")
      cluster = types.SimpleNamespace(destination=(ref.get("tab") or {}).get("destination") or E.ref_id(ref)[4:], connection=None)
    if not cluster.destination: # (this machine)
      return None
    if not placeholder and not (cluster.connection and cluster.connection.ready):
      raise NotConnected(f"connect {cluster.name} first")
    return RC.TabEnd(cluster, placeholder=placeholder)

  def secrets_agreed(self, t):
    """Did the user agree to send the secrets of its endpoint (S3, SMB, WebDAV) to the cluster that runs rclone?"""
    tab = self.tab_end(t)
    s3 = t.dest if tab is t.source else t.source
    where = (tab.get("tab") or {}).get("destination") or ""
    return E.ref_id(s3) in (t.secrets_to or {}).get(where, [])

  def rclone_sources(self, t, s3_src, src_cluster=None):
    """[(path, is a folder)] of the sources (a pattern: not a folder): on S3, here, or on a tab"""
    out = []
    for p in R.sources(t):
      if R.is_pattern(p):
        out.append((p, False))
      elif s3_src is not None:
        out.append((p, s3_src.kind_of(p) == "dir"))
      elif src_cluster is not None and src_cluster.destination:
        found = Host(src_cluster).sh('[ -d "$1" ]', p)
        out.append((p, found.returncode == 0))
      else:
        out.append((p, os.path.isdir(p)))
    return out

  def rclone_steps(self, t, keys=None):
    """The rclone runs of a run on this machine: [(argv, env)] (keys: placeholders, for Copy as a command). A tab is
    reached over slurp's SSH session"""
    placeholder = keys is not None
    def end(ref): # (a tab: a remote only for rclone here; on its cluster its paths are the cluster's own)
      k = keys and keys(ref)
      return self.rc_end(ref, k, placeholder) if t.route == "rclone-here" else self.s3_of(ref, k)
    src_s3, dst_s3 = end(t.source), end(t.dest)
    env = {**(src_s3.env if src_s3 else {}), **(dst_s3.env if dst_s3 else {})}
    dest = dst_s3.path(t.dest.get("path", "/")) if dst_s3 else t.dest.get("path", "")
    sources = self.rclone_sources(t, src_s3) if keys is None else [(p, None) for p in R.sources(t)]
    steps = []
    for folder, rules, _ in RC.groups([(p, bool(d)) for p, d in sources]):
      if keys is not None: # (Copy as a command: a folder or a file is not known: both rules)
        def both(p): # (a path: as a file, and as a folder; the root: all of it)
          name = p.rstrip("/").rsplit("/", 1)[-1]
          return ["+ /**"] if not name else [f"+ /{name}"] + ([] if R.is_pattern(p) else [f"+ /{name}/**"])
        rules = [r for p, _ in sources if (p.rstrip("/").rsplit("/", 1)[0] or "/") == folder for r in both(p)] + ["- **"]
      src = src_s3.path(folder) if src_s3 else folder
      steps.append((RC.copy_argv(src, dest, rules, t.options), env))
    return steps

  def run_rclone_here(self, t):
    """rclone on this machine (this machine and S3, S3 and S3): its statistics as the progress; Pause ends it"""
    try:
      steps = self.rclone_steps(t)
    except Exception as e:
      self.from_thread(self.ended, t, None, f"the run did not start: {e}")
      return
    over = [c.name for c in (self.end_cluster(ref) for ref in (t.source, t.dest) if E.ref_id(ref).startswith("tab:")) if c is not None]
    self.from_thread(self.set_state, t, "running", "rclone on slurp's machine" + (f", {over[0]} over slurp's SSH" if over else ""))
    done_bytes, done_files, errors, code = 0, 0, [], 0
    for argv, env in steps:
      if t.id in self.stopping:
        break
      try:
        proc = subprocess.Popen(["rclone", "--config", "", *argv], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, text=True, env={**os.environ, **env}, start_new_session=True)
      except OSError as e:
        self.from_thread(self.ended, t, None, f"rclone did not start: {e}")
        return
      self.rclones[t.id] = proc
      last = None
      for line in proc.stderr:
        s = RC.stats_of(line)
        if s is not None:
          last = s
          self.from_thread(self.progress, t, {"bytes": done_bytes + s["bytes"], "rate": s["rate"], "eta": s["eta"]},
                           s["current"], done_files + s["files"], list(errors), len(errors))
        else:
          err = RC.error_of(line)
          if err and not err.startswith("There was nothing to transfer"):
            errors.append(err)
      rc = proc.wait()
      if last:
        done_bytes, done_files = done_bytes + last["bytes"], done_files + last["files"]
      if rc and not code:
        code = rc
    self.rclones.pop(t.id, None)
    stopped = t.id in self.stopping
    self.stopping.discard(t.id)
    def end():
      t.errors = errors[-200:]
      self.ended(t, code, RC.causes(errors) if code and not stopped else "", stopped=stopped)
    self.from_thread(end)

  def run_rclone_cluster(self, t):
    """rclone on the cluster of the tab (detached, or as a transfer job), through the runner; the secrets of the
    endpoint in the run's folder (the user agreed): read and deleted at the start"""
    try:
      tab = self.tab_end(t)
      cluster = self.end_cluster(tab)
      if cluster is None:
        raise NotConnected("its tab is not open")
      client = Host(cluster)
      local_side = "source" if tab is t.source else "dest"
      s3 = self.s3_of(t.dest if local_side == "source" else t.source)
      if t.runs_on != "job": # (a transfer job runs it on a node of its partition: rclone may be there only)
        have = client.sh("command -v rclone >/dev/null 2>&1 && rclone version 2>/dev/null | head -n 1", retry=False)
        if have.returncode:
          raise OSError(f"rclone is not installed on the login node of {client.name}: run it as a transfer job (Edit…, Route)")
      if local_side == "source":
        local, remote = self.rclone_sources(t, None, cluster), []
      else:
        local, remote = [], self.rclone_sources(t, s3)
      folder = RN.folder_of(client, t)
      text = RC.cluster_command(t, local_side, s3, remote, local, t.dest.get("path", ""))
      folder = RN.prepare(client, t, text, job=t.runs_on == "job")
      while self.keys_looked.get(t.id) == math.inf: # (those of the run before are being removed: not these)
        time.sleep(0.1)
      client.write(f"{folder}/keys", RC.keys_file(s3.env), 0o600)
      run = {"folder": folder, "client": local_side, "target": ""}
      if t.runs_on == "job":
        run["job"] = RN.submit(client, folder)
        state, message = "queued", f"transfer job {run['job']}"
      else:
        run["host"] = RN.start_detached(client, folder)
        state, message = "running", f"rclone on {run['host'] or client.name}"
      t.event(f"the keys of {s3.definition.name} sent to {client.name} for this run (deleted when it starts)")
    except Exception as e:
      log.debug(f"transfer {t.name}: {e!r}")
      self.from_thread(self.ended, t, None, f"the run did not start: {e}")
      return
    def started():
      t.run.update(run)
      t.event(message)
      self.set_state(t, state, message)
      self.followed[t.id] = time.monotonic() + 2
    self.from_thread(started)

  def keys_there(self, t):
    """Its run on a cluster is sent keys: kept (in the store too) until they are gone for certain, whatever becomes of the transfer"""
    end = self.tab_end(t)
    place = {"transfer": t.id, "endpoint": E.ref_id(end), "tab": end.get("tab")}
    if place not in self.store.keys:
      self.store.keys.append(place)

  def remove_keys(self, place):
    """The keys of a run that is over removed on its cluster (the run removes them as it starts, but the connection may have been lost before
    it did), once its tab can be asked"""
    tid, cluster = place["transfer"], self.end_cluster(place)
    if cluster is None or not Host(cluster).ready:
      return
    def work():
      gone = False
      try:
        host = Host(cluster)
        gone = not host.sh('rm -f "$1/keys"', RN.folder_of(host, types.SimpleNamespace(id=tid)), retry=False).returncode
      except Exception as e:
        log.debug(f"removing the keys of the transfer {tid}: {e!r}")
      self.from_thread(done, gone)
    def done(gone):
      self.keys_looked[tid] = 0 if gone else time.monotonic() + 60
      t = self.get(tid)
      if place not in self.store.keys:
        return
      if not gone: # (those of the same transfer on another cluster have their turn before it is tried again)
        self.store.keys.append(self.store.keys.pop(self.store.keys.index(place)))
      elif t is None or not t.active: # (a run that began meanwhile sends them again)
        self.store.keys.remove(place)
        self.store.save()
    self.keys_looked[tid] = math.inf
    threading.Thread(target=work, daemon=True).start()

  def verify(self, t, done):
    """Verify (rclone check --one-way: is everything of the sources on the destination, the same?) on this machine,
    in a thread: done((ok, words)) on the UI thread"""
    def work():
      try:
        if t.route != "rclone-here":
          raise OSError("Verify runs where slurp does: for rclone on a cluster, Check again says what remains")
        differ, missing, words = 0, 0, []
        for argv, env in self.rclone_steps(t):
          src, dst = argv[-2], argv[-1]
          rules = [a for i, a in enumerate(argv) if i and argv[i - 1] == "--filter"]
          result = RC.run(["check", "--one-way", *[a for r in rules for a in ("--filter", r)], src, dst], env, timeout=3600)
          text = result.stderr or ""
          m = re.search(r"(\d+) differences found", text)
          differ += int(m.group(1)) if m else 0
          m = re.search(r"(\d+) files missing", text)
          missing += int(m.group(1)) if m else 0
          if result.returncode and not m:
            words.append(RC.said(result))
        if words:
          result = (False, "; ".join(words))
        elif differ or missing:
          result = (False, f"{differ} difference{'s' if differ != 1 else ''}" + (f" ({missing} missing on the destination)" if missing else ""))
        else:
          result = (True, "everything of the sources is on the destination, the same")
      except Exception as e:
        result = (False, f"not verified: {e}")
      self.from_thread(done, result)
    threading.Thread(target=work, daemon=True, name=f"verify {t.name}").start()

  def verify_now(self, t, tell=None):
    """Verify, as a view starts it (its button): verifying while it goes on (every view of the transfer shows it, none
    starts a second one), its events, and the result said to who clicked (tell: as say's). False: not now (one goes
    on, or a run)"""
    if t.id in self.verifying or t.active:
      return False
    self.verifying.add(t.id)
    t.event("verifying (rclone check) …")
    self.changed(t, save=False)
    def verified(result):
      ok, words = result
      self.verifying.discard(t.id)
      t.event(f"verified: {words}")
      self.changed(t)
      self.say(t, words, "information" if ok else "warning", 10, tell, title=f"{t.name}: Verify")
    self.verify(t, verified)
    return True

  def rclone_check(self, t, report):
    """The check of an rclone transfer (in a thread): rclone where it runs (with a tab: on its cluster, or here
    reaching it over slurp's SSH: each route offered, the first that can recommended), the keys, the sources and what
    they hold, the destination (S3: listed, and written: a marker written and deleted)"""
    plan = {"steps": {}, "routes": {}, "mover": "rclone"}
    routes = E.rclone_routes(self.endpoint_store, t.source, t.dest) or ["rclone-here"]
    def step(state, text):
      plan["steps"]["rclone"] = {"state": state, "text": text}
      report(_copy(plan))
    step("running", "checking with rclone …")
    words, why, runs = [], {}, {}
    tab = self.tab_end(t) if "rclone-cluster" in routes else None
    cluster = self.end_cluster(tab) if tab is not None else None
    for route in routes: # (where rclone runs: there, and new enough)
      try:
        if route == "rclone-cluster" or (tab is not None and cluster is not None and cluster.destination):
          if cluster is None or (cluster.destination and not (cluster.connection and cluster.connection.ready)):
            raise RC.RcloneError(f"connect {M.tab_name((tab.get('tab') or {}))} first")
        if route == "rclone-cluster":
          found = RC.version_of(Host(cluster).sh("rclone version 2>/dev/null | head -n 1").stdout or "")
          partition = P.partition_of(cluster, site_of)
          if found:
            words.append(f"rclone {'.'.join(map(str, found))} on {cluster.name}")
            runs[route] = ["detached"] + (["job"] if partition else [])
          elif partition: # (the login nodes have none: a transfer job may find it on a node of the partition)
            words.append(f"rclone is not on the login node of {cluster.name}: it runs as a transfer job on a node of "
                         f"{partition} (rclone there is checked before Next)")
            runs[route] = ["job"]
          else:
            raise RC.RcloneError(f"rclone is not installed on {cluster.name} (it runs there)")
        else:
          here = RC.version()
          if not here:
            raise RC.RcloneError("rclone is not installed on the machine slurp runs on")
          if tab is not None and cluster is not None and cluster.destination:
            ok, words_ = RC.relay_ready()
            if not ok:
              raise RC.RcloneError(words_)
            words.append(f"rclone {'.'.join(map(str, here))} on the machine slurp runs on, {cluster.name} over slurp's SSH")
          else:
            words.append(f"rclone {'.'.join(map(str, here))} on the machine slurp runs on")
          runs[route] = ["slurp"]
      except (RC.RcloneError, OSError, NotConnected) as e:
        why[route] = str(e)
    usable = [r for r in routes if r in runs]
    def failed(text):
      for route in routes:
        plan["routes"][route] = {"ok": False, "why": why.get(route) or text,
                                 "runs_on": runs.get(route) or (["slurp"] if route == "rclone-here" else ["detached"])}
      step("bad", "rclone: " + "; ".join(dict.fromkeys(why.get(r) or text for r in routes)))
      plan["done"] = True
      return plan
    if not usable:
      return failed("")
    first = usable[0]
    plan["runs_on"] = runs[first]
    try:
      src_s3, dst_s3 = self.s3_of(t.source), self.s3_of(t.dest)
      if src_s3 is not None:
        sources = self.rclone_sources(t, src_s3)
        sized = [src_s3.path(p) for p, _ in sources if not R.is_pattern(p)]
        if sized:
          found = RC.size(src_s3.env, sized)
          plan["total_bytes"], plan["total_files"] = found["bytes"], found["files"]
          words.append(f"the sources hold {P.human(found['bytes'])} in {found['files']} files")
      elif first == "rclone-here":
        src_end = self.rc_end(t.source)
        sized = [p for p in R.sources(t) if not R.is_pattern(p)]
        missing = [p for p in sized if (src_end.kind_of(p) if src_end is not None else (p if os.path.exists(p) else None)) is None]
        if missing:
          raise RC.RcloneError(f"{missing[0]} is not there")
        if sized:
          found = RC.size(src_end.env if src_end else {}, [src_end.path(p) for p in sized] if src_end else sized)
          plan["total_bytes"], plan["total_files"] = found["bytes"], found["files"]
          words.append(f"the sources hold {P.human(found['bytes'])} in {found['files']} files")
      if dst_s3 is not None: # (a folder not there yet is made by the run: the nearest one there is tested)
        target = "/" + t.dest.get("path", "/").strip("/")
        probe = target
        while probe != "/" and dst_s3.kind_of(probe) is None:
          probe = posixpath.dirname(probe.rstrip("/")) or "/"
        words.append("the destination: " + RC.test(dst_s3.env, dst_s3.path(probe), write=True)
                     + ("" if probe == target else f" (in {probe}: {target} is made at the run)"))
    except (RC.RcloneError, OSError, NotConnected) as e:
      return failed(str(e))
    for route in routes:
      plan["routes"][route] = ({"ok": True, "runs_on": runs[route]} if route in runs else
                               {"ok": False, "why": why[route], "runs_on": ["slurp"] if route == "rclone-here" else ["detached"]})
    plan["recommended"] = first
    step("ok", "; ".join(words) + "".join(f"; not {M.ROUTES[r]}: {why[r]}" for r in routes if r in why))
    plan["done"] = True
    return plan

  def client_cluster(self, t):
    """The tab whose cluster runs the mover (rsync: the source's, a pull: the destination's; rclone on the cluster: the
    end that is a tab, whichever it is); None: that tab is not open (or the end is no tab)"""
    if t.route == "rclone-cluster":
      return self.end_cluster(self.tab_end(t))
    src, dst = self.ends(t)
    return dst if client_side(t.route) == "dest" else src

  def client(self, t):
    if t.route == "rclone-cluster":
      cluster = self.client_cluster(t)
      if cluster is None:
        raise NotConnected("its tab is not open")
      return Host(cluster)
    source, dest = self.hosts(t)
    return source if client_side(t.route) == "source" else dest

  def run_on_cluster(self, t):
    try:
      source, dest = self.hosts(t)
      client = source if client_side(t.route) == "source" else dest
      facts = P.facts(client)
      if not facts.get("version"):
        raise OSError(f"no rsync on {client.name}")
      target, known, key, master, scope = None, "", False, None, None
      if t.route in ("direct-push", "direct-pull"):
        src, dst = self.ends(t)
        target = P.target_of(dst if t.route == "direct-push" else src)
        if not target or target.get("error"):
          raise OSError((target or {}).get("error") or "the other side cannot be reached")
        known = target.pop("known_hosts", "")
        how = M.login_of(t)
        key = how == "key"
        if how == "you":
          if t.runs_on == "job":
            raise OSError("a transfer job cannot use your login (it runs without you): choose the temporary key, or detached")
          master = RN.control_path(t.id)
        rrsync = ((t.plan.get("routes") or {}).get(t.route) or {}).get("rrsync") if key else ""
        scope = RN.key_scope(t, t.route) if rrsync else None
      folder = RN.folder_of(client, t)
      text = RN.command(t, t.route, folder, facts["version"], target, key=key, master=master, scope=scope)
      login = RN.preflight(target, folder, key, master) if target else ""
      folder = RN.prepare(client, t, text, job=t.runs_on == "job", known_hosts=known, login=login)
      run_target = (target or {}).get("host", "")
      if key:
        self.install_key(t, client, source if client is dest else dest, folder, rrsync if scope else "", scope)
      run = {"folder": folder, "client": client_side(t.route), "target": run_target}
      if t.runs_on == "job":
        run["job"] = RN.submit(client, folder)
        state = "queued"
        message = f"transfer job {run['job']}"
      else:
        run["host"] = RN.start_detached(client, folder)
        state, message = "running", f"on {run['host'] or client.name}"
    except Exception as e:
      log.debug(f"transfer {t.name}: {e!r}")
      self.from_thread(self.ended, t, None, f"the run did not start: {e}")
      return
    def started():
      t.run.update(run)
      t.event(message)
      self.set_state(t, state, message)
      self.followed[t.id] = time.monotonic() + 2
    self.from_thread(started)

  def install_key(self, t, client, server, folder, rrsync="", scope=None):
    """The temporary key (opt-in): made on the cluster that runs rsync, allowed on the other one for a while (with
    rrsync there: only in the transfer's folder, only one way)"""
    public = RN.make_key(client, folder, t)
    hours = 12 + 3 * ((t.plan.get("routes", {}).get(t.route, {}).get("estimate") or [0, 0])[1] / 3600)
    if t.runs_on == "job":
      hours += 24 # (it may wait in the queue)
    hours = min(hours, 24 * 14)
    push = t.route == "direct-push"
    RN.install_key(server, RN.key_line(public, t, hours, rrsync, "-wo" if push else "-ro", scope or ""), t,
                   make=scope if scope and push else "")
    t.event(f"temporary key installed on {server.name} (for {hours:.0f} h; "
            + (f"rsync only, only {'writing to' if push else 'reading in'} {scope})" if scope else "any rsync there: no rrsync on it)"))

  # ---- your login now (a direct route that logs in with a password or a code): an ssh connection that stays open on
  # the login node of the cluster that runs rsync; you answer in a terminal
  def login_parts(self, t):
    """(the cluster that runs rsync, the script and its arguments that log in to the other one there, in a terminal)"""
    source, dest = self.hosts(t)
    client = source if client_side(t.route) == "source" else dest
    src, dst = self.ends(t)
    target = P.target_of(dst if t.route == "direct-push" else src)
    if not target or target.get("error"):
      raise OSError((target or {}).get("error") or "the other side cannot be reached")
    known = target.pop("known_hosts", "")
    folder = RN.folder_of(client, t)
    return client.cluster, RN.LOGIN_SCRIPT, RN.login_args(t, folder, target, known)

  def login_state(self, t, done):
    """Is your login of t open? done((open, login node) or (None, why)) on the UI thread (in a thread)"""
    def work():
      try:
        source, dest = self.hosts(t)
        client = source if client_side(t.route) == "source" else dest
        if not client.ready:
          raise NotConnected(f"{client.name} is not connected")
        src, dst = self.ends(t)
        target = P.target_of(dst if t.route == "direct-push" else src)
        state = RN.login_state(client, t, target, RN.folder_of(client, t))
      except Exception as e:
        state = (None, str(e))
      self.logins[t.id] = (state, time.monotonic())
      self.from_thread(done, state)
    threading.Thread(target=work, daemon=True, name=f"login of {t.name}").start()

  def close_login(self, t, done=None):
    """Disconnect: your login of t closed (in a thread)"""
    def work():
      try:
        source, dest = self.hosts(t)
        client = source if client_side(t.route) == "source" else dest
        src, dst = self.ends(t)
        target = P.target_of(dst if t.route == "direct-push" else src)
        RN.close_login(client, t, target, RN.folder_of(client, t))
        self.logins[t.id] = ((False, ""), time.monotonic())
        self.from_thread(t.event, "your login closed (Disconnect)")
      except Exception as e:
        log.debug(f"closing the login of {t.name}: {e!r}")
      if done is not None:
        self.from_thread(done)
    threading.Thread(target=work, daemon=True, name=f"closing the login of {t.name}").start()

  def remove_key(self, t):
    if M.login_of(t) != "key" or t.route not in ("direct-push", "direct-pull"):
      return
    def work():
      try:
        source, dest = self.hosts(t)
        server = dest if t.route == "direct-push" else source
        if server.ready and RN.remove_key(server, t):
          self.from_thread(t.event, f"temporary key removed from {server.name}")
      except Exception as e:
        log.debug(f"removing the key of {t.name}: {e!r}")
    threading.Thread(target=work, daemon=True).start()

  def poll(self, t):
    """Look at a run on a cluster, or a Globus task (in a thread)"""
    if t.runs_on == "globus":
      self.poll_globus(t)
      return
    try:
      client = self.client(t)
      if not client.ready:
        raise NotConnected(f"{client.name} is not connected")
      status = RN.status(client, t.run.get("folder", ""), t.run.get("job", ""))
    except NotConnected as e:
      self.from_thread(self.unreachable, t, str(e))
      return
    except Exception as e:
      log.debug(f"looking at {t.name}: {e!r}")
      self.from_thread(self.unreachable, t, f"no answer: {e}")
      return
    finally:
      self.polling.discard(t.id)
    self.from_thread(self.polled, t, status)

  def unreachable(self, t, why):
    if t.state not in ("pausing",):
      t.message = f"{why}: it runs on, slurp shows it again when it can look"
    self.changed(t, save=False)

  def polled(self, t, status):
    if not t.run:
      return
    out = R.Output()
    this_run = status.get("log", "").rpartition("== run ")[2] # (the log has all runs: this one's part)
    out.feed(this_run)
    out.close()
    errors, error_count, stats = out.errors, out.error_count, out.stats
    if t.route == "rclone-cluster": # (its errors: the lines rclone's command wrote, one per file)
      errors = [l.strip() for l in this_run.splitlines()[1:] if l.strip() and not l.startswith("==")][-200:]
      error_count, stats = len(errors), None
    p = RN.progress_of(status.get("progress"))
    if p:
      # (before its first progress line rsync compares the files: with checksums that reads all of them)
      t.progress["phase"] = "comparing" if p.get("phase") == "scanning" else "copying"
      if p.get("phase") in ("copying", "ended", "scanning") and t.state in ("queued", "starting", "waiting"):
        t.state = "running"
        t.message = f"on {status['lock'].split()[1]}" if len(status.get("lock", "").split()) > 1 else ""
      self.progress(t, {"bytes": p.get("bytes", 0), "percent": p.get("percent", 0), "rate": p.get("rate", 0.0),
                        "eta": p.get("rsync_eta"), **({"left": p["left"], "checked": p["checked"]} if "left" in p else {})},
                    current=p.get("current", ""), files=p.get("files", 0), errors=errors, error_count=error_count)
    job = status.get("job", "")
    if job and job_gone(0, job): # (listed as ended for a while after its end: gone)
      job = ""
    if job and t.state == "queued":
      t.message = f"transfer job {t.run.get('job')}: {job.lower()}"
    result = status.get("result")
    if result and t.run.get("job") and str(result.get("job") or "") not in ("", str(t.run["job"])):
      result = None # (the result of another job, a run before: this one has not ended, it may wait in the queue)
    ended = result is not None and not status.get("lock")
    if t.runs_on == "job" and not job and result is None and not status.get("lock"):
      ended = True # (the job is gone without a result: cancelled, its time was up, its node failed)
    if t.runs_on == "detached" and result is None and not status.get("lock") and not status.get("alive") and t.state != "starting":
      ended = True # (killed without a word)
    if not ended:
      self.changed(t, save=False)
      return
    code = result.get("exit") if result else None
    self.followed.pop(t.id, None)
    stopped = t.state == "pausing"
    if t.runs_on == "job" and not stopped and t.options.get("resubmit") and (code in (20, None)):
      moved = t.progress.get("bytes", 0) > 0
      t.event(f"the transfer job {t.run.get('job')} ended (its time was up?)" + (": submitting the next one" if moved else ""))
      M.record_run(t, "interrupted", f"job {t.run.get('job', '')} ended before the transfer did")
      if moved:
        t.state = "new"
        self.changed(t)
        self.start(t)
        return
    message = "" if result else "the run ended without a result" + (" (the job was cancelled, or its time was up)" if t.runs_on == "job" else "")
    if result and result.get("login") == "refused":
      message = self.login_refused(t, result, status.get("log", ""))
    if t.route == "rclone-cluster" and code and not stopped and not message: # (why, from rclone's errors)
      message = RC.causes([e for e in map(RC.error_of, errors) if e]) or (
        f"rclone said nothing: its log is {t.run.get('folder')}/log on the cluster" if t.run.get("folder") else "")
    self.ended(t, code, message, stats=stats, stopped=stopped)

  def login_refused(self, t, result, log_text):
    """Why a direct run stopped at once: the host it ran on could not log in to the other cluster (the check had
    logged in from another one, or that key works only from some hosts)"""
    lines = log_text.rpartition("== run ")[2].splitlines()
    at = next((i for i, l in enumerate(lines) if "cannot log in to the other cluster" in l), None)
    said = [l.strip() for l in (lines[at + 1:] if at is not None else []) if l.strip() and not l.startswith("==")]
    side = "dest" if client_side(t.route) == "dest" else "source"
    checked = ((t.plan.get("facts") or {}).get(side) or {}).get("host", "")
    host, target = result.get("host") or "the cluster", t.run.get("target") or "the other cluster"
    why = said[-1] if said else "the login was refused"
    if M.login_of(t) == "you":
      return (f"your login from {host} to {target} is not open (closed, unused for {RN.PERSIST}, or opened on another login "
              f"node than {host}) ({why}). Establish connection, then Run now.")
    hint = (" A transfer job runs on a node of its partition: the other site may accept your key only from some hosts "
            "(e.g. its login nodes)." if t.runs_on == "job" else
            " It may accept your key only from some hosts (e.g. from= in authorized_keys at JSC).")
    return (f"{host} could not log in to {target} by itself ({why})" + (f"; the check had logged in from {checked}" if checked and checked != host else "")
            + "." + hint + " Check again, or choose another route (Edit…).")

  # ---- the progress of a run
  def progress(self, t, p, current="", files=0, errors=(), error_count=0, transport=None):
    if not p and not current:
      return
    prog = t.progress
    if t.state == "starting":
      t.state = "running"
    done = p.get("bytes", prog.get("bytes", 0))
    prog.update(bytes=done, rsync_percent=p.get("percent"), rate=p.get("rate", 0.0), current=current or prog.get("current", ""),
                files=files, errors=error_count, updated=time.time())
    if transport:
      prog["transport"] = transport
    if "left" in p:
      prog["left"], prog["checked"] = p["left"], p["checked"]
    history = prog.setdefault("history", [])
    history.append([round(time.time(), 1), done])
    del history[:-RATE_POINTS]
    total = prog.get("total")
    if total:
      prog["percent"] = min(100.0, 100.0 * done / total) if total else 0.0
    elif p.get("percent") is not None:
      prog["percent"] = float(p["percent"])
    rate = average_rate(history) or prog.get("rate") or 0
    if total and rate:
      prog["eta"] = max(total - done, 0) / rate
    elif p.get("eta") is not None:
      prog["eta"] = p["eta"]
    t.errors = list(errors)[-200:]
    self.changed(t, progress_only=True)

  # ---- the end of a run
  def ended(self, t, code, message="", stats=None, stopped=False):
    outcome = RC.outcome if t.route in ("rclone-here", "rclone-cluster") else R.outcome
    state, words = outcome(code, stopped) if code is not None else ("paused" if stopped else "failed", message or "")
    if message and state not in ("paused",):
      words = f"{words}; {message}" if words and message not in words else message
    if stats:
      t.progress["stats"] = stats
    if t.run.get("route") == "rclone-cluster": # (one that an older slurp started, too)
      self.keys_there(t)
    entry = M.record_run(t, state, words)
    self.followed.pop(t.id, None)
    t.state, t.message = state, words
    t.event(f"run ended: {M.STATES.get(state, state)}" + (f" ({words})" if words else ""))
    self.remove_key(t)
    if state == "done" or (state == "done-errors" and t.progress.get("total")): # (done: all of it, total known or not)
      t.progress["percent"] = 100.0
    self.changed(t)
    severity = {"done": "information", "done-errors": "warning", "paused": "information"}.get(state, "error")
    self.announce(t, {"done": "done", "done-errors": f"done, with errors ({t.progress.get('errors', 0)} files)",
                      "paused": "paused", "failed": f"failed: {words}"}.get(state, state), severity, 10 if severity != "information" else 6)
    return entry

  # ---- pause, continue
  def pause(self, t, tell=None):
    """Stop the run as a pause (a transfer job is cancelled: the UI warns first); one that waits for its tabs: it no
    longer waits. A pause that does not work is said to who asked for it (tell: as say's)"""
    if t.state == "waiting" and not t.run:
      t.state, t.message, t.pending = "new", "it no longer waits", None
      self.changed(t)
      return
    if not t.active:
      return
    prev, t.state = t.state, "pausing"
    was, t.message = t.message, "pausing …"
    self.changed(t)
    proc = self.rclones.get(t.id)
    if proc is not None or (t.route == "rclone-here" and prev == "starting"):
      self.stopping.add(t.id)
      if proc is not None:
        proc.terminate()
      return
    relay = self.relays.get(t.id)
    if relay is not None:
      threading.Thread(target=relay.stop, daemon=True).start()
      return
    if prev == "starting":
      return # (it starts and is stopped once it has its handles)
    if t.runs_on == "globus" and t.run.get("task"):
      self.pause_globus(t, prev, was, tell)
      return
    def work():
      try:
        client = self.client(t)
        if t.runs_on == "job" and t.run.get("job"):
          result = client.run(["scancel", t.run["job"]], timeout=60, retry=False)
          if result.returncode:
            raise OSError((result.stderr or "").strip()[:200] or "scancel failed")
        else:
          lock = RN.status(client, t.run.get("folder", "")).get("lock", "")
          if not RN.stop(client, lock):
            raise OSError("the run could not be reached (another login node?)")
      except Exception as e:
        self.from_thread(self.pause_failed, t, prev, was, e, tell)
        return
      self.followed[t.id] = 0
    threading.Thread(target=work, daemon=True).start()

  @staticmethod
  def paused_mid_run(t):
    """Paused while a run went on (Pause, slurp's end, a broken connection): Continue goes on with it"""
    return t.state == "paused" and bool(t.runs) and t.runs[-1]["result"] in ("paused", "interrupted")

  def resume(self, t, tell=None):
    """Continue a paused transfer: a new run (rsync goes on where it stopped). Only a paused transfer continues: one
    that ended runs anew (Run now). Not while a Verify of it goes on: said to who clicked (tell: as say's)"""
    if t.state != "paused":
      return
    if t.id in self.verifying:
      self.say(t, VERIFIED, "warning", tell=tell)
      return
    self.start(t)

  # ---- every second (on the UI thread)
  def tick(self):
    mono = time.monotonic()
    for t in list(self.transfers):
      # runs on a cluster: look at them
      if t.id in self.followed and t.id not in self.polling and mono >= self.followed[t.id]:
        self.followed[t.id] = mono + (POLL_SHOWN if t.id in self.shown else POLL_HIDDEN)
        self.polling.add(t.id)
        threading.Thread(target=self.poll, args=(t,), daemon=True).start()
      # waiting for its tabs
      if t.state == "waiting" and getattr(t, "pending", None) is not None and not self.not_ready(t):
        t.state = "new"
        self.start(t)
    for place in list(self.store.keys):
      t = self.get(place["transfer"])
      if (t is None or not t.active) and mono >= self.keys_looked.get(place["transfer"], 0):
        self.remove_keys(place)

  # ---- checks
  def probe_node(self, t, route, partition, account, done):
    """The login of a direct route from a node of a partition, as a transfer job would (srun, in a thread):
    done((True | False | None, words)) on the UI thread; None: no node within a while (not checked)"""
    def work():
      try:
        source, dest = self.hosts(t)
        src, dst = self.ends(t)
        client, other = (source, dst) if route == "direct-push" else (dest, src)
        target = P.target_of(other)
        folder = RN.folder_of(client, t)
        client.sh('mkdir -p "$1" && chmod 700 "$1"', folder, retry=False)
        result = P.login_works_on(client, target, folder, partition, account)
      except Exception as e:
        result = (None, f"not checked: {e}")
      self.from_thread(done, result)
    threading.Thread(target=work, daemon=True, name=f"node check {t.name}").start()

  def probe_rclone_node(self, t, partition, account, done):
    """rclone on a node of a partition, as a transfer job of rclone on the cluster would find it (srun, in a thread):
    done((True | False | None, words)) on the UI thread"""
    def work():
      try:
        result = P.rclone_on(self.client(t), partition, account)
      except Exception as e:
        result = (None, f"not checked: {e}")
      self.from_thread(done, result)
    threading.Thread(target=work, daemon=True, name=f"node check {t.name}").start()

  def test_job(self, t, route, done):
    """sbatch --test-only of the transfer job t would submit (its options), on the cluster that runs rsync (in a
    thread): done((True | False, words)) on the UI thread"""
    def work():
      try:
        if route == "rclone-cluster": # (the tab's cluster: the other end is no tab)
          t.route = route
          client = self.client(t)
        else:
          source, dest = self.hosts(t)
          client = dest if client_side(route) == "dest" else source
        folder = RN.folder_of(client, t)
        client.sh('mkdir -p "$1" && chmod 700 "$1"', folder, retry=False)
        result = RN.test_job(client, t, folder)
      except Exception as e:
        result = (False, f"not tested: {e}")
      self.from_thread(done, result)
    threading.Thread(target=work, daemon=True, name=f"job test {t.name}").start()

  @staticmethod
  def route_passed(t):
    """Did its route pass its last check (a route that logs in only with the temporary key: with it chosen), where it
    runs (the check says where it can: rclone only on the transfer partition's nodes: only as a transfer job)?"""
    info = (t.plan.get("routes") or {}).get(t.route) or {}
    if t.route == "rclone-cluster" and info.get("runs_on") and t.runs_on not in info["runs_on"]: # (rclone only on the nodes)
      return False
    login = M.login_of(t)
    return bool(info.get("ok") or (info.get("keyable") and login == "key") or (info.get("askable") and login == "you"))

  def run_now(self, t, tell=None):
    """Run now (the user's): a route that did not pass its last check (a manual transfer may be added so) is checked
    first, and the run starts only if it passes; why it does not is said to who clicked (tell: as say's). Not while
    a Verify of it goes on (any view's: it compares the two sides as they are): said"""
    if t.active:
      return
    if t.id in self.verifying:
      self.say(t, VERIFIED, "warning", tell=tell)
      return
    if self.route_passed(t):
      self.start(t)
      return
    def then():
      if self.get(t.id) is not t: # (gone meanwhile: no run of a transfer that is not stored)
        return
      if self.route_passed(t):
        self.start(t)
        return
      info = (t.plan.get("routes") or {}).get(t.route) or {}
      t.state = "failed"
      if info.get("ok"): # (the route can, but not where it is set to run)
        t.message = (f"{M.ROUTES.get(t.route, t.route)} cannot run {M.RUNS_ON.get(t.runs_on, t.runs_on)}: the check found it can run only "
                     + " or ".join(M.RUNS_ON.get(r, r) for r in info["runs_on"])
                     + ((t.plan.get("steps") or {}).get("rclone", {}).get("text", "") and f" ({t.plan['steps']['rclone']['text'][:200]})")
                     + ": Edit…, Route")
      else:
        t.message = (f"{M.ROUTES.get(t.route, t.route)} did not pass the check before the run"
                     + (f" ({info.get('why')})" if info.get("why") else "") + ": choose another route (Edit…), or Check again later")
      t.event(t.message)
      self.changed(t)
      self.say(t, t.message, "error", 12, tell)
    if self.recheck(t, then=then, tell=tell):
      t.event("Run now: the route is checked first")

  def recheck(self, t, then=None, tell=None):
    """Check a transfer again as it is set up (its paths, its options): its plan as the check goes (what remains, the
    routes), then() after it (on the UI thread); False if it cannot be now (a run under way; a tab not connected: said
    to who clicked, tell: as say's)"""
    if t.id in self.checking or t.active:
      return False
    missing = self.not_ready(t)
    if missing:
      self.say(t, "connect " + ", ".join(c.name if c else "its closed tab" for c in missing) + " first", "warning", tell=tell)
      return False
    self.checking.add(t.id)
    t.event("checking …")
    def report(plan):
      if self.get(t.id) is t:
        t.plan = plan
        self.changed(t, save=False)
    def done(plan):
      self.checking.discard(t.id)
      if self.get(t.id) is not t: # (gone meanwhile, whichever way: its check is nobody's, and nothing follows it)
        return
      t.plan = plan
      remaining = plan.get("remaining_bytes")
      t.event("checked: " + ("in sync" if remaining == 0 and not plan.get("remaining_files") else
                              f"{P.human(remaining)} in {plan.get('remaining_files', '?')} file{'' if plan.get('remaining_files') == 1 else 's'} to copy"
                              if remaining is not None
                              else plan.get("error") or "what remains is not known"))
      self.changed(t)
      if then is not None: # (Run now: the run, if the route passed)
        then()
    self.check(t, report, done)
    return True

  def check(self, t, report, done):
    """The check of a transfer (in a thread): report(plan) as it goes, done(plan) at the end (on the UI thread)"""
    stop = threading.Event()
    def work():
      try:
        if E.globus_only(self.endpoint_store, t.source, t.dest):
          self.from_thread(done, _copy(self.globus_check(t, lambda p: self.from_thread(report, p))))
          return
        if E.rclone_pair(self.endpoint_store, t.source, t.dest):
          self.from_thread(done, _copy(self.rclone_check(t, lambda p: self.from_thread(report, p))))
          return
        source, dest = self.hosts(t)
        src, dst = self.ends(t)
        plan = P.check(source, dest, t, src, dst, report=lambda p: self.from_thread(report, _copy(p)), stop=stop.is_set,
                       site=site_of)
      except Exception as e:
        log.debug(f"check of {t.name}: {e!r}")
        plan = {"done": True, "error": str(e), "steps": {}, "routes": {}}
      try:
        if E.globus_possible(self.endpoint_store, t.source, t.dest) and not stop.is_set(): # (two linked tabs: Globus too)
          extra = self.globus_check(t, lambda p: None)
          plan.setdefault("routes", {})["globus"] = extra["routes"]["globus"]
          for key in ("globus_items", "collections"):
            if key in extra:
              plan[key] = extra[key]
          plan.setdefault("steps", {})["globus"] = extra["steps"]["globus"]
      except Exception as e: # (a check always ends: a transfer stays "being checked" until done is called)
        log.debug(f"check of {t.name} (Globus): {e!r}")
      self.from_thread(done, _copy(plan))
    threading.Thread(target=work, daemon=True, name=f"check {t.name}").start()
    return stop

  def shutdown(self):
    """slurp ends: its relay runs are paused (rsync keeps what it copied; Continue goes on at the next start); the
    runs on clusters go on"""
    for tid, relay in list(self.relays.items()):
      relay.stop()
    end = time.monotonic() + 5
    for tid, relay in list(self.relays.items()):
      relay.wait(max(0.1, end - time.monotonic()))
      t = self.get(tid)
      if t is not None and t.state in M.ACTIVE:
        M.record_run(t, "paused", "slurp ended")
        t.state, t.message = "paused", "paused (slurp ended)"
    self.relays.clear()
    for tid, proc in list(self.rclones.items()): # (rclone on this machine: paused; what it copied stays, a half file starts over)
      self.stopping.add(tid)
      proc.terminate()
      try:
        proc.wait(5)
      except subprocess.TimeoutExpired:
        proc.kill()
      t = self.get(tid)
      if t is not None and t.state in M.ACTIVE:
        M.record_run(t, "paused", "slurp ended")
        t.state, t.message = "paused", "paused (slurp ended)"
    self.rclones.clear()
    self.store.save()

  # ---- Copy as a command
  def command_text(self, t):
    """The command of a run, to put into scrontab or cron by hand (in a worker: it asks ssh -G for a direct route).
    Patterns are left for the shell to expand; secrets would be placeholders, never in clear."""
    import shlex
    if t.route == "globus":
      return self.globus_command(t)
    if t.route in ("rclone-here", "rclone-cluster"):
      return self.rclone_command(t)
    src, dst = self.ends(t)
    def arg(p):
      if R.has_braces(p): # (bash expands them, as slurp does)
        return p.replace(" ", "\\ ")
      if R.is_pattern(p):
        folder, name = p.rsplit("/", 1) if "/" in p else ("", p)
        return (shlex.quote(folder) + "/" if folder else "") + name.replace(" ", "\\ ")
      return shlex.quote(p)
    opts = [o for o in R.options(t.options, (3, 2, 0)) if not o.startswith(("--info", "--outbuf"))] + ["--info=progress2"]
    paths = " ".join(arg(p) for p in t.source.get("paths", []))
    dest = shlex.quote(t.dest.get("path", "").rstrip("/") + "/")
    head = [f"# slurp transfer {t.name!r}: {M.ROUTES.get(t.route, t.route)}", "# (as slurp runs it; it copies only what is missing or changed, and deletes nothing)"]
    def ssh_of(cluster):
      target = P.target_of(cluster) or {}
      if target.get("error") or not target.get("host"):
        return None, f"# ({cluster.name if cluster else '?'}: {target.get('error') or 'cannot be reached from a cluster'})"
      return target, ""
    if t.route in ("same-fs", "local"):
      body = [f"# on {t.source_name}:", f"rsync {shlex.join(opts)} -- {paths} {dest}"]
    elif t.route in ("direct-push", "direct-pull"):
      push = t.route == "direct-push"
      if M.login_of(t) in ("key", "you"): # (slurp's during its own runs: not for a command run by cron)
        head.append(f"# (slurp's runs log in {M.LOGINS[M.login_of(t)].split(' (')[0]}; this command needs a login that works by itself)")
      target, why = ssh_of(dst if push else src)
      if target is None:
        body = [why]
      else:
        rsh = shlex.join(["ssh", "-o", "BatchMode=yes", *(["-p", str(target["port"])] if str(target.get("port", "22")) != "22" else []),
                          *(["-l", target["user"]] if target.get("user") else []), *(["-J", target["jump"]] if target.get("jump") else [])])
        host = target["host"]
        if push:
          body = [f"# on {t.source_name} (it logs in to {t.dest_name} by itself):",
                  f"rsync {shlex.join(opts)} --rsh={shlex.quote(rsh)} -- {paths} {host}:{dest}"]
        else:
          remote = " ".join(f"{host}:{arg(p)}" for p in t.source.get("paths", []))
          body = [f"# on {t.dest_name} (it logs in to {t.source_name} by itself):",
                  f"rsync {shlex.join(opts)} --rsh={shlex.quote(rsh)} -- {remote} {dest}"]
    else: # (the relay)
      local_src, local_dst = src is not None and not src.destination, dst is not None and not dst.destination
      if local_src or local_dst:
        other = dst if local_src else src
        target, why = ssh_of(other)
        if target is None:
          body = [why]
        else:
          rsh = shlex.join(["ssh", *(["-p", str(target["port"])] if str(target.get("port", "22")) != "22" else []),
                            *(["-l", target["user"]] if target.get("user") else []), *(["-J", target["jump"]] if target.get("jump") else [])])
          host = target["host"]
          if local_src:
            body = ["# on the machine slurp runs on:", f"rsync {shlex.join(opts)} --rsh={shlex.quote(rsh)} -- {paths} {host}:{dest}"]
          else:
            remote = " ".join(f"{host}:{arg(p)}" for p in t.source.get("paths", []))
            body = ["# on the machine slurp runs on:", f"rsync {shlex.join(opts)} --rsh={shlex.quote(rsh)} -- {remote} {dest}"]
      else:
        target, why = ssh_of(dst)
        body = ["# The relay passes the data through slurp: as a command it is no single line.",
                f"# The nearest: on {t.source_name}, if it can log in to {t.dest_name} by itself (a direct route):"]
        body += [why] if target is None else [f"rsync {shlex.join(opts)} -- {paths} {target['host']}:{dest}"]
    if t.runs_on == "job" and t.route != "relay" and body and not body[-1].startswith("#"):
      o = t.options
      sbatch = ["sbatch", f"--job-name=slurp-xfer-{t.id}", f"--time={o.get('time') or '24:00:00'}", "--ntasks=1",
                *([f"--partition={o['partition']}"] if o.get("partition") else []), *([f"--account={o['account']}"] if o.get("account") else [])]
      body = [body[0].replace("# on ", "# a transfer job on "), f"{shlex.join(sbatch)} --wrap={shlex.quote(body[-1])}"]
    return "\n".join(head + body) + "\n"

  def rclone_command(self, t):
    """The rclone commands of a run, the keys as placeholders ($AWS_…: export them first)"""
    import shlex
    def keys(ref):
      d = self.endpoint_store.get(E.ref_id(ref))
      return RC.placeholders(d) if d is not None else {}
    lines = [f"# slurp transfer {t.name!r}: {M.ROUTES.get(t.route, t.route)} (rclone copy: it copies only what is missing "
             "or changed, and deletes nothing)", "# the secrets: export them first (" + ", ".join(
               sorted({v.lstrip("$") for ref in (t.source, t.dest) for v in keys(ref).values()})) + ")"]
    if t.route == "rclone-cluster":
      lines.append(f"# on {M.tab_name((self.tab_end(t).get('tab') or {}))}:")
    for argv, env in self.rclone_steps(t, keys=keys):
      for k, v in env.items():
        lines.append(f"export {k}={v if v.startswith('$') else shlex.quote(v)}".replace("'$", "$").replace("$'", "$"))
      argv = [a for a in argv if a not in ("--use-json-log",)]
      lines.append(shlex.join(["rclone", "--config", "", *argv]))
    return "\n".join(dict.fromkeys(lines)) + "\n"

  def globus_command(self, t):
    """The Globus CLI command of a run (globus transfer --batch: each item; a folder with --recursive)"""
    import shlex
    try:
      src_cid, paths, dst_cid, dest = self.globus_ends(t)
    except G.GlobusError as e:
      return f"# slurp transfer {t.name!r}: {e.words}\n"
    found = t.plan.get("globus_items") or [[p, dest.rstrip("/") + "/" + p.rstrip("/").rsplit("/", 1)[-1], None] for p in paths]
    lines = [f"# slurp transfer {t.name!r}: a Globus transfer (the Globus CLI: pip install globus-cli; globus login first)",
             "# (as slurp submits it; it copies only what is missing or changed, and deletes nothing)",
             f"globus transfer --sync-level {'checksum' if t.options.get('checksum') else 'mtime'}"
             + ("" if t.options.get("no_verify") else " --verify-checksum") + " --preserve-timestamp"
             + f" --label {shlex.quote(('slurp ' + t.name)[:120])} --batch - {src_cid} {dst_cid} <<'EOF'"]
    if any(r is None for _, _, r in found):
      lines.insert(2, "# (Check again in slurp to know which sources are folders: a folder needs --recursive before it)")
    for src, dst, recursive in found:
      lines.append(("--recursive " if recursive else "") + f"{shlex.quote(src)} {shlex.quote(dst)}")
    lines.append("EOF")
    return "\n".join(lines) + "\n"

  # ---- for the overview and the footer
  def active(self):
    return [t for t in self.transfers if t.state in ("running", "starting", "queued", "pausing", "waiting")]

  def summary_for(self, cluster):
    """A line for the overview of a tab: the transfers from or to it that run or wait"""
    mine = [t for t in self.transfers if cluster in self.ends(t) and t.state in ("running", "queued", "waiting", "starting")]
    if not mine:
      return ""
    parts = []
    for t in mine[:3]:
      src, dst = self.ends(t)
      other = f"to {t.dest_name}" if src is cluster else f"from {t.source_name}"
      if t.state == "running":
        p = t.progress
        extra = f" ({p['percent']:.0f} %" + (f", {P.duration(p['eta'])} left" if p.get("eta") else "") + ")" if p.get("percent") is not None else ""
        parts.append(f"{t.name}: running {other}{extra}")
      else:
        parts.append(f"{t.name}: {M.STATES.get(t.state, t.state)} {other}")
    more = f" and {len(mine) - 3} more" if len(mine) > 3 else ""
    return "Transfers: " + "; ".join(parts) + more

  def footer(self):
    running = [t for t in self.transfers if t.state in ("running", "starting", "pausing")]
    if not running and not any(t.state in ("queued", "waiting") for t in self.transfers):
      return ""
    rate = sum(t.progress.get("rate") or 0 for t in running)
    pcts = [t.progress.get("percent") for t in running if t.progress.get("percent") is not None]
    text = f"⇅ {len(running)}" if running else "⇅ waiting"
    if len(running) == 1 and pcts:
      text += f" · {pcts[0]:.0f} %"
    if rate:
      text += f" · {P.human(rate)}/s"
    return text

def average_rate(history, seconds=30):
  """Bytes per second over the last seconds of the history ([[time, bytes]])"""
  if len(history) < 2:
    return 0.0
  end_t, end_b = history[-1]
  start = next(((tt, b) for tt, b in history if end_t - tt <= seconds), history[0])
  span = end_t - start[0]
  return (end_b - start[1]) / span if span > 0 else 0.0

def site_of(cluster):
  from ..sites import site_pack
  return site_pack(cluster.name, cluster.destination or "") if cluster is not None else {}

def _copy(plan):
  import copy
  return copy.deepcopy(plan)
