"""The runtime diagnostics and the memory of a job as its window shows them, for both frontends (the TUI:
ui/screens/diagnostics.py and ui/screens/job.py; the web UI: web/job_diagnostics.py): what the job does on its nodes
(memory, CPU, GPUs, I/O, local disks, its busiest processes; what looks wrong highlighted), the memory row, the status
line and the plots of the job's memory watch (cluster/details.py: shared, measured by the app). Texts with style names
(Rich's)."""

from datetime import datetime

from .jobview import cpu_memory_text, gpu_memory_text, memory_text

ALL = "" # (the choice of all nodes)


def size(kib):
  return memory_text(kib * 1024)

def node_parts(name, d):
  """What the job does on one node, in sections; what looks wrong highlighted -> [(text, style)]"""
  out = [(name, "bold underline"), ("\n", "")]
  def section(title):
    out.append((f"\n{title}\n", "bold"))
  def line(text, style=""):
    out.append((f"  {text}\n", style))
  # memory
  section("Memory")
  if d["cgroup"]:
    used, _anon, cache = d["cgroup"]
    limit = d.get("limit")
    share = used / limit if limit else None
    text = f"job (its cgroup, as Slurm counts it): {size(used)}"
    text += f" of {size(limit)} limit ({share:.0%})" if limit else " (no limit)"
    text += f" · {size(cache)} of it page cache"
    line(text, "bold yellow" if share and share > 0.9 else "")
  if d["events"]:
    kills, at_max, _high = d["events"]
    if kills:
      line(f"out-of-memory kills in the job: {kills} (processes were killed for lack of memory)", "bold red")
    elif at_max:
      line(f"the job reached its memory limit {at_max} times (the kernel had to reclaim memory)", "yellow")
  procs = [f"{size(v)} {k}" for k, v in (("PSS", d["pss_kib"]), ("RSS", d["cpu_kib"])) if v is not None]
  if procs:
    line("processes: " + ", ".join(procs))
  if d["node"]:
    total, available, _free, cache = d["node"]
    line(f"node (as free): used {size(total - available)} of {size(total)}, available {size(available)}, buff/cache {size(cache)}")
  if d["swap"] and d["swap"][0]:
    swap_total, swap_free = d["swap"]
    used = swap_total - swap_free
    line(f"swap: {size(used)} of {size(swap_total)} used", "yellow" if used > 0.1 * swap_total else "")
  # CPU
  section("CPU")
  if d["job_cpu"]:
    cores, cpus = d["job_cpu"]
    if cpus:
      share = cores / cpus
      line(f"job: {cores:.1f} of its {cpus} CPUs busy ({share:.0%})" + (" · most of its CPUs are idle" if share < 0.5 else ""),
           "yellow" if share < 0.5 else "")
    else:
      line(f"job: {cores:.1f} CPUs busy")
  if d["node_cpu"]:
    busy, ncpu = d["node_cpu"]
    load = d["loadavg"] or []
    line(f"node: {busy}% of {ncpu} CPUs busy" + (f" · load {load[0]} / {load[1]} / {load[2]} (1 / 5 / 15 min), "
                                                  f"{load[3]} running" if len(load) == 4 else ""))
  # GPUs
  if d["gpus"] or d["gpu_load"] or d["gpu_error"]:
    section("GPUs")
    if d["gpu_error"]:
      line(d["gpu_error"], "dim")
    if d["gpus"]:
      used, total = sum(g[2] for g in d["gpus"]), sum(g[3] for g in d["gpus"])
      line(f"all GPUs of the node: {size(used // 1024)} of {size(total // 1024)} used ({used / max(total, 1):.0%})")
    if d["gpu_bytes"]:
      line(f"job's processes: {size(d['gpu_bytes'] // 1024)}" + (" (its GPUs: the driver does not report them per process)"
                                                                  if d.get("gpu_how") == "its GPUs" else ""))
    load = {g["index"]: g for g in d["gpu_load"]}
    for idx, gname, used, total in d["gpus"]:
      g = load.get(idx, {})
      parts = [f"GPU {idx} {gname}: {size(used // 1024)} / {size(total // 1024)}"]
      if g.get("util") is not None:
        parts.append(f"busy {g['util']:.0f}%")
      if g.get("mem_util") is not None:
        parts.append(f"memory bandwidth {g['mem_util']:.0f}%")
      if g.get("temp") is not None:
        parts.append(f"{g['temp']:.0f} °C")
      if g.get("power") is not None:
        parts.append(f"{g['power']:.0f}" + (f" / {g['power_limit']:.0f} W" if g.get("power_limit") else " W"))
      if g.get("clock") is not None:
        parts.append(f"{g['clock']:.0f} MHz")
      idle = g.get("util") is not None and g["util"] < 20
      line(" · ".join(parts) + (" · hardly used" if idle else ""), "yellow" if idle else "")
    for row in d["amd_load"][:8]:
      line(row, "dim")
  # I/O, disks
  if d["job_io"]:
    read, written = d["job_io"]
    section("I/O of the job")
    line(f"read {size(read / 1024)}/s, written {size(written / 1024)}/s")
  if d["disks"]:
    section("Local disks")
    for path, total, used, _avail in d["disks"]:
      note = " (counts as memory)" if path == "/dev/shm" else ""
      line(f"{path}: {size(used)} of {size(total)} used{note}", "yellow" if total and used > 0.9 * total else "")
  # processes
  if d["procs"]:
    section("Busiest processes of the job")
    line(f"{'PID':>8} {'CPU %':>6} {'RSS':>10} {'threads':>7}  state  command", "dim")
    for p in d["procs"]:
      waiting = p["state"] == "D"
      line(f"{p['pid']:>8} {p['cpu']:>6.0f} {size(p['rss_kib']):>10} {p['threads']:>7}  {p['state']:<5}  {p['cmd'] or p['name']}"
           + ("  (waits for I/O)" if waiting else ""), "yellow" if waiting else "")
  return out

