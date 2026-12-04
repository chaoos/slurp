"""Quota of a tab in a browser (web/quota.py; NiceGUI's simulated browser), against what the app's quota() answers (the
answer's rows made by storageview from a quota_info answer, as the app's command makes them): from the ☰ menu and the
overview; "asking the filesystems …" while it asks, the table with a bar per usage coloured by how full and its share,
"no limit", the notes (the storage directories, the site's command, the errors), Reload, not connected, an error; its
ask aborted when it closes and when its page goes (quota_stop); one per page; its ?; gone with its tab."""
import asyncio
import logging
from datetime import datetime

import pytest

from categorykit import choose, opened, until
from endpointkit import button, by_testid, dialogs, text_of, top
from nicekit import emit
from overviewkit import errors, with_tabs

pytest.importorskip("nicegui")

from slurp import storageview as SV  # noqa: E402


def quota_info():
  """quota_info()'s answer: the lab's (50 GiB of 100 GiB, soft 80; 600,000 of 1,000,000 files), a group's over its
  limit, a filesystem without limits"""
  e = lambda fs, kind, name, kb, soft, hard, files, fsoft, fhard, over=False: {
    "filesystem": fs, "kind": kind, "name": name, "kb": kb, "kb_soft": soft, "kb_hard": hard, "files": files, "files_soft": fsoft,
    "files_hard": fhard, "over": over}
  return {"entries": [e("/scratch", "user", "me", 50 * 2**20, 80 * 2**20, 100 * 2**20, 600_000, 0, 1_000_000),
                      e("/project", "group", "proj", 95 * 2**20, 0, 100 * 2**20, 10, 0, 0, over=True),
                      e("/home", "user", "me", 1024, 0, 0, 5, 0, 0)],
          "dirs": {"SCRATCH": "/scratch/me", "HOME": "/users/me"}, "site": "your project quota: fine", "errors": ["quota: not on /store"],
          "time": datetime(2026, 12, 2, 10, 11, 12)}

def answer():
  """quota()'s answer, as the app's command makes it"""
  info = quota_info()
  return {"title": SV.quota_title("daint", False, info), "columns": SV.QUOTA_COLUMNS, "rows": SV.quota_rows(info),
          "notes": SV.quota_notes(info), "time": "10:11:12"}

def title(d):
  return by_testid(d, "quota-title").text

def body(d):
  return text_of(by_testid(d, "quota-info"))

def stops(core):
  return [c for c in core.calls if c[0] == "quota_stop"]

def asks(core):
  return [c for c in core.calls if c[0] == "quota"]


