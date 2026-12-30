"""A transfer in its subtab of the web UI (NiceGUI's simulated browser; web/transferview.py): what the terminal's
transfer window shows, in its order, from the app's snapshot (slurp/transferview.py decides the words); every button
with the terminal's rule, question and message, said to this browser; the cards of its endpoints with the button
their state needs (Connect and Open its tab show the tab in this browser, the terminal stays where it is); a click on a
path opens it in the tab of its cluster; Its job opens a job that is not in the tab's list."""
import re
import time

import pytest

from nicekit import back, disconnect, emit
from transferkit import shown, text_of, to_transfers, until, view_of, with_tabs

pytest.importorskip("nicegui")

from slurp import transferview as TV  # noqa: E402
from slurp.transfer import endpoints as E, model as M  # noqa: E402


def click(element):
  emit(element, "click", {})

async def opened(user, core, t):
  """The transfer's subtab, shown, with its details in the snapshot -> (the panel, its view)"""
  panel = await to_transfers(user, core)
  panel.open_transfer(t.id)
  await until(core, lambda: (panel.entry(t.id) or {}).get("details") is not None)
  view = panel.views[f"transfer {t.id}"][2]
  view.refresh()
  return panel, view

def visible(view):
  """The labels of the buttons of its bar that show, in their order"""
  return [b.text for name, b in view.buttons.items() if b.visible and name not in ("runs", "recheck")]

def card(view, side):
  text, paths, button = view.cards[side]
  return text_of(text), [x.text for x in paths.default_slot.children], button.text if button.visible else None


