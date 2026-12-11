"""The app's side of the documents of M5's stage 4 as a page uses them (web/guides.py, web/catalogue.py, web/about.py
over ui/webcore_docs.py), against the real app: the facts of a tab for its guides and catalogue asked once, in a
worker bound to the tab's connection, kept for the next page and the catalogue (not asked again; ask=False asks
nothing); a tab that is gone: None; About without a tab shown: no active tab."""
import asyncio

from slurp.checks import engine as checks
from slurp.cluster import remote
from slurp.ui.app import Slurp

from test_web_core_tabs import until, web_runs


def test_the_facts_of_a_tab_for_the_guides_and_the_catalogue(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, _server = web_runs(app)
      local = app.clusters[0]
      seen = []
      monkeypatch.setattr(remote, "ssh_connection", object()) # (the terminal's: never the one the facts are asked with)
      monkeypatch.setattr(checks, "_facts", {})
      def gather_facts(force=False):
        seen.append(remote.conn())
        facts = checks.Facts(partitions={"normal": checks.Partition("normal", default=True, cpus=128, sockets=2, cores=64, threads=1)},
                             accounts=["proj7"], stacks={"uenv"})
        checks._facts[remote.tab_name()] = facts # (kept as the real one keeps them)
        return facts
      monkeypatch.setattr(checks, "gather_facts", gather_facts)
      first = await core.tab_facts(local.uid, ask=False)
      check("ask=False: none kept, nothing asked", first == {"name": local.name, "where": "Local", "facts": None} and seen == [], (first, seen))
      answer = await core.tab_facts(local.uid)
      check("asked: in a worker bound to the tab's connection (a local tab: none), not the terminal's", seen == [None]
            and answer["facts"] is not None and answer["where"] == "Local", (seen, answer))
      again = await core.tab_facts(local.uid)
      check("…kept: the next page (the catalogue, another browser) does not ask again", seen == [None] and again["facts"] is answer["facts"])
      from slurp.checks.guides import guides_markdown
      text = guides_markdown(again["facts"], again["name"])
      check("the guides with them: the tab's name, its partition, its accounts", f"How to use {local.name} well" in text and "normal (default)" in text
            and "proj7" in text)
      inactive = {s["id"] for s in checks.rules_sections(again["facts"], again["where"]) if s["inactive"]}
      check("the catalogue with them: the module rules greyed (a uenv, no modules)", inactive == {r.id for r in checks.RULES.values() if r.stack == "modules"}, inactive)
      check("a tab that is gone: None", await core.tab_facts(9999) is None)
      monkeypatch.setattr("slurp.links.holder.under_holder", lambda: False)
      about = await core.about(None)
      check("About without a tab shown: no active tab, the view the web UI's", "tab" not in about and about["view"] == "the web UI, in a browser", about)
  asyncio.run(main())
