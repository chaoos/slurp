"""The interactive job as data for both frontends (slurp/jobactions.py): its command written from the fields, its
title and explanation, its sbatch (run once, in the login directory, with Slurm's time format) and what it says."""
from types import SimpleNamespace

from slurp import jobactions


def test_the_command(check):
  check("the fields' defaults: one node, an hour, sleep infinity, no output", jobactions.interactive_job_command() ==
        "sbatch --job-name=interactive \\\n  --nodes=1 --ntasks-per-node=1 \\\n  --time=01:00:00 \\\n  --output=/dev/null \\\n  --wrap='sleep infinity'")
  text = jobactions.interactive_job_command("my job", "2", "00:30:00", "debug", "proj 2", "4")
  check("every field: quoted where it needs it", "--job-name='my job'" in text and "--nodes=2" in text and "--time=00:30:00" in text
        and "--partition=debug" in text and "--account='proj 2'" in text and "--gpus-per-node=4" in text, text)
  args, why = jobactions.array_command(text)
  check("…one command for sbatch (lines joined)", why is None and args[:2] == ["sbatch", "--job-name=my job"] and args[-1] == "--wrap=sleep infinity", args)
  check("empty fields: their defaults", "--job-name=interactive" in jobactions.interactive_job_command("", "", "")
        and "--nodes=1 " in jobactions.interactive_job_command("", "", "") and "--time=01:00:00" in jobactions.interactive_job_command("", "", ""))
  check("the time limits offered", jobactions.TIME_LIMITS[0] == "00:30:00" and "1-00:00:00" in jobactions.TIME_LIMITS)
  check("the title names the tab, also a browser's on an SSH tab and the terminal's on a local one", jobactions.interactive_title("daint") == "Interactive job on daint"
        and jobactions.interactive_title("daint", web=True) == "Interactive job on daint" and jobactions.interactive_title("Local", local=True) == "Interactive job on Local")
  check("…a browser's on a local tab: where it runs (L3.2)", jobactions.interactive_title("Local", local=True, web=True) == "Interactive job on the machine slurp runs on")
  check("the explanation, no key in it", jobactions.INTERACTIVE_EXPLANATION.startswith("The job runs 'sleep infinity'"))


def test_submit_and_what_it_says(check, monkeypatch):
  from slurp.cluster import remote
  ran = []
  def run_cmd(args, timeout=60, env=None, cwd=None, retry=True, **kw):
    ran.append((args, env, cwd, retry))
    return SimpleNamespace(returncode=0, stdout="Submitted batch job 4242\n", stderr="")
  monkeypatch.setattr(remote, "run_cmd", run_cmd)
  res = jobactions.submit_interactive(["sbatch", "--wrap=sleep infinity"], "/users/me")
  check("sbatch once (never sent again after a reconnect), in the login directory, with Slurm's standard time",
        ran == [(["sbatch", "--wrap=sleep infinity"], remote.SLURM_ENV, "/users/me", False)], ran)
  jobactions.submit_interactive(["sbatch"], "")
  check("…no login directory: where it runs", ran[-1][2] is None)
  check("submitted: the job's id", jobactions.submitted_text(res) == ("submitted interactive job 4242", "information"))
  check("…no id in the answer: ?", jobactions.submitted_text(SimpleNamespace(returncode=0, stdout="ok", stderr="")) == ("submitted interactive job ?", "information"))
  bad = SimpleNamespace(returncode=1, stdout="", stderr="sbatch: error: invalid partition specified: x\n")
  check("failed: sbatch's words", jobactions.submitted_text(bad) == ("sbatch failed: sbatch: error: invalid partition specified: x", "error"))
  check("…at most 300 characters", len(jobactions.submitted_text(SimpleNamespace(returncode=1, stdout="e" * 999, stderr=""))[0]) == len("sbatch failed: ") + 300)


def test_partitions(check, monkeypatch):
  from slurp.cluster import remote
  asked = []
  def run(cmd, timeout=60, quiet=False):
    asked.append((cmd, quiet))
    return "normal*\ndebug\ngpu\n"
  monkeypatch.setattr(remote, "run", run)
  check("sinfo's partitions, the default without its *", jobactions.interactive_partitions() == ["normal", "debug", "gpu"]
        and asked == [(["sinfo", "-h", "-o", "%P"], True)], asked)
