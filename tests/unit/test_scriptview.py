"""The script view as data (slurp/scriptview.py, both frontends): its checks in steps (the text, the script and its
paths, then the environment), the checks as typed, a rule muted in the script, Test's and Submit's commands and what
they say, the array range of Submit's dialog"""
import os
import threading
import time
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
        [s[0] for s in steps] == ["text", "checked", "environment"] and steps[0][1:3] == (SCRIPT, path.stat().st_mtime)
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


def test_what_is_shown_is_not_all_of_the_file(check, monkeypatch, tmp_path):
  """A script that is not shown as it is in its file (longer than what is read, not all UTF-8, not readable) says so:
  it must not be written from what is shown (Save cut it at 1 MB)"""
  monkeypatch.setattr(checks, "cached_quota", lambda ttl=300: None)
  monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: {})
  path = tmp_path / "job.sh"
  def read():
    _, text, stamp, lacks = next(scriptview.check_steps(str(path)))
    again = scriptview.read_script(str(path)) # (Reload)
    assert again == (text, stamp, lacks) and stamp == path.stat().st_mtime
    return text, lacks
  path.write_text(SCRIPT)
  check("a script: its text, nothing lacks", read() == (SCRIPT, ""), read())
  path.write_text("")
  check("…an empty one too", read() == ("", ""), read())
  line = "# " + "é" * 48 + "\n"
  long = SCRIPT + line * (1024 * 1024 // len(line.encode()) + 1) + "srun ./last\n"
  path.write_text(long)
  shown = read()
  check("longer than 1 MB: its beginning, and that it is only that", long.startswith(shown[0].rstrip("\N{REPLACEMENT CHARACTER}"))
        and "srun ./last" not in shown[0] and shown[1] == "it is longer than 1 MB, only its beginning is shown and checked", (len(shown[0]), shown[1]))
  check("…why it is not edited, nor copied", scriptview.cannot_change(str(path), shown[1]) == "job.sh cannot be edited here: it is longer "
        "than 1 MB, only its beginning is shown and checked. Edit outside opens the file itself"
        and scriptview.cannot_copy(str(path), shown[1]).startswith("no copy of job.sh: it is longer than 1 MB"))
  exact = (SCRIPT + "#" * 1024 * 1024)[:1024 * 1024 - 1] + "\n"
  path.write_text(exact)
  check("1 MB to the byte: all of it is there", read() == (exact, ""), read()[1])
  path.write_bytes(SCRIPT.encode() + "# Zürich\n".encode("latin-1"))
  check("not all UTF-8: said (Save wrote \N{REPLACEMENT CHARACTER} for what is not)", read()
        == (SCRIPT + "# Z\N{REPLACEMENT CHARACTER}rich\n", "some of it is not UTF-8 text and shown as \N{REPLACEMENT CHARACTER}"), read())
  path.unlink()
  steps = list(scriptview.check_steps(str(path)))
  check("not there: no text, why (an empty editor's Save would have been the whole script)",
        steps[0] == ("text", "", None, "reading it failed (No such file or directory)"), steps[0])
  summary = lambda text, lacks: "".join(part[0] for part in scriptview.findings_summary([], "(checks)", text, lacks))
  said = [summary("", "reading it failed (why)"), summary("x", "it is too long"), summary("x", "")]
  check("…nor has it no problems; what was not seen of one that is too long, in the summary too",
        said == ["reading it failed (why)", "✓ no problems found  (checks) (it is too long)", "✓ no problems found  (checks)"], said)


def test_mute_in_the_file(check, tmp_path):
  """Mute … in this script: into what is in the file now, all of it and byte by byte"""
  path = tmp_path / "job.sh"
  rest = b"srun ./app\n" + b"# Z\xfcrich\r\n" + b"# filler\n" * 200_000 + b"srun ./last" # (Latin-1, a DOS line, 1.8 MB, no line break at the end)
  path.write_bytes(b"#!/bin/bash\n" + rest)
  path.chmod(0o750)
  scriptview.mute_in_file(str(path), "R01")
  check("only the comment is new", path.read_bytes() == b"#!/bin/bash\n# slurp: ignore R01\n" + rest and path.stat().st_mode & 0o777 == 0o750,
        (path.stat().st_size, len(rest)))
  scriptview.mute_in_file(str(path), "S03")
  check("…another rule: added to it", path.read_bytes() == b"#!/bin/bash\n# slurp: ignore R01 S03\n" + rest)
  before = path.stat().st_mtime_ns
  scriptview.mute_in_file(str(path), "S03")
  check("…once more: the file is left alone", path.stat().st_mtime_ns == before and path.read_bytes() == b"#!/bin/bash\n# slurp: ignore R01 S03\n" + rest)


def test_two_changes_of_a_script_at_once(check, monkeypatch, tmp_path):
  """Two rules muted one right after the other (each in a worker of its own), a Save meanwhile: one waits for the other (the
  second read the file as the first had just emptied it: one line was left of the script; or it wrote it without the first rule)"""
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT)
  real = scriptview.fs_write
  def slow_write(p, text):
    path.write_text("")
    time.sleep(0.3)
    real(p, text)
  monkeypatch.setattr(scriptview, "fs_write", slow_write)
  def one_after_the_other(*changes):
    threads = [threading.Thread(target=fn, args=(str(path), what)) for fn, what in changes]
    for t in threads:
      t.start()
      time.sleep(0.1)
    for t in threads:
      t.join()
    return path.read_text()
  text = one_after_the_other(*[(scriptview.mute_in_file, rule) for rule in ("R01", "S03", "B03")])
  bash, ignored, rest = text.split("\n", 2)
  check("all three rules, all of the script", sorted(ignored.split()[3:]) == ["B03", "R01", "S03"] and f"{bash}\n{rest}" == SCRIPT, text)
  text = one_after_the_other((scriptview.mute_in_file, "P01"), (scriptview.write_script, "#!/bin/bash\nsrun ./edited\n"))
  check("…a Save waits too: it is the last", text == "#!/bin/bash\nsrun ./edited\n", text)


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
  for what, line, want in (
    ("a rule that is there already (Mute pressed twice)", "# slurp: ignore B05, R01 S03", "# slurp: ignore B05, R01 S03"),
    ("words after the rules: before them (behind them it was not read, and Mute did nothing)", "# slurp: ignore B05 (it is meant so)", "# slurp: ignore B05 R01 (it is meant so)"),
    ("a DOS line", "# slurp: ignore B05\r", "# slurp: ignore B05 R01\r"),
    ("a comment without a rule in it", "# slurp: ignore this", "# slurp: ignore R01\n# slurp: ignore this"),
  ):
    text = scriptview.muted_text(f"#!/bin/bash\n{line}\nsrun x\n", "R01")
    check(what, text == f"#!/bin/bash\n{want}\nsrun x\n" and "R01" in checks.Script(text).ignored_rules, text)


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
  asked = scriptview.submit_question([], None, SCRIPT, "it is longer than 1 MB, only its beginning is shown and checked")
  check("a script that is not shown whole: said; whether it uses the task id is not known, so not that it does not", asked[0::2]
        == ("The checks found no errors or warnings, but it is longer than 1 MB, only its beginning is shown and checked. ", True), asked)
  check("…found so far (their last part runs)", [scriptview.submit_question(f, None, SCRIPT, partly=True)[0] for f in ([], found)]
        == ["The checks found no errors or warnings so far. ", problems.replace(" warnings. ", " warnings so far. ")], problems)
  asked = scriptview.submit_question([], None, SCRIPT, scriptview.NOT_ALL_UTF8)
  check("…all of it is shown, only not as it is in the file: that it does not use it is known", asked[2] is False, asked)
  asked = scriptview.submit_question(None, None, "", "reading it failed (x)")
  check("one that could not be read: whether it is an array is not known", asked[:3] == ("The checks are not done yet. ", None, True)
        and scriptview.submit_array(None, path, "", None, True) == (["sbatch", path], [("one job, or the array the script asks for itself", "dim")]), asked)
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


