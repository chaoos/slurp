"""The findings of the checks as data for both frontends (slurp/findings.py): the summary line, an entry's title and
body, what was checked; each job's latest check, kept for its views and handed to those that listen; the Fixed copy's
paths, texts and writing (checks/fixes.py); a placement as parts (checks/placement.py)."""
from slurp import findings
from slurp.checks import engine as checks
from slurp.checks import fixes, placement
from slurp.cluster.jobs import Job

SCRIPT = "#!/bin/bash\n#SBATCH -N 2\n#SBATCH --mem=64\n#SBATCH --time=2:00\nmodule load gcc\nsrun ./app\n#SBATCH --account=a\n"


def test_summary_title_and_body(check):
  found, ctx = checks.check_script_text(SCRIPT)
  ids = [(f.rule.id, f.severity) for f in found]
  parts = findings.summary_parts(found, "(the script as submitted)")
  text = "".join(p[0] for p in parts)
  check("the summary: per severity, singular for one, the catalogue as a link, the note",
        text.startswith("✖ 2 errors · ⚠ 1 warning · ℹ ") and text.endswith("  (open an entry for the details; rule catalogue)  (the script as submitted)")
        and ("rule catalogue", "link", "rules") in parts and ("✖ 2 errors", "bold red") in parts, (text, ids))
  check("no findings: no problems found (green)", findings.summary_parts([], "") == [("✓ no problems found", "green")])
  r01 = next(f for f in found if f.rule.id == "R01")
  check("an entry's title: icon, rule, line, evidence; without the line", findings.finding_title(r01) == "✖ R01 · line 3 · --mem=64 means 64 MB (no unit: megabytes)"
        and findings.finding_title(r01, with_line=False) == "✖ R01 · --mem=64 means 64 MB (no unit: megabytes)", findings.finding_title(r01))
  body = findings.finding_parts(r01)
  check("its body: the rule's title, why it matters, how to fix, the rule in the catalogue",
        body[0] == [(r01.rule.title, "bold")] and body[1][0] == ("Why it matters:", "bold") and body[2][0] == ("How to fix:", "bold")
        and body[3] == [("R01 in the rule catalogue →", "link", "rule:R01")], body)
  fixed = checks.Finding(r01.rule, "x", fix="use --mem=64G")
  check("…the finding's own fix before the rule's", findings.finding_parts(fixed)[2][1] == (" use --mem=64G", ""))
  class Ctx:
    script, submitted, on_disk = object(), "x", None
  check("what was checked: the script as submitted, its environment following",
        findings.checks_note(Ctx, True) == "(the script as submitted) (checking the environment on the login node …)")
  Ctx.script = None
  check("…no script: only the job record", findings.checks_note(Ctx) == "(no batch script known: only the job record is checked)")


def test_kept_for_the_views(check, monkeypatch):
  monkeypatch.setattr(findings, "_kept", {})
  heard = []
  end = findings.listen(1, "9001", heard.append)
  first = findings.Checked([], None, by=7)
  findings.keep(1, "9001", first)
  findings.keep(1, "9002", findings.Checked([], None))
  check("a job's check: kept, its listeners told (only that job's)", findings.kept(1, "9001") is first and heard == [first]
        and findings.kept(2, "9001") is None, heard)
  end()
  findings.keep(1, "9001", findings.Checked([], None))
  check("…until they end", heard == [first])
  def failing(_):
    raise ValueError("no")
  end = findings.listen(1, "9001", failing)
  later = findings.listen(1, "9001", heard.append)
  findings.keep(1, "9001", second := findings.Checked([], None))
  check("…one that fails does not keep it from the others", heard == [first, second])
  end(), later()
  monkeypatch.setattr(findings, "KEEP", 3)
  for i in range(5):
    findings.keep(1, f"j{i}", findings.Checked([], None))
  check("the latest are kept (KEEP)", len(findings._kept) == 3 and findings.kept(1, "j4") is not None and findings.kept(1, "9001") is None,
        sorted(findings._kept))


