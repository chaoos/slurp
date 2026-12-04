"""The state of the machine a tab is logged in to (Health: "This machine" on a machine without Slurm, "This login node"
under a Slurm cluster's sections; the overview's health line of a tab without Slurm), from what every Linux and macOS
has: the load, the CPUs' use (sampled over a second), the memory, the pressure (Linux PSI), the user's limits (cgroup
v2), how many users are logged in (counts only, no names), the busiest processes (no users), the fullness of /, /tmp
and /var/tmp. One shell script in the round trip of clusterinfo.cluster_info; nothing installed, nothing as root.

The health of the machine from THRESHOLDS: degraded or unhealthy, and what tripped. No Textual, no Rich: a text with
a style is parts, [(text, style)] with Rich's style names."""

import re

import humanize

# (measure: (degraded from, unhealthy from); None: no level); "below" measures are bad when small
THRESHOLDS = {
  "mem_available": (15, 5),   # % of the memory available (below)
  "load_per_cpu": (1.0, 2.0), # the 1-minute load per CPU (above)
  "cpu_busy": (90, None),     # % of the CPUs busy (user + system), sampled over a second (above)
  "iowait": (20, None),       # % (above)
  "steal": (10, None),        # % taken by the hypervisor (above)
  "psi_memory": (5, 20),      # PSI avg10 "some" of the memory, % (above)
  "psi_cpu": (50, None),      # …of the CPUs
  "psi_io": (30, None),       # …of I/O
  "disk": (90, 98),           # % full of /, /tmp, /var/tmp (above)
  "swap_used": (50, None),    # % of the swap used, only while memory is low too (above)
}
DISKS = ("/", "/tmp", "/var/tmp")
TOP = 5 # the busiest processes shown

SCRIPT = r"""
echo "OS $(uname -s)"; echo "KERNEL $(uname -r)"; echo "NAME $(hostname 2>/dev/null)"
if [ "$(uname -s)" = Darwin ]; then
  echo "NCPU $(sysctl -n hw.ncpu 2>/dev/null)"
  echo "MODEL $(sysctl -n machdep.cpu.brand_string 2>/dev/null)"
  echo "MEMBYTES $(sysctl -n hw.memsize 2>/dev/null)"
  echo "MACLOAD $(sysctl -n vm.loadavg 2>/dev/null)"
  echo "BOOT $(sysctl -n kern.boottime 2>/dev/null | sed 's/.*sec = \([0-9]*\).*/\1/')"; echo "NOW $(date +%s)"
  echo "OSNAME $(sw_vers -productName 2>/dev/null) $(sw_vers -productVersion 2>/dev/null)"
  vm_stat 2>/dev/null | sed 's/^/VM /'
  echo "MACSWAP $(sysctl -n vm.swapusage 2>/dev/null)"
  top -l 2 -n 0 -s 1 2>/dev/null | grep "CPU usage" | tail -1 | sed 's/^/MACCPU /'
else
  echo "NCPU $(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN 2>/dev/null)"
  grep -m1 "model name" /proc/cpuinfo 2>/dev/null | sed 's/^[^:]*: */MODEL /'
  sed 's/^/MEM /' /proc/meminfo 2>/dev/null
  echo "LOAD $(cat /proc/loadavg 2>/dev/null)"
  echo "UPTIME $(cut -d' ' -f1 /proc/uptime 2>/dev/null)"
  (. /etc/os-release 2>/dev/null; echo "OSNAME ${PRETTY_NAME:-}")
  head -1 /proc/stat 2>/dev/null | sed 's/^/STAT1 /'; sleep 1; head -1 /proc/stat 2>/dev/null | sed 's/^/STAT2 /'
  for p in cpu memory io; do [ -r /proc/pressure/$p ] && sed "s/^/PSI $p /" /proc/pressure/$p; done
  d=/sys/fs/cgroup/user.slice/user-$(id -u).slice
  for f in memory.max memory.current cpu.max; do [ -r "$d/$f" ] && echo "CG $f $(cat "$d/$f")"; done
fi
echo "USERS $(who 2>/dev/null | awk '{print $1}' | sort -u | wc -l)"; echo "SESSIONS $(who 2>/dev/null | wc -l)"
echo "PROCS $(ps -A -o pid= 2>/dev/null | wc -l)"; echo "MYPROCS $(ps -U "$(id -u)" -o pid= 2>/dev/null | wc -l)"
ps -A -o pcpu=,rss=,comm= 2>/dev/null | sort -rn | head -n %(top)d | sed 's/^/TOP /'
for m in %(disks)s; do df -kP "$m" 2>/dev/null | tail -n +2 | sed "s|^|DF $m |"; done
true
""".replace("%(top)d", str(TOP)).replace("%(disks)s", " ".join(DISKS))

