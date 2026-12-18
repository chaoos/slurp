"""The session holder's socket file gone while it runs (systemd removes $XDG_RUNTIME_DIR at the user's last logout, a
cleaner of /tmp): it makes it again, so that a new slurp attaches to it (it started a second one); another holder's at
its path stays. A holder in this process, its app a sleep."""
import asyncio
import os
import shutil
import socket
import stat
import sys
import time

from slurp.links import holder as hd

CHECK = getattr(hd, "SOCKET_CHECK", 2) # (how often the holder looks)


def test_the_holder_makes_its_socket_again(check, tmp_path, monkeypatch):
  monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
  (tmp_path / "run").mkdir(mode=0o700)
  monkeypatch.setattr(hd, "slurp_command", lambda *a: [sys.executable, "-c", "import time; time.sleep(60)"])
  path = hd.socket_path("default")
  left = [] # (another holder's socket, its inode)
  folder = os.path.dirname(path)

  def reaches(listener):
    """A new slurp connecting at path reaches listener (its connection, not one of the holder's probes, alive, waiting
    there before it: the one that sends this test's bytes)"""
    listener.settimeout(2)
    mark = os.urandom(8)
    with socket.socket(socket.AF_UNIX) as c:
      try:
        c.connect(path)
        c.sendall(mark)
        while True:
          conn = listener.accept()[0]
          with conn:
            conn.settimeout(0.5)
            try:
              if conn.recv(len(mark), socket.MSG_WAITALL) == mark:
                return True
            except socket.timeout: # (another's, open: the next)
              pass
      except OSError:
        return False

  async def until(cond, seconds=CHECK + 4):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
      if await asyncio.to_thread(cond):
        return True
      await asyncio.sleep(0.1)
    return False

  async def scenario(h):
    check("the holder listens", await until(lambda: hd.alive(path, clean=False), 5)) # (not removed: bound, maybe not yet listening)
    reader, writer = await asyncio.open_unix_connection(path) # (a connection of before: the app's, as it subscribes)
    writer.write(hd.frame(b"M", {"type": "subscribe"}))
    await hd.read_frame(reader)
    shutil.rmtree(folder) # (as at the last logout: the runtime directory and all in it)
    check("its socket and directory gone: a new slurp finds no holder", not hd.alive(path))
    if not check("…a few seconds later both are there again", await until(lambda: os.path.exists(path)), os.listdir(tmp_path / "run")):
      h.proc.terminate()
      return
    check("…the directory only for this user, the socket too", stat.S_IMODE(os.lstat(folder).st_mode) == 0o700
          and stat.S_IMODE(os.lstat(path).st_mode) == 0o600, (oct(os.lstat(folder).st_mode), oct(os.lstat(path).st_mode)))
    status = await asyncio.to_thread(lambda: hd.control("status", path=hd.socket_path("default")))
    check("…and a new slurp attaches to this one (it finds it at its path, the holder answers)",
          hd.socket_path("default") == path and await asyncio.to_thread(hd.alive, path) and (status or {}).get("version") == hd.__version__, status)
    check("…the connections of before stay", len(h.subscribers) == 1 and not reader.at_eof(), h.subscribers)
    writer.close()
    # another holder took the path before this one noticed: it stays
    os.unlink(path)
    other = socket.socket(socket.AF_UNIX)
    other.bind(path)
    other.listen()
    inode = os.lstat(path).st_ino
    await asyncio.sleep(CHECK + 1.5)
    check("another holder's socket at the path: left as it is", os.lstat(path).st_ino == inode and reaches(other))
    other.close()
    os.unlink(path)
    check("…once it is gone: this one's again", await until(lambda: hd.alive(path, clean=False)))
    last = socket.socket(socket.AF_UNIX) # (and holds the path as this one ends)
    os.unlink(path)
    last.bind(path)
    last.listen()
    left.append((last, os.lstat(path).st_ino))
    h.proc.terminate()

  async def run():
    h = hd.Holder(path, [])
    task = asyncio.create_task(h.run())
    try:
      await scenario(h)
    finally:
      if h.proc is not None and h.proc.poll() is None:
        h.proc.terminate()
      await asyncio.wait_for(task, 10)
  asyncio.run(run())
  check("the holder ended: another holder's socket at its path is not removed", left and os.path.exists(path)
        and os.lstat(path).st_ino == left[0][1] and reaches(left[0][0]))
  for sock, _ in left:
    sock.close()


