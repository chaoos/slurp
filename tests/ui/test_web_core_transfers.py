"""The app's side of the transfers in a browser (ui/webcore_transfers.py): what the pages read is one snapshot of copies
(a transfer changed in place by the manager does not change it), in depths (a transfer's details only while a page
shows it, the endpoints only while one shows them); the manager's changes are published as the topic "transfers", once
per turn; what a browser's command says goes to that browser, not to the terminal; what a transfer says that nobody
caused goes to every browser (the topic "transfer-notice"); Delete from a browser closes the terminal's subtab of it;
Open its tab adds the tab without moving the terminal; the views' automatic reloads are shared"""
import asyncio
import types

from slurp.transfer import model as M
from slurp.ui.app import Slurp


def make(app, name, dest=None):
  ref = M.tab_ref(app.clusters[0])
  t = M.Transfer(M.new_id(), name, {"endpoint": "local", "tab": ref, "paths": ["/x"]}, dest or {"endpoint": "local", "tab": ref, "path": "/y"})
  app.transfers.add(t)
  return t


def web_runs(app, pages=("p1",)):
  """The web UI as running, without NiceGUI: what the app publishes is recorded -> (its core, what was pushed, its server)"""
  pushed = []
  server = types.SimpleNamespace(running=True, pages={p: "" for p in pages}, keep_fresh=lambda: None, socket_ok=lambda: True,
                                 push=lambda uid, topic, data=None: pushed.append((uid, topic, data)))
  app.webui.server = server
  core = app.webui.core
  core.loop = asyncio.get_running_loop()
  return core, pushed, server


def teller():
  told = []
  return told, lambda *a: told.append(a)


async def until(pilot, cond, t=10):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return cond()


