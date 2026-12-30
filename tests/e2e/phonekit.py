"""What the test of Open on a phone runs (test_web_phones.py): slurp itself, as a user starts it (its session holder, the app
in it, its own settings and state), in a terminal that is read (pyte), a stand-in for the tailscale command (fake_tailscale.py)
and one for what `tailscale serve` does (Serve). No cluster, no lab: phones are let in without one."""
import asyncio
import base64
import fcntl
import getpass
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time

import pyte
from browserkit import TlsEdge

SOURCE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOST = "box.tail1234.ts.net"


class Place:
  """A home of its own for the slurps of one test: their settings, state and sockets, the tailscale they find"""
  def __init__(self):
    self.dir = tempfile.mkdtemp(prefix="slurp-ph-") # (short: the sockets' paths)
    self.tailscale = self.dir + "/ts.json"
    self.env = os.environ | {f"XDG_{k}_HOME": f"{self.dir}/{k.lower()}" for k in ("STATE", "CONFIG", "DATA", "CACHE")} | {
      "XDG_RUNTIME_DIR": self.dir + "/run", "TERM": "xterm-256color", "COLORTERM": "truecolor", "PYTHONPATH": SOURCE + "/src",
      "FAKE_TAILSCALE": self.tailscale, "PATH": f"{self.dir}/bin:" + os.environ["PATH"], "SHELL": "/bin/sh"}
    for name in ("SLURP_INNER", "SLURP_HOLDER", "SLURP_HOLDER_KEY", "PYTEST_CURRENT_TEST"):
      self.env.pop(name, None)
    for folder in ("run", "bin", "config/slurp"):
      os.makedirs(f"{self.dir}/{folder}", mode=0o700)
    command = self.dir + "/bin/tailscale"
    with open(command, "w") as f:
      f.write(f'#!/bin/sh\nexec {sys.executable} {SOURCE}/tests/fake_tailscale.py "$@"\n')
    os.chmod(command, 0o755)
    with open(self.tailscale, "w") as f:
      json.dump({"status": {"BackendState": "Running", "Self": {"DNSName": HOST + ".", "TailscaleIPs": ["127.0.0.1"], "Capabilities": []},
                            "CertDomains": [HOST], "CurrentTailnet": {"MagicDNSSuffix": "tail1234.ts.net"}},
                 "prefs": {"OperatorUser": getpass.getuser()}, "serve": {}}, f)
    with open(self.dir + "/config/slurp/config.json", "w") as f:
      json.dump({"tailscale": command, "update_check": False}, f)
    self.terms = []

  def asked(self):
    """What tailscale was asked for: [arguments]"""
    with open(self.tailscale) as f:
      return json.load(f).get("calls", [])

  def behind(self):
    """The port of this machine that the served address passes to now (None: nothing is served)"""
    with open(self.tailscale) as f:
      for entry in json.load(f)["serve"].get("Foreground", {}).values():
        for web in entry["Web"].values():
          return int(web["Handlers"]["/"]["Proxy"].rsplit(":", 1)[1])
    return None

  def processes(self):
    """{pid: its command line} of all that was started here (by its environment, also when its parent is gone)"""
    found, mark = {}, f"FAKE_TAILSCALE={self.tailscale}".encode()
    for pid in filter(str.isdigit, os.listdir("/proc")):
      try:
        if mark in open(f"/proc/{pid}/environ", "rb").read().split(b"\0"):
          found[int(pid)] = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace").strip()
      except OSError: # (gone, or another user's)
        pass
    return found

  def listening(self):
    """The TCP addresses they listen at (as in /proc/net/tcp)"""
    sockets = {}
    for name in ("tcp", "tcp6"):
      with open(f"/proc/net/{name}") as f:
        for line in list(f)[1:]:
          x = line.split()
          if x[3] == "0A":
            sockets[f"socket:[{x[9]}]"] = x[1]
    found = []
    for pid in self.processes():
      try:
        for fd in os.listdir(f"/proc/{pid}/fd"):
          try:
            found.append(sockets.get(os.readlink(f"/proc/{pid}/fd/{fd}")))
          except OSError:
            pass
      except OSError:
        pass
    return sorted({x for x in found if x})

  def log(self):
    """The end of slurp's logs, for a check that failed"""
    text = ""
    for folder, _, names in os.walk(self.dir + "/state"):
      for name in names:
        if name.endswith(".log"):
          text += f"--- {name}\n" + "".join(open(os.path.join(folder, name), errors="replace").readlines()[-25:])
    return text

  def slurp(self, *args):
    self.terms.append(Term(self, *args))
    return self.terms[-1]

  def end(self):
    for t in self.terms:
      t.close()
    for _ in range(40):
      left = self.processes()
      if not left:
        break
      for pid in left:
        try:
          os.kill(pid, signal.SIGKILL if _ > 20 else signal.SIGTERM)
        except OSError:
          pass
      time.sleep(0.1)
    shutil.rmtree(self.dir, ignore_errors=True)


