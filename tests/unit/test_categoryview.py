"""categoryview: the categories window's and the rules' data, as both frontends show it (the tree with its counts, a
category's numbers, its jobs as rows, the jobs in no category, what the changes ask and say, the rules, the rule form's
entry and preview, Apply now's choices); web=True where the terminal names a key"""
import types
from datetime import datetime

from slurp import categoryview as CV
from slurp.cluster import categories as cat
from slurp.cluster.jobs import Job


def job(jid, name="run", state="COMPLETED", nodes="2", elapsed="01:00:00", end="2026-11-30T11:00:00"):
  return Job({"JobID": jid, "JobName": name, "State": state, "Submit": "2026-11-30T10:00:00", "Start": "2026-11-30T10:00:00", "End": end,
              "NNodes": nodes, "Elapsed": elapsed, "ElapsedRaw": "3600", "AllocCPUS": "8", "AllocTRES": "cpu=8,node=2,gres/gpu=2",
              "Partition": "normal", "Account": "proj", "User": "me", "ExitCode": "0:0"})


def store_and_cluster():
  store = cat.Store("c")
  store.assign(["9001", "9002"], "proj X/production", {"9001": "prod-1", "9002": "prod-2"})
  store.assign(["9003"], "proj X/tests", {"9003": "t"})
  store.hide("proj X/tests")
  listed = [job("9001", "prod-1"), job("9002", "prod-2", "RUNNING", end="Unknown"), job("9003", "t", "FAILED"), job("9004", "ci-1"),
            job("9010_1", "arr"), job("9010_2", "arr", "CANCELLED")]
  cluster = types.SimpleNamespace(jobs={j.jid: j for j in listed}, since=datetime(2026, 11, 29, 8, 0), categories=store, slurm_cluster="c")
  return store, cluster, listed


def test_tree_and_paths():
  store, cluster, listed = store_and_cluster()
  loose = CV.uncategorized(store, listed)
  check = CV.tree(store, loose)
  assert check["parts"] == [("all categories", ""), ("  3", "dim")]
  assert [n["path"] for n in check["children"]] == ["proj X", CV.NONE]
  assert check["children"][-1]["parts"] == [("not categorized", "italic"), ("  2", "dim")]
  assert [n["parts"] for n in check["children"][0]["children"]] == [[("production", ""), ("  2", "dim")], [("tests", "dim"), ("  1", "dim"), ("  hidden", "dim italic")]]
  assert list(loose) == ["9010", "9004"] and [j.jid for j in loose["9010"]] == ["9010_1", "9010_2"]
  assert CV.shown_path(store, "proj X/gone") == "proj X" and CV.shown_path(store, "x/y") == "" and CV.shown_path(store, CV.NONE) == CV.NONE
  assert CV.category_parts("a/b/c") == [("a/b/", "dim"), ("c", "")] and CV.category_parts("") == [] and CV.category_parts("a", "bold") == [("a", "bold")]
  assert CV.ids_of(store, "proj X") == ["9001", "9002", "9003"] and CV.ids_of(store, CV.NONE, loose) == ["9010", "9004"]


def test_jobs_of_and_rows():
  store, cluster, listed = store_and_cluster()
  known = {"9001": [job("9001", "prod-1")], "9010": [job("9010_1"), job("9010_2")]}
  assert [j.jid for j in CV.jobs_of("9010_2", known, {"9010"}, listed)] == ["9010_2"]
  assert [j.jid for j in CV.jobs_of("9002", known, set(), listed)] == ["9002"] # (not asked yet: the job list's)
  assert CV.jobs_of("9002", known, {"9002"}, listed) == [] # (asked: Slurm does not know it)
  loose = CV.uncategorized(store, listed)
  assert [j.jid for j in CV.jobs_of("9010", {}, set(), listed, loose)] == ["9010_1", "9010_2"]
  row = CV.job_row("9010", store, CV.NONE, loose["9010"], set(), False)
  assert row["array"] and row["words"] == "9010 (2 tasks)" and row["state"] == ("array", [("1CD", "green"), (" ", ""), ("1CA", "yellow")])
  row = CV.job_row("9001", store, "proj X", known["9001"], set(), False)
  assert (row["category"], row["state"], row["nodes"], row["node_h"], row["gpu_h"]) == ([("production", "")], ("job", "COMPLETED"), "2", "2.0", "2.0")
  assert CV.job_row("9002", store, "proj X", [], {"9002"}, False)["state"] == ("none", [("not known to Slurm", "dim")])
  assert CV.job_row("9002", store, "", [], set(), True)["state"] == ("none", [("cluster not reachable", "yellow")])
  assert CV.job_row("9002", store, "", [], set(), False)["category"] == [("proj X/", "dim"), ("production", "")]


