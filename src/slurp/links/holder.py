"""The session holder: one running slurp, several views onto it.

`slurp` does not run the app in the terminal it is started from. It starts (or finds) a holder process, which runs the
app in a pseudo terminal, and attaches to it as a view. Other views can attach: another terminal (`slurp` again), or a
browser (Remote web access: the holder serves textual-serve's page, a terminal, on 127.0.0.1, reached through a web
link). Like tmux, the app keeps running when a terminal goes away, and `slurp` attaches to it again.

Exactly one view is active: its keys and mouse go to the app, the screen has its size. The others are locked: the
holder draws a lock screen over them (who is active, since when, idle for how long, its size, whether it is still
connected) with Take over (after an "are you sure?"), an optional live read-only view of the screen (Watch), and Detach.
The holder keeps a copy of the screen (pyte) and the terminal modes the app switched on, so a view that becomes active
gets exactly what is on the screen; if its size differs, the app draws itself again at the new size.

Views talk to the holder over a Unix socket (terminal views, and the app's control requests) or a websocket (browsers),
in frames: one type byte (D data, M meta: JSON), four bytes of length, the payload. Browsers use textual-serve's
protocol: binary messages of terminal output to them, ["stdin", text], ["resize", {width, height}], ["ping", x] from them,
and ["open_url", {url, new_tab}] to them: the app opens a URL in the browser that is active (a slurp:// link for the
slurp helper on the user's computer, or a file to download, which the holder serves at /download/<key>).

The web view has two pages. At /, the web UI: a web page of the app's own (NiceGUI, slurp/web), which the app serves on
a Unix socket of its own and registers here; the holder passes the browsers' requests on to it, once they passed its
checks: the token of a web link in the page's URL every time, then a ticket per browser (a cookie) for the rest, see
docs/remote/web-access.md. Its browsers are no views: each has its own view of the app. At /terminal (and at / while the
app has no web UI: nicegui not installed), the terminal page: textual-serve's, this terminal, one of the views.

Each web link has a token of its own (the app asks for it, web_link): once the link ended (web_unlink), its URL opens
nothing any more, by whatever way someone reaches the holder's port. The app sends these web commands over a connection
of its own (web-control), with the key the holder gave it in its environment; when that connection closes, the web view
stops.

The holder does not import the app (it is long-lived and small); it needs pyte, and aiohttp and jinja2 (installed with
textual-serve) for the web view."""

import asyncio
import errno
import ipaddress
import json
import logging
import os
import re
import secrets
import signal
import socket
import stat
import struct
import subprocess
import sys
import termios
import threading
import time

from .. import __version__
from ..cluster.ctty import CTTY, openpty
from ..launch import slurp_command
from ..private import make_state_dir, private_file, private_log
from ..resources import icons, logo
from . import phoneapp, phones
from .phones import PHONE, phone_id

log = logging.getLogger("slurp.holder")

def of_slurp(record):
  """(for the log) Not an error of who asks the web view: a request that is no HTTP, or broke off. Anyone who reaches its port can send
  those all day, and aiohttp writes a page of traceback for each"""
  error = record.exc_info[1] if record.exc_info else None
  return not isinstance(error, ConnectionError) and type(error).__module__ != "aiohttp.http_exceptions"

web_log = logging.getLogger("slurp.holder.web") # (aiohttp's, of the web view)
web_log.addFilter(of_slurp)

RESET_TERMINAL = ("\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1006l\x1b[?1015l\x1b[?1004l\x1b[?2004l\x1b[<u\x1b[0m"
                  "\x1b[?25h\x1b[?1049l")
ALT_MODES = (47, 1047, 1049)

def _logo_lines():
  """The logo in 5 rows of terminal output (see resources/logo.py; the holder does not import the app)"""
  return logo.ansi_lines()

def _page_brand():
  """The tab of the web view: slurp's logo and name"""
  return f'<title>slurp</title><link rel="icon" href="{logo.svg_data_url()}">'

def _intro_brand():
  """The start screen of the web view (until the first output): the logo, the name, what it is"""
  return (f'{logo.svg(size=72, boxed=True)}<div><div style="font-size:28px;font-weight:700;color:#e8eef4">slurp</div>'
          f'<div style="font-size:13px;opacity:.7;margin-top:6px">{logo.TAGLINE}</div></div>')

def icon_font_path():
  """slurp's icon font (resources/fonts/slurp-icons.ttf)"""
  return icons.FONT

# The terminal page's font: textual-serve's template takes Roboto Mono from Google (every browser that opened the page
# asked Google; offline it had none). slurp has it (resources/fonts/roboto-mono: regular and bold, a CSS and its woff2
# files): the holder serves it at /fonts/, and the page's link points there.
TEXT_FONT_DIR = os.path.join(os.path.dirname(icons.FONT), "roboto-mono")
TEXT_FONT_CSS = "/fonts/roboto-mono.css"
GOOGLE_FONTS = r"""(?:https?:)?//fonts\.(?:googleapis|gstatic)\.com(?:[/?][^"'\s)>]*)?"""

def own_fonts(page):
  """The page without Google's fonts, with slurp's Roboto Mono: each link to them goes (a stylesheet, css or css2, a
  preconnect, a preload), one to TEXT_FONT_CSS comes first in <head>; an @import of them points there"""
  page = re.sub(r"<link\b[^>]*\bhref\s*=\s*[\"']?" + GOOGLE_FONTS + r"[^>]*>[ \t]*\n?", "", page, flags=re.I)
  page = re.sub(r"@import\s+(?:url\(\s*)?[\"']?" + GOOGLE_FONTS + r"[\"']?\s*\)?", f'@import url("{TEXT_FONT_CSS}")', page, flags=re.I)
  return page.replace("<head>", f'<head><link rel="stylesheet" href="{TEXT_FONT_CSS}">', 1)

# The terminal of the web page draws in Roboto Mono; slurp's icons (codepoints of Nerd Fonts' Material Design icons)
# come from slurp's icon font, one cell wide, under the same name: the browser takes it for those codepoints only.
# The terminal of the page (xterm.js) draws on a canvas and keeps each glyph as it first drew it. A browser loads a
# face with a unicode-range only when it is needed, and a canvas does not wait for it: the icons drawn before the icon
# font came stayed boxes (until a hover drew them anew). So the page's start (textual.js sets window.onload: it makes
# the terminal and connects) waits until the browser has both faces of the icon font, at most 3 s.
FONT_WAIT = """<script>
(function () {
  var glyph = String.fromCodePoint(0xF0322), fonts = document.fonts;
  var ready = fonts && fonts.load ? Promise.race([
    Promise.all(['16px "Roboto Mono"', 'bold 16px "Roboto Mono"'].map(function (f) { return fonts.load(f, glyph); })),
    new Promise(function (done) { setTimeout(done, 3000); })
  ]).catch(function () {}) : Promise.resolve();
  var start = null;
  Object.defineProperty(window, "onload", { configurable: true, get: function () { return start; },
                                            set: function (f) { start = f; } });
  window.addEventListener("load", function (e) {
    ready.then(function () { if (typeof start === "function") start.call(window, e); });
  });
})();
</script>"""

ICON_FONT_HEAD = ('<link rel="preload" href="/slurp-icons.ttf" as="font" type="font/ttf" crossorigin>'
                  '<style>' + "".join('@font-face { font-family: "Roboto Mono"; src: url("/slurp-icons.ttf") format("truetype"); '
                                      f'font-weight: {weight}; unicode-range: U+F0000-F1FFF; }}' for weight in (400, 700))
                  + '</style>' + FONT_WAIT) # (the weights of the text's faces, exactly: a face of another weight is passed over; bold labels too)

# The web page opens slurp:// links (for the slurp helper on the user's computer) like any URL from the app
# (window.open). A browser may refuse that without a click right before, and nothing shows when the helper is not set
# up: a banner with the link as a real link to click stays for a while. Downloads open in a new tab (the page stays;
# the browser closes that tab once the file comes); a browser that blocks the tab gets the banner with the download.
SELECTION_LIMIT = 1 << 20 # characters of a selection sent to the browser at most

# Ctrl+C (Cmd+C) copies the text marked in slurp. The app sends each selection it makes (["slurp_selection", text] on
# the websocket, see Holder.control) and the page writes it to the clipboard in the key's own event: a browser lets a
# page write the clipboard only there (and the Clipboard API only over HTTPS or on localhost); xterm's handling of the
# app's OSC 52 comes later, outside the key event, and fails silently. A click starts a new selection: the old one
# goes. The key still goes to the app as well.
COPY_SCRIPT = """<script>
(function () {
  var selection = "", Native = window.WebSocket;
  function Socket(url, protocols) {
    var ws = protocols === undefined ? new Native(url) : new Native(url, protocols);
    ws.addEventListener("message", function (e) {
      if (typeof e.data === "string" && e.data.indexOf('["slurp_selection"') === 0) {
        try { selection = JSON.parse(e.data)[1] || ""; } catch (err) {}
      }
    });
    return ws;
  }
  Socket.prototype = Native.prototype;
  ["CONNECTING", "OPEN", "CLOSING", "CLOSED"].forEach(function (k) { Socket[k] = Native[k]; });
  window.WebSocket = Socket;
  document.addEventListener("mousedown", function () { selection = ""; }, true);
  document.addEventListener("keydown", function (e) {
    if (!selection || (e.key || "").toLowerCase() !== "c" || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return;
    var text = selection, copied = false;
    function onCopy(ev) {
      ev.clipboardData.setData("text/plain", text); ev.preventDefault(); ev.stopImmediatePropagation(); copied = true;
    }
    document.addEventListener("copy", onCopy, true);
    try { document.execCommand("copy"); } catch (err) {}
    document.removeEventListener("copy", onCopy, true);
    if (!copied && navigator.clipboard) navigator.clipboard.writeText(text).catch(function () {});
  }, true);
})();
</script>"""

LINK_BANNER = """<style>
#slurp-link-banner { position: fixed; top: 8px; left: 50%; transform: translateX(-50%); z-index: 1000; display: none;
  background: #1d3b53; color: #fff; border: 1px solid #5aa0e0; border-radius: 6px; padding: 8px 14px;
  font: 14px system-ui, sans-serif; box-shadow: 0 4px 16px rgba(0,0,0,.5); max-width: 90vw; }
#slurp-link-banner a { color: #9fd0ff; font-weight: bold; }
#slurp-link-banner button { margin-left: 12px; background: none; border: 0; color: #fff; cursor: pointer; font-size: 14px; }
</style>
<script>
(function () {
  var open = window.open.bind(window), timer = null;
  function banner(url, download) {
    var b = document.getElementById("slurp-link-banner");
    if (!b) {
      b = document.createElement("div"); b.id = "slurp-link-banner";
      b.innerHTML = '<span id="slurp-link-text"></span> <a id="slurp-link-a"></a> <span id="slurp-link-note"></span> ' +
        '<button title="close">\u2715</button>';
      document.body.appendChild(b);
      b.querySelector("button").onclick = function () { b.style.display = "none"; };
    }
    var a = b.querySelector("#slurp-link-a");
    a.href = url;
    if (download) {
      b.querySelector("#slurp-link-text").textContent = "Your download is ready:";
      a.textContent = "Download it"; a.target = "_blank";
      b.querySelector("#slurp-link-note").textContent = "(the browser did not open it by itself)";
      a.onclick = function () { b.style.display = "none"; };
    } else {
      b.querySelector("#slurp-link-text").textContent = "Opening the slurp helper on this computer. Nothing happened?";
      a.textContent = "Open it"; a.removeAttribute("target"); a.onclick = null;
      b.querySelector("#slurp-link-note").textContent = "(it needs the helper: Set up the helper in the link window)";
    }
    b.style.display = "block";
    clearTimeout(timer); timer = setTimeout(function () { b.style.display = "none"; }, 30000);
  }
  window.open = function (url, target) {
    if (typeof url === "string" && url.indexOf("slurp:") === 0) {
      banner(url);
      try { window.location.href = url; } catch (e) {}
      return null;
    }
    if (typeof url === "string" && url.indexOf("/download/") === 0) {
      var tab = null;
      try { tab = open(url, "_blank"); } catch (e) {}
      if (!tab) { banner(url, true); }
      return tab;
    }
    return open(url, target);
  };
})();
</script>
"""

# ---------------------------------------------------------------------------
# frames

def frame(kind, payload):
  if isinstance(payload, (dict, list)):
    payload = json.dumps(payload).encode()
  elif isinstance(payload, str):
    payload = payload.encode()
  return kind + struct.pack(">I", len(payload)) + payload

async def read_frame(reader):
  """(type, payload) or None at the end"""
  try:
    head = await reader.readexactly(5)
    payload = await reader.readexactly(struct.unpack(">I", head[1:])[0])
  except (asyncio.IncompleteReadError, ConnectionError):
    return None
  return head[:1], payload

# ---------------------------------------------------------------------------
# the web UI behind the holder (docs/remote/web-access.md)

