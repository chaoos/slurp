"""The transfer wizard as data (slurp/transferwizard.py: what its steps offer, ask and refuse, for the terminal's
wizard and the web UI's): functions of plain values, no frontend. The ends and their variants (Globus only, rclone),
the sources and their counts, what goes where, the options, the check's steps and the routes' choices, how a direct
route logs in, where it runs, when a step is complete, the transfer built and its summary; the path picker's rules"""
from slurp import transferwizard as TW
from slurp.transfer import endpoints as E, model as M


def test_the_endpoints_offered_and_what_two_ends_make(check, tmp_path):
  rows = [("tab:jedi", "jedi", "tab", False, "needs login"), ("b1", "bucket", "s3", True, "lists 3 entries"),
          ("local", "Local", "local", True, "always"), ("tab:daint", "daint", "tab", True, "12 ms")]
  check("connected first, this machine before the others; what each is, why one is not connected",
        TW.endpoint_options(rows) == [("Local  (slurp's machine)", "local"), ("bucket  (S3)", "b1"), ("daint  (ssh (cluster tab))", "tab:daint"),
                                      ("jedi  (ssh (cluster tab): needs login)", "tab:jedi")], TW.endpoint_options(rows))
  check("the kinds as the engine names them", TW.KINDS == E.KINDS and TW.RCLONE_KINDS == E.RCLONE_KINDS)
  store = E.EndpointStore(str(tmp_path / "endpoints.json"))
  store.defs = [E.EndpointDef("g1", "coll", "globus", {"collection": "c-1"}), E.EndpointDef("b1", "bucket", "s3"), E.EndpointDef("w1", "dav", "webdav")]
  store.links = {"tab:daint": {"collection": "c-2"}}
  kinds = {"local": "local", "tab:daint": "tab", "tab:jedi": "tab", "g1": "globus", "b1": "s3", "w1": "webdav"}
  for a in kinds:
    for b in kinds:
      src, dst = ({"endpoint": a}, {"endpoint": b})
      mine = TW.variant(*((eid, kinds[eid], bool(store.links.get(eid))) for eid in (a, b)))
      theirs = {"globus_only": E.globus_only(store, src, dst), "globus_possible": E.globus_possible(store, src, dst),
                "rclone_pair": E.rclone_pair(store, src, dst), "rclone_routes": E.rclone_routes(store, src, dst)}
      check(f"{a} → {b}: as the engine says of its store", mine == theirs, (mine, theirs))
  check("the routes two tabs have; with both linked to a collection Globus too; a Globus endpoint: only Globus; a bucket: rclone's",
        TW.shown_routes(False, False, []) == ["same-fs", "direct-push", "direct-pull", "relay"]
        and TW.shown_routes(False, True, [])[-1] == "globus" and TW.shown_routes(True, True, []) == ["globus"]
        and TW.shown_routes(False, False, ["rclone-cluster", "rclone-here"]) == ["rclone-here", "rclone-cluster"])


def test_an_end_its_state_and_when_it_is_ready(check):
  check("no endpoint", TW.side_ready(None, "", "", "") == (False, "choose an endpoint"))
  check("a tab: open and connected", TW.side_ready("daint", "tab", "", "") == (True, "")
        and TW.side_ready("daint", "tab", "", "", ready=False) == (False, "connect daint first")
        and TW.side_ready("daint", "tab", "", "", tab_open=False, ready=False) == (False, "open the tab of daint"))
  check("an endpoint that is no tab: once its test passed; why not, and Connect where that helps",
        TW.side_ready("bucket", "s3", "connected", "lists 3 entries") == (True, "")
        and TW.side_ready("bucket", "s3", "not connected", "") == (False, "bucket: not connected (Connect)")
        and TW.side_ready("coll", "globus", "not set up", "log in to Globus") == (False, "coll: log in to Globus"))
  ok, why = TW.side_ready("daint", "tab", "", "", globus_only=True, linked=False, ready=False)
  check("a tab while only Globus moves the data: linked to a collection, it need not be connected",
        not ok and "not linked to a Globus collection (Endpoints → Globus link…)" in why
        and TW.side_ready("daint", "tab", "", "", globus_only=True, linked=True, tab_open=False, ready=False) == (True, ""), why)
  parts = TW.side_state_parts("tab", "connected", "12 ms")
  check("the state line: its mark, what it is, its state and why", parts == [("●", "green"), (" ssh (cluster tab): ", ""), ("connected (12 ms)", "green")], parts)
  check("…a tab for Globus: whether it is linked", TW.side_state_parts("tab", "not connected", "needs login", True, True, False)[-1]
        == ("  · Globus moves the data: it is not linked to a collection (Endpoints → Globus link…)", "yellow")
        and TW.side_state_parts("tab", "connected", "connected", True, True, True)[-1] == ("  · Globus moves the data: its linked collection", "cyan"))
  check("the button beside it", [TW.connect_label("tab", s) for s in ("connected", "not connected", "needs you", "connecting")] == [None, "Connect", None, None]
        and TW.connect_label("tab", "tab not open", tab_open=False) is None and TW.connect_label("tab", "not connected", tab_open=False) is None
        and [TW.connect_label("s3", s) for s in ("not set up", "not connected", "failed", "connected", "connecting")] == ["Edit…", "Connect", "Connect", None, None]
        and [TW.connect_label("globus", s) for s in ("not set up", "expired", "needs consent", "failed")] == ["Log in", "Log in", "Log in", "Connect"])
  check("a path typed: a tab's home, a collection's, a bucket's root",
        TW.expand("tab", " ~/x ", "/home/me") == "/home/me/x" and TW.expand("tab", "data/../run", "/home/me") == "/home/me/run"
        and TW.expand("local", "x", "") == "/x" and TW.expand("globus", "~/x", "") == "/~/x" and TW.expand("globus", "~", "") == "/~/"
        and TW.expand("globus", "/p", "") == "/p" and TW.expand("s3", "in", "") == "/in" and TW.expand("webdav", "//in/x", "") == "/in/x")
  t = M.Transfer("a1", "t", {"endpoint": "tab:daint", "paths": ["/a", "/b"]}, {"endpoint": "local", "path": "/y"})
  check("editing: an end as the transfer has it", TW.unchanged(t, "src", "tab:daint", ["/a", "/b"], "") and TW.unchanged(t, "dst", "local", [], "/y")
        and not TW.unchanged(t, "src", "tab:daint", ["/a"], "") and not TW.unchanged(t, "dst", "tab:daint", [], "/y")
        and not TW.unchanged(None, "src", "tab:daint", ["/a", "/b"], ""))
  check("…what is said of one that is not connected", TW.offline_note("src").strip().startswith("the sources can be changed once")
        and "the destination can" in TW.offline_note("dst"))