def test_the_snapshot_and_its_topic(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        core = app.webui.core
        check("before the web UI runs: an empty snapshot, and a change costs nothing (no snapshot is built)",
              core.transfers()["order"] == () and core.transfers()["label"] == [("transfer", "icon"), ("Transfers", "")])
        t = make(app, "one")
        check("…also after a transfer was added (only that it changed is kept)", core.transfers()["order"] == ()
              and core.transfer_dirty == {t.id} and not core.transfer_flush and core.transfer_copies == {}, (core.transfers(), core.transfer_dirty))
        core, pushed, server = web_runs(app)
        ok = await until(pilot, lambda: core.transfers()["order"] == (t.id,))
        snap = core.transfers()
        entry = snap["transfers"].get(t.id) or {}
        check("the web UI runs: the snapshot with the transfer, the list as the topic says (None: the list itself)",
              ok and (None, "transfers", None) in pushed and snap["wanted"] and snap["footer"] == "", (pushed, snap))
        check("…a copy of the transfer, its ends as plain data (this machine: its tab), nothing checked or verified",
              entry["t"] is not t and entry["t"].id == t.id and entry["t"].name == "one"
              and entry["ends"][0] == {"name": "Local", "mark": "⌂", "style": "green", "remote": False, "uid": app.clusters[0].uid}
              and entry["client"] == {"name": "Local", "uid": app.clusters[0].uid} and not entry["checking"] and not entry["verifying"], entry)
        check("…no details while no page shows it, no endpoints while none shows them",
              entry["details"] is None and snap["endpoints"] is None and snap["kinds"] is None, snap)
        t.progress.update(percent=40.0, bytes=4) # (the manager changes a transfer in place)
        t.state = "running"
        pushed.clear()
        app.transfers.changed(t, save=False)
        app.transfers.changed(t, save=False)
        await pilot.pause(0.1)
        new = core.transfers()
        check("a change of the manager: published once for the turn, with the transfer's id", pushed == [(None, "transfers", [t.id])], pushed)
        check("…a new snapshot with a new copy; the one a page kept is as it was", new is not snap and new["transfers"][t.id]["t"].state == "running"
              and entry["t"].state == "new" and "percent" not in entry["t"].progress and snap["label"] == [("transfer", "icon"), ("Transfers", "")],
              (entry["t"].state, entry["t"].progress))
        check("…the tab's label and the footer with it", new["label"][-1] == (" · 1 running · 40 %", "bold") and new["footer"] == "⇅ 1 · 40 %",
              (new["label"], new["footer"]))
        t.event("temporary key removed from jedi") # (a line of its log: the manager does not say so)
        ok = await until(pilot, lambda: [e[1] for e in core.transfers()["transfers"][t.id]["t"].log] == ["temporary key removed from jedi"], 4)
        check("what the manager does not announce (a log line) is found each second", ok, core.transfers()["transfers"][t.id]["t"].log)
        same = core.transfers()
        pushed.clear()
        await pilot.pause(2.2)
        check("nothing changed: the snapshot stays, nothing is published", core.transfers()["transfers"][t.id]["t"] is same["transfers"][t.id]["t"]
              and not [p for p in pushed if p[1] == "transfers"], pushed)
        # ---- its history: the runs are not copied again and again
        t.state, t.run = "running", {"kind": "slurp", "started": 1.0, "route": "relay"}
        M.record_run(t, "done")
        app.transfers.changed(t)
        await pilot.pause(0.1)
        first = core.transfers()["transfers"][t.id]["t"]
        t.run = {"kind": "slurp", "started": 2.0, "route": "relay"}
        M.record_run(t, "failed", "no rsync there")
        app.transfers.changed(t)
        await pilot.pause(0.1)
        second = core.transfers()["transfers"][t.id]["t"]
        check("a run recorded: in the next copy; the copy a page kept has the history as it was", [r["result"] for r in second.runs] == ["done", "failed"]
              and [r["result"] for r in first.runs] == ["done"] and second.runs is not t.runs and second.log is not t.log
              and second.log[0] is not t.log[0], ([r["result"] for r in first.runs], [r["result"] for r in second.runs]))
        check("…a run of the history is not copied (it never changes once recorded): the copies share it", second.runs[0] is t.runs[0]
              and first.runs[0] is second.runs[0] and second.runs[1] is t.runs[1])
        t.state = "running"
        app.transfers.changed(t, save=False)
        await pilot.pause(0.1)
        # ---- the depths
        snap = await core.transfers_shown(("p1", "transfer"), [t.id])
        details = snap["transfers"][t.id]["details"]
        check("a page shows it: its details (its endpoints as they are now, what its run waits for)", details is not None
              and [e["id"] for e in details["endpoints"]] == ["local", "local"] and details["endpoints"][0]["state"] == "connected"
              and details["endpoints"][0]["uid"] == app.clusters[0].uid and details["not_ready"] == () and details["login"] is None
              and details["route_passed"] is False, details)
        check("…and its run is looked at more often", t.id in app.transfers.shown)
        await core.transfers_shown(("p2", "transfer"), [t.id])
        await core.transfers_shown(("p1", "transfer"))
        check("a second page shows it too, the first no longer: still shown", t.id in app.transfers.shown
              and core.transfers()["transfers"][t.id]["details"] is not None)
        snap = await core.transfers_shown(("p1", "endpoints"), endpoints=True)
        check("a page shows the endpoints: their rows (this machine first) and the kinds that can be made",
              snap["endpoints"] is not None and snap["endpoints"][0]["id"] == "local" and snap["endpoints"][0]["users"] == ("one",)
              and set(snap["kinds"]) == {"ssh", "globus", "s3", "smb", "webdav"}, (snap["endpoints"], snap["kinds"]))
        from slurp.transfer import endpoints as E
        dav = E.EndpointDef("d1", "cloud", "webdav", {"url": "https://me:s3cret@cloud.example.org/dav", "vendor": "other"}, ["password"])
        app.transfers.endpoint_store.add(dav)
        app.transfers.endpoint_event("d1", "rclone: failed (couldn't list https://me:s3cret@cloud.example.org/dav: 401)", "failed")
        app.transfers.endpoint_status["d1"] = ("failed", "couldn't list https://me:s3cret@cloud.example.org/dav: 401")
        app.transfers.changed(None, save=False)
        await pilot.pause(0.2)
        row = next(e for e in core.transfers()["endpoints"] if e["id"] == "d1")
        check("a password written into an endpoint's URL does not go to the browsers: masked in its address, its settings, what its tests said",
              "s3cret" not in repr(row) and row["where"] == "https://me:***@cloud.example.org/dav"
              and row["definition"]["settings"] == {"url": "https://me:***@cloud.example.org/dav", "vendor": "other"}
              and row["words"] == "couldn't list https://me:***@cloud.example.org/dav: 401" and "https://me:***@" in row["events"][-1][1], row)
        check("…the endpoint itself is as it was", dav.settings["url"] == "https://me:s3cret@cloud.example.org/dav")
        app.transfers.endpoint_store.remove("d1", app.transfers.transfers)
        app.transfers.endpoint_status.pop("d1", None)
        app.transfers.changed(None, save=False)
        ok = await until(pilot, lambda: t.id not in app.transfers.shown, 4) # (p2 is no page of the web UI: its page went)
        check("a page that went without saying so: what it showed is no longer shown", ok
              and core.transfers()["transfers"][t.id]["details"] is None and ("p1", "endpoints") in core.transfer_viewers, core.transfer_viewers)
        server.pages.clear()
        ok = await until(pilot, lambda: core.transfers()["endpoints"] is None, 4)
        check("…the endpoints too", ok and not core.transfer_viewers, core.transfer_viewers)
        # ---- the web UI stops, and runs again
        before = core.transfers()["transfers"][t.id]["t"]
        server.running = False
        await pilot.pause(1.3)
        t.plan = {"done": True, "routes": {"relay": {"ok": True}}} # (a check's result: nothing of it shows in what is compared cheaply)
        app.transfers.changed(t, save=False)
        await pilot.pause(1.3)
        check("the web UI does not run: no snapshot is built", core.transfers()["transfers"][t.id]["t"] is before and before.plan == {}, before.plan)
        server.running = True
        ok = await until(pilot, lambda: core.transfers()["transfers"][t.id]["t"].plan.get("done"), 4)
        check("…it runs again: what changed meanwhile is in the snapshot (copied anew)", ok, core.transfers()["transfers"][t.id]["t"].plan)
      finally: # (the stand-in server goes before the app ends: it cannot be stopped)
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())