def command():
  """The command of the round trip (cluster_info runs it with Slurm's, or alone)"""
  return ["sh", "-c", SCRIPT]


def number(text, kind=float):
  try:
    return kind(text)
  except (TypeError, ValueError):
    return None

def parse(out):
  """What the script printed -> {"os", "kernel", "name", "os_name", "model", "cpus", "uptime" (s), "load": (1, 5, 15),
  "running", "threads", "cpu": {"busy", "user", "system", "iowait", "steal"} (%) | None, "mem": {"total", "available",
  "swap_total", "swap_used"} (kB) | None, "psi": {"cpu", "memory", "io"} (avg10 "some", %), "limits": {"memory", "memory_used"
  (kB), "cpus"}, "users", "sessions", "procs", "my_procs", "top": [(cpu %, kB, command)], "disks": [(mount, kB size,
  kB used, kB free, % full)]}; None: it printed nothing of the machine"""
  h = {"os": "", "kernel": "", "name": "", "os_name": "", "model": "", "cpus": None, "uptime": None, "load": None, "running": None,
       "threads": None, "cpu": None, "mem": None, "psi": {}, "limits": {}, "users": None, "sessions": None, "procs": None,
       "my_procs": None, "top": [], "disks": []}
  meminfo, stat, vm, boot, now, page = {}, {}, {}, None, None, 4096
  for line in (out or "").splitlines():
    key, _, rest = line.partition(" ")
    rest = rest.strip()
    if key == "OS":
      h["os"] = rest
    elif key == "KERNEL":
      h["kernel"] = rest
    elif key == "NAME":
      h["name"] = rest
    elif key == "OSNAME":
      h["os_name"] = rest.strip()
    elif key == "MODEL":
      h["model"] = re.sub(r"\s+", " ", rest)
    elif key == "NCPU":
      h["cpus"] = number(rest, int)
    elif key == "MEM":
      name, _, value = rest.partition(":")
      meminfo[name] = number(value.split()[0], int) if value.split() else None
    elif key == "LOAD":
      f = rest.split()
      if len(f) >= 4:
        h["load"] = tuple(number(x) for x in f[:3])
        running, _, threads = f[3].partition("/")
        h["running"], h["threads"] = number(running, int), number(threads, int)
    elif key == "MACLOAD":
      f = rest.strip("{} ").split()
      if len(f) >= 3:
        h["load"] = tuple(number(x) for x in f[:3])
    elif key == "UPTIME":
      h["uptime"] = number(rest)
    elif key == "BOOT":
      boot = number(rest, int)
    elif key == "NOW":
      now = number(rest, int)
    elif key in ("STAT1", "STAT2"):
      stat[key] = [number(x, int) or 0 for x in rest.split()[1:]]
    elif key == "PSI":
      kind, _, values = rest.partition(" ")
      m = re.match(r"some avg10=([\d.]+)", values)
      if m:
        h["psi"][kind] = float(m.group(1))
    elif key == "CG":
      name, _, value = rest.partition(" ")
      if name == "memory.max" and value.isdigit():
        h["limits"]["memory"] = int(value) // 1024
      elif name == "memory.current" and value.isdigit():
        h["limits"]["memory_used"] = int(value) // 1024
      elif name == "cpu.max":
        quota, _, period = value.partition(" ")
        if quota.isdigit() and period.isdigit() and int(period):
          h["limits"]["cpus"] = int(quota) / int(period)
    elif key == "VM":
      m = re.match(r"Mach Virtual Memory Statistics: \(page size of (\d+) bytes\)", rest)
      if m:
        page = int(m.group(1))
      name, _, value = rest.partition(":")
      if value.strip().rstrip(".").isdigit():
        vm[name.strip()] = int(value.strip().rstrip("."))
    elif key == "MEMBYTES":
      meminfo["MacTotal"] = number(rest, int)
    elif key == "MACSWAP":
      sizes = dict(re.findall(r"(total|used) = ([\d.]+)M", rest))
      if sizes:
        meminfo["MacSwapTotal"], meminfo["MacSwapUsed"] = (int(float(sizes.get(k, 0)) * 1024) for k in ("total", "used"))
    elif key == "MACCPU":
      shares = dict((k, float(v)) for v, k in re.findall(r"([\d.]+)% (user|sys|idle)", rest))
      if shares:
        h["cpu"] = {"user": shares.get("user", 0.0), "system": shares.get("sys", 0.0), "iowait": 0.0, "steal": 0.0}
    elif key in ("USERS", "SESSIONS", "PROCS", "MYPROCS"):
      h[{"USERS": "users", "SESSIONS": "sessions", "PROCS": "procs", "MYPROCS": "my_procs"}[key]] = number(rest, int)
    elif key == "TOP":
      f = rest.split(None, 2)
      if len(f) == 3 and number(f[0]) is not None and f[1].isdigit():
        h["top"].append((float(f[0]), int(f[1]), f[2]))
    elif key == "DF":
      f = rest.split()
      if len(f) >= 6 and all(x.isdigit() for x in f[2:5]):
        size, used, free = int(f[2]), int(f[3]), int(f[4])
        h["disks"].append((f[0], size, used, free, round(100 * used / (used + free)) if used + free else 0))
  if "STAT1" in stat and "STAT2" in stat: # (user nice system idle iowait irq softirq steal …)
    d = [b - a for a, b in zip(stat["STAT1"], stat["STAT2"])][:8] + [0] * 8
    total = sum(d[:8])
    if total > 0:
      h["cpu"] = {"user": 100 * (d[0] + d[1]) / total, "system": 100 * (d[2] + d[5] + d[6]) / total,
                  "iowait": 100 * d[4] / total, "steal": 100 * d[7] / total}
  if h["cpu"] is not None:
    h["cpu"]["busy"] = h["cpu"]["user"] + h["cpu"]["system"]
  if meminfo.get("MemTotal"):
    h["mem"] = {"total": meminfo["MemTotal"], "available": meminfo.get("MemAvailable", meminfo.get("MemFree", 0)),
                "swap_total": meminfo.get("SwapTotal", 0), "swap_used": meminfo.get("SwapTotal", 0) - meminfo.get("SwapFree", 0)}
  elif meminfo.get("MacTotal"):
    free = sum(vm.get(k, 0) for k in ("Pages free", "Pages inactive", "Pages speculative", "Pages purgeable"))
    h["mem"] = {"total": meminfo["MacTotal"] // 1024, "available": free * page // 1024,
                "swap_total": meminfo.get("MacSwapTotal", 0), "swap_used": meminfo.get("MacSwapUsed", 0)}
  if h["uptime"] is None and boot and now:
    h["uptime"] = now - boot
  if not h["os"] and h["load"] is None and h["mem"] is None:
    return None
  return h