def test_the_sources_their_counts_and_what_goes_where(check):
  check("a source typed: one path; braces: how many; too many: refused", TW.typed_source("/d/run") == (1, "")
        and TW.typed_source("/d/run_{1..3}") == (3, "/d/run_{1..3}: 3 paths (its braces expanded)")
        and TW.typed_source("/d/{1..200}/{1..200}")[0] is None and "at most 10,000" in TW.typed_source("/d/{1..200}/{1..200}")[1])
  wanted = ["/d/a", "/d/r{1..3}", "/d/*.h5"]
  expanded, flat = TW.count_paths(wanted)
  check("counted together: every path once", flat == ["/d/a", "/d/r1", "/d/r2", "/d/r3", "/d/*.h5"], flat)
  one = {"bytes": 4, "files": 2, "dirs": 1, "links": 0}
  found = {"/d/a": dict(one), "/d/r1": dict(one), "/d/r2": None, "/d/r3": dict(one, links=1), "/d/*.h5": None}
  counts = TW.merge_counts(wanted, expanded, found)
  check("braces: the sum of those there, and how many are", counts["/d/r{1..3}"] == {"bytes": 8, "files": 4, "dirs": 2, "links": 1, "paths": 2, "of": 3}
        and counts["/d/a"] == one and counts["/d/*.h5"] is None, counts)
  check("a count that failed", TW.merge_counts(wanted, expanded, None) == dict.fromkeys(wanted, "failed"))
  check("what one holds", TW.count_words({"bytes": 500000, "files": 2, "dirs": 2, "links": 0}) == "488.3 KiB · 2 files · 2 folders"
        and TW.count_words({"bytes": 5, "files": 1, "dirs": 0, "links": 0}) == "5 Bytes · 1 file"
        and TW.count_words({"bytes": 5, "files": 1, "dirs": 1, "links": 3}) == "5 Bytes · 1 file · 3 links"
        and TW.count_words({"bytes": 4, "files": 2, "dirs": 0, "links": 0, "matches": 2}) == "2 matches · 4 Bytes · 2 files",
        TW.count_words({"bytes": 500000, "files": 2, "dirs": 2, "links": 0}))
  rows, total = TW.source_rows(wanted, counts)
  check("the list: each with what it holds; a pattern that matches nothing; in all",
        [(r["text"], r["style"]) for r in rows] == [("4 Bytes · 2 files · 1 folder", "cyan"), ("2 of 3 paths there · 8 Bytes · 4 files · 2 folders · 1 link", "cyan"),
                                                    ("nothing matches", "red")] and total == ("12 Bytes · 6 files · 3 folders · 1 link", "bold cyan"), (rows, total))
  rows, total = TW.source_rows(["/d/a", "/d/b", "/d/r{1,2}"], {"/d/a": "counting", "/d/b": None, "/d/r{1,2}": "failed"})
  check("…while one is counted: so far; not there; none of its paths", [r["text"] for r in rows] == ["counting …", "not there", "not counted"]
        and rows[0]["counting"] and total == ("0 Bytes · 0 files so far", "dim")
        and TW.source_rows(["/d/r{1,2}"], {"/d/r{1,2}": None})[0][0]["text"] == "none of its paths is there", (rows, total))
  check("one source, counted: no total", TW.source_rows(["/d/a"], {"/d/a": one})[1] is None)
  check("not counted here: a tab that is not connected, a Globus collection, a bucket",
        [TW.source_rows(["/x"], {}, False, g, r)[0][0]["text"] for g, r in ((False, False), (True, False), (False, True))] ==
        ["not counted", "not counted here (Globus looks at it when it runs)", "counted at the check (Route)"])
  lines = TW.preview_lines(["/d/run42/", "/d/*.h5", "/d/r{1..3}"], "/scratch/in/", "daint")
  check("what goes where", lines == ["What goes where:", "  run42  →  daint:/scratch/in/run42", "  *.h5 (each match)  →  daint:/scratch/in/",
                                     "  r{1..3} (each of its 3 paths)  →  daint:/scratch/in/"], lines)
  check("…the first six; nothing while something is missing", TW.preview_lines([f"/d/{i}" for i in range(8)], "/in", "x")[-1] == "  …"
        and len(TW.preview_lines([f"/d/{i}" for i in range(8)], "/in", "x")) == 8 and TW.preview_lines([], "/in", "x") == []
        and TW.preview_lines(["/a"], "", "x") == [] and TW.preview_lines(["/a"], "/in", None) == [])


