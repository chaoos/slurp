"""The command channel of a connection (cluster/remote.py's RemoteSSH) against a local sh in place of ssh: big results are
read in one go"""
import os
import pty
import time

import pytest

from slurp.cluster import remote


@pytest.fixture
def channel(tmp_path, monkeypatch):
  """A connection whose ssh is a script that runs its last argument here (no sshd, no network)"""
  fake = tmp_path / "bin"
  fake.mkdir()
  (fake / "ssh").write_text("#!/bin/sh\nfor last; do :; done\neval \"$last\"\n")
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