# ---- the health of the machine
def measures(h):
  """{measure of THRESHOLDS: its value} of a parse()"""
  out = {}
  mem = h.get("mem")
  if mem and mem["total"]:
    out["mem_available"] = 100 * mem["available"] / mem["total"]
    if mem["swap_total"]:
      out["swap_used"] = 100 * mem["swap_used"] / mem["swap_total"]
  if h.get("load") and h["load"][0] is not None and h.get("cpus"):
    out["load_per_cpu"] = h["load"][0] / h["cpus"]
  cpu = h.get("cpu")
  if cpu:
    out["cpu_busy"], out["iowait"], out["steal"] = cpu["busy"], cpu["iowait"], cpu["steal"]
  for kind in ("memory", "cpu", "io"):
    if kind in h.get("psi", {}):
      out[f"psi_{kind}"] = h["psi"][kind]
  disks = [d for d in h.get("disks", []) if d[0] in DISKS]
  if disks:
    out["disk"] = max(d[4] for d in disks)
  return out

def level_of(measure, value, values=None):
  """"good", "warn" or "bad" of one measure"""
  warn, bad = THRESHOLDS[measure]
  if measure == "swap_used" and (values or {}).get("mem_available", 100) >= THRESHOLDS["mem_available"][0]:
    return "good" # (swap in use while memory is plenty: old pages, nothing to worry about)
  below = measure == "mem_available"
  over = (lambda limit: value < limit) if below else (lambda limit: value > limit if measure != "disk" else value >= limit)
  if bad is not None and over(bad):
    return "bad"
  return "warn" if over(warn) else "good"

