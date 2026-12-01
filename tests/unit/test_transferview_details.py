"""A transfer's own view as data (slurp/transferview.py, its second part), for both frontends: its state in big, in
sync?, the cards of its endpoints, what Run now waits for, where a click on a path leads and where a path opens, the
route's lines and your login, its buttons by its state, its progress, its check's routes, its runs and one run, the
texts of the login terminal's dialog"""
import os
import time

from slurp import transferview as TV
from slurp.transfer import model as M


def transfer(name="t", route="relay", runs_on="slurp", src="alps", dst="jedi", **fields):
  ref = lambda n: {"endpoint": f"tab:{n}", "name": n, "tab": {"destination": n, "name": n}}
  return M.Transfer(M.new_id(), name, {**ref(src), "paths": ["/data/run", "/data/{a,b}.txt"]}, {**ref(dst), "path": "/scratch/in"},
                    route=route, runs_on=runs_on, **fields)

def end(name, kind="tab", state="connected", words="", where="", is_tab=None):
  return {"name": name, "kind": kind, "where": where or name, "state": state, "words": words, "connected": state == "connected",
          "is_tab": kind in ("tab", "local") if is_tab is None else is_tab}

def text(parts, icon=lambda name: ""):
  return TV.plain(TV.with_icons(parts, icon))

def run(started, result="done", **more):
  return {"started": started, "ended": started + 65, "result": result, **more}


def test_the_state_in_big(check):
  icon = lambda name: {"running": "▶", "suspended": "‖"}.get(name, "") or "●" # (a frontend's: its own mark where it has none)
  t = transfer(state="running", progress={"percent": 41.6, "rate": 3 * 2 ** 20, "eta": 125})
  check("running: how far, how fast, how long", text(TV.status_parts(t), icon) == "▶ RUNNING  42 % · 3.0 MiB/s · 2 min left",
        text(TV.status_parts(t), icon))
  check("…in the state's style, the rest plain", TV.status_parts(t)[0] == ("running", "icon bold green") and TV.status_parts(t)[1] == ("RUNNING", "bold green")
        and TV.status_parts(t)[2][1] == "")
  t.progress = {"phase": "comparing"}
  check("…comparing: said, with the spinner", text(TV.status_parts(t, "⠋"), icon) == "▶ RUNNING  ⠋ comparing the files of both sides")
  for state, message, said in (("paused", "paused", "‖ PAUSED  Continue goes on where it stopped"),
                               ("paused", "paused (slurp ended)", "‖ PAUSED  Continue goes on where it stopped (paused (slurp ended))"),
                               ("new", "", "● NOT STARTED  Run now starts it"), ("new", "it no longer waits", "● NOT STARTED  it no longer waits"),
                               ("waiting", "waiting for jedi (not connected)", "● WAITING  waiting for jedi (not connected)"),
                               ("queued", "transfer job 12: pending", "● QUEUED  transfer job 12: pending"),
                               ("pausing", "pausing …", "‖ PAUSING  ⠋ pausing …"), ("starting", "", "▶ STARTING  ⠋")):
    t = transfer(state=state, message=message)
    check(f"{state} ({message or 'no message'})", text(TV.status_parts(t, "⠋"), icon) == said, text(TV.status_parts(t, "⠋"), icon))
  ended = time.time() - 30
  t = transfer(state="failed", message="rsync: connection refused", runs=[run(ended - 65, "failed")])
  check("ended: when its last run did, and why", text(TV.status_parts(t), icon) == f"● FAILED  {TV.when_text(ended)}: rsync: connection refused",
        text(TV.status_parts(t), icon))
  check("the border's colour by the state", (TV.STATUS_BORDER["running"], TV.STATUS_BORDER["done-errors"], TV.STATUS_BORDER["failed"],
                                             TV.STATUS_BORDER.get("interrupted", "grey")) == ("green", "orange", "red", "grey"))
  check("the head: its name, its state, why", text(TV.head_parts(t)) == "t  failed · rsync: connection refused"
        and TV.head_parts(t)[0] == ("t", "bold"), text(TV.head_parts(t)))