def test_quota(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  core.quota_hold = asyncio.Event()
  core.quota_answer = answer()
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    choose(user, "quota")
    ok = await until(core, lambda: dialogs(user) and by_testid(top(user), "quota-title") is not None and asks(core), 2)
    d = top(user)
    viewer = (user.client.id, "quota")
    check("the menu's Quota: its dialog, asked for the tab with the page's viewer", ok and asks(core) == [("quota", 11, viewer)], core.calls[-3:])
    check("…while it asks: loading, asking the filesystems (in the background)", title(d) == "Quota on daint · loading …"
          and body(d) == SV.QUOTA_ASKING, (title(d), body(d)))
    check("its ?", by_testid(d, "help-QuotaScreen") is not None)
    check("it only shows: a click beside it closes it", "no-backdrop-dismiss" not in d.props and "persistent" not in d.props)
    core.quota_hold.set()
    ok = await until(core, lambda: "/scratch" in body(d), 2)
    check("the answer: the title as of when", ok and title(d) == "Quota on daint · as of 10:11:12", title(d))
    head = [e.text for e in by_testid(d, "quota-table").default_slot.children[:10]]
    check("…the table's columns: the terminal's", head == [c for c, _ in SV.QUOTA_COLUMNS], head)
    text = body(d)
    check("…the rows: used, limit (soft), files", all(t in text for t in ("user me", "50.0 GiB", "100.0 GiB (soft 80.0 GiB)", "600,000", "1,000,000")), text)
    from nicegui import ui
    bars = [e for e in by_testid(d, "quota-table").descendants() if isinstance(e, ui.linear_progress)]
    check("…a bar per usage with a limit, coloured by how full (50 %: green, 60 %: green, 95 %: red)",
          [(round(b.value, 2), b.props.get("data-level")) for b in bars] == [(0.5, "green"), (0.6, "green"), (0.95, "red")],
          [(b.value, b.props.get("data-level")) for b in bars])
    check("…its share: 50%, 60%, 95%; no limit said", all(t in text for t in ("50%", "60%", "95%", "no limit")))
    over = [e for e in by_testid(d, "quota-table").descendants() if getattr(e, "text", "") == "/project"]
    check("…a quota exceeded: its filesystem in bold red", over and "text-red-8" in over[0].classes and "text-weight-bold" in over[0].classes)
    output = by_testid(d, "quota-output")
    check("…the notes: the directories, the site's command, the errors", all(t in text for t in ("$SCRATCH = /scratch/me", "Output of the site's quota command",
          "quota: not on /store")))
    check("…the site's command's output as code, as it printed it", output is not None and output.content == "<pre class='slurp-output'>your project quota: fine</pre>",
          output.content if output is not None else None)
    core.quota_hold.clear()
    emit(button(d, "Reload"), "click", {})
    await until(core, lambda: len(asks(core)) == 2, 2)
    emit(button(d, "Reload"), "click", {})
    await until(core, lambda: False, 0.2)
    check("Reload: asked again (not twice while it asks), loading said; the last answer stays, dimmed", len(asks(core)) == 2
          and title(d) == "Quota on daint · loading …" and "$SCRATCH = /scratch/me" in body(d) and "slurp-busy" in by_testid(d, "quota-info").classes)
    emit(button(d, "Close"), "click", {})
    ok = await until(core, lambda: not dialogs(user) and stops(core) == [("quota_stop", viewer)], 2)
    check("Close while it asks: its ask aborted (quota_stop)", ok, stops(core))
    core.quota_hold.set()
    await until(core, lambda: False, 0.2)
    check("…its answer after: nothing (nothing logged)", not errors(caplog), errors(caplog))
    core.quota_hold = None
    core.quota_answer = {"not_connected": SV.not_connected(core.cluster(12))}
    with view.area:
      panel = view.show_cluster(12)
    with view.area:
      panel.show_overview()
    emit(by_testid(panel.overview.card, "overview-quota"), "click", {})
    ok = await until(core, lambda: dialogs(user) and "Not connected" in body(top(user)), 2)
    d = top(user)
    check("the overview's Quota of a tab not connected: said in bold yellow, the terminal's words", ok and body(d) == SV.not_connected(core.cluster(12))
          and any("text-amber-9" in e.classes and "text-weight-bold" in e.classes for e in by_testid(d, "quota-info").descendants())
          and title(d) == "Quota on jureca · ", (title(d), body(d)))
    check("…a dialog of the page, not of the overview's box", d not in panel.fixed["overview"].descendants())
    emit(button(d, "Close"), "click", {})
    await until(core, lambda: not dialogs(user), 2)
    await until(core, lambda: False, 0.1)
    core.quota_answer = {"error": "lfs: command failed"}
    choose(user, "quota")
    ok = await until(core, lambda: dialogs(user) and "lfs" in body(top(user)), 2)
    check("an error: said in red", ok and any("text-red-8" in e.classes for e in by_testid(top(user), "quota-info").descendants()))
    check("no error logged", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_gone_with_its_tab_and_its_page(check, core, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  _, daint, _ = with_tabs(core)
  core.quota_hold = asyncio.Event()
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    choose(user, "quota")
    await until(core, lambda: dialogs(user) and asks(core), 2)
    choose(user, "quota")
    await until(core, lambda: False, 0.2)
    check("one per page", len(dialogs(user)) == 1 and len(asks(core)) == 1)
    core.xfer.close_cluster(daint, by="w2")
    server.push(None, "tabs", core.tabs())
    ok = await until(core, lambda: not dialogs(user) and stops(core), 2)
    check("its tab closed by another view: it goes, its ask aborted", ok, core.calls[-3:])
    with view.area:
      view.show_cluster(10)
    choose(user, "quota")
    await until(core, lambda: dialogs(user) and len(asks(core)) == 2, 2)
    n = len(stops(core))
    user.client.delete()
    ok = await until(core, lambda: len(stops(core)) > n, 2)
    check("its page gone while it asks: its ask aborted (quota_stop), nothing logged as an error", ok and not errors(caplog), errors(caplog))
    core.quota_hold.set()
    await until(core, lambda: False, 0.2)
    check("…its answer after: nothing", not errors(caplog), errors(caplog))
  simulate(core, scenario)
