"""The app's side of the web UI, for the transfers (the Transfers tab, its list, a transfer, its runs and its login):
what the pages read, and the commands of WebCore (ui/webui.py), each an async method that runs its work on Textual's
loop through self.call(...) where it changes the app's shared state.

What the pages read is ONE snapshot (transfers()): plain data and copies, built on Textual's loop (transfers_update:
each second while the web UI runs, and when the manager says something changed) and replaced as a whole, never changed
after: a page keeps and reads it on NiceGUI's loop. The transfers themselves are changed in place by the manager, on
Textual's loop and in its threads, and their endpoints' states ask the keyring: no page reads them.

  {"wanted": transfers or defined endpoints exist, "label": the tab's label (transferlist.tab_label: parts),
   "footer": the manager's (⇅ 2 · 45 % · 1.2 MB/s), "order": the ids as they were made, "reloaded": when all were last
   reloaded (epoch; 0: not in this session), "in_tui": the terminal shows its Transfers tab (a new browser starts there),
   "transfers": {id: {"t": a copy of the Transfer (to read only: the runs of its history are the transfer's own entries,
       which never change once recorded), "ends": (source, destination): transferview.end_data
       with "uid" (its tab's; None: no tab of this session), or None (its tab is not open, or the end is no tab),
     "client": {"name", "uid"} of the tab whose cluster runs the mover (None: not open, or none),
     "checking", "verifying": a check, a Verify under way (any view's), "reloaded": when it was last reloaded,
     "details": None, or for a transfer some page shows (transfers_shown):
       {"endpoints": (source, destination) as endpoint_data, "not_ready": the names of the ends that are not connected
        (None: a closed tab), "secrets_agreed", "route_passed", "login": your login of a direct route: ((open, login
        node) or (None, why), when asked: time.monotonic()) or None (not asked yet, or no such route),
        "globus_logged_in" (a Globus transfer; else None), "site": the site pack of the client's cluster}}},
   "endpoints": None, or while a page shows the endpoints or a wizard (transfers_shown(endpoints=True)): the endpoints
     (this machine, the tabs, the defined ones) as endpoint_data with "users" (the names of the transfers that use it),
     "tested": (when, seconds) of its last test or None, "events": its tests' course [(time, text, state)],
   "kinds": None, or with the endpoints: {kind: "" (it can be made here) or why not}}

endpoint_data: {"id", "name", "kind", "where", "state", "words", "connected", "is_tab", "uid" (its tab's, or None),
"definition": None or {"id", "name", "kind", "settings", "secrets": {name: is it in the keyring}, "created"} (never a
secret's value; a password written into a URL of its address, its settings or its tests' words is masked:
https://me:***@host), "link": a tab's Globus collection ({…} or None)}. An endpoint "needs you" by the web's rule: its tab's
login printed something and takes more than a moment (the tab row's may_need_user), not by the terminal's own pane.

The pages hear of a new snapshot by the topic "transfers" (web/hub.py): the ids of the transfers that changed ([]:
only the tab's label or footer), or None: the list itself, the endpoints. What a transfer says that nobody caused goes
to every browser by the topic "transfer-notice" (ui/transfers_tab.py: init_transfers).

The commands take a transfer's id (never an object a page kept: it may be gone by then), or for the wizard's check,
its probes and its login a draft (a Transfer of the page's own, not in the store): a draft is checked first
(transferwizard.validate: refused with why) and copied (the manager's threads read the copy; the page goes on changing
its own). What a command says goes to the
browser that clicked: tell(message, severity, title, seconds), called on Textual's loop (web/cancel.py: on_page(client,
notify)), not to the terminal."""

import asyncio
import concurrent.futures
import copy
import logging
import threading
import time

from .. import endpointview as EV, transferlist as TL, transferview as TV, transferwizard as TW
from ..transfer import endpoints as E, model as M

log = logging.getLogger("slurp")

LOGIN_ASKED_EVERY = 20 # seconds between looks at your login of a shown transfer (as the terminal's view)


empty = TL.no_snapshot # (the snapshot before the first one is built: the web UI just started)

