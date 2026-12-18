"""A transfer as data (slurp/transferview.py), for both frontends: without Textual and without Rich texts: the words and
styles of its state, how far it is, its route, its ends (plain data made from a tab), a long path shortened, the
picture of how its data flows (as data, and drawn in characters), what happens if slurp closes, the steps of its
check, an endpoint's state"""
import time
import types

from slurp import transferview as TV
from slurp.transfer import model as M


def transfer(name="t", route="relay", runs_on="slurp", **fields):
  ref = {"endpoint": "local", "name": "Local", "tab": {"destination": None, "name": "Local"}}
  return M.Transfer(M.new_id(), name, {**ref, "paths": ["/data/run"]}, {**ref, "path": "/scratch/in"}, route=route, runs_on=runs_on, **fields)


def tab(destination, state=None, ready=False, slow=False, name=""):
  connection = None
  if state:
    connection = types.SimpleNamespace(ready=ready, state=state, latency=2.0 if slow else 0.02, wanted=True, responding=lambda: None)
  return types.SimpleNamespace(name=name or destination or "Local", destination=destination, connection=connection)


def drawn(lines, icon=lambda name: ""):
  """Lines of parts as text, with the frontend's icons (none: without them)"""
  return "\n".join(TV.plain(TV.with_icons(line, icon)) for line in lines)


def test_parts_and_icons(check):
  parts = [TV.icon_part("key", "bold"), ("slurp ", "bold"), ("to jedi", "")]
  check("an icon: a part with its name", parts[0] == ("key", "icon bold") and TV.icon_part("transfer") == ("transfer", "icon"))
  check("drawn by the frontend: its glyph, a space, in the icon's style", TV.with_icons(parts, {"key": "✱"}.get)
        == [("✱ ", "bold"), ("slurp ", "bold"), ("to jedi", "")], TV.with_icons(parts, {"key": "✱"}.get))
  check("a frontend without one for it: the part goes", TV.with_icons(parts, lambda name: "") == [("slurp ", "bold"), ("to jedi", "")])
  check("the text of parts: without the icons' names", TV.plain(parts) == "slurp to jedi")
  check("a wide character counts two columns", TV.cells("ab") == 2 and TV.cells("数据") == 4)


def test_state(check):
  for state, (icon, words, style) in {"new": ("pending", "not started", "dim"), "queued": ("pending", "queued", "cyan"),
                                      "starting": ("running", "starting", "green"), "running": ("running", "running", "bold green"),
                                      "waiting": ("pending", "waiting", "yellow"), "pausing": ("suspended", "pausing", "yellow"),
                                      "paused": ("suspended", "paused", "yellow"), "done": ("completed", "done", "green"),
                                      "done-errors": ("completed", "done with errors", "bold yellow"),
                                      "failed": ("failed", "failed", "bold red"), "checking": ("pending", "checking", "cyan")}.items():
    got = TV.state_parts(transfer(state=state))
    check(f"{state}: its icon's name, its words, its style", got == [(icon, f"icon {style}"), (words, style)], got)
  check("every state of the model has its look", set(M.STATES) <= set(TV.STATE_STYLES) and set(M.STATES) <= set(TV.STATE_ICONS))
  check("a state it does not know: the word as it is", TV.state_parts(transfer(state="odd")) == [("odd", "")])
  from slurp.resources import icons
  check("the icons named are slurp's", all(name in icons.ICONS for name in set(TV.STATE_ICONS.values()) | {"key", "transfer"}))


