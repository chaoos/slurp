"""The script view as data (slurp/scriptview.py, both frontends): its checks in steps (the text, the script and its
paths, then the environment), the checks as typed, a rule muted in the script, Test's and Submit's commands and what
they say, the array range of Submit's dialog"""
from types import SimpleNamespace

from slurp import scriptview
from slurp.checks import engine as checks

SCRIPT = "#!/bin/bash\n#SBATCH --mem=64\n#SBATCH --time=01:00:00\nsrun ./app\n"


def test_the_steps_of_a_check(check, monkeypatch, tmp_path):
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT)
  monkeypatch.setattr(checks, "cached_quota", lambda ttl=300: None)
  monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: {})
  said = []
  steps = list(scriptview.check_steps(str(path), progress=said.append))
  check("the file: its text first, then the script's findings (its time; the environment follows), then the environment",
        [s[0] for s in steps] == ["text", "checked", "environment"] and steps[0][1] == SCRIPT
        and steps[1][3] == path.stat().st_mtime and steps[1][4] is True, [s[0] for s in steps])
  check("…R01 for --mem=64", "R01" in [f.rule.id for f in steps[1][1]] and "R01" in [f.rule.id for f in steps[2][1]])
  check("…each step said", said[0] == "reading it" and "the quota where it writes" in said
        and said[-1] == "its environment, replayed on the login node", said)
  steps = list(scriptview.check_steps(str(path), text=SCRIPT.replace("--mem=64", "--mem=8G"), known_mtime=1.5))
  check("an edited text: checked as it is, the file not read (no text step), its time as known",
        [s[0] for s in steps] == ["checked", "environment"] and steps[0][3] == 1.5
        and "R01" not in [f.rule.id for f in steps[0][1]], [(s[0], s[3] if len(s) > 3 else None) for s in steps])
  checked = []
  real = checks.check_file
  monkeypatch.setattr(checks, "check_file", lambda *a, **kw: checked.append(1) or real(*a, **kw))
  stopped = scriptview.check_steps(str(path))
  next(stopped) # (its text)
  stopped.close()
  check("a consumer that stops after the text: the checks do not run (a generator)", checked == [], checked)


def test_typed_checks(check, monkeypatch, tmp_path):
  path = str(tmp_path / "job.sh")
  ctx = checks.make_context(SCRIPT, path)
  ctx.quota = "q"
  found, typed = scriptview.typed_checks(SCRIPT.replace("--mem=64", "--mem=8G"), path, ctx)
  check("as typed: the text's findings, with the last check's facts and quota, its directory known",
        "R01" not in [f.rule.id for f in found] and typed.quota == "q" and typed.script_dir == str(tmp_path) and typed.probes is None)
  monkeypatch.setattr(checks, "run_probe", lambda requests: {})
  scriptview.probe_typed(typed)
  check("…then its paths on the cluster", typed.probes == {})


def test_mute_in_the_script(check):
  check("after the #! line", scriptview.muted_text(SCRIPT, "R01").split("\n")[:2] == ["#!/bin/bash", "# slurp: ignore R01"])
  check("added to an ignore comment", scriptview.muted_text("#!/bin/bash\n# slurp: ignore B05\nsrun x\n", "R01")
        == "#!/bin/bash\n# slurp: ignore B05 R01\nsrun x\n")
  check("without #!: at the top", scriptview.muted_text("srun x", "S08") == "# slurp: ignore S08\nsrun x")


def test_test_and_submit(check, monkeypatch, tmp_path):
  ran = []
  def run_cmd(cmd, timeout=60, cwd=None, retry=True, **kw):
    ran.append((cmd, cwd, retry))
    if "--test-only" in cmd:
      return SimpleNamespace(returncode=0, stdout="", stderr="sbatch: Job 9101 to start at 2026-11-14T18:00:00 using 256 processors")
    return SimpleNamespace(returncode=0, stdout="Submitted batch job 9100\n", stderr="")
  monkeypatch.setattr(scriptview, "run_cmd", run_cmd)
  path = str(tmp_path / "job.sh")
  check("Test: sbatch --test-only in its directory, when it would start", scriptview.test_script(path)
        == (True, "Slurm accepts it; it would start at 2026-11-14 18:00:00") and ran[-1] == (["sbatch", "--test-only", path], str(tmp_path), False))
  check("…accepted without a time", scriptview.test_answer(0, "", "") == (True, "Slurm accepts it"))
  check("…rejected: why", scriptview.test_answer(1, "", "sbatch: error: Invalid account\n") == (False, "Slurm rejects it: sbatch: error: Invalid account"))
  res = scriptview.submit(path, ["sbatch", "--array=1-4", path])
  check("Submit: the command in the script's directory", ran[-1] == (["sbatch", "--array=1-4", path], str(tmp_path), False))
  check("…submitted, the array said", scriptview.submitted_text(res, ["sbatch", "--array=1-4", path]) == ("submitted job 9100 (array 1-4)", "information"))
  check("…failed", scriptview.submitted_text(SimpleNamespace(returncode=1, stdout="", stderr="sbatch: error: x\n"), ["sbatch", path])
        == ("sbatch failed: sbatch: error: x", "error"))
  check("the command: it must be sbatch", scriptview.submit_command("srun x") == (None, "the command must start with sbatch")
        and scriptview.submit_command("sbatch 'x")[1].startswith("invalid command:") and scriptview.submit_command(f"sbatch \\\n {path}") == (["sbatch", path], None))


def test_submit_question_and_the_array(check, tmp_path):
  path = str(tmp_path / "job.sh")
  ctx = checks.make_context(SCRIPT, path)
  found = checks.run_rules(ctx)
  problems, own, uses, errors = scriptview.submit_question(found, ctx, SCRIPT)
  check("what the checks found, no --array of its own, the task id not used, errors", problems.startswith("The checks found 1 errors")
        and own == "" and not uses and errors, (problems, own, uses, errors))
  check("…none found", scriptview.submit_question([], None, "echo $SLURM_ARRAY_TASK_ID")[0::2] == ("The checks found no errors or warnings. ", True))
  check("where it is submitted", scriptview.submit_intro(path, "P.") == f"P. It is submitted in {tmp_path}.")
  args, parts = scriptview.submit_array(["sbatch", path], path, "1-4%2", "", False)
  check("a range: --array in the command, how many tasks, the task id not used", args == ["sbatch", "--array=1-4%2", path]
        and parts[0] == ("an array of 4 tasks, ids 1, 2, 3, 4 (first 1, last 4), at most 2 at a time", "green")
        and "B03" in parts[-1][0], parts)
  args, parts = scriptview.submit_array(["sbatch", "--array=1-4", path], path, "", "", True)
  check("empty: no --array, one job", args == ["sbatch", path] and parts == [("not an array: one job", "dim")], (args, parts))
  args, parts = scriptview.submit_array(None, path, "1-x", "", True)
  check("not a range: the command stays, said in red", args is None and parts[0][1] == "red", parts)
  args, parts = scriptview.submit_array(None, path, "", "0-9", True)
  check("the script's own: no option, said", args == ["sbatch", path] and "asks for --array=0-9 itself" in parts[0][0], parts)
