"""Shells and drives of the cluster for the user's own terminal and file manager ("links").

A link is a one-time ticket: slurp runs a small SSH server (asyncssh) on 127.0.0.1 for it and makes that port
reachable through a relay, which both sides reach from the outside, so it works whatever lies between the user's
machine and the one slurp runs on (hops, NAT). A relay is just an SSH host both ends reach (the client jumps through
it, ssh -J; the session stays encrypted end to end); ssh-j.com is the default (public, no accounts), any OpenSSH
server works as well. The client logs in with a random password (or a public key) and gets
- a shell: the same command as a shell inside slurp, run in a pseudo terminal and passed through byte by byte
  (on the login node over the tab's SSH session, or on a node of a running job), or
- a drive: the SFTP server of the cluster (sftp-server over the tab's SSH session), passed through byte by byte, for
  sshfs, SSHFS-Win, WinSCP, file managers.

Relays (the setting "link_relay"):
- "ssh-j" (ssh-j.com, the default, public; or sshj://host, a relay of the same kind): no account on either end, a
  link is a random name there. slurp runs  ssh <name>@ssh-j.com -N -R slurp:22:127.0.0.1:<port>  and the client
  ssh -J <name>@ssh-j.com <user>@slurp ; <name> is random, links of other names are not reachable
- "openssh" (any OpenSSH server both ends can log in to, e.g. me@relay.example.org): slurp runs  ssh <relay> -N -R 0:127.0.0.1:<port> , the relay picks a free port P
  and the client runs  ssh -J <relay> -p P <user>@localhost
- "serveo" (serveo.net, public, no account): the same as ssh-j, the random name is the alias there: slurp runs
  ssh <name>@serveo.net -N -R <name>:22:127.0.0.1:<port>  (keyboard-interactive without prompts: anonymous) and the
  client  ssh -J <name>@serveo.net <user>@<name>
- "pinggy" (free.pinggy.io, public, no account): a public TCP port: slurp runs
  ssh -p 443 -T -R 0:127.0.0.1:<port> tcp@free.pinggy.io , which prints tcp://<host>:<P> ; the client runs
  ssh -p P <user>@<host>  (no jump; anyone on the internet reaches the port; a free tunnel lasts 60 minutes, then it
  comes back at another address)
- "sshreach" (sshreach.me, an account): sshreach://<client user>@<forwarding server>:<P> from its web interface:
  slurp runs  ssh <client user>@<server> -N -R P:127.0.0.1:<port>  (with the key registered there) and the client
  ssh -p P <user>@<server>
- "direct" (no relay: "direct", or direct://host[:port]): slurp's server listens on every interface of this machine
  (at that port, or a free one) and the client runs  ssh -p <port> <user>@<host> ; for a machine the client reaches
  itself (the same network, a VPN), without a third party; host is this machine's name unless given
The session stays SSH encrypted from the client to slurp; the relay only passes bytes along.
- "cloudflare" (web links only, no SSH at all): a Cloudflare quick tunnel (cloudflared, see cloudflare.py) gives the
  web view a random public HTTPS address; the browser opens it with the web view's token, nothing on the user's side.
  Cloudflare ends the HTTPS there: it sees what passes, unlike the SSH relays.
- "tailscale" (or tailscale://service/<name>, tailscale://name, tailscale://address: one way of a web link; see
  tailscale.py): the user's tailnet, to their own devices only, no third party. A web link: the browser opens an
  address in the tailnet (a Tailscale Service, the machine's name or its tailnet address) with the web view's token;
  a shell or a drive: slurp's SSH server listens on the machine's tailnet address, the client connects to its name.
- "local" (web links only, the same machine): the browser runs on the machine slurp runs on: it opens the web view at
  http://localhost:<its port> with the link's token itself, no SSH, no tunnel, nothing else listens.

Everything here runs on the event loop of the app; the app gets events (logins, failures, ...) by a callback."""

import asyncio
import hashlib
import os
import re
import secrets
import shlex
import signal
import struct
import subprocess
import sys
import time
import fcntl
import termios
from dataclasses import dataclass, field
from datetime import datetime

from ..state import log
from ..private import make_state_dir, private_log, state_dir # noqa: F401 (state_dir: share.state_dir(), as before)
from ..cluster.ctty import CTTY, openpty
from .phones import phone_id

try:
  import asyncssh
except ImportError: # the feature is then unavailable, slurp works without it
  asyncssh = None

PUBLIC_RELAY = "ssh-j.com"
SERVEO = "serveo.net"
PINGGY = "free.pinggy.io"
RELAY_LIMITS = {"pinggy": 60 * 60} # seconds a relay keeps a tunnel (pinggy's free one: an hour, then a new address)
DIRECT = "direct" # (a "relay" setting: no relay, the client connects to this machine itself)
CLOUDFLARE = "cloudflare" # (web links only: a Cloudflare quick tunnel to the web view, an HTTPS address; see cloudflare.py)
LOCAL = "local" # (web links only: a browser on this very machine opens the web view at http://localhost:<its port>)
TAILSCALE = "tailscale" # (the user's tailnet: a web link's address in it, or a shell's and a drive's; see tailscale.py)
STRAIGHT = ("direct", "pinggy", "sshreach", "cloudflare", "tailscale", "local") # (relay types the client connects to without a jump: a host and a port)
DEFAULT_RELAY = PUBLIC_RELAY
MAX_FAILURES = 5          # wrong passwords (or keys) until a link is locked
FAREWELL = 3              # seconds a finished link's tunnel waits for its clients to go (an ended session's exit
                          # status and close are still on their way to the client through it)
LINK_USER = "slurp"       # the user name in the commands (any name is accepted)
SFTP_SERVERS = ("/usr/lib/ssh/sftp-server", "/usr/libexec/openssh/sftp-server", "/usr/lib/openssh/sftp-server",
                "/usr/lib64/ssh/sftp-server", "/usr/libexec/sftp-server")
EXPIRY_CHOICES = [("15 minutes", 900), ("1 hour", 3600), ("8 hours", 8 * 3600), ("until slurp quits", None)]
DEFAULT_EXPIRY = 3600

def available():
  """None if links can be made here, else why not"""
  return None if asyncssh is not None else "needs the Python package asyncssh (pip install asyncssh)"

def config_dir():
  return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "slurp")

def audit(message):
  """A line in the log of links and sessions (never a password; only for the user)"""
  try:
    path = os.path.join(make_state_dir(), "links.log")
    private_log(path)
    with open(path, "a") as f:
      f.write(f"{datetime.now().isoformat(timespec='seconds')} {message}\n")
  except OSError as e:
    log.warning(f"cannot write the log of links: {e}")

_host_key = None
def host_key():
  """The host key of slurp's SSH server, kept in the config directory (so clients that accepted it once are not
  asked again)"""
  global _host_key
  if _host_key is None:
    path = os.path.join(config_dir(), "link_host_key")
    try:
      _host_key = asyncssh.read_private_key(path)
    except (OSError, ValueError, asyncssh.KeyImportError):
      _host_key = asyncssh.generate_private_key("ssh-ed25519", comment="slurp links")
      os.makedirs(os.path.dirname(path), exist_ok=True)
      fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
      with os.fdopen(fd, "wb") as f:
        f.write(_host_key.export_private_key())
  return _host_key

def host_fingerprint():
  return host_key().get_fingerprint("sha256")

def host_alias():
  """The name under which clients remember slurp's host key (the same for every link)"""
  return "slurp-" + hashlib.sha256(host_fingerprint().encode()).hexdigest()[:8]

def parse_relay(relay):
  """("ssh-j", host), ("serveo", host), ("pinggy", host), ("sshreach", "user@server:port"), ("openssh", destination)
  or ("direct", "host[:port]" or "") for a relay setting ("ssh-j.com", "sshj://host", "serveo.net", "pinggy",
  "sshreach://user@server:port", "user@host", "direct", "direct://host:port" ...); ("local", "localhost") for
  "local" (a web link on this very machine)"""
  relay = (relay or DEFAULT_RELAY).strip()
  if relay == DIRECT or relay.startswith(DIRECT + "://"):
    return DIRECT, relay.removeprefix(DIRECT).removeprefix("://").strip("/")
  if relay in (CLOUDFLARE, "trycloudflare.com"):
    return CLOUDFLARE, "trycloudflare.com"
  if relay in (LOCAL, "localhost"):
    return LOCAL, "localhost"
  if relay == TAILSCALE or relay.startswith(TAILSCALE + "://"):
    return TAILSCALE, relay.removeprefix(TAILSCALE).removeprefix("://").strip("/")
  if relay in ("serveo", SERVEO):
    return "serveo", SERVEO
  if relay in ("pinggy", "pinggy.io", PINGGY):
    return "pinggy", PINGGY
  if relay.startswith("sshreach://"):
    return "sshreach", relay.removeprefix("sshreach://").strip("/")
  if relay.startswith("sshj://"):
    return "ssh-j", relay.removeprefix("sshj://")
  if relay == PUBLIC_RELAY or relay.endswith("@" + PUBLIC_RELAY):
    return "ssh-j", PUBLIC_RELAY
  return "openssh", relay

def direct_address(relay):
  """(host, port) of a direct link: the host the client connects to (this machine's name unless the setting has one)
  and the port to listen on (0: a free one)"""
  rest = parse_relay(relay)[1]
  m = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9.-]*)(?::(\d{1,5}))?", rest)
  if rest and not m:
    raise ValueError(f"direct://{rest}: give a host name or address, and a port if you like (direct://host:port)")
  host, port = (m[1], int(m[2] or 0)) if m else ("", 0)
  if not 0 <= port <= 65535:
    raise ValueError(f"direct://{rest}: the port is not valid")
  if not host:
    import socket
    host = socket.getfqdn()
  return host, port

def sshreach_address(relay):
  """(user, server, port) of an sshreach.me relay (what its web interface shows for the client); ValueError if not
  valid"""
  rest = parse_relay(relay)[1]
  m = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._-]{0,63})@([A-Za-z0-9][A-Za-z0-9.-]{0,252}):(\d{1,5})", rest)
  if not m or not 1 <= int(m[3]) <= 65535:
    raise ValueError("sshreach.me: give the client's user, its forwarding server and port, as user@fw1.sshreach.me:10248")
  return m[1], m[2], int(m[3])