def test_percent_and_sizes(check):
  t = transfer(state="done", progress={"percent": 37.0})
  check("done: 100 %, whatever its run knew", TV.shown_percent(t) == 100.0)
  for state, want in (("running", 37.0), ("pausing", 37.0), ("paused", 37.0), ("failed", 37.0), ("done-errors", 37.0), ("waiting", 37.0),
                      ("new", None), ("queued", None), ("starting", None)):
    t.state = state
    check(f"{state}: {want}", TV.shown_percent(t) == want, TV.shown_percent(t))
  check("no percent known: no bar", TV.shown_percent(transfer(state="running")) is None)
  check("sizes in binary units", TV.human(1536) == "1.5 KiB" and TV.human(None) == "0 Bytes" and TV.human(3 * 2**30) == "3.0 GiB")
  check("a rate; none: nothing", TV.rate_text(250 * 2**20) == "250.0 MiB/s" and TV.rate_text(0) == "" and TV.rate_text(None) == "")


def test_when(check):
  now = time.time()
  today = time.strftime("%H:%M", time.localtime(now))
  check("today: the time", TV.when_text(now) == today, TV.when_text(now))
  import datetime
  noon = datetime.datetime.combine(datetime.date.today() - datetime.timedelta(days=1), datetime.time(12, 30)).timestamp()
  check("yesterday: said", TV.when_text(noon) == "yesterday 12:30", TV.when_text(noon))
  old = datetime.datetime(2026, 1, 2, 3, 4).timestamp()
  check("before: the date", TV.when_text(old) == "2026-01-02 03:04", TV.when_text(old))
  check("never: a dash", TV.when_text(None) == "—" and TV.when_text(0) == "—")


def test_route(check):
  for route, runs_on, want in (("relay", "slurp", "rsync · relay · in slurp"), ("direct-push", "job", "rsync · direct · transfer job"),
                               ("direct-pull", "detached", "rsync · direct (pull) · login node"),
                               ("same-fs", "detached", "rsync · same filesystem · login node"), ("local", "slurp", "rsync · on slurp's machine · in slurp"),
                               ("rclone-here", "slurp", "rclone · on slurp's machine · in slurp"), ("rclone-cluster", "job", "rclone · on the cluster · transfer job"),
                               ("globus", "globus", "Globus · at Globus")):
    check(f"{route}: {want}", TV.how_text(route, runs_on) == want, TV.how_text(route, runs_on))
  check("rclone here that reaches a cluster: relay", TV.how_text("rclone-here", "slurp", True) == "rclone · relay · in slurp")
  over = M.Transfer(M.new_id(), "x", {"endpoint": "s3a", "paths": ["/a"]}, {"endpoint": "tab:daint", "tab": {"destination": "daint"}, "path": "/b"},
                    route="rclone-here", runs_on="slurp")
  check("…of a transfer with a cluster tab as an end", TV.relayed(over) and TV.route_text(over) == "rclone · relay · in slurp", TV.route_text(over))
  here = M.Transfer(M.new_id(), "y", {"endpoint": "s3a", "paths": ["/a"]}, {"endpoint": "local", "path": "/b"}, route="rclone-here", runs_on="slurp")
  check("…with this machine: here", not TV.relayed(here) and TV.route_text(here) == "rclone · on slurp's machine · in slurp", TV.route_text(here))
  check("a transfer between clusters by rsync: never relayed in that sense", not TV.relayed(transfer(route="relay")))