def describe(measure, value, h):
  if measure == "mem_available":
    return f"{value:.0f} % memory available"
  if measure == "load_per_cpu":
    return f"load {value:.2f} per CPU"
  if measure == "cpu_busy":
    return f"CPUs {value:.0f} % busy"
  if measure in ("iowait", "steal"):
    return f"{measure} {value:.0f} %"
  if measure.startswith("psi_"):
    return f"{measure[4:]} pressure {value:.0f} %"
  if measure == "disk":
    full = max((d for d in h.get("disks", []) if d[0] in DISKS), key=lambda d: d[4])
    return f"{full[0]} {value:.0f} % full"
  return f"swap {value:.0f} % used"

ORDER = ("good", "warn", "bad")

def host_health(h):
  """("good" | "warn" | "bad", why) of the machine of a parse() (None: it did not answer)"""
  if h is None:
    return "bad", "the machine did not answer"
  values = measures(h)
  levels = {m: level_of(m, v, values) for m, v in values.items()}
  worst = max(levels.values(), key=ORDER.index, default="good")
  if worst != "good":
    tripped = sorted((m for m, lv in levels.items() if lv != "good"), key=lambda m: (-ORDER.index(levels[m]), list(THRESHOLDS).index(m)))
    return worst, ", ".join(describe(m, values[m], h) for m in tripped)
  words = []
  if "load_per_cpu" in values:
    words.append(describe("load_per_cpu", values["load_per_cpu"], h))
  if "mem_available" in values:
    words.append(describe("mem_available", values["mem_available"], h))
  if h.get("users") is not None:
    words.append(f"{h['users']} user{'s' if h['users'] != 1 else ''}")
  return "good", ", ".join(words) or "it answers"


# ---- what Health shows of it
STYLE = {"good": "", "warn": "yellow", "bad": "red"}
HOST_TITLE = "This machine"
LOGIN_TITLE = "This login node"

def size(kb):
  return humanize.naturalsize(kb * 1024, binary=True)

def duration(seconds):
  days, rest = divmod(int(seconds), 86400)
  hours, rest = divmod(rest, 3600)
  return f"{days} d {hours} h" if days else f"{hours} h {rest // 60} min"

