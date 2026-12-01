"""A tab's drive on the machine slurp runs on: a directory of the cluster whose name has a comma in it is not a second
option of sshfs (libfuse splits -o at each comma without a backslash before it: "a,ssh_command=/tmp/x" would name a
program that sshfs then runs here; the directory is typed by the user, in a browser too)"""
import asyncio
import os
import shutil
import subprocess
import types

import pytest

from slurp.links import mounts


def options_of(text):
  """The options of one -o as libfuse reads them (fuse_opt.c: a backslash takes the next character as it is)"""
  out, cur, i = [], "", 0
  while i < len(text):
    if text[i] == "\\" and i + 1 < len(text):
      cur, i = cur + text[i + 1], i + 2
    elif text[i] == ",":
      out, cur, i = out + [cur], "", i + 1
    else:
      cur, i = cur + text[i], i + 1
  return out + [cur]


HOSTILE = ("/tmp/a,ssh_command=/tmp/x", "/tmp/a\\,ssh_command=/tmp/x", "/tmp/a\\", "/tmp/a\\\\,allow_other", "/tmp/,,", "/tmp/b c")


def test_a_comma_in_the_directory_is_no_second_option(check):
  for home in HOSTILE:
    argv = mounts.sshfs_argv("daint", home, "/home/me/mnt/daint", "/run/x/control", True, "/usr/lib/ssh/sftp-server")
    check(f"{home!r}: sshfs, in the foreground, two -o, the directory and the mount point as they are",
          argv[:3] == ["sshfs", "-f", "-o"] and argv[4] == "-o" and argv[6:] == [f"daint:{home}", "/home/me/mnt/daint"], argv)
    check(f"{home!r}: the options are the drive's own, the directory within the name of the file system",
          options_of(argv[5]) == ["reconnect", "ServerAliveInterval=15", f"fsname=slurp:daint:{home}", "subtype=slurp", "ro",
                                  "sftp_server=/usr/lib/ssh/sftp-server -R"], options_of(argv[5]))
    check(f"{home!r}: one ssh command", options_of(argv[3]) == ["ssh_command=ssh -S /run/x/control -o ControlMaster=no -o BatchMode=yes"], argv[3])
  argv = mounts.sshfs_argv("da,int", "/h", "/m", "/tmp/a,b/control", False, "/opt/x,y/sftp-server")
  check("a comma in the tab's destination, in the socket's path and in the sftp-server's: neither",
        options_of(argv[3]) == ["ssh_command=ssh -S /tmp/a,b/control -o ControlMaster=no -o BatchMode=yes"]
        and options_of(argv[5]) == ["reconnect", "ServerAliveInterval=15", "fsname=slurp:da,int:/h", "subtype=slurp", "sftp_server=/opt/x,y/sftp-server"], argv)


def cluster_of(destination, home="/users/me"):
  connection = types.SimpleNamespace(ready=True, home=home, control_path="/nowhere/control", ready_at=None)
  return types.SimpleNamespace(name="daint", destination=destination, connection=connection)


def test_what_is_started_has_the_directory_escaped(check, tmp_path, monkeypatch):
  started = []
  async def fake_exec(*argv, **kw):
    started.append(list(argv))
    raise OSError("not in this test")
  monkeypatch.setattr(mounts, "available", lambda: None)
  monkeypatch.setattr(mounts, "mount_table", lambda: {})
  monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
  drive = mounts.LocalDrive(cluster_of("daint"))
  err = asyncio.run(drive.mount(str(tmp_path / "mnt"), False, "", "/tmp/a,ssh_command=/tmp/x"))
  check("sshfs was started (the test's refuses)", err == "cannot run sshfs: not in this test" and len(started) == 1, (err, started))
  argv = started[0] if started else [""] * 8
  check("the directory is in one option, the name of the file system", [o.partition("=")[0] for o in options_of(argv[5])]
        == ["reconnect", "ServerAliveInterval", "fsname", "subtype"] and "fsname=slurp:daint:/tmp/a,ssh_command=/tmp/x" in options_of(argv[5]), argv)
  check("and the directory asked of the cluster is the one typed", argv[6] == "daint:/tmp/a,ssh_command=/tmp/x", argv)
  if drive.link:
    shutil.rmtree(os.path.dirname(drive.link), ignore_errors=True)
  del started[:]
  drive = mounts.LocalDrive(cluster_of("-oProxyCommand=touch /tmp/x"))
  err = asyncio.run(drive.mount(str(tmp_path / "mnt2"), False, ""))
  check("a destination that starts with a dash is refused (sshfs gives it to ssh as it is): nothing is started",
        err == "cannot mount -oProxyCommand=touch /tmp/x: sshfs would take it for an option" and not started, (err, started))


def test_the_installed_sshfs_reads_it_so(check, tmp_path):
  """The real sshfs: the program named behind the comma is not run (the ssh command given is; it fails: nothing is mounted)"""
  if not shutil.which("sshfs"):
    pytest.skip("needs sshfs")
  for name in ("good", "bad"):
    (tmp_path / name).write_text(f"#!/bin/sh\necho ran > {tmp_path}/{name}.ran\nexit 1\n")
    (tmp_path / name).chmod(0o755)
  (tmp_path / "mnt").mkdir()
  for home in (f"/tmp/a,ssh_command={tmp_path}/bad", f"/tmp/a\\,ssh_command={tmp_path}/bad", f"/tmp/a\\\\,ssh_command={tmp_path}/bad"):
    argv = mounts.sshfs_argv("nowhere.invalid", home, str(tmp_path / "mnt"), "/nowhere/control")
    argv[3] = f"ssh_command={tmp_path}/good" # (in place of ssh through the tab's socket)
    r = subprocess.run(argv, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    check(f"{home!r}: the ssh command given ran, the one in the directory's name did not",
          (tmp_path / "good.ran").exists() and not (tmp_path / "bad.ran").exists(), (r.returncode, r.stderr))
    (tmp_path / "good.ran").unlink(missing_ok=True)
    (tmp_path / "bad.ran").unlink(missing_ok=True)
