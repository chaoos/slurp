"""The list of transfers and the Transfers tab as data (slurp/transferlist.py), for both frontends: without Textual and
without Rich: the columns, the sort and its headers, the rows, the summary with the frontend's own hint, the note, the
tab's label and whether it is there, what Pause, Continue, Run now, Edit… and Delete ask and refuse"""
import time

from slurp import transferlist as TL, transferview as TV
from slurp.transfer import model as M

HERE = {"name": "Local", "mark": "⌂", "style": "green", "remote": False}
JEDI = {"name": "jedi", "mark": "●", "style": "bold green", "remote": True}


def transfer(name, state="new", created=0.0, **fields):
  src = {"endpoint": "local", "name": "Local", "tab": {"destination": None, "name": "Local"}, "paths": [f"/data/{name}"]}
  dst = {"endpoint": "tab:jedi", "name": "jedi", "tab": {"destination": "jedi", "name": "jedi"}, "path": f"/scratch/{name}"}
  return M.Transfer(M.new_id(), name, src, dst, state=state, created=created, **fields)


def some():
  now = time.time()
  a = transfer("alpha", "running", 1.0, route="relay", runs_on="slurp", progress={"percent": 45.0, "rate": 3 * 2**20, "eta": 200, "phase": "copying"})
  b = transfer("Beta", "done", 2.0, route="direct-push", runs_on="job", progress={"percent": 12.0},
               runs=[{"started": now - 100, "ended": now - 50, "result": "done"}])
  c = transfer("gamma", "failed", 3.0, route="same-fs", runs_on="detached", message="the run did not start: no rsync on jedi",
               runs=[{"started": now - 30, "ended": now - 20, "result": "failed"}])
  d = transfer("delta", "new", 4.0)
  return a, b, c, d


def test_columns(check):
  check("the columns, in their order", TL.COLUMNS == [("name", "Name"), ("from", "From"), ("to", "To"), ("how", "Route"), ("state", "State"),
                                                    ("progress", "Progress"), ("rate", "Rate"), ("left", "Left"), ("when", "Last run")])
  check("every state of the model has its place in the order by state", set(M.STATES) <= set(TL.STATE_ORDER))


def test_sort(check):
  a, b, c, d = some()
  names = lambda order: [t.name for t in TL.ordered([d, c, b, a], order)]
  check("no column: as they are given (the store's order: as they were made)", names(("", False)) == ["delta", "gamma", "Beta", "alpha"])
  check("by name, whatever its case", names(("name", False)) == ["alpha", "Beta", "delta", "gamma"] and names(("name", True)) == ["gamma", "delta", "Beta", "alpha"])
  check("by state: under way first, then failed, done, not started", names(("state", False)) == ["alpha", "gamma", "Beta", "delta"], names(("state", False)))
  check("by progress, the most first: done is 100 %, none last", names(("progress", True)) == ["Beta", "alpha", "delta", "gamma"], names(("progress", True)))
  check("by rate: only what runs has one", names(("rate", True))[0] == "alpha" and names(("left", False))[0] == "alpha")
  check("by the last run, the latest first; never run: last, in the order they were made", names(("when", True)) == ["gamma", "Beta", "delta", "alpha"],
        names(("when", True)))
  check("by route", names(("how", False)) == ["Beta", "alpha", "delta", "gamma"], [TV.route_text(t) for t in (a, b, c, d)])
  check("equal: in the order they were made", [t.name for t in TL.ordered([d, a], ("to", False))] == ["alpha", "delta"]
        and [t.name for t in TL.ordered([transfer("x", created=2.0), transfer("x", created=1.0)], ("name", False))] == ["x", "x"])
  two = [transfer("same", created=2.0), transfer("same", created=1.0)]
  check("…also the same name", [t.created for t in TL.ordered(two, ("name", False))] == [1.0, 2.0])
  check("a column it does not know: as they were made", [t.name for t in TL.ordered([d, a], ("odd", False))] == ["alpha", "delta"])


def test_header_clicks(check):
  check("a click on a header: sorted by it, ascending", TL.next_sort("name", ("", False)) == ("name", False)
        and TL.next_sort("state", ("name", True)) == ("state", False))
  check("…these from the most first", all(TL.next_sort(c, ("name", False)) == (c, True) for c in TL.SORT_FIRST_DOWN)
        and TL.SORT_FIRST_DOWN == ("progress", "rate", "when"))
  check("the same header again: the other way", TL.next_sort("name", ("name", False)) == ("name", True) and TL.next_sort("when", ("when", True)) == ("when", False))
  check("the header of the column it is sorted by: marked", TL.header_label("name", "Name", "name", False) == "Name ▲"
        and TL.header_label("name", "Name", "name", True) == "Name ▼" and TL.header_label("to", "To", "name", True) == "To"
        and TL.header_label("to", "To", "", False) == "To")


