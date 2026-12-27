"""The Endpoints subtab in the web UI (NiceGUI's simulated browser): the terminal's columns, rows and texts
(slurp/endpointview.py); it is made before the snapshot has the endpoints and fills when it has them; a click chooses
a row: the note describes it, the bar acts on it (Connect, Disconnect, Test, Edit…, Globus link…, Delete, with the
terminal's refusals, questions and messages, said to this browser); what a tab opens in the terminal is said to be
there; an endpoint's window (its settings, its secrets only as there or missing, its server, its connection, who uses
it, the course of its tests), which follows the app and closes with its endpoint"""
import pytest

from endpointkit import button, by_testid, choose, click, closed, opened, rclone_here, rows_of, text_of, to_endpoints, top
from nicekit import back, disconnect, emit
from transferkit import texts, to_transfers, until, view_of, with_tabs

pytest.importorskip("nicegui")

from slurp.transfer import endpoints as E, rclone as RC, secrets as S  # noqa: E402

AK, SK = "AKIA-never-shown", "sk-never-shown"


def bucket(core, name="bucket", eid="b1", keys=True):
  d = E.EndpointDef(eid, name, "s3", {"provider": "Ceph", "endpoint": "https://s3.example.org", "region": "eu", "bucket": "runs", "path": "/a"},
                    ["access_key", "secret_key"])
  core.manager.endpoint_store.add(d)
  if keys:
    S.put(S.user(eid, "access_key"), AK)
    S.put(S.user(eid, "secret_key"), SK)
  return d