def test_commands_tell_the_browser(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        core, pushed, server = web_runs(app)
        said = []
        monkeypatch.setattr(app, "notify", lambda message, **kw: said.append((message, kw.get("title"), kw.get("severity"))))
        closed = {"endpoint": "tab:jedi", "name": "jedi", "tab": {"destination": "jedi", "name": "jedi"}, "path": "/scratch/in"}
        t = make(app, "to jedi", closed)
        told, tell = teller()
        got = await core.transfer_recheck(t.id, tell)
        check("Check again while its tab is closed: refused, said to the browser that clicked (titled with the transfer)",
              got is False and told == [("connect its closed tab first", "warning", "to jedi", 8)], (got, told))
        check("…not to the terminal", said == [], said)
        t.state = "running"
        told.clear()
        got = await core.transfer_delete(t.id, tell)
        check("Delete of one that runs: refused, said to the browser", got is False and told == [("pause it first", "warning", "to jedi", None)]
              and app.transfers.get(t.id) is t and said == [], (got, told, said))
        edited = M.Transfer(t.id, "renamed", dict(t.source), dict(t.dest))
        told.clear()
        got = await core.transfer_save(edited, t.id, tell)
        check("Save of one that runs by now: (None, why), said to the browser, nothing changed",
              got == (None, "pause it first: a running transfer cannot be changed") and t.name == "to jedi"
              and told == [("pause it first: a running transfer cannot be changed", "warning", "renamed", 10)] and said == [], (got, told, said))
        t.state = "new"
        got = await core.transfer_save(edited, t.id)
        check("Save: its settings, by its id (the page's own Transfer stays the page's)", got == (t.id, "") and t.name == "renamed"
              and app.transfers.get(t.id) is t, (got, t.name))
        new = M.Transfer(M.new_id(), "added", dict(t.source), {"endpoint": "local", "tab": M.tab_ref(app.clusters[0]), "path": "/y"}, state="done")
        mode = app.current_mode
        got = await core.transfer_save(new)
        stored = app.transfers.get(new.id)
        check("Add: stored as a copy, not started; the terminal does not move (a browser opens its own subtab)",
              got == (new.id, "") and stored is not None and stored is not new and stored.state == "new" and new.state == "done"
              and app.current_mode == mode and not app.in_transfers, (got, app.current_mode))
        check("a command on a transfer that is gone: nothing", await core.transfer_run("nope", tell) is False
              and await core.transfer_pause("nope", tell) is False and await core.transfer_resume("nope") is False
              and await core.transfer_recheck("nope", tell) is False and await core.transfer_verify("nope", tell) is False
              and await core.transfer_delete("nope", tell) is True and await core.transfer_command("nope") == (None, "this transfer was deleted"))
        # ---- what nobody caused: every browser
        pushed.clear()
        app.transfers.announce(t, "done", "information", 6)
        check("what a transfer says that nobody caused (a run's end): the terminal, and every browser (the topic transfer-notice)",
              said == [("done", "renamed", "information")] and (None, "transfer-notice", (t.id, "renamed", "done", "information", 6)) in pushed,
              (said, pushed))
        # ---- Delete: also the terminal's subtab
        said.clear()
        app.open_transfer(t); await pilot.pause(0.4)
        check("the terminal shows the transfer in its subtab", app.in_transfers and len(app.transfer_views) == 1)
        got = await core.transfer_delete(t.id, tell)
        await pilot.pause(0.4)
        check("Delete from a browser: gone, the terminal's subtab of it closed", got is True and app.transfers.get(t.id) is None
              and app.transfer_views == [] and said == [], (got, app.transfer_views, said))
        # ---- the automatic reloads
        first, again = await core.transfers_refresh_due(), await core.transfers_refresh_due()
        await pilot.pause(0.1)
        check("a view's automatic reload: once for all the views (another's within the time: skipped); when is in the snapshot",
              first is True and again is False and core.transfers()["reloaded"] > 0, (first, again, core.transfers()["reloaded"]))
      finally: # (the stand-in server goes before the app ends: it cannot be stopped)
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())