def test_the_options(check):
  check("files at a time: 1 to 64, or empty", TW.options_ok("", "") == (True, "") and TW.options_ok(" 8 ", "")[0]
        and [TW.options_ok(n, "")[0] for n in ("0", "65", "x", "-1", "1.5")] == [False] * 5 and "files at a time" in TW.options_ok("0", "")[1])
  check("the speed limit: a number of MB/s", TW.options_ok("", "12.5")[0] and [TW.options_ok("", b)[0] for b in ("fast", "0", "-3", "nan", "inf")] == [False] * 5
        and TW.options_ok("", "fast")[1] == "the speed limit: a number of MB/s (or empty)")
  check("which options the ends have", TW.options_shown(False, False, False) == {"verify": False, "compress": True, "transfers": False, "bwlimit": True}
        and TW.options_shown(True, True, False) == {"verify": True, "compress": False, "transfers": False, "bwlimit": False}
        and TW.options_shown(False, False, True) == {"verify": False, "compress": False, "transfers": True, "bwlimit": True})
  check("what is kept: only what is set; compression only on the relay", TW.options_of("relay", "slurp", "own", True, True, " 5 ") ==
        {"checksum": True, "compress": True, "bwlimit": "5"} and TW.options_of("direct-push", "detached", "key", compress=True) == {"login": "key"}
        and TW.options_of("relay", "slurp", "key") == {})
  check("…Globus: no speed limit, verify off is kept; rclone: files at a time", TW.options_of("globus", "globus", "own", bwlimit="5", verify=False) == {"no_verify": True}
        and TW.options_of("globus", "globus", "own") == {} and TW.options_of("rclone-here", "slurp", "own", transfers="8") == {"transfers": 8}
        and TW.options_of("relay", "slurp", "own", transfers="8") == {})
  check("…a transfer job: its partition, time limit, account, resubmit", TW.options_of("same-fs", "job", "own", partition=" xfer ", time="1:00:00", account="", resubmit=True)
        == {"partition": "xfer", "time": "1:00:00", "resubmit": True} and "time" not in TW.options_of("same-fs", "detached", "own", time="1:00:00"))
  plan = {"routes": {"relay": {"ok": True, "rate": 2 ** 20, "estimate": [80, 160]}}, "remaining_bytes": 100 * 2 ** 20, "remaining_files": 2, "total_bytes": 200 * 2 ** 20}
  check("the estimate in words", TW.estimate_words(plan, "relay") == "about 80 s – 2 min for 100.0 MiB in 2 files", TW.estimate_words(plan, "relay"))
  check("…with checksums, as a job; none before the check", "with checksums: all of it read on both sides" in TW.estimate_words(plan, "relay", True)
        and TW.estimate_words(plan, "relay", False, "job").endswith(", plus the time in the queue") and TW.estimate_words({}, "relay") == ""
        and TW.estimate_words(plan, None) == "")
  note = TW.checksum_note(plan, "relay", True)
  check("the checksum note", note.startswith("Each run reads all 200.0 MiB on both sides to compare them (about 3 min)") and TW.checksum_note(plan, "relay", False) == ""
        and TW.checksum_note({}, None, True).startswith("Each run reads all 0 Bytes on both sides to compare them, even"), note)