class Term:
  """slurp in a terminal of its own; the loop reads what it draws"""
  COLS, ROWS = 130, 50

  def __init__(self, place, *args):
    self.master, slave = os.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", self.ROWS, self.COLS, 0, 0))
    self.process = subprocess.Popen([sys.executable, "-m", "slurp", *args], stdin=slave, stdout=slave, stderr=slave, env=place.env, cwd=place.dir,
                                    start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
    os.close(slave)
    os.set_blocking(self.master, False)
    self.screen = pyte.Screen(self.COLS, self.ROWS)
    self.stream, self.raw = pyte.ByteStream(self.screen), b""
    asyncio.get_running_loop().add_reader(self.master, self.read)

  def read(self):
    try:
      data = os.read(self.master, 65536)
    except BlockingIOError:
      return
    except OSError: # (it ended)
      data = b""
    if not data:
      asyncio.get_running_loop().remove_reader(self.master)
      return
    self.raw += data
    try:
      self.stream.feed(data)
    except Exception: # (what pyte does not know)
      pass

  def text(self):
    return "\n".join(line.rstrip() for line in self.screen.display if line.strip())

  async def sees(self, pattern, seconds=25):
    """Whether it shows that within the time"""
    end = time.monotonic() + seconds
    while not re.search(pattern, self.text()):
      if time.monotonic() > end:
        return False
      await asyncio.sleep(0.1)
    return True

  async def send(self, text, wait=0.4):
    os.write(self.master, text.encode())
    await asyncio.sleep(wait)

  async def click(self, pattern, wait=0.4):
    """On the first place that matches (its last group, if it has one), once it is drawn"""
    await self.sees(pattern, 5)
    for y, line in enumerate(self.screen.display):
      if m := re.search(pattern, line):
        x = m.start(m.re.groups) + 2
        return await self.send(f"\x1b[<0;{x};{y + 1}M\x1b[<0;{x};{y + 1}m", wait)
    raise AssertionError(f"{pattern!r} is not on the screen:\n{self.text()}")

  async def copied(self, pattern):
    """What a click on that puts on the clipboard (OSC 52)"""
    self.raw = b""
    await self.click(pattern, 1.5)
    found = re.findall(rb"\x1b\]52;[^;]*;([A-Za-z0-9+/=]+)", self.raw)
    return base64.b64decode(found[-1]).decode() if found else ""

  async def open_menu(self, entry):
    await self.send("\x1b[21~") # (F10)
    assert await self.sees(re.escape(entry), 10), self.text()
    await self.click(entry)

  async def quit(self):
    """q, and yes to whatever asks -> whether it ended"""
    await self.send("q")
    for _ in range(60):
      if self.process.poll() is not None:
        return True
      if re.search(r"No +Quit", self.text()):
        await self.click(r"No +(Quit)")
      await asyncio.sleep(0.25)
    return False

  def close(self):
    if self.process.poll() is None:
      self.process.terminate()
      try:
        self.process.wait(10)
      except subprocess.TimeoutExpired:
        self.process.kill()
        self.process.wait(5)
    try:
      os.close(self.master)
    except OSError:
      pass


class Serve(TlsEdge):
  """What `tailscale serve` does: HTTPS at the machine's name, passed to the port that is behind it now (target(); None: it
  does not run), a connection for each request. mode: "on"; "off" (Tailscale is switched off on the phone: a connection fails at once);
  "silent" (so too, but nothing says it: a connection waits, and goes on once the way is there again, as TCP's do); a number:
  that status to everything. own: {path: the script that is answered here} (another version of slurp's service worker)"""
  def __init__(self, target):
    super().__init__(HOST, target)
    self.mode, self.changed, self.writers, self.own, self.way = "on", asyncio.Event(), set(), {}, None

  async def proxy(self):
    """The way here for a browser that cannot take a name with its port for another address (Firefox, WebKit): an HTTP proxy,
    at whose end this answers for the machine's name, at any port of it -> its URL"""
    async def connect(reader, writer):
      try:
        head = await reader.readuntil(b"\r\n\r\n")
        here = head.startswith(f"CONNECT {HOST}:".encode())
        up_reader, up_writer = await asyncio.open_connection("127.0.0.1", self.port if here else 1)
      except (asyncio.IncompleteReadError, OSError): # (another host: a browser's own questions; it gets no answer)
        return writer.close()
      writer.write(b"HTTP/1.1 200 OK\r\n\r\n")
      await self.pipes(reader, writer, up_reader, up_writer)
    self.way = await asyncio.start_server(connect, "127.0.0.1", 0)
    return f"http://127.0.0.1:{self.way.sockets[0].getsockname()[1]}"

  async def stop(self):
    self.set("off") # (none waits any more)
    await super().stop()
    if self.way is not None:
      self.way.close()

  def set(self, mode):
    self.mode = mode
    self.changed.set()
    self.changed = asyncio.Event()
    if mode != "on": # (what was open is gone with the way)
      for w in self.writers:
        w.close()
      self.writers.clear()

  async def relay(self, reader, writer):
    self.writers.add(writer) # (from its start: a browser opens one ahead, which would still be a way in once this is off)
    while self.mode == "silent":
      await self.changed.wait()
    if self.mode == "off":
      self.writers.discard(writer)
      return writer.close()
    up_writer = None
    try:
      head = await reader.readuntil(b"\r\n\r\n")
      if self.mode != "on":
        writer.write(f"HTTP/1.1 {self.mode} No\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
        return writer.close()
      if (target := self.target()) is None: # (it ended with slurp: nothing answers)
        return writer.close()
      if (script := self.own.get(head.split(b" ", 2)[1].decode())) is not None:
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/javascript\r\nConnection: close\r\n"
                     + f"Content-Length: {len(script.encode())}\r\n\r\n{script}".encode())
        await writer.drain()
        return writer.close()
      up_reader, up_writer = await asyncio.open_connection("127.0.0.1", target)
      self.writers.add(up_writer)
      head = re.sub(rb"(?im)^connection: keep-alive\r$", b"Connection: close\r", head)
      up_writer.write(head[:-2] + b"X-Forwarded-Proto: https\r\nX-Forwarded-For: 100.64.0.7\r\n\r\n")
      await self.pipes(reader, writer, up_reader, up_writer)
    except (asyncio.IncompleteReadError, OSError) as e:
      if up_writer is None and isinstance(e, OSError) and not isinstance(e, ConnectionResetError): # (nothing runs behind it: what serve says then)
        writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
      writer.close()
    finally:
      self.writers -= {writer, up_writer}