def test_a_transfer_as_the_terminal_shows_it(check, core):
  from nicegui import ui
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  now = time.time()
  t = core.transfer("results", daint, local, state="running", message="on login03", paths=["/data/run", "/data/*.log"],
                    progress={"percent": 30.0, "bytes": 3 * 2 ** 30, "total": 10 * 2 ** 30, "rate": 12 * 2 ** 20, "eta": 125, "files": 4,
                              "files_total": 9, "current": "run/out.h5", "history": [[now - 6, 0], [now - 4, 2 ** 20], [now - 2, 3 * 2 ** 20]]},
                    run={"kind": "relay", "started": now - 10, "route": "relay"}, log=[[now - 10, "run started (relay, in slurp)"]])
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel, view = await opened(user, core, t)
    check("its state in big, with what goes on; its border in the state's colour", text_of(view.status) == "RUNNING  30 % · 12.0 MiB/s · 2 min left"
          and "var(--s-ok)" in view.status.style.get("border", ""), (text_of(view.status), view.status.style))
    check("its head: its name, its state, why", text_of(view.head) == "results  running · on login03", text_of(view.head))
    src, dst = card(view, "src"), card(view, "dst")
    check("the source's card: its state, what it is, its paths as links; connected: no button", src[0].startswith("Source  ● connected")
          and "\ndaint (ssh (cluster tab)) · daint\n" in src[0] and src[1:] == (["/data/run", "/data/*.log"], None), src)
    check("the destination's: this machine, without a button", dst[0].startswith("Destination  ● connected") and "\nLocal (slurp's machine)\n" in dst[0]
          and dst[1:] == (["/scratch/in"], None), dst)
    check("the picture of the flow, moving; under it the route and where it runs", "animate: true" in view.flow.content and "MiB/s" not in view.flow.content
          and text_of(view.route) == f"{M.ROUTES['relay']}, {M.RUNS_ON['slurp']}", text_of(view.route))
    check("in sync?: not known yet", text_of(view.sync).startswith("○ in sync?  not checked yet, and no run ended well: Check again (below) finds out"),
          text_of(view.sync))
    check("its buttons while it runs: Pause; no Continue, Run now, Its job, Verify, login", visible(view) ==
          ["Pause", "Edit…", "Reload", "Copy as a command", "Delete"], visible(view))
    check("…their tooltips: the terminal's, without its keys", view.buttons["pause"].tip.text == "stop the run; Continue goes on"
          and view.buttons["edit"].tip.text == "its settings, in the wizard"
          and view.buttons["reload"].tip.text == "ask again now: its run on the cluster or at Globus, its endpoints")
    check("its progress: the bar, bytes of the total, the rate, the time left, the files", view.bar.visible and view.bar.value == 0.3
          and text_of(view.progress) == "3.0 GiB of 10.0 GiB · 12.0 MiB/s · 2 min left · 4 files of 9", text_of(view.progress))
    check("the file it copies now", text_of(view.current) == "now: run/out.h5")
    series = view.rate.options["series"][0]["data"]
    check("the rate over time, as a plot from zero, per second", view.rate.visible and not view.rate_note.visible and len(series) == 2
          and [v for _, v in series] == [0.5, 1.0] and view.rate.options["yAxis"] == {"type": "value", "min": 0, "name": "MiB/s"}, view.rate.options)
    check("what happens if slurp closes", view.closes.text.startswith("It runs through slurp: when slurp quits, the run stops and shows paused"),
          view.closes.text)
    check("no errors: their section is not there", not view.errors_title.visible and not view.errors.visible)
    runs, recheck = view.buttons["runs"], view.buttons["recheck"]
    check("Runs: never ran yet, nothing to show", runs.text == "never ran yet" and not runs.enabled, runs.text)
    check("The check: none; Check again waits for the run", text_of(view.check) == "no check" and not recheck.enabled
          and recheck.tip.text == "a run is under way: after it", text_of(view.check))
    check("…on a phone in a line under it", view.why_check.visible and view.why_check.text == "Check again: a run is under way: after it"
          and "slurp-narrow" in view.why_check.classes and not view.why.visible, (view.why_check.text, view.why.text))
    check("its log", view.log.text.endswith("  run started (relay, in slurp)"), view.log.text)
    titles = [e.text for e in sorted(view.box.descendants(), key=lambda e: e.id) if isinstance(e, ui.label) and "text-subtitle1" in e.classes
              and e.visible]
    check("the sections in the terminal's order", titles == ["Rate", "If slurp closes", "Runs", "The check", "Log"], titles)
    order = [view.status.id, view.head.id, view.cards["src"][0].id, view.cards["dst"][0].id, view.flow.box.id, view.route.id, view.sync.id,
             view.actions.id, view.bar.id, view.current.id, view.rate.id, view.closes.id, view.errors.id, runs.id, recheck.id, view.check.id, view.log.id]
    check("…and what is in them: state, head, cards, flow, in sync?, actions, progress, rate, if slurp closes, errors, runs, check, log",
          order == sorted(order), order)
    # ---- it follows the transfer
    t.state, t.message, t.run = "paused", "paused", {}
    t.errors = ["rsync: open \"/data/run/x\" failed: Permission denied (13)"]
    core.manager.changed(t)
    ok = await until(core, lambda: text_of(view.status).startswith("PAUSED"))
    check("paused: said in big, with what Continue does; as far as it got", ok and text_of(view.status) == "PAUSED  Continue goes on where it stopped"
          and "var(--s-warn)" in view.status.style["border"] and text_of(view.progress) == "3.0 GiB of 10.0 GiB · 4 files of 9" and view.bar.value == 0.3
          and text_of(view.current) == "", (text_of(view.status), text_of(view.progress)))
    check("…Continue and Run now, no Pause; the picture no longer moves; Check again can", visible(view) ==
          ["Continue", "Run now", "Edit…", "Reload", "Copy as a command", "Delete"] and "animate" not in view.flow.content
          and recheck.enabled and view.buttons["run"].enabled and view.buttons["run"].tip.text == "a run now", visible(view))
    check("…the errors of its last run", view.errors_title.visible and view.errors.text.startswith("rsync: open"))
    ended = time.time() - 5
    t.state, t.message, t.errors = "done", "", []
    t.progress = {"bytes": 10 * 2 ** 30, "files": 9}
    t.runs = [{"number": 1, "started": ended - 65, "ended": ended, "result": "done", "bytes": 10 * 2 ** 30, "files": 9}]
    core.manager.changed(t)
    ok = await until(core, lambda: text_of(view.status).startswith("DONE"))
    check("done: when; the bar full; in sync as of the run; its runs counted", ok and text_of(view.status) == f"DONE  {TV.when_text(ended)}"
          and view.bar.value == 1.0 and text_of(view.sync).startswith("● in sync  as of the last run") and runs.enabled
          and runs.text == f"ran 1 time (1 done) · last: {TV.when_text(ended)} done · show all …", (text_of(view.status), runs.text))
    t.state, t.message = "waiting", "waiting for jureca (not connected)"
    core.manager.changed(t)
    ok = await until(core, lambda: text_of(view.status).startswith("WAITING"))
    check("waiting: for what; Pause ends the waiting", ok and text_of(view.status) == "WAITING  waiting for jureca (not connected)"
          and visible(view)[0] == "Pause" and "Run now" not in visible(view), text_of(view.status))
    t.state, t.message, t.progress = "new", "", {}
    t.plan = {"done": True, "ended": time.time(), "remaining_bytes": 2 ** 20, "remaining_files": 1, "recommended": "relay",
              "steps": {"facts": {"state": "ok", "text": "both sides answer"}},
              "routes": {"relay": {"ok": True, "rate": 50 * 2 ** 20, "estimate": [60, 200]}, "direct-push": {"ok": False, "why": "no route"}}}
    t.runs = []
    core.manager.changed(t)
    ok = await until(core, lambda: text_of(view.status).startswith("NOT STARTED"))
    said = text_of(view.check)
    check("not started; what the check found: its steps, when, its routes with speed and estimate, the recommended one", ok
          and text_of(view.status) == "NOT STARTED  Run now starts it" and said.startswith(" ✓ both sides answer\n checked ")
          and f" ● {M.ROUTES['relay']:28} ✓ {'50.0 MiB/s':>12}  60 s – 3 min  (recommended)\n" in said and " ✗ no route\n" in said, said)
    check("…not in sync, with what is to copy; before a run: what is to copy", text_of(view.sync).startswith("● not in sync  as of the check")
          and text_of(view.sync).endswith("1.0 MiB in 1 file to copy") and text_of(view.progress) == "To copy: 1.0 MiB in 1 files (at the check)"
          and not view.bar.visible, (text_of(view.sync), text_of(view.progress)))
    core.manager.checking.add(t.id)
    core.manager.changed(t)
    ok = await until(core, lambda: "checking …" in text_of(view.sync))
    check("while it is checked (any view's): said, Check again waits", ok and text_of(view.sync).endswith("checking …  what remains, both sides, the routes")
          and not recheck.enabled and recheck.tip.text == "checking …", text_of(view.sync))
    core.manager.checking.discard(t.id)
    # ---- only while it is the one shown
    panel.show("list")
    await until(core, lambda: panel.entry(t.id)["details"] is None)
    t.name = "renamed"
    core.manager.changed(t)
    await until(core, lambda: text_of(view.head).startswith("renamed"))
    check("another subtab shown: its details are no longer in the snapshot; it keeps what it had (its cards)", text_of(view.head).startswith("renamed")
          and card(view, "src")[0].startswith("Source  ● connected") and not shown(view.box), text_of(view.head))
    before = text_of(view.status)
    view.drawn.clear()
    view.tick()
    check("…its timer does nothing while it is not the one shown", view.drawn == {} and text_of(view.status) == before)
    panel.open_transfer(t.id)
    was = disconnect(user.client)
    view.drawn.clear()
    view.tick()
    check("…nor while its page is away", view.drawn == {})
    await back(user.client, was)
    view.tick()
    check("…shown again: drawn each second, the countdown to its automatic reload", view.drawn != {} and ":" in view.countdown.text,
          view.countdown.text)
  simulate(core, scenario)