def test_the_check_and_the_routes(check):
  plan = {"steps": {"facts": {"state": "ok", "text": "rsync 3.2.7 on a, 3.1.3 on b"}, "relay": {"state": "running", "text": "the relay through slurp: its speed"},
                    "remaining": {"state": "running", "text": "what remains to copy (an rsync dry run)"}},
          "routes": {"same-fs": {"ok": False, "why": "not the same filesystem"},
                     "direct-push": {"ok": False, "why": "permission denied", "keyable": True, "askable": True},
                     "relay": {"ok": True, "rate": 250 * 2 ** 20, "estimate": [600, 1200]}}, "recommended": "relay"}
  parts = TW.check_parts(plan, True, (), "⠋")
  check("the general steps as they come, the routes' own left to their choices; the spinner on the one that runs",
        "".join(t for t, _ in parts) == " ✓ rsync 3.2.7 on a, 3.1.3 on b\n ⠋ what remains to copy (an rsync dry run)\n", parts)
  check("before the first step", TW.check_parts({"steps": {}, "routes": {}}, True, (), "⠋") == [(" ⠋ starting the check …", "yellow")])
  check("editing with an end that is not connected: not checked again", TW.check_parts(plan, False, ["daint", "jedi"])[-1][0].startswith(
        " ⓘ Not checked again: daint and jedi are not connected.") and " daint is not connected" in TW.check_parts(plan, False, ["daint"])[-1][0])
  check("nothing to copy", TW.check_parts({"done": True, "remaining_bytes": 0}, False)[-1] ==
        (" Nothing to copy: the destination has all of it already (a run would only compare).\n", "green"))
  check("a check's error and its warnings", [s for _, s in TW.check_parts({"error": "the tab is not open", "warnings": ["little room"]})] == ["red", "yellow"])
  labels = {r: TW.route_label(r, plan, True, "⠋") for r in ("same-fs", "direct-push", "direct-pull", "relay")}
  check("a route's choice: passed with its speed and estimate, recommended", labels["relay"] == ("✓ relay through slurp  250.0 MiB/s  10 min – 20 min  (recommended)", "ok"), labels["relay"])
  check("…only with the key or your login; failed and why; being checked; not checked",
        labels["direct-push"] == ("! direct (source pushes): logs in only with the temporary key or your login (below) · permission denied", "warn")
        and labels["same-fs"] == ("✗ same filesystem: not the same filesystem", "bad")
        and labels["direct-pull"] == ("⠋ direct (destination pulls): checking …", "checking")
        and TW.route_label("direct-pull", plan) == ("· direct (destination pulls): not checked", "unchecked"), labels)
  every = list(TW.ROUTE_ORDER)
  check("the route chosen while none is: the recommended one once the check is done; editing: the transfer's own, also before",
        TW.route_wanted(plan, None, every) is None and TW.route_wanted(dict(plan, done=True), None, every) == "relay"
        and TW.route_wanted(plan, "same-fs", every) == "same-fs" and TW.route_wanted(dict(plan, done=True), "same-fs", every) == "same-fs"
        and TW.route_wanted(dict(plan, done=True), "globus", ["relay"]) == "relay" and TW.route_wanted(dict(plan, done=True, recommended=None), None, every) is None)
  check("what a plan is made for: the ends and their paths", TW.check_key("a", ["/x"], "b", "/y") == ("a", ("/x",), "b", "/y"))