def test_in_sync(check):
  t = transfer()
  check("nothing known: in sync?", TV.sync_state(t)[0] == "unknown" and text(TV.sync_parts(t)).startswith("○ in sync?  not checked yet")
        and TV.sync_parts(t)[0][1] == "bold dim", TV.sync_parts(t))
  now = time.time()
  t.plan = {"done": True, "ended": now - 100, "remaining_bytes": 3 * 2 ** 20, "remaining_files": 1}
  check("a check that found something: not in sync, how much", text(TV.sync_parts(t)) ==
        f"● not in sync  as of the check ({TV.when_text(now - 100)}): 3.0 MiB in 1 file to copy", text(TV.sync_parts(t)))
  t.runs = [run(now - 90)]
  check("a run after it that ended well: in sync; the source may have changed since", text(TV.sync_parts(t)) ==
        f"● in sync  as of the last run ({TV.when_text(now - 25)}): it copied all there was; the source may have changed since", text(TV.sync_parts(t)))
  t.runs = [run(now - 90, "done-errors", error_count=3)]
  check("…with errors: not in sync, how many files", "could not copy 3 files (its errors)" in text(TV.sync_parts(t)) and TV.sync_state(t)[0] == "no")
  t.plan = {"done": True, "ended": now, "remaining_bytes": 0, "remaining_files": 0}
  check("a newer check with nothing left: in sync", text(TV.sync_parts(t)).startswith("● in sync  as of the check") and "nothing to copy" in text(TV.sync_parts(t)))
  t.plan = {"done": True, "ended": now, "remaining_bytes": 5, "error": "it broke"}
  check("a check that failed does not count", "the last run" in text(TV.sync_parts(t)))
  check("while it is checked: said", text(TV.sync_parts(t, True, "⠋")) == "⠋ checking …  what remains, both sides, the routes"
        and TV.sync_parts(t, True)[0][1] == "bold cyan")


def test_the_cards_and_what_run_now_waits_for(check):
  t = transfer()
  jedi = end("jedi", state="tab not open", words="its tab is not open")
  check("a card: the side, the endpoint's state, what it is and where", text(TV.card_parts(t, "dst", jedi)) ==
        "Destination  ✕ tab not open · its tab is not open\njedi (ssh (cluster tab)) · jedi\n", text(TV.card_parts(t, "dst", jedi)))
  check("…its paths, each with its index (the destination: -1)", TV.card_paths(t, "src") == [("/data/run", 0), ("/data/{a,b}.txt", 1)]
        and TV.card_paths(t, "dst") == [("/scratch/in", -1)])
  local = end("Local", "local", where="this machine")
  check("this machine: no place after its kind", text(TV.card_parts(t, "src", local)) == "Source  ● connected\nLocal (slurp's machine)\n",
        text(TV.card_parts(t, "src", local)))
  labels = {state: TV.card_button(t, end("x", state=state)) for state in ("connected", "connecting", "not connected", "failed", "needs you", "tab not open")}
  check("the button by the state: none while connected or connecting", labels == {"connected": None, "connecting": None, "not connected": "Connect",
        "failed": "Connect", "needs you": "Log in in its tab", "tab not open": "Open its tab"}, labels)
  check("…an endpoint not set up: Edit… (Globus: Log in); expired, needs consent: Log in",
        [TV.card_button(t, end("s", "s3", "not set up")), TV.card_button(t, end("g", "globus", "not set up")),
         TV.card_button(t, end("g", "globus", "expired")), TV.card_button(t, end("g", "globus", "needs consent"))] == ["Edit…", "Log in", "Log in", "Log in"])
  check("…none for this machine", TV.card_button(t, end("Local", "local", "not connected")) is None)
  g = transfer(route="globus", runs_on="globus")
  check("a Globus transfer: its tab need not be connected (said, no button)", TV.card_button(g, end("alps", state="not connected")) is None
        and "Globus moves it (the tab need not be connected)\n" in text(TV.card_parts(g, "src", end("alps", state="not connected"))))
  # ---- what Run now waits for
  ends = [end("alps"), end("jedi", state="not connected")]
  check("rsync: every end that is not connected", TV.waits_for(t, ends) == ["connect jedi"] and TV.waits_for(t, [end("alps"), end("jedi")]) == [])
  check("Globus: the login first", TV.waits_for(g, [end("a", "globus", "not connected"), end("b", "globus")], logged_in=False) == ["log in to Globus"])
  check("…then its collections; a tab is not waited for", TV.waits_for(g, [end("a", "globus", "expired"), end("b", "globus", "failed"), end("alps", state="not connected")])
        == ["log in to Globus again (a: expired)", "connect b"])
  r = transfer(route="rclone-cluster", runs_on="job")
  bucket = end("bucket", "s3", "not set up", "its keys are not in the keyring")
  check("rclone: an endpoint not set up says how; a tab; the agreement to send the secrets",
        TV.waits_for(r, [bucket, end("alps", state="not connected")], secrets_agreed=False) ==
        ["bucket: its keys are not in the keyring (Edit…)", "connect alps", "agree to send the secrets of the endpoint to the cluster (Edit…, Route)"],
        TV.waits_for(r, [bucket, end("alps", state="not connected")], secrets_agreed=False))
  check("…rclone here asks for no agreement", TV.waits_for(transfer(route="rclone-here"), [end("bucket", "s3"), end("alps")], secrets_agreed=False) == [])