def fingerprint(t):
  """What shows cheaply that a transfer changed (also where the manager does not say so: a line of its log)"""
  p = t.progress
  return (t.name, t.state, t.message, len(t.log), tuple(t.log[-1]) if t.log else None, len(t.runs), p.get("bytes"),
          p.get("percent"), p.get("updated"), p.get("phase"), len(t.errors or ()), bool(t.run), t.pending is None)

def what_changed(old, new):
  """Between two snapshots -> None (the list itself, the endpoints: every view looks again), the ids of the transfers
  that changed ([]: only the tab's label or the footer), False: nothing"""
  if any(old[key] != new[key] for key in ("order", "wanted", "reloaded", "endpoints", "kinds")):
    return None
  ids = [tid for tid in new["order"] if new["transfers"][tid] != old["transfers"].get(tid)]
  return ids if ids or old["label"] != new["label"] or old["footer"] != new["footer"] else False


def for_browsers(t):
  """A copy of a transfer as it goes to the browsers: what it says (its message, its log, the errors of single files,
  why its check failed) without the password of a URL an engine may have named (endpointview.without_password)"""
  t.message, t.log, t.errors = EV.without_password(t.message), EV.public(t.log), EV.public(t.errors)
  if isinstance(t.plan.get("error"), str):
    t.plan["error"] = EV.without_password(t.plan["error"])
  return t


class ForBrowsers:
  """The app, as the endpoints' states ask it (endpoints.resolve, listing: clusters, login_visible), for the browsers:
  a tab "needs you" by the web's rule (its row's may_need_user: its login printed something and takes more than a
  moment), not while the terminal's own pane shows the login"""
  def __init__(self, core):
    self.core = core

  @property
  def clusters(self):
    return self.core.app.clusters

  def login_visible(self, cluster):
    login = next((row.get("login") for row in self.core.rows if row["id"] == cluster.uid), None)
    return bool(login and login.get("may_need_user"))