def test_fixed_copy(check, tmp_path):
  def job(line, name="run1"):
    return Job(rec={"SubmitLine": line, "WorkDir": str(tmp_path), "JobName": name})
  check("the copy next to the script of the submit line", fixes.fixed_copy_paths(job("sbatch -N 2 job1.sh")) ==
        (f"{tmp_path}/job1.sh", f"{tmp_path}/job1.fixed.sh"))
  check("…an absolute one", fixes.fixed_copy_paths(job("sbatch /a/b.sbatch")) == ("/a/b.sbatch", "/a/b.fixed.sbatch"))
  check("…none on the submit line: <WorkDir>/<JobName>.sh", fixes.fixed_copy_paths(job("srun x", "")) ==
        (f"{tmp_path}/job.sh", f"{tmp_path}/job.fixed.sh"))
  found, _ = checks.check_script_text(SCRIPT)
  new, done = fixes.apply_fixes(SCRIPT, found)
  text = fixes.fixes_text(done)
  check("what it changes, and what it leaves", text.startswith("• S03: ") and text.endswith(
        "The original stays as it is. Fixes that need your decision (memory units, time limits, paths) are not made: see the findings."), text)
  diff = fixes.fixes_diff("a.sh", "a.fixed.sh", SCRIPT.replace("\n", "\r\n"), new)
  check("…as a diff (without the original's \\r)", diff.startswith("--- a.sh\n+++ a.fixed.sh\n") and "\r" not in diff, diff)
  target = str(tmp_path / "job1.fixed.sh")
  first, second = fixes.write_copy(target, "one\n"), fixes.write_copy(target, "two\n")
  check("written; one there already: with a number", (first, second) == (target, str(tmp_path / "job1.fixed2.sh"))
        and (tmp_path / "job1.fixed2.sh").read_text() == "two\n")


def test_placement_parts(check, monkeypatch):
  lines = (["HOST=nid1"] + [f"CPU={i},{i},{i // 4}" for i in range(8)] + ["GPU=0,00000009:01:00.0,1", "GPUPROC=100,00000009:01:00.0",
           "PROC=0|0|100|app|0-3|4|0:1 1:1 2:1 3:1 |0", "PROC=0|1|101|app|2-5|2|4:1 5:1 |0"])
  result = placement.analyse({0: lines})
  parts = placement.node_map(result["nodes"][0])
  text = "".join(p[0] for p in parts)
  check("a node: CPUs per NUMA domain, bound and now, a symbol per task, shared ones #",
        text.startswith("nid1   8 CPUs, 2 NUMA domains, 1 GPUs, 2 tasks\n  NUMA 0  bound 00##\n         now   0000\n")
        and "GPU 0: 0.0" in text and "  1 task 0.1 app: 2 threads, CPUs 2-5, NUMA 0,1\n" in text, text)
  check("…in its colours", ("0", "cyan") in parts and ("#", "bold red") in parts and ("  1 ", "bold magenta") in parts)
  check("its problems: one line each", placement.problem_parts(result)[0][1] == "yellow" and placement.problem_parts(result)[0][0].startswith("⚠ nid1: "))
  check("none: said so", placement.problem_parts({"problems": []}) == [("✓ no placement problems found\n", "green")])
  check("no answer", placement.problem_parts({"error": "x" * 400, "problems": []}) == [("the nodes did not answer: " + "x" * 300, "red")])
  from slurp.cluster import details
  monkeypatch.setattr(details, "run_script_on_nodes", lambda job, script, *args, **kw: ({}, ["srun: error: no step"], ""))
  job = Job(rec={"JobIDRaw": "9001", "NNodes": "1"})
  check("asking the nodes: without an answer, what they said", placement.probe(job) == {"nodes": [], "problems": [], "error": "srun: error: no step"})