def test_its_socket_is_the_file_it_bound(check, tmp_path, monkeypatch):
  """Its own socket: the file it bound, not only its inode number (a new tmpfs at the next login numbers again)"""
  path = str(tmp_path / "default.sock")
  h = hd.Holder(path, [])
  sock = socket.socket(socket.AF_UNIX)
  sock.bind(path)
  st = os.lstat(path)
  h.bound = hd.file_id(st)
  check("the file it bound: its own", h.socket_ok())
  real = os.lstat
  def other(**changed): # (another file at path, its inode number the same)
    fake = os.stat_result(tuple(changed.get(k, getattr(st, k)) for k in ("st_mode", "st_ino", "st_dev", "st_nlink",
      "st_uid", "st_gid", "st_size", "st_atime", "st_mtime", "st_ctime")), {"st_ctime_ns": changed.get("st_ctime_ns", st.st_ctime_ns)})
    monkeypatch.setattr(hd.os, "lstat", lambda p: fake if p == path else real(p))
  other(st_dev=st.st_dev + 1)
  check("the same inode number on another file system (a new tmpfs): not its own", not h.socket_ok())
  other(st_ctime_ns=st.st_ctime_ns + 1)
  check("the same inode number made later: not its own", not h.socket_ok())
  monkeypatch.setattr(hd.os, "lstat", real)
  sock.close()
  check("asyncio leaves the socket file to the holder (Python 3.13: close() removed it by its inode number)",
        hd.KEEP_SOCKET_FILE == ({"cleanup_socket": False} if sys.version_info >= (3, 13) else {}))


def test_its_socket_only_in_a_directory_of_its_users_own(check, tmp_path, monkeypatch, caplog):
  """Made again (keep_socket): its directory a symlink, or another user's (/tmp/slurp-<uid>, anyone may make it
  first): no socket there, said once"""
  elsewhere = tmp_path / "elsewhere"
  elsewhere.mkdir(mode=0o700)
  (tmp_path / "run").symlink_to(elsewhere)
  h = hd.Holder(str(tmp_path / "run" / "default.sock"), [])

  async def run():
    with caplog.at_level("WARNING", logger="slurp.holder"):
      await h.keep_socket()
      await h.keep_socket()
    check("its directory a symlink: no socket made", not h.servers and not os.listdir(elsewhere), os.listdir(elsewhere))
    check("…said once", len([r for r in caplog.records if "no new one" in r.message]) == 1, caplog.text)
    os.unlink(tmp_path / "run")
    os.mkdir(tmp_path / "run", 0o700)
    me = os.getuid()
    monkeypatch.setattr(hd.os, "getuid", lambda: me + 1)
    await h.keep_socket()
    check("another user's: none either", not h.servers and not os.path.exists(h.path))
    monkeypatch.setattr(hd.os, "getuid", lambda: me)
    await h.keep_socket()
    check("its own: there", len(h.servers) == 1 and h.socket_ok())
    for server in h.servers:
      server.close()
  asyncio.run(run())


def test_a_socket_it_cannot_keep_is_closed(check, tmp_path, monkeypatch):
  """The socket bound, but not made private (chmod fails): the server closes (it listened on, unknown to the holder)"""
  h = hd.Holder(str(tmp_path / "run" / "default.sock"), [])
  chmod = os.chmod
  def failing(path, mode, **kw):
    if str(path) == h.path:
      raise PermissionError("chmod")
    return chmod(path, mode, **kw)
  monkeypatch.setattr(hd.os, "chmod", failing)

  async def run():
    try:
      await h.listen()
    except PermissionError:
      pass
    check("not taken as its socket", not h.servers and h.bound is None)
    def connects():
      with socket.socket(socket.AF_UNIX) as c:
        try:
          c.connect(h.path)
          return True
        except OSError:
          return False
    check("…and nothing listens there", not await asyncio.to_thread(connects))
  asyncio.run(run())


