"""The web UI's server (NiceGUI in the app process, on its thread): it starts inside the Textual app, listens only on a
socket in a private directory, and starts again after a stop."""
import asyncio
import os
import stat
import sys

import pytest

from nicekit import FakeCore, TABS

pytest.importorskip("nicegui")


class TextualStderr:
  """What Textual puts in place of sys.stderr while the app runs: a capture without a file descriptor"""
  def write(self, text):
    return len(text)

  def flush(self):
    pass

  def fileno(self):
    return -1


def test_it_starts_inside_the_app(check, monkeypatch):
  from slurp.web.server import WebServer
  monkeypatch.setattr(sys, "stderr", TextualStderr())
  server = WebServer(FakeCore(TABS))
  try:
    path = server.start()
    mode = os.stat(path).st_mode
    folder = os.stat(os.path.dirname(path)).st_mode
    check("it starts under Textual (whose stderr has no file descriptor)", server.running)
    check("…on a Unix socket of this user, only for this user, in a directory only this user can enter",
          stat.S_ISSOCK(mode) and stat.S_IMODE(mode) == 0o600 and stat.S_IMODE(folder) == 0o700, (oct(mode), oct(folder)))
    server.stop()
    check("it stops: its socket is gone", not server.running and not os.path.exists(path))
    again = server.start()
    async def page():
      reader, writer = await asyncio.open_unix_connection(again)
      writer.write(b"GET / HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
      await writer.drain()
      data = await reader.read()
      writer.close()
      return data
    answer = asyncio.run(page())
    check("it starts again in the same process, and serves its page", server.running and answer.startswith(b"HTTP/1.1 200"), answer[:100])
  finally:
    server.stop()


def test_its_socket_file_removed(check):
  """A cleaner of /tmp (or rm -rf /tmp/slurp-*) removed the socket file: noticed, and a start makes a new one"""
  from slurp.web.server import WebServer
  server = WebServer(FakeCore(TABS))
  try:
    path = server.start()
    check("its socket is the one it bound", server.socket_ok())
    thread = server.thread
    os.unlink(path)
    check("removed: noticed", not server.socket_ok())
    again = server.start()
    check("a start makes a new one (W, or the app each second)", server.running and server.socket_ok() and os.path.exists(again)
          and stat.S_IMODE(os.stat(again).st_mode) == 0o600, again)
    async def page():
      reader, writer = await asyncio.open_unix_connection(again)
      writer.write(b"GET / HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
      await writer.drain()
      data = await reader.read()
      writer.close()
      return data
    answer = asyncio.run(page())
    check("…served by the web UI as it runs (not started again: its pages and their shells stay)", server.thread is thread
          and answer.startswith(b"HTTP/1.1 200"), answer[:100])
  finally:
    server.stop()


def test_no_remote_command_on_its_loop(check):
  """A remote command on NiceGUI's loop would hold every browser: its thread is one the commands' guard knows (as
  Textual's), while it runs"""
  import threading
  from slurp.cluster import remote
  from slurp.web.server import WebServer
  server = WebServer(FakeCore(TABS))
  try:
    server.start()
    async def where():
      return threading.get_ident() in remote.ui_threads
    check("its loop's thread: a UI thread to the guard of remote commands", server.call(where(), 5))
  finally:
    server.stop()
  check("…no longer once it stopped", not remote.ui_threads, remote.ui_threads)
