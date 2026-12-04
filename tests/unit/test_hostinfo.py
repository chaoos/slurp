"""The state of the machine a tab is logged in to (hostinfo.py): what its script prints on Linux and on macOS, the
health from the thresholds (what tripped, the worst first), Health's section of it; in cluster_info (clusterinfo.py):
a machine without Slurm is the machine only (its health is the tab's), a Slurm cluster gets "This login node" after
its own sections, its health stays Slurm's; the overview's health line of a tab without Slurm."""
import subprocess
import types

from slurp import clusterinfo as CI
from slurp import hostinfo as H
from slurp import overviewview as OV

LINUX = """\
OS Linux
KERNEL 6.8.0-45-generic
NAME login1
NCPU 8
MODEL Intel(R) Xeon(R) Gold 6248
MEM MemTotal:       16000000 kB
MEM MemFree:         1000000 kB
MEM MemAvailable:    8000000 kB
MEM SwapTotal:       2000000 kB
MEM SwapFree:        2000000 kB
LOAD 4.00 3.00 2.00 3/1200 12345
UPTIME 90061.5
OSNAME Rocky Linux 9.4 (Blue Onyx)
STAT1 cpu  1000 0 500 8000 100 0 0 0 0 0
STAT2 cpu  1300 0 600 8550 150 0 0 0 0 0
PSI cpu some avg10=1.50 avg60=1.00 avg300=0.50 total=1
PSI memory some avg10=0.00 avg60=0.00 avg300=0.00 total=1
PSI memory full avg10=0.00 avg60=0.00 avg300=0.00 total=1
PSI io some avg10=2.25 avg60=0.00 avg300=0.00 total=1
CG memory.max 8589934592
CG memory.current 1073741824
CG cpu.max 400000 100000
USERS 7
SESSIONS 12
PROCS 640
MYPROCS 23
TOP  95.0 204800 python
TOP  12.5  10240 sshd: me@pts/0
DF / /dev/sda1 100000000 50000000 50000000 50% /
DF /tmp /dev/sda2 1000000 950000 50000 95% /tmp
"""

MAC = """\
OS Darwin
KERNEL 23.5.0
NAME mymac
NCPU 10
MODEL Apple M2 Pro
MEMBYTES 17179869184
MACLOAD { 2.50 2.00 1.80 }
BOOT 1700000000
NOW 1700086400
OSNAME macOS 14.5
VM Mach Virtual Memory Statistics: (page size of 16384 bytes)
VM Pages free:                               40000.
VM Pages active:                            300000.
VM Pages inactive:                          200000.
VM Pages speculative:                        10000.
VM Pages purgeable:                           5000.
MACSWAP total = 2048.00M  used = 512.00M  free = 1536.00M  (encrypted)
MACCPU CPU usage: 12.50% user, 7.50% sys, 80.00% idle
USERS 1
SESSIONS 3
PROCS 600
MYPROCS 450
TOP  30.0 512000 Safari
DF / /dev/disk3s1s1 500000000 100000000 400000000 20% /
"""