def test_a_click_on_a_path(check, tmp_path):
  t = transfer()
  check("a tab's path: opened in its tab; braces: the first of its paths", TV.path_target(t, 0) == ("tab", "/data/run")
        and TV.path_target(t, 1) == ("tab", "/data/a.txt") and TV.path_target(t, -1) == ("tab", "/scratch/in"))
  check("no such path: nothing", TV.path_target(t, 7) is None)
  check("its tab is not open: said, with its name", TV.path_target(t, -1, tab_open=False) == ("closed", "jedi")
        and TV.tab_closed("jedi") == "the tab jedi is not open")
  check("an S3, SMB or WebDAV endpoint: its address, to copy", [TV.path_target(t, -1, "s3", {"bucket": "b"}), TV.path_target(t, 0, "smb", {"host": "h", "share": "s"}),
                                                                  TV.path_target(t, -1, "webdav", {"url": "https://dav.example/files/"})] ==
        [("copy", "s3://b/scratch/in"), ("copy", "//h/s/data/run"), ("copy", "https://dav.example/files/scratch/in")])
  check("a Globus collection: its folder in Globus's web app (a source: the folder it is in)", [TV.path_target(t, -1, "globus", {"collection": "c-1"}),
                                                                                              TV.path_target(t, 0, "globus", {"collection": "c-1"})] ==
        [("url", "https://app.globus.org/file-manager?origin_id=c-1&origin_path=/scratch/in"),
         ("url", "https://app.globus.org/file-manager?origin_id=c-1&origin_path=/data")])
  # ---- where a path opens (on this machine: the worker's part)
  folder = tmp_path / "run"
  folder.mkdir()
  (folder / "out.log").write_text("x\n")
  (folder / "data.bin").write_bytes(b"\x00\x01")
  shown = lambda path: not path.endswith(".bin")
  f = str(folder)
  check("a folder, a file that can be shown: itself", TV.path_place(f, shown) == ("path", f, "") and TV.path_place(f"{f}/out.log", shown) == ("path", f"{f}/out.log", ""))
  check("a file that cannot be shown: its folder, searched for it", TV.path_place(f"{f}/data.bin", shown) == ("dir", f, "data.bin"))
  check("a pattern: its folder, searched for it", TV.path_place(f"{f}/*.log", shown) == ("dir", f, "*.log"))
  check("a path that is not there (yet): the nearest folder that is", TV.path_place(f"{f}/new/deeper/", shown) == ("dir", f, ""))
  check("…said so; its own folder: nothing", TV.path_notice(f"{f}/new", f, "") == f"{f}/new: not there (yet): {f}"
        and TV.path_notice(f"{f}/*.log", f, "*.log") == f"{f}/*.log: its folder, searched for *.log" and TV.path_notice(f + "/", os.path.normpath(f), "") == "")