def test_ends(check):
  check("no tab (closed, or an end that is none): no data", TV.end_data(None) is None and TV.dot_parts(None) == ("✕", "red"))
  here = TV.end_data(tab(None))
  check("this machine: its house, not remote", here == {"name": "Local", "mark": "⌂", "style": "green", "remote": False} and TV.dot_parts(here) == ("⌂", "green"), here)
  check("a cluster not connected", TV.end_data(tab("jedi")) == {"name": "jedi", "mark": "○", "style": "dim", "remote": True})
  check("…its connection new or broken: the same", TV.dot_parts(TV.end_data(tab("jedi", "new"))) == ("○", "dim")
        and TV.dot_parts(TV.end_data(tab("jedi", "broken"))) == ("○", "dim"))
  check("…connecting", TV.dot_parts(TV.end_data(tab("jedi", "connecting"))) == ("◌", "dim"))
  check("…connected: in the colour of its health", TV.dot_parts(TV.end_data(tab("jedi", "ready", True))) == ("●", "bold green")
        and TV.dot_parts(TV.end_data(tab("jedi", "ready", True, slow=True))) == ("●", "bold yellow"))
  check("plain data: nothing of the tab kept", all(isinstance(v, (str, bool)) for v in TV.end_data(tab("jedi", "ready", True)).values()))
  end = TV.end_data(tab("jedi", "ready", True))
  parts = TV.end_parts(end, "jedi", ["/scratch/run42"])
  check("an end in the list: its dot, its name, its path", parts == [("●", "bold green"), (" jedi:", ""), ("/scratch/run42", "cyan"), ("", "dim")], parts)
  long = "/very/long/directory/path/with/many/subdirs/and/more/stuff/going/on/in/its/path"
  parts = TV.end_parts(None, "eiger", [long, "/b", "/c"])
  check("several paths: the first, shortened to leave room for +n", parts[0] == ("✕", "red") and parts[3] == (" +2", "dim")
        and "/…/" in parts[2][0] and TV.cells(parts[2][0]) <= 34 - 3, parts)
  check("no path", TV.plain(TV.end_parts(here, "Local", [])) == "⌂ Local:")


def test_short_path(check):
  long = "/very/long/directory/path/with/many/subdirs/and/more/stuff/going/on/in/its/path"
  short = TV.short_path(long, 30)
  check("a long path: its start and its end, … between, at slashes", short.startswith("/very/long/") and short.endswith("/in/its/path")
        and "/…/" in short and len(short) <= 30, short)
  check("a short one: as it is", TV.short_path("/scratch/run42", 30) == "/scratch/run42")
  name = "/s/" + "x" * 60 + ".h5"
  check("one long name: its end", TV.short_path(name, 30) == "…" + name[-29:] and len(TV.short_path(name, 30)) == 30, TV.short_path(name, 30))
  check("34 columns by default", len(TV.short_path(long)) <= 34 and TV.short_path(long).endswith("/its/path"), TV.short_path(long))


