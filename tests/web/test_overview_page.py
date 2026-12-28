"""A tab's overview in a browser (web/overview.py; NiceGUI's simulated browser), against the app's own snapshot of it
(ui/webcore_overview.py) over the fake core's tabs: shown first by start_page, its lines (what the cluster is, its
health once loaded, the SSH session, Jobs with its counts, the transfers, the site's pack and links), asked when shown
and every few seconds while shown, never while hidden, the topic "overview" and the tab's row followed, Reload; Jobs,
Quota, Health, Connect, Disconnect / Abort, SSH settings…; not connected, connecting with its login shown here, a host
key that changed, no Slurm, a local tab; Jobs' ✕ and its way back; start_page for the tabs opened afterwards; the page
gone while it asks."""
import asyncio
import logging
import types

import pytest

from categorykit import choose, opened, until
from nicekit import back, disconnect, emit
from overviewkit import asked, errors, info, line, push_row, shown, with_tabs

pytest.importorskip("nicegui")

from slurp import overviewview as OV  # noqa: E402
from slurp.web import overview  # noqa: E402


def click(button):
  emit(button, "click", {})

async def overview_of(user, server, core, uid=11):
  view = await opened(user, server, core)
  with view.area:
    panel = view.show_cluster(uid)
  return view, panel, panel.overview