def test_how_a_direct_route_logs_in_and_where_it_runs(check):
  src, dst = TW.end("daint", "tab", "daint", True), TW.end("jedi", "tab", "jedi", True)
  check("who runs rsync", TW.login_names("direct-push", src, dst) == ("daint", "jedi") and TW.login_names("direct-pull", src, dst) == ("jedi", "daint")
        and TW.login_names("direct-push", TW.end("daint", "tab"), dst) == ("?", "jedi"))
  c = TW.login_choices("direct-push", {}, "daint", "jedi")
  check("not checked: by itself; every way can be chosen", c["default"] == "own" and all(c["can"].values())
        and c["labels"]["own"] == "daint logs in to jedi by itself (its own keys or settings)" and "slurp makes it on daint; jedi allows it" in c["labels"]["key"])
  c = TW.login_choices("direct-push", {"ok": False, "why": "permission denied", "keyable": True, "askable": True}, "daint", "jedi")
  check("it did not log in by itself: said, the key is the choice (your login where only it can)", c["labels"]["own"].endswith("  ✗ permission denied")
        and c["default"] == "key" and TW.login_choices("direct-push", {"ok": False, "askable": True}, "a", "b")["default"] == "you"
        and all(c["can"].values()), c)
  check("the login the check succeeded with; editing: the transfer's own", TW.login_choices("direct-push", {"ok": True, "login": "you"}, "a", "b")["default"] == "you"
        and TW.login_choices("direct-push", {"ok": True}, "a", "b", "key")["default"] == "key")
  s = TW.login_choices("direct-push", {"ok": False, "keyable": True}, "a", "b", "you", strict=True)
  check("strict: only what the check found possible", s["can"] == {"own": False, "key": True, "you": False} and s["default"] == "key", s)
  key = TW.login_warning("direct-push", "key", {"rrsync": True}, "daint", "jedi", "/scratch/in")
  check("the temporary key: what it means; kept to a folder with rrsync, said without it", key.startswith("⚠ slurp makes a key pair on daint")
        and "With rrsync on jedi, the key may only write to /scratch/in" in key
        and "may only read in /d" in TW.login_warning("direct-pull", "key", {"rrsync": True}, "daint", "jedi", "/d")
        and "⚠ jedi has no rrsync" in TW.login_warning("direct-push", "key", {"rrsync": False}, "daint", "jedi")
        and "rrsync" not in TW.login_warning("direct-push", "key", {}, "daint", "jedi"), key)
  check("your login: what it means; by itself: nothing", TW.login_warning("direct-push", "you", {}, "daint", "jedi").startswith(
        "You answer what jedi asks in a terminal on daint") and "until 2h unused" in TW.login_warning("direct-push", "you", {}, "daint", "jedi")
        and TW.login_warning("direct-push", "own", {}, "daint", "jedi") == "")
  check("…is it open", TW.login_open_parts({"ok": True, "login": "you"}) == ("✓ open (the check logged in through it)", "green")
        and TW.login_open_parts({"ok": True})[1] == "yellow")
  check("where it runs: the relay in slurp, Globus at Globus, else detached, a job where the site has a transfer partition (the choice)",
        TW.runs_choices("relay", {}, "own", True) == (["slurp"], "slurp") and TW.runs_choices("globus", {}, "own", True) == (["globus"], "globus")
        and TW.runs_choices("same-fs", {}, "own", False) == (["detached"], "detached") and TW.runs_choices("same-fs", {}, "own", True) == (["detached", "job"], "job"))
  check("…what the check found replaces it; your login: no job; the one chosen stays", TW.runs_choices("rclone-cluster", {"runs_on": ["job"]}, "own", False) == (["job"], "job")
        and TW.runs_choices("direct-push", {}, "you", True) == (["detached"], "detached")
        and TW.runs_choices("direct-push", {"runs_on": ["job"]}, "you", True) == (["detached"], "detached")
        and TW.runs_choices("same-fs", {}, "own", True, current="detached") == (["detached", "job"], "detached"))
  check("…editing: the transfer's own stays a choice where its tab is not there to say",
        TW.runs_choices("same-fs", {}, "own", False, "same-fs", "job") == (["detached", "job"], "job")
        and TW.runs_choices("relay", {}, "own", False, "same-fs", "job") == (["slurp"], "slurp")
        and TW.runs_choices("rclone-cluster", {"runs_on": ["detached"]}, "own", False, "rclone-cluster", "job") == (["detached"], "detached"))
  check("their labels", TW.runs_label("slurp", "relay").startswith("in slurp (") and TW.runs_label("slurp", "rclone-here").startswith("on slurp's machine (")
        and TW.runs_label("job", "same-fs") == "as a transfer job (Slurm; goes on without slurp)" and TW.runs_label("globus", "globus").startswith("at Globus"))
  local, bucket = TW.end("Local", "local", "Local", False), TW.end("bucket", "s3")
  check("a sentence about the route", TW.route_note("relay", "own", src, dst).startswith("The bytes pass through the machine slurp runs on")
        and TW.route_note("relay", "own", local, dst).startswith("One end is the machine slurp runs on")
        and TW.route_note("direct-pull", "key", src, dst) == "rsync runs on jedi and logs in to the other cluster (with a temporary key)."
        and TW.route_note("same-fs", "own", src, dst) == "Both see the same filesystem: rsync runs on daint, no network."
        and TW.route_note("globus", "own", src, dst).startswith("Globus moves the data from daint to jedi itself")
        and TW.route_note("rclone-here", "own", local, bucket).startswith("rclone copies on the machine slurp runs on: the data passes it")
        and TW.route_note("rclone-here", "own", bucket, src).startswith("rclone copies on the machine slurp runs on and reaches daint over slurp's SSH session")
        and TW.route_note("rclone-cluster", "own", bucket, src) == "rclone copies on daint, between its files and the bucket: not through the machine slurp runs on."
        and TW.route_note(None, "own", src, dst) == "")
  check("whose cluster runs it", TW.job_side("direct-pull", src) == "dst" and TW.job_side("direct-push", src) == "src" and TW.job_side("rclone-cluster", bucket) == "dst"
        and TW.job_side("rclone-cluster", src) == "src" and TW.job_side("same-fs", src) == "src")
  label, warning = TW.secrets_texts("rclone-cluster", bucket, src)
  check("rclone on the cluster: the secrets go there, asked", label == "Send the secrets of bucket to daint for each run"
        and warning.startswith("⚠ rclone on daint needs the secrets of bucket") and TW.secrets_texts("rclone-here", bucket, src) is None, (label, warning))
  check("the job test and the node check: what each is for", TW.job_test_key("same-fs", "job", " xfer ", "1:00", "") == ("same-fs", "xfer", "1:00", "")
        and TW.job_test_key("same-fs", "detached", "xfer", "1:00", "") is None and TW.job_test_key(None, "job", "", "", "") is None
        and TW.node_check_key("direct-push", "job", {"ok": True}, "xfer", " a ") == ("direct-push", "xfer", "a")
        and TW.node_check_key("direct-push", "job", {}, "xfer", "") is None and TW.node_check_key("same-fs", "job", {"ok": True}, "xfer", "") is None
        and TW.node_check_key("rclone-cluster", "detached", {"ok": True}, "xfer", "") is None)
  check("…their results", TW.job_test_parts(True, "to start at 12:00 on nid1") == ("✓ sbatch --test-only: to start at 12:00 on nid1", "green")
        and TW.job_test_parts(False, "Invalid account") == ("✗ sbatch --test-only: Invalid account", "red") and TW.job_test_parts(None, "") == ("", "")
        and TW.job_test_parts("running", TW.JOB_TESTING, "⠋") == ("⠋ testing the job script (sbatch --test-only) …", "yellow")
        and TW.node_check_parts(("direct-push", "xfer", ""), None, "no node of xfer was free") == ("ⓘ no node of xfer was free", "dim")
        and TW.node_check_parts(("rclone-cluster", "", ""), None, "") == ("ⓘ no partition: rclone is not checked on a node of it", "dim")
        and TW.node_check_parts(None, None, "") == ("", "") and TW.node_checking("direct-push", "xfer") == "checking the login from a node of xfer (srun) …")


