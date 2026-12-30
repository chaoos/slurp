"""A job's actions as data for both frontends (slurp/jobactions.py): what Restart and Run array offer, check and submit
(here on this machine, with a stand-in sbatch), what Categorize works on and says."""
import os
import stat

from slurp import jobactions
from slurp.cluster.categories import Store
from slurp.cluster.jobs import Job


def job(jid, name="run", submit="sbatch job.sh"):
  rec = {"JobID": jid, "JobIDRaw": jid, "JobName": name, "State": "RUNNING", "SubmitLine": submit, "WorkDir": "/w"}
  return Job(rec=rec, queued=True)


def test_run_array_check(check):
  states = {"1": "COMPLETED", "2": "RUNNING", "3": "PENDING", "5": "FAILED"}
  parts, spec = jobactions.run_array_check(states, "0", "9", "1")
  text = "".join(t for t, _ in parts)
  check("a range over tasks that ran, run or wait: a warning (bold yellow), in the order of the ids, which ids it gives",
        text.startswith("Warning: the range overlaps tasks of this array that are completed (1); running (2); pending (3). They would run again.")
        and "\nids 0, 1, 2, …, 9 (first 0, last 9)" in text and spec == "0-9" and {s for _, s in parts} == {"bold yellow"}, (parts, spec))
  parts, spec = jobactions.run_array_check(states, "4", "9", "2")
  check("4-9 step 2: none of them (green), the ids, the last not the stop (bold yellow)",
        parts == [("3 tasks, none of them running, queued or completed", "green"), ("\nids 4, 6, 8 (first 4, last 8)", "green"),
                  (" · 4-9:2: the last id is 8, not 9 (steps of 2 from 4 do not reach 9)", "bold yellow")] and spec == "4-9:2", (parts, spec))
  for bad in (("4", "2", "1"), ("x", "9", "1"), ("0", "9", "0"), ("-1", "9", "1")):
    parts, spec = jobactions.run_array_check(states, *bad)
    check(f"{bad}: not a range", parts == [("start, stop and step must be numbers with 0 ≤ start ≤ stop and step ≥ 1", "red")] and spec is None)
  check("one task", jobactions.run_array_check({}, "7", "7", "1") == ([("1 task, none of them running, queued or completed", "green"),
                                                                       ("\nid 7", "green")], "7"))
  check("its command", jobactions.array_command("sbatch \\\n  --array=4-9:2 job.sh") == (["sbatch", "--array=4-9:2", "job.sh"], None)
        and jobactions.array_command("srun job.sh") == (None, "the command must start with sbatch")
        and jobactions.array_command("sbatch 'job.sh")[1].startswith("invalid command: "))


