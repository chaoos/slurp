"""The runs of a transfer in the web UI (NiceGUI's simulated browser; web/transfer_runs.py): the list, the last run
first, with the terminal's columns, and one run (its facts, rsync's statistics, its errors, its events), both inside the
transfer's subtab, in place of its details: ← Back returns (a run: to the list; the list: to the transfer)."""
import pytest

from nicekit import emit
from transferkit import shown, text_of, to_transfers, until, view_of, with_tabs

pytest.importorskip("nicegui")

from slurp import transferview as TV  # noqa: E402
from slurp.transfer import model as M  # noqa: E402


def click(element):
  emit(element, "click", {})

def back(box):
  """The ← Back of a box that is shown"""
  from nicegui import ui
  return next(b for b in box.descendants() if isinstance(b, ui.button) and b.text == "← Back")

def grid(element):
  """A grid of labels and values as pairs"""
  texts = [x.text for x in element.default_slot.children]
  return list(zip(texts[::2], texts[1::2]))


def test_the_runs_and_one_run(check, core, monkeypatch):
  from test_pages import simulate
  from test_transfer_page import opened
  import slurp.web.jobview as jobview
  local, daint, jureca = with_tabs(core)
  first, second = 1_700_000_000.0, 1_700_003_600.0
  runs = [{"number": 1, "started": first, "ended": first + 30, "result": "failed", "bytes": 2 ** 20, "files": 3, "rate": 2 ** 15, "route": "relay",
           "runs_on": "slurp", "message": "the connection broke", "host": "login03"},
          {"number": 2, "started": second, "ended": second + 65, "result": "done", "bytes": 5 * 2 ** 20, "total": 5 * 2 ** 20, "files": 12,
           "rate": 2 ** 16, "route": "same-fs", "runs_on": "job", "job": "4711", "folder": "/scratch/.slurp/x", "sources": ["/data/run"],
           "dest": "/scratch/in", "options": {"checksum": True}, "stats": {"files": 14, "transferred": 0, "total_size": 5 * 2 ** 20},
           "errors": ["a: denied"], "error_count": 3, "events": [[second, "run started (same filesystem, transfer job)"], [second + 65, "done"]]}]
  t = core.transfer("twice", local, local, route="same-fs", runs_on="job", state="done", runs=runs, runs_total=2)
  jobs = []
  monkeypatch.setattr(jobview, "open_asked_job", lambda panel, jid, title=None: jobs.append((panel.uid, jid, title)))
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    browser = view_of(user)
    panel, view = await opened(user, core, t)
    r = view.runs
    button = view.buttons["runs"]
    check("the Runs field: how many, how they ended, the last one; neither the list nor a run is shown", button.enabled and button.text ==
          f"ran 2 times (1 failed, 1 done) · last: {TV.when_text(second + 65)} done · show all …" and button.tip.text ==
          "all its runs: when, how long, how they ended (a click on one: its details)" and not shown(r.list_box) and not shown(r.run_box), button.text)
    click(button)
    await until(core, lambda: shown(r.list_box))
    check("a click on it: the list of its runs in its subtab, in place of its details", shown(r.list_box) and not shown(view.box) and not shown(r.run_box)
          and panel.subtabs.value == f"transfer {t.id}")
    check("…titled with its name and the field's words, how a run opens (no key)", text_of(r.title) ==
          f"twice: ran 2 times (1 failed, 1 done) · last: {TV.when_text(second + 65)} done · a click: the details of a run", text_of(r.title))
    check("…the terminal's columns", [c["label"] for c in r.table.columns] ==
          ["#", "Started", "Ended", "Took", "Result", "Copied", "Files", "Rate", "Route", "Job / host", "Message"])
    rows = r.table.rows
    check("…the last run first; a run's cells", [row["n"] for row in rows] == ["2", "1"] and {k: rows[0][k] for k in
          ("started", "took", "result", "result_c", "bytes", "files", "rate", "how", "where")} ==
          {"started": TV.stamp(second), "took": "65 s", "result": "done", "result_c": "text-green-8", "bytes": "5.0 MiB", "files": "12",
           "rate": "64.0 KiB/s", "how": "rsync · same filesystem · transfer job", "where": "job 4711"}, rows[0])
    check("…a failed one: its colour, its host, why", (rows[1]["result"], rows[1]["result_c"], rows[1]["where"], rows[1]["message"]) ==
          ("failed", "text-red-8 text-weight-bold", "login03", "the connection broke"), rows[1])
    sent = r.table.rows
    core.manager.changed(t)
    await until(core, lambda: False, 0.3)
    view.tick()
    check("drawn again each second: the rows are sent only when a run came", r.table.rows is sent)
    emit(r.table, "rowClick", [{}, {"key": rows[0]["key"]}, 0])
    await until(core, lambda: shown(r.run_box))
    check("a click on a run: its details, in place of the list", shown(r.run_box) and not shown(r.list_box) and not shown(view.box)
          and text_of(r.head) == "Run 2 of twice  done", text_of(r.head))
    facts = dict(grid(r.facts))
    check("…its facts: when, how long, what it copied of how much, its route, where it ran, its folder, from where into where, its options",
          list(facts) == ["Started", "Ended", "Took", "Copied", "Route", "Ran on", "Its folder", "From", "Into", "Options"]
          and facts["Copied"] == "5.0 MiB of 5.0 MiB, 12 files, 64.0 KiB/s on average" and facts["Ran on"] == "job 4711"
          and facts["Route"] == f"{M.ROUTES['same-fs']}, {M.RUNS_ON['job']}" and facts["Its folder"] == "/scratch/.slurp/x"
          and facts["Into"] == "/scratch/in" and facts["Options"] == "checksums", facts)
    check("…rsync's statistics", grid(r.stats) == [("files and folders", "14"), ("files copied", "0"), ("total size", "5.0 MiB")]
          and r.stats.visible and not r.no_stats.visible, grid(r.stats))
    check("…its errors: how many, those kept; its events", r.errors_title.visible and r.errors.text == "3 errors, the first 1:\na: denied"
          and r.events.text == f"{TV.stamp(second)}  run started (same filesystem, transfer job)\n{TV.stamp(second + 65)}  done", r.errors.text)
    check("…Its job, for a run that had one", r.job.visible)
    click(r.job)
    ok = await until(core, lambda: jobs == [(10, "4711", "twice")])
    check("Its job of a run: that run's job, in the tab of its cluster", ok and not browser.in_transfers and browser.shown == 10, jobs)
    await to_transfers(user, core)
    check("back in Transfers: its subtab still shows the run", shown(r.run_box))
    click(back(r.run_box))
    check("← Back: the list of its runs", shown(r.list_box) and not shown(r.run_box) and not shown(view.box))
    emit(r.table, "rowClick", [{}, {"key": rows[1]["key"]}, 0])
    await until(core, lambda: shown(r.run_box))
    check("an older run: no job, no statistics (said), no errors, no events", text_of(r.head) == "Run 1 of twice  failed · the connection broke"
          and not r.job.visible and not r.stats.visible and r.no_stats.visible and r.no_stats.text == "none (it ended before rsync said them)"
          and not r.errors_title.visible and r.events.text == "none" and dict(grid(r.facts))["Options"] == "—", text_of(r.head))
    t.runs = [runs[1]] # (pushed out of the history by newer runs)
    core.manager.changed(t)
    ok = await until(core, lambda: text_of(r.head) == "This run is no longer in the history.")
    check("a run that is no longer in the history: said", ok and not r.facts.visible, text_of(r.head))
    click(back(r.run_box))
    ok = await until(core, lambda: [row["n"] for row in r.table.rows] == ["2"])
    check("← Back: the list, as it is now", ok and shown(r.list_box))
    click(back(r.list_box))
    check("← Back: the transfer", shown(view.box) and not shown(r.list_box) and not shown(r.run_box) and view.mode == "details")
    never = core.transfer("never", local, local)
    panel, other = await opened(user, core, never)
    click(other.buttons["runs"])
    check("a transfer that never ran: nothing to show", other.buttons["runs"].text == "never ran yet" and not other.buttons["runs"].enabled
          and shown(other.box) and other.mode == "details")
  simulate(core, scenario)