WEB_DENIED = "slurp: this needs the link's URL, with its token (?token=...)"
WEB_COMMANDS = ("web_start", "web_stop", "web_app", "web_link", "web_unlink", "web_phones", "web_phone_code", "web_phone_number",
                "web_phone_remove", "web_phone_cut") # (the app's: over its web-control connection)
WEB_EXPIRY_GRACE = 30.0 # seconds after a web link's end the holder ends it itself, if the app did not (its loop stuck)
WEB_ISSUE = 300.0 # seconds a browser's web ticket lives until its page's socket opens (its files first, over a slow relay)
WEB_GRACE = 300.0 # ... and after its last socket closed: a page back within it goes on where it was (the web UI keeps
                  # a page as long, web/away.py KEEP); later it is loaded again, with the token of its URL
PHONE_CUT = 6.0 # seconds a removed phone's pages have to say so, if the app does not have them cut before (web_phone_cut)
PHONE_BODY_MAX = 4096 # bytes a phone that is not signed in yet may send
PHONE_BODY_FOR = 10.0 # ... and the seconds they may take
WEB_TICKETS_MAX = 1000
WEB_MESSAGE_MAX = 2 << 20 # bytes of a websocket message from a browser at most (the web UI's page sends 1 MB at most)
WEB_BODY_MAX = 1 << 30    # bytes of a request's body (an upload) at most
WEB_CONNECTIONS = 400 # connections at the web view's port at a time (fewer where this process may open few files: web_places)
WEB_STRANGERS = 40 # requests of strangers for the web UI's own code at a time (a page that loads asks for about 30, with its ticket)
WEB_CODE = "code" # what such a request of a page has in place of its web link, whose end does not end it
WEB_IDLE = 100.0 # seconds one may be silent before its (next) request: longer than the proxies keep theirs (tailscaled, cloudflared: 90)
# the web UI's paths: its own code (the same for everyone: no ticket), what is a browser's (a ticket), uploads, the socket
NG_CODE = re.compile(r"/_nicegui/([0-9][0-9A-Za-z.+-]*)/(?:static|libraries|components|resources|esm)/.+")
NG_DATA = re.compile(r"/_nicegui/(?:[0-9][0-9A-Za-z.+-]*/dynamic_resources/.+|auto/(?:static|media)/.+)")
NG_UPLOAD = re.compile(r"/_nicegui/client/[0-9A-Za-z-]+/upload/[0-9]+")
NG_DOWNLOAD = re.compile(r"/_nicegui/slurp/download/[0-9A-Za-z_-]{43}") # (a file a page offers its browser: web/download.py)
NG_SOCKET = "/_nicegui_ws/socket.io/"
# a browser's headers that are not passed on to the web UI: hop by hop, the holder's cookies (and all others: the web
# UI has none), what only the holder says (X-Slurp-*, X-Forwarded-*: dropped, and its own added)
UP_DROP = {"connection", "keep-alive", "te", "trailer", "transfer-encoding", "upgrade", "proxy-authorization",
           "proxy-connection", "content-length", "expect", "host", "cookie", "referer", "forwarded", "x-real-ip",
           "true-client-ip"}
DOWN_DROP = {"connection", "keep-alive", "te", "trailer", "transfer-encoding", "upgrade", "proxy-authenticate",
             "content-length", "set-cookie"}

# a phone's key: over HTTPS only (a cookie of plain HTTP goes to every port of the host, also another user's)
PHONE_COOKIE = "__Host-slurp_phone"

class WebTicket:
  """A browser's ticket to the web UI (its cookie), for one web link: live until its page's socket opens (WEB_ISSUE at
  most), while one of its sockets is open, and WEB_GRACE after the last one closed; never once its link ended"""
  def __init__(self, link):
    self.value, self.link = secrets.token_urlsafe(18), link
    self.issued = time.monotonic()
    self.sockets = 0
    self.socket_seen = False # (since the last page load)
    self.closed = float("-inf")

  def live(self, now):
    return bool(self.sockets) or now - self.closed < WEB_GRACE or not self.socket_seen and now - self.issued < WEB_ISSUE

def cookie_values(request, name):
  """Every value of a cookie the request carries (aiohttp keeps only one of several with the same name: another page on
  the same host may have set one too)"""
  values = []
  for header in request.headers.getall("Cookie", []):
    for part in header.split(";"):
      key, _, value = part.strip().partition("=")
      if key == name:
        values.append(value.strip().strip('"'))
  return values

def host_name(host):
  """The name in a Host header, without its port: "localhost", "127.0.0.1", "::1", "words.trycloudflare.com"""
  host = host.strip().lower()
  if host.startswith("["):
    name = host[1:host.find("]")] if "]" in host else ""
  else:
    name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
  return name.rstrip(".")

def host_port(host, https=False):
  """The port in a Host header (none in it: the scheme's own)"""
  tail = host.strip().rsplit("]", 1)[-1]
  return tail.rsplit(":", 1)[1] if ":" in tail else "443" if https else "80"

def other_users(request):
  """The request comes from a process of another user of this machine, not from tailscaled (root's, a system user's, one's
  own): it could name any device, and take the places of the phones that wait. So does one that has gone again: whose it
  was is not known any more. Linux only (elsewhere, and where the kernel's tables say nothing, not known: False)"""
  peer = request.transport.get_extra_info("peername") if request.transport is not None else None
  if peer is None:
    return True
  word = lambda four: f"{int.from_bytes(four, sys.byteorder):08X}"
  there, here = (f"{word(socket.inet_aton(ip))}:{port:04X}" for ip, port in (peer, request.transport.get_extra_info("sockname")))
  mapped = "0" * 16 + word(b"\0\0\xff\xff") # (::ffff:127.0.0.1, by which it may come to the same port: its end is in the other table)
  ends = {} # (an end's address, the other's) -> (its state, its user)
  for table in ("/proc/net/tcp", "/proc/net/tcp6"):
    try:
      with open(table) as f:
        ends.update({(x[1], x[2]): (x[3], int(x[7])) for x in (line.split() for line in f if here[8:] + " " in line)})
    except (OSError, ValueError, IndexError): # (a Mac; no IPv6)
      pass
  if (here, "00000000:0000") not in ends: # (not even the web view's port)
    return False
  if ends.get((here, there), ("",))[0] != "01": # (not connected any more)
    return True
  state, uid = ends.get((there, here)) or ends.get((mapped + there, mapped + here)) or ("", 0) # (in neither: it went while they were read)
  return state != "01" or uid >= 1000 and uid != os.getuid()