def test_open_its_tab_does_not_move_the_terminal(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        core, pushed, server = web_runs(app)
        logins = []
        monkeypatch.setattr(app, "login", lambda cluster, show=True: logins.append((cluster.name, show)))
        closed = {"endpoint": "tab:jedi", "name": "jedi", "tab": {"destination": "jedi", "name": "jedi", "pre_login": "sign-key"},
                  "path": "/scratch/in"}
        t = make(app, "to jedi", closed)
        app.open_transfer(t); await pilot.pause(0.4)
        shown, index, mode = app.cluster, app.cluster_index, app.current_mode
        pushed.clear()
        uid = await core.transfer_open_tab(t.id, "dst")
        await pilot.pause(0.4)
        tab = next((c for c in app.clusters if c.destination == "jedi"), None)
        check("Open its tab from a browser: the tab is there again, as the transfer kept it (its command before the login)",
              tab is not None and uid == tab.uid and tab.pre_login == "sign-key" and len(app.clusters) == 2, [c.name for c in app.clusters])
        check("…it logs in, not in the terminal's pane", logins == [("jedi", False)], logins)
        check("…the terminal keeps showing what it showed (the transfer's subtab; its cluster tab is the one before)",
              app.cluster is shown and app.cluster_index == index and app.current_mode == mode and app.in_transfers,
              (app.cluster.name, app.cluster_index, app.current_mode, app.in_transfers))
        check("…the browsers hear of the tab at once", any(p[1] == "tabs" and [r["name"] for r in p[2]] == ["Local", "jedi"] for p in pushed), pushed)
        ok = await until(pilot, lambda: (core.transfers()["transfers"][t.id]["ends"][1] or {}).get("uid") == uid, 4)
        check("…and the transfer's end is that tab", ok, core.transfers()["transfers"][t.id]["ends"])
        check("open already: that tab, no second one", await core.transfer_open_tab(t.id, "dst") == uid and len(app.clusters) == 2)
        check("an end that is this machine, a transfer that is gone: nothing", await core.transfer_open_tab(t.id, "src") is None
              and await core.transfer_open_tab("nope", "dst") is None and len(app.clusters) == 2)
      finally: # (the stand-in server goes before the app ends: it cannot be stopped)
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())


def test_needs_you_by_the_webs_rule(check):
  """An endpoint that is a tab "needs you" for the browsers when its login printed something and takes more than a
  moment (the tab's row: may_need_user), not while the terminal's own pane shows the login"""
  from slurp.state import ClusterState
  from slurp.transfer import endpoints as E
  from slurp.ui.webcore_transfers import ForBrowsers
  jedi = ClusterState("jedi", "jedi")
  jedi.connection = types.SimpleNamespace(ready=False, state="connecting", wanted=True, latency=None)
  terminal = types.SimpleNamespace(clusters=[jedi], login_visible=lambda cluster: True) # (the terminal shows its login)
  core = types.SimpleNamespace(app=terminal, rows=[{"id": jedi.uid, "login": {"session": 1, "done": False, "code": None, "may_need_user": False}}])
  check("for the terminal the tab needs you (its pane shows the login)", E.tab_state(jedi, terminal)[0] == "needs you")
  check("for the browsers it connects: its login asked nothing yet", E.tab_state(jedi, ForBrowsers(core)) == ("connecting", "connecting"),
        E.tab_state(jedi, ForBrowsers(core)))
  core.rows[0]["login"]["may_need_user"] = True
  check("…it printed something and takes more than a moment: needs you", E.tab_state(jedi, ForBrowsers(core)) ==
        ("needs you", "its login waits for you (in its tab)"), E.tab_state(jedi, ForBrowsers(core)))
  check("the tabs are the app's", ForBrowsers(core).clusters == [jedi])
  core.rows.clear()
  check("a tab the rows do not have (yet): it connects", E.tab_state(jedi, ForBrowsers(core))[0] == "connecting")