def test_what_acts_on_it(check, core, monkeypatch):
  from test_pages import simulate
  from test_transfers_list import answer, dialog_button
  import slurp.web.transfer_login as login
  import slurp.web.transferwizard as wizard
  local, daint, jureca = with_tabs(core)
  job = core.transfer("a job", daint, daint, state="running", route="same-fs", runs_on="job", run={"job": "9201"})
  new = core.transfer("new", daint, local, route="rclone-here")
  yours = core.transfer("with my login", daint, local, route="direct-push", runs_on="detached", options={"login": "you"})
  m = core.manager
  calls, wizards, asked, logins = [], [], [], [(False, "")]
  for name in ("pause", "resume", "run_now", "recheck", "verify_now"):
    monkeypatch.setattr(m, name, lambda t, tell=None, name=name, **kw: calls.append((name, t.id)))
  monkeypatch.setattr(m, "reload", lambda transfers=None: calls.append(("reload", [t.id for t in transfers or []])))
  monkeypatch.setattr(m, "close_login", lambda t, done=None: (calls.append(("close_login", t.id)), done and done()))
  def login_state(t, done):
    m.logins[t.id] = (logins[-1], time.monotonic())
    done(logins[-1])
  monkeypatch.setattr(m, "login_state", login_state)
  monkeypatch.setattr(m, "command_text", lambda t: f"rsync -a daint:/data/run /scratch/in  # {t.name}")
  async def open_wizard(view, source_uid=None, editing=None):
    wizards.append((source_uid, editing))
    return editing
  monkeypatch.setattr(wizard, "open_wizard", open_wizard)
  async def log_in(view, transfer):
    asked.append(transfer)
    return False
  monkeypatch.setattr(login, "log_in", log_in)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    user.javascript_rules[re.compile(r".*navigator\.clipboard", re.S)] = lambda m: True # (the browser takes it)
    # ---- a transfer job that runs
    panel, view = await opened(user, core, job)
    b = view.buttons
    check("a transfer job that runs: Pause, and Its job", visible(view) == ["Pause", "Edit…", "Its job", "Reload", "Copy as a command", "Delete"],
          visible(view))
    click(b["pause"])
    await user.should_see("Pause the transfer job?", retries=20)
    await user.should_see("Pausing cancels Slurm job 9201 on daint. It loses its place in the queue and the time it used.")
    await answer(user, core, "No")
    await until(core, lambda: False, 0.2)
    check("Pause of a transfer job asks first, with the terminal's words; No: it goes on", calls == [], calls)
    click(b["pause"])
    await answer(user, core, "Pause")
    ok = await until(core, lambda: calls == [("pause", job.id)])
    check("…Pause: paused", ok, calls)
    click(b["edit"])
    await user.should_see("pause it first: a running transfer cannot be changed")
    click(b["delete"])
    await user.should_see("pause it first")
    check("Edit… and Delete of one that runs: said why not, no wizard, no question", wizards == [] and dialog_button(user, "Delete") is None
          and m.get(job.id) is job)
    click(b["reload"])
    ok = await until(core, lambda: calls[-1] == ("reload", [job.id]))
    check("Reload: asked again, about this transfer only", ok, calls)
    click(b["copy"])
    await user.should_see("copied the command (the browser's clipboard)", retries=20)
    check("Copy as a command: the command of a run, to this browser's clipboard", True)
    # ---- one that is not started (rclone here)
    panel, view = await opened(user, core, new)
    b = view.buttons
    check("not started, rclone here: Run now and Verify", visible(view) == ["Run now", "Edit…", "Reload", "Verify", "Copy as a command", "Delete"]
          and b["run"].enabled and b["verify"].enabled, visible(view))
    click(b["run"])
    ok = await until(core, lambda: calls[-1] == ("run_now", new.id))
    check("Run now: a run", ok, calls)
    click(b["verify"])
    ok = await until(core, lambda: calls[-1] == ("verify_now", new.id))
    check("Verify: rclone check", ok, calls)
    m.verifying.add(new.id)
    m.changed(new)
    ok = await until(core, lambda: not b["verify"].enabled)
    check("…while one goes on (any view's): not again", ok)
    m.verifying.discard(new.id)
    click(b["recheck"])
    ok = await until(core, lambda: calls[-1] == ("recheck", new.id))
    check("Check again: a check", ok, calls)
    click(b["edit"])
    ok = await until(core, lambda: wizards == [(None, new.id)])
    check("Edit…: the wizard on it; saved: its subtab stays the one shown", ok and panel.subtabs.value == f"transfer {new.id}", wizards)
    new.state = "paused"
    m.changed(new)
    await until(core, lambda: b["resume"].visible)
    click(b["resume"])
    ok = await until(core, lambda: calls[-1] == ("resume", new.id))
    check("Continue of a paused one: it goes on", ok, calls)
    click(b["delete"])
    await user.should_see("Delete the transfer?", retries=20)
    await user.should_see("new: its settings and its history go away. The files on both sides stay as they are.")
    await answer(user, core, "No")
    await until(core, lambda: dialog_button(user, "Delete") is None, 2)
    check("Delete asks first; No: it stays", m.get(new.id) is new)
    click(b["delete"])
    await answer(user, core, "Delete")
    ok = await until(core, lambda: m.get(new.id) is None and f"transfer {new.id}" not in panel.views)
    check("…Delete: gone, its subtab closed, the list shown; the terminal's part of it done", ok and panel.subtabs.value == "list"
          and core.xfer.deleted == [new.id], (panel.subtabs.value, core.xfer.deleted))
    # ---- a direct route with your login
    panel, view = await opened(user, core, yours)
    b = view.buttons
    ok = await until(core, lambda: "not open" in text_of(view.route))
    check("your login, not open: said under the flow, Establish connection", ok and text_of(view.route).endswith(
          "\nyour login daint → Local: not open · Establish connection (Run now does it first)") and b["login"].visible and not b["logout"].visible,
          text_of(view.route))
    click(b["run"])
    ok = await until(core, lambda: asked == [yours.id])
    check("Run now: the login terminal first; closed without a login: no run", ok and calls[-1][0] != "run_now", (asked, calls))
    click(b["login"])
    ok = await until(core, lambda: asked == [yours.id, yours.id])
    check("Establish connection: the login terminal", ok, asked)
    logins.append((True, "login03"))
    m.logins.pop(yours.id, None)
    m.changed(yours)
    ok = await until(core, lambda: b["logout"].visible)
    check("open: on which login node; Disconnect instead", ok and "your login daint → Local: open on login03 (until 2h unused)" in text_of(view.route)
          and not b["login"].visible, text_of(view.route))
    click(b["run"])
    ok = await until(core, lambda: calls[-1] == ("run_now", yours.id))
    check("…Run now: the run, no terminal", ok and len(asked) == 2, calls)
    click(b["logout"])
    ok = await until(core, lambda: calls[-1] == ("close_login", yours.id))
    check("Disconnect: your login closed", ok, calls)
  simulate(core, scenario)


