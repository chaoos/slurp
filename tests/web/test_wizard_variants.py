"""The transfer wizard in the web UI where an end is not simply a connected tab (NiceGUI's simulated browser): Edit…
with an end that is not connected (its paths stay and wait, the other steps can be changed, the check is not run
again, Save keeps it) or whose tab is closed; the endpoints follow the app while the wizard is open (a tab that
connects, one that closes); Connect, and a login that needs you: the tab's shared login over the wizard, which stays as
it is; a Globus endpoint (only Globus moves it); an S3 bucket and a tab (rclone on the cluster asks for the secrets);
Browse… asks the picker of that end; Connect / Log in / Edit… of an endpoint that is no tab are the endpoints' own"""
import types

import pytest

from transferkit import shown, to_transfers, until
from wizardkit import button, click, enter, opened, tabs, text_of, tip
from nicekit import tab

pytest.importorskip("nicegui")

from slurp.transfer import endpoints as E  # noqa: E402

DONE = {"done": True, "steps": {"facts": {"state": "ok", "text": "rsync 3.2.7 on Local, 3.1.3 on jureca"}},
        "routes": {"direct-push": {"ok": True, "rate": 1e6}}, "recommended": "direct-push", "remaining_bytes": 1000, "remaining_files": 2}


def dialogs(user):
  from nicegui import ui
  return [e for e in user.client.elements.values() if isinstance(e, ui.dialog) and e.value]


