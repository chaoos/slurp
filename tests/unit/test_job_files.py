"""What the job list reads besides Slurm's records (cluster/jobs.py's annotate and fetch_scripts): no batch scripts with
the list, those of the user's own jobs once each when they are asked for, and what could not be asked is not wrong"""
import collections
import re
import shlex
import subprocess

import pytest

from slurp.cluster import jobs as J


class Cluster:
  """A cluster behind a connection: what was sent, and answers (scripts: {id: text}, sizes: {path: size}, tails)"""
  destination, user = "lab", "me"

  def __init__(self):
    self.sent, self.scripts, self.sizes, self.tails, self.down = [], {}, {}, {}, set()

  def run_many(self, requests, timeout=60, quiet=False, text=True, retry=True):
    self.sent.append([argv for argv, _, _ in requests])
    return [subprocess.CompletedProcess(argv, *self.answer(argv)) for argv, _, _ in requests]

  def run(self, argv, **kw):
    return self.run_many([(argv, None, None)])[0]

  def answer(self, argv):
    kind = "script" if "batch_script" in shlex.join(argv) else argv[0]
    if kind in self.down:
      return 255, "", "no answer from lab within 60 s"
    if kind == "script" and argv[0] == "sh":
      marker, out = argv[3], ""
      for jid in argv[4:]:
        text = self.scripts.get(jid.split("_")[0])
        out += f"{marker}\n{text or ''}\n{marker} {0 if text else 1}\n"
      return 0, out, ""
    if kind == "script":
      return (0, self.scripts[argv[3]], "") if argv[3] in self.scripts else (1, "", "Access denied")
    if kind == "stat":
      found = [p for p in argv[5:] if p in self.sizes]
      return int(len(found) < len(argv) - 5), "".join(f"{self.sizes[p]}|{p}\n" for p in found), ""
    marker = argv[3]
    return 0, "".join(f"\n{marker}\n{self.tails.get(p, '')}" for p in argv[4:]), ""

  def asked(self):
    """The ids whose scripts were asked for, in order"""
    return [jid for cmds in self.sent for argv in cmds if "batch_script" in shlex.join(argv) for jid in (argv[4:] if argv[0] == "sh" else argv[3:4])]


@pytest.fixture
def lab(monkeypatch):
  c = Cluster()
  monkeypatch.setattr(J, "conn", lambda: c)
  monkeypatch.setattr("slurp.cluster.remote.conn", lambda: c)
  for cache in ("SCRIPTS", "NO_SCRIPT", "ERR_SIZES"):
    monkeypatch.setattr(J, cache, {})
  return c


def job(jid, state="PENDING", user="me", srun="", **rec):
  r = dict.fromkeys(J.SACCT_FIELDS, "")
  r.update(JobID=jid, JobIDRaw=jid, JobName="run", User=user, State=state, NNodes="1", WorkDir="/w", SubmitLine="sbatch run.sh",
           Start="2026-11-01T10:00:00" if state != "PENDING" else "Unknown")
  r.update(rec)
  steps = [dict(r, JobID=f"{jid}.0", SubmitLine=srun)] if srun else []
  return J.Job(r, steps=steps, queued=state in ("PENDING", "RUNNING"))


def test_the_list_asks_for_no_script(check, lab):
  jobs = [job(f"{a}_{t}") for a in range(100, 400) for t in range(5)] + [job(str(n), user="other") for n in range(1000, 2000)]
  lab.scripts = {str(n): "#!/bin/bash\nsrun ./a\n" for n in range(100, 2000)}
  J.annotate(jobs, scripts=None)
  check("no command for 2,500 pending jobs without files", lab.sent == [], [c[:4] for cmds in lab.sent for c in cmds][:3])
  check("until then: the sbatch line", {j.command for j in jobs} == {"sbatch run.sh"} and all(j.annotated for j in jobs))
  missing = J.scriptless(jobs)
  check("the user's own are known to be missing: once per array, nobody else's", list(missing) == [str(a) for a in range(100, 400)], len(missing))