def test_the_route_and_your_login(check):
  t = transfer(route="rclone-cluster", runs_on="job", run={"job": "77", "task": "abc"}, secrets_to={"alps": ["s3-1"]})
  check("under the flow: the route, where it runs, its job; where its secrets go", TV.route_lines(t) ==
        [(f"{M.ROUTES['rclone-cluster']}, {M.RUNS_ON['job']}, job 77, task abc · not through the machine slurp runs on", "dim"),
         ("the secrets of the endpoint go to alps for each run (read and deleted when it starts)", "yellow")], TV.route_lines(t))
  check("a route without your login: no line, no buttons", TV.your_login(transfer(), None) == {"applies": False, "open": None, "line": None})
  check("…a transfer job runs without you", TV.your_login(transfer(route="direct-push", runs_on="job", options={"login": "you"}), None)["applies"] is False)
  push = transfer(route="direct-push", runs_on="detached", options={"login": "you"})
  check("not asked yet", TV.your_login(push, None) == {"applies": True, "open": None, "line": ("your login alps → jedi: asking …", "dim")}, TV.your_login(push, None))
  check("open: on which login node, until when", TV.your_login(push, ((True, "login03"), 1.0))["line"] ==
        ("your login alps → jedi: open on login03 (until 2h unused)", "green"), TV.your_login(push, ((True, "login03"), 1.0)))
  check("not open: what opens it", TV.your_login(push, ((False, ""), 1.0)) == {"applies": True, "open": False, "line":
        ("your login alps → jedi: not open · Establish connection (Run now does it first)", "yellow")})
  pull = transfer(route="direct-pull", runs_on="slurp", options={"login": "you"})
  check("a pull logs in the other way; not known: why", TV.your_login(pull, ((None, "alps is not connected"), 1.0))["line"] ==
        ("your login jedi → alps: not known (alps is not connected)", "dim"))
  key = transfer(route="direct-push", options={"login": "key"}, plan={"routes": {"direct-push": {"rrsync": True}}})
  flow = TV.flow_of(key, None, None)
  check("the flow of a transfer: how its direct route logs in, the key kept to its folder", "for rsync only in /scratch/in" in text(flow["login"])
        and flow["arrows"] == ["push · key"], flow)