def test_kept_sort(check):
  from slurp.config import update_config
  check("nothing kept: no column", TL.kept_sort() == ("", False), TL.kept_sort())
  update_config(transfer_sort={"column": "when", "reverse": True})
  check("kept in the config (the terminal writes it)", TL.kept_sort() == ("when", True), TL.kept_sort())


def test_rows(check):
  a, b, c, d = some()
  a.source["paths"] = ["/data/alpha", "/data/more"]
  ends = lambda t: (HERE, None if t is c else JEDI)
  rows = TL.list_rows([a, b, c, d], ends)
  check("a row for each, in the order given, its id and every column", [r["id"] for r in rows] == [a.id, b.id, c.id, d.id]
        and all(set(r) == {"id", "comparing", *(k for k, _ in TL.COLUMNS)} for r in rows), [sorted(r) for r in rows][:1])
  r = rows[0]
  check("running: its name bold, its ends with their dots and paths", r["name"] == [("alpha", "bold")]
        and r["from"] == [("⌂", "green"), (" Local:", ""), ("/data/alpha", "cyan"), (" +1", "dim")]
        and r["to"] == [("●", "bold green"), (" jedi:", ""), ("/scratch/alpha", "cyan"), ("", "dim")], (r["from"], r["to"]))
  check("…its route, its state with its icon's name", r["how"] == "rsync · relay · in slurp" and r["state"] == [("running", "icon bold green"), ("running", "bold green")],
        (r["how"], r["state"]))
  check("…how far, how fast, how long still", r["progress"] == 45.0 and not r["comparing"] and r["rate"] == "3.0 MiB/s" and r["left"] == "3 min" and r["when"] == "",
        (r["progress"], r["rate"], r["left"], r["when"]))
  r = rows[1]
  check("done: 100 %, no rate, when its last run ended and how", r["progress"] == 100.0 and r["rate"] == "" and r["left"] == ""
        and r["when"] == f"{TV.when_text(b.runs[-1]['ended'])} done" and r["how"] == "rsync · direct · transfer job", r)
  r = rows[2]
  check("failed, its destination's tab closed: its cross, no bar (it never moved), its last run failed", r["to"][0] == ("✕", "red") and r["progress"] is None
        and r["when"].endswith(" failed") and r["state"] == [("failed", "icon bold red"), ("failed", "bold red")], r)
  check("not started: nothing more", (rows[3]["progress"], rows[3]["rate"], rows[3]["left"], rows[3]["when"]) == (None, "", "", "")
        and rows[3]["state"][1] == ("not started", "dim"))
  a.progress["phase"] = "comparing"
  check("a run that compares the files: said instead of the bar", TL.list_rows([a], ends)[0]["comparing"] is True)
  a.state = "paused"
  r = TL.list_rows([a], ends)[0]
  check("paused: as far as it got, no rate, not comparing", r["progress"] == 45.0 and r["rate"] == "" and r["left"] == "" and not r["comparing"], r)
  check("sorted as the list is", [r["id"] for r in TL.list_rows([a, b, c, d], ends, ("name", True))] == [c.id, d.id, b.id, a.id])
  check("no transfers: no rows", TL.list_rows([], ends) == [])


def test_summary_and_note(check):
  a, b, c, d = some()
  check("the summary with the terminal's hint (its keys)", TL.summary([a, b, c, d])
        == "4 transfers, 1 running · Enter: its details · p pause, c continue, s run now, e edit, Del delete", TL.summary([a, b, c, d]))
  check("…with a frontend's own words, or none", TL.summary([a, b], " · a click on a name: its details") == "2 transfers, 1 running · a click on a name: its details"
        and TL.summary([b], "") == "1 transfer" and TL.summary([], "") == "0 transfers")
  check("the note of one that failed: its name, its state, why, then its paths in full", TL.note_parts(c) == [
    ("gamma", "bold"), (": ", ""), ("failed", "icon bold red"), ("failed", "bold red"), (" · the run did not start: no rsync on jedi", ""),
    ("\nLocal:/data/gamma  →  jedi:/scratch/gamma", "dim")], TL.note_parts(c))
  a.source["paths"] = ["/data/alpha", "/data/more"]
  check("…nothing to say: its state only; several sources: all", TV.plain(TL.note_parts(a)) == "alpha: running\nLocal:/data/alpha, /data/more  →  jedi:/scratch/alpha",
        TV.plain(TL.note_parts(a)))
  check("no transfer chosen (none there): how to set one up", TL.note_parts(None)
        == [("No transfers. New transfer sets one up: from one tab to another, checked first, with an estimate.", "dim")])