def check_relay(relay):
  """ValueError if a relay setting cannot work (direct, sshreach and own relays: their form)"""
  kind, rest = parse_relay(relay)
  if kind == DIRECT:
    direct_address(relay)
  elif kind == TAILSCALE:
    way, _, service = rest.partition("/")
    if way and (way not in ("service", "name", "address") or "/" in rest and (way != "service" or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", service))):
      raise ValueError(f"tailscale://{rest}: give a way: tailscale://service/<name>, tailscale://name or tailscale://address")
  elif kind == "sshreach":
    sshreach_address(relay)
  elif kind == "openssh" and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*(@[A-Za-z0-9][A-Za-z0-9.-]*)?", rest):
    raise ValueError(f"{rest}: give the relay as host or user@host (an SSH server you log in to with a key)")
  elif kind == "ssh-j" and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", rest):
    raise ValueError(f"sshj://{rest}: not a host name")

def tailscale_relay(way=""):
  """The relay setting of a link through Tailscale ("": the way that works; "service/<name>", "name", "address")"""
  relay = f"{TAILSCALE}://{way}" if way else TAILSCALE
  check_relay(relay)
  return relay

def direct_relay(host, port=0):
  """The relay setting of a direct link to host (the name the client knows this machine by) and port (0: a free one);
  ValueError if they are not valid"""
  host, port = (host or "").strip(), str(port or "").strip()
  if port and not port.isdigit():
    raise ValueError(f"the port {port} is not a number")
  relay = f"{DIRECT}://{host}" + (f":{int(port)}" if port and int(port) else "") if host else DIRECT
  if not host and port and int(port):
    raise ValueError("give the host too (the name by which your machine reaches the machine slurp runs on)")
  direct_address(relay)
  return relay

def is_public(relay):
  """Run by a third party (a public relay, or a service with an account)"""
  kind, host = parse_relay(relay)
  return (kind, host) in (("ssh-j", PUBLIC_RELAY), ("serveo", SERVEO), ("pinggy", PINGGY)) or kind in ("sshreach", CLOUDFLARE)

def die_with_parent():
  """In the child, before exec: the kernel ends it when slurp ends, even when slurp crashes or is killed (Linux;
  elsewhere nothing). A relay tunnel must never outlive slurp."""
  try:
    import ctypes
    ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGTERM) # PR_SET_PDEATHSIG
  except Exception:
    pass

async def ended(procs, timeout=5):
  """Wait until the asyncio processes are gone (killed after timeout): a process still running when its event loop
  closes is cleaned up later without the loop ("Event loop is closed" when it is garbage collected)"""
  for proc in procs:
    if not isinstance(proc, asyncio.subprocess.Process) or proc.returncode is not None:
      continue
    try:
      await asyncio.wait_for(proc.wait(), timeout)
    except asyncio.TimeoutError:
      try:
        proc.kill()
      except ProcessLookupError:
        pass
      await proc.wait()

def make_password():
  """20 characters without ones that are easy to confuse"""
  alphabet = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
  return "".join(secrets.choice(alphabet) for _ in range(20))

@dataclass(eq=False)
class Session:
  link: "Link"
  id: str
  kind: str = ""                 # "shell" or "drive"
  started: float = field(default_factory=time.time)
  client: str = ""               # the client's SSH version
  username: str = ""
  key: str = ""                  # fingerprint of the key it logged in with
  term: str = ""
  size: tuple = (0, 0)
  bytes_in: int = 0
  bytes_out: int = 0
  ended: float | None = None
  conn: object = None
  gone: bool = False             # its SSH connection is over (nothing of it is still on its way through the tunnel)
  proc: object = None            # subprocess.Popen (shell) or asyncio process (drive)
  web_ports: set = field(default_factory=set) # a web session: the local ports of its forwarded connections to the
                                              # web view (the holder knows the port of each browser: which one it is)
  path: str = ""                 # a drive: the folder the client mounted (its first SFTP request names it)
  latency: float | None = None   # the round trip of the last heartbeat, seconds
  ping_sent: float | None = None # (monotonic) a heartbeat waits for its answer since then
  last_heard: float = float("-inf") # (monotonic) the client was last heard from: data or a heartbeat answer

  def farewell_over(self):
    """An ended session's client has nothing more on its way to it: its connection is over, or FAREWELL passed"""
    return self.gone or self.conn is None or (self.ended is not None and time.time() - self.ended > FAREWELL)

  def responding(self):
    """Seconds the heartbeat waits for its answer (None: it is not waiting)"""
    return None if self.ping_sent is None else time.monotonic() - self.ping_sent

  def close(self):
    """Disconnect: end what it runs and the SSH connection"""
    proc = self.proc
    if proc is not None and getattr(proc, "returncode", None) is None:
      try:
        os.killpg(proc.pid, signal.SIGHUP) if isinstance(proc, subprocess.Popen) else proc.terminate()
      except (OSError, ProcessLookupError):
        pass
    if self.conn is not None:
      self.conn.close()

@dataclass(eq=False)
class Link:
  kind: str                      # "shell", "drive" or "web" (the slurp running here, in a browser)
  title: str                     # what it opens ("shell on daint", "drive: daint /users/x")
  tab: str                       # the tab it belongs to
  argv: object                   # () -> argv of the command a session runs (a shell: in a pty; a drive: sftp)
  relay: str = DEFAULT_RELAY
  uses: int | None = 1           # logins allowed (None: any number until it expires)
  expiry: int | None = DEFAULT_EXPIRY # seconds until it takes no new logins (None: until slurp quits)
  auth: str = "password"         # or "key"
  public_key: str = ""           # the authorized key (auth "key")
  path: str = ""                 # a drive: its directory (the login directory)
  dirs: list = field(default_factory=list) # a drive: [(name, path)] of $HOME, $SCRATCH, ...: the helper offers them
  origin: str = ""               # a drive: whose files where, user@cluster (the drive's name on Windows: user@cluster:/path)
  read_only: bool = False
  web_port: int = 0              # a web link: the port of the web view on 127.0.0.1 (the only place it forwards to)
  web_token: str = ""            # a web link: the token of the web view's URL
  id: str = field(default_factory=lambda: secrets.token_hex(4))
  name: str = field(default_factory=lambda: secrets.token_hex(12)) # the random name at an ssh-j relay
  password: str = field(default_factory=make_password)
  created: float = field(default_factory=time.time)
  logins: int = 0
  failures: int = 0
  revoked: bool = False
  locked: bool = False
  port: int = 0                  # of slurp's server for it, on 127.0.0.1
  relay_port: int = 0            # openssh relay: the port at the relay; pinggy: the public port
  public_host: str = ""          # pinggy, cloudflare: the public host it gave; tailscale: the name (or address) in the tailnet
  way: str = ""                  # tailscale, a web link: the way it took (service, name, address; tailscale.py)
  service: str = ""              # tailscale, the way "service": the service slurp configured for it
  https: bool = False            # tailscale, a web link: its address is https://
  relay_until: float = 0.0       # (epoch) the relay ends its tunnel then (pinggy's free hour; 0: no end), a new address after
  relay_note: str = ""           # what happens while it starts (cloudflare: downloading cloudflared)
  pipes: set = field(default_factory=set) # tailscale, the way "address": the connections passed to the web view (their writers)
  relay_state: str = "starting"  # starting, (cloudflare: downloading, installing,) connecting, ready, broken, closed
  relay_losses: list = field(default_factory=list) # (monotonic) when the relay tunnel was lost (then it reconnects)
  relay_error: str = ""
  sessions: list = field(default_factory=list)
  server: object = None
  tunnel: object = None          # asyncio process of the relay tunnel
  task: object = None
  phones: bool = False           # the way in of the phones signed in (links/phones.py): no link of anyone's, without a token, at an address that stays
  keep_port: int = 0             # ... its port at the machine's name, kept (0: none yet)
  port_taken: int = 0            # ... so often in a row that port was another's
  came: list = field(default_factory=list) # how who made it came in, for a page of the web UI (ShareManager.came)
  again: bool = False            # ... to be tried again now, not after the pause
  web_ended: bool = False        # a web link that ended: what came through it was told and its token is gone (end_web)
  web_ending: object = None      # (the task telling it)

  @property
  def expires(self):
    return None if self.expiry is None else self.created + self.expiry

  def expired(self, now=None):
    return self.expires is not None and (now or time.time()) >= self.expires

  def open(self, now=None):
    """Takes new logins"""
    return not (self.revoked or self.locked or self.expired(now)) and (self.uses is None or self.logins < self.uses)

  def why_closed(self):
    return ("revoked" if self.revoked else "locked after wrong passwords" if self.locked else "expired" if self.expired()
            else "used" if self.uses is not None and self.logins >= self.uses else "")

  @property
  def live_sessions(self):
    return [s for s in self.sessions if s.ended is None]

  @property
  def finished(self):
    """Nothing left: no new logins and no session"""
    return not self.open() and not self.live_sessions

  @property
  def relay_type(self):
    return parse_relay(self.relay)[0]

  @property
  def relay_host(self):
    """The relay (its host), or for a direct link the host the client connects to"""
    kind = self.relay_type
    if kind == DIRECT:
      return direct_address(self.relay)[0]
    if kind == TAILSCALE:
      return self.public_host
    if kind == "sshreach":
      return sshreach_address(self.relay)[1]
    return parse_relay(self.relay)[1]

  @property
  def direct(self):
    """No relay: slurp's server listens on this machine's interfaces"""
    return self.relay_type == DIRECT

  @property
  def tailscale(self):
    """Through the user's tailnet (a web link: an address in it; a shell, a drive: the machine's tailnet address)"""
    return self.relay_type == TAILSCALE

  @property
  def listens(self):
    """slurp's SSH server is what the client connects to, on this machine (direct; Tailscale: its tailnet address)"""
    return self.direct or self.tailscale and self.kind != "web"

  @property
  def straight(self):
    """The client connects to a host and port without a jump (direct, or a public TCP port of pinggy, sshreach)"""
    return self.relay_type in STRAIGHT

  @property
  def client_kind(self):
    """What the client does, for the Windows helper and the drive window: "ssh-j", "serveo", "openssh" (a jump to
    the target), "direct" (to slurp's machine), "tcp" (to a public TCP port of a relay)"""
    return {"pinggy": "tcp", "sshreach": "tcp", TAILSCALE: DIRECT}.get(self.relay_type, self.relay_type)

  def jump(self):
    """The -J argument of the client ("" without a jump)"""
    if self.straight:
      return ""
    return f"{self.name}@{self.relay_host}" if self.relay_type in ("ssh-j", "serveo") else self.relay_host

  def target(self):
    """(host, port) the client connects to (behind the relay)"""
    kind = self.relay_type
    if kind == DIRECT or kind == TAILSCALE and self.kind != "web":
      return self.relay_host, self.port
    if kind == LOCAL:
      return "localhost", self.web_port
    if kind in ("pinggy", CLOUDFLARE, TAILSCALE):
      return self.public_host, self.relay_port
    if kind == "sshreach":
      return self.relay_host, sshreach_address(self.relay)[2]
    return ("slurp", 22) if kind == "ssh-j" else (self.name, 22) if kind == "serveo" else ("localhost", self.relay_port)

  def ready(self):
    return self.relay_state == "ready" and bool(self.target()[1]) and bool(self.target()[0])

  @property
  def cloudflare(self):
    """A web link through a Cloudflare quick tunnel: no SSH at all, the browser opens url()"""
    return self.relay_type == CLOUDFLARE

  @property
  def local(self):
    """A web link on this very machine: the browser opens the web view at localhost itself (url()), nothing between"""
    return self.relay_type == LOCAL

  @property
  def by_address(self):
    """A web link that the browser opens at an address of its own (url()), no SSH: Cloudflare's, Tailscale's, the web
    view's own on localhost (local); its token is the key"""
    return self.relay_type in (CLOUDFLARE, LOCAL) or self.relay_type == TAILSCALE and self.kind == "web"

  def address(self):
    """A web link's own address (by_address): scheme, host and port"""
    if self.local:
      return f"http://localhost:{self.web_port}"
    if self.cloudflare:
      return f"https://{self.public_host}"
    port = self.relay_port
    scheme = "https" if self.https else "http"
    return f"{scheme}://{self.public_host}" + ("" if port == (443 if self.https else 80) else f":{port}")

  def url(self, path="/"):
    """The address to open in the browser (a web link); path /terminal: the terminal page"""
    if self.by_address:
      return f"{self.address()}{path}?token={self.web_token}"
    return f"http://localhost:8000{path}?token={self.web_token}"

UNSTABLE = 600 # seconds: reconnects within this long make a link (or a drive) unstable

def session_health(session):
  """("good" | "warn" | "bad", in words) of a session: its heartbeat, as for the SSH login of a tab (None: ended)"""
  from ..cluster.remote import PING_SLOW, SLOW_ROUND_TRIP
  if session.ended is not None:
    return None, "ended"
  waiting, latency = session.responding(), session.latency
  ms = f" {latency * 1000:.0f} ms" if latency is not None else ""
  if waiting is not None and waiting > PING_SLOW:
    return "bad", f"no answer for {waiting:.0f} s"
  if waiting is not None and waiting > SLOW_ROUND_TRIP or latency is not None and latency > SLOW_ROUND_TRIP:
    return "warn", "slow" + ms
  return "good", "healthy" + ms

def link_health(link):
  """("good" | "warn" | "bad", in words) of a link: its relay tunnel, and how often it was lost lately (None: closed)"""
  state = link.relay_state
  recent = [t for t in link.relay_losses if time.monotonic() - t < UNSTABLE]
  if state == "closed":
    return None, "closed"
  if state == "broken":
    return "bad", "relay lost"
  if state in ("downloading", "installing"):
    return "warn", f"{state} cloudflared"
  if state in ("starting", "connecting"):
    return ("bad", "relay lost, reconnecting") if recent else ("warn", "connecting")
  if recent:
    return "warn", f"unstable: relay reconnected {len(recent)}× in {UNSTABLE // 60} min"
  return "good", "listening" if link.listens or link.tailscale and link.way == "address" else "healthy"

def drive_path(data, home):
  """The folder an SFTP client works in, from the start of what it sends (None: not named yet): the path of its first
  request that has one (sshfs: LSTAT of the folder it mounts; others: REALPATH of "."), relative to home"""
  pos = 0
  while len(data) - pos >= 5:
    size = struct.unpack(">I", data[pos:pos + 4])[0]
    if len(data) - pos < 4 + size:
      return None
    kind = data[pos + 4]
    if kind in (3, 7, 9, 11, 13, 14, 15, 16, 17, 19) and size >= 9: # (OPEN, LSTAT, SETSTAT, OPENDIR, ..., STAT, READLINK)
      length = struct.unpack(">I", data[pos + 9:pos + 13])[0]
      path = data[pos + 13:pos + 13 + length].decode(errors="replace")
      if not path.startswith("/"):
        path = os.path.normpath(os.path.join(home or "~", path))
      return path
    pos += 4 + size
  return None

TERMINAL_PAGE = ("Or the terminal page: this very screen in the browser",
                 "one view is active at a time: as long as this one is, the browser shows a lock screen with Take over; "
                 "a click on it (and Yes) makes the browser the active view")

def client_commands(link, web_ui=True):
  """What the user runs on their own machine: [(title, text, note)]. The commands are complete only when the relay
  is ready (an own relay picks its port then). web_ui: the web view's / is the web UI (else the terminal page)."""
  host, port = link.target()
  user = LINK_USER
  alias = host_alias()
  p = [] if port == 22 else ["-p", str(port)]
  ssh_opts = [*([] if link.straight else ["-J", link.jump()]), *p, "-o", f"HostKeyAlias={alias}"]
  out = []
  beside = "; it opens slurp's web UI, beside this terminal (both work at the same time)" if web_ui else ""
  if link.cloudflare:
    return [("Open in your browser (anywhere: nothing to install, no password)", link.url(),
             "the address is the key: whoever has it gets this slurp, until you revoke the link or it expires (a phone let in "
             "through it stays signed in). Each new tunnel (also after a lost one) has a new address: copy it again then" + beside),
            *([(TERMINAL_PAGE[0], link.url("/terminal"), TERMINAL_PAGE[1])] if web_ui else [])]
  if link.local:
    return [("Open in your browser (on the machine slurp runs on: no password)", link.url(),
             "the address with its token is the key: whoever on this machine has it gets this slurp, until you revoke "
             "the link or it expires (a phone let in through it stays signed in)" + beside),
            *([(TERMINAL_PAGE[0], link.url("/terminal"), TERMINAL_PAGE[1])] if web_ui else [])]
  if link.by_address: # (Tailscale)
    return [("Open in your browser (on a device in your tailnet: no password)", link.url(),
             "the address with its token is the key: whoever in your tailnet has it gets this slurp, until you revoke "
             "the link or it expires (a phone let in through it stays signed in)" + beside),
            *([(TERMINAL_PAGE[0], link.url("/terminal"), TERMINAL_PAGE[1])] if web_ui else [])]
  if link.kind == "web":
    local = 8000
    url = f"http://localhost:{local}/?token={link.web_token}"
    out.append(("1. The tunnel: Linux, macOS, Windows (OpenSSH)",
                shlex.join(["ssh", "-L", f"{local}:127.0.0.1:{link.web_port}", *ssh_opts, f"{user}@{host}"]),
                f"paste it into a terminal, cmd or PowerShell on your machine. It asks for the password (above), then "
                f"says that the tunnel is open and shows the URL: keep that window open while you use the web view "
                f"(Ctrl-C there closes it). If port {local} is taken on your machine, use another one, here and in the URL"))
    if web_ui:
      out.append(("2. Then open in your browser", url,
                  "slurp's web UI: this slurp as a web page (its tabs, job lists, jobs and shells), beside this terminal (both work at the same time)"))
      out.append((TERMINAL_PAGE[0], f"http://localhost:{local}/terminal?token={link.web_token}", TERMINAL_PAGE[1]))
    else:
      out.append(("2. Then open in your browser", url,
                  "the same slurp as here. One view is active at a time: as long as this one is, the browser shows a lock "
                  "screen with Take over; a click on it (and Yes) makes the browser the active view"))
    out.append(("PuTTY", f"{'host ' + host + ', port ' + str(port) if link.straight else 'the proxy settings as for a shell link'}, and Connection > SSH > Tunnels: source port {local}, "
                f"destination 127.0.0.1:{link.web_port}, Local, Add; Connection > SSH: Don't start a shell", "then the URL"))
    return out
  if link.kind == "shell":
    out.append(("Linux, macOS, Windows (OpenSSH)", shlex.join(["ssh", *ssh_opts, f"{user}@{host}"]),
                "works in a terminal, cmd or PowerShell; asks for the password"))
  else:
    mount = "~/" + re.sub(r"[^\w.-]", "_", link.tab or "cluster")
    jump = ",".join([*([] if link.straight else [f"ProxyJump={link.jump()}"]), f"HostKeyAlias={alias}", "reconnect", "ServerAliveInterval=15",
                     *([f"port={port}"] if port != 22 else [])])
    out.append(("Linux, macOS (sshfs): one command", f"mkdir -p {mount} && sshfs -o {jump} {user}@{host}:{shlex.quote(link.path)} {mount}",
                f"asks for the password, then the drive is {mount}; unmount: fusermount -u {mount} (Linux), umount {mount} (macOS)"))
    if link.auth == "password":
      from .windows import windrive # (here: windrive builds on this module, its helper carries the link's user and host key)
      helper = windrive.command(link)
      where = "PowerShell or cmd" if len(helper) <= windrive.CMD_LIMIT else "PowerShell (too long for cmd)"
      out.append((f"Windows: map the drive with a small window (paste into {where})", helper,
                  "opens a window: pick the drive letter, paste the password, Map drive; it shows each step (relay, "
                  "host key check, login, mapped), reconnects, and unmaps when closed. Needs SSHFS-Win and WinFsp (it "
                  "offers to install them). Too long for the Run dialog (Win+R): paste it into a terminal window"))
    local = 2222
    if link.straight: # (no tunnel: SSHFS-Win connects to that host and port itself)
      out.append(("Windows by hand (SSHFS-Win): map the drive", f"net use X: \\\\sshfs\\{user}@{host}!{port}",
                  "or in Explorer: Map network drive, folder \\\\sshfs\\" + f"{user}@{host}!{port}; "
                  f"Windows asks for the user ({user}) and the password of this link; the drive is your login directory"))
    else:
      forward = ["-L", f"{local}:{host}:{port}", link.jump()]
      out.append(("Windows by hand (SSHFS-Win), step 1: the tunnel, in a terminal (it asks nothing and stays open)",
                  shlex.join(["ssh", "-N", *forward]),
                  f"it connects to the relay and then only waits, carrying port {local} of your computer to slurp: no "
                  "password here, no output; leave it open while the drive is used, close it (Ctrl-C) after unmapping"))
      out.append(("Windows by hand (SSHFS-Win), step 2: map the drive, while step 1 runs",
                  f"net use X: \\\\sshfs\\{user}@localhost!{local}",
                  "or in Explorer: Map network drive, folder \\\\sshfs\\" + f"{user}@localhost!{local}; "
                  f"Windows asks for the user ({user}) and the password of this link; the drive is your login directory"))
  if link.straight:
    putty = f"Session: host {host}, port {port}; Connection > Data: auto-login user {user}"
  elif link.relay_type in ("ssh-j", "serveo"):
    putty = (f"Session: host {host}, port {port}; Connection > Proxy: type SSH, proxy host {link.relay_host}, port 22, "
             f"user {link.name}; Connection > Data: auto-login user {user}")
  else:
    putty = (f"Session: host localhost, port {port}; Connection > Proxy: type SSH, proxy host and user of "
             f"{link.relay_host}; Connection > Data: auto-login user {user}")
  out.append(("PuTTY / WinSCP (jump host settings)" if link.kind == "drive" else "PuTTY", putty,
              "WinSCP: the same as Advanced > Connection > Tunnel" if link.kind == "drive" else "PuTTY 0.77 or newer"))
  lines = [f"Host {alias}-{link.id}", f"  HostName {host}", f"  User {user}",
           *([] if link.straight else [f"  ProxyJump {link.jump()}"]), f"  HostKeyAlias {alias}"] + ([f"  Port {port}"] if port != 22 else [])
  out.append(("~/.ssh/config entry", "\n".join(lines),
              f"then: ssh {alias}-{link.id}" + (f", sshfs {alias}-{link.id}:{link.path} <dir>, sftp://{alias}-{link.id}/ in a file manager"
                                                 if link.kind == "drive" else "")))
  return out

phone_names = {} # a phone signed in, as the web link that it is (phone-3) -> its name, for the log (ui/webcore_phones.py)

def by_whom(by):
  """Who made, extended or revoked a link, or gave it a new password, for the log: by None: the user at slurp's
  terminal; else a page of the web UI, by the id of the web link its browser came through ("": not known)"""
  if phone_id(by) is not None:
    return f" (from a phone: {phone_names.get(by, by)})"
  return "" if by is None else f" (from the web UI, a browser that came through web link {by})" if by else " (from the web UI)"

def which_phone(by):
  """Behind "from a phone" in the log: its name (for anyone else: nothing)"""
  return f" ({phone_names.get(by, by)})" if phone_id(by) is not None else ""

async def aside(fn, *args):
  """fn(*args) in a thread that slurp's end does not wait for (it does for those of asyncio.to_thread: a tailscale that
  hangs would hold Quit for its 20 s)"""
  import threading
  loop = asyncio.get_running_loop()
  future = loop.create_future()
  def done(result, error):
    if not future.done():
      future.set_exception(error) if error is not None else future.set_result(result)
  def run():
    result = error = None
    try:
      result = fn(*args)
    except Exception as e:
      error = e
    try:
      loop.call_soon_threadsafe(done, result, error)
    except RuntimeError: # (the loop is closed)
      pass
  threading.Thread(target=run, name="tailscale", daemon=True).start()
  return await future

class ShareManager:
  """The links of the app and their sessions. events(kind, link, session, message) is called on the event loop for
  "login", "failure", "locked", "ended", "relay", "closed", and for what someone did to a link: "created", "extended",
  "password" (a new one), "revoked" (message: by, who did it: see by_whom). end_web(link) (a coroutine, the app's): a web link ended
  (revoked, expired, or nothing left of it); it runs before the link's sessions and tunnel are ended, so that the pages
  of the web UI that came through it can say so first, and the holder forgets its token."""

  def __init__(self, events=lambda *a: None, end_web=None):
    self.links = []
    self.phones = None # the phones' way in (Link.phones), while there is one: not one of the links
    self.events = events
    self.end_web = end_web
    from . import tailscale
    if tailscale.records(): # (Tailscale Services a slurp that is gone configured: cleared, in the background)
      import threading
      threading.Thread(target=tailscale.clear_stale, name="tailscale services", daemon=True).start()

  # ---- links
  def changed(self, kind, link, by):
    """Tell that someone made, extended or revoked a link, or gave it a new password. What the listener raises is
    logged, not raised: the link is made (or revoked) by then, and whoever asked is told so"""
    try:
      self.events(kind, link, None, by)
    except Exception: # (the app's listener: notices, the web UI's pages)
      log.exception(f"link {link.id}: telling that it was {kind} failed")

  def came(self, by):
    """How who does something came in (by: the web link of the page, phone-3: a phone; None: slurp's terminal): that link,
    the one that it was made on, …: what else may have to go with a link or a phone (phoneview.py)"""
    link = next((l for l in self.links if l.id == by), None) if by else None
    return [by, *(link.came if link is not None else [])] if by else []

  def create(self, link, by=None):
    """Start a link: its server and its relay tunnel (in the background)"""
    link.came = self.came(by)
    if link.cloudflare and link.kind != "web":
      raise ValueError("Cloudflare carries the web view only (shells and drives need an SSH relay)")
    if link.local and link.kind != "web":
      raise ValueError("the same machine is a way of a web link only (shells and drives need ssh: direct or a relay)")
    if link.by_address:
      link.uses, link.auth = None, "token" # (no logins to count: the address with its token opens it)
    elif asyncssh is None:
      raise RuntimeError(available())
    else:
      host_key() # (created now, not in a login)
    self.links.append(link)
    audit(f"link {link.id} created: {link.kind} '{link.title}' (tab {link.tab}), relay {link.relay}, "
          f"{'once' if link.uses == 1 else f'{link.uses} logins' if link.uses else 'any number of logins'}, "
          f"expires {'never' if link.expiry is None else datetime.fromtimestamp(link.expires).isoformat(timespec='seconds')}, "
          f"{link.auth} login" + (", read only" if link.read_only else "") + by_whom(by))
    link.task = asyncio.ensure_future(self._run(link))
    self.changed("created", link, by)
    return link

  # ---- the phones' way in (docs/remote/phone.md): a web link at the machine's name, always at the same port (the icon and
  # the bookmark on the phone have its address), kept up until stop_phones. ui/webcore_phones.py says when
  def start_phones(self, link):
    link.auth, self.phones = "token", link
    audit(f"the phones' way in starts: link {link.id}")
    link.task = asyncio.ensure_future(self._run(link))

  async def stop_phones(self, at_once=False):
    """Its pages hear it first (end_web), then its address goes. at_once: the web view behind it is gone already: its
    address first. In no case it stays longer: a phone sends its key there, and anyone on this machine can take the port
    once the web view left it"""
    link = self.phones
    if link is None:
      return
    link.revoked = True
    if at_once:
      await self.cut_phones()
    if self.end_web is not None:
      try:
        await asyncio.wait_for(self.end_web(link), 30)
      except Exception as e:
        log.warning(f"ending the phones' way in: {e!r}")
    await self.cut_phones()
    self.phones = None
    audit(f"the phones' way in stopped: link {link.id}")

  async def cut_phones(self):
    """Its tailscale serve ends now, and does not start again"""
    link = self.phones
    if link is None:
      return
    link.revoked = link.web_ended = True
    proc = link.tunnel
    if proc is not None and proc.returncode is None:
      try:
        proc.terminate()
      except ProcessLookupError:
        pass
      await ended([proc])

  async def _phones(self, link):
    """Tailscale may start after slurp, be switched off for a while, get another name: asked again until the way in ends"""
    delay = self.PHONES_AGAIN
    while not self.web_done(link):
      started = time.monotonic()
      try:
        await self._tailscale_web(link)
      except Exception as e: # (else it ended for good here, and nothing said so)
        log.exception("the phones' way in")
        self.relay_broken(link, str(e) or repr(e))
      if time.monotonic() - started > 60:
        delay = self.PHONES_AGAIN
      await self.pause(link, delay)
      delay = min(delay * 2, 60)
    link.relay_state = "closed"

  async def pause(self, link, seconds):
    """Until the next try: over at once when the link ended, or someone looks (link.again)"""
    until = time.monotonic() + seconds
    while time.monotonic() < until and not self.web_done(link) and not link.again:
      await asyncio.sleep(0.2)
    link.again = False

  def ways_in(self):
    return self.links + ([self.phones] if self.phones is not None else [])

  async def _run(self, link):
    if link.phones:
      await self._phones(link)
      return
    if link.cloudflare:
      await self._cloudflare(link)
      return
    if link.local:
      await self._local_web(link)
      return
    if link.by_address:
      await self._tailscale_web(link)
      return
    try:
      where, port = ("127.0.0.1", 0)
      if link.tailscale: # (the machine's tailnet address only; the client connects to its name)
        from . import tailscale
        try:
          found = await asyncio.to_thread(tailscale.state)
        except tailscale.Unavailable as e:
          link.relay_state, link.relay_error = "broken", str(e)
          self.events("relay", link, None, link.relay_error)
          return
        where, link.public_host = found["ip"], tailscale.host_of(found)
      elif link.direct: # (every interface; only that one if the setting names an address: direct://192.168.1.5)
        import ipaddress
        host, port = direct_address(link.relay)
        try:
          where = str(ipaddress.ip_address(host))
        except ValueError:
          where = ""
      link.server = await asyncssh.create_server(
        lambda: _Server(self, link), where, port, server_host_keys=[host_key()],
        encoding=None, agent_forwarding=False, x11_forwarding=False, allow_scp=False, login_timeout=60,
        server_version="slurp")
      link.port = link.server.sockets[0].getsockname()[1]
    except Exception as e:
      link.relay_state, link.relay_error = "broken", f"cannot start the server: {e}"
      log.exception("starting the server of a link failed")
      self.events("relay", link, None, link.relay_error)
      return
    if link.listens:
      await self._direct(link)
    else:
      await self._tunnel(link)

  async def _direct(self, link):
    """A direct link: ready as soon as its server listens; no tunnel to keep up"""
    link.relay_state, link.relay_error = "ready", ""
    audit(f"link {link.id}: listening directly, for {link.relay_host} port {link.port}")
    self.events("relay", link, None, "")
    while not link.finished:
      await asyncio.sleep(1)
    link.relay_state = "closed"
    self.events("relay", link, None, "")

  async def _tunnel(self, link):
    """Keep the tunnel to the relay up while the link takes logins or has sessions (it carries them)"""
    delay = 2
    while not link.finished:
      link.relay_state = "connecting"
      self.events("relay", link, None, "")
      kind = link.relay_type
      known = ["-o", f"UserKnownHostsFile={os.path.join(config_dir(), 'relay_known_hosts')}", "-o", "StrictHostKeyChecking=accept-new"]
      anonymous = ["-o", "PubkeyAuthentication=no", "-o", "PasswordAuthentication=no"] # (no keys of the user to a public relay)
      session, batch, extra = ["-N"], "yes", []
      if kind == "ssh-j":
        forward, dest, extra = f"slurp:22:127.0.0.1:{link.port}", f"{link.name}@{link.relay_host}", known
      elif kind == "serveo": # (anonymous: keyboard-interactive with no prompts; BatchMode would refuse it)
        forward, dest, batch = f"{link.name}:22:127.0.0.1:{link.port}", f"{link.name}@{link.relay_host}", "no"
        extra = [*known, *anonymous, "-o", "PreferredAuthentications=keyboard-interactive"]
      elif kind == "pinggy": # (it prints the public address in the session: no -N, its input kept open)
        forward, dest, session = f"0:127.0.0.1:{link.port}", f"tcp@{link.relay_host}", []
        extra = [*known, *anonymous, "-p", "443"]
      elif kind == "sshreach":
        user, server, rport = sshreach_address(link.relay)
        forward, dest, extra = f"{rport}:127.0.0.1:{link.port}", f"{user}@{server}", known
      else:
        forward, dest = f"0:127.0.0.1:{link.port}", link.relay_host
      argv = ["ssh", "-v", *session, "-T", "-R", forward, "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=15",
              "-o", "ServerAliveCountMax=3", "-o", f"BatchMode={batch}", "-o", "ControlPath=none", "-o", "ControlMaster=no",
              *extra, dest]
      log.debug(f"relay tunnel of link {link.id}: {shlex.join(argv)}")
      started = time.monotonic()
      try:
        proc = link.tunnel = await asyncio.create_subprocess_exec(*argv, stdin=subprocess.PIPE if kind == "pinggy" else subprocess.DEVNULL,
                                                                  stdout=subprocess.PIPE if kind == "pinggy" else subprocess.DEVNULL,
                                                                  stderr=subprocess.PIPE, start_new_session=True,
                                                                  preexec_fn=die_with_parent if sys.platform.startswith("linux") else None)
      except OSError as e:
        link.relay_state, link.relay_error = "broken", f"cannot run ssh: {e}"
        self.events("relay", link, None, link.relay_error)
        return
      last = []
      def became_ready():
        nonlocal delay
        link.relay_state, link.relay_error, delay = "ready", "", 2
        link.relay_until = time.time() + RELAY_LIMITS[kind] if kind in RELAY_LIMITS else 0.0
        audit(f"link {link.id}: relay ready ({link.relay}" + (f", {link.public_host} port {link.relay_port})" if kind == "pinggy" else ")"))
        self.events("relay", link, None, "")
      async def public_address(): # (pinggy: tcp://host:port on its output)
        while True:
          line = await proc.stdout.readline()
          if not line:
            return
          m = re.search(r"tcp://([A-Za-z0-9][A-Za-z0-9.-]*):(\d{1,5})\b", line.decode(errors="replace"))
          if m and link.relay_state != "ready":
            link.public_host, link.relay_port = m[1], int(m[2])
            became_ready()
      reader = asyncio.ensure_future(public_address()) if kind == "pinggy" else None
      if kind == "pinggy":
        link.public_host, link.relay_port = "", 0
      while True:
        line = await proc.stderr.readline()
        if not line:
          break
        text = line.decode(errors="replace").strip()
        m = re.search(r"Allocated port (\d+) for remote forward", text) if kind == "openssh" else None
        if m:
          link.relay_port = int(m.group(1))
        if ("remote forward success" in text or m) and kind != "pinggy":
          if kind != "openssh" or link.relay_port:
            became_ready()
        if not text.startswith("debug"):
          last = (last + [text])[-3:]
      await proc.wait()
      if reader is not None:
        reader.cancel()
      link.tunnel = None
      if link.finished:
        break
      link.relay_state, link.relay_until = "broken", 0.0
      if not (kind == "pinggy" and time.monotonic() - started > 55 * 60): # (pinggy: a new address every hour)
        link.relay_losses = [t for t in link.relay_losses if time.monotonic() - t < UNSTABLE] + [time.monotonic()]
      link.relay_error = " | ".join(last) or f"ssh ended with {proc.returncode}"
      log.warning(f"relay tunnel of link {link.id} ended: {link.relay_error}")
      self.events("relay", link, None, link.relay_error)
      if time.monotonic() - started > 60:
        delay = 2
      await asyncio.sleep(delay)
      delay = min(delay * 2, 60)
    link.relay_state = "closed"
    self.events("relay", link, None, "")

  async def _cloudflare(self, link):
    """A Cloudflare quick tunnel to the web view, kept up while the link lasts (a new one, at a new address, when
    it is lost)"""
    from . import cloudflare
    delay = 2
    while not link.finished:
      link.relay_state, link.public_host, link.relay_port = "connecting", "", 0
      self.events("relay", link, None, "")
      path = cloudflare.binary()
      if path is None: # (the setup panel asked first: Download)
        def progress(done, total): # (in the download's thread: plain values, shown by the link's window)
          link.relay_note = f"{done >> 20} of {total >> 20 or '?'} MB"
        def installing():
          link.relay_state, link.relay_note = "installing", ""
        link.relay_state, link.relay_note = "downloading", ""
        self.events("relay", link, None, "")
        try:
          path = await asyncio.to_thread(cloudflare.download, progress, installing)
        except Exception as e:
          link.relay_state, link.relay_error, link.relay_note = "broken", f"cannot get cloudflared: {e}", ""
          self.events("relay", link, None, link.relay_error)
          return
        audit(f"link {link.id}: downloaded cloudflared {cloudflare.version(path)} to {path}")
        link.relay_state, link.relay_note = "connecting", ""
        self.events("relay", link, None, "")
      argv = cloudflare.argv(path, link.web_port)
      log.debug(f"cloudflare tunnel of link {link.id}: {shlex.join(argv)}")
      started = time.monotonic()
      try:
        proc = link.tunnel = await asyncio.create_subprocess_exec(*argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                                  stderr=subprocess.PIPE, start_new_session=True,
                                                                  preexec_fn=die_with_parent if sys.platform.startswith("linux") else None)
      except OSError as e:
        link.relay_state, link.relay_error = "broken", f"cannot run cloudflared: {e}"
        self.events("relay", link, None, link.relay_error)
        return
      host, last, waiting = "", [], None
      async def in_dns(host):
        """Ready once the address is in public DNS: a browser that asks too early gets "no such name" and its
        resolver keeps that for minutes"""
        nonlocal delay
        link.relay_note = "waiting for the address to be in DNS"
        self.events("relay", link, None, "")
        for _ in range(60):
          found = await asyncio.to_thread(cloudflare.resolves, host)
          if found is None: # (that resolver cannot be asked from here: a few seconds are usually enough)
            await asyncio.sleep(8)
            break
          if found:
            await asyncio.sleep(1)
            break
          await asyncio.sleep(1)
        if proc.returncode is None and not link.finished:
          link.public_host, link.relay_port, link.relay_note = host, 443, ""
          link.relay_state, link.relay_error, delay = "ready", "", 2
          audit(f"link {link.id}: Cloudflare tunnel ready at https://{host}")
          self.events("relay", link, None, "")
      while True:
        line = await proc.stderr.readline()
        if not line:
          break
        text = line.decode(errors="replace").strip()
        m = cloudflare.ADDRESS.search(text)
        if m and not host:
          host = m[1]
        if host and cloudflare.CONNECTED in text and waiting is None and link.relay_state != "ready":
          waiting = asyncio.ensure_future(in_dns(host))
        if " ERR " in f" {text} ":
          last = (last + [re.sub(r"^\S+ (ERR|WRN|INF) ", "", text)])[-2:]
      await proc.wait()
      if waiting is not None:
        waiting.cancel()
      link.tunnel, link.relay_note = None, ""
      if link.finished:
        break
      link.relay_state = "broken"
      link.relay_losses = [t for t in link.relay_losses if time.monotonic() - t < UNSTABLE] + [time.monotonic()]
      link.relay_error = " | ".join(last) or f"cloudflared ended with {proc.returncode}"
      log.warning(f"cloudflare tunnel of link {link.id} ended: {link.relay_error}")
      self.events("relay", link, None, link.relay_error)
      if time.monotonic() - started > 60:
        delay = 2
      await asyncio.sleep(delay)
      delay = min(delay * 2, 60)
    link.relay_state = "closed"
    self.events("relay", link, None, "")

  # ---- Tailscale's web links (tailscale.py: the three ways)
  def web_done(self, link):
    """A web link's way in may go: nothing is left of it, and its pages were told (they hear it through it)"""
    return link.finished and (link.web_ended or self.end_web is None)

  async def _local_web(self, link):
    """A web link on this very machine: its address is the web view's own on localhost, ready at once; nothing to
    start or keep up (its token, which the holder ends with it, is the key)"""
    link.relay_state, link.relay_error = "ready", ""
    audit(f"link {link.id}: on this machine, at {link.address()}")
    self.events("relay", link, None, "")
    while not self.web_done(link):
      await asyncio.sleep(1)
    link.relay_state = "closed"
    self.events("relay", link, None, "")

  def relay_broken(self, link, error):
    link.relay_state, link.relay_error = "broken", error
    # (a warning comes up in slurp's terminal and its pages. The phones' way in is tried each minute for as long as one is
    # signed in, Tailscale switched off or not, and is in no list: the dialog Open on a phone says why there is none)
    (log.info if link.phones else log.warning)(f"tailscale of link {link.id}: {error}")
    self.events("relay", link, None, error)

  def relay_ready(self, link):
    link.relay_state, link.relay_error, link.relay_note = "ready", "", ""
    if link.phones:
      link.keep_port = link.relay_port
    audit(f"link {link.id}: Tailscale ({link.way}" + (f" {link.service}" if link.service else "") + f") ready at {link.address()}")
    self.events("relay", link, None, "")

  async def _tailscale_web(self, link):
    """A web link through Tailscale: the way of its setting, or the first that works here"""
    from . import tailscale
    link.relay_state = "connecting"
    self.events("relay", link, None, "")
    try:
      found = await aside(tailscale.state)
      try:
        config = await aside(tailscale.serve_config)
      except tailscale.Unavailable:
        config = {}
      link.way, link.service = tailscale.choose(parse_relay(link.relay)[1], found, config)
    except tailscale.Unavailable as e:
      self.relay_broken(link, str(e))
      return
    try:
      if link.way == "address":
        await self._tailscale_address(link, found)
      elif link.way == "name":
        await self._tailscale_name(link, found, config)
      else:
        await self._tailscale_service(link, found)
    finally:
      if link.relay_state != "broken":
        link.relay_state = "closed"
        self.events("relay", link, None, "")

  async def _tailscale_address(self, link, found):
    """The way "address": slurp listens on the machine's tailnet address and passes what comes to the web view"""
    from . import tailscale
    async def passed(reader, writer):
      if not link.open():
        writer.close()
        return
      try:
        up_reader, up_writer = await asyncio.open_connection("127.0.0.1", link.web_port)
      except OSError:
        writer.close()
        return
      link.pipes |= {writer, up_writer}
      async def pipe(source, sink):
        try:
          while data := await source.read(65536):
            sink.write(data)
            await sink.drain()
        except (ConnectionError, OSError):
          pass
        finally:
          sink.close()
      try:
        await asyncio.gather(pipe(reader, up_writer), pipe(up_reader, writer))
      finally:
        link.pipes -= {writer, up_writer}
    try:
      link.server = await asyncio.start_server(passed, found["ip"], 0)
    except OSError as e:
      self.relay_broken(link, f"cannot listen on the tailnet address {found['ip']}: {e}")
      return
    link.public_host, link.relay_port, link.https = tailscale.host_of(found), link.server.sockets[0].getsockname()[1], False
    self.relay_ready(link)
    while not self.web_done(link):
      await asyncio.sleep(1)
    if link.server is not None:
      link.server.close()
      link.server = None
    for writer in list(link.pipes):
      writer.close()

  async def _tailscale_name(self, link, found, config):
    """The way "name": tailscale serve in the foreground (a process of slurp's: Tailscale drops its configuration when
    it ends) at a free HTTPS port of the machine's name; a new one when it ends before the link"""
    from . import tailscale
    taken = tailscale.used_ports(config) | {l.relay_port for l in self.ways_in() if l is not link and l.tailscale and l.way == "name" and not l.finished}
    port = link.keep_port or next((p for p in (tailscale.PHONE_PORTS if link.phones else tailscale.NAME_PORTS) if p not in taken), None)
    link.port_taken = link.port_taken + 1 if link.keep_port and link.keep_port in taken else 0 # (0 is in taken too: a link without an address yet)
    if link.port_taken: # (never another one by itself: the phones know this address)
      self.relay_broken(link, f"port {port} of the machine's name, the phones' address, is taken in Tailscale's serve configuration")
      return
    if port is None:
      self.relay_broken(link, "no free HTTPS port at the machine's name in Tailscale's serve configuration")
      return
    link.relay_port = port # (now, not with its address: another link that starts meanwhile takes the next one)
    delay = 2
    while not self.web_done(link):
      argv = tailscale.name_argv(port, link.web_port)
      watched = not sys.platform.startswith("linux") # (it must not outlive slurp: anyone on this machine can take the port behind it then)
      if watched:
        argv = ["sh", "-c", tailscale.WATCHED, "sh", *argv]
      log.debug(f"tailscale serve of link {link.id}: {shlex.join(argv)}")
      started = time.monotonic()
      try:
        proc = link.tunnel = await asyncio.create_subprocess_exec(*argv, stdin=subprocess.PIPE if watched else subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                                  stderr=subprocess.PIPE, start_new_session=True,
                                                                  preexec_fn=die_with_parent if sys.platform.startswith("linux") else None)
      except OSError as e:
        self.relay_broken(link, f"cannot run tailscale: {e}")
        return
      if self.web_done(link): # (it ended while this started: nobody knew of the process)
        proc.terminate()
      errors = []
      async def said():
        while line := await proc.stderr.readline():
          text = line.decode(errors="replace").strip()
          if text:
            errors[:] = (errors + [text])[-2:]
      reading = asyncio.ensure_future(said())
      while line := await proc.stdout.readline():
        if line.decode(errors="replace").strip().startswith("https://") and link.relay_state != "ready":
          link.public_host, link.relay_port, link.https = found["dns"], port, True
          delay = 2
          self.relay_ready(link)
      await proc.wait()
      await reading
      link.tunnel = None
      if self.web_done(link):
        break
      link.relay_state = "broken"
      link.relay_losses = [t for t in link.relay_losses if time.monotonic() - t < UNSTABLE] + [time.monotonic()]
      self.relay_broken(link, " | ".join(errors) or f"tailscale serve ended with {proc.returncode}")
      if link.phones: # (_phones asks Tailscale anew: it may have another name by then, or be off)
        return
      if time.monotonic() - started > 60:
        delay = 2
      await asyncio.sleep(delay)
      delay = min(delay * 2, 60)
      link.relay_state = "connecting"
      self.events("relay", link, None, "")

  PHONES_AGAIN = 2 # seconds until the phones' way in is tried again, twice as many each time, a minute at most
  WATCH = 30 # seconds between looks at a service slurp configured (cleared by someone: again; changed: left alone)

  async def _tailscale_service(self, link, found):
    """The way "service": slurp configures a Tailscale Service that had none, watches it while the link lasts, and
    clears it at the end; one that someone else changed meanwhile is left alone"""
    from . import tailscale
    service = link.service
    why = await asyncio.to_thread(tailscale.serve_service, service, link.web_port)
    if why:
      self.relay_broken(link, why)
      return
    tailscale.record(service, link.web_port, link.id)
    link.public_host, link.relay_port, link.https = f"{service}.{found['suffix']}", tailscale.SERVICE_PORT, True
    self.relay_ready(link)
    mine, looked = True, time.monotonic()
    while not self.web_done(link):
      await asyncio.sleep(1)
      if time.monotonic() - looked < self.WATCH:
        continue
      looked = time.monotonic()
      try:
        now = tailscale.proxy_of(await asyncio.to_thread(tailscale.serve_config), service)
      except tailscale.Unavailable:
        continue
      if now == "": # (cleared by someone: it is free, slurp's again)
        why = await asyncio.to_thread(tailscale.serve_service, service, link.web_port)
        if why:
          self.relay_broken(link, why)
        elif link.relay_state != "ready":
          self.relay_ready(link)
      elif now != tailscale.target(link.web_port):
        mine = False
        tailscale.forget(service)
        self.relay_broken(link, f"the service {service} was configured anew outside slurp: slurp leaves it alone")
        break
    if mine:
      await asyncio.to_thread(tailscale.clear_service, service, link.web_port)
      tailscale.forget(service)
      audit(f"link {link.id}: Tailscale service {service} cleared")

  def tick(self):
    """Every second or so: close links that expired, were used up or have nothing left; heartbeats"""
    self.heartbeat()
    for link in self.links:
      if link.server is not None and not link.open():
        link.server.close() # no new logins; the sessions of a shell or a drive go on
        link.server = None
        audit(f"link {link.id} takes no more logins: {link.why_closed()}")
        self.events("closed", link, None, link.why_closed())
      if link.kind == "web" and not link.web_ended and (link.revoked or link.expired() or link.finished):
        self.end_web_link(link)
      if link.kind == "web" and link.expired() and link.live_sessions and link.web_ended:
        # (a web link's session is the browser's way into all of slurp: its lifetime ends it, as Revoke does; the
        # tunnel closes with it, and the web view once no web link is left)
        audit(f"link {link.id} expired: its {len(link.live_sessions)} web session(s) ended")
        for s in link.live_sessions:
          s.close()
      if (link.finished and (link.kind != "web" or link.web_ended) and link.tunnel is not None and link.tunnel.returncode is None
          and all(s.farewell_over() for s in link.sessions)):
        # (not at once when the last session ends: its exit status was sent, but the client hears it through the
        # tunnel; ended with it, the client lost its connection instead: ssh's exit code 255, not the shell's)
        try:
          link.tunnel.terminate()
        except ProcessLookupError:
          pass

  def heartbeat(self):
    """A session not heard from for PING_INTERVAL (and a new one at once) gets a heartbeat: a global request its
    client answers (keepalive@openssh.com; a refusal is an answer too), as the tab's SSH login has"""
    from ..cluster.remote import PING_INTERVAL
    now = time.monotonic()
    for session in self.live_sessions():
      if session.conn is not None and session.ping_sent is None and now - session.last_heard >= PING_INTERVAL:
        session.ping_sent = now
        asyncio.ensure_future(self._ping(session))

  async def _ping(self, session):
    try:
      await session.conn._make_global_request(b"keepalive@openssh.com")
    except Exception as e: # (asyncssh's own call: if it is gone, no heartbeat)
      log.debug(f"heartbeat of session {session.id}: {e!r}")
      return
    if session.ping_sent is not None:
      now = time.monotonic()
      session.latency, session.last_heard, session.ping_sent = now - session.ping_sent, now, None

  def revoke(self, link, end_sessions=True, by=None):
    link.revoked = True
    audit(f"link {link.id} revoked" + by_whom(by))
    if end_sessions and (link.kind != "web" or self.end_web is None): # (a web link's: once end_web told its pages)
      for s in link.live_sessions:
        s.close()
    self.changed("revoked", link, by) # (after its sessions are closed: who listens cannot keep them open)
    self.tick()

  def end_web_link(self, link):
    """A web link that ended (revoked, expired, nothing left of it): end_web first, then its sessions and its tunnel
    (tick); at once without end_web"""
    if link.web_ending is not None or link.web_ended:
      return
    if self.end_web is None:
      link.web_ended = True
      return
    async def end():
      try:
        await asyncio.wait_for(self.end_web(link), 30) # (the app's falls back to stopping the web view: it has the time)
      except Exception as e:
        log.warning(f"ending web link {link.id}: {e!r}")
      link.web_ended = True
      if link.revoked or link.expired():
        for s in link.live_sessions:
          s.close()
      if link.finished and link.tunnel is not None and link.tunnel.returncode is None: # (its own: it may be gone
        try:                                                                          # from the list by now)
          link.tunnel.terminate()
        except ProcessLookupError:
          pass
      self.tick()
    link.web_ending = asyncio.ensure_future(end())

  def disconnect(self, session):
    audit(f"session {session.id} of link {session.link.id} disconnected by the user")
    session.close()

  def new_password(self, link, by=None):
    link.password = make_password()
    link.failures = 0
    audit(f"link {link.id}: new password" + by_whom(by))
    self.changed("password", link, by)

  def extend(self, link, seconds, by=None):
    """A longer lifetime: seconds more, from its end (from now, if it has ended). Not for a web link that ended: its
    token is gone (it opens nothing any more) -> False"""
    if link.kind == "web" and (link.web_ended or link.web_ending is not None):
      return False
    if link.expiry is not None:
      link.expiry = int(max(link.expires, time.time()) - link.created) + seconds
      audit(f"link {link.id}: extended to {datetime.fromtimestamp(link.expires).isoformat(timespec='seconds')}" + by_whom(by))
      self.changed("extended", link, by)
    return True

  def active(self):
    """Links still taking logins or with sessions"""
    return [l for l in self.links if not l.finished]

  def live_sessions(self):
    return [s for l in self.links for s in l.live_sessions]

  def shutdown(self):
    for link in self.ways_in():
      if link.service and link.relay_state not in ("closed", "broken"): # (a Tailscale Service slurp configured: cleared
        from . import tailscale                                          # now, its watch does not run any more)
        tailscale.clear_service(link.service, link.web_port)
        tailscale.forget(link.service)
      for writer in list(link.pipes):
        writer.close()
      link.revoked = True
      for s in link.live_sessions:
        s.close()
      if link.server is not None:
        link.server.close()
      if link.tunnel is not None and link.tunnel.returncode is None:
        try:
          link.tunnel.terminate()
        except ProcessLookupError:
          pass

  async def stopped(self, timeout=5):
    """shutdown(), then wait until the processes it ended are gone (the relays' tunnels, the drives' servers)"""
    procs = [p for link in self.ways_in() for p in (link.tunnel, *(s.proc for s in link.sessions)) if p is not None]
    self.shutdown()
    await ended(procs, timeout)

  # ---- sessions
  def _started(self, session):
    link = session.link
    audit(f"session {session.id} of link {link.id} started: {session.kind}, client {session.client!r}"
          + (f", key {session.key}" if session.key else ""))
    self.events("login", link, session, "")

  def _ended(self, session):
    if session.ended is not None:
      return
    session.ended = time.time()
    audit(f"session {session.id} of link {session.link.id} ended after {session.ended - session.started:.0f} s, "
          f"{session.bytes_in} bytes in, {session.bytes_out} bytes out")
    self.events("ended", session.link, session, "")
    self.tick()

class _Channel(asyncssh.SSHServerSession if asyncssh else object):
  """A session channel of a link: a shell in a pseudo terminal, or the cluster's sftp-server, passed through byte by
  byte (asyncssh's own SFTP server would serve the files of this machine, so the low level session API is used)"""
  def __init__(self, manager, link, conn):
    self.manager, self.link, self.conn = manager, link, conn
    self.chan = self.term = self.mode = self.session = self.fd = self.proc = None
    self.size, self.refusal, self.paused, self.closed = (80, 24), "", False, False
    self.out = b"" # input for the shell that its terminal did not take yet
    self.early = [] # data for the sftp server that came while it was starting
    self.early_eof = False
    self.sftp_start = b"" # a drive: what the client sent first, until it names its folder
    self.can_write = asyncio.Event()
    self.can_write.set()

  # requests of the client
  def connection_made(self, chan):
    self.chan = chan

  def pty_requested(self, term_type, term_size, term_modes):
    self.term, self.size = term_type or "xterm-256color", tuple(term_size[:2]) # (a client without TERM sends none)
    return True

  def shell_requested(self):
    if self.link.kind == "shell":
      self.mode = "shell"
    else:
      self.mode, self.refusal = "refuse", "this link is a drive (sftp) only: use sshfs, SSHFS-Win, WinSCP or sftp"
    return True

  def exec_requested(self, command):
    self.mode = "refuse"
    self.refusal = ("this link gives an interactive shell only (no commands)" if self.link.kind == "shell"
                    else "this link is a drive (sftp) only: use sshfs, SSHFS-Win, WinSCP or sftp")
    return True

  def subsystem_requested(self, subsystem):
    if subsystem == "sftp" and self.link.kind == "drive":
      self.mode = "drive"
    else:
      self.mode, self.refusal = "refuse", f"this link has no {subsystem}" + (" (it is a shell)" if self.link.kind == "shell" else "")
    return True

  def session_started(self):
    log.debug(f"link {self.link.id}: session started ({self.mode}, terminal {self.term})")
    if self.mode == "shell" and not self.term:
      self.mode, self.refusal = "refuse", "this link needs a terminal (ssh -t)"
    if self.mode in (None, "refuse"):
      self.chan.write_stderr((self.refusal or "nothing to run") .encode() + b"\r\n")
      self.chan.exit(1)
      return
    session = next((s for s in self.link.sessions if s.conn is self.conn and not s.kind), None)
    if session is None: # another channel of the same connection
      session = Session(self.link, secrets.token_hex(3), conn=self.conn, client=self.conn.get_extra_info("client_version") or "",
                        username=self.conn.get_extra_info("username") or "")
      self.link.sessions.append(session)
    self.session = session
    session.kind = self.mode
    try:
      argv = self.link.argv()
      log.debug(f"session {session.id}: {shlex.join(argv)}")
      if self.mode == "shell":
        self.start_shell(argv)
      else:
        asyncio.ensure_future(self.run_drive(argv))
    except Exception as e:
      log.exception(f"session {session.id} of link {self.link.id} could not start")
      self.chan.write_stderr(f"slurp: cannot start: {e}\r\n".encode())
      self.manager._ended(session)
      self.chan.exit(1)

  # a shell
  def start_shell(self, argv):
    session = self.session
    session.term = self.term
    master, slave = openpty()
    self.fd = master
    self.winsize(*self.size)
    session.proc = self.proc = subprocess.Popen([sys.executable, "-c", CTTY, *argv], stdin=slave, stdout=slave, stderr=slave,
                                                start_new_session=True, env=os.environ | {"TERM": self.term}, close_fds=True)
    os.close(slave)
    os.set_blocking(master, False)
    asyncio.get_running_loop().add_reader(master, self.pty_readable)
    self.manager._started(session)

  def winsize(self, cols, rows):
    cols, rows = cols or 80, rows or 24
    if self.session is not None:
      self.session.size = (cols, rows)
    if self.fd is not None:
      try:
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
      except OSError:
        pass

  def terminal_size_changed(self, width, height, pixwidth, pixheight):
    self.size = (width, height)
    self.winsize(width, height)

  def pty_readable(self):
    try:
      data = os.read(self.fd, 65536)
    except BlockingIOError:
      return
    except OSError: # EIO: the command closed its terminal
      data = b""
    if not data:
      asyncio.get_running_loop().remove_reader(self.fd)
      asyncio.ensure_future(self.shell_ended())
      return
    self.session.bytes_out += len(data)
    self.chan.write(data)

  async def shell_ended(self):
    for _ in range(40):
      if self.proc.poll() is not None:
        break
      await asyncio.sleep(0.05)
    code = self.proc.returncode if self.proc.returncode is not None else 0
    self.finish(code if code >= 0 else 128 - code) # (killed by a signal: 128 + its number, as a shell says)

  def write_pty(self):
    loop = asyncio.get_running_loop()
    while self.out:
      try:
        n = os.write(self.fd, self.out)
        self.out = self.out[n:]
      except BlockingIOError:
        loop.add_writer(self.fd, self.write_pty)
        return
      except OSError:
        self.out = b""
    loop.remove_writer(self.fd)

  # a drive
  async def run_drive(self, argv):
    session = self.session
    try:
      self.proc = session.proc = await asyncio.create_subprocess_exec(*argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                                      stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e: # (the client gets an error at once instead of waiting for its timeout)
      log.warning(f"session {session.id} of link {self.link.id} could not start: {e}")
      self.manager._ended(session)
      self.finish(127)
      return
    self.manager._started(session)
    for data in self.early: # (the client does not wait: its first packets came while the server started)
      self.proc.stdin.write(data)
    if self.early_eof:
      self.proc.stdin.write_eof()
    self.early = []
    while True:
      data = await self.proc.stdout.read(65536)
      if not data:
        break
      await self.can_write.wait()
      if self.closed:
        break
      session.bytes_out += len(data)
      self.chan.write(data)
    try:
      code = await asyncio.wait_for(self.proc.wait(), 5)
    except asyncio.TimeoutError:
      self.proc.kill()
      code = 137
    self.finish(code if code >= 0 else 128 - code)

  async def drain(self):
    try:
      await self.proc.stdin.drain()
    except (ConnectionError, BrokenPipeError):
      pass
    if not self.closed:
      self.chan.resume_reading()

  # data from the client
  def data_received(self, data, datatype):
    if self.session is None or datatype: # (nothing runs, or stderr data)
      return
    self.session.bytes_in += len(data)
    self.session.last_heard = time.monotonic()
    if self.mode == "drive" and not self.session.path and self.sftp_start is not None:
      self.sftp_start += data
      path = drive_path(self.sftp_start, self.link.path)
      if path is not None or len(self.sftp_start) > 1 << 16:
        self.session.path, self.sftp_start = path or "", None
    if self.mode == "shell":
      self.out += data
      self.write_pty()
    elif self.proc is None:
      self.early.append(data)
    elif self.proc.stdin is not None:
      self.proc.stdin.write(data)
      if self.proc.stdin.transport.get_write_buffer_size() > 1 << 20: # wait until it took most of it
        self.chan.pause_reading()
        asyncio.ensure_future(self.drain())

  def eof_received(self):
    if self.mode == "drive" and self.proc is None:
      self.early_eof = True
      return True
    if self.mode == "drive" and self.proc is not None and self.proc.stdin is not None:
      try:
        self.proc.stdin.write_eof()
      except (OSError, AttributeError):
        pass
      return True # (the server may still answer)
    return False

  def pause_writing(self):
    self.can_write.clear()
    if self.fd is not None and self.mode == "shell":
      asyncio.get_running_loop().remove_reader(self.fd)

  def resume_writing(self):
    self.can_write.set()
    if self.fd is not None and self.mode == "shell" and not self.closed:
      asyncio.get_running_loop().add_reader(self.fd, self.pty_readable)

  # the end
  def finish(self, code):
    if self.closed:
      return
    try:
      self.chan.exit(code)
    except Exception:
      pass
    self.cleanup()

  def connection_lost(self, exc):
    self.cleanup()

  def cleanup(self):
    if self.closed:
      return
    self.closed = True
    self.can_write.set()
    loop = asyncio.get_running_loop()
    proc = self.proc
    if isinstance(proc, subprocess.Popen) and proc.poll() is None: # the client went away: end the command
      try:
        os.killpg(proc.pid, signal.SIGHUP)
      except OSError:
        pass
    elif proc is not None and not isinstance(proc, subprocess.Popen) and proc.returncode is None:
      try:
        proc.terminate()
      except ProcessLookupError:
        pass
    if self.fd is not None:
      loop.remove_reader(self.fd)
      loop.remove_writer(self.fd)
      try:
        os.close(self.fd)
      except OSError:
        pass
      self.fd = None
    if self.session is not None:
      self.manager._ended(self.session)

class _WebNotice(asyncssh.SSHServerSession if asyncssh else object):
  """The session of a web link (ssh -L ... without -N): it runs nothing, it says that the tunnel is open and which URL
  to open, and keeps the connection (and so the tunnel) until Ctrl-C, q or the end of the connection"""
  def __init__(self, manager, link, conn):
    self.manager, self.link, self.conn = manager, link, conn
    self.chan = None

  def connection_made(self, chan):
    self.chan = chan

  def pty_requested(self, term_type, term_size, term_modes):
    return True

  def shell_requested(self):
    return True

  def exec_requested(self, command):
    return False # (no commands)

  def subsystem_requested(self, subsystem):
    return False

  def session_started(self):
    link = self.link
    session = next((s for s in link.sessions if s.conn is self.conn and s.ended is None), None)
    if session is not None and not session.kind:
      session.kind = "web"
      self.manager._started(session)
    url = f"http://localhost:8000/?token={link.web_token}"
    self.chan.write((f"\r\nslurp: the tunnel to the web view is open.\r\n"
                     f"  Open in your browser:  {url}\r\n"
                     f"  (the terminal page, this slurp's screen with Take over: /terminal in place of /)\r\n"
                     f"  (with another local port than 8000 in the ssh command: that port in the URL)\r\n"
                     f"  Keep this window open while you use it; Ctrl-C (or q) here closes the tunnel.\r\n").encode())

  def data_received(self, data, datatype):
    if b"\x03" in data or b"\x04" in data or data.strip().lower() == b"q":
      self.chan.write(b"\r\nslurp: closing the tunnel\r\n")
      self.chan.exit(0)

  def eof_received(self):
    self.chan.exit(0)

  def connection_lost(self, exc):
    pass

class _Server(asyncssh.SSHServer if asyncssh else object):
  """One connection to a link: its login"""
  def __init__(self, manager, link):
    self.manager, self.link = manager, link

  def connection_made(self, conn):
    self.conn = conn
    log.debug(f"link {self.link.id}: connection from {conn.get_extra_info('peername')}")

  def session_requested(self):
    log.debug(f"link {self.link.id}: session requested")
    if self.link.kind == "web":
      return _WebNotice(self.manager, self.link, self.conn) # (it only says that the tunnel is open, and where to go)
    return _Channel(self.manager, self.link, self.conn)

  def connection_requested(self, dest_host, dest_port, orig_host, orig_port):
    """ssh -L: only a web link, only to its web view"""
    link = self.link
    allowed = link.kind == "web" and link.web_port and dest_port == link.web_port and dest_host in ("127.0.0.1", "localhost")
    log.debug(f"link {link.id}: forwarding to {dest_host}:{dest_port} {'allowed' if allowed else 'refused'}")
    if not allowed:
      return False
    session = next((s for s in link.sessions if s.conn is self.conn and s.ended is None), None)
    if session is not None and not session.kind:
      session.kind = "web"
      self.manager._started(session)
    async def forward():
      """As asyncssh forwards (True), keeping the local port: the web view sees it as the browser's port"""
      from asyncssh.forward import SSHForwarder
      try:
        transport, peer = await asyncio.get_running_loop().create_connection(SSHForwarder, "127.0.0.1", link.web_port)
      except OSError as exc:
        raise asyncssh.ChannelOpenError(asyncssh.OPEN_CONNECT_FAILED, str(exc)) from None
      if session is not None:
        session.web_ports.add(transport.get_extra_info("sockname")[1])
      return SSHForwarder(peer)
    return forward()

  def begin_auth(self, username):
    return True # a login is always needed

  def password_auth_supported(self):
    return self.link.auth == "password"

  def public_key_auth_supported(self):
    return self.link.auth == "key"

  def kbdint_auth_supported(self):
    return False

  fingerprint = ""

  async def validate_password(self, username, password):
    link = self.link
    log.debug(f"link {link.id}: password for {username!r}")
    await asyncio.sleep(0) # (see validate_public_key)
    if link.open() and secrets.compare_digest(password.encode(), link.password.encode()):
      return True # (counted when the login completes)
    return await self._reject(username)

  async def validate_public_key(self, username, key):
    """Only checks: a client first asks which of its keys would do, then logs in with one (keys are not counted
    as failures either: a client may offer several, and they cannot be guessed).
    Both checks pause once before they answer: Textual runs the event loop with eager tasks, so asyncssh's login
    task starts inside create_task, before asyncssh has stored it as the connection's login; an answer without
    a pause came before that, and asyncssh dropped the success (the client waited until the login timeout)."""
    await asyncio.sleep(0)
    try:
      wanted = asyncssh.import_public_key(self.link.public_key)
    except (ValueError, asyncssh.KeyImportError):
      return False
    if self.link.open() and key.public_data == wanted.public_data:
      self.fingerprint = key.get_fingerprint("sha256")
      return True
    return False

  def auth_completed(self):
    link = self.link
    log.debug(f"link {link.id}: login completed")
    if not link.open(): # (used up meanwhile by another login)
      self.conn.close()
      return
    self._accept(self.conn.get_extra_info("username") or "", self.fingerprint)

  def _accept(self, username, fingerprint):
    link = self.link
    link.logins += 1
    link.sessions.append(Session(link, secrets.token_hex(3), conn=self.conn, username=username, key=fingerprint,
                                 client=self.conn.get_extra_info("client_version") or ""))
    audit(f"link {link.id}: login {link.logins} as {username!r}" + (f" with key {fingerprint}" if fingerprint else ""))
    self.manager.tick()

  async def _reject(self, username):
    link = self.link
    if not link.open():
      return False
    link.failures += 1
    audit(f"link {link.id}: failed login {link.failures} as {username!r}")
    self.manager.events("failure", link, None, f"wrong password ({link.failures} of {MAX_FAILURES})")
    if link.failures >= MAX_FAILURES:
      link.locked = True
      audit(f"link {link.id} locked after {link.failures} failed logins")
      self.manager.events("locked", link, None, "")
      self.manager.tick()
    await asyncio.sleep(1) # (slows down guessing)
    return False

  def connection_lost(self, exc):
    for s in self.link.sessions:
      if s.conn is self.conn:
        s.gone = True
      if s.conn is self.conn and s.ended is None and s.proc is None: # logged in, but never ran anything
        s.ended = time.time()
        self.manager.events("ended", self.link, s, "")
    self.manager.tick() # (a finished link's tunnel goes once its clients did)