def test_the_buttons_by_the_state(check):
  shown = lambda rules: sorted(name for name, rule in rules.items() if rule["shown"])
  always = ["copy", "delete", "edit", "recheck", "reload", "runs"]
  new = TV.buttons(transfer())
  check("not started: Run now; no Pause, Continue, Its job, Verify, login", shown(new) == sorted([*always, "run"]), shown(new))
  check("…Runs disabled before the first run, Check again enabled", not new["runs"]["enabled"] and new["recheck"]["enabled"] and new["run"]["enabled"])
  running = TV.buttons(transfer(state="running", run={"job": "12"}))
  check("running: Pause, Its job (its run has one); Check again waits for it", shown(running) == sorted([*always, "pause", "job"])
        and not running["recheck"]["enabled"] and running["recheck"]["tip"] == "a run is under way: after it", shown(running))
  check("waiting for its tabs: Pause (it no longer waits), no Run now", shown(TV.buttons(transfer(state="waiting"))) == sorted([*always, "pause"]))
  paused = TV.buttons(transfer(state="paused", runs=[run(1.0, "paused", job="11")]))
  check("paused: Continue and Run now, the job of its last run, its runs", shown(paused) == sorted([*always, "resume", "run", "job"]) and paused["runs"]["enabled"])
  waits = TV.buttons(transfer(route="rclone-here"), waits=["connect jedi", "log in to Globus"])
  check("Run now waits: disabled, its tooltip names what for; Verify too", not waits["run"]["enabled"]
        and waits["run"]["tip"] == "first connect jedi and log in to Globus" and waits["verify"]["shown"] and not waits["verify"]["enabled"], waits["run"])
  check("Verify: only rclone here; not while one goes on", TV.buttons(transfer(route="rclone-here"))["verify"] == {"shown": True, "enabled": True, "tip": TV.TIPS["verify"]}
        and not TV.buttons(transfer(route="rclone-here"), verifying=True)["verify"]["enabled"] and not new["verify"]["shown"])
  check("while it is checked: Check again says so", TV.buttons(transfer(), checking=True)["recheck"] == {"shown": True, "enabled": False, "tip": "checking …"})
  push = transfer(route="direct-push", options={"login": "you"})
  login = lambda known: TV.buttons(push, login=TV.your_login(push, known))
  check("your login: Establish connection until it is known to be open, then Disconnect",
        [(login(k)["login"]["shown"], login(k)["logout"]["shown"]) for k in (None, ((False, ""), 1), ((None, "why"), 1), ((True, "n"), 1))] ==
        [(True, False), (True, False), (True, False), (False, True)])
  check("the tooltips: without a key for the web, with the terminal's keys", TV.tip("pause") == "stop the run; Continue goes on"
        and TV.tip("pause", keys=True) == "stop the run; Continue goes on (p)" and TV.tip("copy", keys=True) == TV.tip("copy")
        and [TV.KEYS[n] for n in ("pause", "resume", "run", "edit", "reload")] == ["p", "c", "s", "e", "r"])
  check("its job: of the run under way, else of the last run that had one", TV.job_of(transfer(run={"job": "12"}, runs=[run(1.0, job="11")])) == "12"
        and TV.job_of(transfer(runs=[run(1.0, job="11"), run(2.0)])) == "11" and TV.job_of(transfer()) == "" and TV.job_of(transfer(), "9") == "9")
  check("…what it says when it cannot", (TV.job_tab_closed("12"), TV.job_not_connected("12", "alps"), TV.job_unknown("12", "alps")) ==
        ("job 12: its tab is not open", "job 12: connect alps first", "job 12 is not known to Slurm on alps (any more)"))