def test_flow_as_data(check):
  alps, jedi, here = TV.end_data(tab("daint", name="alps")), TV.end_data(tab("jedi", "ready", True)), TV.end_data(tab(None))
  f = TV.flow("relay", "slurp", alps, jedi, "alps", "jedi")
  check("the relay between two clusters: the source, slurp, the destination", [(b["kind"], b["name"], b["caption"]) for b in f["boxes"]]
        == [("tab", "alps", "rsync (sends)"), ("mover", "slurp", "passes the bytes"), ("tab", "jedi", "rsync server (receives)")], f["boxes"])
  check("…each tab with the dot of its connection", (f["boxes"][0]["mark"], f["boxes"][0]["style"]) == ("○", "dim")
        and (f["boxes"][2]["mark"], f["boxes"][2]["style"]) == ("●", "bold green") and f["boxes"][1]["mark"] == "⇄")
  check("…two arrows, no login said", f["arrows"] == ["relay", "relay"] and f["login"] == [])
  f = TV.flow("relay", "slurp", here, jedi, "Local", "jedi")
  check("with this machine as an end: no box for slurp", [b["kind"] for b in f["boxes"]] == ["tab", "tab"] and f["arrows"] == ["over slurp's SSH"])
  f = TV.flow("direct-push", "job", alps, jedi, "alps", "jedi", "1234", login="key", scope="/scratch/in")
  check("push in its job with the key: said on the source, on the arrow, and below", f["boxes"][0]["caption"]
        == "rsync logs in to jedi with the temporary key (transfer job 1234)" and f["arrows"] == ["push · key"]
        and TV.plain(f["login"]).startswith("slurp ── temporary key ──▶ jedi: its public half, for rsync only in /scratch/in, until the run ends")
        and f["login"][0] == ("key", "icon bold"), f)
  f = TV.flow("direct-pull", "detached", alps, jedi, "alps", "jedi", login="you")
  check("pull with your login: on the destination, typed there", f["boxes"][1]["caption"] == "rsync logs in to alps with your login (on the login node)"
        and f["boxes"][0]["caption"] == "rsync server (sends)" and f["arrows"] == ["pull · your login"]
        and TV.plain(f["login"]) == "you ── password, code ──▶ alps, typed in a terminal on jedi; its connection stays open there (slurp keeps nothing)", f)
  check("a route that logs in by itself: nothing below", TV.flow("direct-push", "detached", alps, jedi, "alps", "jedi", login="own")["login"] == []
        and TV.flow("relay", "slurp", alps, jedi, "alps", "jedi", login="key")["login"] == [])
  f = TV.flow("same-fs", "detached", jedi, jedi, "jedi", "jedi")
  check("the same filesystem", [b["caption"] for b in f["boxes"]] == ["rsync folder to folder (on the login node)", "the same filesystem: no network"]
        and f["arrows"] == ["same filesystem"])
  f = TV.flow("globus", "globus", None, alps, "CSCS", "alps")
  check("Globus: collections, Globus between them", [(b["kind"], b["mark"]) for b in f["boxes"]] == [("collection", "◆"), ("mover", "☁"), ("collection", "◆")]
        and f["arrows"] == ["Globus", "Globus"], f["boxes"])
  for kind, label in (("s3", "S3"), ("smb", "SMB share"), ("webdav", "WebDAV"), ("", "storage")):
    up = TV.flow("rclone-here", "slurp", here, None, "Local", "files", dst_kind=kind)
    check(f"rclone here, {kind or 'a store'}: this machine, rclone, {label}", [(b["kind"], b["caption"]) for b in up["boxes"]]
          == [("tab", "slurp's machine"), ("mover", "on slurp's machine: the data passes it"), ("collection", label)], up["boxes"])
    down = TV.flow("rclone-cluster", "job", None, alps, "files", "alps", "77", src_kind=kind)
    check(f"rclone on the cluster, {kind or 'a store'}: pulled by its job", [(b["kind"], b["caption"]) for b in down["boxes"]]
          == [("collection", label), ("tab", "rclone (transfer job 77)")] and down["arrows"] == ["pull"], down)
  over = TV.flow("rclone-here", "slurp", None, alps, "bucket", "alps", src_kind="s3")
  check("rclone here to a cluster: over slurp's SSH", over["boxes"][2]["caption"] == "sftp over slurp's SSH")
  check("rclone on the cluster, the tab the source: pushed", TV.flow("rclone-cluster", "detached", alps, None, "alps", "b", dst_kind="s3")["arrows"] == ["push"])
  closed = TV.flow("relay", "slurp", None, jedi, "slurp", "jedi")
  check("a closed tab is a tab (also one named as a mover)", closed["boxes"][0]["kind"] == "tab" and closed["boxes"][0]["mark"] == "✕"
        and closed["boxes"][0]["style"] == "red")