def test_info():
  store, cluster, listed = store_and_cluster()
  jobs_of = lambda jid: CV.jobs_of(jid, {}, set(), listed)
  info = CV.plain(CV.info_parts(store, "proj X", CV.ids_of(store, "proj X"), jobs_of, cluster))
  assert info.startswith("proj X\n3 jobs put in it (with the 2 categories in it)\n1 running  ·  1 completed  ·  1 failed")
  assert "Node hours 6.0   CPU hours 24.0   GPU hours 6.0   run time 3.0 h\n" in info
  info = CV.plain(CV.info_parts(store, "proj X/tests", ["9003"], jobs_of, cluster))
  assert "Hidden in the job list: its jobs are left out there (cat:proj X/tests in its filter shows them)" in info
  loose = CV.uncategorized(store, listed)
  info = CV.plain(CV.info_parts(store, CV.NONE, list(loose), lambda jid: loose.get(jid, []), cluster))
  assert info.startswith("not categorized\n2 jobs of the job list in no category (queued, and those finished since 11-29 08:00: older ones are "
                         "not in the job list), 3 with their array tasks\n")
  empty = cat.Store("c")
  assert "In the job list: mark jobs (m), then c puts them" in CV.plain(CV.info_parts(empty, "", [], jobs_of, cluster))
  assert "In the job list: mark jobs, then Categorize… puts them" in CV.plain(CV.info_parts(empty, "", [], jobs_of, cluster, web=True))
  assert "the others when it is back (reload this view)" in CV.plain(CV.info_parts(store, "proj X", ["9001"], jobs_of, cluster, offline=True, web=True))
  store.set_rule(cat.rule_entry({"id": "r", "pattern": "prod-[0-9]", "category": "proj X/production", "scope": "all", "after": 0}))
  text = CV.plain(CV.info_parts(store, "proj X/production", ["9001", "9002"], jobs_of, cluster, web=True))
  assert "Rules prod-[0-9]: matches 2 of the job list  (Rules…)" in text and "(u)" not in text


def test_texts_and_questions():
  store, cluster, listed = store_and_cluster()
  assert CV.delete_question(store, "proj X") == ("Delete the category proj X?", "The 2 categories in it go too. Its 3 jobs are in no category then "
                                                 "(the jobs stay as they are).", "Delete")
  assert CV.delete_question(store, "proj X/production")[1] == "Its 2 jobs go to proj X."
  assert CV.new_name("proj X") == ("New category in proj X", "proj X/", "a/b: b in the category a (made too, if it is new)", "Make it")
  assert CV.rename_name("a")[0] == "Rename or move a"
  assert CV.hide_button(store, "proj X/tests") == ("Show jobs in this category in the job list", True, True)
  assert CV.hide_button(store, "proj X") == ("Hide jobs in this category in the job list", True, False)
  assert CV.hide_button(store, CV.NONE)[1] is False
  assert CV.hide_op(store, "proj X/tests") == ["hide", "proj X/tests", False, True] and CV.hide_op(store, "") is None
  assert CV.hidden_text(store, "proj X/tests", True, listed) == "the 1 job of proj X/tests in the job list: hidden (the status line counts them)"
  assert CV.list_filter(CV.NONE) == "cat:-" and CV.list_filter("a/b") == "cat:a/b"
  assert CV.categorize_label(2) == "Categorize 2 jobs…" and CV.take_out_label(0) == "Take job out"
  assert CV.tip("categorize") == "the marked jobs (m), else the one selected, in a category, another or a new one (c)"
  assert CV.tip("categorize", web=True) == "the marked jobs, else the one selected, in a category, another or a new one"
  assert CV.tip("reload", web=True) == "ask Slurm again" and CV.rule_tip("edit", web=True) == "the rule selected"
  assert CV.notes_note("in the job window").endswith("Empty: no notes. Ctrl+S saves.") and "Ctrl+S" not in CV.notes_note("x", web=True)