def test_the_cards_buttons_and_the_paths(check, core, monkeypatch):
  from test_pages import simulate
  import slurp.web.endpoint_forms as forms
  import slurp.web.files as files
  from slurp.state import ClusterState
  local, daint, jureca = with_tabs(core)
  while ClusterState("x").uid < 100: # (the fake's tabs have the ids of its rows, 10 to 12: a tab opened again gets one of its own)
    pass
  jedi = ClusterState("jedi", "jedi") # (no tab of it is open)
  gone = core.transfer("from a closed tab", jedi, jureca, paths=["/p/x"])
  m = core.manager
  bucket = E.EndpointDef("s3-1", "bucket", "s3", {"bucket": "results", "region": "eu"}, ["access_key", "secret_key"])
  m.endpoint_store.add(bucket)
  ref = {"endpoint": "s3-1", "name": "bucket"}
  s3 = M.Transfer(M.new_id(), "to S3", {"endpoint": E.tab_id(daint), "name": "daint", "tab": M.tab_ref(daint), "paths": ["/data/{a,b}.h5"]},
                  {**ref, "path": "runs/1"}, route="rclone-cluster", runs_on="job", secrets_to={"daint": ["s3-1"]})
  m.add(s3)
  monkeypatch.setattr(m, "ensure_tested", lambda e: None) # (no rclone here: the endpoint's state is the one kept)
  paths, endpoints = [], []
  monkeypatch.setattr(files, "open_transfer_path", lambda panel, path, crumbs=(): paths.append((panel.uid, path, list(crumbs))))
  async def connect_endpoint(view, eid, quiet=True):
    endpoints.append(("connect", eid))
  async def edit_endpoint(view, eid, kind):
    endpoints.append(("edit", eid, kind))
  monkeypatch.setattr(forms, "connect_endpoint", connect_endpoint)
  monkeypatch.setattr(forms, "edit_endpoint", edit_endpoint)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    browser = view_of(user)
    user.javascript_rules[re.compile(r".*navigator\.clipboard", re.S)] = lambda m: True # (the browser takes it)
    panel, view = await opened(user, core, gone)
    src, dst = card(view, "src"), card(view, "dst")
    check("a tab that is not open: said, Open its tab; one not connected: Connect", src[0].startswith("Source  ✕ tab not open")
          and src[2] == "Open its tab" and dst[0].startswith("Destination  ○ not connected") and dst[2] == "Connect", (src, dst))
    check("…Run now waits for both: disabled, its tooltip names them", not view.buttons["run"].enabled
          and view.buttons["run"].tip.text == "first connect jedi and connect jureca", view.buttons["run"].tip.text)
    check("…on a phone in a line under its buttons", view.why.visible and view.why.text == "Run now: first connect jedi and connect jureca", view.why.text)
    click(view.cards["src"][1].default_slot.children[0])
    await user.should_see("the tab jedi is not open")
    check("a path of a tab that is not open: said, nothing opens", paths == [] and browser.in_transfers)
    click(view.cards["dst"][2])
    ok = await until(core, lambda: ("connect", 12) in core.calls and not browser.in_transfers)
    check("Connect: this browser shows the tab and asks for its login", ok and browser.shown == 12 and browser.panels[12].asked, core.calls)
    await to_transfers(user, core)
    click(view.cards["dst"][1].default_slot.children[0])
    await user.should_see("connect jureca first")
    ok = await until(core, lambda: not browser.in_transfers and core.calls.count(("connect", 12)) == 2)
    check("a path of a tab that is not connected: said, its tab shown, its login started (as the terminal)", ok and paths == [], core.calls)
    await to_transfers(user, core)
    click(view.cards["src"][2])
    ok = await until(core, lambda: any(c[0] == "add_cluster" for c in core.calls) and not browser.in_transfers)
    opened_tab = next((c for c in core.calls if c[0] == "add_cluster"), None)
    new = next((uid for uid, c in core.clusters.items() if c.name == "jedi"), None)
    check("Open its tab: the app opens the tab again without moving the terminal, it logs in; this browser shows it", ok
          and opened_tab == ("add_cluster", "jedi", False) and ("connect", new) in core.calls and browser.shown == new
          and browser.panels[new].asked, (core.calls, browser.shown))
    # ---- an S3 endpoint that is not set up; a tab that is connected
    panel, view = await opened(user, core, s3)
    src, dst = card(view, "src"), card(view, "dst")
    check("an S3 endpoint without its keys: not set up, Edit…", dst[0].startswith("Destination  ○ not set up") and "\nbucket (S3) · eu · results\n" in dst[0]
          and dst[2] == "Edit…", dst)
    check("…Run now says what it waits for; its subtab says where its secrets go", view.buttons["run"].tip.text.startswith("first bucket: ")
          and view.buttons["run"].tip.text.endswith("(Edit…)") and text_of(view.route).endswith(
          "\nthe secrets of the endpoint go to daint for each run (read and deleted when it starts)"), (view.buttons["run"].tip.text, text_of(view.route)))
    click(view.cards["dst"][2])
    ok = await until(core, lambda: endpoints == [("edit", "s3-1", "s3")])
    check("Edit…: the endpoint's form", ok, endpoints)
    click(view.cards["dst"][1].default_slot.children[0])
    await user.should_see("copied its address (the browser's clipboard)", retries=20)
    check("a path on S3: its address is copied, nothing opens", paths == [] and browser.in_transfers)
    click(view.cards["src"][1].default_slot.children[0])
    ok = await until(core, lambda: paths == [(11, "/data/a.h5", ["to S3"])])
    check("a path of a connected tab: this browser shows its tab and opens it there (braces: the first of its paths)", ok and browser.shown == 11
          and not browser.in_transfers, paths)
    await to_transfers(user, core)
    core.manager.endpoint_status["s3-1"] = ("failed", "the bucket does not answer")
    core.manager.changed(s3)
    ok = await until(core, lambda: card(view, "dst")[2] == "Connect")
    click(view.cards["dst"][2])
    ok = ok and await until(core, lambda: endpoints[-1] == ("connect", "s3-1"))
    check("an endpoint that failed: Connect: the endpoint's own (a test)", ok, (card(view, "dst"), endpoints))
  simulate(core, scenario)