def test_when_the_steps_are_complete(check):
  ok = (True, "")
  check("the source: its end, then a path", TW.source_ok((False, "connect daint first"), ["/a"]) == (False, "connect daint first")
        and TW.source_ok(ok, []) == (False, "add what to copy") and TW.source_ok(ok, ["/a"]) == ok)
  check("the destination: its end, then the folder", TW.dest_ok(ok, " ") == (False, "the destination folder") and TW.dest_ok(ok, "/in") == ok
        and TW.dest_ok((False, "open the tab of jedi"), "/in")[1] == "open the tab of jedi")
  how = dict(route="same-fs", info={}, login="own", runs_on="detached", secrets=False, time="24:00:00", account="")
  check("the route: one that did not pass will do", TW.how_ok(**how) == ok and TW.how_ok(**dict(how, info={"ok": False, "why": "no"})) == ok)
  check("…your login cannot be a job's", TW.how_ok(**dict(how, route="direct-push", login="you", runs_on="job"))[1] == "a transfer job cannot use your login (it runs without you)")
  check("…rclone on the cluster: the secrets agreed to", "agree to send the secrets" in TW.how_ok(**dict(how, route="rclone-cluster"))[1]
        and TW.how_ok(**dict(how, route="rclone-cluster", secrets=True)) == ok)
  check("…where it runs; a job: its time limit, an account where you have some", TW.how_ok(**dict(how, runs_on=None))[1] == "where it runs"
        and TW.how_ok(**dict(how, runs_on="job", time=" "))[1] == "the time limit of the job"
        and TW.how_ok(**dict(how, runs_on="job"), client_name="daint", client_accounts=["a", "b"])[1] == "the account of the job (one of yours on daint)"
        and TW.how_ok(**dict(how, runs_on="job", account="a"), client_name="daint", client_accounts=["a", "b"]) == ok
        and TW.how_ok(**dict(how, runs_on="job"), client_name="daint", client_accounts=[]) == ok and TW.how_ok(**dict(how, runs_on="job")) == ok
        and TW.how_ok(**dict(how, route=None))[0] is False)
  check("…a refused job test or node check does not hold it up (Run now checks again)",
        TW.how_ok(**dict(how, runs_on="job"), job_test=(False, "Invalid account"), node_check=("xfer", False, "no login from a node")) == ok)
  check("…strict: they do, and a route that did not pass", TW.how_ok(**dict(how, runs_on="job", info={"ok": True}), job_test=(False, "Invalid account"), strict=True)[1] == "sbatch --test-only: Invalid account"
        and TW.how_ok(**dict(how, runs_on="job", info={"ok": True}), node_check=("xfer", "running", ""), strict=True)[1] == "checking the login from a node of xfer"
        and TW.how_ok(**dict(how, info={"ok": False}), strict=True)[1] == "this route did not pass the check"
        and TW.how_ok(**dict(how, info={"ok": False, "keyable": True}), strict=True)[1] == "choose how it logs in: the temporary key")
  oks = [ok, (False, "the destination folder"), ok, (False, TW.NO_ROUTE)]
  check("a step can be gone to when those before it are complete; editing: every step", [TW.reachable(i, 0, False, oks) for i in range(5)] == [True, True, False, False, False]
        and all(TW.reachable(i, 0, True, oks) for i in range(5)) and TW.reachable(3, 3, False, oks))
  check("what is missing", TW.incomplete(oks) == "2 Destination: the destination folder" and TW.incomplete([ok] * 4) == ""
        and TW.incomplete([ok, ok, ok, (False, TW.NO_ROUTE)]).startswith("4 Route: choose a route"))
  check("a step's tooltip", TW.step_tip(0, 0, True, oks) is None and TW.step_tip(1, 0, True, oks) == "go to this step"
        and TW.step_tip(3, 0, False, oks) == "first: the destination folder" and TW.step_tip(1, 0, False, [(False, "")]) == "first: the steps before")