def test_the_overview_first_and_its_lines(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  monkeypatch.setattr(overview, "ASK_EVERY", 1)
  _, daint, _ = with_tabs(core)
  daint.jobs["9002"].queued = True
  async def scenario(user, server):
    view, panel, ov = await overview_of(user, server, core)
    check("start_page overview: the overview shown first, Jobs not open", panel.subtabs.value == "overview" and not panel.jobs_tab.visible
          and shown(ov.card))
    ok = await until(core, lambda: core.overview_loads == [11] and "asking the cluster" in line(ov, "health"), 3)
    check("shown: asked (the tab's load started: the app's), asking said", ok, (core.overview_loads, line(ov, "health")))
    check("the name with its icon", ov.name.text == "daint" and ov.name_icon.name == "sym_o_dns", (ov.name.text, ov.name_icon.name))
    check("what the cluster is: the site's pack, SSH", line(ov, "about") == "CSCS Alps · SSH daint", line(ov, "about"))
    check("the SSH session as the header says it", "● healthy · 12 ms" in line(ov, "ssh"), line(ov, "ssh"))
    check("Jobs with its counts, Quota, Health; no Connect; Disconnect; SSH settings…", shown(ov.jobs) and ov.jobs.text == "Jobs · 1 running, 0 pending"
          and not shown(ov.no_slurm) and not shown(ov.connect) and shown(ov.disconnect) and ov.disconnect.text == "Disconnect" and shown(ov.config),
          ov.jobs.text)
    from nicegui import ui
    links = [(e.text, e.props.get("href"), e.props.get("target")) for e in ov.site.descendants() if isinstance(e, ui.link)]
    check("the site's pack and its status page and docs: links into a new browser tab", "CSCS Alps" in line(ov, "site")
          and links and all(h.startswith("https://") and t == "_blank" for _, h, t in links), links)
    check("the tooltips: the terminal's without its keys", all("(" not in OV.tip(k, web=True) for k in ("jobs", "quota", "health")))
    core.overview_done(11, info())
    ok = await until(core, lambda: "degraded" in line(ov, "health"), 2)
    check("the topic \"overview\": the answer, its health and why", ok and line(ov, "health").startswith("● degraded: "), line(ov, "health"))
    check("…its level's colour", any("text-amber-9" in e.classes for e in ov.lines["health"].descendants()))
    check("…what it is: Slurm, nodes in partitions", line(ov, "about") == "CSCS Alps · SSH daint · Slurm 23.11.4 · 20 nodes in 2 partitions (normal, debug)",
          line(ov, "about"))
    n = asked(core, 11)
    await asyncio.sleep(2.2)
    check("shown: asked again every few seconds (the app loads again when due)", asked(core, 11) >= n + 1 and core.overview_loads == [11])
    was = disconnect(user.client)
    await asyncio.sleep(0.2)
    n = asked(core, 11)
    await asyncio.sleep(2.2)
    check("its page away: not asked", asked(core, 11) == n, core.calls[-5:])
    await back(user.client, was)
    check("…back: asked again", await until(core, lambda: asked(core, 11) > n, 3))
    click(ov.jobs)
    ok = await until(core, lambda: panel.subtabs.value == "jobs" and panel.jobs_tab.visible, 2)
    check("Jobs: the job list opened and shown", ok)
    n = asked(core, 11)
    await asyncio.sleep(2.2)
    check("hidden: never asked", asked(core, 11) == n, core.calls[-5:])
    from categorykit import job
    daint.jobs["9005"] = job("9005", "waits", "PENDING", queued=True)
    server.push(11, "jobs", None)
    await asyncio.sleep(0.3)
    check("…the tab's jobs changed while hidden: not asked either", asked(core, 11) == n)
    with view.area:
      panel.close_jobs()
    ok = await until(core, lambda: panel.subtabs.value == "overview" and asked(core, 11) > n, 2)
    check("Jobs' ✕: back to the overview, asked at once", ok and not panel.jobs_tab.visible)
    ok = await until(core, lambda: ov.jobs.text == "Jobs · 1 running, 1 pending", 2)
    check("…Jobs' counts as they are now", ok, ov.jobs.text)
    server.push(11, "jobs", None)
    check("the tab's jobs changed while shown: asked", await until(core, lambda: asked(core, 11) > n + 1, 2))
    click(ov.jobs)
    check("the overview's Jobs opens it again", await until(core, lambda: panel.subtabs.value == "jobs" and panel.jobs_tab.visible, 2))
    with view.area:
      panel.close_jobs()
    choose(user, "job_list")
    check("…and the menu's Job list", await until(core, lambda: panel.subtabs.value == "jobs" and panel.jobs_tab.visible, 2))
    with view.area:
      panel.show_overview()
    click(next(e for e in ov.card.descendants() if e.props.get("data-testid") == "overview-reload"))
    ok = await until(core, lambda: ("overview_reload", 11) in core.calls and core.overview_loads == [11, 11], 2)
    check("Reload: the tab's load now (the terminal's r; the last answer shown meanwhile, as the terminal's)", ok and "degraded" in line(ov, "health"),
          core.overview_loads)
    core.overview_done(11, None)
    ok = await until(core, lambda: "did not answer" in line(ov, "health"), 2)
    check("…no answer: said, with the web's words", ok and line(ov, "health") == "the cluster did not answer (reload this view to ask again)", line(ov, "health"))
    core.overview_done(11, {**info(), "failed": True, "errors": ["sinfo: Unable to contact slurm controller"]})
    ok = await until(core, lambda: "Slurm did not answer" in line(ov, "health"), 2)
    check("…Slurm's error said", ok, line(ov, "health"))
    found = [e for e in ov.card.descendants() if e.props.get("data-testid") == "help-OverviewScreen"]
    check("its ?", len(found) == 1)
    check("no error", not errors(caplog), errors(caplog))
  core.start = "overview"
  simulate(core, scenario)


def test_the_buttons(check, core, monkeypatch, caplog):
  from test_pages import simulate
  from slurp.web import clusterinfo, quota, sshform
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  reached = []
  async def health(panel):
    reached.append(("health", panel.uid))
  async def open_quota(panel):
    reached.append(("quota", panel.uid))
  async def edit_settings(view, uid):
    reached.append(("settings", uid))
  monkeypatch.setattr(clusterinfo, "open_health", health)
  monkeypatch.setattr(quota, "open_quota", open_quota)
  monkeypatch.setattr(sshform, "edit_settings", edit_settings)
  t = core.transfer("results", core.cluster(11), None, state="queued")
  async def scenario(user, server):
    view, panel, ov = await overview_of(user, server, core)
    with view.area:
      panel.show_overview()
    await until(core, lambda: line(ov, "transfers"), 2)
    check("the tab's transfers: a line", "results: " in line(ov, "transfers") and "to " in line(ov, "transfers"), line(ov, "transfers"))
    emit(ov.lines["transfers"], "click", {})
    check("…a click: Transfers", await until(core, lambda: view.in_transfers, 2))
    with view.area:
      view.show_cluster(11)
    for testid, expected in (("overview-quota", ("quota", 11)), ("overview-info", ("health", 11)), ("overview-config", ("settings", 11))):
      click(next(e for e in ov.card.descendants() if e.props.get("data-testid") == testid))
      ok = await until(core, lambda: reached and reached[-1] == expected, 2)
      check(f"{testid}: its part's entry point for the tab", ok, reached)
    click(ov.disconnect)
    ok = await until(core, lambda: ("disconnect", 11) in core.calls, 2)
    check("Disconnect: the app's, with who did it (the views of the tab told by the app)", ok and core.xfer.told and core.xfer.told[-1][0] == 11)
    ok = await until(core, lambda: shown(ov.connect) and not shown(ov.disconnect) and not shown(ov.links), 2)
    check("…not connected now: Connect, no Disconnect, no Jobs", ok and "Not connected to daint" in line(ov, "ssh"), line(ov, "ssh"))
    check("…no health line while not connected", line(ov, "health") == "")
    click(ov.connect)
    check("Connect: the tab's (as the connect bar)", await until(core, lambda: ("connect", 11) in core.calls, 2) and panel.asked)
    check("no error", not errors(caplog), errors(caplog))
  core.start = "overview"
  simulate(core, scenario)
  check("(the transfer was there)", t is not None)


def test_not_connected_connecting_and_abort(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  _, _, jureca = with_tabs(core)
  async def scenario(user, server):
    view, panel, ov = await overview_of(user, server, core, 12)
    await until(core, lambda: "never connected" in line(ov, "ssh"), 2)
    check("not connected: why, Connect; no Jobs, no health, no Disconnect; SSH settings…", line(ov, "ssh") == "Not connected to jureca\nnever connected"
          and shown(ov.connect) and not shown(ov.links) and line(ov, "health") == "" and not shown(ov.disconnect) and shown(ov.config), line(ov, "ssh"))
    check("…not asked of the cluster (it cannot be)", 12 not in core.overview_loads)
    click(ov.connect)
    await until(core, lambda: ("connect", 12) in core.calls, 2)
    jureca.connection = types.SimpleNamespace(ready=False, state="connecting", wanted=True, error="", identity=None, latency=None,
                                              responding=lambda: None, connecting_since=0)
    core.xfer.refresh_row(jureca)
    push_row(core, server, 12, login={"session": 1, "done": False, "code": None, "may_need_user": False})
    ok = await until(core, lambda: "Connecting to jureca" in line(ov, "ssh"), 2)
    check("connecting, its login shown in this page: \"log in below\"", ok and line(ov, "ssh") == "Connecting to jureca …\nlog in below"
          and panel.login.card.visible, line(ov, "ssh"))
    check("…Abort (the login is given up), no Connect", shown(ov.disconnect) and ov.disconnect.text == "Abort" and not shown(ov.connect)
          and ov.disconnect_tip.text == OV.tip("abort", web=True))
    click(ov.disconnect)
    ok = await until(core, lambda: ("disconnect", 12) in core.calls, 2)
    check("Abort: the tab's disconnect, with who did it", ok and core.xfer.told[-1][0] == 12)
    jureca.connection = types.SimpleNamespace(ready=False, state="broken", wanted=True, error="", identity=None, latency=None,
                                              responding=lambda: None, connecting_since=0)
    jureca.login_terminal = types.SimpleNamespace(done=True, vt=types.SimpleNamespace(display=[
      "@@@@@@@@@@@@", "@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @", "Host key verification failed."]))
    core.xfer.refresh_row(jureca)
    push_row(core, server, 12, login=None)
    core.push_overview(12)
    ok = await until(core, lambda: "host key" in line(ov, "ssh"), 2)
    check("a host key that changed: said plainly", ok and "The host key of jureca changed" in line(ov, "ssh") and "ssh-keygen -R" in line(ov, "ssh"),
          line(ov, "ssh"))
    check("no error", not errors(caplog), errors(caplog))
  core.start = "overview"
  simulate(core, scenario)


def test_a_local_tab_without_slurm(check, core):
  from test_pages import simulate
  local, _, _ = with_tabs(core)
  local.no_slurm = True
  async def scenario(user, server):
    view, panel, ov = await overview_of(user, server, core, 10)
    ok = await until(core, lambda: ov.snap is not None and not shown(ov.jobs), 2)
    check("no Slurm: said in place of Jobs; Quota and Health stay", ok and shown(ov.no_slurm) and ov.no_slurm.text == OV.NO_SLURM)
    check("…not asked of the cluster (no Slurm)", 10 not in core.overview_loads)
    check("a local tab: the machine slurp runs on; no SSH line, no SSH settings…, no Disconnect", ov.name.text == "Local" and ov.name_icon.name == "sym_o_computer"
          and line(ov, "about") == "the machine slurp runs on" and line(ov, "ssh") == "" and not shown(ov.config) and not shown(ov.disconnect))
    click(ov.jobs)
    await asyncio.sleep(0.2)
    check("…its Jobs (hidden) does nothing", panel.subtabs.value == "overview")
  core.start = "overview"
  simulate(core, scenario)


def test_start_page_for_tabs_opened_afterwards(check, core):
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      daint = view.show_cluster(11)
    check("start_page jobs: Jobs first", daint.subtabs.value == "jobs" and daint.jobs_tab.visible)
    core.start = "overview" # (Options saved: the setting is the app's, read when a tab's panel is made)
    with view.area:
      jureca = view.show_cluster(12)
    check("…changed: a tab opened afterwards starts on its overview, the one open keeps what it shows",
          jureca.subtabs.value == "overview" and not jureca.jobs_tab.visible and daint.subtabs.value == "jobs")
  core.start = "jobs"
  simulate(core, scenario)


def test_the_page_gone_while_it_asks(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  hold = asyncio.Event()
  real = type(core).overview
  async def slow(self, uid, ask=True):
    await hold.wait()
    return await real(self, uid, ask)
  monkeypatch.setattr(type(core), "overview", slow)
  async def scenario(user, server):
    view, panel, ov = await overview_of(user, server, core)
    await asyncio.sleep(0.2)
    check("an ask runs", ov.asking)
    user.client.delete()
    hold.set()
    await asyncio.sleep(0.5)
    check("the page gone: its overview ended (its timer, its subscriptions)", ov.done and not ov.timer.active)
    check("…nothing logged as an error", not errors(caplog), errors(caplog))
  core.start = "overview"
  simulate(core, scenario)