def test_a_pages_draft_is_checked_and_copied(check, monkeypatch):
  """What the manager's threads get of a page's draft is the app's own copy (the page goes on changing its own), and
  only a draft that is taken (transferwizard.validate): one whose partition would be a line of the job's script is
  refused by every command, with why"""
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        core, pushed, server = web_runs(app)
        m = app.transfers
        got = []
        monkeypatch.setattr(m, "check", lambda t, report, done: got.append(("check", t)) or "the stop event")
        monkeypatch.setattr(m, "test_job", lambda t, route, done: got.append(("test_job", t, route)))
        monkeypatch.setattr(m, "probe_node", lambda t, route, partition, account, done: got.append(("probe_node", t, route, partition, account)))
        monkeypatch.setattr(m, "probe_rclone_node", lambda t, partition, account, done: got.append(("probe_rclone_node", t, partition, account)))
        monkeypatch.setattr(m, "login_state", lambda t, done: got.append(("login_state", t)) or done((False, "")))
        def login_parts(t):
          got.append(("login_parts", t))
          raise OSError("the other side cannot be reached")
        monkeypatch.setattr(m, "login_parts", login_parts)
        ref = M.tab_ref(app.clusters[0])
        def a_draft(**options):
          return M.Transfer(M.new_id(), "a draft", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": "local", "tab": ref, "path": "/y"},
                            route="direct-push", runs_on="job", options={"partition": "xfer", "time": "1:00:00", **options})
        draft = a_draft()
        said = []
        done = said.append
        stop = await core.transfer_check(draft, lambda plan: None, done)
        await core.transfer_test_job(draft, "direct-push", done)
        await core.transfer_probe_node(draft, "direct-push", "xfer", "proj", done)
        await core.transfer_probe_rclone_node(draft, "xfer", "", done)
        state = await core.transfer_login_state(draft)
        parts = await core.transfer_login_parts(draft)
        await core.transfer_login_done(draft, True)
        check("each command of the wizard reaches the manager", [g[0] for g in got] == ["check", "test_job", "probe_node", "probe_rclone_node",
              "login_state", "login_parts"] and stop == "the stop event" and state == (False, "") and "cannot log in" in parts.get("error", ""),
              ([g[0] for g in got], stop, state, parts))
        check("…with the app's own copy of the draft, never the page's object", all(g[1] is not draft and g[1].id == draft.id
              and g[1].options == draft.options and g[1].options is not draft.options and g[1].source is not draft.source for g in got),
              [g[1] is draft for g in got])
        check("…the node check of rclone on the cluster: the copy is one of that route, the page's draft as it was",
              got[3][1].route == "rclone-cluster" and draft.route == "direct-push" and got[2][1:] == (got[2][1], "direct-push", "xfer", "proj"), got[3][1].route)
        check("nothing said yet (the manager's threads say it)", said == [], said)
        # ---- a draft that is not taken
        got.clear()
        hostile = a_draft(partition="xfer\n#SBATCH --wrap=touch /tmp/pwned")
        why = "the partition of the job: a name as Slurm takes it (letters, digits, _ . + -; several: with commas)"
        told, tell = teller()
        stop = await core.transfer_check(hostile, lambda plan: None, done)
        await core.transfer_test_job(hostile, "direct-push", done)
        await core.transfer_probe_node(hostile, "direct-push", "xfer", "", done)
        await core.transfer_probe_rclone_node(hostile, "xfer", "", done)
        check("a draft whose partition has a line break: every command refuses it, with why, as its result",
              said == [{"done": True, "error": why, "steps": {}, "routes": {}}, (False, why), (False, why), (False, why)] and hasattr(stop, "set"), said)
        check("…your login too, and Add (said to the browser)", await core.transfer_login_state(hostile) == (None, why)
              and await core.transfer_login_parts(hostile) == {"error": why, "severity": "warning"}
              and await core.transfer_save(hostile, None, tell) == (None, why) and told == [(why, "warning", "Transfers", 10)], told)
        check("…nothing of it reaches the manager or the store", got == [] and m.get(hostile.id) is None, got)
        said.clear()
        await core.transfer_probe_node(draft, "direct-push", "xfer\nx", "", done)
        await core.transfer_probe_rclone_node(draft, "xfer", "proj;id", done)
        await core.transfer_test_job(draft, "teleport", done)
        check("a partition, an account or a route beside the draft: checked as the draft's",
              said == [(False, why), (False, "the account of the job: a name as Slurm takes it (letters, digits, _ . + - @)"),
                       (False, "the route 'teleport' is not one of slurp's")] and got == [], (said, got))
        t = make(app, "stored")
        edited = M.Transfer(t.id, "stored", dict(t.source), dict(t.dest), options={"time": "1:00:00\nrm -rf ~"})
        check("Save of a draft that is not taken: refused, the stored one as it was", (await core.transfer_save(edited, t.id))[0] is None
              and t.options == {}, t.options)
      finally: # (the stand-in server goes before the app ends: it cannot be stopped)
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())