def test_flow_drawn(check):
  alps, jedi = TV.end_data(tab("daint")), TV.end_data(tab("jedi"))
  lines = TV.flow_lines(TV.flow("relay", "slurp", alps, jedi, "alps", "jedi"), moving=2, rate=250 * 2**20,
                        estimate="about 2 min – 4 min for 1.2 GiB in 37 files")
  text = drawn(lines)
  want = """\
 ┌────────┐       relay       ┌─────────┐        relay      ┌────────┐
 │ ○ alps │   ──●─────────▶   │ ⇄ slurp │    ──●─────────▶  │ ○ jedi │
 └────────┘    250.0 MiB/s    └─────────┘     250.0 MiB/s   └────────┘
rsync (sends)               passes the bytes               rsync server
                                                            (receives)
⏱ about 2 min – 4 min for 1.2 GiB in 37 files"""
  check("the relay, moving, with its rate and the estimate", text == want, "\n" + text)
  styles = {text: style for line in lines for text, style in line}
  check("its styles: the names bold, the mover cyan, the arrows italic and green while it moves, the rate, the captions dim",
        styles.get("alps") == "bold" and styles.get("⇄ slurp") == "bold cyan" and styles.get(" ──●─────────▶ ") == "bold green"
        and any(t.strip() == "relay" and s == "italic" for t, s in styles.items()) and any(t.strip() == "250.0 MiB/s" and s == "bold cyan" for t, s in styles.items())
        and any(t.strip() == "rsync (sends)" and s == "dim" for t, s in styles.items()) and lines[-1] == [("⏱ ", "bold"), (want.splitlines()[-1][2:], "bold")], styles)
  check("no blanks at a line's end", all(not line[-1][0].endswith(" ") for line in lines if line))
  still = drawn(TV.flow_lines(TV.flow("relay", "slurp", alps, jedi, "alps", "jedi")))
  check("not running: no dot on the arrows, nothing under them", "●" not in still and "MiB" not in still and " ───────▶ " in still, "\n" + still)
  measuring = TV.flow_lines(TV.flow("direct-push", "detached", alps, jedi, "alps", "jedi"), measuring=True)
  check("measuring: said under the arrow, dimmed", any(t.strip() == "measuring …" and s == "dim" for line in measuring for t, s in line), measuring)
  key = TV.flow_lines(TV.flow("direct-push", "job", alps, jedi, "alps", "jedi", "1234", login="key", scope="/scratch/in"))
  text = drawn(key, {"key": "✱"}.get)
  want = """\
      ┌────────┐        push · key   ┌────────┐
      │ ○ alps │       ───────────▶  │ ○ jedi │
      └────────┘                     └────────┘
rsync logs in to jedi               rsync server
with the temporary key               (receives)
 (transfer job 1234)
✱ slurp ── temporary key ──▶ jedi: its public half, for rsync only in /scratch/in, until the run ends; its private half is made on alps and stays there"""
  check("push with the key in a job: its line below, the key's icon the frontend's", text == want, "\n" + text)
  share = drawn(TV.flow_lines(TV.flow("rclone-here", "slurp", None, alps, "share", "alps", src_kind="smb")))
  want = """\
┌─────────┐  rclone     ┌──────────┐      rclone       ┌────────┐
│ ◆ share │ ───────▶    │ ⇄ rclone │     ───────▶      │ ○ alps │
└─────────┘             └──────────┘                   └────────┘
 SMB share           on slurp's machine:          sftp over slurp's SSH
                     the data passes it"""
  check("an SMB share to a cluster, rclone here", share == want, "\n" + share)
  wide = drawn(TV.flow_lines(TV.flow("relay", "slurp", alps, jedi, "数据", "jedi")))
  check("a name of wide characters: its box as wide as it shows", wide.splitlines()[0].startswith(" ┌────────┐ ") and "│ ○ 数据 │" in wide, "\n" + wide)


def test_if_slurp_closes(check, monkeypatch):
  monkeypatch.delenv("SLURP_HOLDER", raising=False)
  check("in slurp: the run stops, Continue goes on", "when slurp quits, the run stops and shows paused (slurp ended)" in TV.if_slurp_closes(transfer())
        and "session holder" not in TV.if_slurp_closes(transfer()))
  monkeypatch.setenv("SLURP_HOLDER", "1")
  check("…under the session holder: a closed terminal does not matter", TV.if_slurp_closes(transfer()).endswith("slurp keeps running in its session holder."))
  detached = transfer(runs_on="detached")
  said = TV.if_slurp_closes(detached, "jedi", "login02")
  check("detached: where it runs, it goes on", said.startswith("It runs on jedi (login02), detached from slurp: it goes on when slurp ends")
        and said.endswith("Some sites end long processes on login nodes; a transfer job is safer there."), said)
  said = TV.if_slurp_closes(detached, "jedi", "", {"login_node_limits": "processes end after 30 min"})
  check("…with the site's limits of its login nodes", said.startswith("It runs on jedi, detached") and said.endswith("Note: processes end after 30 min"), said)
  job = transfer(runs_on="job")
  check("a transfer job: on its cluster, until its time limit", TV.if_slurp_closes(job, "jedi").startswith("It runs as a Slurm job on jedi: it goes on when slurp ends")
        and TV.if_slurp_closes(job, "jedi").endswith("the transfer stops (Continue submits a new job)."))
  job.options["resubmit"] = True
  check("…submitted again", "slurp submits the next job once it sees that" in TV.if_slurp_closes(job, "jedi"))
  check("Globus: it runs it", TV.if_slurp_closes(transfer(route="globus", runs_on="globus")).startswith("Globus runs it: it goes on when slurp ends"))