def test_restart_choices(check):
  default, retry = ["sbatch", "--array=3", "job.sh"], ["sbatch", "--array=2,5-6", "job.sh"]
  def choice(index, text="", env=True, script=True):
    return jobactions.restart_choice(index, default, retry, text, env, script)
  check("as submitted", choice(0) == ({"args": default, "same_env": True, "same_script": True}, None))
  check("the array ids to retry", choice(1, script=False) == ({"args": retry, "same_env": True, "same_script": False}, None))
  check("none to retry: none chosen", jobactions.restart_choice(1, default, None, "", True, True) == (None, ("Select a restart command", "warning")))
  check("a command typed, over lines: never with the kept script", choice(2, "sbatch \\\n  --time=1:00:00 \\\n  job.sh")
        == ({"args": ["sbatch", "--time=1:00:00", "job.sh"], "same_env": True, "same_script": False}, None))
  check("…that is not sbatch, or not a command: the TUI's errors", choice(2, "bash job.sh") == (None, ("The restart command must start with sbatch", "error"))
        and choice(2, "sbatch 'x")[1][0].startswith("Invalid command: "))
  original = {"env": {"A": "1"}, "script": "#!/bin/bash\n", "script_arg": 2}
  check("what it submits: the kept script and environment as chosen",
        jobactions.restart_plan({"args": default, "same_env": True, "same_script": True}, original) == (default, "#!/bin/bash\n", {"A": "1"})
        and jobactions.restart_plan({"args": default, "same_env": False, "same_script": False}, original) == (default, None, None)
        and jobactions.restart_plan({"args": default, "same_env": False, "same_script": True}, dict(original, script_arg=None)) == (default, None, None))
  check("the environment's choice says what Slurm kept, or why there is none",
        jobactions.restart_env_label({"UENV_VIEW": "prgenv", "LOADEDMODULES": "cuda/12.4:python/3.11"})
        == "Same environment as the original job (2 variables: uenv prgenv; 2 modules: cuda/12.4, python/3.11)"
        and jobactions.restart_env_label(None).startswith("Same environment as the original job (not available: this cluster does not store"))
  check("the script's: whether it can be chosen", jobactions.restart_script_label(original)
        == ("Same batch script as submitted (from Slurm; the file on disk may have changed)", True)
        and jobactions.restart_script_label(dict(original, script_arg=None))
        == ("Same batch script as submitted (kept by Slurm, but the script argument of the command is not clear)", False)
        and not jobactions.restart_script_label(dict(original, script=None))[1])
  check("what a restart says", jobactions.restarted_text("9001", 0, "Submitted batch job 9100\n", "") == ("Restarted 9001: Submitted batch job 9100", "information")
        and jobactions.restarted_text("9001", 0, "", "") == ("Restarted 9001: new job submitted", "information")
        and jobactions.restarted_text("9001", 1, "", "sbatch: error: x\n") == ("Could not restart job 9001: sbatch: error: x", "error")
        and jobactions.restarted_text("9001", 1, "", "") == ("Could not restart job 9001: Slurm command failed", "error"))


def test_restart_options_of_a_job_not_in_an_array(check, monkeypatch):
  monkeypatch.setattr(jobactions, "original_submission", lambda job, args: {"env": None, "script": None, "script_arg": None, "args": args})
  retry, label, original = jobactions.restart_options(job("9001"), ["sbatch", "job.sh"])
  check("not an array task: no ids to retry, said so; what Slurm kept", retry is None and label == "Retry array IDs not running/completed (not an array task)"
        and original["args"] == ["sbatch", "job.sh"], (retry, label, original))
  monkeypatch.setattr(jobactions, "original_array_spec", lambda job: "1-6")
  monkeypatch.setattr(jobactions, "array_task_states", lambda parent: {"1": "RUNNING", "2": "COMPLETED", "3": "FAILED"})
  retry, label, _ = jobactions.restart_options(job("500_1"), ["sbatch", "--array=1", "job.sh"])
  check("an array task: the ids not running or completed", retry == ["sbatch", "--array=3-6", "job.sh"]
        and label == "Retry IDs not running/completed (--array=3-6)", (retry, label))
  def unknown(parent):
    raise RuntimeError("sacct failed")
  monkeypatch.setattr(jobactions, "array_task_states", unknown)
  retry, label, _ = jobactions.restart_options(job("500_1"), ["sbatch", "--array=1", "job.sh"])
  check("…their states unknown: said in the choice", retry is None and label == "Retry IDs not running/completed (unavailable: sacct failed)", label)
  states, ids, warning = jobactions.run_array_options(job("500_1"))
  check("Run array: the range as submitted, the states unknown said", states == {} and ids == [1, 2, 3, 4, 5, 6]
        and warning == "the states of the array tasks are unknown: sacct failed", (states, ids, warning))
  monkeypatch.setattr(jobactions, "original_array_spec", lambda job: None)
  monkeypatch.setattr(jobactions, "array_task_states", lambda parent: {"2": "RUNNING", "7": "PENDING", "x": "?"})
  check("…no range as submitted: the ids Slurm knows", jobactions.run_array_options(job("500_2")) == ({"2": "RUNNING", "7": "PENDING", "x": "?"}, [2, 7], None))