def test_tab(check):
  a, b, c, d = some()
  check("the tab's label: its icon's name, Transfers", TL.tab_label([b, c, d]) == [("transfer", "icon"), ("Transfers", "")], TL.tab_label([b, c, d]))
  check("one runs: how far", TL.tab_label([a, b]) == [("transfer", "icon"), ("Transfers", ""), (" · 1 running · 45 %", "bold")], TL.tab_label([a, b]))
  e = transfer("eps", "starting")
  check("several under way (starting and pausing count): how many; the percent only when one of them has one",
        TL.tab_label([a, e])[2] == (" · 2 running · 45 %", "bold") and TL.tab_label([a, e, transfer("z", "running", progress={"percent": 5.0})])[2] == (" · 3 running", "bold"),
        TL.tab_label([a, e]))
  check("none runs, some wait", TL.tab_label([transfer("q", "queued"), transfer("w", "waiting"), d]) == [("transfer", "icon"), ("Transfers", ""), (" · 2 waiting", "")])
  check("the tab is there while transfers or defined endpoints exist", TL.tab_wanted([a], []) and TL.tab_wanted([], ["an endpoint"]) and not TL.tab_wanted([], []))
  check("New transfer without a cluster tab: said, with the frontend's way to open one", TL.no_tabs() == "open the tabs of the clusters first (+)"
        and TL.no_tabs(" (the + button in slurp's terminal)") == "open the tabs of the clusters first (the + button in slurp's terminal)")


def test_actions(check):
  a, b, c, d = some()
  job = transfer("job", "queued", runs_on="job", run={"job": "4242"})
  asked = TL.pause_question(job, "jedi")
  check("Pause of a transfer job: asked first, naming the job and its cluster", asked is not None and asked[0] == "Pause the transfer job?" and asked[2] == "Pause"
        and asked[1] == ("Pausing cancels Slurm job 4242 on jedi. It loses its place in the queue and the time it used. Files already copied stay.\n\n"
                         "Continue submits a new job, which waits in the queue again."), asked)
  check("…its cluster not known: a question mark", "on ?." in TL.pause_question(job, "")[1])
  job.state = "paused"
  check("…not under way, or not submitted yet, or no job: paused at once", TL.pause_question(job, "jedi") is None and TL.pause_question(a, "jedi") is None
        and TL.pause_question(transfer("j2", "starting", runs_on="job"), "jedi") is None)
  check("Pause: one under way, or one that waits for its tabs", TL.can_pause(a) and TL.can_pause(transfer("w", "waiting")) and TL.can_pause(transfer("q", "queued"))
        and not any(TL.can_pause(t) for t in (b, c, d, job)))
  check("Continue: only a paused one", TL.can_continue(job) and not any(TL.can_continue(t) for t in (a, b, c, d)))
  check("Run now: not while it runs or waits", not TL.can_run_now(a) and not TL.can_run_now(transfer("w", "waiting")) and all(TL.can_run_now(t) for t in (b, c, d, job)))
  you = transfer("you", route="direct-push", runs_on="detached", options={"login": "you"})
  check("your login first: a direct route with your login, not as a job", TL.needs_login(you) and not TL.needs_login(transfer("k", route="direct-pull", options={"login": "key"}))
        and not TL.needs_login(transfer("j", route="direct-push", runs_on="job", options={"login": "you"})) and not TL.needs_login(transfer("r", route="relay", options={"login": "you"})))
  check("Edit…: not one that runs, with why (the words Save uses too)", TL.edit_refusal(a) == "pause it first: a running transfer cannot be changed"
        and TL.edit_refusal(b) == "" and TL.edit_refusal(transfer("w", "waiting")) == "")
  check("Delete: not one that runs", TL.delete_refusal(a) == "pause it first" and TL.delete_refusal(c) == "")
  check("…asked first, saying what stays", TL.delete_question(c) == ("Delete the transfer?", "gamma: its settings and its history go away. The files on both sides "
                                                                     "stay as they are.", "Delete"))
