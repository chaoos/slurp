"""The list of transfers in the web UI (NiceGUI's simulated browser): the terminal's columns, rows and texts
(slurp/transferlist.py), sent only when they changed; this browser's own sort (from the order the terminal kept, never
written back) and the row chosen (a click: the note describes it, the bar acts on it); each action with the terminal's
question and messages, said to this browser; a transfer opened in its subtab (its name), which follows its name and
goes with it; Reload and the shared automatic reload."""
import time

import pytest

from nicekit import back, disconnect, emit
from transferkit import labels, shown, text_of, texts, to_transfers, until, view_of, with_tabs

pytest.importorskip("nicegui")

from slurp.transfer import endpoints as E  # noqa: E402


def click(button):
  emit(button, "click", {})

def dialog_button(user, text):
  """The button with that label in a dialog that is open"""
  from nicegui import ui
  for d in [e for e in user.client.elements.values() if isinstance(e, ui.dialog) and e.value]:
    for b in d.descendants():
      if isinstance(b, ui.button) and b.text == text:
        return b
  return None

async def answer(user, core, text):
  """Click the button of the dialog that is open"""
  await until(core, lambda: dialog_button(user, text) is not None, 2)
  click(dialog_button(user, text))

def spy(monkeypatch, manager, calls, *names):
  """The manager's actions recorded instead of made (their own tests: tests/unit/test_transfer_manager*.py)"""
  for name in names:
    monkeypatch.setattr(manager, name, lambda t, tell=None, name=name: calls.append((name, t.id)))