def test_editing_with_an_end_that_is_not_connected(check, core, tmp_path, monkeypatch):
  from test_pages import simulate
  monkeypatch.setenv("HOME", str(tmp_path))
  local, daint, jureca = tabs(core)
  t = core.transfer("to jureca", local, jureca, paths=[str(tmp_path)], path="/scratch/in", route="direct-push", runs_on="job",
                    options={"partition": "xfer", "time": "2:00:00"}, plan=dict(DONE))
  checks = []
  async def scenario(user, server):
    from nicegui import ui
    core.server = server
    await user.open("/")
    await to_transfers(user, core)
    real = core.transfer_check
    async def transfer_check(draft, report, done):
      checks.append(draft.id)
      return await real(draft, report, done)
    monkeypatch.setattr(core, "transfer_check", transfer_check, raising=False)
    answers = []
    w = await opened(user, core, answers, editing=t.id)
    check("the wizard, editing; the destination as it was: fine though jureca is not connected", w.step_ok(1) == (True, "") and w.save.button.enabled, w.step_ok(1))
    click(w.goto[1])
    state = text_of(w.dst_row["state"])
    check("its state, and what can be changed meanwhile", state.startswith("○ ssh (cluster tab): not connected (needs login)")
          and "the destination can be changed once it is connected; the other steps can be changed now" in state, state)
    check("its path cannot be changed now (typed paths need its home, Browse… its listing)", not w.dst_path.enabled and not w.dst_browse.enabled
          and w.src_path.enabled and w.src_browse.enabled)
    check("Connect is offered (no login that needs you yet)", shown(w.dst_row["connect"]) and w.dst_row["connect"].text == "Connect"
          and not shown(w.dst_row["login"]), w.dst_row["connect"].text)
    click(w.goto[2])
    w.checksum.value = True
    click(w.goto[3])
    check("the route as it was, as a transfer job (its tab is not there to say whether its site has a transfer partition)", w.route.value == "direct-push"
          and w.runs_on.value == "job" and w.partition.value == "xfer" and w.time.value == "2:00:00", (w.route.value, w.runs_on.value))
    steps = text_of(w.check_steps)
    check("not checked again: said, with what the last check found", "Not checked again: jureca is not connected. This is what the last check found; Run now checks first."
          in steps and "rsync 3.2.7 on Local" in steps and w.checking is None and checks == [], steps)
    click(w.recheck)
    await until(core, lambda: False, 0.2)
    check("Check again does nothing then", checks == [] and w.checking is None)
    # Connect: the tab's login starts; one that needs input: Log in in its tab
    click(w.goto[1])
    click(w.dst_row["connect"])
    await until(core, lambda: ("connect", 12) in core.calls, 2)
    check("Connect: the tab's login is started by the app", ("connect", 12) in core.calls, core.calls)
    jureca.connection = types.SimpleNamespace(ready=False, state="connecting", wanted=True, latency=None, home="")
    core.rows[2] = dict(core.rows[2], login={"may_need_user": True})
    ok = await until(core, lambda: shown(w.dst_row["login"]), 3)
    check("its login waits for input: the wizard follows (needs you), Log in in its tab instead of Connect", ok and not shown(w.dst_row["connect"])
          and "needs you (its login waits for you (in its tab))" in text_of(w.dst_row["state"]), text_of(w.dst_row["state"]))
    core.login = {"session": 7, "snapshot": b"(jureca) Password: ", "size": (80, 24), "done": False, "code": None, "title": "Login to jureca"}
    before = dialogs(user)
    click(w.dst_row["login"])
    ok = await until(core, lambda: len(dialogs(user)) == len(before) + 1 and ("login_view", 12) in core.calls, 3)
    over = next((d for d in dialogs(user) if d not in before), None)
    check("Log in in its tab: the tab's shared login in a dialog over the wizard, which stays open as it is", ok and over is not None and w.dialog.value
          and w.step == 1 and w.checksum.value is True and "Log in to jureca" in [e.text for e in over.descendants() if isinstance(e, ui.label)], core.calls)
    check("…its keys are the login's: only its buttons close it", over.props.get("no-backdrop-dismiss") is True and over.props.get("no-esc-dismiss") is True, over.props)
    click(button(over, "Close"))
    ok = await until(core, lambda: over.is_deleted and ("login_unview",) in core.calls, 3)
    check("Close: the login is left as it is (no longer followed here); the wizard as it was", ok and w.dialog.value and w.step == 1 and not answers, core.calls)
    # it connects meanwhile: live
    jureca.connection = types.SimpleNamespace(ready=True, state="ready", wanted=True, latency=0.02, identity="me@jureca", responding=lambda: None, home="/p/home/me")
    core.rows[2] = dict(core.rows[2], login=None)
    ok = await until(core, lambda: w.dst_path.enabled, 3)
    check("its tab connected meanwhile: the wizard follows: connected, its path can be changed, no buttons", ok and not shown(w.dst_row["connect"])
          and not shown(w.dst_row["login"]) and text_of(w.dst_row["state"]) == "● ssh (cluster tab): connected (20 ms)"
          and w.dst_row["select"].options["tab:jureca"] == "jureca  (ssh (cluster tab))", text_of(w.dst_row["state"]))
    w.dst_path.value = "~/in"
    ok = await until(core, lambda: w.dest_path == "/p/home/me/in", 3)
    check("…a path typed there: in ITS home", ok, w.dest_path)
    jureca.connection = None
    await until(core, lambda: not w.dst_path.enabled, 3)
    check("it is gone again: a destination that was changed needs it (Save waits and says so)", not w.save.button.enabled
          and tip(w.save) == "first: 2 Destination: connect jureca first", tip(w.save))
    check("…on a phone in a line over the buttons", w.why.visible and w.why.text == tip(w.save) and "slurp-narrow" in w.why.classes, w.why.text)
    w.dest_path = "/scratch/in" # (as the transfer has it)
    w.update_next()
    click(w.save)
    ok = await until(core, lambda: answers == [t.id])
    check("as it was: Save keeps it: the option changed, the route, where it runs, the plan of the last check", ok and t.options == {"checksum": True, "partition": "xfer",
          "time": "2:00:00", "resubmit": True} and (t.route, t.runs_on) == ("direct-push", "job") and t.plan.get("remaining_bytes") == 1000
          and t.dest["tab"]["destination"] == "jureca" and checks == [], (t.options, t.route, t.dest))
  simulate(core, scenario)


