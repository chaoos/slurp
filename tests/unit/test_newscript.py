"""New job script as data for both frontends (slurp/newscript.py): the title (a browser's on a local tab says where it
writes), the cluster's choices, the fields a kind and a partition fill in with the partition's note, the file named
after the job, the script of the fields as typed, Create (never over a file, logs/ next to it; here on this machine)."""
import os

from slurp import newscript as NS
from slurp.checks.engine import Facts, Partition


def facts():
  return Facts(partitions={"normal": Partition("normal", default=True, max_minutes=1440, cpus=256, mem_mb=512000, sockets=2, cores=64, threads=2),
                           "gpu": Partition("gpu", max_minutes=720, cpus=288, mem_mb=860000, gpus=4, sockets=4, cores=72, threads=1),
                           "debug": Partition("debug", max_minutes=30, cpus=128)},
               accounts=["acct1", "proj2"], site={"numa_domains": 8})


def test_texts_and_choices(check):
  check("the terminal's title, also a browser's on an SSH tab", NS.title() == "New job script" and NS.title(local=False, web=True) == "New job script"
        and NS.title(local=True) == "New job script")
  check("a browser's on a local tab: where it writes (L3.2)", NS.title(local=True, web=True) == "New job script on the machine slurp runs on")
  check("the kinds as choices, hybrid among them", ("Hybrid MPI + OpenMP: a task per NUMA domain, threads inside", "hybrid") in NS.kinds()
        and len(NS.kinds()) == 8)
  f = facts()
  check("the accounts as the cluster lists them", NS.account_choices(f) == [("acct1", "acct1"), ("proj2", "proj2")])
  check("the partitions: the default first, then by name, each with its numbers", NS.partition_choices(f) == [
    ("normal (256 CPUs, max 1-00:00:00)", "normal"), ("debug (128 CPUs, max 00:30:00)", "debug"), ("gpu (288 CPUs, 4 GPUs, max 12:00:00)", "gpu")],
    NS.partition_choices(f))
  check("the partition chosen; none: the default; no facts yet: none", NS.partition(f, "gpu").name == "gpu" and NS.partition(f, None).name == "normal"
        and NS.partition(f, object()).name == "normal" and NS.partition(None, "gpu") is None)


def test_defaults(check):
  f = facts()
  values, note = NS.defaults("gpu", f, "gpu")
  check("GPU on the gpu partition: a task per GPU, the cores shared out", values == {"nodes": "1", "ntasks_per_node": "4", "cpus_per_task": "72",
        "gpus_per_node": "4", "time": "01:00:00"}, values)
  check("…the partition's numbers in the note (dim)", note == [("gpu: 288 CPUs (4 sockets × 72 cores × 1 threads), 4 GPUs, 840 GB per node, at most 12:00:00", "dim")], note)
  values, _ = NS.defaults("hybrid", f, None)
  check("hybrid on the default partition: a task per NUMA domain of the site", values["ntasks_per_node"] == "8" and values["cpus_per_task"] == "16"
        and values["nodes"] == "2", values)
  values, note = NS.defaults("checkpoint", None, None)
  check("before the facts: the kind's own numbers, no note", values["time"] == "1-00:00:00" and note == [], (values, note))


def test_file_and_script(check):
  check("the first file: myjob.sh in the home", NS.first_path("/users/me") == "/users/me/myjob.sh")
  check("the file follows the job's name, in its directory", NS.named_path("/scratch/x/myjob.sh", "sim", "/users/me") == "/scratch/x/sim.sh")
  check("…no name: job.sh; no directory typed: the home", NS.named_path("myjob.sh", "", "/users/me") == "/users/me/job.sh")
  check("the file as Create writes it: typed relative or with ~, in the home (not in slurp's working directory)",
        NS.full_path("sim.sh", "/users/me") == "/users/me/sim.sh" and NS.full_path("run/sim.sh", "/users/me") == "/users/me/run/sim.sh"
        and NS.full_path("~/run/sim.sh", "/users/me") == "/users/me/run/sim.sh" and NS.full_path("/scratch/x/sim.sh", "/users/me") == "/scratch/x/sim.sh"
        and NS.full_path("  ", "/users/me") == "")
  text = NS.script(None, "serial", "sim", "", "", "1", "1", "1", "0", "", "run/sim.sh", "/users/me")
  check("…the script of one typed relative runs in its directory in the home", "--chdir=/users/me/run" in text, text[:500])
  text = NS.script(facts(), "gpu", "sim", "proj2", "gpu", "1", "4", "x", "4", "02:00:00", "/scratch/x/sim.sh", "/users/me")
  check("the script of the fields: name, account, partition, time, the directory of the file", all(s in text for s in (
    "#SBATCH --job-name=sim", "#SBATCH --account=proj2", "#SBATCH --partition=gpu", "#SBATCH --time=02:00:00", "--chdir=/scratch/x",
    "--ntasks-per-node=4")), text[:600])
  check("…a number that is none: its default", "#SBATCH --cpus-per-task=1" in text)
  text = NS.script(None, "serial", "", None, None, "", "", "", "", "", "", "/users/me")
  check("nothing typed, no facts: the defaults (myjob, the home, no account or partition)", "#SBATCH --job-name=myjob" in text
        and "--chdir=/users/me" in text and "--account" not in text and "--partition" not in text and "--time=01:00:00" in text, text[:500])


def test_create(check, tmp_path, monkeypatch):
  from slurp.cluster import remote
  monkeypatch.setattr(remote, "ssh_connection", None) # (this machine, as a local tab's worker)
  path = str(tmp_path / "a" / "job.sh")
  os.makedirs(os.path.dirname(path))
  NS.create(path, "#!/bin/bash\n")
  check("Create writes the file and logs/ next to it", open(path).read() == "#!/bin/bash\n" and os.path.isdir(tmp_path / "a" / "logs"))
  try:
    NS.create(path, "other")
    said = None
  except OSError as e:
    said = str(e)
  check("…never over a file that exists: said, the file as it was", said == f"{path} exists already: pick another name"
        and open(path).read() == "#!/bin/bash\n", said)
  try:
    NS.create(str(tmp_path / "missing" / "job.sh"), "x")
    said = None
  except OSError as e:
    said = str(e)
  check("…a write that fails: OSError", said is not None)
  os.makedirs(tmp_path / "b")
  (tmp_path / "b" / "logs").write_text("a file, no directory")
  try:
    NS.create(str(tmp_path / "b" / "job.sh"), "x")
    said = None
  except OSError as e:
    said = str(e)
  check("…logs/ that cannot be made: a write that failed, said with mkdir's words; the script not left behind",
        said and said.startswith(f"{tmp_path / 'b' / 'logs'}: mkdir:") and not os.path.exists(tmp_path / "b" / "job.sh"), said)
  class Lost:
    destination = "daint"
    def exists(self, path):
      return False
    def request(self, *a, **kw):
      raise EOFError("the session ended")
  monkeypatch.setattr(remote, "ssh_connection", Lost())
  try:
    NS.create("/users/me/job.sh", "x")
    said = None
  except OSError as e:
    said = str(e)
  check("…the tab's session ended while it wrote: OSError too, said as the others (not slurp's error)", said == "/users/me/job.sh: the session ended", said)