def web_places():
  """How many connections the web view has at a time: each takes two open files (its own, and the one to the web UI, or of a file it gets) of
  those this process may have (256 in a Mac's Terminal); some are left for the terminals. A page that loads takes about 30 at once."""
  import resource
  files = resource.getrlimit(resource.RLIMIT_NOFILE)[0]
  return WEB_CONNECTIONS if files == resource.RLIM_INFINITY else min(WEB_CONNECTIONS, max(40, (files - 56) // 2))

def private_socket(path):
  """A Unix socket of this user in a directory only this user can enter (the web UI's: what the holder passes on to)"""
  try:
    sock, folder = os.lstat(path), os.lstat(os.path.dirname(path))
  except OSError:
    return False
  me = os.getuid()
  return (stat.S_ISSOCK(sock.st_mode) and sock.st_uid == me and stat.S_ISDIR(folder.st_mode) and folder.st_uid == me
          and not stat.S_IMODE(folder.st_mode) & 0o077)

# ---------------------------------------------------------------------------
# where the holder listens

SOCKET_PATH_MAX = 100 # (a Unix socket path may have about 108 bytes)
SOCKET_CHECK = 2      # seconds: how often the holder looks whether its socket file is still there (Holder.keep_socket)
WAKE_WAIT = 3         # seconds a new slurp waits for a holder it woke (wake)

def runtime_dir():
  """$XDG_RUNTIME_DIR/slurp; a short directory in /tmp, unique for the runtime directory, where that is too long"""
  import hashlib
  base = os.environ.get("XDG_RUNTIME_DIR")
  path = os.path.join(base, "slurp") if base and os.path.isdir(base) else f"/tmp/slurp-{os.getuid()}"
  if len(path) + len("/s4194304.sock") > SOCKET_PATH_MAX:
    path = f"/tmp/slurp-{os.getuid()}-{hashlib.sha256(path.encode()).hexdigest()[:8]}"
  os.makedirs(path, mode=0o700, exist_ok=True)
  os.chmod(path, 0o700)
  return path

def socket_path(name="default"):
  return os.path.join(runtime_dir(), f"{name}.sock")

def file_id(st):
  """Which file an lstat is of: its inode on its file system, and its ctime (as it was made and chmod-ed). The inode
  alone is not: at the user's next login $XDG_RUNTIME_DIR is a new tmpfs, whose inode numbers start again; another
  holder's socket may get the number of the one this holder bound."""
  return st.st_dev, st.st_ino, st.st_ctime_ns

class NotPrivate(OSError):
  """The directory of the holder's socket is another user's, or no directory (a symlink): no socket there"""

# The holder's Unix servers leave the socket file to it (it removes it only while it is its own, socket_ok). asyncio
# removes it at close() from Python 3.13 on if its inode is the one bound: another holder's may have that number.
KEEP_SOCKET_FILE = {"cleanup_socket": False} if sys.version_info >= (3, 13) else {}

def alive(path, clean=True):
  """A holder answers at path (clean: a socket left by a holder that died is removed)"""
  try:
    s = socket.socket(socket.AF_UNIX)
  except OSError: # (no file descriptor left: not known, taken as none)
    return False
  s.settimeout(2)
  try:
    s.connect(path)
    return True
  except FileNotFoundError:
    return False
  except ConnectionRefusedError: # (nothing listens: a holder that died left it)
    if not clean:
      return False
    try:
      os.unlink(path)
    except OSError:
      pass
    return False
  except OSError:
    return False
  finally:
    s.close()

def holder_pids(path):
  """This user's holders for path that a new slurp may wake (they take SIGUSR1: one of an older slurp, or one starting,
  would end by it), from /proc: Linux only (elsewhere none: the holder's own check remains, keep_socket).
  (/proc, not a pid file: one outside $XDG_RUNTIME_DIR would be in the home directory, shared by the login nodes of a
  cluster, and stay behind a holder that was killed; /proc tells what runs now, here, with which signals caught.)"""
  me, want = os.getuid(), os.fsencode(path)
  try:
    names = os.listdir("/proc")
  except OSError:
    return []
  found = []
  for name in names:
    if not name.isdigit() or int(name) == os.getpid():
      continue
    try:
      if os.stat(f"/proc/{name}").st_uid != me:
        continue
      with open(f"/proc/{name}/cmdline", "rb") as f:
        argv = f.read().split(b"\0")
      if not any(a == b"--holder" and b == want for a, b in zip(argv, argv[1:])): # (slurp_command("--holder", path, ...))
        continue
      with open(f"/proc/{name}/status") as f:
        caught = next((line.split()[1] for line in f if line.startswith("SigCgt:")), "0")
    except (OSError, IndexError):
      continue
    if int(caught, 16) >> (signal.SIGUSR1 - 1) & 1:
      found.append(int(name))
  return found

def wake(path, wait=WAKE_WAIT):
  """No socket at path, but a holder of this user's for it may run on: right after a login its socket file is gone
  (systemd removed $XDG_RUNTIME_DIR at the last logout), and the holder notices only within SOCKET_CHECK seconds. Asked
  to make it now (SIGUSR1, Holder.woken) -> True once it answers there (a second holder there would leave the user's
  session unreachable: each takes the path from the other)."""
  pids = holder_pids(path)
  for pid in pids:
    try:
      os.kill(pid, signal.SIGUSR1)
    except OSError:
      pass
  deadline = time.monotonic() + wait
  while pids and time.monotonic() < deadline:
    if alive(path, clean=False): # (not removed: the woken holder may have bound it, not yet listening)
      return True
    time.sleep(0.05)
  return False

# ---------------------------------------------------------------------------
# the copy of the screen

def make_shadow(cols, rows):
  """A pyte screen of what the app shows (it answers nothing: the active view's terminal answers), with the alternate
  screen and the private modes the app set (for a view that becomes active)"""
  from ..emulator import Screen, Stream

  class Shadow(Screen):
    def __init__(self, columns, lines):
      super().__init__(columns, lines)
      self.private = {}   # mode -> on
      self.saved = None   # the normal screen while the alternate one is shown
      self.kitty = []     # the stack of kitty keyboard flags

    def write_process_input(self, data):
      pass

    def set_mode(self, *modes, **kwargs):
      if kwargs.get("private"):
        for m in modes:
          self.private[m] = True
        if any(m in ALT_MODES for m in modes) and self.saved is None:
          self.saved = ({y: dict(line) for y, line in self.buffer.items()}, (self.cursor.x, self.cursor.y))
          self.erase_in_display(2)
        modes = tuple(m for m in modes if m not in ALT_MODES)
        if not modes:
          return
      super().set_mode(*modes, **kwargs)

    def reset_mode(self, *modes, **kwargs):
      if kwargs.get("private"):
        for m in modes:
          self.private[m] = False
        if any(m in ALT_MODES for m in modes) and self.saved is not None:
          buffer, (x, y) = self.saved
          self.saved = None
          self.buffer.clear()
          for row, line in buffer.items():
            if row < self.lines:
              self.buffer[row].update(line)
          self.cursor.x, self.cursor.y = min(x, self.columns - 1), min(y, self.lines - 1)
        modes = tuple(m for m in modes if m not in ALT_MODES)
        if not modes:
          return
      super().reset_mode(*modes, **kwargs)

  screen = Shadow(cols, rows)
  return screen, Stream(screen)

COLORS = {"black": 0, "red": 1, "green": 2, "brown": 3, "yellow": 3, "blue": 4, "magenta": 5, "cyan": 6, "white": 7}

def sgr_color(name, base):
  if not name or name == "default":
    return None
  if re.fullmatch(r"[0-9a-fA-F]{6}", name):
    return f"{base + 8};2;{int(name[0:2], 16)};{int(name[2:4], 16)};{int(name[4:6], 16)}"
  bright = name.startswith("bright")
  index = COLORS.get(name[6:] if bright else name)
  if index is None:
    return None
  return str(base + 60 + index if bright else base + index)

def sgr(ch):
  codes = ["0"]
  if ch.bold:
    codes.append("1")
  if ch.italics:
    codes.append("3")
  if ch.underscore:
    codes.append("4")
  if ch.reverse:
    codes.append("7")
  if ch.strikethrough:
    codes.append("9")
  for value, base in ((ch.fg, 30), (ch.bg, 40)):
    c = sgr_color(value, base)
    if c:
      codes.append(c)
  return ";".join(codes)

def render(screen, cols, rows, top=0):
  """The screen as terminal output, clipped to cols × rows, drawn from row top"""
  out = []
  for y in range(min(rows - top, screen.lines)):
    line = screen.buffer[y]
    out.append(f"\x1b[{y + 1 + top};1H\x1b[0m\x1b[2K")
    last = None
    for x in range(min(cols, screen.columns)):
      ch = line[x]
      if ch.data == "":
        continue
      s = sgr(ch)
      if s != last:
        out.append(f"\x1b[{s}m")
        last = s
      out.append(ch.data)
  out.append("\x1b[0m")
  return "".join(out)

def replay(screen, cols, rows):
  """What a view that becomes active needs: the modes the app set, then the screen, then the cursor"""
  out = ["\x1b[0m"]
  if screen.saved is not None:
    out.append("\x1b[?1049h")
  out.append("\x1b[2J")
  for m, on in screen.private.items():
    if m not in ALT_MODES:
      out.append(f"\x1b[?{m}{'h' if on else 'l'}")
  if screen.kitty:
    out.append(f"\x1b[>{screen.kitty[-1]}u")
  out.append(render(screen, cols, rows))
  out.append(f"\x1b[{min(screen.cursor.y, rows - 1) + 1};{min(screen.cursor.x, cols - 1) + 1}H")
  return "".join(out)

KITTY_PUSH = re.compile(rb"\x1b\[>(\d+)u")
KITTY_POP = re.compile(rb"\x1b\[<(\d*)u")

# ---------------------------------------------------------------------------
# views

def clock(t):
  return time.strftime("%H:%M", time.localtime(t))

def ago(seconds):
  seconds = int(max(seconds, 0))
  if seconds < 60:
    return f"{seconds} s"
  if seconds < 3600:
    return f"{seconds // 60} min"
  return f"{seconds // 3600} h {seconds % 3600 // 60} min"

# the size of a view, in columns and rows: at least this, at most that (no screen is larger; the app's pty takes
# 65535 at most, and a screen of the holder that size would take its memory, replayed to a view)
VIEW_MIN, VIEW_MAX = (20, 5), (1000, 500)

def view_size(width, height):
  return min(max(width, VIEW_MIN[0]), VIEW_MAX[0]), min(max(height, VIEW_MIN[1]), VIEW_MAX[1])

class View:
  """An attached terminal or browser"""
  def __init__(self, holder, kind, label, send, close, width, height):
    self.holder, self.kind, self.label = holder, kind, label
    self.send, self.close = send, close
    self.width, self.height = view_size(width, height)
    self.since = self.last_seen = time.time()
    self.last_input = None
    self.active = False
    self.confirm = False
    self.watch = False
    self.note = ""
    self.buttons = [] # (row, first col, last col, action)
    self.port = 0     # a browser: the port its connection comes from (a web link's session forwards from it)
    self.host = ""    # a browser: the host it asked for (through Cloudflare: the link's public address)

  def size_text(self):
    return f"{self.width}×{self.height}"

class Holder:
  def __init__(self, path, args, cols=100, rows=30):
    self.path, self.args = path, args
    self.servers = []     # its Unix servers: the one at path, and those whose socket file went (see keep_socket)
    self.bound = None     # (the socket file it bound, file_id: one removed meanwhile is found)
    self.foreign = None   # ... another holder's socket file now at path (it stays; said once), see keep_socket
    self.not_private = False # ... its directory now another user's, or no directory (no socket there; said once)
    self.socket_lock = asyncio.Lock() # (keep_socket from the ticker and from SIGUSR1, one at a time)
    self.waking = None
    self.socket_checked = 0.0
    self.cols, self.rows = cols, rows
    self.views = []
    self.active = None
    self.subscribers = [] # the app's connections that want to know which kind of view is active (its theme)
    self.screen, self.stream = make_shadow(cols, rows)
    self.master = None
    self.proc = None
    self.web = None       # (runner, port)
    self.web_open = {}    # its open connections, the longest silent first -> (the web link by which its last request came (None: a stranger's, or
                          # none came yet), whether that still runs, when it was heard of), see web_room
    self.web_taker = None # ... the task that takes them (web_take)
    self.web_token = ""   # web_start's: it opens the pages only until the first web link has a token of its own
    self.web_base = True
    self.web_links = {}   # web link id -> {"token": its own, "host", "port", "https": its address (Cloudflare, Tailscale)}
    self.phones = None    # the phones signed in (links/phones.py), while the app lets them in
    self.phone_link = ""  # ... the web link that is their way in: no token opens it, each phone is one of its own (phone-3)
    self.web_tickets = {} # the terminal page: a page load's ticket (its cookie) -> (when it was given (0: its websocket
                          # is open), its web link: "" for web_start's token)
    self.web_ui = None    # the web UI's socket (the app's), while one is registered
    self.web_ui_version = "" # ... its NiceGUI's version: the paths of its own code (to anyone; others pass nothing)
    self.web_client = None # (an aiohttp session to it)
    self.web_ui_tickets = {} # the web UI: a browser's ticket (its cookie) -> WebTicket
    self.web_sockets = set() # the web UI's sockets passed on: (the browser's websocket, the web UI's, its WebTicket)
    self.web_requests = set() # requests being passed on to the web UI: (their web link (None: a stranger's), their task)
    self.web_controls = set() # the app's connections for its web commands (web-control)
    self.web_owner = None    # ... the one that started the web view (or took it over): its end stops it
    self.web_lock = asyncio.Lock()
    self.key = secrets.token_urlsafe(18) # the app's, for its web commands (SLURP_HOLDER_KEY in its environment)
    self.info = ""        # what the app says about its web links (for the lock screens)
    self.deliveries = {}  # key -> (file name, bytes, time): downloads for the browser (see deliver)
    self.dirty = False
    self.done = asyncio.Event()
    self.code = None
    self.started = time.time()

  # ---- the app in its pseudo terminal
  def start_app(self):
    master, slave = openpty()
    self.master = master
    self.set_size(self.cols, self.rows)
    env = os.environ | {"SLURP_INNER": "1", "SLURP_HOLDER": self.path, "SLURP_HOLDER_KEY": self.key}
    env.pop("SLURP_HOLDER_SIZE", None)
    self.proc = subprocess.Popen([sys.executable, "-c", CTTY, *slurp_command(*self.args)], stdin=slave,
                                 stdout=slave, stderr=slave, start_new_session=True, env=env, close_fds=True)
    os.close(slave)
    os.set_blocking(master, False)
    asyncio.get_running_loop().add_reader(master, self.from_app)

  def set_size(self, cols, rows):
    import fcntl
    self.cols, self.rows = cols, rows
    fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    self.screen.resize(rows, cols)

  def from_app(self):
    try:
      data = os.read(self.master, 65536)
    except BlockingIOError:
      return
    except OSError:
      data = b""
    if not data:
      asyncio.get_running_loop().remove_reader(self.master)
      return
    self.stream.feed(data)
    for m in KITTY_PUSH.finditer(data):
      self.screen.kitty.append(m.group(1).decode())
    for m in KITTY_POP.finditer(data):
      n = int(m.group(1) or 1)
      del self.screen.kitty[-n:]
    if self.active is not None:
      self.active.send(data)
    self.dirty = True

  def to_app(self, data):
    try:
      os.write(self.master, data)
    except OSError:
      pass

  async def wait_app(self):
    self.code = await asyncio.get_running_loop().run_in_executor(None, self.proc.wait)
    log.info(f"the app ended ({self.code})")
    for view in list(self.views):
      try:
        view.send(b"\x1b[0m")
        view.close(self.code)
      except Exception:
        pass
    async with self.web_lock:
      await self.web_stop()
    self.done.set()

  # ---- views
  def attach(self, view):
    self.views.append(view)
    log.info(f"attached: {view.label} ({view.size_text()})")
    if self.active is None:
      self.activate(view)
    else:
      self.draw_lock(view)
    self.refresh_locks()

  def detach(self, view):
    if view not in self.views:
      return
    self.views.remove(view)
    log.info(f"detached: {view.label}")
    if view is self.active:
      self.active = None
      if self.views: # the most recently attached remaining view takes over by itself
        self.activate(max(self.views, key=lambda v: v.since), note=f"{view.label} went away at {clock(time.time())}")
      else:
        self.announce()
    self.refresh_locks()

  def active_meta(self):
    a = self.active
    return {"type": "active", "kind": a.kind if a else None, "label": a.label if a else "", "port": a.port if a else 0,
            "host": a.host if a else ""}

  def announce(self):
    """Tell the app which kind of view is active (terminal or web: each has its theme)"""
    message = frame(b"M", self.active_meta())
    for writer in list(self.subscribers):
      if writer.is_closing():
        self.subscribers.remove(writer)
      else:
        writer.write(message)

  def activate(self, view, note=""):
    old = self.active
    if old is not None and old is not view:
      old.active = False
      old.note = f"taken over by {view.label} at {clock(time.time())}"
      old.confirm = old.watch = False
      self.draw_lock(old)
    view.active, view.confirm, view.watch = True, False, False
    view.note = note
    view.active_since = time.time()
    self.active = view
    view.send(replay(self.screen, view.width, view.height).encode())
    if (view.width, view.height) != (self.cols, self.rows):
      self.set_size(view.width, view.height) # (the app draws itself again at this size)
    log.info(f"active: {view.label}")
    self.refresh_locks()
    self.announce()

  def resize(self, view, width, height):
    view.width, view.height = view_size(width, height)
    if view is self.active:
      self.set_size(view.width, view.height)
    else:
      self.draw_lock(view)

  def input(self, view, data):
    view.last_seen = time.time()
    if view is self.active:
      view.last_input = time.time()
      self.to_app(data)
      return
    self.lock_input(view, data)

  # ---- the lock screen
  def refresh_locks(self):
    for view in self.views:
      if view is not self.active:
        self.draw_lock(view)

  def draw_lock(self, view):
    now = time.time()
    w, h = view.width, view.height
    view.buttons = []
    out = ["\x1b[?1049h\x1b[?1003l\x1b[?1002l\x1b[?1000h\x1b[?1006h\x1b[?25l\x1b[0m\x1b[2J"]
    if view.watch and not view.confirm:
      out.append(render(self.screen, w, h, top=1))
      bar = " Watching (read only) · Enter: take over · w: stop watching · d: detach "
      if self.active is not None:
        bar = f" Watching {self.active.label} (read only) · Enter: take over · w: stop · d: detach "
      out.append(f"\x1b[1;1H\x1b[0;7;1m{bar[:w].ljust(w)}\x1b[0m")
      view.buttons.append((1, 1, w, "take"))
      view.send("".join(out).encode())
      return
    a = self.active
    lines = [("slurp is in use in another view", "1")]
    if a is None:
      lines.append(("no view is active now", ""))
    else:
      idle = f"idle {ago(now - a.last_input)}" if a.last_input else "no input yet"
      seen = now - a.last_seen
      lines += [(f"by {a.label}", ""),
                (f"since {clock(getattr(a, 'active_since', a.since))} · {idle} · {a.size_text()} · "
                 + ("connected" if seen < 20 else f"no sign of it for {ago(seen)}"), "2")]
    lines.append(("", ""))
    lines.append((f"this view: {view.label}, {view.size_text()}", "2"))
    if view.note:
      lines.append((view.note, "33"))
    if self.info:
      lines.append(("", ""))
      lines += [(line, "2") for line in self.info.splitlines()[:4]]
    lines.append(("", ""))
    if view.confirm:
      lines.append((f"Take over from {a.label if a else 'the other view'}? It is locked then (and can take over back).", "1"))
      buttons = [("[ Yes, take over ]", "yes", " Enter/y"), ("[ No ]", "no", " Esc/n")]
    else:
      buttons = [("[ Take over ]", "take", " Enter"), (f"[ Watch: {'on' if view.watch else 'off'} ]", "watch", " w"),
                 ("[ Detach ]", "detach", " d")]
    art = _logo_lines()
    show_logo = h >= len(lines) + len(art) + 5 and w >= 20
    top = max((h - len(lines) - 2 - (len(art) + 1 if show_logo else 0)) // 2, 1)
    if show_logo: # (the logo above the text, centred: 15 columns)
      for i, line in enumerate(art):
        out.append(f"\x1b[{top + i};{max((w - 15) // 2, 1) + 1}H{line}")
      top += len(art) + 1
    for i, (text, style) in enumerate(lines):
      text = text[:w - 2]
      out.append(f"\x1b[{top + i};{max((w - len(text)) // 2, 1) + 1}H\x1b[0{';' + style if style else ''}m{text}\x1b[0m")
    row = top + len(lines) + 1
    total = sum(len(b) + len(k) + 4 for b, _, k in buttons)
    col = max((w - total) // 2, 1) + 1
    for label, action, keys in buttons:
      out.append(f"\x1b[{row};{col}H\x1b[0;7;1m{label}\x1b[0;2m{keys}\x1b[0m")
      view.buttons.append((row, col, col + len(label) - 1, action))
      col += len(label) + len(keys) + 4
    view.send("".join(out).encode())

  def lock_input(self, view, data):
    actions = []
    for m in re.finditer(rb"\x1b\[<(\d+);(\d+);(\d+)([Mm])", data): # SGR mouse: a press of the left button
      b, x, y, kind = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
      if kind == b"M" and b == 0:
        for row, first, last, action in view.buttons:
          if y == row and first <= x <= last:
            actions.append(action)
    keys = re.sub(rb"\x1b\[<[\d;]+[Mm]", b"", data)
    if keys in (b"\r", b"\n", b"\x1b[13u", b"t", b"y"):
      actions.append("yes" if view.confirm else "take")
    elif keys in (b"\x1b", b"\x1b[27u", b"n"):
      actions.append("no")
    elif keys == b"w":
      actions.append("watch")
    elif keys == b"d":
      actions.append("detach")
    for action in actions[:1]:
      if action == "take":
        view.confirm = True
      elif action == "yes" and view.confirm:
        self.activate(view)
        return
      elif action == "no":
        view.confirm = False
      elif action == "watch":
        view.watch = not view.watch
      elif action == "detach":
        view.send(RESET_TERMINAL.encode())
        view.close(None)
        self.detach(view)
        return
      self.draw_lock(view)

  async def ticker(self):
    """Once a second: the lock screens (idle times), the watching views (when the screen changed); its socket file
    every SOCKET_CHECK seconds"""
    while not self.done.is_set():
      await asyncio.sleep(1)
      if time.monotonic() - self.socket_checked >= SOCKET_CHECK:
        self.socket_checked = time.monotonic()
        try:
          await self.check_socket()
        except Exception: # (the rest of the tick must go on: the links' ends, the tickets, the lock screens)
          log.exception(f"checking the socket {self.path}")
      self.purge_web_tickets()
      await self.end_expired_links()
      dirty, self.dirty = self.dirty, False
      for view in list(self.views):
        if view is not self.active and (not view.watch or dirty or view.confirm):
          self.draw_lock(view)

  # ---- the Unix socket: terminal views and the app's requests
  async def serve_socket(self, reader, writer):
    first = await read_frame(reader)
    if first is None or first[0] != b"M":
      writer.close()
      return
    hello = json.loads(first[1])
    if hello.get("type") == "control":
      reply = await self.control(hello)
      writer.write(frame(b"M", reply))
      await writer.drain()
      writer.close()
      return
    if hello.get("type") == "subscribe": # (the app: told whenever the active view changes)
      self.subscribers.append(writer)
      writer.write(frame(b"M", self.active_meta()))
      while await read_frame(reader) is not None:
        pass
      if writer in self.subscribers:
        self.subscribers.remove(writer)
      return
    if hello.get("type") == "web-control": # (the app's own connection for its web commands, with its key)
      if not secrets.compare_digest(str(hello.get("key", "")).encode(), self.key.encode()):
        writer.write(frame(b"M", {"ok": False, "error": "not the app of this session holder"}))
        await writer.drain()
        writer.close()
        return
      writer.write(frame(b"M", {"ok": True}))
      self.web_controls.add(writer)
      try:
        while (f := await read_frame(reader)) is not None:
          try:
            request = json.loads(f[1]) if f[0] == b"M" else {}
          except ValueError:
            request = {}
          reply = await self.web_command(request, writer)
          writer.write(frame(b"M", {**reply, "id": request.get("id")})) # (the request's id: a late reply is not taken for the next)
          await writer.drain()
      except ConnectionError:
        pass
      finally:
        self.web_controls.discard(writer)
        if self.web_owner is writer: # (the app that has the web view is gone: so is the web view)
          async with self.web_lock:
            await self.web_stop()
        writer.close()
      return
    def send(data):
      if not writer.is_closing():
        writer.write(frame(b"D", data))
    def close(code):
      if not writer.is_closing():
        writer.write(frame(b"M", {"type": "exit", "code": code}))
        writer.close()
    host = hello.get("host") or "?"
    tty = hello.get("tty") or ""
    view = View(self, "terminal", f"the terminal on {host}" + (f" ({tty})" if tty else ""), send, close,
                hello.get("width", 80), hello.get("height", 24))
    self.attach(view)
    try:
      while True:
        f = await read_frame(reader)
        if f is None:
          break
        kind, payload = f
        if kind == b"D":
          self.input(view, payload)
        else:
          meta = json.loads(payload)
          if meta.get("type") == "resize":
            self.resize(view, meta.get("width", view.width), meta.get("height", view.height))
          elif meta.get("type") == "ping":
            view.last_seen = time.time()
    finally:
      self.detach(view)
      if not writer.is_closing():
        writer.close()

  async def control(self, request):
    cmd = request.get("cmd")
    if cmd == "web_start":
      async with self.web_lock:
        port = await self.web_start()
      return {"port": port, "token": self.web_token}
    if cmd == "web_stop":
      if self.web_owner is not None: # (a slurp started in a slurp shell has the holder, not the app's connection)
        return {"error": "the web view belongs to the app of this session holder"}
      async with self.web_lock:
        await self.web_stop()
      return {"ok": True}
    if cmd in WEB_COMMANDS:
      return {"error": "the app sends this over its own connection (web-control)"}
    if cmd == "info":
      self.info = request.get("text", "")
      self.refresh_locks()
      return {"ok": True}
    if cmd == "open_url":
      return self.open_url(str(request.get("url", "")))
    if cmd == "selection": # the text marked in the app: the browser's Ctrl+C copies it (COPY_SCRIPT)
      view = self.active
      if view is None or view.kind != "web" or not getattr(view, "send_text", None):
        return {"ok": False, "error": "the active view is not a browser"}
      view.send_text(json.dumps(["slurp_selection", str(request.get("text", ""))[:SELECTION_LIMIT]]))
      return {"ok": True}
    if cmd == "deliver":
      import base64
      try:
        data = base64.b64decode(request.get("data", ""))
      except ValueError:
        return {"error": "the data is not base64"}
      name = re.sub(r"[^\w.-]", "_", str(request.get("name", "download")))[:80] or "download"
      now = time.time()
      self.deliveries = {k: v for k, v in self.deliveries.items() if now - v[2] < 600}
      key = secrets.token_urlsafe(12)
      self.deliveries[key] = (name, data, now)
      reply = self.open_url(f"/download/{key}", new_tab=True)
      if not reply.get("ok"):
        self.deliveries.pop(key, None)
      return reply
    if cmd == "status":
      now = time.time()
      return {"views": [{"label": v.label, "kind": v.kind, "active": v is self.active, "since": v.since,
                         "idle": now - v.last_input if v.last_input else None} for v in self.views],
              "web": self.web[1] if self.web else None, "since": self.started, "version": __version__}
    return {"error": f"unknown request {cmd!r}"}

  def open_url(self, url, new_tab=None):
    """The active view opens the URL, if it is a browser (a terminal cannot open anything on its computer); a web page
    and a download in a new tab, so the page with slurp stays (a slurp:// link in the same: it opens no page)"""
    if new_tab is None:
      new_tab = url.startswith(("http://", "https://"))
    view = self.active
    if view is None or view.kind != "web" or not getattr(view, "send_text", None):
      return {"ok": False, "error": "the active view is not a browser"}
    if not (url.startswith("slurp:") or url.startswith("/download/") or url.startswith(("http://", "https://"))):
      return {"ok": False, "error": "not a URL the browser opens"}
    view.send_text(json.dumps(["open_url", {"url": url, "new_tab": bool(new_tab)}]))
    return {"ok": True, "view": view.label}

  # ---- the web view: the web UI (the app's, passed on) and the terminal page (textual-serve's, this terminal)
  async def web_start(self):
    if self.web is not None:
      return self.web[1]
    from aiohttp import web, web_fileresponse, web_protocol, WSMsgType
    import jinja2
    import textual_serve
    # (its files are read and written here. sendfile waits for the socket behind the connection's back: one that ends meanwhile (web_room) leaves
    # it waiting for good, and the next connection that gets its number as an open file never works)
    web_fileresponse.NOSENDFILE = True
    web_protocol.MAX_MSG_QUEUE_SIZE = 2 # requests of a connection that wait for the one before them (1 MB each at most: no browser or proxy sends them so)
    serve_dir = os.path.dirname(textual_serve.__file__)
    templates = jinja2.Environment(loader=jinja2.FileSystemLoader(os.path.join(serve_dir, "templates")), autoescape=True)
    self.web_token = secrets.token_urlsafe(18)
    self.web_tickets, self.web_links, self.web_base, self.web_ui_tickets, self.web_open = {}, {}, True, {}, {}

    def ticket_of(request, open_):
      """The terminal page's ticket and its web link, if it is valid: unused (open_ False: for its websocket, within a
      minute of the page load) or in use by an open websocket (open_ True: downloads), of a link that has not ended.
      The token itself is never a cookie: a page needs the URL with the token every time, and what a browser kept
      from an earlier visit opens nothing."""
      ticket = request.cookies.get("slurp_view", "").encode(errors="surrogateescape") # (bytes that are no text)
      found = next(((t, v) for t, v in self.web_tickets.items() if secrets.compare_digest(t.encode(), ticket)), None) if ticket else None
      if found is None or not self.link_open(found[1][1]):
        return None, None
      (t, (given, link)) = found
      return (t, link) if (given == 0 if open_ else given and time.time() - given < 60) else (None, None)

    async def terminal_page(request):
      link = self.token_link(request.query.get("token", ""))
      if link is None:
        return web.Response(status=403, text=WEB_DENIED)
      now = time.time()
      for t, (given, _) in list(self.web_tickets.items()):
        if given and now - given >= 60:
          del self.web_tickets[t] # (pages that never opened their websocket)
      ticket = secrets.token_urlsafe(18)
      self.web_tickets[ticket] = (now, link)
      host = request.host
      secure = request.headers.get("X-Forwarded-Proto") == "https" # (through Cloudflare: the browser has HTTPS)
      try:
        font_size = int(request.query.get("fontsize", "16") or 16)
      except ValueError: # (not a number: the usual size, not an error page)
        font_size = 16
      page = templates.get_template("app_index.html").render(
        font_size=font_size, app_websocket_url=f"{'wss' if secure else 'ws'}://{host}/ws",
        config={"static": {"url": f"{'https' if secure else 'http'}://{host}/static/"}}, application={"name": "slurp"}, ping_url="")
      page = own_fonts(page)
      page = page.replace("<head>", "<head>" + COPY_SCRIPT + LINK_BANNER + _page_brand() + ICON_FONT_HEAD, 1)
      page = re.sub(r'(<div class="intro">\s*)<svg.*?</svg>\s*<div>[^<]*</div>', lambda m: m[1] + _intro_brand(), page, count=1, flags=re.S)
      response = web.Response(text=page, content_type="text/html")
      response.set_cookie("slurp_view", ticket, httponly=True, samesite="Strict", secure=secure)
      response.del_cookie("slurp_token") # (of an older slurp)
      response.headers["Cache-Control"] = "no-store"
      return response

    async def index(request):
      """/: the web UI, while the app has registered it; else the terminal page"""
      if self.web_client is not None:
        return await self.web_ui_page(request)
      if "token" not in request.query and self.phones_host(request): # (never the terminal page; it asks again)
        return web.Response(status=503, text="slurp: the web UI does not answer", headers={"Cache-Control": "no-store"})
      if request.headers.get("NiceGUI-Check"): # (a page of the web UI asks, which is not there now: it asks again)
        if self.token_link(request.query.get("token", "")) is None:
          return web.Response(status=403, text=WEB_DENIED, headers={"Cache-Control": "no-store"})
        return web.Response(status=503, headers={"Cache-Control": "no-store"})
      return await terminal_page(request)

    async def websocket(request):
      ticket, link = ticket_of(request, False)
      if ticket is None:
        return web.Response(status=403)
      if request.headers.get("Origin") and not self.same_origin(request): # (a page of another address: another port of
        return web.Response(status=403)                                   # localhost carries the page's cookie too)
      ws = web.WebSocketResponse(heartbeat=15)
      if not ws.can_prepare(request).ok: # (not a websocket: its ticket stays unused, it opens no download)
        return web.Response(status=400)
      try:
        width, height = int(request.query.get("width", "100") or 100), int(request.query.get("height", "30") or 30)
      except ValueError: # (not a size: before its ticket is taken, which would stay so, opening downloads)
        return web.Response(status=400)
      self.web_tickets[ticket] = (0, link) # (used: one websocket per page load; a page that closed reloads, with the token)
      await ws.prepare(request)
      queue = asyncio.Queue()
      def send(data):
        queue.put_nowait(data)
      def close(code):
        queue.put_nowait(None)
      async def writer():
        while True:
          data = await queue.get()
          if data is None:
            await ws.close()
            return
          try:
            if isinstance(data, str):
              await ws.send_str(data)
            else:
              await ws.send_bytes(data)
          except Exception:
            return
      task = asyncio.create_task(writer())
      agent = request.headers.get("User-Agent", "")
      browser = next((b for b in ("Firefox", "Edg", "Chrome", "Safari") if b in agent), "a browser").replace("Edg", "Edge")
      remote = re.sub(r"[^0-9A-Fa-f.:]", "", request.headers.get("Cf-Connecting-Ip", ""))[:45] # (via Cloudflare: from where)
      tailnet = request.host if not remote and self.link_host(request.host) else "" # (a Tailscale link's address)
      who = re.sub(r"[^\w.@+-]", "", request.headers.get("Tailscale-User-Login", ""))[:80] # (its user, as Tailscale says: shown only)
      via = f", via Cloudflare from {remote}" if remote else ", via Tailscale" + (f" from {who}" if who else "") if tailnet else ""
      view = View(self, "web", f"{browser} (web{via})", send, close, width, height)
      view.send_text = send # (a str is sent as a text message: ["open_url", ...])
      view.link = link      # (the web link it came through: it ends with it)
      peer = request.transport.get_extra_info("peername") if request.transport else None
      view.port = peer[1] if peer else 0
      view.host = host_name(request.host) if remote or tailnet else "" # (a web link's own address: it names the link)
      self.attach(view)
      try:
        async for message in ws:
          if message.type != WSMsgType.TEXT:
            continue
          try:
            envelope = json.loads(message.data)
          except ValueError:
            continue
          kind = envelope[0] if envelope else None
          if kind == "stdin":
            self.input(view, envelope[1].encode())
          elif kind == "resize":
            self.resize(view, int(envelope[1].get("width", 80)), int(envelope[1].get("height", 24)))
          elif kind == "ping":
            view.last_seen = time.time()
            await ws.send_str(json.dumps(["pong", envelope[1]]))
      finally:
        self.detach(view)
        task.cancel()
        self.web_tickets.pop(ticket, None)
      return ws

    async def download(request):
      if ticket_of(request, True)[0] is None:
        return web.Response(status=403)
      item = self.deliveries.get(request.match_info["key"])
      if item is None or time.time() - item[2] > 600:
        return web.Response(status=404, text="slurp: this download is gone (they last 10 minutes): ask for it again")
      name, data, _ = item
      return web.Response(body=data, content_type="application/octet-stream",
                          headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})

    async def icon_font(request):
      return web.FileResponse(icon_font_path(), headers={"Content-Type": "font/ttf", "Cache-Control": "max-age=86400"})

    text_font = {name: "text/css" if name.endswith(".css") else "font/woff2" for name in os.listdir(TEXT_FONT_DIR)
                 if name.endswith((".css", ".woff2"))}
    async def text_font_file(request):
      """The terminal page's font (its files only: the same for everyone, as /static)"""
      name = request.match_info["name"]
      if name not in text_font:
        return web.Response(status=404)
      return web.FileResponse(os.path.join(TEXT_FONT_DIR, name), headers={"Content-Type": text_font[name], "Cache-Control": "max-age=86400"})

    favicon_ico = []
    async def favicon(request):
      if not favicon_ico:
        favicon_ico.append(logo.ico(sizes=(16, 32, 48)))
      return web.Response(body=favicon_ico[0], content_type="image/x-icon", headers={"Cache-Control": "max-age=86400"})

    def heard(connection, link, runs):
      """The connection was heard of now: a request came over it, by this web link (None: a stranger's), which runs or has ended (web_room)"""
      self.web_open.pop(connection, None)
      self.web_open[connection] = (link, runs, time.monotonic()) # (the last one now)

    @web.middleware
    async def guard(request, handler):
      """Only requests for this slurp's own addresses: else a page of another site, whose name was pointed at
      127.0.0.1 after it loaded (DNS rebinding), reaches a web link's tunnel in the user's browser"""
      connection = request.transport
      heard(connection, None, True) # (a proxy's connection was maybe somebody else's before)
      if not request.raw_path.startswith("/"):
        return web.Response(status=400)
      if request.headers.get("Tailscale-Funnel-Request"): # (Tailscale says so: from the internet, whatever address it names)
        return web.Response(status=421, text="slurp: not from the internet")
      if not self.allowed_host(request.headers.get("Host", "")):
        if self.phones is not None and not self.web_links[self.phone_link]["host"]:
          # (slurp has just started, and its phones' address is served before it is said here: a page left open there asks
          # again after a 503; NiceGUI's takes a 421 for the end)
          return web.Response(status=503, text="slurp: not for this address yet", headers={"Cache-Control": "no-store"})
        return web.Response(status=421, text="slurp: not for this address")
      link = next((l for t, l in (ticket_of(request, False), ticket_of(request, True)) if t is not None), self.link_of(request))
      heard(connection, link, True)
      try:
        return await handler(request)
      except OSError as e:
        if e.errno != errno.ENAMETOOLONG: # (longer than any file's name)
          raise
        return web.Response(status=404)
      except web.HTTPException as e: # (aiohttp's own: nothing at this path, not by this method)
        e.__traceback__ = None # (by it the request, with up to 1 MB of headers, would stay in memory until Python looks for what only keeps itself)
        return web.Response(status=e.status, text=e.text, headers={k: v for k, v in e.headers.items() if k == "Allow"})
      finally:
        heard(connection, link, False)

    app = web.Application(middlewares=[guard])
    app.add_routes([web.get("/", index), web.get("/terminal", terminal_page), web.get("/ws", websocket),
                    web.get("/download/{key}", download), web.get("/slurp-icons.ttf", icon_font),
                    web.get("/fonts/{name}", text_font_file), web.get("/phone", self.phone_page),
                    web.post("/phone/in", self.phone_in), web.post("/phone/wait", self.phone_wait),
                    web.get(f"/{{name:{phoneapp.NAME}}}", self.phone_app),
                    web.get("/favicon.ico", favicon), web.static("/static", os.path.join(serve_dir, "static"))])
    app.router.add_route("*", "/_nicegui_ws/{tail:.*}", self.web_ui_socket)
    app.router.add_route("*", "/_nicegui/{tail:.*}", self.web_ui_files)
    # (a body is passed on as it came: unpacked here, one that is not what it says it is was an error with a traceback in the log)
    runner = web.AppRunner(app, access_log=None, logger=web_log, shutdown_timeout=2, keepalive_timeout=WEB_IDLE, auto_decompress=False)
    await runner.setup()
    sock = socket.create_server(("127.0.0.1", 0), backlog=128)
    sock.setblocking(False)
    port = sock.getsockname()[1]
    self.web = (runner, port)
    self.web_taker = asyncio.create_task(self.web_take(sock, runner.server))
    log.info(f"web view on 127.0.0.1:{port}")
    return port

  async def web_take(self, sock, server):
    """Takes the connections at the web view's port, one at a time, as many as there are places (web_places): anyone who reaches it can open
    any number and say nothing. (Not asyncio's own server: with no open file left it says so in the log a hundred times, twice as often each
    second, on a whole core.)"""
    loop, most, said = asyncio.get_running_loop(), web_places(), 0.0
    try:
      while True:
        try:
          connection, _ = await loop.sock_accept(sock)
        except ConnectionAbortedError: # (gone again)
          continue
        except OSError as e: # (no open file left)
          if not said or time.monotonic() - said > 600:
            said = time.monotonic()
            log.warning(f"the web view takes no connection for now: {e}")
          gone = [self.web_room(len(self.web_open)) for _ in range(2)] # (they leave the new one its files: it needs two)
          await asyncio.sleep(0.01 if any(gone) else 1)
          continue
        try:
          while not self.web_room(most): # (it waits, and those after it in the socket's own queue)
            await asyncio.sleep(0.01)
          transport, _ = await loop.connect_accepted_socket(server, connection)
          self.web_open.setdefault(transport, (None, False, time.monotonic()))
        except OSError: # (gone again)
          connection.close()
        except BaseException:
          connection.close()
          raise
    finally:
      sock.close()

  def web_room(self, most):
    """A place for one more connection at the web view's port -> whether there is one. Where all are taken, the stranger's goes (no token, ticket
    or phone's key came over it) that is silent for the longest; else one of those signed in that only waits for its next request; never one
    that does something for them (a page's socket, a download)."""
    self.web_open = {t: v for t, v in self.web_open.items() if t is not None and t.get_extra_info("socket").fileno() >= 0} # (those not closed)
    if len(self.web_open) < most:
      return True
    strangers = [(t, heard) for t, (link, _, heard) in self.web_open.items() if link is None or not self.link_open(link)]
    # (a new one may be of somebody signed in, its request on its way: it has a second, unless there are too many of them)
    if strangers and (2 * len(strangers) >= most or time.monotonic() - strangers[0][1] > 1):
      away = strangers[0][0]
    else:
      away = next((t for t, (link, runs, _) in self.web_open.items() if link is not None and not runs and not t.get_write_buffer_size()), None)
    if away is not None:
      away.abort() # (not close: that waits for one who does not read)
      del self.web_open[away]
    return away is not None

  async def web_stop(self):
    if self.web is None:
      return
    runner, port = self.web
    self.web = None
    self.web_tickets, self.web_token = {}, "" # (also while the runner ends: nothing opens any more)
    await self.web_ui_set(None)
    self.web_links, self.web_base, self.web_ui_tickets, self.web_owner = {}, True, {}, None
    if self.phones is not None:
      self.phones.close()
    self.phones, self.phone_link = None, ""
    for view in [v for v in self.views if v.kind == "web"]:
      view.close(None)
      self.detach(view)
    self.web_taker.cancel()
    await asyncio.gather(self.web_taker, return_exceptions=True)
    await runner.cleanup()
    log.info(f"web view on port {port} stopped")

  async def web_command(self, request, channel=None):
    """A web command of the app (over its web-control connection, channel)"""
    cmd = request.get("cmd")
    async with self.web_lock:
      if cmd == "web_start":
        port = await self.web_start()
        self.web_owner = channel # (the app's own web view: only it stops it, its end does too)
        return {"port": port, "token": self.web_token}
      if cmd == "web_stop":
        await self.web_stop()
        return {"ok": True}
      if self.web is None:
        return {"error": "the web view does not run"}
      if self.web_owner is None: # (started another way, e.g. by an older slurp's request: now the app's)
        self.web_owner = channel
      if cmd == "web_app": # the web UI's socket, or none; its NiceGUI's version
        path = request.get("socket") or None
        if path is not None and not private_socket(path):
          return {"error": "not a socket of this user in a private directory"}
        await self.web_ui_set(path)
        self.web_ui_version = str(request.get("version") or "") if path else ""
        return {"ok": True}
      if cmd == "web_link": # a web link's own token (made the first time), its end, its address (Cloudflare,
        link = str(request.get("link") or "")                   # Tailscale; "https": false: one of plain HTTP)
        if not link:
          return {"error": "which link?"}
        if request.get("change") and link not in self.web_links: # (it ended meanwhile: else it would be one again, for good)
          return {"error": "this web link ended"}
        if request.get("phones"): # (the phones' way in: no token opens it)
          why = await self.phones_start(link)
          if why:
            return {"error": why}
        entry = self.web_links.setdefault(link, {"token": secrets.token_urlsafe(18), "host": "", "expires": None, "https": True})
        if request.get("host"):
          entry["host"] = host_name(str(request["host"]))
          entry["https"] = request.get("https", True) is not False
          entry["port"] = int(request.get("port") or 0) # (0: not said, any)
        if "expires" in request:
          entry["expires"] = float(request["expires"]) if request["expires"] else None
        if self.web_base: # (from now on only the links' own tokens open the pages: what came with web_start's ends)
          self.web_base = False
          await self.web_end_of("")
        return {"token": entry["token"]}
      if cmd == "web_unlink":
        await self.web_unlink(str(request.get("link") or ""))
        return {"ok": True}
      if cmd in WEB_COMMANDS: # (web_phone…)
        return await self.phone_command(cmd, request)
    return {"error": f"unknown request {cmd!r}"}

  async def web_unlink(self, link):
    """A web link ended: its token opens nothing any more, and what came through it ends"""
    if self.web_links.pop(link, None) is None:
      return
    log.info(f"web link {link} ended")
    if link == self.phone_link: # (the phones stay signed in, for the next time)
      ended, self.phones, self.phone_link = self.phones, None, ""
      for p in ended.listed():
        await self.web_end_of(f"{PHONE}{p['id']}")
      ended.close()
    elif self.phones is not None:
      self.phones.no_codes_of(link)
    await self.web_end_of(link)

  # ---- the phones signed in (links/phones.py)
  async def phones_start(self, link):
    """The phones are let in, through this web link -> "" or why not"""
    if self.phone_link and self.phone_link != link:
      await self.web_unlink(self.phone_link)
    if self.phones is None:
      await asyncio.to_thread(phones.machine) # (a Mac is asked for its id)
      try:
        self.phones = phones.Phones()
      except OSError as e:
        return str(e)
    self.phone_link = link
    self.web_links.setdefault(link, {"token": "", "host": "", "expires": None, "https": True})
    return ""

  async def phone_command(self, cmd, request):
    """What the app asks of the phones (its dialog Open on a phone); by: the web link of the page that asks"""
    if self.phones is None:
      return {"error": "no phone is let in"}
    if cmd == "web_phones": # (view: the web link of the terminal page that is the active view: who types in slurp's terminal)
      code = request.get("code")
      for phone in filter(None, [self.phones.phone(phone_id(t.link)) for *_, t in self.web_sockets]): # (a page may stay open for days)
        self.phones.seen(phone)
      return {"phones": self.phones.listed(), "waiting": self.phones.waiting(), "view": getattr(self.active, "link", None),
              **({"code": self.phones.code_state(str(code))} if code else {})}
    by, pid = request.get("by"), request.get("phone")
    if by and not self.link_open(by):
      return {"error": "this phone was removed" if phone_id(by) is not None else "this web link ended"}
    if cmd == "web_phone_code":
      return self.phones.new_code(by)
    if cmd == "web_phone_number":
      try:
        phone = self.phones.let_in(request.get("number", ""), tuple(request.get("came") or ()))
      except (phones.Refused, OSError) as e:
        return {"error": str(e)}
      log.info(f"phone {phone['id']} signed in")
      return {"phone": phone["id"], "name": phone["name"]} # (not "id": the app's channel has its own)
    if not isinstance(pid, int):
      return {"error": "which phone?"}
    if cmd == "web_phone_cut":
      await self.web_end_of(f"{PHONE}{pid}")
      return {"ok": True}
    # web_phone_remove: its key is gone at once; its pages say so, then the app has them cut (web_phone_cut), else this does
    asyncio.get_running_loop().call_later(PHONE_CUT, lambda: asyncio.ensure_future(self.web_end_of(f"{PHONE}{pid}")))
    try:
      name = self.phones.remove(pid)
    except OSError as e:
      return {"error": str(e)}
    log.info(f"phone {pid} removed")
    return {"name": name} if name else {"error": "it is signed out already"}

  def phones_host(self, request):
    """The request is for the phones' address: its name and its port, over HTTPS (a web link may have another port of the
    name, or plain HTTP there: nothing of the phones' is there, no key is taken nor given out)"""
    entry, host = self.web_links.get(self.phone_link) if self.phones is not None else None, request.headers.get("Host", "")
    return bool(entry and entry["host"] and entry["https"]) and host_name(host) == entry["host"] and host_port(host, True) == str(entry.get("port") or 443)

  def phone_of(self, request):
    """(at the phones' address) (the phone signed in that asks, its key), (None, "")"""
    return next(((p, key) for key in cookie_values(request, PHONE_COOKIE) if (p := self.phones.who(key))), (None, ""))

  @staticmethod
  def keep_phone(response, key):
    response.set_cookie(PHONE_COOKIE, key, httponly=True, samesite="Strict", secure=True, path="/", max_age=phones.COOKIE_FOR)

  async def phone_page(self, request):
    """/phone: how a phone is let in (links/phonepage.py)"""
    from aiohttp import web
    from .phonepage import PAGE
    if not self.phones_host(request):
      return web.Response(status=404)
    return web.Response(text=PAGE, content_type="text/html", headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                                                                      "X-Frame-Options": "DENY", "Content-Security-Policy": "frame-ancestors 'none'"})

  async def phone_app(self, request):
    """What makes an app of it (links/phoneapp.py)"""
    from aiohttp import web
    if not self.phones_host(request):
      return web.Response(status=404)
    body, kind = phoneapp.served(request.match_info["name"])
    return web.Response(body=body, content_type=kind, headers={"Cache-Control": "no-cache"})

  async def phone_asks(self, request):
    """What a phone that is not signed in sent (JSON); None: not from the page of this very address (a page at another port
    of the machine's name, or on another machine of the tailnet, is of the same site: its cookies come along), or no such thing"""
    from aiohttp import web
    if (not self.phones_host(request) or not self.same_origin(request) or request.content_type != "application/json"
        or "Content-Encoding" in request.headers): # (the page compresses nothing)
      return None
    body = b""
    try:
      async with asyncio.timeout(PHONE_BODY_FOR):
        async for chunk in request.content.iter_any():
          body += chunk
          if len(body) > PHONE_BODY_MAX:
            return None
      data = json.loads(body)
    except (ValueError, RecursionError, OSError, web.RequestPayloadError): # (no JSON; it broke off, or does not come)
      return None
    return data if isinstance(data, dict) and not any(isinstance(v, (dict, list)) for v in data.values()) else None

  async def phone_in(self, request):
    """A phone asks for a number (phones.ask_in)"""
    data = await self.phone_asks(request) if not other_users(request) else None
    if data is None or self.phones is None: # (none let in any more, while its body came)
      return self.phone_answer({"error": "not for this address"}, 403)
    _, had = self.phone_of(request)
    if had and "code" not in data: # (signed in: it came by a link on another site, for which a browser keeps the cookie back)
      return self.phone_answer({"state": "in"})
    try:
      return self.phone_answer(self.phones.ask_in(str(data["code"]) if "code" in data else None, request.headers.get("User-Agent", ""), had or None,
                                                  data.get("touch") is True, data.get("icon") is True,
                                                  request.headers.get("X-Forwarded-For", ""))) # (as Tailscale says it: the device)
    except phones.Refused as e:
      return self.phone_answer({"error": str(e)}, 400)

  async def phone_wait(self, request):
    """A phone asks whether its number was typed: then this has its key"""
    data = await self.phone_asks(request)
    if data is None or self.phones is None:
      return self.phone_answer({"error": "not for this address"}, 403)
    state, key = self.phones.fetch(str(data.get("secret") or ""))
    response = self.phone_answer({"state": state})
    if key:
      self.keep_phone(response, key)
    return response

  @staticmethod
  def phone_answer(data, status=200):
    from aiohttp import web
    return web.json_response(data, status=status, headers={"Cache-Control": "no-store"})

  async def web_end_of(self, link):
    """What came in with a web link's token ends: the terminal page's views, the web UI's tickets, sockets and the
    requests being passed on"""
    for t, (_, l) in list(self.web_tickets.items()):
      if l == link:
        del self.web_tickets[t]
    for view in [v for v in self.views if v.kind == "web" and getattr(v, "link", None) == link]:
      view.close(None)
      self.detach(view)
    for value, t in list(self.web_ui_tickets.items()):
      if t.link == link:
        del self.web_ui_tickets[value]
    for l, task in list(self.web_requests):
      if l == link:
        task.cancel()
    await asyncio.gather(*(self.close_web_socket(r) for r in list(self.web_sockets) if r[2].link == link))

  async def end_expired_links(self):
    """(each second) A web link whose end passed WEB_EXPIRY_GRACE ago ends here too: the app ends it at its end (its
    pages say so first), but not while its loop is stuck"""
    now = time.time()
    for link in [l for l, e in self.web_links.items() if e["expires"] and now > e["expires"] + WEB_EXPIRY_GRACE]:
      async with self.web_lock:
        await self.web_unlink(link)

  async def web_ui_set(self, path):
    """The web UI's socket (the app's NiceGUI), or none: what went to the old one ends"""
    if path == self.web_ui and (path is None) == (self.web_client is None):
      return # (W again: the same web UI, its pages go on)
    await asyncio.gather(*(self.close_web_socket(r) for r in list(self.web_sockets)))
    if self.web_client is not None:
      await self.web_client.close()
      for _, task in list(self.web_requests): # (one whose browser does not read it would go on)
        task.cancel()
    self.web_ui = self.web_client = None
    if path:
      import aiohttp
      # (a new connection for each request: nothing of one browser's goes over another's; as many as there are places at the web view's port:
      # each page's socket keeps one, and those of aiohttp's 100 would be all)
      self.web_client = aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=path, force_close=True, limit=0),
                                              auto_decompress=False, cookie_jar=aiohttp.DummyCookieJar(),
                                              timeout=aiohttp.ClientTimeout(total=None, sock_connect=5))
      self.web_ui = path
    log.info(f"web UI: {path or 'none'}")

  async def close_web_socket(self, record):
    for ws in record[:2]:
      try:
        await asyncio.wait_for(ws.close(), 2)
      except Exception:
        pass

  # ---- who may come in: tokens, tickets, addresses
  def token_link(self, token):
    """The web link whose token it is ("" for web_start's, while it opens the pages), None if none"""
    if not token:
      return None
    given = token.encode()
    for link, entry in self.web_links.items():
      if entry["token"] and secrets.compare_digest(given, entry["token"].encode()): # (the phones' way in has none)
        return link
    if self.web_base and self.web_token and secrets.compare_digest(given, self.web_token.encode()):
      return ""
    return None

  def link_open(self, link):
    if (pid := phone_id(link)) is not None:
      return self.phones is not None and self.phones.there(pid)
    return link in self.web_links or link == "" and self.web_base

  def link_host(self, host, https=None):
    """The address a browser asked for is a web link's own (Cloudflare's, Tailscale's: one of this slurp's, the app
    named it); https: True/False, only one of HTTPS / plain HTTP, at the link's port: the machine's name in the tailnet
    may have both (a link by the name, another by the tailnet address)"""
    name, port = host_name(host), host_port(host, https)
    def asked(entry):
      return entry["host"] == name and (https is None or entry.get("https", True) == https and str(entry.get("port") or port) == port)
    return bool(name) and any(map(asked, self.web_links.values()))

  def cloudflare_host(self, host):
    """The address a browser asked for is an HTTPS address of a web link (Cloudflare's, Tailscale's)"""
    return self.link_host(host, https=True)

  def allowed_host(self, host):
    """The address a browser asked for (its Host header) is one of this slurp's: localhost or an IP address (any
    port: a tunnel's local end), or the address of one of its web links (Cloudflare's, Tailscale's)"""
    name = host_name(host)
    if name == "localhost":
      return True
    try:
      ipaddress.ip_address(name)
      return True
    except ValueError:
      return self.link_host(host)

  def https(self, request):
    """The browser has HTTPS: through Cloudflare (one of its links' addresses, or as cloudflared says)"""
    return request.headers.get("X-Forwarded-Proto") == "https" or self.cloudflare_host(request.headers.get("Host", ""))

  def same_origin(self, request):
    """The request comes from a page of this very address (scheme, host and port): its Origin, set by the browser"""
    origin = request.headers.get("Origin", "").strip().lower()
    scheme = "https" if self.https(request) else "http"
    return bool(origin) and origin == f"{scheme}://{request.headers.get('Host', '').strip().lower()}"

  def web_cookie(self, request):
    """The name of a browser's web ticket: one per port of the address it asked for (two slurps on two local ports, two
    links at the machine's name in the tailnet do not take each other's: cookies do not tell ports apart),
    __Host-slurp_web… under HTTPS (without a port at its own, 443: Cloudflare, a Tailscale Service)"""
    https = self.https(request)
    name, port = "__Host-slurp_web" if https else "slurp_web", host_port(request.headers.get("Host", ""), https)
    return f"{name}_{port}" if port.isdigit() and not (https and port == "443") else name

  def web_ticket(self, request, link=None):
    """The browser's live web ticket (of that web link), None if it has none. Every value of its cookie counts: a page
    on another port of the same host can add a cookie of that name, it cannot take the browser's away."""
    now = time.monotonic()
    for value in cookie_values(request, self.web_cookie(request)):
      t = self.web_ui_tickets.get(value)
      if t is not None and t.live(now) and self.link_open(t.link) and (link is None or t.link == link):
        return t
    return None

  def link_of(self, request):
    """The web link by which the request came: its token, its browser's ticket, or a phone's key; None: a stranger's"""
    link = self.token_link(request.query.get("token", ""))
    if link is None and (ticket := self.web_ticket(request)) is not None:
      link = ticket.link
    if link is None and self.phones_host(request) and (phone := self.phone_of(request)[0]) is not None:
      link = f"{PHONE}{phone['id']}"
    return link

  def purge_web_tickets(self):
    now = time.monotonic()
    for value, t in list(self.web_ui_tickets.items()):
      if not (t.live(now) and self.link_open(t.link)):
        del self.web_ui_tickets[value]

  # ---- the web UI, passed on
  async def web_ui_page(self, request):
    """The web UI's page (/), or its check of it: the URL's token every time (a phone signed in, at the phones' address:
    its key), then the browser's ticket for that link (kept across its tabs and reloads)"""
    from aiohttp import web
    link, key = self.token_link(request.query.get("token", "")), ""
    if link is None and "token" not in request.query and self.phones_host(request):
      phone, key = self.phone_of(request)
      if phone is None: # (not signed in, or removed: how to be let in; a page left open hears that it is signed out)
        if request.headers.get("NiceGUI-Check"):
          return web.Response(status=403, text=WEB_DENIED, headers={"Cache-Control": "no-store"})
        return web.Response(status=303, headers={"Location": "/phone", "Cache-Control": "no-store"})
      link = f"{PHONE}{phone['id']}"
    if link is None:
      return web.Response(status=403, text=WEB_DENIED, headers={"Cache-Control": "no-store"})
    if request.headers.get("NiceGUI-Check"): # the page asks whether it is still there (its socket failed)
      if not await self.web_ui_answers():
        return web.Response(status=503, headers={"Cache-Control": "no-store"}) # (it asks again later)
      presented = cookie_values(request, self.web_cookie(request))
      if self.web_ticket(request, link) is None and (presented or key):
        # (its ticket ended, or is one of the holder before this one: so did its page in the web UI: load it anew, the
        # URL's token is good, or a phone's key. Without any cookie the browser keeps none for this address: loading again
        # would only repeat)
        return web.Response(status=303, headers={"Location": request.path_qs, "Cache-Control": "no-store"})
      return web.Response(status=204, headers={"Cache-Control": "no-store"})
    if request.method != "GET":
      return web.Response(status=405)
    self.purge_web_tickets()
    ticket = self.web_ticket(request, link)
    if ticket is None:
      if len(self.web_ui_tickets) >= WEB_TICKETS_MAX: # (a flood of page loads: the oldest without a socket go)
        idle = sorted((t for t in self.web_ui_tickets.values() if not t.sockets), key=lambda t: t.issued)
        for t in idle[:len(self.web_ui_tickets) - WEB_TICKETS_MAX + 1]:
          del self.web_ui_tickets[t.value]
      ticket = WebTicket(link)
      self.web_ui_tickets[ticket.value] = ticket
    ticket.issued, ticket.socket_seen = time.monotonic(), False # (its page's socket is to come)
    secure = self.https(request)
    if key:
      self.phones.seen(phone)
    def page(response):
      if key: # (anew: the browser keeps it 400 days from now)
        self.keep_phone(response, key)
      response.set_cookie(self.web_cookie(request), ticket.value, httponly=True, samesite="Strict", secure=secure, path="/")
      response.headers["Cache-Control"] = "no-store"
      response.headers["Referrer-Policy"] = "no-referrer"
      response.headers["X-Frame-Options"] = "DENY"
      response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    return await self.web_ui_pass(request, link, page)

  async def web_ui_answers(self):
    """The web UI's socket takes connections"""
    if self.web_ui is None or not private_socket(self.web_ui):
      return False
    try:
      _, writer = await asyncio.wait_for(asyncio.open_unix_connection(self.web_ui), 2)
      writer.close()
      return True
    except (OSError, asyncio.TimeoutError):
      return False

  async def web_ui_files(self, request):
    """The web UI's files: its own code to anyone who reaches the holder (the same for everyone; WEB_STRANGERS at a time: who does not read
    what comes holds one for good), the rest only with a live ticket (uploads also only from its page; a download GET only)"""
    from aiohttp import web
    if self.web_client is None:
      return web.Response(status=404)
    path = request.path
    if "/../" in path or "/./" in path or "//" in path or "\\" in path or path.endswith(("/..", "/.")):
      return web.Response(status=404)
    code, ticket = NG_CODE.fullmatch(path), self.web_ticket(request)
    if request.method in ("GET", "HEAD") and code:
      if code.group(1) != self.web_ui_version: # (another version: NiceGUI would make a page for its 404, for anyone)
        return web.Response(status=404)
      if ticket is None and sum(link is None for link, _ in self.web_requests) >= WEB_STRANGERS:
        return web.Response(status=429)
      # (a page that is loading as its web link ends gets all of it: without, it stayed white and did not say so)
      return await self.web_ui_pass(request, WEB_CODE if ticket else None)
    if ticket is None:
      return web.Response(status=403, text=WEB_DENIED)
    if (request.method in ("GET", "HEAD") and NG_DATA.fullmatch(path)
        or request.method == "POST" and NG_UPLOAD.fullmatch(path) and self.same_origin(request)):
      return await self.web_ui_pass(request, ticket.link)
    if request.method == "GET" and NG_DOWNLOAD.fullmatch(path):
      return await self.web_ui_pass(request, ticket.link, length=True)
    return web.Response(status=403, text=WEB_DENIED)

  async def web_ui_socket(self, request):
    """The web UI page's socket: socket.io over a websocket only, from its page's own address, with a live ticket;
    then relayed both ways until one side closes"""
    from aiohttp import web, WSMsgType
    import aiohttp
    if self.web_client is None:
      return web.Response(status=503)
    query = request.rel_url.query
    if (request.path != NG_SOCKET or request.method != "GET" or request.headers.get("Upgrade", "").lower() != "websocket"
        or query.getall("transport", []) != ["websocket"] or query.getall("EIO", []) != ["4"] or not self.same_origin(request)):
      return web.Response(status=403, text=WEB_DENIED)
    ticket = self.web_ticket(request)
    if ticket is None:
      return web.Response(status=403, text=WEB_DENIED)
    if not private_socket(self.web_ui): # (checked at each connection: the socket file of this user, in its directory)
      return web.Response(status=503)
    client = self.web_client
    try:
      up = await client.ws_connect(self.web_ui_url(request), headers=self.web_ui_headers(request, ticket.link, self.https(request), True),
                                   max_msg_size=0, autoclose=False, autoping=True)
    except aiohttp.WSServerHandshakeError as e:
      return web.Response(status=e.status if 400 <= e.status < 600 else 503)
    except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
      return web.Response(status=503)
    down = web.WebSocketResponse(max_msg_size=WEB_MESSAGE_MAX, autoclose=False, autoping=True)
    try:
      await down.prepare(request)
    except Exception:
      await up.close()
      raise
    if self.web_ui_tickets.get(ticket.value) is not ticket or not self.link_open(ticket.link) or self.web_client is not client:
      await self.close_web_socket((down, up, ticket)) # (its link ended, or the web UI changed, while it connected)
      return down
    record = (down, up, ticket) # (no await from the check above to here: an end of its link now finds it)
    ticket.sockets += 1
    ticket.socket_seen = True
    self.web_sockets.add(record)
    async def relay(source, target):
      async for message in source:
        if message.type == WSMsgType.TEXT:
          await target.send_str(message.data)
        elif message.type == WSMsgType.BINARY:
          await target.send_bytes(message.data)
        else:
          break
    tasks = [asyncio.ensure_future(relay(down, up)), asyncio.ensure_future(relay(up, down))]
    try:
      await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
      for t in tasks:
        t.cancel()
      await asyncio.gather(*tasks, return_exceptions=True) # (they read no more: the websockets can close)
      self.web_sockets.discard(record)
      ticket.sockets -= 1
      if not ticket.sockets:
        ticket.closed = time.monotonic()
      await self.close_web_socket(record)
    return down

  @staticmethod
  def web_ui_url(request):
    """The request's address at the web UI: the same path, its query without the token"""
    from yarl import URL
    query = [(k, v) for k, v in request.rel_url.query.items() if k != "token"]
    return URL("http://slurp" + request.rel_url.raw_path, encoded=True).with_query(query)

  @staticmethod
  def web_ui_headers(request, link, https, socket=False):
    """A browser's request headers for the web UI: without what only the holder says (it adds its own), cookies, and
    hop-by-hop headers; with the web link it came through and the scheme the browser has"""
    from multidict import CIMultiDict
    out = CIMultiDict()
    for k, v in request.headers.items():
      lk = k.lower()
      if "_" in lk or lk in UP_DROP or lk.startswith(("x-slurp-", "x-forwarded-")) or socket and lk.startswith("sec-websocket-"):
        continue
      out.add(k, v)
    out["Host"] = request.headers.get("Host", "")
    out["X-Forwarded-Proto"] = "https" if https else "http"
    out["X-Slurp-Link"] = link or ""
    return out

  async def web_ui_pass(self, request, link, page=None, length=False):
    """Pass a request on to the web UI (its body streamed, WEB_BODY_MAX at most), its answer back (streamed as it
    comes: a download of any size): without cookies of the web UI, cached nowhere but NiceGUI's own code (privately).
    link: its web link, whose end ends the request too (NiceGUI's own code: WEB_CODE for a page, None for a stranger). length: the answer's length as the
    web UI says it (a download: the browser knows how much is to come, and that one cut short is not complete). An
    answer cut short (the web UI failed, or went away) cuts the browser's connection: it does not end as if complete."""
    from aiohttp import web
    if request.content_length is not None and request.content_length > WEB_BODY_MAX:
      return web.Response(status=413)
    if not private_socket(self.web_ui): # (checked at each connection: the socket file of this user, in its directory)
      return web.Response(status=503, text="slurp: the web UI does not answer")
    async def body():
      size = 0
      async for chunk in request.content.iter_chunked(1 << 16):
        size += len(chunk)
        if size > WEB_BODY_MAX:
          raise ValueError("the request is too large")
        yield chunk
    response = None
    record = (link, asyncio.current_task())
    self.web_requests.add(record)
    try:
      async with self.web_client.request(request.method, self.web_ui_url(request),
                                         headers=self.web_ui_headers(request, link, self.https(request)),
                                         data=body() if request.body_exists else None, allow_redirects=False) as up:
        response = web.StreamResponse(status=up.status, reason=up.reason)
        for k, v in up.headers.items():
          if k.lower() not in DOWN_DROP and not k.lower().startswith("access-control-"):
            response.headers.add(k, v)
        cache = response.headers.get("Cache-Control", "")
        code = NG_CODE.fullmatch(request.path)
        response.headers["Cache-Control"] = (cache.replace("public", "private")
                                             if code and code.group(1) == self.web_ui_version and "immutable" in cache else "no-store")
        if page is not None:
          page(response)
        if length and up.content_length is not None:
          response.content_length = up.content_length
        await response.prepare(request)
        async for chunk in up.content.iter_any():
          await response.write(chunk)
        await response.write_eof()
        return response
    except Exception as e: # (the web UI went away, the browser did, a body too large)
      if link is not None: # (a stranger writes nothing into the log)
        log.info(f"web UI: {request.method} {request.path[:200]!r}: {e!r}")
      if response is not None and response.prepared:
        if request.transport is not None: # (cut: no end of a chunked body, no keep-alive with bytes missing)
          request.transport.close()
        return response
      return web.Response(status=503, text="slurp: the web UI does not answer")
    finally:
      self.web_requests.discard(record)

  # ---- its socket
  async def listen(self):
    """Its socket at its path, in a directory only this user enters (made again if it is gone, as runtime_dir)"""
    folder = os.path.dirname(self.path)
    try:
      os.mkdir(folder, 0o700) # (not its parents: $XDG_RUNTIME_DIR is systemd's, made again at the next login)
    except FileExistsError:
      pass
    st = os.lstat(folder)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid(): # (/tmp/slurp-<uid>: anyone may have made it first)
      raise NotPrivate(f"{folder} is not a directory of this user's own")
    os.chmod(folder, 0o700)
    server = await asyncio.start_unix_server(self.serve_socket, path=self.path, **KEEP_SOCKET_FILE)
    try:
      os.chmod(self.path, 0o600)
      bound = file_id(os.lstat(self.path))
    except BaseException:
      server.close() # (else it listened on, unknown to the holder)
      raise
    self.servers.append(server)
    self.bound = bound

  def socket_ok(self):
    """Its socket file is still the one it bound"""
    try:
      st = os.lstat(self.path)
    except OSError:
      return False
    return stat.S_ISSOCK(st.st_mode) and file_id(st) == self.bound

  async def keep_socket(self):
    """Its socket file gone (systemd removes $XDG_RUNTIME_DIR at the user's last logout, while slurp runs on; a cleaner
    of /tmp): a new one at the same path, so that slurp attaches to this one again (it started a second one). Another
    holder's at the path (a slurp started before this one noticed) stays."""
    if self.socket_ok():
      return
    try:
      st = os.lstat(self.path)
    except FileNotFoundError:
      st = None
    except OSError:
      return
    if st is not None and alive(self.path): # (alive removes a socket nobody listens on)
      if file_id(st) != self.foreign:
        self.foreign = file_id(st)
        log.warning(f"another session holder listens at {self.path} now: this one is reached no more by its path")
      return
    try:
      old = list(self.servers)
      await self.listen()
    except NotPrivate as e:
      if not self.not_private:
        self.not_private = True
        log.warning(f"the socket {self.path} is gone, and no new one there: {e}")
      return
    except OSError as e: # (its directory cannot be made: $XDG_RUNTIME_DIR is gone until the next login)
      log.debug(f"the socket {self.path} is gone, a new one not yet: {e!r}")
      return
    self.not_private = False
    for server in old:
      server.close() # (it listens on a file that is gone; its connections stay)
    self.servers = self.servers[len(old):]
    log.warning(f"the socket {self.path} was gone: a new one")

  async def check_socket(self):
    async with self.socket_lock:
      await self.keep_socket()

  def woken(self):
    """SIGUSR1: a new slurp found no socket at its path (wake): it looks now, not within SOCKET_CHECK seconds"""
    self.waking = asyncio.ensure_future(self.check_socket())

  # ---- the holder's life
  async def run(self):
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGHUP, signal.SIGINT):
      loop.add_signal_handler(sig, lambda: None) # (it outlives the terminal it was started from)
    loop.add_signal_handler(signal.SIGTERM, lambda: self.proc and self.proc.terminate())
    loop.add_signal_handler(signal.SIGUSR1, self.woken)
    async with self.socket_lock:
      await self.listen()
    self.start_app()
    ticker = asyncio.create_task(self.ticker())
    await self.wait_app()
    ticker.cancel()
    ours = self.socket_ok() # (not another holder's, which took the path meanwhile)
    for server in self.servers:
      server.close()
    if ours:
      try:
        os.unlink(self.path)
      except OSError:
        pass
    return self.code or 0