def test_resubmit_here(check, tmp_path, monkeypatch):
  """Restart's submission (on this machine: a stand-in sbatch writes down how it was called)"""
  bin_dir, work = tmp_path / "bin", tmp_path / "jobs"
  bin_dir.mkdir()
  work.mkdir()
  calls = tmp_path / "calls"
  sbatch = bin_dir / "sbatch"
  sbatch.write_text(f'#!/bin/sh\necho "$PWD $* MY=$MY HOME=$HOME" >> {calls}\ncat "$1" >> {calls} 2>/dev/null\necho Submitted batch job 9100\n')
  sbatch.chmod(sbatch.stat().st_mode | stat.S_IXUSR)
  monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
  rc, out, err = jobactions.resubmit("9010", ["sbatch", "job10.sh"], "#!/bin/bash\necho kept\n", 1, {"PATH": "/usr/bin:/bin", "MY": "42"}, str(work))
  call = calls.read_text()
  check("the kept script and environment: env -i, the script written next to the job and submitted in its place",
        rc == 0 and out.strip() == "Submitted batch job 9100" and f"{work} {work}/.slurp-restart-9010.sh MY=42 HOME=" in call
        and "echo kept" in call and (work / ".slurp-restart-9010.sh").read_text() == "#!/bin/bash\necho kept\n", (rc, out, err, call))
  long = "#!/bin/bash\n" + "# a comment as long as a line\n" * 10_000 + "echo kept\n" # (more than Linux takes as an argument)
  rc, out, err = jobactions.resubmit("9010", ["sbatch", "job10.sh"], long, 1, None, str(work))
  check("a long one: all of it", rc == 0 and (work / ".slurp-restart-9010.sh").read_text() == long, (rc, err[:200]))
  rc, out, err = jobactions.resubmit("9010", ["sbatch", "job10.sh"], long, 1, None, str(work / "gone"))
  check("it cannot be written: nothing is submitted, why", rc and err.startswith("cannot save the original script: ") and "gone" in err and calls.read_text().count("Submitted") == 0
        and calls.read_text().count(str(work) + " ") == 2, (rc, err))
  calls.unlink()
  check("as submitted: the command as it is, in the job's directory", jobactions.job_command(["sbatch", "job10.sh"], str(work))[0] == 0
        and calls.read_text().startswith(f"{work} job10.sh MY= HOME={os.environ['HOME']}"), calls.read_text())
  check("a directory Slurm does not know: here", jobactions.job_command(["sbatch", "x.sh"], "(null)")[0] == 0)


def test_the_script_that_slurm_kept(check, tmp_path, monkeypatch):
  """…is submitted as it was, byte by byte: one that is not all UTF-8 got \N{REPLACEMENT CHARACTER} for the rest, one with a form feed (or U+2028) in a comment a line
  break there (from sacct), so the rest of the comment was a command"""
  from slurp.cluster.jobs import original_submission
  bin_dir, work = tmp_path / "bin", tmp_path / "jobs"
  bin_dir.mkdir()
  work.mkdir()
  (work / "job.sh").write_text("changed since\n")
  kept = "#!/bin/bash\n#SBATCH --time=1:00\n# page 2:\x0crm -rf out \u2028 rm -rf out\n".encode() + b"cd /scratch/Z\xfcrich\r\nsrun ./a"
  (tmp_path / "kept").write_bytes(kept)
  (tmp_path / "env").write_bytes(b"PATH=/usr/bin\nCITY=Z\xfcrich\nTWO=1\x0c2\n3\n")
  dump = lambda what: f"printf '%s for 9001\\n----------\\n' '{what}'; cat {tmp_path}/"
  for name, does in (("sacct", f"case \"$*\" in *--env-vars) {dump('Environment')}env;; *) {dump('Batch Script')}kept;; esac"), ("scontrol", f"[ -e {tmp_path}/known ] && cat {tmp_path}/kept"), ("sbatch", "echo Submitted batch job 9100")):
    (bin_dir / name).write_text(f"#!/bin/sh\n{does}\n")
    (bin_dir / name).chmod(0o755)
  monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
  j = job("9001")
  j.rec["WorkDir"] = str(work)
  for where in ("sacct's", "the controller's"):
    original = original_submission(j, ["sbatch", "job.sh"])
    rc, out, err = jobactions.resubmit("9001", ["sbatch", "job.sh"], original["script"], original["script_arg"], None, str(work))
    got = (work / ".slurp-restart-9001.sh").read_bytes()
    check(where, rc == 0 and got == kept, (rc, err, got))
    (tmp_path / "known").touch()
  check("…its environment: as text", original["env"].get("CITY") == "Z\N{REPLACEMENT CHARACTER}rich" and original["env"].get("TWO") == "1\x0c2\n3", original["env"])