def test_a_change_of_the_file_meanwhile(check, monkeypatch, tmp_path):
  """The time of what is shown is that of before it was read: what changes the file meanwhile is seen as a change. And one change by
  slurp at a time: Save waits for a Mute that is under way"""
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT)
  before, real = path.stat().st_mtime, scriptview.read_shown
  def read_shown(name):
    shown = real(name)
    path.write_text(SCRIPT + "# changed\n")
    os.utime(path, (before + 5, before + 5))
    return shown
  with monkeypatch.context() as m:
    m.setattr(scriptview, "read_shown", read_shown)
    check("changed while it is read: the time it had", scriptview.read_script(str(path))[:2] == (SCRIPT, before))
  with scriptview.changing(str(path)):
    saving = threading.Thread(target=lambda: scriptview.write_script(str(path), "#!/bin/bash\n"), daemon=True)
    saving.start()
    saving.join(0.5)
    check("Save waits for another change", saving.is_alive() and path.read_text() == SCRIPT + "# changed\n", path.read_text())
  saving.join(5)
  check("…then it writes", not saving.is_alive() and path.read_text() == "#!/bin/bash\n", path.read_text())


def test_the_script_of_a_job_that_is_only_on_disk(check, monkeypatch, tmp_path):
  """A job whose script neither Slurm nor the accounting has: the file it was submitted with; longer than what is read,
  its context says so (Fixed copy wrote a copy of the beginning)"""
  from slurp.cluster.jobs import SACCT_FIELDS, Job
  for name, answer in (("gather_facts", None), ("finished_script", ""), ("submit_environment", None), ("run_probe", {}), ("tail_logs", {}), ("cached_quota", None)):
    monkeypatch.setattr(checks, name, lambda *a, answer=answer, **kw: answer)
  rec = dict.fromkeys(SACCT_FIELDS, "")
  rec.update(JobID="7", JobIDRaw="7", JobName="sim", WorkDir=str(tmp_path), State="COMPLETED", SubmitLine="sbatch job.sh")
  job = Job(rec)
  job.queued = False
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT)
  _, ctx = checks.check_job(job)
  check("read whole: nothing lacks", ctx.script.text == SCRIPT and ctx.lacks == "", ctx.lacks)
  path.write_text(SCRIPT + "# filler\n" * 150_000)
  _, ctx = checks.check_job(job)
  check("longer than 1 MB: said", ctx.lacks == "it is longer than 1 MB, only its beginning is shown and checked", ctx.lacks)
  monkeypatch.setattr(checks, "finished_script", lambda job: SCRIPT)
  _, ctx = checks.check_job(job)
  check("…the accounting has it: that one, whole", ctx.script.text == SCRIPT and ctx.lacks == "", ctx.lacks)
  monkeypatch.setattr(checks, "finished_script", lambda job: SCRIPT + "cp in.dat /data/Z\N{REPLACEMENT CHARACTER}rich/\n")
  _, ctx = checks.check_job(job)
  check("…not all of that is UTF-8: said (its copy had the sign that stands for it)", ctx.lacks == "some of it is not UTF-8 text and shown as \N{REPLACEMENT CHARACTER}", ctx.lacks)