def test_a_tab_that_is_closed_and_one_that_closes(check, core, tmp_path, monkeypatch):
  from test_pages import simulate
  from slurp.state import ClusterState
  monkeypatch.setenv("HOME", str(tmp_path))
  local, daint, jureca = tabs(core)
  jedi = ClusterState("jedi", "jedi")
  jedi.ssh = {"host": "jedi.example.org", "user": "me"}
  t = core.transfer("from jedi", jedi, local, paths=["/p/data/run1"], path=str(tmp_path), route="relay", runs_on="slurp", plan=dict(DONE))
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await to_transfers(user, core)
    answers = []
    w = await opened(user, core, answers, editing=t.id)
    check("Edit… of a transfer whose tab is closed: its end is listed as such, with its name", w.src_id == "tab:jedi"
          and w.src_row["select"].options["tab:jedi"] == "jedi  (ssh (cluster tab): its tab is not open)" and w.src_row["select"].value == "tab:jedi",
          w.src_row["select"].options)
    check("…its state; no Connect (its tab is not there); its sources as they are, not counted, their fields waiting", text_of(w.src_row["state"]).startswith(
          "✕ ssh (cluster tab): tab not open (its tab is not open)") and not shown(w.src_row["connect"]) and not w.src_path.enabled
          and text_of(w.src_paths) == "/p/data/run1not countedin all0 Bytes · 0 files so far", (text_of(w.src_row["state"]), text_of(w.src_paths)))
    check("…the source as it was is fine: Save can", w.save.button.enabled and w.route.value == "relay" and w.runs_on.value == "slurp", tip(w.save))
    w.name.value = "from jedi, renamed"
    click(w.save)
    ok = await until(core, lambda: answers == [t.id])
    check("saved: its closed tab still named as it was (to open it again)", ok and t.name == "from jedi, renamed" and t.source["tab"].get("ssh") == jedi.ssh
          and t.source["paths"] == ["/p/data/run1"], t.source)
    # a new wizard: the tabs follow the app
    w = await opened(user, core, answers)
    w.dst_row["select"].value = "tab:jureca"
    await until(core, lambda: w.dst_id == "tab:jureca", 2)
    del core.clusters[12]
    core.rows.pop(2)
    ok = await until(core, lambda: "its tab is not open" in w.dst_row["select"].options.get("tab:jureca", ""), 3)
    check("the tab of the end chosen is closed while the wizard is open: it stays chosen, as a tab that is not open", ok and w.dst_id == "tab:jureca"
          and text_of(w.dst_row["state"]).startswith("✕ ssh (cluster tab): tab not open"), (w.dst_row["select"].options, text_of(w.dst_row["state"])))
    w.dst_row["select"].value = "local"
    await until(core, lambda: w.dst_id == "local", 2)
    await until(core, lambda: "tab:jureca" not in w.dst_row["select"].options, 3)
    check("…once another is chosen it is no longer offered", "tab:jureca" not in w.dst_row["select"].options, w.dst_row["select"].options)
    juwels = ClusterState("juwels", "juwels")
    core.rows.append(tab(13, "juwels", "juwels", "○ not connected", "warn", "juwels", "new", ready=False, needs_login=True))
    core.add_tab(13, juwels)
    ok = await until(core, lambda: "tab:juwels" in w.src_row["select"].options, 3)
    check("a tab opened meanwhile is offered", ok and w.src_row["select"].options["tab:juwels"] == "juwels  (ssh (cluster tab): needs login)", w.src_row["select"].options)
    click(button(w.dialog, "Cancel"))
  simulate(core, scenario)