def test_categorize(check):
  check("the marked rows in the order of their keys (an array's row: the array), else the cursor's",
        jobactions.category_targets({"9001", "group|100", "9000"}) == ["9000", "9001", "100"] and jobactions.category_targets(set(), "group|7") == ["7"] and jobactions.category_targets(set()) == []
        and jobactions.marked_arrays({"9001", "group|100"}) == {"100"})
  jobs = {"9001": job("9001", "sim"), "100_1": job("100_1", "sweep")}
  check("what it keeps (the names; an array: its first task's) and says", jobactions.categorize_request(jobs, ["9001", "100"], {"100"})
        == ({"9001": "sim", "100": "sweep"}, "2 jobs: 9001, 100 (array)")
        and jobactions.categorize_request(jobs, ["9001"])[1] == "job: 9001"
        and jobactions.categorize_request({}, [str(i) for i in range(8)])[1] == "8 jobs: 0, 1, 2, 3, 4, 5 …")
  store = Store("lab")
  store.assign(["9000"], "proj X/tests", {})
  store.assign(["9002"], "proj X/production", {})
  store.hide("old")
  check("where they are now", jobactions.categorize_now(store, ["9001"]) == ("now in: no category", [])
        and jobactions.categorize_now(store, ["9000", "9001", "9003"]) == ("now in: no category (2), proj X/tests (1)", ["proj X/tests"]))
  nodes = jobactions.category_nodes(store)
  check("the categories as a tree: the jobs in each, the hidden ones", [(n["path"], n["parts"]) for n in nodes]
        == [("old", [("old", "dim"), ("  hidden", "dim italic")]), ("proj X", [("proj X", ""), ("  2", "dim")])]
        and [c["parts"] for c in nodes[1]["children"]] == [[("production", ""), ("  1", "dim")], [("tests", ""), ("  1", "dim")]], nodes)
  check("…without the counts", [n["parts"] for n in jobactions.category_nodes(store, counts=False)] == [[("old", "dim")], [("proj X", "")]])
  check("what it says when done", jobactions.categorized_text(1, "assign", "a/b") == "1 job put in a/b"
        and jobactions.categorized_text(2, "remove", None) == "2 jobs taken out of their category")


def test_run_array_check_of_a_huge_range(check):
  """A range typed in Run array's fields may be huge (a stop of 10^9): checked against the array's known tasks, at once"""
  import time
  states = {"5": "RUNNING", "7": "COMPLETED", "8": "FAILED"}
  started = time.monotonic()
  parts, spec = jobactions.run_array_check(states, "0", "1000000000", "1")
  took = time.monotonic() - started
  check("at once (not a loop over 10^9 ids)", took < 0.5, took)
  check("…the busy tasks in it said", spec == "0-1000000000" and "running (5); completed (7)" in parts[0][0], parts)