def test_rows_sort_and_the_row_chosen(check, core):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from slurp.config import load_config, update_config
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  update_config(transfer_sort={"column": "name", "reverse": True}) # (the order the terminal kept)
  a = core.transfer("alpha", daint, local, state="running", progress={"percent": 30.0, "rate": 12 * 2 ** 20, "eta": 125})
  b = core.transfer("beta", local, daint, state="paused", route="same-fs", runs_on="detached", progress={"percent": 60.0},
                    runs=[{"ended": time.time() - 86400 * 400, "result": "paused"}],
                    paths=["/home/me/a/very/long/path/that/goes/on/and/on/to/the/data/of/run1", "/home/me/second"])
  from slurp.state import ClusterState
  c = core.transfer("gamma", ClusterState("jedi", "jedi"), None, state="running", progress={"phase": "comparing"}, paths=["/p/x"]) # (jedi: no tab)
  d = core.transfer("delta", local, local, state="failed", message="the connection broke", progress={"percent": 80.0})
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    lst = panel.list
    table = lst.table
    rows = {r["title"]: r for r in table.rows}
    check("the nine columns of the terminal's list, the kept sort marked", [col["label"] for col in table.columns] ==
          ["Name ▼", "From", "To", "Route", "State", "Progress", "Rate", "Left", "Last run"], [col["label"] for col in table.columns])
    check("the rows in the order the terminal kept (by name, descending)", [r["title"] for r in table.rows] == ["gamma", "delta", "beta", "alpha"],
          [r["title"] for r in table.rows])
    r = rows["alpha"]
    check("a row: its ends with the dot of their tab and the path, the route, the state with its symbol, how far, how fast, how long",
          (texts(r["from"]), texts(r["to"]), r["how"], texts(r["state"]), r["progress"], r["rate"], r["left"], r["when"]) ==
          ("● daint:/data/run", "⌂ Local:/scratch/in", "rsync · relay · in slurp", "running", 0.3, "12.0 MiB/s", "2 min", ""), r)
    r = rows["beta"]
    check("…a long path shortened in its middle, more sources counted; the last run; paused as far as it got",
          texts(r["from"]) == "⌂ Local:/home/me/a/…/the/data/of/run1 +1" and r["when"].endswith(" paused") and r["when"][:2] == "20"
          and texts(r["state"]) == "paused" and r["progress"] == 0.6 and r["how"] == "rsync · same filesystem · login node", r)
    check("…an end whose tab is not open: ✕; a run that compares the files: said instead of the bar",
          texts(rows["gamma"]["from"]) == "✕ jedi:/p/x" and rows["gamma"]["comparing"] is True and rows["gamma"]["progress"] is None
          and rows["alpha"]["comparing"] is False, rows["gamma"])
    check("the summary, without the terminal's keys", lst.summary.text == "4 transfers, 2 running", lst.summary.text)
    check("the first row is the one chosen at the start: marked as the one (a radio mark, not a checkbox as the job list's marks of "
          "several), its note under the list (its state, its paths in full)",
          lst.chosen == c.id and [s["id"] for s in table.selected] == [c.id] and "<q-radio" in table.slots["body-selection"].template
          and text_of(lst.note) == "gamma: running\njedi:/p/x  →  Local:/scratch/in", (lst.chosen, text_of(lst.note)))
    emit(table, "rowClick", [{}, rows["delta"], 1])
    check("a click chooses a row: its note (why it failed)", lst.chosen == d.id and [s["id"] for s in table.selected] == [d.id]
          and text_of(lst.note) == "delta: failed · the connection broke\nLocal:/data/run  →  Local:/scratch/in", text_of(lst.note))
    emit(table, "sort", "progress")
    check("a click on a header sorts by it (Progress: the most first), the row chosen stays chosen",
          [r["title"] for r in table.rows] == ["delta", "beta", "alpha", "gamma"] and table.columns[5]["label"] == "Progress ▼"
          and table.columns[0]["label"] == "Name" and lst.chosen == d.id, [r["title"] for r in table.rows])
    emit(table, "sort", "progress")
    check("…again: the other way", [r["title"] for r in table.rows] == ["gamma", "alpha", "beta", "delta"] and table.columns[5]["label"] == "Progress ▲",
          [r["title"] for r in table.rows])
    emit(table, "sort", "state")
    check("…by State: what runs first", [r["title"] for r in table.rows] == ["alpha", "gamma", "beta", "delta"] and table.columns[4]["label"] == "State ▲",
          [r["title"] for r in table.rows])
    check("this browser's sort is not written back (the terminal's stays)", load_config().get("transfer_sort") == {"column": "name", "reverse": True},
          load_config().get("transfer_sort"))
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      there = (await to_transfers(other, core)).list
      check("another browser: its own sort (the kept one) and its own row chosen",
            [r["title"] for r in there.table.rows] == ["gamma", "delta", "beta", "alpha"] and there.chosen == c.id and lst.chosen == d.id,
            [r["title"] for r in there.table.rows])
    finally:
      await other.http_client.aclose()
    sent = table.rows
    server.push(None, "transfers", [])
    await until(core, lambda: False, 0.3)
    check("nothing changed: the rows are not sent again", table.rows is sent)
    a.progress.update(percent=55.0)
    core.manager.changed(a)
    ok = await until(core, lambda: {r["title"]: r for r in table.rows}["alpha"]["progress"] == 0.55)
    check("a transfer changed (the app pushes it): its row follows, the others as they were",
          ok and table.rows is not sent and [r["title"] for r in table.rows] == ["alpha", "gamma", "beta", "delta"], table.rows)
    e = core.transfer("epsilon", local, daint)
    ok = await until(core, lambda: len(table.rows) == 5)
    check("a transfer added (in any view): listed, the row chosen stays", ok and lst.chosen == d.id and lst.summary.text == "5 transfers, 2 running"
          and [r["title"] for r in table.rows][-1] == "epsilon", [r["title"] for r in table.rows])
    core.manager.delete_transfer(d.id) # (deleted in another view)
    ok = await until(core, lambda: len(table.rows) == 4)
    check("the row chosen is gone (deleted elsewhere): the row where it was is chosen", ok and lst.chosen == e.id
          and text_of(lst.note).startswith("epsilon: not started"), (lst.chosen, text_of(lst.note)))
    for t in (a, b, c, e):
      t.state = "new"
      core.manager.delete_transfer(t.id)
    ok = await until(core, lambda: table.rows == [])
    check("no transfers: none chosen, the terminal's words, nothing to act on", ok and lst.chosen is None and table.selected == []
          and text_of(lst.note) == "No transfers. New transfer sets one up: from one tab to another, checked first, with an estimate."
          and lst.summary.text == "0 transfers" and not any(x.enabled for x in (lst.open_button, lst.pause_button, lst.continue_button,
                                                                                lst.run_button, lst.edit_button, lst.delete_button)),
          (text_of(lst.note), lst.summary.text))
  simulate(core, scenario)


