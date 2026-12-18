"""The core dump view as data, for both frontends (the TUI: ui/screens/core.py; the web UI: web/coreview.py): what an
ELF core dump is from (gdb --batch's info proc: the program, its command line, its directory), its size and date, the
rows the view shows, and the GDB command it suggests (editable, run in a shell). What runs on the cluster runs in a
worker bound to the core's tab (never on a UI's loop)."""

import os
import shlex
import shutil
from datetime import datetime

import humanize

from .cluster.remote import conn, fs_isfile, fs_stat, run_cmd

READING = "Reading process details with GDB …" # (the process details until GDB has read them)
GDB_TITLE = "Open core dump with GDB"
GDB_LABEL = "Command (editable)"
GDB_HELP = "Arguments are parsed as a command line; shell operators and expansion are not evaluated."


def inspect_core_file(path):
  """Read process notes from a core file through GDB without starting an interactive session."""
  gdb = conn().which("gdb") if conn() else shutil.which("gdb")
  if not gdb:
    return {}, "gdb was not found on PATH"
  try:
    args = [gdb, "--batch", "--nx", f"--core={path}", "-ex", "info proc"]
    result = run_cmd(args, timeout=20)
  except OSError as e:
    return {}, f"could not inspect core metadata: {e}"
  output = (result.stdout or "") + "\n" + (result.stderr or "")
  info = {}
  for line in output.splitlines():
    key, sep, value = line.partition("=")
    key = key.strip()
    if sep and key in ("exe", "cwd", "cmdline"):
      value = value.strip()
      try:
        parsed = shlex.split(value)
        value = parsed[0] if len(parsed) == 1 else value
      except ValueError:
        value = value.strip("\"'")
      info[key] = value
  error = ""
  if not info:
    error = (result.stderr or result.stdout or "GDB could not read process details").strip()[:240]
  return info, error

def inspect(path):
  """(in a worker bound to the core's tab) Its size and time (or why not), what it is from -> (info, error, stat:
  (size, mtime) or the error, whether its program is there)"""
  try:
    st = fs_stat(path)
    stat = (st.st_size, st.st_mtime)
  except OSError as e:
    stat = str(e)
  info, error = inspect_core_file(path)
  exe_exists = bool(info.get("exe")) and fs_isfile(info["exe"])
  return info, error, stat, exe_exists

def info_rows(path, stat, info, error):
  """The rows of the view: [(label, value)]; stat None: not read yet"""
  if isinstance(stat, tuple):
    size = humanize.naturalsize(stat[0])
    modified = datetime.fromtimestamp(stat[1]).strftime("%Y-%m-%d %H:%M:%S")
  else:
    size, modified = ("…", "…") if stat is None else ("unavailable", stat)
  rows = [("Type", "ELF core dump"), ("File", path), ("Size", size), ("Modified", modified)]
  for key, label in (("exe", "Executable"), ("cmdline", "Command line"), ("cwd", "Working directory")):
    if info.get(key):
      rows.append((label, info[key]))
  if error:
    rows.append(("Process details", error))
  return rows

def gdb_args(path, info, exe_exists):
  """The GDB command suggested: with the program if it is there, else the core alone"""
  executable = info.get("exe")
  if executable and exe_exists:
    return ["gdb", executable, path]
  return ["gdb", f"--core={path}"]

def gdb_title(path):
  """The title of GDB's shell"""
  return f"GDB · {os.path.basename(path)}"

def gdb_command(command):
  """The command as edited -> (its argv, None), or (None, (why not, its severity))"""
  try:
    args = shlex.split(command)
  except ValueError as e:
    return None, (f"Invalid command: {e}", "error")
  if not args:
    return None, ("Enter a command to run", "warning")
  return args, None