def test_linux(check):
  h = H.parse(LINUX)
  check("the machine: its name, OS, kernel, up since, CPUs", (h["name"], h["os_name"], h["kernel"], h["cpus"], h["model"], round(h["uptime"]))
        == ("login1", "Rocky Linux 9.4 (Blue Onyx)", "6.8.0-45-generic", 8, "Intel(R) Xeon(R) Gold 6248", 90062), h)
  check("load, running of all", h["load"] == (4.0, 3.0, 2.0) and (h["running"], h["threads"]) == (3, 1200), h["load"])
  check("CPU use from the two samples of /proc/stat: 300 user, 100 system, 550 idle, 50 iowait of 1000",
        {k: round(v) for k, v in h["cpu"].items()} == {"user": 30, "system": 10, "iowait": 5, "steal": 0, "busy": 40}, h["cpu"])
  check("memory: available, swap", h["mem"] == {"total": 16000000, "available": 8000000, "swap_total": 2000000, "swap_used": 0}, h["mem"])
  check("pressure: avg10 of some", h["psi"] == {"cpu": 1.5, "memory": 0.0, "io": 2.25}, h["psi"])
  check("your limits (cgroup v2): memory, its use, CPUs", h["limits"] == {"memory": 8388608, "memory_used": 1048576, "cpus": 4.0}, h["limits"])
  check("users and processes: counts", (h["users"], h["sessions"], h["procs"], h["my_procs"]) == (7, 12, 640, 23))
  check("the busiest processes: CPU %, memory, command (no user)", h["top"] == [(95.0, 204800, "python"), (12.5, 10240, "sshd: me@pts/0")], h["top"])
  check("the disks", h["disks"] == [("/", 100000000, 50000000, 50000000, 50), ("/tmp", 1000000, 950000, 50000, 95)], h["disks"])
  level, why = H.host_health(h)
  check("degraded: /tmp 95 % full (the load 0.5 per CPU is fine)", (level, why) == ("warn", "/tmp 95 % full"), (level, why))
  check("nothing printed: None (did not answer)", H.parse("") is None and H.host_health(None) == ("bad", "the machine did not answer"))


def test_macos(check):
  h = H.parse(MAC)
  check("macOS: load from sysctl, up from the boot time", h["load"] == (2.5, 2.0, 1.8) and h["uptime"] == 86400 and h["cpus"] == 10, h)
  check("…memory: free + inactive + speculative + purgeable pages", h["mem"] == {"total": 16777216, "available": (40000 + 200000 + 10000 + 5000) * 16,
        "swap_total": 2097152, "swap_used": 524288}, h["mem"])
  check("…CPU use from top", {k: round(v, 1) for k, v in h["cpu"].items()} == {"user": 12.5, "system": 7.5, "iowait": 0.0, "steal": 0.0, "busy": 20.0}, h["cpu"])
  check("…no PSI, no cgroup", h["psi"] == {} and h["limits"] == {})
  check("healthy: load per CPU, memory available, users", H.host_health(h) == ("good", "load 0.25 per CPU, 24 % memory available, 1 user"), H.host_health(h))
  rows = H.sections(h)[0]["rows"]
  labels = [r[1][0][0] for r in rows if r[0] == "row"]
  check("its section: no iowait or steal on macOS, no pressure, no limits", "Pressure" not in labels and "Your limits" not in labels
        and "iowait" not in str(rows), labels)


def mem(available, total=100):
  return {"total": total, "available": available, "swap_total": 0, "swap_used": 0}

def test_thresholds(check):
  base = H.parse(LINUX) | {"disks": [], "psi": {}, "cpu": None}
  def health(**kw):
    return H.host_health(base | kw)
  check("memory: 14 % available degraded, 4 % unhealthy", health(mem=mem(14))[0] == "warn" and health(mem=mem(4)) == ("bad", "4 % memory available"))
  check("load per CPU: 1.1 degraded, 2.1 unhealthy (8 CPUs)", health(load=(8.8, 1, 1))[0] == "warn" and health(load=(16.8, 1, 1)) == ("bad", "load 2.10 per CPU"))
  check("CPUs 95 % busy, iowait 25 %, steal 12 %: degraded", health(load=(1, 1, 1), cpu={"busy": 95, "user": 90, "system": 5, "iowait": 25, "steal": 12})
        == ("warn", "CPUs 95 % busy, iowait 25 %, steal 12 %"))
  check("memory pressure 25 %: unhealthy; CPU 60 %, I/O 40 %: degraded", health(load=(1, 1, 1), psi={"memory": 25, "cpu": 60, "io": 40})
        == ("bad", "memory pressure 25 %, cpu pressure 60 %, io pressure 40 %"))
  check("a disk 98 % full: unhealthy, 90 %: degraded", health(load=(1, 1, 1), disks=[("/", 100, 98, 2, 98)]) == ("bad", "/ 98 % full")
        and health(load=(1, 1, 1), disks=[("/tmp", 100, 90, 10, 90)])[0] == "warn")
  swap = {"total": 100, "available": 50, "swap_total": 100, "swap_used": 80}
  check("swap used while memory is plenty: fine; while memory is low: degraded", health(load=(1, 1, 1), mem=swap)[0] == "good"
        and health(load=(1, 1, 1), mem=swap | {"available": 10}) == ("warn", "10 % memory available, swap 80 % used"))
  check("the worst first", health(load=(9, 1, 1), mem=mem(3)) == ("bad", "3 % memory available, load 1.12 per CPU"))