def test_the_actions_on_the_row_chosen(check, core, monkeypatch):
  from test_pages import simulate
  import slurp.web.transferwizard as wizard
  local, daint, jureca = with_tabs(core)
  run = core.transfer("running", daint, local, state="running")
  job = core.transfer("a job", daint, daint, state="running", route="same-fs", runs_on="job", run={"job": "9201"})
  paused = core.transfer("paused", daint, local, state="paused")
  new = core.transfer("new", daint, local)
  yours = core.transfer("with my login", daint, jureca, route="direct-push", runs_on="detached", options={"login": "you"})
  calls, wizards, logins = [], [], [(False, "")]
  spy(monkeypatch, core.manager, calls, "pause", "resume", "run_now")
  monkeypatch.setattr(core.manager, "login_state", lambda t, done: done(logins[-1]))
  async def open_wizard(view, source_uid=None, editing=None):
    wizards.append((source_uid, editing))
    return None
  monkeypatch.setattr(wizard, "open_wizard", open_wizard)
  import slurp.web.transfer_login as login
  asked = []
  async def log_in(view, transfer): # (the login terminal: tests/web/test_transfer_login.py; here: closed without a login)
    asked.append(transfer)
    return False
  monkeypatch.setattr(login, "log_in", log_in)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    lst = panel.list
    def choose(t):
      emit(lst.table, "rowClick", [{}, {"id": t.id}, 0])
      return [x.text for x in (lst.pause_button, lst.continue_button, lst.run_button, lst.edit_button, lst.delete_button) if x.enabled]
    check("the bar of the row chosen, with the terminal's symbols", [x.text for x in (lst.open_button, lst.pause_button, lst.continue_button,
          lst.run_button, lst.edit_button, lst.delete_button)] == ["Open", "Pause", "Continue", "Run now", "Edit…", "Delete"])
    # ---- Pause
    check("a transfer that runs: Pause (not Continue, not Run now)", choose(run) == ["Pause", "Edit…", "Delete"], choose(run))
    click(lst.pause_button)
    ok = await until(core, lambda: calls == [("pause", run.id)])
    check("Pause: paused at once (no question: it is no transfer job)", ok and dialog_button(user, "No") is None, calls)
    choose(job)
    click(lst.pause_button)
    await user.should_see("Pause the transfer job?", retries=20)
    await user.should_see("Pausing cancels Slurm job 9201 on daint. It loses its place in the queue and the time it used.")
    await answer(user, core, "No")
    await until(core, lambda: False, 0.3)
    check("Pause of a transfer job asks first, with the terminal's words; No: it goes on", calls == [("pause", run.id)], calls)
    click(lst.pause_button)
    await answer(user, core, "Pause")
    ok = await until(core, lambda: calls[-1] == ("pause", job.id))
    check("…Pause: paused", ok, calls)
    # ---- Continue, Run now
    check("a paused one: Continue, and Run now", choose(paused) == ["Continue", "Run now", "Edit…", "Delete"], choose(paused))
    click(lst.continue_button)
    ok = await until(core, lambda: calls[-1] == ("resume", paused.id))
    check("Continue: it goes on", ok, calls)
    check("one not started: Run now", choose(new) == ["Run now", "Edit…", "Delete"], choose(new))
    click(lst.run_button)
    ok = await until(core, lambda: calls[-1] == ("run_now", new.id))
    check("Run now: a run", ok, calls)
    choose(yours)
    click(lst.run_button)
    ok = await until(core, lambda: asked == [yours.id])
    check("Run now of a direct route with your login, not open: the login terminal first (closed without a login: no run)",
          ok and calls[-1] == ("run_now", new.id), (asked, calls))
    logins.append((True, "login03"))
    click(lst.run_button)
    ok = await until(core, lambda: calls[-1] == ("run_now", yours.id))
    check("…your login is open: the run", ok, calls)
    del calls[-1]
    logins.append((None, "jureca is not connected"))
    click(lst.run_button)
    ok = await until(core, lambda: calls[-1:] == [("run_now", yours.id)])
    check("…not known (its tab is not connected): the run (it waits)", ok, calls)
    # ---- Edit…
    choose(run)
    click(lst.edit_button)
    await user.should_see("pause it first: a running transfer cannot be changed")
    check("Edit… of one that runs: the terminal's refusal, no wizard", wizards == [], wizards)
    core.manager.checking.add(new.id) # (a check of it under way, any view's: Check again, Run now's check first)
    core.manager.changed(new, save=False)
    await until(core, lambda: core.transfers()["transfers"][new.id]["checking"])
    choose(new)
    click(lst.edit_button)
    await user.should_see("wait for its check to end: a transfer that is being checked cannot be changed")
    click(lst.delete_button)
    await until(core, lambda: "wait for its check to end" in user.notify.messages, 2)
    check("Edit… and Delete of one that is being checked: the terminal's refusals, no wizard, no question", wizards == []
          and user.notify.messages[-1] == "wait for its check to end" and dialog_button(user, "Delete") is None, (wizards, user.notify.messages))
    core.manager.checking.discard(new.id)
    core.manager.changed(new, save=False)
    await until(core, lambda: not core.transfers()["transfers"][new.id]["checking"])
    click(lst.edit_button)
    ok = await until(core, lambda: wizards == [(None, new.id)])
    check("Edit…: the wizard on it", ok, wizards)
    # ---- Delete
    choose(run)
    click(lst.delete_button)
    await until(core, lambda: "pause it first" in user.notify.messages, 2)
    check("Delete of one that runs: refused (pause it first), no question", user.notify.messages[-1] == "pause it first"
          and dialog_button(user, "Delete") is None and core.manager.get(run.id) is run, user.notify.messages)
    choose(new)
    click(lst.delete_button)
    await user.should_see("Delete the transfer?", retries=20)
    await user.should_see("new: its settings and its history go away. The files on both sides stay as they are.")
    await answer(user, core, "No")
    await until(core, lambda: False, 0.3)
    check("Delete asks first, with the terminal's words; No: it stays", core.manager.get(new.id) is new)
    click(lst.delete_button)
    await answer(user, core, "Delete")
    ok = await until(core, lambda: core.manager.get(new.id) is None and len(lst.table.rows) == 4)
    check("…Delete: gone from the list, and the terminal does its own part (its subtab of it)", ok and core.xfer.deleted == [new.id]
          and lst.chosen == yours.id, (core.xfer.deleted, lst.chosen))
    check("nothing of all this was said to the terminal", core.xfer.notes == [], core.xfer.notes)
    # ---- New transfer
    click(next(b for b in lst.box.descendants() if getattr(b, "text", "") == "New transfer"))
    ok = await until(core, lambda: wizards[-1] == (None, None))
    check("New transfer: the wizard", ok, wizards)
    core.rows.clear()
    click(next(b for b in lst.box.descendants() if getattr(b, "text", "") == "New transfer"))
    await user.should_see("open the tabs of the clusters first (+)")
    check("…without a cluster tab: said, with where a tab is opened", len(wizards) == 2, wizards)
  simulate(core, scenario)


