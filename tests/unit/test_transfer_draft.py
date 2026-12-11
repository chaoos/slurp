"""A draft of a transfer (what a wizard says so far, as a Transfer) before the app takes it from a page
(transferwizard.validate): its id, route and where it runs are slurp's own values, its name and paths text without
control characters, a transfer job's partition, account and time limit single words as Slurm takes them; and the
place that writes them: the job's script never gets a second line out of a value (runner.job_script)"""
import pytest

from slurp import transferwizard as TW
from slurp.transfer import model as M, runner as RN


def draft(name="run42", **fields):
  ref = {"endpoint": "tab:jedi", "name": "jedi", "tab": {"destination": "jedi", "name": "jedi"}}
  return M.Transfer(M.new_id(), name, {**ref, "paths": ["/data/run 42", "/data/*.log"]}, {**ref, "path": "/scratch/in"}, **fields)


def test_a_draft_that_is_taken(check):
  check("a draft as the wizard makes it", TW.validate(draft()) == "", TW.validate(draft()))
  for route in M.ROUTES:
    for runs_on in M.RUNS_ON:
      check(f"{route}, {runs_on}", TW.validate(draft(route=route, runs_on=runs_on)) == "")
  job = {"partition": "xfer", "time": "24:00:00", "account": "proj-42.a_b", "resubmit": True, "login": "key", "checksum": True}
  check("a transfer job with its partition, time limit and account", TW.validate(draft(runs_on="job", options=job)) == "", TW.validate(draft(options=job)))
  for time in ("30", "30:00", "1:30:00", "2-12", "2-12:30", "2-12:30:00", "UNLIMITED", "infinite"):
    check(f"a time limit as Slurm takes it: {time}", TW.place_refusal(time=time) == "", TW.place_refusal(time=time))
  check("several partitions, an account with its site's signs", TW.place_refusal("normal,long", "g123@gpu+x") == "")
  check("none given: Slurm's own", TW.place_refusal() == "" and TW.validate(draft(options={"partition": "", "account": ""})) == "")
  check("a name with what names have (quotes, tags, signs, other scripts)", TW.validate(draft(name='my "data" <b>#1 & $HOME; Ünïcode 数据')) == "")


def test_a_draft_that_is_not_taken(check):
  hostile = "xfer\n#SBATCH --wrap=touch /tmp/pwned"
  check("a partition with a line break (it would be a line of the job's script)", TW.validate(draft(options={"partition": hostile})) == TW.PARTITION_WHY,
        TW.validate(draft(options={"partition": hostile})))
  for key, why in (("partition", TW.PARTITION_WHY), ("account", TW.ACCOUNT_WHY), ("time", TW.TIME_WHY)):
    for value in ("a b", "a\nb", "a\rb", "a\tb", "a;b", "$(id)", "`id`", "a\x00", "a b", "x" * 65, " ", 5, ["a"]):
      got = TW.validate(draft(options={key: value}))
      check(f"{key} {value!r}: not taken, with what it may be", got == why, got)
  check("the time limit: not words, not a date", all(TW.place_refusal(time=t) == TW.TIME_WHY for t in ("tomorrow", "1 day", "24:00:00:00", "-5", "1-", ":30")))
  check("a route that is not slurp's", TW.validate(draft(route="teleport")) == "the route 'teleport' is not one of slurp's"
        and TW.validate_route(["relay"]) != "" and TW.validate_route("relay") == "", TW.validate(draft(route="teleport")))
  check("a place it does not run in", TW.validate(draft(runs_on="cron")) == "'cron' is not a place slurp runs a transfer in", TW.validate(draft(runs_on="cron")))
  check("a login that is none", "is not a way a direct route logs in" in TW.validate(draft(options={"login": "root"})))
  for name in ("two\nlines", "a\x1b[31mred", "tab\there", "x" * 201, 7):
    check(f"the name {str(name)[:12]!r}: a line of text", TW.validate(draft(name=name)).startswith("the name of the transfer: a line of text"))
  t = draft()
  t.source["paths"] = ["/data/ok", "/data/a\nb"]
  check("a path with a line break", TW.validate(t) == "a path of the source has a line break or a control character in it", TW.validate(t))
  t = draft()
  t.dest["path"] = "/scratch/\x07"
  check("…the destination's", TW.validate(t) == "a path of the destination has a line break or a control character in it", TW.validate(t))
  t = draft()
  t.id = "../../etc"
  check("an id that is not slurp's (it names its folder on the cluster and its job)", TW.validate(t) == "the id of the transfer is not one of slurp's")
  t = draft()
  t.source = "tab:jedi"
  check("what is no transfer", TW.validate(t) == "the source is not an endpoint" and TW.validate({"id": "x"}) == "not a transfer" and TW.validate(None) != "")
  t = draft()
  t.options = None
  check("no options", TW.validate(t) == "the options of the transfer are not options")


def test_the_jobs_script_never_gets_a_line_from_a_value(check):
  t = draft(runs_on="job", options={"partition": "xfer", "time": "2-00:00:00", "account": "proj42"})
  script = RN.job_script(t, "/home/me/.local/state/slurp/transfers/" + t.id)
  check("the job's script: its options on #SBATCH lines, then the run", script.splitlines()[:7] == [
    "#!/bin/sh", f"#SBATCH --job-name=slurp-xfer-{t.id}", f"#SBATCH --output=/home/me/.local/state/slurp/transfers/{t.id}/job-%j.out",
    "#SBATCH --ntasks=1", "#SBATCH --time=2-00:00:00", "#SBATCH --partition=xfer", "#SBATCH --account=proj42"], script)
  for key in ("partition", "time", "account"):
    for value in ("x\ntouch /tmp/pwned", "x\r\ntouch /tmp/pwned", "x y", "x\x00"):
      t.options = {"partition": "xfer", "time": "1:00:00", key: value}
      with pytest.raises(ValueError) as refused:
        RN.job_script(t, "/f")
      check(f"{key} with {value[1:2]!r} in it: no script (what followed would be a line of it)", "a line break or a control character" in str(refused.value),
            str(refused.value))
  t.options = {}
  t.id = "x\ny"
  with pytest.raises(ValueError):
    RN.job_script(t, "/f")
  check("a transfer's name is only in a comment, as a Python string (one line whatever is in it)",
        "touch" not in [l.split()[0] for l in RN.job_script(draft(name="a\ntouch /tmp/pwned"), "/f").splitlines() if l.strip()])
