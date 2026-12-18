"""About slurp, for both frontends (the TUI's ? slurp, ui/screens/help.py's AboutScreen; the web UI's web/about.py):
what slurp is (ABOUT), and the facts of its version, of the machine it runs on and of this slurp (about_facts: blocking,
git, cloudflared and the session holder are asked: in a worker), as Markdown and as plain text (Copy details). Nothing
in the facts is a secret: versions, paths, the host's name, the user's name, the load."""

ABOUT = """
slurp shows the jobs, files and nodes of Slurm clusters, in a terminal or in a browser. It runs on one machine
(**the machine slurp runs on**, below) and reaches each cluster from there: that machine itself (a local tab) or over SSH (a tab per destination,
one SSH connection each, with its jump hosts and keys from your `~/.ssh/config`).

- **Tabs** at the top are clusters: `+` adds one (blank for the machine slurp runs on, or `user@host` / an alias), `✕` closes one.
  Under them the **subtabs** of the tab: **Jobs**, and every window opened from it (`Ctrl-W` closes the one shown).
- **The job list**: your queued, running and recently ended jobs, with progress, estimates and the findings of the
  checks. A click (or Enter) opens a job: details, steps, logs that follow as they grow, nodes, placement, a shell.
- **Checks** look at job scripts and finished jobs for mistakes (memory, time, paths, MPI, GPUs, …); the rule
  catalogue (`F2`) lists them, the guides (`F1`) explain the background with the numbers of the active cluster.
- **Shells and drives**: a shell on the cluster in slurp (the pane on the right, `Ctrl-]`), or from your own
  terminal; your files as a drive on the machine slurp runs on or on yours. **Links** (an ssh command and a password, through a
  relay) bring shells, drives and this slurp itself (**Web**, `W`) to your own computer; the connection window (click
  the state at the bottom right) lists them.
- **Sessions**: slurp keeps running in the background (like tmux); `slurp` again attaches to it, from another
  terminal or a browser. `q` quits it.
- **Help**: `?` (or the **?** at the right of the title bar) explains the window shown, with its keys; this page
  (**? slurp**) is about slurp in general. **☰ Menu** (`F10`) at the left of the title bar has what slurp does for the tab, and
  **Options** (`F3`), the settings.
"""

def _run(argv, cwd=None):
  import subprocess
  try:
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=10).stdout.strip()
  except (OSError, subprocess.SubprocessError):
    return ""