def sections(h, title=HOST_TITLE):
  """The section of the machine in clusterinfo.info_sections' form: {"title", "rows"}"""
  from .clusterinfo import HEALTH_STYLES, LEVEL_WORDS
  rows = []
  def row(label, value):
    rows.append(("row", [(label, "")], value if isinstance(value, list) else [(value, "")]))
  level, why = host_health(h)
  row("Health", [(f"● {LEVEL_WORDS[level]}: {why}", HEALTH_STYLES[level])])
  if h is None:
    return [{"title": title, "rows": rows}]
  values = measures(h)
  def styled(measure, text):
    return (text, STYLE[level_of(measure, values[measure], values)] if measure in values else "")
  what = " · ".join(w for w in (h["name"], h["os_name"] or h["os"], h["kernel"] and f"kernel {h['kernel']}",
                                h["uptime"] is not None and f"up {duration(h['uptime'])}") if w)
  if what:
    row("Machine", what)
  if h["cpus"]:
    row("CPUs", f"{h['cpus']}" + (f" × {h['model']}" if h["model"] else ""))
  if h["load"]:
    parts = [(" ".join(f"{x:.2f}" for x in h["load"] if x is not None) + " (1, 5, 15 min)", "")]
    if "load_per_cpu" in values:
      parts += [(" · ", ""), styled("load_per_cpu", f"{values['load_per_cpu']:.2f} per CPU")]
    if h["running"] is not None:
      parts.append((f" · {h['running']} running of {h['threads']}", ""))
    row("Load", parts)
  cpu = h["cpu"]
  if cpu:
    parts = [styled("cpu_busy", f"{cpu['busy']:.0f} % busy"), (f" ({cpu['user']:.0f} user, {cpu['system']:.0f} system)", "")]
    if h["os"] != "Darwin":
      parts += [(", ", ""), styled("iowait", f"iowait {cpu['iowait']:.0f} %"), (", ", ""), styled("steal", f"steal {cpu['steal']:.0f} %")]
    row("CPU use", parts)
  mem = h["mem"]
  if mem:
    parts = [styled("mem_available", f"{values['mem_available']:.0f} % available"), (f": {size(mem['available'])} of {size(mem['total'])}", "")]
    if mem["swap_total"]:
      parts += [(" · ", ""), styled("swap_used", f"swap {size(mem['swap_used'])} of {size(mem['swap_total'])} used")]
    row("Memory", parts)
  if h["psi"]:
    parts = []
    for kind in ("cpu", "memory", "io"):
      if kind in h["psi"]:
        parts += ([(", ", "")] if parts else []) + [styled(f"psi_{kind}", f"{kind} {h['psi'][kind]:.1f} %")]
    row("Pressure", parts + [(" (the share of time something waited, last 10 s)", "dim")])
  limits = h["limits"]
  if limits.get("memory") or limits.get("cpus"):
    words = []
    if limits.get("memory"):
      words.append(f"memory {size(limits['memory'])}" + (f" (using {size(limits['memory_used'])})" if limits.get("memory_used") is not None else ""))
    if limits.get("cpus"):
      words.append(f"{limits['cpus']:g} CPUs")
    row("Your limits", ", ".join(words))
  if h["users"] is not None or h["procs"] is not None:
    words = []
    if h["users"] is not None:
      words.append(f"{h['users']} user{'s' if h['users'] != 1 else ''} logged in" + (f" ({h['sessions']} sessions)" if h["sessions"] else ""))
    if h["procs"] is not None:
      words.append(f"{h['procs']} processes" + (f", {h['my_procs']} yours" if h["my_procs"] is not None else ""))
    row("Users", " · ".join(words))
  disks = [d for d in h["disks"] if d[0] in DISKS]
  if disks:
    parts, seen = [], set()
    for mount, total, used, free, full in disks:
      if (total, used) in seen: # (/tmp on / : once)
        continue
      seen.add((total, used))
      warn, bad = THRESHOLDS["disk"]
      parts += ([(" · ", "")] if parts else []) + [(f"{mount} {full} % full ({size(free)} free)", "red" if full >= bad else "yellow" if full >= warn else "")]
    row("Disks", parts)
  if h["top"]:
    rows.append(("row", [("Busiest", "")], [("processes by CPU % (all users; on Linux: since each started)", "dim")]))
    rows.append(("table", [("CPU %", "right"), ("memory", "right"), ("command", "left")],
                 [[[(f"{cpu:.0f}", "")], [(size(kb), "")], [(cmd, "")]] for cpu, kb, cmd in h["top"]]))
  return [{"title": title, "rows": rows}]
