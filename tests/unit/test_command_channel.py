"""The command channel of a connection (cluster/remote.py's RemoteSSH) against a local sh in place of ssh: big results are
read in one go, a text of any length is written, whole or not at all"""
import os
import pty
import sys
import threading
import time

import pytest

from slurp.cluster import remote


FAKE_SSH = """import os, queue, subprocess, sys, threading, time
line = {line}
shell = subprocess.Popen(["/bin/sh", "-c", sys.argv[-1]], stdin=subprocess.PIPE if line else None, start_new_session=True)
if line:
  taken, came = queue.Queue(line.get("takes", 2 << 20) // 8192 + 1), 0
  def take():
    while data := os.read(0, 8192):
      taken.put(data)
    taken.put(b"")
  threading.Thread(target=take, daemon=True).start()
  while data := taken.get():
    came += len(data)
    if came > line.get("ends", came):
      break
    while came > line.get("dies", came):
      time.sleep(1)
    time.sleep(len(data) / line.get("rate", 1e12))
    shell.stdin.write(data)
    shell.stdin.flush()
  shell.stdin.close()
sys.exit(shell.wait())
"""


@pytest.fixture
def channel(tmp_path, monkeypatch, request):
  """A connection whose ssh is a script that runs its last argument here (no sshd, no network), without a terminal as on a login
  node. Its parameter is the line to it: after how many bytes that "ends" or "dies" (nothing comes through any more), its "rate" a second,
  how much ssh "takes" in before it has sent it (as the real one: 2 MB)"""
  fake = tmp_path / "bin"
  fake.mkdir()
  (fake / "ssh.py").write_text(FAKE_SSH.format(line=getattr(request, "param", {})))
  (fake / "ssh").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}/ssh.py" "$@"\n')
  (fake / "ssh").chmod(0o755)
  monkeypatch.setenv("PATH", f"{fake}:{os.environ['PATH']}")
  monkeypatch.setattr(remote, "ui_thread_remote_calls", []) # (the commands of the test run on the main thread)
  master, tty = pty.openpty()
  c = remote.RemoteSSH("nowhere.invalid")
  c.spawn(tty)
  end = time.monotonic() + 20
  while not c.ready and time.monotonic() < end:
    time.sleep(0.02)
  assert c.ready, (c.state, c.error) # (else every command would wait minutes for the login)
  yield c
  c.close()
  os.close(master)
  os.close(tty)


def test_a_big_result(check, channel):
  size = 40 << 20
  t = time.process_time()
  res = channel.run(["sh", "-c", f"head -c {size} /dev/zero | tr '\\0' x; echo done >&2; exit 3"], quiet=True)
  spent = time.process_time() - t
  check("40 MB: all of it, its errors and its exit code", len(res.stdout) == size and res.stdout.strip("x") == "" and
        res.stderr == "done\n" and res.returncode == 3, (len(res.stdout), res.stderr, res.returncode))
  check("the result after it is its own", channel.run(["echo", "next"]).stdout == "next\n")
  check("read without copying what came before with every chunk (CPU; it was 4 to 7 s)", spent < 2.5, spent)


def test_many_commands(check, channel, tmp_path):
  """Many commands of one request: only some at a time, each with its own result, in the order asked"""
  running = tmp_path / "running"
  running.mkdir()
  one = f'touch {running}/$1; ls {running} | wc -l; sleep 0.02; rm {running}/$1; echo "n$1"; exit $(($1 % 3))'
  t = time.monotonic()
  res = channel.run_many([(["sh", "-c", one, "sh", str(i)], None, None) for i in range(300)], timeout=60, quiet=True)
  took = time.monotonic() - t
  check("300 commands: each its own answer", [r.stdout.split()[1] for r in res] == [f"n{i}" for i in range(300)]
        and [r.returncode for r in res] == [i % 3 for i in range(300)])
  most = max(int(r.stdout.split()[0]) for r in res)
  check("never more than AT_ONCE at the same time", 1 < most <= remote.AT_ONCE, most)
  check("done soon (all at once they wait for each other: minutes)", took < 30, took)


def test_a_slow_command_does_not_cost_the_others(check, channel):
  """No answer in time: only the commands without one failed, and they are stopped"""
  res = channel.run_many([(["echo", "a"], None, None), (["sleep", "31.4159"], None, None), (["echo", "c"], None, None)], timeout=1.5, quiet=True)
  check("the others keep their results", [(r.returncode, r.stdout) for r in res] == [(0, "a\n"), (255, ""), (0, "c\n")], res)
  check("the slow one: says why", "no answer from nowhere.invalid within 1.5 s" in res[1].stderr, res[1].stderr)
  check("the channel goes on", channel.run(["echo", "next"]).stdout == "next\n")
  end = time.monotonic() + 5
  while (left := os.popen("pgrep -f '^sleep 31.4159'").read()) and time.monotonic() < end:
    time.sleep(0.1)
  check("it was stopped", not left, left)


def test_a_command_in_a_message(check):
  check("short: as it is", remote.brief(["sacct", "-j", "12", "-P"]) == "sacct -j 12")
  check("with thousands of ids: cut (the warning becomes a notification)", len(remote.brief(["sacct", "-j", ",".join(map(str, range(9999)))])) == 201)


def test_a_session_that_ends_while_a_command_runs(check, channel):
  """The shell on the login node removes its folder as it ends. What waits there for a command ends with that command: it tried to
  write the result into that folder, 100 times a second, for good (and held the session's output open: its end was not seen)"""
  runs = os.path.join(channel.socket_dir, "runs")
  threading.Thread(target=lambda: channel.run(["sh", "-c", 'echo $$ > "$0"; sleep 1.5', runs], quiet=True, retry=False), daemon=True).start()
  end = time.monotonic() + 20
  while not (os.path.exists(runs) and open(runs).read().strip()) and time.monotonic() < end:
    time.sleep(0.02)
  channel.proc.stdin.close() # (the connection is gone)
  time.sleep(0.5)
  check("the command goes on", channel.ready)
  end = time.monotonic() + 20
  while channel.ready and time.monotonic() < end:
    time.sleep(0.05)
  check("it is done: nothing is left there", not channel.ready, channel.state)