def test_the_script_of_the_accounting(check, monkeypatch):
  """A finished job's script as sacct gives it: its lines as they are (what follows a form feed or U+2028 in a comment became a
  line of its own, a command, also in Fixed copy)"""
  from slurp.cluster import remote
  script = SCRIPT + "# old: \f rm -rf ./out\n# \u2028srun ./b\ntrue\n"
  said = "Batch Script for 7\n" + "-" * 80 + "\n"
  monkeypatch.setattr(remote, "run", lambda argv, **how: said + (script + "\n" if "7" in argv else "NONE\n"))
  class Seven:
    jid = "7"
  class Eight:
    jid = "8.batch"
  check("as it was submitted", checks.finished_script(Seven) == script, checks.finished_script(Seven))
  check("none kept", checks.finished_script(Eight) == "")


def test_a_long_script_changed_after_submission(check, monkeypatch, tmp_path):
  """P08 (a queued job's script was changed after it was submitted) for a script longer than what is read of the file: it
  was said of each of them, as what is read of it is never what Slurm has"""
  from slurp.cluster.jobs import SACCT_FIELDS, Job
  for name, answer in (("gather_facts", None), ("submit_environment", None), ("run_probe", {}), ("tail_logs", {}), ("cached_quota", None)):
    monkeypatch.setattr(checks, name, lambda *a, answer=answer, **kw: answer)
  rec = dict.fromkeys(SACCT_FIELDS, "")
  rec.update(JobID="7", JobIDRaw="7", JobName="sim", WorkDir=str(tmp_path), State="PENDING", SubmitLine="sbatch job.sh")
  job = Job(rec)
  job.queued = True
  path = tmp_path / "job.sh"
  def says(submitted, on_disk):
    job.script = submitted
    path.write_text(on_disk)
    return "P08" in [f.rule.id for f in checks.check_job(job)[0]]
  long = SCRIPT + "# é" * 400_000 + "\nsrun ./last\n"
  check("as it was submitted: not said", not says(long, long) and not says(SCRIPT, SCRIPT))
  cut = next(text for text in (SCRIPT + "#" * k + "# é" * 400_000 for k in range(4)) if "\N{REPLACEMENT CHARACTER}" in text.encode()[:1024 * 1024].decode(errors="replace"))
  check("…also where it is cut in the middle of a letter", not says(cut, cut))
  check("another one: said", says(long, long.replace("--mem=64", "--mem=65")) and says(SCRIPT, SCRIPT + "srun ./b\n") and says(SCRIPT, long))