def test_the_list_and_what_acts_on_the_row_chosen(check, core, monkeypatch):
  from test_pages import simulate
  answers, seen = [], []
  rclone_here(monkeypatch, answers, seen)
  local, daint, jureca = with_tabs(core)
  bucket(core)
  core.manager.endpoint_store.add(E.EndpointDef("g1", "Alps", "globus", {"collection": "c-1", "collection_name": "CSCS scratch"}, []))
  t = core.transfer("results", daint, local)
  ref = lambda eid, **more: {"endpoint": eid, "name": eid, **more}
  from slurp.transfer import model as M
  up = M.Transfer(M.new_id(), "upload", ref("local", paths=["/x"], tab={"destination": None, "name": "Local"}), ref("b1", path="/y"), route="rclone-here")
  core.manager.add(up)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    panel.show("endpoints")
    view = panel.endpoints
    check("made before the snapshot has the endpoints: it draws empty, nothing to act on (Globus link… not shown)",
          view is not None and view.table.rows == [] and not any(b.enabled for name, b in view.buttons.items() if name != "globus")
          and not view.buttons["globus"].visible and text_of(view.note) == "", [name for name, b in view.buttons.items() if b.enabled])
    ok = await until(core, lambda: view.table.rows)
    table = view.table
    rows = rows_of(view)
    check("…and fills when the snapshot has them: the terminal's columns", ok and [c["label"] for c in table.columns] == ["Name", "Kind", "Where", "Status", "Used by"],
          [c["label"] for c in table.columns])
    check("this machine first, the tabs, then the defined ones by their names", [r["title"] for r in table.rows] == ["Local", "daint", "jureca", "Alps", "bucket"],
          [r["title"] for r in table.rows])
    r = rows["daint"]
    check("a tab's row: its kind, where, its state with its mark, how many transfers use it",
          (r["kind"], r["where"], texts(r["state"]), r["used"]) == ("ssh (cluster tab)", "daint", "● connected · 12 ms", "1 transfer"), r)
    check("…this machine, a tab that is not logged in", texts(rows["Local"]["state"]) == "● connected · always" and rows["Local"]["used"] == "2 transfers"
          and texts(rows["jureca"]["state"]) == "○ not connected · needs login" and rows["jureca"]["used"] == "", rows["jureca"])
    check("…a defined one: where it points; not tested yet in this session", (rows["bucket"]["kind"], rows["bucket"]["where"], texts(rows["bucket"]["state"])) ==
          ("S3", "eu · runs", "○ not connected") and rows["Alps"]["kind"] == "Globus" and texts(rows["Alps"]["state"]) == "○ not set up · log in to Globus", rows["bucket"])
    check("the first row is the one chosen (a radio mark), its note below (no key of the terminal in it): who uses it",
          view.row.id == "local" and [s["id"] for s in table.selected] == ["local"] and "<q-radio" in table.slots["body-selection"].template
          and text_of(view.note) == "Local · slurp's machine · slurp's machine · ● connected · always\nused by: results, upload", text_of(view.note))
    can = lambda: sorted(name for name, b in view.buttons.items() if (b.visible if name == "globus" else b.enabled))
    check("…this machine: only its window and Test", can() == ["open", "test"], can())
    choose(view, "daint")
    check("a click chooses a row: a connected tab: Disconnect, Edit…, Globus link…; not Connect, not Delete",
          view.row.id == "tab:daint" and can() == ["disconnect", "edit", "globus", "open", "test"]
          and text_of(view.note) == "daint · ssh (cluster tab) · daint · ● connected · 12 ms\nused by: results", (can(), text_of(view.note)))
    click(view.buttons["test"])
    await until(core, lambda: "daint: connected (12 ms)" in user.notify.messages, 2)
    check("Test of a tab says how it is, to this browser", user.notify.messages[-1:] == ["daint: connected (12 ms)"] and core.xfer.notes == [], user.notify.messages)
    from slurp.web import connwindow, sshform
    opened_windows = []
    async def open_connection(v, uid):
      opened_windows.append(("window", v, uid))
    async def edit_settings(v, uid):
      opened_windows.append(("settings", v, uid))
    monkeypatch.setattr(connwindow, "open_connection", open_connection)
    monkeypatch.setattr(sshform, "edit_settings", edit_settings)
    emit(table, "open", "tab:daint")
    await until(core, lambda: opened_windows, 2)
    check("its name (its window): a tab's is its connection window, as in the terminal",
          opened_windows == [("window", panel.view, 11)] and top(user) is None, opened_windows)
    click(view.buttons["edit"])
    await until(core, lambda: len(opened_windows) == 2, 2)
    check("Edit… of a tab: its SSH settings (the form)", opened_windows[1:] == [("settings", panel.view, 11)], opened_windows)
    server.pages[user.client.id] = "w3" # (the page came through the web link w3)
    click(view.buttons["disconnect"])
    ok = await until(core, lambda: ("disconnect", 11) in core.calls and texts(rows_of(view)["daint"]["state"]).startswith("○ not connected"), 3)
    check("Disconnect of a tab: the app ends its session; every view sees it", ok and can() == ["connect", "edit", "globus", "open", "test"], (core.calls, can()))
    check("…by the web link the page came through (the views showing the tab are told who did it)", core.disconnected_by == "w3", core.disconnected_by)
    click(view.buttons["delete"])
    await until(core, lambda: False, 0.1)
    check("…a tab cannot be deleted (its Delete is off)", top(user) is None and not view.buttons["delete"].enabled)
    choose(view, "jureca")
    click(view.buttons["connect"])
    bv = view_of(user)
    ok = await until(core, lambda: ("connect", 12) in core.calls, 2)
    check("Connect of a tab: this browser shows the tab and starts its login there, as the terminal", ok and bv.shown == 12 and not bv.in_transfers, (core.calls, bv.shown))
    await to_transfers(user, core)
    await until(core, lambda: core.transfers()["endpoints"] is not None and bv.in_transfers, 3)
    check("back on Transfers: the Endpoints subtab as it was, the row chosen kept", panel.subtabs.value == "endpoints" and view.row.id == "tab:jureca"
          and [r["title"] for r in table.rows] == ["Local", "daint", "jureca", "Alps", "bucket"])
    # a defined endpoint
    choose(view, "bucket")
    check("a defined one: Connect, Test, Edit…, Delete; no Globus link…", can() == ["connect", "delete", "edit", "open", "test"]
          and text_of(view.note) == "bucket · S3 · eu · runs · ○ not connected\nused by: upload", (can(), text_of(view.note)))
    answers.append("lists 3 entries")
    click(view.buttons["connect"])
    ok = await until(core, lambda: texts(rows_of(view)["bucket"]["state"]) == "● connected · lists 3 entries")
    check("Connect: tested (rclone in a thread, the keys from the keyring); connected: its row says so, nothing is said (quiet)", ok and seen and not seen[-1]["main"]
          and SK in seen[-1]["env"].values() and not any("bucket" in m for m in user.notify.messages) and can() == ["delete", "disconnect", "edit", "open", "test"],
          (texts(rows_of(view)["bucket"]["state"]), user.notify.messages))
    answers.append(RC.RcloneError("access denied (403)"))
    click(view.buttons["test"])
    ok = await until(core, lambda: "bucket: failed (access denied (403))" in user.notify.messages)
    check("Test: its result is said to this browser either way, not to the terminal", ok and core.xfer.notes == []
          and texts(rows_of(view)["bucket"]["state"]) == "✗ failed · access denied (403)", user.notify.messages)
    click(view.buttons["delete"])
    ok = await until(core, lambda: any(m.startswith("bucket cannot be deleted") for m in user.notify.messages), 2)
    check("Delete of one a transfer uses: refused, they are named; no question", ok and user.notify.messages[-1] == "bucket cannot be deleted: transfers use it: upload"
          and top(user) is None and core.manager.endpoint_store.get("b1") is not None, user.notify.messages)
    core.manager.delete_transfer(up.id)
    await until(core, lambda: rows_of(view)["bucket"]["used"] == "")
    click(view.buttons["delete"])
    dialog = await opened(user, core)
    check("…else it asks, in the terminal's words; a click beside the question does not close it", dialog is not None and dialog.props.get("no-backdrop-dismiss") is True
          and "Delete the endpoint?" in text_of(dialog) and "bucket: its settings and its secrets in the keyring go away." in text_of(dialog), dialog and text_of(dialog))
    click(button(dialog, "No"))
    await closed(user, core)
    check("…No: it stays", core.manager.endpoint_store.get("b1") is not None and S.get(S.user("b1", "secret_key")) == SK)
    click(view.buttons["delete"])
    click(button(await opened(user, core), "Delete"))
    ok = await until(core, lambda: "bucket" not in rows_of(view))
    check("…Delete: it is gone from the list, its secrets from the keyring; the row in its place is the one chosen", ok and core.manager.endpoint_store.get("b1") is None
          and S.get(S.user("b1", "secret_key")) is None and S.get(S.user("b1", "access_key")) is None and view.row.id == "g1", view.row.id)
    reloads = []
    monkeypatch.setattr(core.manager, "reload", lambda transfers=None: reloads.append(transfers))
    click(next(b for b in view.box.descendants() if getattr(b, "text", "") == "Reload" or getattr(b, "text", "").endswith("Reload")))
    await until(core, lambda: reloads, 2)
    check("Reload: every endpoint is tested again (the app's reload of all)", reloads == [None], reloads)
    due = []
    async def refresh_due(tids=None):
      due.append(tids)
    monkeypatch.setattr(core, "transfers_refresh_due", refresh_due)
    view.shown_at = -10 ** 6 # (its time is up)
    core.manager.reloaded.clear()
    was = disconnect(user.client)
    view.timer.active = False # (its ticks are this test's)
    view.tick()
    await until(core, lambda: False, 0.2)
    check("the automatic reload: not while its page is away", due == [], due)
    await back(user.client, was)
    view.tick()
    check("…it is back: at once", await until(core, lambda: due, 2), due)
    check("nothing of this went to the terminal", core.xfer.notes == [], core.xfer.notes)
    snapshot, sent = repr(core.transfers()), repr(table.rows) + text_of(view.box)
    check("no secret in the snapshot or in the page", AK not in snapshot + sent and SK not in snapshot + sent)
    t.state = "new"
  simulate(core, scenario)