def test_fetched_once(check, lab):
  text = "#!/bin/bash\n#SBATCH -N 1\n\n# not srun\nsrun ./sim in_$SLURM_ARRAY_TASK_ID.dat\n\n"
  jobs = [job("7_1"), job("7_2"), job("7_3", "RUNNING", srun="srun ./other"), job("8"), job("9"), job("10", SubmitLine="salloc -N 1"),
          job("11", "COMPLETED")]
  lab.scripts = {"7": text, "8": "#!/bin/sh\nhostname\n"}
  missing = J.scriptless(jobs)
  check("missing: queued, without an srun step, no salloc", missing == {"7": "7_1", "8": "8", "9": "9"}, missing)
  J.fetch_scripts(missing.values())
  check("one round trip, one command", len(lab.sent) == 1 and len(lab.sent[0]) == 1, lab.sent)
  got = J.give_scripts(jobs)
  check("each task gets it, as it was submitted (its empty lines too)", [j.jid for j in got] == ["7_1", "7_2", "7_3", "8"] and jobs[0].script == text, [j.jid for j in got])
  check("the command: its srun line, of this task", [j.command for j in jobs[:4]] == ["srun ./sim in_1.dat", "srun ./sim in_2.dat", "srun ./other", "sbatch run.sh"],
        [j.command for j in jobs[:4]])
  J.annotate(again := [job("7_1"), job("7_4"), job("9")], scripts=None)
  check("the next load: here already, for a new task too", again[1].command == "srun ./sim in_4.dat" and len(lab.sent) == 1)
  check("the one Slurm had none for: not asked for again at once", J.scriptless(again) == {}, J.scriptless(again))
  J.NO_SCRIPT[("lab", "9")] -= J.SCRIPT_AGAIN
  check("…but later", J.scriptless(again) == {"9": "9"})
  check("batch_script (the job's window): from here", J.batch_script("7_4") == text and len(lab.sent) == 1)


def test_no_answer_is_not_none(check, lab):
  """A lost connection, or a controller that does not answer: the scripts are asked for again with the next load"""
  jobs = [job("7_1"), job("8")]
  lab.scripts = {"7": "#!/bin/sh\nsrun ./a\n"}
  lab.down = {"script"}
  J.fetch_scripts(J.scriptless(jobs).values())
  check("still missing", J.scriptless(jobs) == {"7": "7_1", "8": "8"} and J.NO_SCRIPT == {}, J.NO_SCRIPT)
  lab.down = set()
  answer = lab.answer
  for said in ("Unable to contact slurm controller (connect failure)", "job script retrieval failed: Socket timed out on send/recv operation"):
    lab.answer = lambda argv: (0, f"{argv[3]}\n\n{argv[3]} 1\n" * 2, f"scontrol: error: {said}")
    J.fetch_scripts(J.scriptless(jobs).values())
    check(f"{said[:25]}…: the same", len(J.scriptless(jobs)) == 2, J.NO_SCRIPT)
  lab.answer = answer
  J.fetch_scripts(J.scriptless(jobs).values())
  check("then: the one there is, and that there is none of the other", ("lab", "7") in J.SCRIPTS and J.scriptless(jobs) == {"7": "7_1"}, J.scriptless(jobs))
  J.give_scripts(jobs)
  check("nothing left", J.scriptless(jobs) == {})


def test_an_error_file_of_two_jobs(check, lab):
  """The size of an ended job's error file is asked once, until another job that writes it ended too"""
  def load(b_state, b_end="Unknown"):
    return [j.err for j in J.annotate([job("1", "COMPLETED", End="2026-11-01T11:00:00", **files), job("2", b_state, End=b_end, **files)], scripts=None)]
  files = dict(StdOut="s-%j.out", StdErr="err.log")
  lab.sizes = {"/w/err.log": 0}
  check("the first ended, the second waits", load("PENDING")[0] == ("file", 0))
  sent = len(lab.sent)
  load("PENDING")
  check("not asked for again", len(lab.sent) == sent, lab.sent)
  lab.sizes = {"/w/err.log": 5000}
  check("the second ran and failed: what it wrote", load("FAILED", "2026-11-01T12:00:00") == [("file", 5000)] * 2)