def test_the_transfer_built_and_its_summary(check):
  tab = {"destination": "daint", "name": "daint", "ssh": {"host": "daint"}}
  source = TW.end_ref("tab:daint", "daint", "tab", tab, paths=["/d/run42", "/d/more"])
  dest = TW.end_ref("local", "Local", "local", path="/in")
  check("an end as a transfer names it: a tab with its reference, this machine, an endpoint; a tab that is not open: without",
        source == {"endpoint": "tab:daint", "name": "daint", "paths": ["/d/run42", "/d/more"], "tab": tab}
        and dest == {"endpoint": "local", "name": "Local", "path": "/in", "tab": {"destination": None, "name": "Local"}}
        and TW.end_ref("b1", "bucket", "s3", path="/in") == {"endpoint": "b1", "name": "bucket", "path": "/in"}
        and "tab" not in TW.end_ref("tab:jedi", "jedi", "tab", None, path="/in"))
  t = TW.draft("ab12", source, dest)
  check("a draft: its id, a name of its ends, nothing chosen yet", (t.id, t.name, t.route, t.options) == ("ab12", "run42 +1 daint → Local", "relay", {})
        and TW.validate(t) == "", (t.name, t.route))
  check("…with the route chosen and how it logs in (the check tries that login)", TW.draft("ab12", source, dest, None, "direct-push", "key").options == {"login": "key"}
        and TW.draft("ab12", source, dest, None, "direct-push", "own").options == {} and TW.draft("ab12", source, dest, None, "relay", "key").options == {})
  old = M.Transfer("zz99", "mine", source, dest, route="same-fs", runs=[{"result": "done"}], state="paused", secrets_to={"daint": ["b1"]})
  e = TW.draft("zz99", source, dest, old)
  check("editing: its name, its runs and its state stay", (e.name, e.runs, e.state, e.secrets_to) == ("mine", old.runs, "paused", {"daint": ["b1"]}))
  plan = {"done": True, "routes": {"same-fs": {"ok": True, "rate": 2 ** 20, "estimate": [80, 160]}}, "remaining_bytes": 2 ** 20, "remaining_files": 2,
          "total_bytes": 2 ** 21, "warnings": ["little room on the destination"], "globus": {"text": "large: consider Globus", "strong": False}}
  t = TW.build(TW.draft("ab12", source, dest), "  ", "same-fs", "job", TW.options_of("same-fs", "job", "own", True, partition="xfer", time="1:00:00"), plan, False)
  check("built: the default name for an empty one, the route, where it runs, the options, the plan (a copy)", (t.name, t.route, t.runs_on) == ("run42 +1 daint → Local", "same-fs", "job")
        and t.options == {"checksum": True, "partition": "xfer", "time": "1:00:00", "resubmit": True} and t.plan == plan and t.plan is not plan
        and t.secrets_to == {} and TW.validate(t) == "", t.options)
  rows, tail = TW.summary(t, plan, "daint", "Local", "daint", "daint", {})
  said = {label: value for label, value, _ in rows}
  check("the summary's rows", list(said) == ["From", "To", "Moves", "Route", "Estimate", "Runs", "Options"]
        and said["From"] == "daint  /d/run42, /d/more" and said["To"] == "Local  /in" and said["Moves"] == "1.0 MiB in 2 files (of 2.0 MiB)"
        and said["Route"] == "same filesystem, as a transfer job (xfer, 1:00:00, then the next one)"
        and said["Estimate"].endswith("(plus the time it waits in the queue) (with checksums: all of it is read on both sides)")
        and said["Runs"] == TW.RUNS_LINE and said["Options"] == "checksums", said)
  text = "".join(t for t, _ in tail)
  check("…then what happens if slurp closes, the check's warnings, what a run never does, the Globus hint",
        text.startswith("\nIf slurp closes: It runs as a Slurm job on daint") and "⚠ little room on the destination\n" in text
        and "did not pass" not in text and TW.NOTHING_DELETED in text and text.endswith("ⓘ large: consider Globus"), text)
  bucket = TW.end_ref("b1", "bucket", "s3", path="/in")
  r = TW.build(TW.draft("ab13", source, bucket), "to the bucket", "rclone-cluster", "detached", {"transfers": 8, "bwlimit": "5"}, {}, True)
  rows, tail = TW.summary(r, {}, "daint", "bucket", "daint", "?", {})
  said = {label: (value, style) for label, value, style in rows}
  check("rclone on the cluster: where the secrets go; no estimate; a route that is not checked: said",
        r.secrets_to == {"daint": ["b1"]} and said["Secrets"] == ("the secrets of the endpoint go to daint for each run (deleted when it starts)", "yellow")
        and said["Estimate"][0] == "?" and said["Options"][0] == "8 files at a time, at most 5 MB/s" and "Moves" not in said
        and ("⚠ rclone on the cluster did not pass the check (its check is not done): Run now checks again first, and runs only if it passes.\n", "bold yellow") in tail, (said, tail))
  check("…not agreed: none go", TW.secrets_to("rclone-cluster", False, source, bucket) == {} and TW.secrets_to("rclone-here", True, source, bucket) == {}
        and TW.secrets_to("rclone-cluster", True, bucket, source) == {"daint": ["b1"]})
  d = TW.build(TW.draft("ab14", source, source | {"path": "/in"}), "x", "direct-push", "detached", {"login": "key"},
               {"routes": {"direct-push": {"ok": False, "keyable": True, "why": "permission denied"}}}, False)
  rows, tail = TW.summary(d, d.plan, "daint", "daint", "daint", "daint", {"login_node_limits": "30 minutes of CPU time"})
  said = {label: (value, style) for label, value, style in rows}
  check("a direct route: who logs in and how; the key where only the key can: it passed; the site's note on its login nodes",
        said["Login"] == ("daint logs in with a temporary key", "yellow") and not any("did not pass" in t for t, _ in tail)
        and any("Note: 30 minutes of CPU time" in t for t, _ in tail) and TW.route_passed({"ok": False, "askable": True}, "you")
        and not TW.route_passed({"ok": False, "askable": True}, "key"), (said, tail))
  g = TW.build(TW.draft("ab15", source, dest), "x", "globus", "globus", {}, {}, False)
  check("Globus: its own estimate", dict((label, v) for label, v, _ in TW.summary(g, {}, "a", "b")[0])["Estimate"] == "Globus says how far it is as it runs")