def test_an_endpoints_window(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.transfer import model as M, probe
  answers, seen = [], []
  rclone_here(monkeypatch, answers, seen)
  monkeypatch.setattr(RC, "version", lambda: (1, 66, 0))
  asked = []
  monkeypatch.setattr(probe, "server_info", lambda d: asked.append(d.id) or [("Software", "Ceph"), ("Answer", "HTTP 403 to an unsigned HEAD of the bucket")])
  with_tabs(core)
  bucket(core)
  ref = lambda eid, **more: {"endpoint": eid, "name": eid, **more}
  up = M.Transfer(M.new_id(), "upload", ref("local", paths=["/x"], tab={"destination": None, "name": "Local"}), ref("b1", path="/y"), route="rclone-here", state="paused")
  core.manager.add(up)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel, view = await to_endpoints(user, core)
    before = S.changes
    emit(view.table, "open", "b1")
    dialog = await opened(user, core)
    part = lambda name: text_of(by_testid(dialog, f"endpoint-{name}"))
    await until(core, lambda: "Ceph" in part("server") and "1.66.0" in part("connection"), 3)
    check("its name opens its window: a dialog that only shows (a click beside it closes it too); the keyring is read again for it",
          dialog is not None and "no-backdrop-dismiss" not in dialog.props and "persistent" not in dialog.props and S.changes > before and view.row.id == "b1")
    check("its title: what it is, its state", text_of(by_testid(dialog, "endpoint-title")) == "Endpoint bucket · S3 · eu · runs · ● not connected",
          text_of(by_testid(dialog, "endpoint-title")))
    check("its settings: its kind, its address, each setting; its secrets only as there (never a value)",
          part("settings") == "KindS3Addresss3://runs/aProviderCephEndpoint URLhttps://s3.example.orgRegioneuBucketrunsIts folder/a"
          "Secretsaccess key ✓, secret key ✓ (in the keyring)", part("settings"))
    check("what its server says of itself (asked by the app, once)", part("server") == "SoftwareCephAnswerHTTP 403 to an unsigned HEAD of the bucket" and asked == ["b1"],
          (part("server"), asked))
    check("its connection: its state, not tested yet (no key of the terminal in the hint), rclone's version, the keyring",
          part("connection").startswith("State○ not connectedLast testnot tested in this session yet (Test)Reached byrclone 1.66.0 on the machine slurp runs on")
          and part("connection").endswith("Keyringavailable"), part("connection"))
    check("who uses it, the course of its tests", part("used") == "uploadto it · " + M.STATES["paused"] and part("course") == "no tests yet in this session",
          (part("used"), part("course")))
    check("Disconnect only while it is connected", not button(dialog, "↯ Disconnect") and not next(b for b in dialog.descendants() if getattr(b, "text", "").endswith("Disconnect")).enabled)
    answers.append("lists 3 entries")
    click(next(b for b in dialog.descendants() if getattr(b, "text", "").endswith("Test")))
    ok = await until(core, lambda: "connected (lists 3 entries)" in part("course") and len(asked) == 2)
    check("Test: its course (the test began, how it ended), its state and its last test follow; its server is asked again; said to this browser",
          ok and "testing: its folder /a listed with rclone" in part("course") and "rclone: connected (lists 3 entries)" in part("course")
          and text_of(by_testid(dialog, "endpoint-title")).endswith("● connected") and "(0 min ago), took" in part("connection")
          and "bucket: connected (lists 3 entries)" in user.notify.messages, (part("course"), part("connection"), user.notify.messages))
    off = next(b for b in dialog.descendants() if getattr(b, "text", "").endswith("Disconnect"))
    check("…connected: Disconnect can be clicked", off.enabled)
    click(off)
    ok = await until(core, lambda: "disconnected (tested again when used)" in part("course"))
    check("Disconnect: not connected until it is used again, a line in its course", ok and text_of(by_testid(dialog, "endpoint-title")).endswith("● not connected")
          and not off.enabled, part("course"))
    user.javascript_rules[__import__("re").compile(r"if \(window\.isSecureContext.*writeText\(\"(.*)\"\)", __import__("re").S)] = lambda m: m.group(1) == "s3://runs/a"
    click(button(dialog, "Copy address"))
    ok = await until(core, lambda: any(m.startswith("copied the address") for m in user.notify.messages), 3)
    check("Copy address: where it is, to this browser's clipboard", ok, user.notify.messages)
    S.delete(S.user("b1", "secret_key"))
    core.manager.changed(None, save=False)
    ok = await until(core, lambda: "secret key ✗ missing" in part("settings"))
    check("a secret that is gone from the keyring: said as missing", ok and "access key ✓" in part("settings"), part("settings"))
    shown = text_of(dialog) + repr(core.transfers())
    check("no secret in the window or in the snapshot", AK not in shown and SK not in shown)
    check("while it is open the endpoints are asked for by it too", "endpoint window b1" in panel.needs, panel.needs)
    core.manager.delete_transfer(up.id)
    core.manager.endpoint_store.remove("b1")
    core.manager.changed(None)
    ok = await closed(user, core)
    check("its endpoint deleted (in any view): the window closes; it no longer asks for the endpoints", ok and "endpoint window b1" not in panel.needs, panel.needs)
  simulate(core, scenario)