LOG_MAX = 5 << 20 # bytes of holder.log, and of the one before it (holder.log.1)

def holder_log(path):
  """The handler of the holder's log, which has an end: longer than LOG_MAX it becomes holder.log.1, in place of the one before, and a new one
  begins, only for the user too. Every session holder of the user writes into it (also those on other machines with this home): each goes on in
  the new one"""
  from logging.handlers import WatchedFileHandler # (here: not for a slurp that only attaches)
  class Log(WatchedFileHandler):
    def _open(self):
      try:
        private_file(self.baseFilename)
      except OSError: # (the open below says so)
        pass
      return super()._open()

    def emit(self, record):
      try:
        size = os.path.getsize(self.baseFilename)
        if size > 2 * LOG_MAX: # (an older slurp's, which had no end)
          os.unlink(self.baseFilename)
        elif size > LOG_MAX:
          os.replace(self.baseFilename, f"{self.baseFilename}.1")
      except OSError:
        pass
      try:
        super().emit(record)
      except OSError: # (its folder is gone)
        self.handleError(record)
  return Log(path)

def run_holder(path, args):
  """The holder process (started by start_holder, detached from the terminal)"""
  logfile = os.path.join(make_state_dir(), "holder.log")
  try:
    why = private_file(logfile) # (only for the user: an earlier one was made with the umask)
  except OSError: # (holder_log says so)
    why = None
  logging.basicConfig(handlers=[holder_log(logfile)], level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
  if why:
    log.warning(f"{logfile} is not only for you ({why})")
  size = os.environ.get("SLURP_HOLDER_SIZE", "100x30")
  try:
    cols, rows = (int(v) for v in size.split("x"))
  except ValueError:
    cols, rows = 100, 30
  holder = Holder(path, args, cols, rows)
  log.info(f"holder started: {path}, slurp {' '.join(args)}")
  try:
    return asyncio.run(holder.run())
  except Exception:
    log.exception("the holder failed")
    raise

# ---------------------------------------------------------------------------
# starting, attaching, and the app's requests

def start_holder(path, args):
  """Start a holder (detached: it outlives this terminal) and wait until it listens. -> True if it does."""
  try:
    cols, rows = os.get_terminal_size()
  except OSError:
    cols, rows = 100, 30
  errfile = os.path.join(make_state_dir(), "holder.err")
  try:
    private_log(errfile) # (the holder's own errors: only for the user, as its log)
  except OSError: # (open says so)
    pass
  with open(errfile, "ab") as err:
    subprocess.Popen(slurp_command("--holder", path, *args), stdin=subprocess.DEVNULL, stdout=err,
                     stderr=err, start_new_session=True, env=os.environ | {"SLURP_HOLDER_SIZE": f"{cols}x{rows}"})
  deadline = time.time() + 10
  while time.time() < deadline:
    if os.path.exists(path) and alive(path, clean=False): # (not removed: the new holder may have bound it, not yet listening)
      return True
    time.sleep(0.05)
  return False

def attach(path):
  """This terminal as a view of the holder at path, until the app ends or the view detaches -> exit code"""
  import tty
  code = [0]
  message = [""]

  async def main():
    reader, writer = await asyncio.open_unix_connection(path)
    cols, rows = os.get_terminal_size()
    try:
      tty_name = os.ttyname(0)
    except OSError:
      tty_name = ""
    writer.write(frame(b"M", {"type": "hello", "kind": "terminal", "width": cols, "height": rows,
                              "host": socket.gethostname(), "tty": tty_name}))
    loop = asyncio.get_running_loop()
    ended = asyncio.Event()

    def stdin_ready():
      try:
        data = os.read(0, 65536)
      except OSError:
        data = b""
      if not data:
        ended.set()
        return
      writer.write(frame(b"D", data))

    def resized():
      try:
        c, r = os.get_terminal_size()
      except OSError:
        return
      writer.write(frame(b"M", {"type": "resize", "width": c, "height": r}))

    async def ping():
      while True:
        await asyncio.sleep(5)
        writer.write(frame(b"M", {"type": "ping"}))

    async def output():
      while True:
        f = await read_frame(reader)
        if f is None:
          message[0] = "slurp: the session holder went away"
          break
        kind, payload = f
        if kind == b"D":
          view = memoryview(payload)
          while view:
            try:
              n = os.write(1, view)
            except BlockingIOError:
              await asyncio.sleep(0.01)
              continue
            view = view[n:]
        else:
          meta = json.loads(payload)
          if meta.get("type") == "exit":
            if meta.get("code") is None:
              message[0] = "slurp: detached (it goes on running; slurp attaches to it again)"
            else:
              code[0] = meta.get("code") or 0
            break
      ended.set()

    loop.add_reader(0, stdin_ready)
    loop.add_signal_handler(signal.SIGWINCH, resized)
    tasks = [asyncio.create_task(output()), asyncio.create_task(ping())]
    await ended.wait()
    loop.remove_reader(0)
    for t in tasks:
      t.cancel()
    writer.close()

  old = termios.tcgetattr(0)
  try:
    tty.setraw(0)
    asyncio.run(main())
  finally:
    termios.tcsetattr(0, termios.TCSADRAIN, old)
    os.write(1, RESET_TERMINAL.encode())
    if message[0]:
      print(message[0], file=sys.stderr)
  return code[0]

def control(cmd, timeout=5, path=None, **kw):
  """A request of the app to its holder (or to the holder at path) -> the reply (dict); None if slurp does not run
  under a holder. The web commands (WEB_COMMANDS) of the app go over its own connection (web_channel)."""
  path = path or os.environ.get("SLURP_HOLDER")
  if not path:
    return None
  if cmd in WEB_COMMANDS and path == os.environ.get("SLURP_HOLDER"):
    channel = web_channel()
    if channel is not None:
      return channel.request(cmd, timeout, **kw)
  s = socket.socket(socket.AF_UNIX)
  s.settimeout(timeout)
  try:
    s.connect(path)
    s.sendall(frame(b"M", {"type": "control", "cmd": cmd, **kw}))
    data = b""
    while len(data) < 5 or len(data) < 5 + struct.unpack(">I", data[1:5])[0]:
      chunk = s.recv(65536)
      if not chunk:
        break
      data += chunk
    return json.loads(data[5:5 + struct.unpack(">I", data[1:5])[0]]) if len(data) >= 5 else None
  except (OSError, ValueError):
    return None
  finally:
    s.close()

def under_holder():
  return bool(os.environ.get("SLURP_HOLDER"))

_key = None # the app's key for its web commands
_channel = None
_channel_lock = threading.Lock()

def take_key():
  """(the app, as it starts) The key its holder gave it for the web commands, out of its environment: what it starts
  (shells, a slurp in a shell) does not get it. (Processes of the same user can still read the environment the app
  started with, /proc/<pid>/environ: the key keeps apart what merely inherits SLURP_HOLDER, not the user's own code.)"""
  global _key
  _key = os.environ.pop("SLURP_HOLDER_KEY", None) or _key

class WebChannel:
  """The app's own connection to its holder for the web commands: opened with the first one, kept until the app ends,
  with the key the holder gave the app. The holder takes the web commands only on it, and its end stops the web view.
  Open, it reaches the holder also after the holder's socket file is gone (systemd removes $XDG_RUNTIME_DIR at the
  user's last logout, while slurp runs on). Each request has an id: a reply that came too late is skipped."""
  def __init__(self, path, key):
    self.lock = threading.Lock()
    self.last = 0
    self.buffer = b""
    self.sock = socket.socket(socket.AF_UNIX)
    self.sock.settimeout(5)
    try:
      self.sock.connect(path)
      self.sock.sendall(frame(b"M", {"type": "web-control", "key": key}))
      reply = self._reply(time.monotonic() + 5)
    except (OSError, ValueError) as e:
      self.sock.close()
      raise OSError(f"no answer from the session holder: {e}") from None
    if not reply or not reply.get("ok"):
      self.sock.close()
      raise OSError((reply or {}).get("error", "refused"))

  @property
  def broken(self):
    return self.sock is None

  def _reply(self, deadline):
    """The next frame (dict), None when the time is up (the connection stays: what comes later is read next time)"""
    while len(self.buffer) < 5 or len(self.buffer) < 5 + struct.unpack(">I", self.buffer[1:5])[0]:
      left = deadline - time.monotonic()
      if left <= 0:
        return None
      self.sock.settimeout(left)
      try:
        chunk = self.sock.recv(65536)
      except socket.timeout:
        return None
      if not chunk:
        raise OSError("the session holder closed the connection")
      self.buffer += chunk
    size = struct.unpack(">I", self.buffer[1:5])[0]
    payload, self.buffer = self.buffer[5:5 + size], self.buffer[5 + size:]
    return json.loads(payload)

  def request(self, cmd, timeout=5, **kw):
    """-> the holder's reply; None when it did not come in time, or the connection is gone"""
    with self.lock:
      if self.sock is None:
        return None
      self.last += 1
      deadline = time.monotonic() + timeout
      try:
        self.sock.settimeout(timeout)
        self.sock.sendall(frame(b"M", {"cmd": cmd, "id": self.last, **kw}))
        while (reply := self._reply(deadline)) is not None:
          if reply.pop("id", None) == self.last:
            return reply
        return None # (late: skipped when it comes)
      except (OSError, ValueError) as e:
        log.info(f"the web commands' connection to the session holder ended: {e}")
        self.sock.close()
        self.sock = None
        return None

  def close(self):
    with self.lock:
      if self.sock is not None:
        self.sock.close()
        self.sock = None

def web_channel():
  """The app's connection for its web commands (made with the first one); None without a key from its holder (a slurp
  started in a slurp shell, slurp without a holder)"""
  global _channel
  path = os.environ.get("SLURP_HOLDER")
  if not path or not _key:
    return None
  with _channel_lock:
    if _channel is None or _channel.broken:
      try:
        _channel = WebChannel(path, _key)
      except OSError as e:
        log.info(f"no connection for the web commands: {e}")
        _channel = None
    return _channel

def subscribe(changed):
  """(a thread of the app) changed(kind, label, port, host) whenever the active view changes (port, host: a
  browser's, see View); returns when the holder goes"""
  path = os.environ.get("SLURP_HOLDER")
  if not path:
    return
  s = socket.socket(socket.AF_UNIX)
  try:
    s.connect(path)
    s.sendall(frame(b"M", {"type": "subscribe"}))
    data = b""
    while True:
      chunk = s.recv(65536)
      if not chunk:
        return
      data += chunk
      while len(data) >= 5 and len(data) >= 5 + struct.unpack(">I", data[1:5])[0]:
        size = struct.unpack(">I", data[1:5])[0]
        kind, payload, data = data[:1], data[5:5 + size], data[5 + size:]
        if kind == b"M":
          meta = json.loads(payload)
          if meta.get("type") == "active":
            changed(meta.get("kind"), meta.get("label", ""), meta.get("port") or 0, meta.get("host") or "")
  except OSError:
    return
  finally:
    s.close()