def test_your_login_asks_nothing_of_a_tab_that_is_not_connected(check, monkeypatch):
  """What the login terminal runs is asked of the cluster that runs rsync (a command there: its folder): not of a tab
  that is not ready (the command would wait while it connects, up to minutes): "connect X first" at once"""
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        core, pushed, server = web_runs(app)
        m = app.transfers
        t = make(app, "to jedi")
        t.route, t.options = "direct-push", {"login": "you"}
        asked = []
        jedi = types.SimpleNamespace(name="jedi", destination="jedi", uid=77, connection=types.SimpleNamespace(ready=False, state="connecting"))
        monkeypatch.setattr(m, "client_cluster", lambda t: jedi)
        monkeypatch.setattr(m, "login_parts", lambda t: asked.append(t.id) or (jedi, "the script", ["an", "argument"]))
        got = await core.transfer_login_parts(t.id)
        check("its tab connects: connect it first (the terminal's words, a warning)", got == {"error": "connect jedi first", "severity": "warning"}, got)
        check("…and nothing was asked of the cluster", asked == [], asked)
        jedi.connection = None
        check("…not connected at all: the same", await core.transfer_login_parts(t.id) == {"error": "connect jedi first", "severity": "warning"} and asked == [])
        jedi.connection = types.SimpleNamespace(ready=True, state="ready")
        got = await core.transfer_login_parts(t.id)
        check("ready: what the terminal runs there", asked == [t.id] and got == {"uid": 77, "cluster": "jedi", "command": ["sh", "-c", "the script", "sh", "an", "argument"],
                                                                               "other": t.dest_name}, got)
        check("a transfer that is gone", await core.transfer_login_parts("nope") == {"error": "this transfer was deleted", "severity": "warning"})
      finally: # (the stand-in server goes before the app ends: it cannot be stopped)
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())


def test_the_snapshot_is_built_on_textuals_loop(check):
  """Whoever says that a transfer changed (the manager's listener is called on Textual's loop; a thread, another loop
  must not matter): the snapshot is built on Textual's loop, once"""
  import threading
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        core, pushed, server = web_runs(app)
        t = make(app, "one")
        await until(pilot, lambda: core.transfers()["order"] == (t.id,))
        built = []
        # (the snapshots of the changes, as flushed: the web UI also builds one each second by itself, and on a slow runner
        # that came in between)
        flush = core.flush_transfers
        core.flush_transfers = lambda: built.append(threading.get_ident()) or flush()
        here = threading.get_ident()
        def elsewhere():
          t.name = "renamed in a thread"
          core.transfers_changed(t)
          core.transfers_changed(t)
        thread = threading.Thread(target=elsewhere)
        thread.start(); thread.join()
        ok = await until(pilot, lambda: built and core.transfers()["transfers"][t.id]["t"].name == "renamed in a thread")
        await pilot.pause(0.1) # (a second flush would come now)
        check("said from a thread: the snapshot is built on Textual's loop, once", ok and built == [here], (built, here))
        async def on_another_loop():
          t.name = "renamed on another loop"
          core.transfers_changed(t)
          await asyncio.sleep(0.05)
        thread = threading.Thread(target=lambda: asyncio.run(on_another_loop()))
        built.clear()
        thread.start(); thread.join()
        ok = await until(pilot, lambda: built and core.transfers()["transfers"][t.id]["t"].name == "renamed on another loop")
        await pilot.pause(0.1)
        check("said on another loop (NiceGUI's): the same", ok and built == [here], (built, here))
      finally: # (the stand-in server goes before the app ends: it cannot be stopped)
        core.flush_transfers = flush
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())