def test_a_path_in_the_tab_of_its_cluster(check, core, monkeypatch, tmp_path):
  from test_pages import simulate
  import slurp.web.files as files
  local, daint, jureca = with_tabs(core)
  folder = tmp_path / "run"
  folder.mkdir()
  (folder / "out.log").write_text("step 1/10\n")
  (folder / "data.bin").write_bytes(b"\0\1binary")
  made = []
  class Fake:
    def __init__(self, panel, box, path, **how):
      made.append((self.kind, path, how))
  monkeypatch.setattr(files, "view_class", lambda kind: type(kind, (Fake,), {"kind": kind}))
  t = core.transfer("here", local, local, paths=[str(folder), f"{folder}/out.log", f"{folder}/data.bin", f"{folder}/*.log"], path=f"{folder}/new/in")
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    browser = view_of(user)
    panel, view = await opened(user, core, t)
    links = view.cards["src"][1].default_slot.children
    for i in range(4):
      click(links[i])
      await until(core, lambda: len(made) == i + 1)
      await to_transfers(user, core)
    check("a folder: a directory view; a file: its view", made[:2] == [("dir", str(folder), {"crumbs": ["here"]}),
                                                                    ("text", f"{folder}/out.log", {"crumbs": ["here"]})], made[:2])
    check("a file that cannot be shown, a pattern: its folder, searched for it", made[2:4] ==
          [("dir", str(folder), {"crumbs": ["here"], "search": "data.bin"}), ("dir", str(folder), {"crumbs": ["here"], "search": "*.log"})], made[2:4])
    tab = browser.panels[10]
    check("…each in a subtab of the cluster's tab", {f"path {folder}", f"path {folder}/out.log", f"path {folder} data.bin", f"path {folder} *.log"}
          <= set(tab.views), list(tab.views))
    click(view.cards["dst"][1].default_slot.children[0])
    ok = await until(core, lambda: len(made) == 5 or f"path {folder}" == tab.subtabs.value)
    await user.should_see(f"{folder}/new/in: not there (yet): {folder}")
    check("a destination that is not there yet: the nearest folder that is (open already: shown), said so", ok and tab.subtabs.value == f"path {folder}"
          and not browser.in_transfers and browser.shown == 10, (made, tab.subtabs.value))
  simulate(core, scenario)