def test_what_a_command_says_goes_to_this_browser(check, core):
  """Through the manager itself: a pause that does not work (its run cannot be reached) is said to the browser that
  clicked, and the transfer is as it was"""
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  t = core.transfer("detached", daint, daint, state="running", route="same-fs", runs_on="detached", run={"folder": "/nowhere"})
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    lst = (await to_transfers(user, core)).list
    click(lst.pause_button)
    ok = await until(core, lambda: any("pausing did not work" in m for m in user.notify.messages), 10)
    check("a pause that does not work: said to this browser", ok, user.notify.messages)
    check("…not to the terminal; the transfer runs as before", core.xfer.notes == [] and t.state == "running", (core.xfer.notes, t.state))
  simulate(core, scenario)


def test_a_transfer_in_its_subtab(check, core, monkeypatch):
  from test_pages import simulate
  import slurp.web.transferwizard as wizard
  local, daint, jureca = with_tabs(core)
  a = core.transfer("alpha", daint, local, state="running", progress={"percent": 30.0, "rate": 12 * 2 ** 20})
  b = core.transfer("beta", local, daint)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    lst = panel.list
    emit(lst.table, "open", a.id) # (a click on its name)
    ok = await until(core, lambda: f"transfer {a.id}" in panel.views and a.id in core.manager.shown)
    tab, box, view = panel.views.get(f"transfer {a.id}", (None, None, None))
    check("a click on its name: its subtab, with ✕, shown; the list hidden; the row chosen", ok and labels(panel.subtabs) ==
          ["All transfers", "Endpoints", "alpha"] and panel.subtabs.value == f"transfer {a.id}" and shown(box) and not shown(lst.box)
          and lst.chosen == a.id, labels(panel.subtabs))
    check("…the app is told: its details are in the snapshot, its run is looked at more often",
          core.transfers()["transfers"][a.id]["details"] is not None and core.transfers()["transfers"][b.id]["details"] is None
          and core.transfer_viewers == {panel.viewer: ((a.id,), False)}, core.transfer_viewers)
    check("…how its data flows, as a picture: the boxes of its ends (their dots, their names, what runs there), the arrow's words "
          "(not its run's rate, which changes each second), moving while it runs", "●</span> <span class='text-weight-bold'>daint</span>" in view.flow.content
          and "rsync (sends)" in view.flow.content and "<i>over slurp#39;s SSH</i>" in view.flow.content and "MiB/s" not in view.flow.content
          and "animate: true" in view.flow.content and "⌂" in view.flow.content, view.flow.content)
    a.name = "alpha, renamed"
    core.manager.changed(a)
    ok = await until(core, lambda: tab.label == "alpha, renamed")
    check("its subtab's label follows its name", ok and panel.tips[f"transfer {a.id}"].text == "alpha, renamed", tab.label)
    lst.open(a.id)
    check("opened again: the same subtab", list(panel.views) == [f"transfer {a.id}"])
    panel.show("list")
    click(lst.open_button)
    check("Open of the bar: the row chosen", panel.subtabs.value == f"transfer {a.id}")
    emit(next(x for x in tab.descendants() if x.props.get("icon") == "close"), "click.stop", {})
    ok = await until(core, lambda: a.id not in core.manager.shown)
    check("✕: its subtab closes (the transfer goes on), the list is shown; the app is told", ok and labels(panel.subtabs) ==
          ["All transfers", "Endpoints"] and shown(lst.box) and core.manager.get(a.id) is a and core.transfer_viewers == {}, labels(panel.subtabs))
    lst.open(a.id)
    lst.open(b.id)
    await until(core, lambda: list(core.manager.shown) == [b.id])
    a.state = "new"
    core.manager.delete_transfer(a.id) # (deleted, in any view)
    ok = await until(core, lambda: f"transfer {a.id}" not in panel.views)
    check("a transfer deleted: its subtab is gone, the other's stays", ok and labels(panel.subtabs) == ["All transfers", "Endpoints", "beta"]
          and list(core.manager.shown) == [b.id], labels(panel.subtabs))
    # ---- New transfer: the one added is opened
    async def open_wizard(view, source_uid=None, editing=None):
      added, _ = await core.transfer_save(E_transfer(local, daint))
      return added
    monkeypatch.setattr(wizard, "open_wizard", open_wizard)
    click(next(x for x in lst.box.descendants() if getattr(x, "text", "") == "New transfer"))
    ok = await until(core, lambda: "added" in labels(panel.subtabs))
    check("New transfer, added: its subtab opens in this browser", ok and panel.subtabs.value.startswith("transfer "), labels(panel.subtabs))
    # ---- Edit…, saved: opened too (as the terminal does after Save)
    async def open_wizard(view, source_uid=None, editing=None): # noqa: F811
      return editing
    monkeypatch.setattr(wizard, "open_wizard", open_wizard)
    panel.show("list")
    emit(lst.table, "rowClick", [{}, {"id": b.id}, 0])
    panel.close_view(f"transfer {b.id}")
    click(lst.edit_button)
    ok = await until(core, lambda: panel.subtabs.value == f"transfer {b.id}")
    check("Edit…, saved: its subtab opens in this browser", ok and shown(panel.views[f"transfer {b.id}"][1]) and lst.chosen == b.id, panel.subtabs.value)
    async def open_wizard(view, source_uid=None, editing=None): # noqa: F811
      return None
    monkeypatch.setattr(wizard, "open_wizard", open_wizard)
    panel.show("list")
    click(lst.edit_button)
    await until(core, lambda: False, 0.3)
    check("…cancelled: the list stays", panel.subtabs.value == "list", panel.subtabs.value)
    view_of(user).client.delete()
    ok = await until(core, lambda: len(core.manager.shown) == 0 and core.transfer_viewers == {})
    check("the page gone: the app is told that it shows nothing any more", ok, core.transfer_viewers)
  simulate(core, scenario)


