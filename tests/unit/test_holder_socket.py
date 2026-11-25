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
    """A new slurp connecting at path reaches listener"""
    listener.settimeout(2)
    with socket.socket(socket.AF_UNIX) as c:
      try:
        c.connect(path)
        listener.accept()[0].close()
        return True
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
    check("the holder listens", await until(lambda: hd.alive(path), 5))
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
    check("…once it is gone: this one's again", await until(lambda: hd.alive(path)))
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
