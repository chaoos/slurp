"""The core dump view as data (slurp/coreview.py, both frontends): what GDB says the core is from, the view's rows,
the GDB command it suggests and the one typed"""
from types import SimpleNamespace

from slurp import coreview

INFO_PROC = """process 4242
cmdline = '/home/me/bin/app --input in.dat'
cwd = '/scratch/me/run1'
exe = '/home/me/bin/app'
"""


def test_inspect(check, monkeypatch, tmp_path):
  core = tmp_path / "core.4242"
  core.write_bytes(b"\x7fELF" + bytes(2044))
  app = tmp_path / "app"
  app.write_text("")
  ran = []
  monkeypatch.setattr(coreview.shutil, "which", lambda name: "/usr/bin/gdb")
  def run_cmd(args, timeout=60, **kw):
    ran.append(args)
    return SimpleNamespace(returncode=0, stdout=INFO_PROC.replace("/home/me/bin/app'", f"{app}'"), stderr="")
  monkeypatch.setattr(coreview, "run_cmd", run_cmd)
  info, error, stat, exe_exists = coreview.inspect(str(core))
  check("gdb --batch info proc on the core: its program, command line, directory", ran == [["/usr/bin/gdb", "--batch", "--nx",
        f"--core={core}", "-ex", "info proc"]] and info == {"cmdline": "/home/me/bin/app --input in.dat",
        "cwd": "/scratch/me/run1", "exe": str(app)} and not error, (ran, info, error))
  check("…its size and time; its program is there", stat == (2048, core.stat().st_mtime) and exe_exists, (stat, exe_exists))
  check("GDB with the program", coreview.gdb_args(str(core), info, exe_exists) == ["gdb", str(app), str(core)])
  check("…without it: the core alone", coreview.gdb_args(str(core), info, False) == ["gdb", f"--core={core}"])
  rows = dict(coreview.info_rows(str(core), stat, info, ""))
  check("the rows: type, file, size, date, what it is from", list(rows)[:4] == ["Type", "File", "Size", "Modified"]
        and rows["Size"] == "2.0 kB" and rows["Executable"] == str(app) and rows["Working directory"] == "/scratch/me/run1"
        and "Process details" not in rows, rows)
  rows = dict(coreview.info_rows(str(core), None, {}, coreview.READING))
  check("…before they are read", rows["Size"] == "…" and rows["Process details"] == "Reading process details with GDB …", rows)
  rows = dict(coreview.info_rows(str(core), "[Errno 13] Permission denied", {}, "gdb was not found on PATH"))
  check("…what failed", rows["Size"] == "unavailable" and rows["Modified"] == "[Errno 13] Permission denied", rows)
  monkeypatch.setattr(coreview.shutil, "which", lambda name: None)
  check("no gdb: said so", coreview.inspect_core_file(str(core)) == ({}, "gdb was not found on PATH"))


def test_the_command(check):
  check("as typed", coreview.gdb_command("gdb -q 'my app' core") == (["gdb", "-q", "my app", "core"], None))
  check("empty", coreview.gdb_command("  ") == (None, ("Enter a command to run", "warning")))
  check("not a command line", coreview.gdb_command("gdb 'x")[1][0].startswith("Invalid command:"))
  check("its shell's title", coreview.gdb_title("/scratch/core.4242") == "GDB · core.4242")