def E_transfer(src, dst):
  from slurp.transfer import model as M
  ref = lambda c, **more: {"endpoint": E.tab_id(c), "name": c.name, "tab": M.tab_ref(c), **more}
  return M.Transfer(M.new_id(), "added", ref(src, paths=["/a"]), ref(dst, path="/b"))


def test_reload_and_the_shared_automatic_reload(check, core):
  from nicegui import ui
  from test_pages import simulate
  local, daint, jureca = with_tabs(core)
  core.transfer("alpha", daint, local)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    lst = panel.list
    lst.tick()
    check("the countdown to the next automatic reload, while the list is shown", lst.timer.active and lst.countdown.props.get("icon") == "sym_o_refresh"
          and ":" in lst.countdown.text, lst.countdown.text)
    tips = [x.text for x in lst.box.descendants() if isinstance(x, ui.tooltip) and x.props.get("target") == f"#{lst.countdown.html_id}"]
    check("…its tooltip: the job list's words", tips == ["the next automatic refresh of this view (a click: automatic refreshing off, or on again)"], tips)
    click(next(x for x in lst.box.descendants() if getattr(x, "text", "") == "Reload"))
    ok = await until(core, lambda: core.transfers()["reloaded"] > 0)
    check("Reload: the transfers are asked again (all of them)", ok and core.manager.last_reload() > 0, core.transfers()["reloaded"])
    core.manager.reloaded.clear()
    lst.shown_at = time.time() - 10 ** 6 # (its time is up)
    was = disconnect(user.client)
    await until(core, lambda: not core.transfers()["reloaded"])
    lst.tick()
    await until(core, lambda: False, 0.2)
    check("…not while its page is away", core.manager.last_reload() == 0 and not lst.reloading, core.manager.reloaded)
    await back(user.client, was)
    lst.tick()
    ok = await until(core, lambda: core.manager.last_reload() > 0)
    check("the automatic reload when its time is up", ok, core.manager.reloaded)
    from slurp import joblist
    every = joblist.refresh_seconds()
    asked = []
    refresh_due = core.transfers_refresh_due
    async def due(tids=None):
      asked.append(tids)
      return await refresh_due(tids)
    core.transfers_refresh_due = due
    lst.shown_at = time.time() - 10 ** 6 # (its own time is up again…)
    core.manager.reloaded.clear()
    core.manager.reload() # (…and another view reloads: the terminal's Reload, another browser's)
    await until(core, lambda: core.transfers()["reloaded"] > 0)
    lst.tick()
    await until(core, lambda: False, 0.2)
    left = lst.countdown.text.split(":")
    check("another view reloaded: this list's countdown counts from that reload, and it does not ask again",
          asked == [] and len(left) == 2 and every - 3 <= int(left[0]) * 60 + int(left[1]) <= every, (lst.countdown.text, every, asked))
    del core.transfers_refresh_due
    panel.show("endpoints")
    check("another subtab shown: the list's timer rests", not lst.timer.active)
    panel.show("list")
    check("…shown again: it runs", lst.timer.active)
  simulate(core, scenario)