def diagnostics_parts(result):
  """The diagnostics of cluster/details.py's runtime_diagnostics: every node (by name), a blank line between them; an
  error: none -> [(text, style)]"""
  if "error" in result:
    return [(f"no diagnostics: {result['error']}", "bold red")]
  out = []
  for name, d in sorted(result["nodes"].items()):
    if out:
      out.append(("\n", ""))
    out += node_parts(name, d)
  return out

def measuring_text(node):
  """The status of diagnostics being measured (node ALL: all nodes of the job)"""
  return f"measuring on {node or 'all nodes of the job'} … (about 2 s)"

def measured_text(jid, node, result, at, again=" · r: again"):
  """The status of diagnostics measured at a time (a datetime); again: how they are measured again (the TUI's key)"""
  where = node or f"all {len(result.get('nodes', {}))} nodes"
  return f"job {jid} on {where} · measured at {at:%H:%M:%S}, over one second{again}"

NOT_MEASURED = "not measured" # (the status of diagnostics that failed, when none came before them: those stay, with theirs)


# ---- the memory row: the job's memory of a query (the diagnostics' of all nodes or of one, the last one kept)
def memory_row(result, prefix=""):
  """The CPU and GPU texts of the memory row for a query of the job's memory (prefix in front of both; an error:
  unavailable)"""
  if "error" in result:
    return f"unavailable ({result['error']})", "unavailable"
  return prefix + cpu_memory_text(result), prefix + gpu_memory_text(result)

def last_measured(last):
  """In front of the texts of the last query kept: when it was made"""
  return f"last measured {datetime.fromtimestamp(last['time']):%Y-%m-%d %H:%M}: "


# ---- the memory watch (repeated queries, kept: cluster/details.py's memory_watch)
PLOTS = [("cpu", "CPU", 1, "cyan"), ("gpu", "GPU", 3, "magenta")] # (its plots: key, label, field of a sample, colour;
# GPU: the used memory of all GPUs of the job's nodes, as nvidia-smi's table, not only its processes' (often not known)

def watch_status(w, now):
  """The status line of a memory watch: its measurements, since when, when the next one is (now: time.monotonic()),
  its file, then its error -> [(text, style)]"""
  samples = w["samples"]
  parts = [f"{len(samples)} measurement{'s' if len(samples) != 1 else ''}"]
  if samples:
    parts.append(f"since {datetime.fromtimestamp(samples[0][0]):%H:%M}")
  if w["busy"]:
    parts.append("measuring …")
  elif w["every"]:
    left = max(0, w["due"] - now)
    parts.append(f"next in {int(left) // 60}:{int(left) % 60:02d}")
  if samples:
    parts.append(f"file {w['file']}")
  return [(" · ".join(parts), "")] + ([(f" · {w['error']}", "yellow")] if w["error"] else [])

def plot_points(samples, index):
  """The points of a plot of the watch's samples (index: the field plotted): [(time, value)], those measured"""
  return [(s[0], s[index]) for s in samples if s[index] is not None]

def plot_text(values, running):
  """Beside a plot: the latest value (now, while the job runs), the smallest and the largest"""
  if not values:
    return "-"
  return (f"{memory_text(values[-1])} {'now' if running else 'last'}\nmin {memory_text(min(values))}"
          f"\nmax {memory_text(max(values))}")

def plot_note(points):
  """What a plot with fewer than two points says instead"""
  return "" if points >= 2 else "needs two measurements for a plot" if points else "no measurements yet"
