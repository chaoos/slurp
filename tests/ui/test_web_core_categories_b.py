"""The app's side of the rules of a tab's categories in a browser (web/category_rules.py), against the real app: what a
page's change of a rule does to the file as it is NOW, when another view (or another slurp) deleted the rule meanwhile:
Apply now is not made and said to that page; Delete does nothing more; Save of a changed rule makes it again (the
terminal's Save does the same: the page says first that it was deleted)."""
import asyncio

from slurp import categoryview as CV
from slurp.cluster import categories as cat
from slurp.ui.app import Slurp

from test_web_core_categories import job
from test_web_core_tabs import until, web_runs


def test_a_rule_deleted_meanwhile(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      core, pushed, _server = web_runs(app)
      local = app.clusters[0]
      local.slurm_cluster = "lab"
      local.categories = cat.Store("lab")
      local.jobs = {j.jid: j for j in (job("100", "ci-1"), job("101", "ci-2"))}
      pairs = CV.job_pairs(local)
      rule = CV.rule_entry(None, "ci-[0-9]+", "CI", "uncategorized", True, pairs)
      answer = await core.change_categories(local.uid, ["set_rule", rule], "making a rule")
      check("a rule made from a browser: in the file", answer["done"] and [r["id"] for r in cat.load("lab").rules] == [rule["id"]], answer)
      cat.change("lab", lambda st: st.drop_rule(rule["id"])) # (another slurp deleted it; this one has it still)
      answer = await core.change_categories(local.uid, CV.apply_op(rule, pairs, "none"), "applying a rule")
      check("Apply now of a rule the file no longer has: not made, said to that page", not answer["done"] and answer["notices"]
            and "the rule was deleted meanwhile (elsewhere)" in answer["notices"][0][0] and not cat.load("lab").jobs, answer)
      answer = await core.change_categories(local.uid, ["drop_rule", rule["id"]], "deleting a rule")
      check("…Delete: nothing more to do", answer["done"] and local.categories.rules == [], answer)
      again = dict(rule, pattern="ci-x[0-9]+")
      answer = await core.change_categories(local.uid, ["set_rule", again], "changing a rule")
      check("…Save of the rule changed: made again", answer["done"] and cat.load("lab").rule(rule["id"])["pattern"] == "ci-x[0-9]+", answer)
      check("every view of the tab told each time", sum(t == "jobs" for _u, t, _d in pushed) >= 3, pushed)
      cat.change("lab", lambda st: st.drop_rule(rule["id"]))
      answer = await core.change_categories(local.uid, ["set_rule", CV.toggled(again, pairs), True], "turning a rule on or off")
      check("On / off of a rule the file no longer has: not made again, said to that page", not answer["done"] and answer["notices"]
            and "was deleted meanwhile (elsewhere)" in answer["notices"][0][0] and cat.load("lab").rule(rule["id"]) is None, answer)
  asyncio.run(main())


def test_a_category_deleted_meanwhile(check):
  """Notes… and Hide of a category the file no longer has (another view's delete still being written, another slurp's):
  not made again with only its notes or hidden, said to that page"""
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
      core, _pushed, _server = web_runs(app)
      local = app.clusters[0]
      local.slurm_cluster = "lab"
      cat.change("lab", lambda st: st.assign(["100"], "proj/x", {"100": "ci-1"}))
      local.categories = cat.load("lab")
      cat.change("lab", lambda st: st.delete("proj/x")) # (this slurp has it still)
      answer = await core.change_categories(local.uid, ["note", "proj/x", "notes", True], "writing notes")
      check("Notes… of it: not made, said", not answer["done"] and "the category proj/x was deleted or moved meanwhile (elsewhere)" in answer["notices"][0][0]
            and "proj/x" not in cat.load("lab").paths, answer)
      answer = await core.change_categories(local.uid, CV.hide_op(local.categories, "proj/x"), "hiding a category")
      check("Hide of it: not made, said", not answer["done"] and "deleted or moved meanwhile (elsewhere)" in answer["notices"][0][0]
            and "proj/x" not in cat.load("lab").paths and not cat.load("lab").hidden, answer)
      answer = await core.change_categories(local.uid, CV.hide_op(local.categories, "proj"), "hiding a category")
      check("…of one that is there: made", answer["done"] and cat.load("lab").hidden == {"proj"}, answer)
  asyncio.run(main())