def test_the_path_picker(check):
  from slurp.ui.screens import transfers as T
  check("the script that makes a folder is the terminal's", TW.MAKE_FOLDER == T.MAKE_FOLDER)
  check("its title", TW.pick_title("daint", True) == "Choose what to copy from daint" and TW.pick_title("daint", False) == "Choose the destination folder on daint")
  check("where it starts: where told, a tab's home, a collection's, the root", TW.pick_start("/d", "/home/me") == "/d" and TW.pick_start("", "/home/me") == "/home/me"
        and TW.pick_start("", "", True) == "/~/" and TW.pick_start("", "") == "/")
  check("a pattern: none with a slash", TW.pick_pattern(" *.h5 ") == "*.h5" and TW.pick_pattern("a/*.h5") == "" and TW.pick_pattern(None) == "")
  check("paths in it", TW.pick_full("/", "x") == "/x" and TW.pick_full("/d", "x") == "/d/x" and TW.pick_parent("/d/x/") == "/d" and TW.pick_parent("/d") == "/"
        and [TW.pick_parent(p) for p in TW.TOPS] == [None] * 3 and TW.pick_where("/~/x", True) == "/~/x/" and TW.pick_where("/d/", True) == "/d/"
        and TW.pick_where("/~x", False) == "/~x")
  check("a path typed", TW.pick_typed(" ~/x ", "/home/me") == "/home/me/x" and TW.pick_typed("", "", True) == "/~/" and TW.pick_typed(" /p ", "", True) == "/p")
  entries = [{"name": "b.h5", "dir": False, "size": 2, "mtime": 0}, {"name": "Zed", "dir": True, "size": 0, "mtime": 0},
             {"name": "a.h5", "dir": False, "size": 2, "mtime": 0}, {"name": "alpha", "dir": True, "size": 0, "mtime": 0}]
  check("the entries: folders first, by name; a pattern shows its matches", [e["name"] for e in TW.pick_shown(entries)] == ["alpha", "Zed", "a.h5", "b.h5"]
        and [e["name"] for e in TW.pick_shown(entries, "*.h5")] == ["a.h5", "b.h5"] and TW.pick_shown(entries, "*.H5") == [])
  more = TW.pick_entries(entries, {"/d/new", "/d/alpha", "/other/x"}, "/d/", 5.0)
  check("a folder made here is there though the listing does not have it (S3)", [e["name"] for e in more] == [e["name"] for e in entries] + ["new"]
        and more[-1] == {"name": "new", "dir": True, "size": 0, "mtime": 5.0} and TW.pick_entries(entries, set(), "/d") is entries)
  check("the row ..: not at the root, not while a pattern filters", TW.pick_up_row("/d") and not TW.pick_up_row("/") and not TW.pick_up_row("/d", "*.h5"))
  check("the status line", TW.pick_status("/d", 2, "", 4, True, "mark", "into") == "/d · 2 marked · mark" and TW.pick_status("/d", 0, "", 4, False, "mark", "into") == "/d · into"
        and TW.pick_status("/d", 0, "*.h5", 2, True, "", "") == "/d/*.h5: 2 matches (shown)" and TW.pick_status("/d", 0, "*.h5", 1, True, "", "").endswith("1 match (shown)"))
  check("a folder's name", TW.folder_name_ok("new") and not any(TW.folder_name_ok(n) for n in ("", "a/b", ".", "..")))
  check("what is said once it is made", TW.made_note("/d/new") == ("/d/new created, and can be written", 4)
        and TW.made_note("/d/new", "S3 keeps no empty folders") == ("/d/new created, and can be written (S3 keeps no empty folders)", 8))