# a holder process (slurp --holder PATH), its app a sleep
HOLDER = """import sys, time
from slurp.links import holder
holder.slurp_command = lambda *a: [sys.executable, "-c", "import time; time.sleep(60)"]
sys.exit(holder.run_holder(sys.argv[2], []))"""


def test_a_new_slurp_right_after_login_finds_the_holder(check, tmp_path, monkeypatch):
  """Right after the next login (ssh -t host slurp, a login script: before the holder noticed its socket file is gone):
  the new slurp wakes the holder, which makes its socket now, and attaches to it; no second holder (each would take
  the path from the other: the user's session unreachable)"""
  import subprocess
  from slurp import cli
  monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
  (tmp_path / "run").mkdir(mode=0o700)
  path = hd.socket_path("default")
  proc = subprocess.Popen([sys.executable, "-c", HOLDER, "--holder", path], start_new_session=True)
  try:
    end = time.monotonic() + 10
    while not hd.alive(path) and time.monotonic() < end:
      time.sleep(0.05)
    since = (hd.control("status", path=path) or {}).get("since")
    check("the holder listens", since is not None)
    check("…found among this user's processes", hd.holder_pids(path) == [proc.pid], hd.holder_pids(path))
    shutil.rmtree(os.path.dirname(path)) # (the last logout)
    os.mkdir(tmp_path / "run" / "slurp", 0o700) # (as a new slurp's socket_path makes it)
    started, attached = [], []
    with monkeypatch.context() as m: # (a terminal's slurp: its holder's start and attach recorded)
      m.setattr(hd, "start_holder", lambda *a: started.append(a) or True)
      m.setattr(hd, "attach", lambda p: attached.append(p) or 0)
      m.setattr(sys, "argv", ["slurp"])
      m.setattr(sys, "stdin", type("Tty", (), {"isatty": lambda self: True})())
      m.setattr(sys, "stdout", sys.stdin)
      m.delenv("SLURP_INNER", raising=False)
      at = time.monotonic()
      try:
        cli.main()
      except SystemExit:
        pass
      took = time.monotonic() - at
    check("a new slurp at once: no second holder", not started, started)
    check("…it attaches to the one of before", attached == [path] and (hd.control("status", path=path) or {}).get("since") == since,
          (attached, hd.control("status", path=path)))
    check("…without waiting for the holder's own check", took < hd.SOCKET_CHECK, took)
  finally:
    proc.terminate()
    proc.wait(10)


def test_no_holder_to_wake(check, tmp_path, monkeypatch):
  """No holder for the path (or only processes that would end by SIGUSR1): nothing woken, no waiting"""
  import subprocess
  path = str(tmp_path / "default.sock")
  other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "--holder", path])
  try:
    time.sleep(0.2)
    check("a process with the holder's arguments that does not take SIGUSR1: not woken (it would end)",
          hd.holder_pids(path) == [], hd.holder_pids(path))
    at = time.monotonic()
    check("…no holder: no waiting", not hd.wake(path) and time.monotonic() - at < 0.5 and other.poll() is None)
  finally:
    other.terminate()
    other.wait(10)


def test_alive_without_cleaning(check, tmp_path, monkeypatch):
  """A new slurp waiting for a woken holder looks without removing (the holder may have bound its socket and not yet
  listen on it); no file descriptor left: not known, no error (the holder's tick goes on)"""
  import socket as sk
  from slurp.links import holder as hd
  path = str(tmp_path / "s.sock")
  bound = sk.socket(sk.AF_UNIX)
  bound.bind(path) # (bound, not listening: a connect is refused)
  try:
    check("bound, not listening, looked at without cleaning: there, and stays", not hd.alive(path, clean=False) and os.path.exists(path))
    check("…looked at as usual: removed (a dead holder's)", not hd.alive(path) and not os.path.exists(path))
  finally:
    bound.close()
  def no_fd(*a, **kw):
    raise OSError(24, "Too many open files")
  monkeypatch.setattr(hd.socket, "socket", no_fd)
  check("no file descriptor left: not alive, no error", hd.alive(path) is False)