def test_progress_and_the_check(check):
  t = transfer(state="running", progress={"percent": 30.0, "bytes": 3 * 2 ** 30, "total": 10 * 2 ** 30, "rate": 2 ** 20, "transport": 2 ** 19,
                                           "eta": 7000, "files": 4, "files_total": 9, "errors": 2, "current": "run/out.h5"})
  percent, words = TV.progress_view(t)
  check("running: the bar, bytes of the total, the rate (the relay: also through slurp), the time left, files, errors", percent == 30.0 and text(words) ==
        "3.0 GiB of 10.0 GiB · 1.0 MiB/s (through slurp 512.0 KiB/s) · 1 h 56 min left · 4 files of 9 · 2 errors", text(words))
  check("…the file it copies now", TV.current_parts(t) == [("now: run/out.h5", "dim")])
  t.state = "paused"
  check("paused: as far as it got, without rate and time", text(TV.progress_view(t)[1]) == "3.0 GiB of 10.0 GiB · 4 files of 9 · 2 errors"
        and TV.current_parts(t) == [])
  done = transfer(state="done", progress={})
  check("done: the bar full, also when the run knew no total", TV.progress_view(done)[0] == 100.0 and text(TV.progress_view(done)[1]) == "0 Bytes")
  new = transfer(plan={"remaining_bytes": 2 ** 20, "remaining_files": 3})
  check("before a run: what the check found to copy", TV.progress_view(new) == (None, [("To copy: 1.0 MiB in 3 files (at the check)", "dim")]))
  check("nothing known: nothing", TV.progress_view(transfer()) == (None, []))
  now = time.time()
  c = transfer(state="running", progress={"phase": "comparing"}, run={"started": now - 200}, options={"checksum": True},
               plan={"total_bytes": 10 * 2 ** 30, "routes": {"relay": {"rate": 10 * 2 ** 30 / 60}}})
  said = text(TV.current_parts(c, "⠋", now))
  check("comparing with checksums: what it reads, for how long, about how long", said == "⠋ rsync compares the files of both sides by their contents "
        "(checksums): it reads all 10.0 GiB on both sides, also when nothing changed; for 3 min (about 60 s expected). Progress comes with the "
        "files it copies.", said)
  check("the rate over time, from the bytes of the history", TV.rates([[10, 0], [12, 400], [12, 500], [14, 300]]) == [(12, 200.0), (14, 0.0)])
  t.errors = [f"error {i}" for i in range(40)]
  t.log = [[now, f"event {i}"] for i in range(30)]
  check("the errors of the last run: its last 30; the log: the last 25 events", TV.errors_text(t).split("\n")[0] == "error 10"
        and len(TV.log_text(t).split("\n")) == 25 and TV.log_text(t).endswith("  event 29") and TV.errors_text(transfer()) == "")
  plan = {"steps": {"facts": {"state": "ok", "text": "both sides answer"}, "remaining": {"state": "running", "text": "counting"}}, "ended": now,
          "recommended": "direct-push", "routes": {"direct-push": {"ok": True, "rate": 50 * 2 ** 20, "estimate": [60, 200]},
                                                    "relay": {"ok": True}, "direct-pull": {"ok": False, "why": "no key", "keyable": True, "askable": True}}}
  routes = text(TV.routes_parts(plan)).split("\n")
  check("the routes of a check: the recommended one marked, its speed and estimate", routes[0] ==
        f" ● {M.ROUTES['direct-push']:28} ✓ {'50.0 MiB/s':>12}  60 s – 3 min  (recommended)", routes[0])
  check("…one that failed: why, which login could; one without a speed", routes[1] == f" ○ {M.ROUTES['direct-pull']:28} ✗ no key  (the temporary key or your login could)"
        and routes[2] == f" ○ {M.ROUTES['relay']:28} ✓ {'speed ?':>12}  no estimate", routes[1:])
  t.plan = plan
  said = text(TV.check_parts(t))
  check("the check: its steps, when, its routes", said.startswith(" ✓ both sides answer\n … counting\n") and f" checked {TV.when_text(now)}\n ● " in said, said)
  check("…while it is checked: the spinner on the step that runs, no 'checked'", " ⠋ counting\n" in text(TV.check_parts(t, True, "⠋"))
        and " checked " not in text(TV.check_parts(t, True, "⠋")))
  check("no check", TV.check_parts(transfer()) == [("no check", "dim")])