def test_rules():
  store, cluster, listed = store_and_cluster()
  pairs = CV.job_pairs(cluster)
  assert CV.newest(pairs) == 9010
  rule = CV.rule_entry(None, " ci-[0-9]+ ", "CI", "new", True, pairs)
  assert rule["pattern"] == "ci-[0-9]+" and rule["after"] == 9010 and len(rule["id"]) == 8
  same = CV.rule_entry(dict(rule, after=9500), "ci-[0-9]+", "CI", "new", True, pairs)
  assert same["after"] == 9500 and same["id"] == rule["id"]
  assert CV.rule_entry(dict(rule), "ci-.*", "CI", "uncategorized", True, pairs)["after"] == 0
  assert rule["made"] and same["made"] == rule["made"]
  old = cat.rule_entry({"id": "r0", "pattern": "x", "category": "CI", "scope": "uncategorized", "after": 0}) # (an older file's: no "made")
  assert CV.rule_entry(old, "x", "CI", "uncategorized", True, pairs) == old # (an edit that changes nothing is the same rule: nothing written)
  parts, valid = CV.rule_preview(store, pairs, "ci-[0-9]+", "CI", "uncategorized")
  assert valid and CV.plain(parts) == "matches 1 job of the job list: 1 in no category\ne.g. ci-1\nit takes the 1 in no category, when the job list loads next"
  assert CV.rule_preview(store, pairs, "", "", "new") == ([(CV.FORM_EMPTY, "dim")], False)
  assert CV.rule_preview(store, pairs, "ci-[", "", "new")[0][0][1] == "red"
  store.set_rule(rule)
  assert CV.rule_rows(store, pairs) == [{"key": rule["id"], "on": [("●", "green")], "pattern": "ci-[0-9]+", "category": "CI", "scope": "new jobs",
                                         "match": [("1 (1 not in it)", "")]}]
  assert CV.plain(CV.rule_detail(store, rule, pairs)).startswith("ci-[0-9]+ → CI")
  assert CV.rule_detail(store, None, pairs) == [(CV.NO_RULES, "dim")]
  off = CV.toggled(rule, pairs)
  assert not off["on"] and CV.toggled(dict(off, after=0), pairs)["after"] == 9010
  count = store.rule_count(rule, pairs)
  assert CV.apply_nothing(rule, count) is None and CV.apply_choices(count, "CI") == [("none", "Put the 1 in no category in CI", "primary", True)]
  assert CV.apply_choices({"match": 3, "there": 0, "none": 0, "other": 3}, "CI") == [("move", "Also move the 3 in another", "warning", True),
                                                                                    ("none", "Put the 0 in no category in CI", "primary", False)]
  assert CV.apply_nothing(rule, {"match": 2, "there": 2, "none": 0, "other": 0}) == "nothing to do: the 2 jobs it matches are in CI already"
  assert CV.apply_op(rule, pairs, "move") == ["apply_rule", rule["id"], pairs, True] and CV.applied_text(["1"], "CI") == "1 job put in CI"
  assert CV.rule_delete_question(rule)[1] == "The jobs it put in stay in the category."
