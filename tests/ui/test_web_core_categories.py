"""The app's side of the categories window in a browser (ui/webcore_actions.py), against the real app: what the window
reads of a tab at once (its categories, its jobs, the ones in no category, whether the cluster can be reached), the
categories read again from the file, the jobs of a category asked of Slurm in a worker bound to the TAB's connection
(never the terminal's active one), a newer ask of the same page aborting the one before, a change made by a browser
(the rules' ops too) as the terminal makes it."""
import asyncio
import threading

from slurp import categoryview as CV
from slurp.cluster import categories as cat, remote
from slurp.cluster.jobs import Job
from slurp.ui.app import Slurp

from test_web_core_tabs import said, until, web_runs


def job(jid, name="run", state="COMPLETED"):
  return Job({"JobID": jid, "JobName": name, "State": state, "Submit": "2026-11-30T10:00:00", "End": "2026-11-30T11:00:00",
              "NNodes": "1", "Elapsed": "01:00:00", "Timelimit": "02:00:00", "Start": "2026-11-30T10:00:00", "ElapsedRaw": "3600", "AllocCPUS": "4", "AllocTRES": "", "Partition": "p",
              "Account": "a", "User": "me", "ExitCode": "0:0"})


def test_categories_from_a_browser(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      core, pushed, _server = web_runs(app)
      local = app.clusters[0]
      check("before the categories are read: an empty store, said", (await core.category_facts(local.uid))["read"] is False)
      local.slurm_cluster = "lab"
      store = cat.Store("lab")
      store.assign(["100"], "proj/a", {"100": "ci-1"})
      local.categories = store
      local.jobs = {j.jid: j for j in (job("100", "ci-1"), job("101", "ci-2"), job("102_1", "arr"), job("102_2", "arr"))}
      facts = await core.category_facts(local.uid)
      check("the window's facts: the store, the jobs, the ones in no category, the rules' pairs", facts["read"] and facts["store"] is store
            and list(facts["loose"]) == ["102", "101"] and len(facts["jobs"]) == 4 and ("101", "ci-2") in facts["pairs"]
            and facts["offline"] is False and facts["name"] == local.name, facts)
      check("…a tab closed: None", await core.category_facts(99999) is None)
      # ---- the jobs of a category from Slurm: the tab's connection, chunked
      seen = []
      sentinel = object()
      monkeypatch.setattr(remote, "ssh_connection", sentinel) # (the terminal's active tab's: never this one)
      gate = threading.Event()
      def fetch(ids):
        seen.append((list(ids), remote.conn()))
        if ids == ["slow"]:
          gate.wait(5)
        return {jid: [job(jid)] for jid in ids if jid != "gone"}
      monkeypatch.setattr(CV, "fetch_jobs", fetch)
      answer = await core.category_jobs(local.uid, ["100", "gone", "bad id;rm"], ("p1", "categories"))
      check("asked in a worker bound to the tab's connection (the local tab: none), not the terminal's", seen == [(["100", "gone"], None)]
            and list(answer["found"]) == ["100"] and answer["asked"] == ["100", "gone"], (seen, answer))
      slow = asyncio.ensure_future(core.category_jobs(local.uid, ["slow"], ("p1", "categories")))
      await until(pilot, lambda: len(seen) == 2)
      newer = await core.category_jobs(local.uid, ["101"], ("p1", "categories"))
      gate.set()
      older = await slow
      check("a newer ask of the same page aborts the one before", list(newer["found"]) == ["101"] and older["found"] is None and older["notices"] == [], (newer, older))
      slow = asyncio.ensure_future(core.category_jobs(local.uid, ["slow"], ("p2", "categories")))
      gate.clear()
      await until(pilot, lambda: len(seen) == 4)
      await core.category_jobs_stop(("p2", "categories"))
      gate.set()
      check("…the page's stop aborts it", (await slow)["found"] is None)
      monkeypatch.setattr(remote, "ssh_connection", None)
      # ---- a change from a browser, as the terminal makes it (the file of the local tab: in $XDG_CONFIG_HOME)
      answer = await core.change_categories(local.uid, ["add", "proj/b"], "making a category")
      check("a category made from a browser: in the file, the tab's store, every view told (jobs)", answer["done"] and "proj/b" in local.categories.paths
            and "proj/b" in cat.load("lab").paths and any(t == "jobs" for _u, t, _d in pushed), answer)
      rule = CV.rule_entry(None, "ci-[0-9]+", "proj/ci", "uncategorized", True, CV.job_pairs(local))
      answer = await core.change_categories(local.uid, ["set_rule", rule], "making a rule")
      check("a rule made", answer["done"] and local.categories.rule(rule["id"]) is not None)
      answer = await core.change_categories(local.uid, CV.apply_op(rule, CV.job_pairs(local), "move"), "applying a rule")
      check("Apply now (also those in another category): the jobs it put in", answer["done"] and sorted(answer["result"]) == ["100", "101"]
            and local.categories.category_of("100") == "proj/ci", answer)
      cat.change("lab", lambda st: st.add("elsewhere")) # (another slurp changed the file)
      check("Reload: the categories read again from the file", (await core.categories_reload(local.uid))["done"] and "elsewhere" in local.categories.paths)
      answer = await core.change_categories(local.uid, ["rename", "gone", "x"], "renaming a category")
      check("a change that no longer fits (another view deleted it): not made, said to that browser", not answer["done"] and answer["notices"], answer)
      with open(cat.file_path(), "w") as f:
        f.write("{")
      why = lambda: [data for data in said(pushed, "notice") if "the categories cannot be read: " in str(data)]
      for n in (1, 2):
        await core.categories_reload(local.uid)
        check(f"Reload of a file that cannot be read: said why, each time ({n})", await until(pilot, lambda n=n: len(why()) == n, 3), pushed)
      app.load_categories(local)
      check("…but not by a load that nobody asked for", len(why()) == 2, pushed)
  asyncio.run(main())


def test_an_ask_replaced_before_it_ran_is_answered(check):
  """A newer ask of the same page started before the one before ran (Textual's workers busy): the one before is
  answered all the same (aborted: done False), not waited for for good"""
  from slurp.ui.webcore_actions import ChangeFor
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      askers = [ChangeFor(app), ChangeFor(app)]
      for asker in askers: # (in one step of Textual's loop: the first one's worker has not started)
        def work(asker=asker):
          remote.check_cancelled()
          asker.finish(True, "found")
        remote.start_worker(asker, work, "categories of p1", exclusive=True, connection=None, name="loading the jobs of the categories")
      ok = await until(pilot, lambda: all(a.answer.done() for a in askers), 3)
      check("both answered: the newer with what it found, the one before aborted", ok and askers[1].answer.result()["result"] == "found"
            and askers[0].answer.result()["done"] is False, [a.answer.done() for a in askers])
  asyncio.run(main())


def test_the_terminals_reload_tells_the_browsers(check):
  """The categories window's Reload in the terminal reads the file again (another slurp deleted a category): every
  browser of the tab is told (jobs), its window drops what is gone as the terminal's does"""
  from slurp.ui.screens.categories import CategoriesScreen
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      core, pushed, _server = web_runs(app)
      local = app.clusters[0]
      local.slurm_cluster = "lab"
      cat.change("lab", lambda st: st.add("proj/a") or st.add("proj/b"))
      local.categories = cat.load("lab")
      app.open_category("proj/b")
      await until(pilot, lambda: isinstance(app.screen, CategoriesScreen))
      screen = app.screen
      await pilot.pause(0.3)
      cat.change("lab", lambda st: st.delete("proj/b")) # (another slurp)
      pushed.clear()
      screen.action_reload()
      ok = await until(pilot, lambda: "proj/b" not in local.categories.paths)
      await pilot.pause(0.3)
      check("the terminal's Reload: read again", ok)
      check("…every browser of the tab told", any(t == "jobs" and u == local.uid for u, t, _d in pushed), pushed)
      check("…the terminal's window shows the one it was in", screen.path == "proj", screen.path)
  asyncio.run(main())
