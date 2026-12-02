"""The ways into the guides and the catalogue that were plain text before them (web/jobview.py, web/job_checks.py,
web/cancel.py, web/findings_list.py; NiceGUI's simulated browser): a job's kept reason links into the guides, Placement's
NUMA guide, the checks' texts name the ☰ menu where the terminal's name F1, slurp's own links as a page keeps them."""
import pytest

from categorykit import opened, with_categories

pytest.importorskip("nicegui")

from slurp.web import guides  # noqa: E402


def test_the_guides_links_of_a_job_and_of_placement(check, core, monkeypatch):
  from types import SimpleNamespace
  from test_pages import simulate
  from slurp.web import job_checks
  from slurp.web.jobview import JobView, parts_html
  with_categories(core)
  opened_at = []
  monkeypatch.setattr(guides, "open_guides", lambda panel, anchor="": opened_at.append((panel.uid, anchor)))
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      job = SimpleNamespace(panel=panel, jid="9001", cluster=lambda: None)
      JobView.link(job, "guides:arrays-and-dependencies")
    check("a job's link into the guides (a kept reason's): the guides of its tab at that heading", opened_at == [(11, "arrays-and-dependencies")], opened_at)
    shown = parts_html([("dependencies in the guides →", "link", "guides:arrays-and-dependencies")])
    check("…shown as a link, no more as plain text", shown == [("dependencies in the guides →", "text-primary cursor-pointer underline", "guides:arrays-and-dependencies")], shown)
    closed = []
    placement = SimpleNamespace(view=SimpleNamespace(panel=panel), dialog=SimpleNamespace(close=lambda: closed.append(True)))
    job_checks.PlacementDialog.numa_guide(placement)
    check("Placement's NUMA guide: its dialog closes, the guides at NUMA placement", closed and opened_at[-1] == (11, "numa-placement"), opened_at)
  simulate(core, scenario)


def test_keyless(check):
  from slurp.checks.engine import RULES
  from slurp.web.findings_list import keyless
  check("the checks' texts: the web's way to the guides where the terminal names F1", keyless(RULES["N01"].fix).endswith("See the NUMA guide (☰ Menu → Guides).")
        and "F1" not in keyless(RULES["N01"].fix), keyless(RULES["N01"].fix))
  check("…the web's way to Health where the terminal names C", keyless(RULES["R03"].fix).endswith("listed in Health (☰ Menu → Health)."),
        keyless(RULES["R03"].fix))
  import re
  from slurp.checks.engine import rules_sections
  keys = [(s["id"], k) for s in rules_sections() for k in re.findall(r"\(`?(?:[A-Z]|F\d{1,2}|ctrl\+\w+)`?\)", keyless(s["markdown"]))]
  check("…no key of the terminal's left in the catalogue", keys == [], keys)
  check("slurp's links kept as the page keeps them (the browser's sanitizer drops a scheme it does not know)",
        guides.own_links("[B01](rule:B01) [x](guides:numa) [y](https://a.b) [z](#top)") == "[B01](#rule:B01) [x](#guides:numa) [y](https://a.b) [z](#top)")
  check("…and read back", [guides.target(h) for h in ("#rule:B01", "rule:", "#guides:numa", "#numa-placement")]
        == [("rule", "B01"), ("rule", ""), ("guides", "numa"), ("anchor", "numa-placement")])


def test_the_guides_in_the_webs_words(check):
  from slurp.checks.guides import WEB_WORDS, guides_markdown
  text = guides_markdown(None, "lab")
  missing = [terminal for terminal, _ in WEB_WORDS if terminal not in text]
  check("the guides' words the web says otherwise are in the terminal's guides (else a change of theirs is missed)", missing == [], missing)
  web = guides_markdown(None, "lab", web=True)
  check("…said in the web's words: no key, no window of the terminal's", "`i` in the job list" not in web and "(`Q`)" not in web and "(`X`)" not in web
        and "job window" not in web and "*Interactive job* in the ☰ Menu" in web and "the job view" in web)
  check("the checks' texts: the job's view", guides.keyless("Placement in the job window") == "Placement in the job view")