def test_check_steps(check):
  plan = {"steps": {"rclone": {"state": "bad", "text": "rclone: not installed"}, "paths": {"state": "ok", "text": "the paths are there"},
                    "facts": {"state": "running", "text": "asking both sides …"}, "remaining": {"state": "warn", "text": "not known"},
                    "relay": {"state": "info", "text": "measured"}, "odd": {"state": "ok", "text": "never shown"},
                    "globus": {"state": "new", "text": "a state it does not know"}},
          "error": "the check broke off", "warnings": ["the destination is nearly full", "no rrsync there"]}
  parts = TV.plan_parts(plan)
  check("the steps in their order, a line each, its mark in its colour", parts[:10] == [
    (" … ", "yellow"), ("asking both sides …\n", ""), (" ✓ ", "green"), ("the paths are there\n", ""), (" ! ", "yellow"), ("not known\n", ""),
    (" ⓘ ", "dim"), ("measured\n", ""), (" · ", ""), ("a state it does not know\n", "")], parts[:10])
  check("…then rclone's, the error, the warnings", parts[10:] == [(" ✗ ", "red"), ("rclone: not installed\n", ""), (" ✗ the check broke off\n", "red"),
                                                                  (" ⚠ the destination is nearly full\n", "yellow"), (" ⚠ no rrsync there\n", "yellow")], parts[10:])
  check("the frontend's spinner for a step that runs", TV.plan_parts(plan, "⠋")[0] == (" ⠋ ", "yellow") and TV.plan_parts(plan, "⠋")[2] == (" ✓ ", "green"))
  check("no check: nothing", TV.plan_parts({}) == [])
  check("Globus for these ends: said, strongly when it is the way", TV.globus_parts({"globus": {"text": "both have a collection", "strong": True}})
        == [("ⓘ both have a collection", "bold cyan")] and TV.globus_parts({"globus": {"text": "link the tab"}}) == [("ⓘ link the tab", "cyan")]
        and TV.globus_parts({}) == [])


def test_endpoint_state(check):
  check("connected: green dot, its round trip plain", TV.endpoint_state_parts("connected", "38 ms") == [("●", "green"), (" ", ""), ("connected · 38 ms", "")])
  check("failed: red, why", TV.endpoint_state_parts("failed", "access denied") == [("✗", "red"), (" ", ""), ("failed · access denied", "red")])
  check("words that only repeat the state: once", TV.plain(TV.endpoint_state_parts("connecting", "connecting")) == "◌ connecting"
        and TV.plain(TV.endpoint_state_parts("not connected")) == "○ not connected")
  check("needs you: bold", TV.endpoint_state_parts("needs you", "its login waits for you (in its tab)")[0] == ("◌", "bold yellow"))
  check("a tab not open", TV.endpoint_state_parts("tab not open", "its tab is not open")[0] == ("✕", "red"))
  check("a state it does not know: a dim circle", TV.endpoint_state_parts("odd")[0] == ("○", "dim"))
  from slurp.transfer import endpoints as E
  states = "not set up, not connected, connecting, needs you, connected, failed, expired, tab not open".split(", ")
  check("every state of an endpoint has its mark", all(s in TV.STATE_MARKS for s in states) and "needs consent" in TV.STATE_MARKS and E.Endpoint)