def test_globus_and_rclone(check, core, tmp_path, monkeypatch):
  from test_pages import simulate
  from slurp.web import endpoint_forms, pathpick
  monkeypatch.setenv("HOME", str(tmp_path))
  local, daint, jureca = tabs(core)
  store = core.manager.endpoint_store
  store.defs = [E.EndpointDef("g1", "alps", "globus", {"collection": "c-1", "path": "/~/data/"}), E.EndpointDef("g2", "archive", "globus", {"collection": "c-2"}),
                E.EndpointDef("b1", "bucket", "s3", {"bucket": "data", "path": "/in"}), E.EndpointDef("w1", "dav", "webdav", {"url": "https://dav.example.org"}),
                E.EndpointDef("s2", "share", "smb", {"host": "nas", "share": "data"})]
  status = core.manager.endpoint_status
  status.update(g1=("connected", "Alps Storage"), g2=("expired", "its login expired"), b1=("connected", "lists 3 entries"), w1=("not set up", "the keyring has no password: Edit…"))
  monkeypatch.setattr(E, "kept_state", lambda d: ("not connected", ""))
  tested, forms, picks, checks = [], [], [], []
  monkeypatch.setattr(core.manager, "test_s3", lambda e, *a, **kw: tested.append(e.id))
  monkeypatch.setattr(core.manager, "test_globus", lambda e, *a, **kw: tested.append(e.id))
  async def connect_endpoint(view, eid, quiet=True):
    forms.append(("connect", eid))
  async def edit_endpoint(view, eid, kind):
    forms.append(("edit", eid, kind))
  async def pick_paths(view, endpoint, start, multi):
    picks.append((endpoint["id"], start, multi))
    return ["/~/data/run1", "/~/data/run2"] if multi else ["/in/new"]
  monkeypatch.setattr(endpoint_forms, "connect_endpoint", connect_endpoint)
  monkeypatch.setattr(endpoint_forms, "edit_endpoint", edit_endpoint)
  monkeypatch.setattr(pathpick, "pick_paths", pick_paths)
  async def scenario(user, server):
    import threading
    from slurp import transferwizard as TW
    core.server = server
    await user.open("/")
    await to_transfers(user, core)
    plans = {}
    async def transfer_check(draft, report, done):
      checks.append((draft.source["endpoint"], draft.dest["endpoint"]))
      done(plans[checks[-1]])
      return threading.Event()
    monkeypatch.setattr(core, "transfer_check", transfer_check, raising=False)
    answers = []
    w = await opened(user, core, answers)
    options = w.src_row["select"].options
    check("the endpoints offered: this machine, the tabs, and the defined ones with what each is and why one is not connected",
          options["g1"] == "alps  (Globus)" and options["g2"] == "archive  (Globus: its login expired)" and options["b1"] == "bucket  (S3)"
          and options["w1"] == "dav  (WebDAV: the keyring has no password: Edit…)" and list(options)[0] == "local", options)
    # ---- Globus
    w.src_row["select"].value = "g1"
    w.dst_row["select"].value = "g2"
    await until(core, lambda: (w.src_id, w.dst_id) == ("g1", "g2"), 2)
    check("a Globus endpoint: its state; one whose login expired: Log in, and Next says why", text_of(w.src_row["state"]) == "● Globus: connected (Alps Storage)"
          and not w.src_row["connect"].visible and w.dst_row["connect"].text.endswith("Log in") and w.dst_row["connect"].visible, w.dst_row["connect"].text)
    enter(w.src_path, "~/data/run0")
    await until(core, lambda: w.paths == ["/~/data/run0"], 2)
    check("a path typed there: ~ is its home as Globus names it; not counted here", w.paths == ["/~/data/run0"]
          and text_of(w.src_paths).startswith("/~/data/run0not counted here (Globus looks at it when it runs)") and not any(c[0] == "wizard_count" for c in core.calls), text_of(w.src_paths))
    click(w.src_browse)
    await until(core, lambda: len(w.paths) == 3, 2)
    check("Browse…: the picker of THAT end, starting beside the last source; what it returns is added", picks == [("g1", "/~/data", True)]
          and w.paths == ["/~/data/run0", "/~/data/run1", "/~/data/run2"], (picks, w.paths))
    click(w.next)
    check("the destination: not connected: Next waits with its words", not w.next.button.enabled and tip(w.next) == "archive: its login expired", tip(w.next))
    check("…on a phone in a line over the buttons", w.why.visible and w.why.text == tip(w.next), w.why.text)
    click(w.dst_row["connect"])
    await until(core, lambda: forms, 2)
    check("Log in: the endpoints' own dialog", forms == [("connect", "g2")], forms)
    status["g2"] = ("connected", "Archive")
    core.manager.changed(None, save=False)
    ok = await until(core, lambda: text_of(w.dst_row["state"]) == "● Globus: connected (Archive)", 3)
    check("it is connected then: the wizard follows", ok and not shown(w.dst_row["connect"]), text_of(w.dst_row["state"]))
    w.dst_path.value = "~/in"
    await until(core, lambda: w.dest_path == "/~/in", 2)
    click(w.next)
    check("the options of Globus: verify after copying (on), no compression, no speed limit, no files at a time", w.step == 2 and shown(w.verify) and w.verify.value is True
          and not shown(w.compress) and not shown(w.bwlimit) and not shown(w.transfers))
    w.verify.value = False
    plans[("g1", "g2")] = {"done": True, "steps": {"globus": {"state": "ok", "text": "Globus: alps → archive: 3 items"}}, "routes": {"globus": {"ok": True, "runs_on": ["globus"]}},
                           "recommended": "globus", "mover": "globus"}
    click(w.next)
    ok = await until(core, lambda: w.plan.get("done") and w.route.value == "globus", 3)
    check("only the Globus route, as Globus's check found it; it runs at Globus", ok and list(w.route.options) == ["globus"] and w.route.options["globus"].startswith("✓ Globus transfer")
          and list(w.runs_on.options.values()) == [TW.runs_label("globus", "globus")] and "Globus: alps → archive: 3 items" in text_of(w.check_steps), w.route.options)
    check("…its flow and its sentence", "Globus" in w.flow.content and w.route_note.text.startswith("Globus moves the data from alps to archive itself"), w.route_note.text)
    click(w.next)
    summary = text_of(w.summary) + text_of(w.summary_tail)
    check("the summary: Globus says how far it is; no verification; Globus runs it", "EstimateGlobus says how far it is as it runs" in summary
          and "Optionsno checksum verification" in summary and "If slurp closes: Globus runs it" in summary, summary)
    click(w.add)
    await until(core, lambda: answers, 3)
    t = core.manager.transfers[-1]
    check("added: between the two endpoints (no tab), with Globus", (t.source, t.dest, t.route, t.runs_on, t.options) ==
          ({"endpoint": "g1", "name": "alps", "paths": ["/~/data/run0", "/~/data/run1", "/~/data/run2"]}, {"endpoint": "g2", "name": "archive", "path": "/~/in"},
           "globus", "globus", {"no_verify": True}), vars(t))
    # ---- a tab and a bucket: rclone
    w = await opened(user, core, answers, source_uid=11)
    check("from a cluster tab: it starts as that tab", w.src_id == "tab:daint", w.src_id)
    w.dst_row["select"].value = "w1"
    await until(core, lambda: w.dst_id == "w1", 2)
    check("an endpoint that is not set up: Edit…", w.dst_row["connect"].text.endswith("Edit…") and w.dst_row["connect"].visible, w.dst_row["connect"].text)
    click(w.dst_row["connect"])
    await until(core, lambda: len(forms) == 2, 2)
    check("…its form (the endpoints' own)", forms[-1] == ("edit", "w1", "webdav"), forms)
    w.dst_row["select"].value = "s2"
    ok = await until(core, lambda: tested == ["s2"], 3)
    check("one that is set up and not tested in this session: tested at once when it is chosen", ok and [c for c in core.calls if c[0] == "wizard_test"] == [("wizard_test", "s2")],
          (tested, core.calls))
    core.manager.changed(None, save=False)
    w.refresh_states()
    await until(core, lambda: False, 0.3)
    check("…once", tested == ["s2"], tested)
    w.dst_row["select"].value = "b1"
    await until(core, lambda: w.dst_id == "b1", 2)
    enter(w.src_path, "~/run1")
    await until(core, lambda: w.paths == ["/users/me/run1"], 2)
    check("a source typed on the tab: in ITS home", w.paths == ["/users/me/run1"], w.paths)
    click(w.next)
    click(w.dst_browse)
    await until(core, lambda: w.dest_path == "/in/new", 2)
    check("Browse… of the bucket: its picker, starting in the endpoint's own folder; the first path returned", picks[-1] == ("b1", "/in", False) and w.dest_path == "/in/new", picks)
    w.dst_path.value = "in"
    await until(core, lambda: w.dest_path == "/in", 2)
    check("a path in a bucket is written as a path (in becomes /in)", w.dest_path == "/in" and w.dst_preview.text.endswith("run1  →  bucket:/in/run1"), w.dst_preview.text)
    click(w.next)
    check("the options of rclone: files at a time, a speed limit; no compression, no verify", shown(w.transfers) and shown(w.bwlimit) and not shown(w.compress) and not shown(w.verify))
    w.transfers.value = "99"
    check("files at a time: 1 to 64", not w.next.button.enabled and tip(w.next) == "files at a time: a number from 1 to 64 (or empty)", tip(w.next))
    w.transfers.value = "8"
    plans[("tab:daint", "b1")] = {"done": True, "steps": {"rclone": {"state": "ok", "text": "rclone 1.68.1 on daint; the sources hold 1.2 GiB in 37 files"}},
                                  "routes": {"rclone-cluster": {"ok": True, "runs_on": ["detached"]}, "rclone-here": {"ok": True, "runs_on": ["slurp"]}},
                                  "recommended": "rclone-cluster", "mover": "rclone", "total_bytes": 2 ** 30, "total_files": 37}
    click(w.next)
    ok = await until(core, lambda: w.plan.get("done") and w.route.value == "rclone-cluster", 3)
    check("both rclone routes for a tab and a bucket; on the cluster recommended and chosen", ok and list(w.route.options) == ["rclone-here", "rclone-cluster"]
          and w.route.options["rclone-cluster"] == "✓ rclone on the cluster  (recommended)", w.route.options)
    check("rclone on the cluster asks before the secrets go there, with what it means; Next waits for it", shown(w.secrets) and shown(w.secrets_warning)
          and w.secrets.text == "Send the secrets of bucket to daint for each run" and w.secrets_warning.text.startswith("⚠ rclone on daint needs the secrets of bucket")
          and not w.next.button.enabled and tip(w.next) == "agree to send the secrets of the endpoint to the cluster (or choose another route)", tip(w.next))
    w.route.value = "rclone-here"
    check("rclone on this machine: no secrets asked; it reaches the tab over slurp's SSH", not shown(w.secrets) and w.next.button.enabled
          and w.route_note.text.startswith("rclone copies on the machine slurp runs on and reaches daint over slurp's SSH session") and list(w.runs_on.options) == ["slurp"]
          and w.runs_on.options["slurp"].startswith("on slurp's machine ("), w.route_note.text)
    w.route.value = "rclone-cluster"
    w.secrets.value = True
    check("agreed: Next", w.next.button.enabled and w.route_note.text == "rclone copies on daint, between its files and the bucket: not through the machine slurp runs on.")
    click(w.next)
    summary = text_of(w.summary)
    check("the summary: where the secrets go, the options", "Secretsthe secrets of the endpoint go to daint for each run (deleted when it starts)" in summary
          and "Options8 files at a time" in summary, summary)
    click(w.add)
    await until(core, lambda: len(answers) == 2, 3)
    t = core.manager.transfers[-1]
    check("added: the tab named with its reference, the secrets agreed to for that tab", t.source["tab"] == {"destination": "daint", "name": "daint"}
          and t.dest == {"endpoint": "b1", "name": "bucket", "path": "/in"} and (t.route, t.runs_on, t.options, t.secrets_to) ==
          ("rclone-cluster", "detached", {"transfers": 8}, {"daint": ["b1"]}), vars(t))
  simulate(core, scenario)