def test_its_job_that_is_not_in_the_list(check, core, monkeypatch):
  from test_jobview import a_job
  from test_pages import simulate
  from slurp.cluster import details, jobs
  local, daint, jureca = with_tabs(core)
  asked = []
  found = a_job()
  def load_jobs(since, jids=None, **kw):
    asked.append(list(jids or []))
    return [found] if jids == ["9001"] else []
  monkeypatch.setattr(jobs, "load_jobs", load_jobs)
  monkeypatch.setattr(jobs, "annotate", lambda loaded: loaded)
  monkeypatch.setattr(details, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": [], "progress": None})
  t = core.transfer("as a job", local, local, route="same-fs", runs_on="job", run={"job": "9001"},
                    runs=[{"number": 1, "started": 1.0, "ended": 2.0, "result": "done", "job": "77"}])
  away = core.transfer("on jureca", jureca, local, route="direct-push", runs_on="job", runs=[{"started": 1.0, "ended": 2.0, "result": "done", "job": "5"}])
  from slurp.state import ClusterState
  closed = core.transfer("closed", ClusterState("jedi", "jedi"), local, runs_on="job", run={"job": "6"}, state="queued")
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    browser = view_of(user)
    panel, view = await opened(user, core, t)
    check("a transfer with a job: Its job", view.buttons["job"].visible and view.buttons["job"].tip.text == "the job window of its transfer job")
    click(view.buttons["job"])
    ok = await until(core, lambda: 10 in browser.panels and "job 9001" in browser.panels[10].views)
    tab = browser.panels.get(10)
    check("Its job: the job of its run under way, in the tab of its cluster: Slurm is asked for it by itself (it is not in the tab's list)",
          ok and asked[0] == ["9001"] and browser.shown == 10 and not browser.in_transfers and tab.subtabs.value == "job 9001", (asked, browser.shown))
    job_view = tab.views["job 9001"][2]
    check("…its view shows the job", job_view.job is found)
    await to_transfers(user, core)
    click(view.buttons["job"])
    await until(core, lambda: not browser.in_transfers)
    check("…again: its subtab shown, not asked again", tab.subtabs.value == "job 9001" and len(asked) == 1 + sum(1 for a in asked[1:] if a == ["9001"])
          and asked.count(["9001"]) <= 2, asked)
    await to_transfers(user, core)
    with view.box:
      await view.open_job("77")
    await user.should_see("job 77 is not known to Slurm on Local (any more)", retries=40)
    check("a run's job Slurm no longer knows: said, no subtab", "job 77" not in tab.views)
    await to_transfers(user, core)
    panel, view = await opened(user, core, away)
    click(view.buttons["job"])
    await user.should_see("job 5: connect jureca first")
    check("its cluster's tab is not connected: said (the job of its last run that had one)", browser.in_transfers)
    panel, view = await opened(user, core, closed)
    click(view.buttons["job"])
    await user.should_see("job 6: its tab is closed")
    check("its cluster's tab is not open: said", browser.in_transfers)
  simulate(core, scenario)