def about_facts(view="", cluster=None, is_web=False):
  """What the About window shows (blocking: git, cloudflared and the session holder are asked; run it in a worker); view:
  the view it is shown in, in words; cluster: the tab it shows (ClusterState: read only); is_web: slurp runs directly
  in a browser (--serve)"""
  import getpass
  import importlib.metadata
  import os
  import platform
  import socket
  import sys
  import time
  from . import VERSION_TEXT, __version__
  from .links import cloudflare, holder
  from .config import config_path
  import slurp
  pkg = os.path.dirname(os.path.abspath(slurp.__file__))
  f = {"version": VERSION_TEXT, "number": __version__, "package": pkg}
  commit = _run(["git", "log", "-1", "--format=%h %cs"], cwd=pkg)
  if commit:
    changed = _run(["git", "status", "--porcelain", "--", "."], cwd=pkg)
    f["commit"] = commit + (" (with local changes)" if changed else "")
  f["python"] = f"{platform.python_version()} ({sys.executable})"
  libs = []
  for name in ("textual", "rich", "asyncssh", "textual-serve", "nicegui", "aiohttp", "pyte"):
    try:
      libs.append(f"{name} {importlib.metadata.version(name)}")
    except importlib.metadata.PackageNotFoundError:
      libs.append(f"{name} (not installed)")
  f["libraries"] = ", ".join(libs)
  path = cloudflare.binary()
  f["cloudflared"] = f"{cloudflare.version(path) or '?'} ({path})" if path else "not installed (downloaded when a web link through Cloudflare is made)"
  from .links import tailscale
  path = tailscale.binary()
  f["tailscale"] = f"{tailscale.version() or '?'} ({path})" if path else "not installed (links through Tailscale need it: you install it)"
  from .sites import packs_line, pack_text, site_pack
  f["packs"] = packs_line()
  # the machine
  f["host"] = socket.getfqdn()
  f["hostname"] = platform.node()
  osname = ""
  try:
    osname = next((l.split("=", 1)[1].strip().strip('"') for l in open("/etc/os-release") if l.startswith("PRETTY_NAME=")), "")
  except OSError:
    pass
  f["os"] = f"{osname or platform.system()}, kernel {platform.release()}, {platform.machine()}"
  cpus = os.cpu_count() or 0
  try:
    usable = len(os.sched_getaffinity(0))
  except (AttributeError, OSError):
    usable = cpus
  f["cpus"] = f"{cpus}" + (f" ({usable} usable by slurp)" if usable != cpus else "")
  try:
    mem = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo") if l.split(":")[0] in ("MemTotal", "MemAvailable")}
    f["memory"] = f"{mem['MemTotal'] / 2**20:.1f} GiB, {mem.get('MemAvailable', 0) / 2**20:.1f} GiB available"
  except (OSError, KeyError, ValueError, IndexError):
    pass
  try:
    f["load"] = " ".join(f"{x:.2f}" for x in os.getloadavg()) + " (1, 5, 15 min)"
  except OSError:
    pass
  try:
    up = float(open("/proc/uptime").read().split()[0])
    f["uptime"] = f"{int(up // 86400)} d {int(up % 86400 // 3600)} h" if up >= 86400 else f"{int(up // 3600)} h {int(up % 3600 // 60)} min"
  except (OSError, ValueError, IndexError):
    pass
  f["user"] = f"{getpass.getuser()} (uid {os.getuid()})"
  # this slurp
  try:
    started = os.stat(f"/proc/{os.getpid()}").st_mtime
  except OSError:
    started = None
  f["process"] = f"pid {os.getpid()}" + (f", running since {time.strftime('%Y-%m-%d %H:%M', time.localtime(started))}" if started else "")
  if holder.under_holder():
    status = holder.control("status") or {}
    views = status.get("views") or []
    f["session"] = (f"in the background (session holder {os.environ.get('SLURP_HOLDER')}), {len(views)} view"
                    f"{'s' if len(views) != 1 else ''} attached: " + ", ".join(v.get("label", "?") + (" (active)" if v.get("active") else "") for v in views)
                    + (f"; web view on 127.0.0.1:{status['web']}" if status.get("web") else ""))
  else:
    f["session"] = "directly in this " + ("browser (--serve)" if is_web else "terminal (no session holder)")
  if view:
    f["view"] = view
  f["config"] = config_path()
  f["state"] = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "slurp")
  if cluster is not None:
    c = cluster.connection
    f["tab"] = (f"{cluster.name}: " + (f"SSH {cluster.destination}" + (f", login node {c.hostname} as {c.user}" if c is not None and c.hostname else "")
                                        if cluster.destination else "the machine slurp runs on"))
    f["tab_pack"] = pack_text(site_pack(cluster.name, cluster.destination or "")) or "none (only what slurp finds itself)"
  return f

FACTS = [("Version", [("slurp", "version"), ("from", "commit"), ("installed in", "package"), ("Python", "python"),
                      ("libraries", "libraries"), ("cloudflared", "cloudflared"), ("tailscale", "tailscale"),
                      ("site packs", "packs")]),
         ("The machine slurp runs on", [("host", "host"), ("hostname", "hostname"), ("system", "os"), ("CPUs", "cpus"),
                                             ("memory", "memory"), ("load", "load"), ("up for", "uptime"), ("user", "user")]),
         ("This slurp", [("process", "process"), ("runs", "session"), ("view", "view"), ("active tab", "tab"), ("its site pack", "tab_pack"),
                         ("config", "config"), ("logs", "state")])]

def about_text(facts):
  """The facts as plain text (Copy details)"""
  out = []
  for title, rows in FACTS:
    out.append(title)
    out += [f"  {label}: {facts[key]}" for label, key in rows if facts.get(key)]
  return "\n".join(out)

def about_markdown(facts, text=None):
  """The About window's Markdown (text: what slurp is, ABOUT unless given)"""
  def cell(text):
    return str(text).replace("|", "\\|")
  out = [f"# About slurp {facts['version']}", (ABOUT if text is None else text).strip(), ""]
  for title, rows in FACTS:
    out += [f"## {title}", "", "| | |", "|---|---|", *[f"| {label} | {cell(facts[key])} |" for label, key in rows if facts.get(key)], ""]
  out += ["What changed from version to version: [CHANGELOG.md](https://github.com/chaoos/slurp/blob/main/CHANGELOG.md); "
          "the documentation: [chaoos.github.io/slurp](https://chaoos.github.io/slurp/)."]
  return "\n".join(out)

WEB_VIEW = "the web UI, in a browser" # (About's "view" in a page of the web UI)

def web_about():
  """(what slurp is, as a page of the web UI says it, reworded): the web's own (helptexts_web.WEB_ABOUT), else the
  terminal's"""
  from .helptexts_web import WEB_ABOUT
  return (WEB_ABOUT.strip(), True) if WEB_ABOUT.strip() else (ABOUT.strip(), False)