class TransferCommands:
  """(a part of WebCore: self.app, self.call, self.rows are WebCore's; its state: WebCore.__init__)"""

  # ---- what the pages read
  def transfers(self):
    """(any loop) The last snapshot (the module's docstring): to read only"""
    return self.transfer_data

  def transfers_changed(self, t=None):
    """(the manager's listener, on Textual's loop; from elsewhere the snapshot is still built there) A transfer changed (None: something else): the snapshot is built
    again once for all that changed in this turn of the loop. While the web UI does not run only which ones changed
    is kept (no snapshot is built): when it runs again, they are copied anew"""
    try:
      self.transfer_dirty.add(t.id if t is not None else None)
      if not self.app.webui.running:
        return
      if self.transfer_flush:
        return
      self.transfer_flush = True
      try:
        here = asyncio.get_running_loop()
      except RuntimeError:
        here = None
      loop = getattr(self, "loop", None) or here # (Textual's: the snapshot is built there, wherever this was called)
      if loop is None: # (no loop at all: at once)
        self.flush_transfers()
      elif loop is here:
        loop.call_soon(self.flush_transfers)
      else:
        try:
          loop.call_soon_threadsafe(self.flush_transfers)
        except RuntimeError: # (Textual's loop ended)
          self.transfer_flush = False
    except Exception: # (the manager only logs a listener's error at debug: the browsers would just stop following)
      log.exception("the web UI: a change of the transfers")

  def flush_transfers(self):
    self.transfer_flush = False
    self.transfers_update()

  def transfers_update(self, pages=None):
    """(on Textual's loop: each second while the web UI runs, and when something changed) The snapshot again,
    published when it differs. pages: the ids of the pages open now (None: not known): what a page that went without
    saying so showed is no longer shown"""
    try:
      if pages is not None:
        for viewer in [v for v in self.transfer_viewers if v[0] not in pages]:
          self.show_for(viewer, (), False)
        self.count_shown() # (a page may be away now, or back)
      new = self.transfers_snapshot()
      old, self.transfer_data = self.transfer_data, new
      ids = what_changed(old, new)
      if ids is not False:
        self.app.webui.publish(None, "transfers", ids)
    except Exception:
      log.exception("the web UI: the transfers' snapshot")

  def transfers_snapshot(self):
    """(on Textual's loop) The snapshot as it is now: a transfer is copied only when it changed"""
    m = self.app.transfers
    dirty, self.transfer_dirty = self.transfer_dirty, set()
    viewers = list(self.transfer_viewers.values())
    shown = {tid for tids, _ in viewers for tid in tids}
    looked_at = {tid for tids in self.transfer_counted.values() for tid in tids}
    for_web = ForBrowsers(self)
    entries, copies = {}, {}
    for t in list(m.transfers):
      mark = fingerprint(t)
      kept = self.transfer_copies.get(t.id)
      if kept is None or kept[0] != mark or t.id in dirty:
        # (copy.deepcopy: Transfer.from_json would pause a run that is under way. The runs of its history are not
        # copied: a run never changes once it is recorded (model.record_run), the copy's list holds the same entries)
        kept = (mark, for_browsers(copy.deepcopy(t, {id(run): run for run in t.runs})))
      copies[t.id] = kept
      src, dst = m.ends(t)
      client = m.client_cluster(t)
      entries[t.id] = {"t": kept[1], "ends": (self.end_of(src), self.end_of(dst)),
                       "client": {"name": client.name, "uid": self.uid_of(client)} if client is not None else None,
                       "checking": t.id in m.checking, "verifying": t.id in m.verifying, "reloaded": m.last_reload(t.id),
                       "details": self.details_of(t, for_web, t.id in looked_at) if t.id in shown else None}
    self.transfer_copies = copies
    endpoints = kinds = None
    if any(wanted for _, wanted in viewers):
      endpoints, kinds = self.endpoint_rows(for_web), dict(self.endpoint_kinds())
    return {"wanted": TL.tab_wanted(m.transfers, m.endpoint_store.defs), "label": TL.tab_label(m.transfers),
            "footer": m.footer(), "order": tuple(entries), "reloaded": m.last_reload(),
            "in_tui": bool(self.app.in_transfers), "transfers": entries, "endpoints": endpoints, "kinds": kinds}

  def uid_of(self, cluster):
    """The id of a tab of this session (None: no tab: this machine's stand-in while no local tab is open)"""
    return cluster.uid if any(c is cluster for c in self.app.clusters) else None

  def end_of(self, cluster):
    data = TV.end_data(cluster)
    return None if data is None else {**data, "uid": self.uid_of(cluster)}

  def endpoint_data(self, e):
    """An endpoint of the moment as plain data (never a secret's value: also not a password written into a URL,
    https://me:secret@host, of its address, its settings or what a test said: endpointview.without_password)"""
    m = self.app.transfers
    d = e.definition
    return {"id": e.id, "name": e.name, "kind": e.kind, "where": EV.without_password(e.where), "state": e.state,
            "words": EV.without_password(e.words),
            "connected": e.connected, "is_tab": e.is_tab, "uid": self.uid_of(e.cluster) if e.cluster is not None else None,
            "definition": None if d is None else {"id": d.id, "name": d.name, "kind": d.kind, "settings": EV.public(d.settings),
                                                   "secrets": dict(E.secrets_there(d)), "created": d.created},
            "link": copy.deepcopy(m.endpoint_store.links.get(e.id)) if e.is_tab else None}

  def details_of(self, t, for_web, looked_at):
    """(on Textual's loop) What a view of a transfer needs besides the transfer: its endpoints as they are now, what
    Run now waits for, your login. As the terminal's view each second: an endpoint its run needs that was not tested
    in this session is tested once, your login is looked at every 20 s; not while all pages that show it are away (not
    looked_at): then they are as last asked"""
    from ..transfer import globus as G
    from ..transfer.manager import site_of
    m = self.app.transfers
    ends = [E.resolve(for_web, m.endpoint_store, ref, m.endpoint_status) for ref in (t.source, t.dest)]
    logged_in = G.logged_in() if t.route == "globus" else None
    for e in ends:
      if looked_at and not e.connected and (t.route in ("rclone-here", "rclone-cluster") and e.kind in E.RCLONE_KINDS
                                            or t.route == "globus" and e.kind == "globus" and logged_in):
        m.ensure_tested(e)
    login = None
    if TL.needs_login(t):
      login = m.logins.get(t.id)
      if looked_at and (login is None or time.monotonic() - login[1] > LOGIN_ASKED_EVERY) and t.id not in self.transfer_asking:
        self.transfer_asking.add(t.id)
        def asked(_state, tid=t.id):
          self.transfer_asking.discard(tid)
          self.transfers_changed(m.get(tid))
        m.login_state(t, asked)
    return {"endpoints": tuple(self.endpoint_data(e) for e in ends),
            "not_ready": tuple(c.name if c is not None else None for c in m.not_ready(t)),
            "secrets_agreed": m.secrets_agreed(t), "route_passed": m.route_passed(t), "login": login,
            "globus_logged_in": logged_in, "site": site_of(m.client_cluster(t))}

  def endpoint_rows(self, for_web):
    """(on Textual's loop) The endpoints, for the Endpoints subtab and the wizard"""
    m = self.app.transfers
    users = {}
    for t in m.transfers:
      for eid in dict.fromkeys((E.ref_id(t.source), E.ref_id(t.dest))):
        users.setdefault(eid, []).append(t.name)
    return tuple({**self.endpoint_data(e), "users": tuple(users.get(e.id, ())), "tested": m.endpoint_tested.get(e.id),
                  "events": tuple((when, EV.without_password(text), state) for when, text, state in m.endpoint_events.get(e.id, ()))}
                 for e in E.listing(for_web, m.endpoint_store, m.endpoint_status))

  def endpoint_kinds(self):
    """{kind: "" or why it cannot be made here}: asks the keyring and looks for rclone: kept until slurp writes to the
    keyring or a Reload"""
    from ..transfer import secrets as S
    return S.kept(self.transfer_kept, "kinds", self.app.endpoint_kinds)

  # ---- which transfers the pages show
  async def transfers_shown(self, viewer, tids=(), endpoints=False):
    """A view of a page says what it shows now: these transfers in full (their details in the snapshot, their runs on
    the clusters looked at more often: counted into manager.shown), endpoints: the endpoints (the Endpoints subtab, a
    wizard: the keyring is read again when a view begins to show them). viewer: (the page's client id, a name of the
    view): what it said before is replaced; nothing: it shows none any more (its subtab closed, its page gone). -> the
    snapshot with it"""
    def show():
      self.show_for(viewer, tuple(tids), bool(endpoints))
      self.transfers_update()
      return self.transfer_data
    return await self.call(show)

  async def transfers_keyring_again(self):
    """What was read from the keyring is read again (secrets.forget), as when the terminal's wizard or an endpoint's
    window opens: for a page that shows the endpoints already (one that begins to show them: transfers_shown does it)
    -> the snapshot after. The endpoints' commands that connect or test one forget by themselves, first, as the
    terminal's connect_endpoint and test_endpoint (ui/webcore_endpoints.py)"""
    def again():
      from ..transfer import secrets as S
      S.forget()
      self.transfers_update()
      return self.transfer_data
    return await self.call(again)

  def show_for(self, viewer, tids, endpoints):
    _, had = self.transfer_viewers.pop(viewer, ((), False))
    if endpoints and not had: # (its Endpoints subtab shown, a wizard opened: what the keyring has is read again, as
      from ..transfer import secrets as S # when the terminal's wizard or an endpoint's window opens)
      S.forget()
    if tids or endpoints:
      self.transfer_viewers[viewer] = (tids, endpoints)
    self.count_shown()

  def count_shown(self):
    """What the pages show, into the manager's count of it: not what one shows that is away, until it is back"""
    shown, before = self.app.transfers.shown, self.transfer_counted
    now = self.transfer_counted = {v: tids for v, (tids, _) in self.transfer_viewers.items() if v[0] not in self.pages_away}
    for viewer, tids in now.items():
      if before.get(viewer) != tids:
        for tid in tids:
          if tid not in shown and tid in self.app.transfers.followed:
            self.app.transfers.followed[tid] = 0 # (nobody showed it: what is known of its run may be 15 s old)
          shown.add(tid)
    for viewer, tids in before.items():
      if now.get(viewer) != tids:
        for tid in tids:
          shown.discard(tid)

  def transfers_unshown(self):
    """(on Textual's loop) The web UI does not run (any more): no page shows anything. What its pages showed is no
    longer shown: their transfers' runs are looked at as those nobody shows (the manager's shown, counted), whether
    or not each page could still say that it went"""
    for viewer in list(self.transfer_viewers):
      self.show_for(viewer, (), False)

  # ---- a page's draft (the wizard's: a Transfer that is not in the store)
  @staticmethod
  def draft_of(draft):
    """(any loop) A page's draft as the app takes it: checked (transferwizard.validate: its route and where it runs
    are slurp's, its job's partition, account and time limit single words, no control characters) and copied (the
    manager's threads read the copy; the page goes on changing its own) -> (the copy, "") or (None, why not)"""
    why = TW.validate(draft)
    return (None, why) if why else (copy.deepcopy(draft), "")

  def taken(self, t):
    """A command's transfer as the app takes it: an id as it is, a draft checked and copied -> (it, "") or (None, why)"""
    return self.draft_of(t) if isinstance(t, M.Transfer) else (t, "")

  # ---- commands on a transfer (its id: gone meanwhile, nothing happens)
  def find_transfer(self, t):
    """(on Textual's loop) The transfer of an id (None: gone), or the draft (the app's copy of it: taken)"""
    return t if isinstance(t, M.Transfer) else self.app.transfers.get(t)

  def on_transfer(self, tid, fn, *args):
    t = self.app.transfers.get(tid)
    return fn(t, *args) if t is not None else None

  async def act(self, tid, fn):
    """fn(the transfer) on Textual's loop -> (whether it is there, fn's result)"""
    def run():
      t = self.app.transfers.get(tid)
      return (False, None) if t is None else (True, fn(t))
    return await self.call(run)

  async def transfer_run(self, tid, tell):
    """Run now: a route that did not pass its last check is checked first; why it does not run is told (later, after
    the check). Your login of a direct route first is the page's (transfer_login_state, the login terminal)
    -> False: it is gone"""
    return (await self.act(tid, lambda t: self.app.transfers.run_now(t, tell=tell)))[0]

  async def transfer_pause(self, tid, tell):
    """Pause (the question of a transfer job is the page's: transferlist.pause_question); a pause that does not work
    is told (later). -> False: it is gone"""
    return (await self.act(tid, lambda t: self.app.transfers.pause(t, tell=tell)))[0]

  async def transfer_resume(self, tid, tell=None):
    """Continue (a paused one); why it does not (a Verify of it goes on) is told. -> False: it is gone"""
    return (await self.act(tid, lambda t: self.app.transfers.resume(t, tell=tell)))[0]

  async def transfer_recheck(self, tid, tell):
    """Check again -> whether the check started (not: one goes on, a run, a tab not connected: told)"""
    return bool((await self.act(tid, lambda t: self.app.transfers.recheck(t, tell=tell)))[1])

  async def transfer_verify(self, tid, tell):
    """Verify (rclone check): its result is told (titled "<name>: Verify") -> whether it started"""
    return bool((await self.act(tid, lambda t: self.app.transfers.verify_now(t, tell=tell)))[1])

  async def transfer_command(self, tid):
    """Copy as a command: the command of a run as text -> (the text, "") or (None, why: as the terminal says it).
    Asked in a thread (it asks ssh for the settings of the tabs). A password written into an endpoint's URL
    (https://me:secret@host: made in the terminal) is masked: a stored secret never goes to a browser (the terminal's
    own Copy has it as it is stored)"""
    t = await self.call(self.app.transfers.get, tid)
    if t is None:
      return None, "this transfer was deleted"
    try:
      return EV.without_password(await asyncio.to_thread(self.app.transfers.command_text, t)), ""
    except Exception as e:
      return None, EV.without_password(f"the command of the transfer failed: {e}")

  async def transfer_save(self, new, tid=None, tell=None):
    """The wizard's Add (tid None) or Save of the transfer tid: new's settings (a draft of the page's: checked and
    copied, the page keeps its own) into the store. Add of a draft added before (its id is stored): that one, nothing
    changes. Save looks again: a transfer that runs or is being checked by now is not changed, one deleted meanwhile
    is not put back -> (its id, "") or (None, why): also told, if tell is given (titled with its name). The terminal's
    view does not move: the browser opens its own subtab"""
    draft, why = self.draft_of(new)
    def save():
      t, why = self.app.transfers.save_transfer(draft, tid)
      if t is None and tell is not None:
        tell(why, "warning", draft.name, 10)
      return (t.id if t is not None else None), why
    if draft is None:
      if tell is not None:
        tell(why, "warning", "Transfers", 10)
      return None, why
    return await self.call(save)

  async def transfer_delete(self, tid, tell):
    """Delete (its question is the page's: transferlist.delete_question): out of the store, and the terminal's own
    part (its subtab of it closed, its Transfers tab left with the last one) -> True: it is gone (also: was gone
    before); False: not now (it runs: told why)"""
    def delete():
      m = self.app.transfers
      t = m.get(tid)
      if t is None:
        return True
      why = m.delete_transfer(tid)
      if why:
        tell(why, "warning", t.name, None)
        return False
      self.app.transfer_deleted(t)
      return True
    return await self.call(delete)

  async def transfers_reload(self, tids=None):
    """Reload: ask again now: the runs on the clusters and at Globus of these transfers (None: all), their endpoints"""
    def reload():
      m = self.app.transfers
      m.reload(None if tids is None else [t for t in map(m.get, tids) if t is not None])
    await self.call(reload)

  async def transfers_refresh_due(self, tids=None):
    """A view's automatic reload is due: only those not reloaded within refresh_seconds by any view (the terminal's
    Reload too): several views do not each test every endpoint again -> whether any was reloaded"""
    from .. import joblist
    return await self.call(lambda: self.app.transfers.reload_due(joblist.refresh_seconds(), tids))

  async def transfer_open_tab(self, tid, side, by=""):
    """Open its tab: the tab of an end ("src", "dst") that was closed is opened again as the transfer kept it, and
    logs in (its login shows in a browser once it waits for input, or in the browser that shows its tab and clicks
    Connect). The terminal keeps showing what it shows. -> the tab's id (open already: that one's); None: the
    transfer is gone, or the end is no tab"""
    def open_tab(t):
      ref = t.source if side == "src" else t.dest
      eid = E.ref_id(ref)
      if not eid.startswith("tab:"):
        return None
      tab = ref.get("tab") or {"destination": eid[4:]}
      cluster = M.find_tab(self.app.clusters, tab)
      if cluster is None:
        before = {"pre_login": tab.get("pre_login", ""), "pre_login_fallback": tab.get("pre_login_fallback", False)}
        cluster = self.app.add_cluster({"ssh": tab["ssh"], **before} if tab.get("ssh") else
                                       {"destination": tab.get("destination") or "", **before}, activate=False, by=by)
        if cluster is None:
          return None
        self.app.connect_from_view(cluster)
        self.update() # (the pages hear of the tab at once)
        self.app.webui.publish(None, "tabs", self.tabs())
        self.transfers_changed(t)
      return cluster.uid
    return await self.call(self.on_transfer, tid, open_tab)

  # ---- the wizard's check and probes of a draft (the manager's; report and done are called on Textual's loop: the
  # page passes on_page(client, …)). A draft that is not taken (draft_of): done is called at once, with why
  async def transfer_check(self, draft, report, done):
    """The check of a draft: report(plan) as it goes, done(plan) at its end (plans: copies) -> its stop event (set
    it when the wizard closes or its inputs change). A draft that is not taken: done({"done": True, "error": why,
    "steps": {}, "routes": {}}), as a check that failed"""
    draft, why = self.draft_of(draft)
    if draft is None:
      done({"done": True, "error": why, "steps": {}, "routes": {}})
      return threading.Event()
    return await self.call(self.app.transfers.check, draft, report, done)

  async def transfer_test_job(self, draft, route, done):
    """sbatch --test-only of the draft's job (its options: the partition, the time limit, the account), as the route
    would submit it: done((ok, words)); a draft or a route that is not taken: done((False, why))"""
    draft, why = self.draft_of(draft)
    why = why or TW.validate_route(route)
    if why:
      done((False, why))
      return
    await self.call(self.app.transfers.test_job, draft, route, done)

  async def transfer_probe_node(self, draft, route, partition, account, done):
    """The node check of a transfer job (the login of a direct route from a node of the partition):
    done((True, False or None: no node within a while, words)); what is not taken: done((False, why))"""
    draft, why = self.draft_of(draft)
    why = why or TW.validate_route(route) or TW.place_refusal(partition, account)
    if why:
      done((False, why))
      return
    await self.call(self.app.transfers.probe_node, draft, route, partition, account, done)

  async def transfer_probe_rclone_node(self, draft, partition, account, done):
    """Is rclone on a node of the partition (a transfer job of rclone on the cluster): done((True, False or None,
    words)), as transfer_probe_node. The app's copy of the draft is one of that route, whatever the page's says"""
    draft, why = self.draft_of(draft)
    why = why or TW.place_refusal(partition, account)
    if why:
      done((False, why))
      return
    draft.route = "rclone-cluster"
    await self.call(self.app.transfers.probe_rclone_node, draft, partition, account, done)

  # ---- your login of a direct route (a transfer's id, or the wizard's draft)
  async def transfer_login_state(self, t):
    """Is your login open? -> (True, the login node), (False, ""), (None, why it is not known)"""
    t, why = self.taken(t)
    if t is None:
      return None, why
    def ask():
      found = self.find_transfer(t)
      if found is None:
        return None
      answer = concurrent.futures.Future()
      self.app.transfers.login_state(found, answer.set_result)
      return answer
    answer = await self.call(ask)
    return (None, "this transfer was deleted") if answer is None else await asyncio.wrap_future(answer)

  async def transfer_login_parts(self, t):
    """What the login terminal runs, asked in a thread (a command on the cluster) -> {"uid": the tab whose cluster
    runs rsync (the terminal is on it, with its connection), "cluster": its name, "command": the argv to run there,
    "other": the name of the cluster it logs in to}, or {"error": why not, "severity"} (the terminal's texts; the tab
    of the cluster that runs rsync not connected: "connect X first", said before anything is asked of it)"""
    t, why = self.taken(t)
    if t is None:
      return {"error": why, "severity": "warning"}
    def first():
      found = self.find_transfer(t)
      if found is None:
        return None, {"error": "this transfer was deleted", "severity": "warning"}
      # (before anything is asked of the cluster: a command on a tab that is not ready waits while it connects)
      cluster = self.app.transfers.client_cluster(found)
      if cluster is not None and cluster.destination and (cluster.connection is None or not cluster.connection.ready):
        return None, {"error": f"connect {cluster.name} first", "severity": "warning"}
      return found, None
    found, refused = await self.call(first)
    if found is None:
      return refused
    def parts():
      try:
        cluster, script, args = self.app.transfers.login_parts(found)
      except Exception as e:
        return {"error": f"cannot log in: {e}", "severity": "error"}
      if cluster.destination and (cluster.connection is None or not cluster.connection.ready):
        return {"error": f"connect {cluster.name} first", "severity": "warning"}
      return {"uid": cluster.uid, "cluster": cluster.name, "command": ["sh", "-c", script, "sh", *args],
              "other": found.dest_name if found.route == "direct-push" else found.source_name}
    return await asyncio.to_thread(parts)

  async def transfer_login_done(self, t, ok):
    """The login terminal closed: your login is looked at anew; ok (it logged in), a stored transfer: in its log (a
    draft has none)"""
    t, why = self.taken(t)
    def done():
      m = self.app.transfers
      found = self.find_transfer(t) if t is not None else None
      if found is None:
        return
      m.logins.pop(found.id, None)
      if ok and m.get(found.id) is found:
        client = m.client_cluster(found)
        other = found.dest_name if found.route == "direct-push" else found.source_name
        found.event(f"your login to {other} opened on {client.name if client is not None else '?'}")
        self.transfers_changed(found)
    await self.call(done)

  async def transfer_logout(self, tid):
    """Disconnect: your login closed -> once it is (False: the transfer is gone)"""
    def close(t):
      answer = concurrent.futures.Future()
      def closed():
        self.transfers_changed(t)
        answer.set_result(True)
      self.app.transfers.close_login(t, closed)
      return answer
    answer = await self.call(self.on_transfer, tid, close)
    return False if answer is None else await asyncio.wrap_future(answer)