def test_many_scripts_few_commands(check, lab):
  lab.scripts = {str(n): f"#!/bin/sh\n./a {n}\n" for n in range(261)}
  J.fetch_scripts([str(n) for n in range(261)])
  check("261 scripts: 14 commands in one round trip", [len(cmds) for cmds in lab.sent] == [14], [len(cmds) for cmds in lab.sent])
  check("each its own", all(J.SCRIPTS[("lab", str(n))] == f"#!/bin/sh\n./a {n}\n" for n in range(261)))


def test_the_command_in_a_shell(check, tmp_path):
  """(SCRIPTS_COMMAND as a shell runs it, with a scontrol that knows two jobs)"""
  (tmp_path / "scontrol").write_text("#!/bin/sh\ncase $3 in 1|2_4) printf '#!/bin/sh\\necho %s | cat\\n' \"$3\";; *) echo 'Invalid job id' >&2; exit 1;; esac\n")
  (tmp_path / "scontrol").chmod(0o755)
  out = subprocess.run(["sh", "-c", J.SCRIPTS_COMMAND, "==m==", "1", "3", "2_4"], capture_output=True, text=True, env={"PATH": f"{tmp_path}:/usr/bin:/bin"}).stdout
  check("for each: the marker, the script, the marker with the exit code",
        out == "==m==\n#!/bin/sh\necho 1 | cat\n\n==m== 0\n==m==\n\n==m== 1\n==m==\n#!/bin/sh\necho 2_4 | cat\n\n==m== 0\n", out)


def test_a_job_that_is_opened(check, lab):
  """annotate of one job (a window): its script with it, also another user's (an administrator may read it)"""
  lab.scripts = {"5": "#!/bin/sh\nsrun ./x\n"}
  a = J.annotate([job("5", user="other")])[0]
  check("fetched", a.command == "srun ./x" and lab.asked() == ["5"], (a.command, lab.asked()))
  J.annotate([job("6"), job("6")])
  J.annotate([job("6")])
  check("one Slurm has none for: asked for each time", lab.asked() == ["5", "6", "6"], lab.asked())


def test_what_could_not_be_asked_stays(check, lab):
  files = dict(StdOut="s-%j.out", StdErr="s-%j.err")
  def jobs():
    return [job("1", "RUNNING", srun="srun ./a", **files), job("2", "COMPLETED", **files), job("3", "FAILED", **files)]
  lab.sizes = {"/w/s-1.err": 5, "/w/s-3.err": 7}
  lab.tails = {"/w/s-1.out": "step 3/10\n"}
  first = J.annotate(jobs(), scripts=None)
  check("sizes, a missing file, the progress", [j.err for j in first] == [("file", 5), ("missing", 0), ("file", 7)] and first[0].progress.current == 3, [j.err for j in first])
  lab.down = {"stat", "sh"}
  J.ERR_SIZES.clear()
  second = jobs()
  for old, new in zip(first, second): # (as the job list's load does)
    new.err, new.progress = old.err, old.progress
  J.annotate(second, scripts=None)
  check("no answer: as the last load found them, not all missing", [j.err for j in second] == [j.err for j in first] and second[0].progress is first[0].progress, [j.err for j in second])
  third = J.annotate(jobs(), scripts=None)
  check("never known: nothing said", [j.err for j in third] == [(None, 0)] * 3, [j.err for j in third])
  check("the commands per file kind: 1 for 200 files", collections.Counter(re.sub(r"\W.*", "", c[0]) for c in lab.sent[0]) == {"stat": 1, "sh": 1})