def test_its_runs(check):
  t = transfer("twice")
  check("never ran", TV.runs_label(t) == "never ran yet")
  first, second = 1_700_000_000.0, 1_700_003_600.0
  t.runs = [run(first, "failed", number=6, bytes=2 ** 20, files=3, rate=2 ** 14, route="relay", runs_on="slurp", message="it broke " * 20, host="login03"),
            run(second, "done", number=7, bytes=5 * 2 ** 20, total=5 * 2 ** 20, files=12, rate=2 ** 16, route="direct-push", runs_on="job", job="4711",
                folder="/scratch/.slurp/x", sources=["/data/run", "/data/a.txt"], dest="/scratch/in",
                options={"checksum": True, "login": "key", "bwlimit": 20},
                stats={"files": 14, "transferred": 0, "total_size": 5 * 2 ** 20, "sent": 1234},
                errors=["a: denied"], error_count=3, events=[[second, "run started (direct, transfer job)"], [second + 60, "done"]])]
  t.runs_total = 7
  label = TV.runs_label(t)
  check("the Runs field: how many, of the last ones how they ended, the last one", label ==
        f"ran 7 times (the last 2: 1 failed, 1 done) · last: {TV.when_text(second + 65)} done · show all …", label)
  check("over the list: its name, the same words, how a run opens (the frontend's hint)", text(TV.runs_title(t)) ==
        f"twice: {label.removesuffix(' · show all …')} · Enter or a click: the details of a run"
        and text(TV.runs_title(t, " · a click: the details of a run")).endswith("done · a click: the details of a run"), text(TV.runs_title(t)))
  rows = TV.run_rows(t)
  check("the list: the last run first, a cell per column", [r["n"] for r in rows] == ["7", "6"] and set(rows[0]) == {"key", *(k for k, _ in TV.RUN_COLUMNS)}
        and rows[0]["key"] == str(second), rows[0])
  check("…a run's cells", (rows[0]["started"], rows[0]["took"], rows[0]["result"], rows[0]["bytes"], rows[0]["files"], rows[0]["rate"], rows[0]["how"], rows[0]["where"])
        == (TV.stamp(second), "65 s", ("done", "green"), "5.0 MiB", "12", "64.0 KiB/s", "rsync · direct · transfer job", "job 4711"), rows[0])
  check("…the host where there is no job; a long message cut", rows[1]["where"] == "login03" and len(rows[1]["message"]) == 80 and rows[1]["result"] == ("failed", "bold red"))
  older = transfer(runs=[run(1.0), run(2.0)], runs_total=9)
  check("older records without a number: counted from the runs so far", [r["n"] for r in TV.run_rows(older)] == ["9", "8"])
  r = TV.run_of(t, second)
  check("one run, found by its start; gone: none", r is t.runs[1] and TV.run_of(t, 5.0) is None and TV.run_of(None, second) is None)
  check("its head", text(TV.run_head(t, r)) == "Run 7 of twice  done" and text(TV.run_head(t, t.runs[0])).startswith("Run 6 of twice  failed · it broke"))
  facts = TV.run_facts(r)
  check("its facts, in order", [label for label, _, _ in facts] == ["Started", "Ended", "Took", "Copied", "Route", "Ran on", "Its folder", "From", "Into", "Options"],
        [label for label, _, _ in facts])
  value = {label: value for label, value, _ in facts}
  check("…what it copied, where it ran, its options", value["Copied"] == "5.0 MiB of 5.0 MiB, 12 files, 64.0 KiB/s on average" and value["Ran on"] == "job 4711"
        and value["Route"] == f"{M.ROUTES['direct-push']}, {M.RUNS_ON['job']}" and value["From"] == "/data/run, /data/a.txt" and value["Into"] == "/scratch/in"
        and value["Options"] == "checksums, temporary key, at most 20 MB/s" and ("Its folder", "/scratch/.slurp/x", "dim") in facts, value)
  check("…a run without options: —", dict((label, v) for label, v, _ in TV.run_facts(t.runs[0]))["Options"] == "—"
        and "Its folder" not in [label for label, _, _ in TV.run_facts(t.runs[0])])
  check("rsync's statistics: those it said, sizes as sizes", TV.run_stats(r) == [("files and folders", "14"), ("files copied", "0"), ("total size", "5.0 MiB"),
                                                                                ("bytes sent", TV.human(1234))], TV.run_stats(r))
  check("…none", TV.run_stats(t.runs[0]) == [] and TV.NO_STATS == "none (it ended before rsync said them)")
  check("its errors: how many, those kept", TV.run_errors(r) == "3 errors, the first 1:\na: denied" and TV.run_errors(t.runs[0]) == "")
  check("its events", TV.run_events(r) == f"{TV.stamp(second)}  run started (direct, transfer job)\n{TV.stamp(second + 60)}  done" and TV.run_events(t.runs[0]) == "")


def test_the_login_terminals_texts(check):
  check("the dialog's title and note", TV.login_title("alps", "jedi") == "Log in from alps to jedi" and TV.login_note("alps", "jedi") ==
        "A terminal on alps (the login node slurp is connected to; rsync runs there too): it logs in to jedi. Answer what it asks; slurp keeps "
        "no password or code. The connection stays open there until 2h unused, or Disconnect.", TV.login_note("alps", "jedi"))
  check("its status: while it runs (the frontend's words), open, not", [TV.login_status(False, None), TV.login_status(False, None, "logging in"),
                                                                         TV.login_status(True, 0), TV.login_status(True, 255)] ==
        [(TV.LOGIN_RUNNING, "yellow"), ("logging in", "yellow"), ("✓ connected", "bold green"),
         ("✗ the login did not work (it ended with 255): Again, or Close", "bold red")])
  check("the event of a login that opened", TV.login_opened("alps", "jedi") == "your login to jedi opened on alps")