def test_the_section(check):
  section = H.sections(H.parse(LINUX), H.LOGIN_TITLE)[0]
  rows = {r[1][0][0]: "".join(p[0] for p in r[2]) for r in section["rows"] if r[0] == "row"}
  check("its title and rows", section["title"] == "This login node" and list(rows) == ["Health", "Machine", "CPUs", "Load", "CPU use", "Memory",
        "Pressure", "Your limits", "Users", "Disks", "Busiest"], list(rows))
  check("…what they say", rows["Health"] == "● degraded: /tmp 95 % full" and rows["Users"] == "7 users logged in (12 sessions) · 640 processes, 23 yours"
        and rows["Your limits"] == "memory 8.0 GiB (using 1.0 GiB), 4 CPUs" and "up 1 d 1 h" in rows["Machine"]
        and rows["Disks"] == "/ 50 % full (47.7 GiB free) · /tmp 95 % full (48.8 MiB free)", rows)
  disks = next(r[2] for r in section["rows"] if r[0] == "row" and r[1][0][0] == "Disks")
  check("…a full one coloured", ("/tmp 95 % full (48.8 MiB free)", "yellow") in disks, disks)
  check("the busiest processes: a table", section["rows"][-1][0] == "table" and section["rows"][-1][2][0][2] == [("python", "")])


def done(stdout="", returncode=0, stderr=""):
  return subprocess.CompletedProcess([], returncode, stdout, stderr)

def test_in_cluster_info(check, monkeypatch):
  asked = []
  def no_slurm(cmds, timeout=60):
    asked.append([c[0] for c in cmds])
    return [done(LINUX) if c[0] == "sh" else done("", 127, f"sh: {c[0]}: command not found") for c in cmds]
  monkeypatch.setattr(CI, "run_many", no_slurm)
  info = CI.cluster_info()
  check("no Slurm there: the machine only; its health is the tab's", info["no_slurm"] and not info["failed"] and CI.cluster_health(info) == ("warn", "/tmp 95 % full")
        and [s["title"] for s in CI.info_sections(info)] == ["This machine"], info)
  info = CI.cluster_info(slurm=False)
  check("…known before: only the machine is asked", asked[-1] == ["sh"] and info["no_slurm"], asked)
  cluster = types.SimpleNamespace(no_slurm=True)
  check("the overview's line of a tab without Slurm: the machine's health", OV.health(cluster, {"info": info}, info) == [("● degraded: /tmp 95 % full", "bold yellow")])
  failed = CI.no_slurm_info(None, ["timeout"])
  check("…the machine did not answer: said", OV.health(cluster, {"info": failed}, failed) == [("the machine did not answer: timeout", "red")],
        OV.health(cluster, {"info": failed}, failed))
  def slurm(cmds, timeout=60):
    out = {"sinfo": done("nid001|idle\n"), "squeue": done(""), "scontrol": done("No reservations in the system\n")}
    return [done(LINUX) if c[0] == "sh" else done("slurm 24.05.1") if c[-1] == "--version" else out[c[0]] for c in cmds]
  monkeypatch.setattr(CI, "run_many", slurm)
  monkeypatch.setattr("slurp.checks.engine.gather_facts", lambda: None)
  info = CI.cluster_info()
  titles = [s["title"] for s in CI.info_sections(info)]
  check("a Slurm cluster: its sections, then This login node; its health stays Slurm's", not info.get("no_slurm") and titles[-1] == "This login node"
        and "Health" in titles and CI.cluster_health(info) == ("good", "all 1 nodes usable"), (titles, CI.cluster_health(info)))
