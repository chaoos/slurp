"""Links (shells and drives for the user's own terminal, web links: this slurp in a browser) and a tab's drive on the
machine slurp runs on, as both frontends show them: the texts of the setup, a link's window (state, commands, Extend,
Revoke), the ending warning, the table of links and sessions, the drive's state and window, the footer's words and the
countdown. No Textual, no Rich: a text with a style is parts, [(text, style)] with Rich's style names; an icon is a
part (its name, "icon") (transferview.with_icons draws it). The terminal's screens (ui/screens/links.py,
connection.py) and the web UI's pages (web/link*.py, web/drive.py) draw the same parts.

The functions take a Link (links/share.py) as it is, or its masked copy (masked: what a browser may know of it, its
password and its token as dots), and of a drive its plain data (drive_data: made where the drive may be read)."""

import copy
import socket
import time
from datetime import datetime

from . import phoneview
from .config import load_config, update_config
from .links import share
from .links.phones import phone_id

MASK = "••••••••" # (a link's password, the token of its URL, as a browser's page shows them: decision 3 of M4)
HEALTH_STYLES = {"good": "bold green", "warn": "bold yellow", "bad": "bold red"} # (cluster/remote.py's: the same)

def one(text, style=""):
  """A text of one style, as parts"""
  return [(text, style)]

def plain(parts):
  return "".join(text for text, _ in parts)

# ---- the setup
# the relay choices of the setup panel: (id, label, what it is in short); the details below when chosen
RELAYS = [
  ("local", "same machine", "the browser runs on the machine slurp runs on: localhost, nothing between"), # (web links only)
  ("direct", "direct", "no relay: your machine reaches the machine slurp runs on"),
  ("tailscale", "Tailscale", "your tailnet: only your own devices, no third party"),
  ("cloudflare", "Cloudflare", "an HTTPS address, nothing on your side, no account"), # (web links only)
  ("sshj", "ssh-j.com", "public, no account, the default: ssh jumps through"),
  ("serveo", "serveo.net", "public, no account: the same way as ssh-j.com"),
  ("pinggy", "pinggy.io", "public TCP port, no account; 60 minutes an address"),
  ("sshreach", "sshreach.me", "a service with an account (a trial, then paid)"),
  ("custom", "custom / own relay", "an SSH server both ends log in to (no third party)"),
]

PUBLIC_POINTS = (
  "• The relay cannot read the session: it stays SSH encrypted from your terminal to slurp. Check the host key "
  "fingerprint (in the link's window) when your ssh asks on the first connect.\n"
  "• Anyone who has the command and the password gets {what} as you on the cluster: do not share or post them, "
  "prefer one use and a short expiry.\n"
  "• The relay sees that a connection happens, when, from where and how much data flows; it may go offline at any "
  "time.\n"
  "• Your site's rules may not allow access through third-party relays.\n"
  "A relay is just an SSH host both ends reach: your own (custom) does the same without a third party; direct needs "
  "none, if your machine reaches the machine slurp runs on itself.")
PUBLIC_INTRO = {
  "ssh-j": ("{relay}: a PUBLIC relay run by a third party, made for exactly this. No account on either end: slurp "
            "registers this link there under a random name, your ssh jumps through {relay} to that name (ssh -J)."),
  "serveo": ("serveo.net: a PUBLIC relay run by a third party, used like ssh-j.com: slurp registers this link there "
             "under a random name (anonymously: no account, none of your keys are sent), your ssh jumps through "
             "serveo.net to that name (ssh -J)."),
  "pinggy": ("pinggy.io: a PUBLIC TCP tunnel run by a third party (free, no account). It gives slurp's server for this "
             "link a port on the internet; your ssh connects to that host and port itself, no jump. Anyone on the "
             "internet can reach that port and try the password (5 wrong ones lock the link: a scanner may lock it). "
             "A free tunnel lasts 60 minutes, then slurp opens a new one at another address (copy the command, or "
             "open the link in the helper, again). The address names the public IP of the network of the machine slurp "
             "runs on."),
  "sshreach": ("sshreach.me: a service run by a third party, with an account (a 10-day trial, then paid). Create a "
               "client in its web interface; its page \"manual control\" shows the client's user, the forwarding "
               "server and the port: give them as user@fw1.sshreach.me:10248. slurp logs in there with your key (the "
               "one registered for the client) and forwards that port to itself; your ssh connects to that server "
               "and port, no jump. Whoever reaches that port can try the password."),
}
OWN_NOTE = ("Relay {relay}: a plain OpenSSH jump host that both ends reach, no third party. slurp logs in to it with "
            "your keys (no prompts) and asks it for a free port (it must allow forwarding, the default); your "
            "terminal logs in there too and jumps through it to slurp. Or sshj://host: a relay that works like "
            "ssh-j.com.")

CLOUDFLARE_NOTE = (
  "Cloudflare: a free quick tunnel (no account). slurp runs Cloudflare's tunnel client, cloudflared, on its machine; it gets a "
  "random public HTTPS address (https://<words>.trycloudflare.com) that leads to this slurp's web view. On your side "
  "nothing at all: open the address in any browser, anywhere. No ssh, no password, no helper.\n"
  "• The address (with its token) is the key: anyone who has it gets this slurp itself, with all its tabs, shells "
  "and drives, as you on the cluster. Do not share or post it; prefer a short expiry; revoke the link when done.\n"
  "• Cloudflare ends the HTTPS: unlike an SSH relay it can read everything that passes (the screen, your keys).\n"
  "• A quick tunnel is meant for testing: no uptime guarantee. When it is lost slurp opens a new one, at a new "
  "address.\n"
  "• The first time slurp asks, then downloads cloudflared (about 40 MB, from Cloudflare's releases on GitHub) into "
  "~/.local/share/slurp/bin, unless one is on PATH or set in the config (\"cloudflared\").\n"
  "• Your site's rules may not allow access through third-party services.")

LOCAL_NOTE = (
  "Same machine: the browser runs on the machine slurp runs on ({host}). It opens this slurp's web view at "
  "localhost (http://localhost:<its port>/?token=…) itself: no ssh, no password, no relay, nothing else listens.\n"
  "• The address with its token is the key: whoever on this machine has it (another user too: localhost is the "
  "machine's) gets this slurp itself, with all its tabs, shells and drives. Revoke the link when done.\n"
  "• Elsewhere (your own computer, while slurp runs on a cluster) this address leads nowhere: take direct or a relay.")

WEB_INTRO = ("This slurp in your browser, from anywhere: an ssh tunnel through the relay (only to the web view, nothing "
             "else), then a URL. How it goes, once the link is made:\n"
             "  1. On your machine, paste the ssh command of the link into a terminal (cmd or PowerShell on Windows) and "
             "give the link's password.\n"
             "  2. It says that the tunnel is open and shows the URL. Keep that window open: it carries the browser's "
             "connection (Ctrl-C there ends it).\n"
             "  3. Open the URL in your browser. It shows this same slurp: one view is active at a time, so while this "
             "one is, the browser shows a lock screen with Take over.")
WEB_INTRO_CLOUDFLARE = ("This slurp in your browser, from anywhere, through Cloudflare: once the link is made, it shows an "
                        "https:// address; open it in any browser. It shows this same slurp: one view is active at a "
                        "time, so while this one is, the browser shows a lock screen with Take over.")
# with the web UI (slurp.web): the URL opens it, /terminal the terminal page
WEB_UI_STEP = ("  3. Open the URL in your browser: slurp's web UI, beside this terminal (both work at the same time). "
               "With /terminal in place of / it shows this very screen instead: one view is active at a time, so while "
               "this one is, the browser shows a lock screen with Take over.")
WEB_UI_INTRO = WEB_INTRO[:WEB_INTRO.index("  3. ")] + WEB_UI_STEP
WEB_UI_INTRO_CLOUDFLARE = ("This slurp in your browser, from anywhere, through Cloudflare: once the link is made, it shows an "
                           "https:// address; open it in any browser: slurp's web UI, beside this terminal (both work at "
                           "the same time). With /terminal in place of / it shows this very screen instead: one view is "
                           "active at a time, so while this one is, the browser shows a lock screen with Take over.")

WEB_INTRO_TAILSCALE = ("This slurp in your browser, on your devices in your tailnet: once the link is made, it shows an "
                       "address; open it in a browser on such a device. It shows this same slurp: one view is active at a "
                       "time, so while this one is, the browser shows a lock screen with Take over.")
WEB_UI_INTRO_TAILSCALE = ("This slurp in your browser, on your devices in your tailnet: once the link is made, it shows an "
                          "address; open it in a browser on such a device: slurp's web UI, beside this terminal (both work "
                          "at the same time). With /terminal in place of / it shows this very screen instead: one view is "
                          "active at a time, so while this one is, the browser shows a lock screen with Take over.")

WEB_INTRO_LOCAL = ("This slurp in a browser on this very machine: once the link is made, it shows an address at "
                   "localhost; open it in a browser here (Open does). It shows this same slurp: one view is active at a "
                   "time, so while this one is, the browser shows a lock screen with Take over.")
WEB_UI_INTRO_LOCAL = ("This slurp in a browser on this very machine: once the link is made, it shows an address at "
                      "localhost; open it in a browser here (Open does): slurp's web UI, beside this terminal (both work "
                      "at the same time). With /terminal in place of / it shows this very screen instead: one view is "
                      "active at a time, so while this one is, the browser shows a lock screen with Take over.")

def web_intro(cloudflare, web_ui):
  """What the Web dialog says about how it goes (web_ui: the URL opens the web UI); cloudflare: True (through
  Cloudflare), "tailscale" (through Tailscale), "local" (on the same machine), False (through an SSH relay)"""
  if cloudflare == "local":
    return WEB_UI_INTRO_LOCAL if web_ui else WEB_INTRO_LOCAL
  if cloudflare == "tailscale":
    return WEB_UI_INTRO_TAILSCALE if web_ui else WEB_INTRO_TAILSCALE
  if web_ui:
    return WEB_UI_INTRO_CLOUDFLARE if cloudflare else WEB_UI_INTRO
  return WEB_INTRO_CLOUDFLARE if cloudflare else WEB_INTRO

DIRECT_NOTE = ("Direct, no relay: your machine connects to {host} port {port} itself, so it must reach the machine slurp "
               "runs on (the same network, a VPN; no firewall in between). For this link slurp listens on that port on "
               "every interface of that machine (with an address as the host: only on that one); whoever reaches it can "
               "try the password (5 wrong ones lock the link). Host: the name your machine knows it by (a "
               "fully qualified name, an alias, an address); slurp remembers it, and the port, for that machine.")

# Tailscale (links/tailscale.py): what its choice says, the ways of a web link
TAILSCALE_WAYS = {"service": "a Tailscale Service", "name": "this machine's name", "address": "this machine's tailnet address"}
TAILSCALE_WEB = ("Tailscale: through your tailnet, to your own devices only (and those its access rules let in); "
                 "WireGuard encrypts it end to end, no third party sees what passes. On your side: a browser on a "
                 "device in your tailnet, nothing else.\n"
                 "• The address with its token is the key: whoever in your tailnet has it gets this slurp itself, with "
                 "all its tabs, shells and drives. Revoke the link when done.\n"
                 "Ways here (automatic: the first that works):\n{ways}")
TAILSCALE_SSH = ("Tailscale: slurp listens on this machine's tailnet address ({ip}) only, at a free port; your machine "
                 "connects to {host}. Only devices in your tailnet reach it (and those its access rules let in); the "
                 "session stays SSH encrypted. Whoever reaches it can try the password (5 wrong ones lock the link).")
TAILSCALE_WAY_TEXT = {"service": "{mark} a Tailscale Service: https://{service}.{suffix}/ (slurp sets it up for the link and clears "
                                 "it at its end; never one that has a configuration slurp did not make)",
                      "name": "{mark} this machine's name: https://{dns}:<a free port>/ (tailscale serve, while the link lasts)",
                      "address": "{mark} this machine's tailnet address: http://{host}:<a free port>/ (plain HTTP, inside WireGuard)"}
TAILSCALE_FIELD = ("Way", "how the browser reaches slurp in your tailnet: automatic takes the first that works here")

def tailscale_ways():
  """The choices of the way of a web link through Tailscale: [(value, label)] ("": automatic; a service each that
  this machine may host and is free) (asks Tailscale: not on an event loop that must not wait)"""
  from .links import tailscale
  out = [("", "automatic")]
  try:
    found = tailscale.state_cached()
    free = tailscale.free_services(found, tailscale.serve_config_cached())
  except tailscale.Unavailable:
    free = []
  out += [(f"service/{name}", f"Tailscale Service {name}") for name in free] or [("service", TAILSCALE_WAYS["service"])]
  return out + [("name", TAILSCALE_WAYS["name"]), ("address", TAILSCALE_WAYS["address"])]

def tailscale_text(kind, way=""):
  """The setup's box for Tailscale -> (parts, the relay or "": it cannot work here, red: why)"""
  from .links import tailscale
  parts = []
  try:
    found = tailscale.state_cached()
    if kind != "web":
      return one(TAILSCALE_SSH.format(ip=found["ip"], host=tailscale.host_of(found)), "yellow"), share.TAILSCALE
    try:
      config = tailscale.serve_config_cached()
    except tailscale.Unavailable:
      config = {}
    lines = []
    for name, service, why in tailscale.ways(found, config):
      text = TAILSCALE_WAY_TEXT[name].format(mark="✗" if why else "✓", service=service or "<name>", suffix=found["suffix"],
                                             dns=found["dns"], host=tailscale.host_of(found))
      lines.append(f"  {text}" + (f": not here: {why}" if why else ""))
    parts = one(TAILSCALE_WEB.format(ways="\n".join(lines)), "yellow")
    taken, service = tailscale.choose(way, found, config)
    return parts + one(f"\nThis link: {TAILSCALE_WAYS[taken]}" + (f" {service}" if service else "")), share.tailscale_relay(way)
  except tailscale.Unavailable as e:
    return parts + one(("\n" if parts else "") + str(e), "red"), ""

def relay_choice(relay):
  """The radio button of a relay setting: (id, the text of its field)"""
  kind, rest = share.parse_relay(relay)
  if kind == share.DIRECT:
    return "direct", ""
  if kind == "ssh-j":
    return ("sshj", "") if rest == share.PUBLIC_RELAY else ("custom", f"sshj://{rest}")
  if kind == "sshreach":
    return "sshreach", rest
  if kind in ("serveo", "pinggy", share.CLOUDFLARE, share.LOCAL):
    return kind, ""
  if kind == share.TAILSCALE:
    return "tailscale", rest
  return "custom", rest

def relay_setting(kind=None):
  """The relay last used (web links: their own, as only they can go through Cloudflare)"""
  config = load_config()
  relay = (config.get("link_relay_web") if kind == "web" else None) or config.get("link_relay") or share.DEFAULT_RELAY
  if kind != "web" and share.parse_relay(relay)[0] in (share.CLOUDFLARE, share.LOCAL):
    return share.DEFAULT_RELAY
  if kind != "web" and share.parse_relay(relay)[0] == share.TAILSCALE: # (a way: web links only)
    return share.TAILSCALE
  return relay

def machine():
  """The key of this machine in "link_direct" (a home directory, and so the config, is often shared by many nodes)"""
  return socket.gethostname()

def direct_setting():
  """(host, port) of direct links from this machine: what the relay setting names (direct://host:port), else what
  was stored for this machine, else its fully qualified name and a free port ("")"""
  kind, rest = share.parse_relay(relay_setting())
  if kind == share.DIRECT and rest:
    host, _, port = rest.partition(":")
    return host, port
  entry = (load_config().get("link_direct") or {}).get(machine())
  if isinstance(entry, dict) and entry.get("host"):
    return str(entry["host"]), str(entry.get("port") or "")
  return socket.getfqdn(), ""

EXTEND_CHOICES = [("1 hour", 3600), ("2 hours", 2 * 3600), ("4 hours", 4 * 3600), ("8 hours", 8 * 3600),
                  ("12 hours", 12 * 3600), ("1 day", 86400), ("2 days", 2 * 86400), ("1 week", 7 * 86400)]

def end_text(timestamp):
  """When a link ends, with the day when it is not today"""
  when = datetime.fromtimestamp(timestamp)
  return f"{when:%H:%M}" if when.date() == datetime.now().date() else f"{when:%a %d %b %H:%M}"

def clock(t, now):
  """A time of day; with the date if it is not today"""
  when = datetime.fromtimestamp(t)
  return f"{when:%H:%M}" if when.date() == datetime.fromtimestamp(now).date() else f"{when:%Y-%m-%d %H:%M}"

def span(seconds):
  """1:02:03, 4:05"""
  seconds = max(0, int(seconds))
  return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}" if seconds >= 3600 else f"{seconds // 60}:{seconds % 60:02d}"

HELPER_DOES = {"drive": "maps a folder ($HOME, $SCRATCH, $PROJECT, … or one you type) and opens it in Explorer or your file manager",
               "shell": "opens a terminal window with the shell at once (it asks for the password there)",
               "web": "opens this slurp in your browser (the tunnel runs in the helper, no window to keep open)"}

HELPER_TEXT = """\
One click on **Open on my computer** in a link window, the link's password, and the helper does the rest: it maps
the drive and opens Explorer, opens the web view in your browser, or opens a terminal window with the shell. What is
open stays in its icon in the tray (^ next to the clock): a click on it shows every connection and its state, with
Reconnect, Disconnect and more. It is for Windows 10 and 11.

**Set it up once** on your Windows computer (no admin rights needed):

- **Download the setup** (when slurp is open in your browser): run `slurp-helper-setup.cmd` from your downloads.
  Windows may warn about a file from the internet: *More info → Run anyway*.
- or **Copy the setup command** and paste it into a PowerShell window (Start → PowerShell).

Then the first link asks your browser whether to open slurp links with it: allow it (*always allow* saves the question).
From a terminal (not the browser): **Copy helper link** in the link window, then Win+R, paste, Enter.

**What the setup does:** it puts the helper into `%LOCALAPPDATA%\\slurp-helper`, compiles its small launcher there
(`slurp-open.exe`, from source code in the setup: no program is downloaded), registers `slurp://` links for your
Windows user, starts the helper with Windows (tray menu: *Start with Windows*), adds a start menu entry, and remembers
this slurp's host key (`{fingerprint}`, as `{alias}`): a link of another slurp asks first. Setting it up again
updates it. **Remove it:** tray menu → *Uninstall*.

**It needs** the OpenSSH Client of Windows (an optional feature, there by default on Windows 11: *Settings → Apps →
Optional features*). A drive also needs WinFsp and SSHFS-Win: the helper offers to install them (winget).

**How it connects** (as the commands of the link window do): a tunnel to the relay (no password), then it checks
slurp's host key through it against the one in the link, then logs in with the password you give it: in its window (below the
connection) for a drive or the web view, in the terminal for a shell (ssh asks there). The password is not in the link and not stored:
the helper types it into ssh's prompt for you for the web view, or gives it to `net use` for a drive.
"""

LINUX_TEXT = """\
One click on **Open on my computer** in a link window, the link's password, and the helper does the rest: it mounts
the drive (in `~/slurp/<link>/<folder>`) and opens your file manager, opens the web view in your browser, or opens a
terminal window with the shell. It asks with small windows (zenity or kdialog) and says what happened in notifications.
**slurp helper** in your applications lists what is open (to open it again or end it); in a terminal:
`slurp-helper list`, `slurp-helper stop ID` (or `all`). Ejecting a drive in the file manager ends it too.

**Set it up once** on your Linux computer (no root needed):

- **Download the setup** (when slurp is open in your browser), then in a terminal: `sh ~/Downloads/slurp-helper-setup.sh`.
- or **Copy the setup command** and paste it into a terminal (one long line).

Then the first link asks your browser whether to open slurp links with *slurp helper*: allow it. From a terminal (not
the browser): **Copy helper link** in the link window, then `xdg-open 'slurp://…'` (or
`~/.local/share/slurp-helper/slurp-helper 'slurp://…'`).

**What the setup does:** it puts the helper (one Python script, readable, nothing compiled or downloaded) into
`~/.local/share/slurp-helper`, registers `slurp://` links for your user (a `.desktop` file and `xdg-mime`), and
remembers this slurp's host key (`{fingerprint}`, as `{alias}`): a link of another slurp asks first. Setting it up
again updates it. **Remove it:** `~/.local/share/slurp-helper/slurp-helper uninstall`.

**It needs** `python3`, OpenSSH (`ssh`, `ssh-keyscan`; 8.4 or newer) and, to ask for the password in a window, zenity
or kdialog. A drive also needs `sshfs` (e.g. `sudo apt install sshfs`, `sudo dnf install fuse-sshfs`). The setup says
what is missing.

**How it connects** (as the commands of the link window do): a tunnel to the relay (no password), then it checks
slurp's host key through it against the one in the link, then logs in with the password you give it (for a shell: in
the terminal, where ssh asks for it). The password is not in the link and never written to disk: ssh gets it from the
helper. A drive reconnects when the connection drops; each folder is one connection (open the link again for another).
"""

OTHER_PLACE = "Other: the path →" # (the entry of the place list for a path typed in)

# ---- the setup of a link (the terminal's LinkSetupScreen; the web UI's web/linksetup.py)
SETUP_TITLES = {"shell": "Shell from your own terminal: ", "web": "Remote web access: ", "drive": "Drive for your own machine: "}
NO_READ_ONLY = "the cluster's sftp-server was not found: not possible"
USES = [("once", 1), ("any number until it expires", 0)]
AUTH = [("a password (made by slurp)", "password"), ("my public key (paste it below)", "key")]
# the fields of the relay choices: (label, placeholder, tooltip)
FIELDS = {
  "custom": ("Relay host", "user@relay.example.org, or sshj://host",
             "an SSH server you (and your machine) log in to with a key: host or user@host"),
  "sshreach": ("sshreach.me", "user@fw1.sshreach.me:10248 (from its page: manual control)",
               "the client's user, the forwarding server and the port, as sshreach.me shows them"),
  "host": ("Host", "", "the name or address your machine connects to: the fully qualified name of the machine slurp "
                       "runs on, or the one it has on your network or VPN"),
  "port": ("Port", "a free one", "a fixed port (e.g. one the firewall lets through), or empty for a free one"),
}
NO_RELAY = "give the relay: user@host of an SSH server both ends log in to (or sshj://host)"
KEY_REFUSAL = "paste your public key (one line, e.g. ssh-ed25519 AAAA… from ~/.ssh/id_ed25519.pub)"
SHELL_CHOICE = ("In slurp: a subtab with the shell, as before.\nFrom your own terminal: slurp makes a one-time "
                "link (an ssh command and a password) for your terminal or ssh client on your own machine "
                "(OpenSSH, PuTTY, Windows Terminal, …), wherever it is.")

def shell_choice_text(missing=None):
  """What the question where a shell opens says (missing: why no link can be made here, share.available())"""
  return SHELL_CHOICE + (f"\n\n(Own terminal: {missing})" if missing else "")

def setup_title(kind, what):
  return SETUP_TITLES.get(kind, SETUP_TITLES["drive"]) + what

def drive_intro(path):
  return ("Your files on the cluster as a drive (SFTP): sshfs on Linux and macOS, SSHFS-Win on Windows, "
          f"or WinSCP, Cyberduck, file managers. It starts in {path}.")

def default_uses(kind):
  """Logins: once for a shell, any number for a drive or a web link"""
  return 1 if kind == "shell" else 0

def expiry_choices():
  """[(label, seconds; -1: until slurp quits)]"""
  return [(label, -1 if s is None else s) for label, s in share.EXPIRY_CHOICES]

def setup_values(kind):
  """What a setup starts with: the relay chosen last ("chosen": its id in RELAYS), the texts of the fields ("custom",
  "sshreach", "host", "port") and "fqdn" (the fully qualified name of the machine slurp runs on: the host of a direct
  link whose field is empty). Reads the config and asks the resolver: not on an event loop that must not wait"""
  chosen, text = relay_choice(relay_setting(kind))
  stored = load_config()
  host, port = direct_setting()
  return {"chosen": chosen, "custom": text if chosen == "custom" else str(stored.get("link_relay_custom") or ""),
          "sshreach": text if chosen == "sshreach" else str(stored.get("link_sshreach") or ""),
          "tailscale": text if chosen == "tailscale" and kind == "web" else "",
          "host": host, "port": port, "fqdn": socket.getfqdn()}

def relay_choices(kind):
  """The relays a link of that kind can take (Cloudflare, the same machine: web links only)"""
  return [r for r in RELAYS if r[0] not in ("cloudflare", "local") or kind == "web"]

def relay_from(chosen, custom="", sshreach="", host="", port="", fqdn=None, tailscale=""):
  """The relay setting of the link to make, from the choice (an id of RELAYS) and its fields (direct: host and port;
  an empty host: fqdn, else asked of the resolver; Tailscale: the way of a web link, "": automatic); ValueError if not
  valid, or Tailscale cannot carry it here (it asks Tailscale: not on an event loop that must not wait)"""
  if chosen == "direct":
    return share.direct_relay(host or fqdn or socket.getfqdn(), port)
  if chosen == "tailscale":
    relay = share.tailscale_relay(tailscale)
    parts, works = tailscale_text("web" if tailscale else "shell", tailscale)
    if not works:
      raise ValueError(plain(parts).rsplit("\n", 1)[-1])
    return relay
  if chosen == "local":
    return share.LOCAL
  if chosen == "cloudflare":
    from .links import cloudflare
    if cloudflare.available():
      raise ValueError(f"Cloudflare: {cloudflare.available()}")
    return share.CLOUDFLARE
  if chosen == "sshreach":
    relay = "sshreach://" + sshreach.strip().removeprefix("sshreach://")
  elif chosen == "custom":
    relay = custom.strip()
    if not relay:
      raise ValueError(NO_RELAY)
    if share.parse_relay(relay)[0] != "openssh" and not relay.startswith("sshj://"):
      raise ValueError(f"{relay}: that is one of the choices above, pick it there")
  else:
    relay = {"sshj": share.PUBLIC_RELAY, "serveo": share.SERVEO, "pinggy": "pinggy"}[chosen]
  share.check_relay(relay)
  return relay

def choice_typed(text):
  """Typing ssh-j.com, direct://host:port … into the custom relay's field means that choice -> (its id in RELAYS,
  host, port: of a direct one that names them, else None)"""
  kind, rest = share.parse_relay(text)
  target = relay_choice(text)[0] if kind != "openssh" else "custom"
  if target == "direct" and rest:
    host, _, port = rest.partition(":")
    return target, host, port
  return target, None, None

def shown_fields(chosen, kind=None):
  """Which rows a setup shows for the relay chosen: {"direct", "sshreach", "custom", "tailscale" (a web link's way):
  its fields; "ssh": Logins and Login with (Cloudflare, Tailscale's web links: no logins, no password; the address is
  the key)}"""
  address = chosen in ("cloudflare", "local") or chosen == "tailscale" and kind == "web"
  return {"direct": chosen == "direct", "sshreach": chosen == "sshreach", "custom": chosen == "custom",
          "tailscale": chosen == "tailscale" and kind == "web", "ssh": not address}

def warning_text(relay, kind):
  """What a link through that relay means, as parts (a relay that is not valid: why, red)"""
  what = ("a shell" if kind == "shell" else "this slurp itself, with all its tabs, shells and drives" if kind == "web"
          else "your files (read and write, unless read only)")
  try:
    share.check_relay(relay)
  except ValueError as e:
    return one(str(e), "red")
  rtype, rest = share.parse_relay(relay)
  if rtype == share.CLOUDFLARE:
    return one(CLOUDFLARE_NOTE, "yellow")
  if rtype == share.LOCAL:
    return one(LOCAL_NOTE.format(host=socket.gethostname()), "dim")
  if share.is_public(relay):
    return one(PUBLIC_INTRO[rtype].format(relay=rest) + "\n" + PUBLIC_POINTS.format(what=what), "yellow")
  if rtype == share.DIRECT:
    host, port = share.direct_address(relay)
    return one(DIRECT_NOTE.format(host=host, port=port or "(a free one)"), "yellow")
  return one(OWN_NOTE.format(relay=f"sshj://{rest}" if rtype == "ssh-j" else relay), "dim")

def setup_warning(kind, chosen, custom="", sshreach="", host="", port="", fqdn=None, tailscale=""):
  """The setup's box for the relay chosen and its fields -> (parts, public: run by a third party (its border), the
  relay or "": not valid: what the choice is, then what is wrong). Tailscale: asks it (not on an event loop that must
  not wait)"""
  if chosen == "tailscale":
    parts, relay = tailscale_text(kind, tailscale if kind == "web" else "")
    return parts, False, relay
  try:
    relay = relay_from(chosen, custom, sshreach, host, port, fqdn)
  except ValueError as e:
    about = {"sshreach": PUBLIC_INTRO["sshreach"], "custom": OWN_NOTE.format(relay="(user@host)"),
             "direct": DIRECT_NOTE.format(host="(the host)", port="(the port)")}.get(chosen, "")
    return ([(about + "\n", "dim")] if about else []) + [(str(e), "red")], False, ""
  return warning_text(relay, kind), share.is_public(relay), relay

def download_question():
  """Asked before cloudflared is downloaded (nothing is downloaded without asking) -> (title, message, button)"""
  from .links import cloudflare
  return ("Download cloudflared?",
          f"A web link through Cloudflare needs cloudflared, Cloudflare's tunnel client (one program, {cloudflare.SIZE}). "
          f"It is not on the machine slurp runs on yet. slurp downloads it from Cloudflare's releases on GitHub "
          f"({cloudflare.RELEASES}{cloudflare.asset()}) into {cloudflare.data_dir()}, checks that it runs, and uses it "
          "from there for every Cloudflare link (nothing is installed system-wide; delete the file to remove it). "
          "The link window shows the download.\n\nOr put cloudflared on PATH, or name it in the config "
          "(\"cloudflared\": \"/path/to/cloudflared\").", "Download")

def needs_download(relay):
  """A link through that relay needs cloudflared, which is not there yet (looks at files: not on an event loop that
  must not wait)"""
  if relay != share.CLOUDFLARE:
    return False
  from .links import cloudflare
  return cloudflare.binary() is None

def key_refusal(key):
  """"" if the text is a public key, else what to do"""
  try:
    share.asyncssh.import_public_key(key)
  except Exception:
    return KEY_REFUSAL
  return ""

def new_link(kind, what, tab, argv, read_only_argv=None, relay=share.DEFAULT_RELAY, uses=1, expiry=share.DEFAULT_EXPIRY,
             by_key=False, key="", path="", read_only=False, web=None):
  """The link of a setup (not started: ShareManager.create does that). uses: 1, or 0: any number; expiry: seconds, -1:
  until slurp quits; by_key: it logs in with the public key (not through Cloudflare); web: (port, token) of the web
  view. ValueError: the key is none"""
  by_key = bool(by_key) and relay not in (share.CLOUDFLARE, share.LOCAL) and not (kind == "web" and share.parse_relay(relay)[0] == share.TAILSCALE)
  key = (key or "").strip()
  if by_key and key_refusal(key):
    raise ValueError(KEY_REFUSAL)
  read_only = kind == "drive" and bool(read_only)
  return share.Link(kind, what, tab, read_only_argv if read_only else argv, relay=relay,
                    uses=uses or None, expiry=None if expiry == -1 else expiry, auth="key" if by_key else "password",
                    public_key=key if by_key else "", path=path, read_only=read_only,
                    web_port=web[0] if web else 0, web_token=web[1] if web else "")

def keep_relay(kind, chosen, relay):
  """The relay is a setting: the next link uses it too; what the fields of the others say is kept as well (web links:
  their own setting; the host and port of direct: for the machine slurp runs on)"""
  rtype = share.parse_relay(relay)[0]
  key = "link_relay_web" if kind == "web" else "link_relay"
  if rtype == share.DIRECT:
    host, port = share.direct_address(relay)
    stored = dict(load_config().get("link_direct") or {})
    stored[machine()] = {"host": host, **({"port": port} if port else {})}
    update_config(**{key: share.DIRECT}, link_direct=stored)
  elif rtype == "sshreach":
    update_config(**{key: relay}, link_sshreach=share.parse_relay(relay)[1])
  elif rtype == share.TAILSCALE:
    update_config(**{key: relay})
  elif chosen == "custom":
    update_config(**{key: relay}, link_relay_custom=relay)
  elif relay != relay_setting(kind):
    update_config(**{key: relay})

OPEN_TIP = "open it in a browser on the machine slurp runs on"
OPENED = "opened in a browser on this machine"
NOT_OPENED = "not opened in a browser here ({why}): copy the address from the link's window into a browser on this machine"

def open_here(url):
  """Open a URL in a desktop browser on the machine slurp runs on (a web link on the same machine) -> None, or why
  not. Only a desktop's opener (xdg-open, gio, open, the shell of Windows): never a browser of the terminal (no
  display: none), which would take slurp's own screen. Waits for the opener a moment: not on an event loop"""
  import os
  import shutil
  import subprocess
  import sys
  if sys.platform.startswith("win"):
    try:
      os.startfile(url)
    except OSError as e:
      return str(e)
    return None
  if sys.platform == "darwin":
    argv = ["open", url]
  else:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
      return "no desktop on this machine: no display"
    opener = shutil.which("xdg-open")
    argv = [opener, url] if opener else ["gio", "open", url] if shutil.which("gio") else None
    if argv is None:
      return "neither xdg-open nor gio is installed"
  try:
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
  except OSError as e:
    return f"cannot run {argv[0]}: {e}"
  try:
    code = proc.wait(timeout=10)
  except subprocess.TimeoutExpired: # (still at it: the browser comes)
    return None
  return None if code == 0 else f"{os.path.basename(argv[0])} failed (exit {code})"

def no_link(why):
  return f"cannot create the link: {why}"

# ---- a link's lifetime: Extend, the warning before a web link ends, the countdown
ENDED = "it ended: its URL opens nothing any more (make a new one)"
WEB_WARN = 5 * 60 # seconds before a web link ends: the user is warned (and can extend it)

def extend_title(link):
  return f"Extend the lifetime of link {link.id}"

def extend_text(link, seconds, now=None):
  """Extend's line: until when it is valid now, and with that much more"""
  now = now or time.time()
  end = link.expires
  base = max(end or 0, now)
  return [(f"now until {end_text(end)}" if end and end > now else "ended", "dim"), (" → ", ""), (f"until {end_text(base + seconds)}", "bold")]

def extended_text(link, web=False):
  return f"{'web ' if web else ''}link {link.id} extended: until {end_text(link.expires)}"

def not_extended_text(link, web=False):
  return f"{'web ' if web else ''}link {link.id} cannot be extended: " + ENDED

def can_extend(link):
  """Extend lifetime… is offered"""
  return link.expiry is not None and not link.revoked and not link.web_ended and link.web_ending is None

def ending_texts(link, what, left):
  """The warning a few minutes before a web link ends ("expiry": it can be extended) or its relay ends its tunnel
  ("relay": a new address, nothing to extend) -> {"title", "text", "close": the label of the button that only closes
  it, "window": the label of the one that opens the link's window, "extend": that button's label, or None}"""
  minutes = max(1, round(left / 60))
  if what == "expiry":
    return {"title": f"The web link {link.id} ends in {minutes} min",
            "text": f"\"{link.title}\" ends then: a browser that is open loses slurp at once, a reload or a new browser "
                    "gets nothing. Extend it to keep it usable.",
            "close": "Not now", "window": "Its window", "extend": "Extend lifetime…"}
  return {"title": f"The relay of the web link {link.id} ends its tunnel in {minutes} min",
          "text": f"The free {link.relay_type} relay keeps a tunnel for an hour. slurp opens a new one at once, but "
                  "with a new address: a browser on the old one loses slurp, and the link's commands change (its window "
                  "shows the new ones). This cannot be extended; a relay without a time limit (Cloudflare, your own) "
                  "avoids it: make a new link.",
          "close": "Close", "window": "Its window", "extend": None}

def web_deadline(links, now=None):
  """(seconds left, link, what) of the web link that ends first, None if none does: "expiry" (it takes no more
  logins; it can be extended) or "relay" (its relay ends the tunnel: a new address, e.g. pinggy's free hour). Only
  links that are open or have sessions."""
  now, first = now or time.time(), None
  for link in links:
    if link.kind != "web" or link.finished or not (link.open() or link.live_sessions):
      continue
    for when, what in ((link.expires if link.open() else None, "expiry"),
                       (link.relay_until if link.relay_state == "ready" else None, "relay")):
      if when and when > now and (first is None or when - now < first[0]):
        first = (when - now, link, what)
  return first

def timer_text(left):
  """The countdown: ⏱ 1:02:03, ⏱ 4:05"""
  left = int(left)
  return f"⏱ {left // 3600}:{left % 3600 // 60:02d}:{left % 60:02d}" if left >= 3600 else f"⏱ {left // 60}:{left % 60:02d}"

def warn_key(link, what):
  """What a view was warned about (once each): (the link's id, what, its end then)"""
  return (link.id, what, round(link.expires if what == "expiry" else link.relay_until))

# ---- a link in words
def link_times(link, now=None):
  """(started, valid) of a link in words, each a part: when it was made (and how long ago); how long it still takes
  logins (until when; or until slurp quits), and its relay's end if that comes first (pinggy's hour: then a new
  address); yellow in the last five minutes. For the connection window and the link's window"""
  now = now or time.time()
  started = (f"{clock(link.created, now)} ({span(now - link.created)} ago)", "")
  if not link.open(now):
    return started, (f"no more logins: {link.why_closed()}" + ("; its sessions go on" if link.live_sessions else ""),
                     "yellow" if link.live_sessions else "dim")
  ends = []
  if link.expires is not None:
    ends.append((link.expires, f"{span(link.expires - now)} more, until {clock(link.expires, now)}"))
  if link.relay_state == "ready" and link.relay_until and link.relay_until > now:
    ends.append((link.relay_until, f"relay until {clock(link.relay_until, now)} ({span(link.relay_until - now)}), then a new address"))
  if not ends:
    return started, ("until slurp quits", "green")
  ends.sort()
  soon = ends[0][0] - now <= 5 * 60
  text = ends[0][1] + ("" if link.expires is not None else "; the link itself until slurp quits")
  if len(ends) > 1:
    text += f" · {ends[1][1]}"
  return started, (text, "bold yellow" if soon else "green")

def link_state(link, now=None):
  """(relay, logins): the state of a link in words, each a part, for its view and the connection window"""
  now = now or time.time()
  # (the way it went: "ready, via ssh-j.com" while it is up, "closed, was via ssh-j.com" after)
  route = (f"at https://{link.public_host} (Cloudflare)" if link.cloudflare and link.public_host else
           "through Cloudflare" if link.cloudflare else
           f"at {link.address()} (this machine)" if link.local else
           f"at {link.address()} (Tailscale: {TAILSCALE_WAYS.get(link.way, link.way)})" if link.by_address and link.public_host else
           f"at {link.relay_host} port {link.port} (Tailscale)" if link.tailscale and link.public_host else
           "through Tailscale" if link.tailscale else
           f"directly at {link.relay_host} port {link.port}" if link.direct else
           f"at {link.target()[0]} port {link.target()[1]} ({share.parse_relay(link.relay)[1].split('@')[-1].split(':')[0]})" if link.straight and link.target()[0] else
           f"via {share.parse_relay(link.relay)[1].split('@')[-1].split(':')[0]}" if link.straight else
           f"via {link.relay_host}" + (f" port {link.relay_port}" if link.relay_port else ""))
  relay = {"starting": ("starting", "yellow"),
           "downloading": ("downloading cloudflared" + (f": {link.relay_note}" if link.relay_note else " …"), "yellow"),
           "installing": ("installing cloudflared on the machine slurp runs on (checking that it runs) …", "yellow"),
           "connecting": (f"connecting to Cloudflare{': ' + link.relay_note if link.relay_note else ''}" if link.cloudflare else
                          "asking Tailscale" if link.tailscale else
                          f"connecting to the relay {link.relay_host}", "yellow"),
           "ready": (f"ready, {route}", "green"),
           "broken": (f"Tailscale: {link.relay_error}" if link.tailscale else f"relay lost: {link.relay_error} (trying again)", "red"), "closed": (f"closed, was {route}", "dim")}[link.relay_state]
  if link.by_address: # (no logins to count)
    if not link.open(now):
      return relay, (f"opens no more: {link.why_closed()}", "dim")
    rest = int(link.expires - now) if link.expires is not None else None
    return relay, ("the address opens it" + (
      f", for {rest // 60}:{rest % 60:02d} more (until {datetime.fromtimestamp(link.expires):%H:%M})" if rest is not None
      else ", until slurp quits"), "green")
  if link.open(now):
    left = "once" if link.uses == 1 else f"{link.uses - link.logins} more logins" if link.uses else "any number of logins"
    if link.expires is not None:
      rest = int(link.expires - now)
      left += f", for {rest // 60}:{rest % 60:02d} more (until {datetime.fromtimestamp(link.expires):%H:%M})"
    else:
      left += ", until slurp quits"
    logins = (f"takes logins: {left}", "green")
  else:
    logins = (f"takes no more logins: {link.why_closed()}", "yellow" if link.live_sessions else "dim")
  return relay, logins

def masked(link):
  """A copy of a link as a browser may know it: plain data (no server, no tunnel, no task, no command), its password
  and its token as dots (MASK: so are they in what is made of it: its URL, its commands), its sessions as copies
  without their connections and processes. What reads a link reads the copy the same way (open(), expires, ready(),
  target(), url(), client_commands)"""
  new = copy.copy(link)
  new.argv = new.server = new.tunnel = new.task = None
  new.web_ending = None if link.web_ending is None else True # (it is being ended: no Extend)
  new.password = MASK if link.auth == "password" else ""
  new.web_token = MASK if link.web_token else ""
  new.public_key = ""
  new.dirs, new.relay_losses = list(link.dirs), list(link.relay_losses)
  new.sessions = []
  for s in link.sessions:
    session = copy.copy(s)
    session.link, session.conn, session.proc, session.web_ports = new, None, None, set(s.web_ports)
    new.sessions.append(session)
  return new

# ---- a link's window (the terminal's LinkScreen; the web UI's web/linkwindow.py)
COMMANDS_WAIT = "The commands appear when the relay is ready …"
THIS_VIEW_LINK = "  ◀ this view (the browser you are using came through it)"
THIS_VIEW_SESSION = "  ◀ one is this view (the browser you are using)"
HELPER_TITLE = "On your computer (Windows or Linux): the slurp helper (one click, then the password)"
HELPER_OPENED = ("Your browser hands the link to the slurp helper (the first time it asks whether to open it). "
                 "Give the password there: Copy it here.")
HELPER_SETUP_TITLE = "The slurp helper: links open on your computer with one click"
REVOKE_THIS_VIEW = ("The browser you are using now is connected through this link: revoking it ends this very view. "
                    "It goes blank, and you get back to slurp only from a terminal or through a new web link.")
DISCONNECT_THIS_VIEW = ("This is the session of the browser you are using now: disconnecting it ends this very view. "
                        "It loses slurp until you log in through a web link again (this one, if it takes more logins) or use a terminal.")
# (what a browser is sent to copy, or to open with the slurp helper, passes Cloudflare's servers when its page came
# through a Cloudflare web link: a password, a URL with its token, the helper's link of a web link with its token)
CLOUDFLARE_COPY = ("This page came through a Cloudflare web link: Cloudflare carries what Copy and Open on my computer send "
                   "to this browser, and can read it (it ends the HTTPS). An SSH web link, or slurp's terminal, passes it "
                   "only between this browser and slurp.")
# In a page of the web UI (web=True in the functions below): what the terminal says of itself ("this terminal", "this
# very screen", "this view", the browser as another view than the one that looks) a page says of slurp's terminal and
# of itself. A page knows the link it came through, not its session (decision 8 of M4): it says so of the link, in the
# same words wherever it does (the table's mark is their short form).
THIS_PAGE = "this page came through this link"
THIS_PAGE_MARK = " ◀ this page" # (the table's row of that link)
THIS_PAGE_ROW = "  ◀ " + THIS_PAGE # (a link's window: at a Cloudflare link's address, else at its sessions)
REVOKE_THIS_PAGE = ("This page came through this link: revoking it may end this page, and every other page that came "
                    "through it. You get back to slurp only in its terminal or through another web link.")
DISCONNECT_THIS_PAGE = ("This page came through this link: disconnecting this session may end this page (if it is the session "
                        "of the browser you are using). The page then loses slurp until you log in through a web link again "
                        "(this one, if it takes more logins) or use slurp's terminal.")
WEB_WORDS = (("beside this terminal", "beside slurp's terminal"), # (decision 13 of M4)
             (share.TERMINAL_PAGE[0], "Or the terminal page: slurp's terminal in the browser"),
             (share.TERMINAL_PAGE[1], "one view of slurp's terminal is active at a time: as long as the terminal itself is, the browser "
                                      "shows a lock screen with Take over; a click on it (and Yes) makes the browser the active view"))
HELPER_WEB_WORDS = ((" (when slurp is open in your browser)", ""), # (the helper's setup: it is)
                    ("From a terminal (not the browser):", "Where the browser does not open it:"),
                    ("From a terminal (not\nthe browser):", "Where the browser does not\nopen it:"))

def web_words(text, words=WEB_WORDS):
  """A text of the terminal's as a page of the web UI says it"""
  for old, new in words:
    text = text.replace(old, new)
  return text

TIPS = {"password": "the old one stops working", "extend": "how much longer it takes logins",
        "revoke": "no more logins, and its sessions end", "close": "the link stays (see the connection window)"}

def link_title(link):
  return f"Link {link.id}: {link.kind} · {link.title}" + (" · read only" if link.read_only else "")

def link_rows(link, this_view=False, session_here=False, now=None, host_key=None, web=False):
  """The state of a link, for its window: [(label, parts)]. this_view: the browser that looks came through it (a
  Cloudflare link: said at its address); session_here: one of its sessions is that browser's; host_key: (fingerprint,
  alias) of slurp's SSH server (None: asked here). web: for a page of the web UI: this_view: the page came through
  this link, said in the page's words at the address of a Cloudflare link, at the sessions of another (the page does
  not know which session is its own)"""
  relay, logins = link_state(link, now)
  started, valid = link_times(link, now)
  rows = [("Started", [started]), ("Valid", [valid]), ("Relay", [relay]), ("Logins", [logins])]
  if link.by_address:
    rows.append(("Address", [(link.url(), "bold"), *([(THIS_PAGE_ROW if web else THIS_VIEW_LINK, "bold")] if this_view else [])] if link.ready()
                 else one("comes when the tunnel is ready", "dim")))
  elif link.auth == "password":
    rows.append(("Password", one(link.password, "bold")))
  else:
    rows.append(("Login", one("with your public key only")))
  if not link.by_address:
    fingerprint, alias = host_key or (share.host_fingerprint(), share.host_alias())
    rows.append(("Host key", one(f"{fingerprint}  (your ssh shows it on the first connect, as {alias})")))
    live = link.live_sessions
    rows.append(("Sessions", [(f"{len(live)} open, {link.logins} logins so far" + (f", {link.failures} wrong passwords" if link.failures else ""), ""),
                              *([(THIS_PAGE_ROW, "bold")] if web and this_view else [(THIS_VIEW_SESSION, "bold")] if session_here else [])]))
  return rows

def commands_key(link):
  """What a link's commands depend on: they are built anew when it changes (an own relay gives its port only when
  it is ready; a new password)"""
  return (link.ready(), link.relay_port, link.password)

def helper_note(link, web=False):
  """What the helper's box says under its title (web: in a page of the web UI, which opens the link itself: decision
  11 of M4)"""
  if web:
    return (f"It {HELPER_DOES[link.kind]}. Open on my computer hands the link to this browser, which starts the helper on "
            "the computer the browser runs on. Nothing happens? Then the helper is not set up there: Set up the helper… "
            "(once), or Copy helper link and open it there by hand: Win+R on Windows, xdg-open 'link' on Linux.")
  return (f"It {HELPER_DOES[link.kind]}. In slurp's web view, Open on my computer hands the link to your browser, "
          "which starts the helper; from a terminal, copy the link and open it: Win+R on Windows, xdg-open 'link' "
          "on Linux. Set it up once on your computer: Set up the helper.")

def helper_possible(link):
  """The slurp helper can open the link (links/windows/winhelper.py)"""
  from .links.windows import winhelper
  return winhelper.available(link) is None

def shown_command(text):
  """A command as its box shows it: a long one cut (Copy has all of it)"""
  return text if len(text) <= 400 else f"{text[:90]} … ({len(text)} characters: use Copy)"

def link_commands(link, web_ui=True, web=False):
  """What a link's window shows to copy, once the link is ready: [(what, title, the text as shown, note)]: its password
  ("password"), then the commands for the user's own machine ("command 0", …: share.client_commands). what: the name
  a Copy asks its text by (copy_text). web: for a page of the web UI (web_words: "beside slurp's terminal", the
  terminal page as "slurp's terminal in the browser")"""
  out = []
  if link.auth == "password":
    out.append(("password", "Password", link.password, ""))
  for i, (title, text, note) in enumerate(share.client_commands(link, web_ui)):
    out.append((f"command {i}", web_words(title) if web else title, shown_command(text), web_words(note) if web else note))
  return out

def copy_text(link, what, web_ui=True, web=False):
  """What a Copy of a link's window puts on the clipboard -> (text, what it is called: "copied …"), or None: not
  there (any more). what: "password", "command <n>" (link_commands), "helper" (the slurp:// link of the slurp helper),
  "address" (a Cloudflare link's). Of the link itself: its masked copy gives dots. web: for a page of the web UI (a
  command is called what link_commands calls it there). A command only of a link that is ready (COMMANDS_WAIT)"""
  if what == "password":
    return (link.password, f"the password of link {link.id}") if link.auth == "password" else None
  if what == "helper":
    from .links.windows import winhelper
    return (winhelper.link_url(link), helper_label(link)) if winhelper.available(link) is None else None
  if what == "address":
    return (link.url(), f"the address of link {link.id}") if link.by_address and link.ready() else None
  if what.startswith("command "):
    if not link.ready(): # (its relay was lost meanwhile: a command with no port, or with the address that is gone)
      return None
    commands = share.client_commands(link, web_ui)
    try:
      title, text, _ = commands[int(what.split(" ", 1)[1])]
    except (ValueError, IndexError):
      return None
    return text, web_words(title) if web else title
  return None

def helper_label(link, why=None):
  """What the helper link is called when it is copied (why: it could not be opened on the user's computer)"""
  if why:
    return f"the helper link of link {link.id} ({why}: open it with Win+R, paste, Enter on Windows; xdg-open 'link' on Linux)"
  return f"the helper link of link {link.id} (Windows: Win+R, paste, Enter; Linux: xdg-open 'link')"

def revoke_question(link, this_view=False, web=False, phones=()):
  """Revoke asks -> (title, the message as parts, the button's label). this_view: the browser that looks came through
  the link (web: asked in a page of the web UI: this page did); phones: the phones signed in (those that came in through
  this link stay: named)"""
  live = len(link.live_sessions)
  message = [("No more logins with it" + (f", and its {live} open session{'s' if live != 1 else ''} end." if live else "."), ""),
             *phoneview.revoke_parts(link.id, phones)]
  if this_view:
    message.append(("\n\n" + (REVOKE_THIS_PAGE if web else REVOKE_THIS_VIEW), "bold red"))
  return f"Revoke link {link.id}", message, "Revoke"

def helper_setup(system, web=False):
  """The helper's setup for "Windows" or "Linux" (web: as a page of the web UI says it: slurp is open in the browser
  there) -> {"text": Markdown (with the host key of this slurp's server),
  "name": the setup file's, "where": what the setup command is pasted into, "copied": what the copied command is
  called, "downloading": what is said when the browser downloads the file}"""
  from .links import linux as linhelper
  from .links.windows import winhelper
  text, name, where = (HELPER_TEXT, winhelper.SETUP_NAME, "PowerShell") if system == "Windows" else (LINUX_TEXT, linhelper.SETUP_NAME, "a terminal")
  if web:
    text = web_words(text, HELPER_WEB_WORDS)
  return {"text": text.replace("{fingerprint}", share.host_fingerprint()).replace("{alias}", share.host_alias()), "name": name, "where": where,
          "copied": ("the setup command of the slurp helper (paste it into PowerShell)" if system == "Windows" else
                     "the setup command of the slurp helper for Linux (paste it into a terminal)"),
          "downloading": (f"Your browser downloads {name}: run it (More info → Run anyway, if Windows warns)" if system == "Windows" else
                          f"Your browser downloads {name}: run it in a terminal: sh ~/Downloads/{name}")}

def no_download(why):
  return f"no download: {why}. Copy the setup command instead."

# ---- the links of a tab and their sessions (the connection window's table; the web UI's web/linklist.py)
LINK_COLUMNS = ("Link", "Health", "What", "Started", "Valid", "Relay / client", "Logins / traffic", "Sessions")
LINKS_TITLE = "Links: shells and drives from your own terminal, web views of this slurp (click one)"
NO_LINKS = "Links: none. Shell → From your own terminal, Drive, or Web makes one."

def shown_links(links, tab, now=None):
  """The links a tab's table shows: its own (shells and drives for the user's own terminal) and the web links (this
  whole slurp: in the table of every tab), without those finished and closed for more than an hour"""
  now = now or time.time()
  return [l for l in links if (l.kind == "web" or l.tab == tab)
          and not (l.finished and l.relay_state == "closed" and now - l.created > 3600)]

def health_part(level, words):
  return (f"{'●' if level else '○'} {words}", HEALTH_STYLES[level] if level else "dim")

def pages_text(n):
  """How many pages of the web UI are open through a web link (decision 5 of M4)"""
  return f"{n} page{'s' if n != 1 else ''} of the web UI open"

def link_table(links, now=None, this_view_link=None, this_view=None, pages=None, web=False):
  """The rows of the table of links and sessions: [(key, cells)], each cell parts, in LINK_COLUMNS' order. A link's
  row: key "link|<id>"; under it its sessions, "session|<link id>|<session id>" (a drive: one row per folder, its
  newest session; the ones before it are its reconnects). this_view_link(link), this_view(session): the browser that
  looks came through it (None: no browser); pages: {a web link's id: the pages of the web UI open through it}. web:
  for a page of the web UI: this_view_link(link): the page came through it, marked in the link's row whatever its relay
  (the page does not know its session: this_view None); no "click: disconnect" (a page has a button for it)"""
  import humanize
  now = now or time.time()
  this_view_link, this_view = this_view_link or (lambda link: False), this_view or (lambda session: False)
  rows = []
  for link in links:
    relay, logins = link_state(link, now)
    started, valid = link_times(link, now)
    what = (f"{link.kind}: {link.tab}" if link.kind == "drive" else # (a drive's folders: its sessions)
            "web: this slurp (all tabs)" if link.kind == "web" else f"{link.kind}: {link.title}")
    open_pages = (pages or {}).get(link.id, 0) if link.kind == "web" else 0
    sessions = ("the address opens it (no logins)" if link.by_address else
                f"{len(link.live_sessions)} open, {link.logins} logins" + (f", {link.failures} wrong" if link.failures else ""))
    rows.append((f"link|{link.id}", [
      [(link.id, ""), *([(THIS_PAGE_MARK, "bold green")] if web and this_view_link(link) else
                         [(" ◀ this view", "bold green")] if not web and link.by_address and this_view_link(link) else [])],
      [health_part(*share.link_health(link))],
      [(link.kind if link.kind in ("drive", "shell", "web") else "", "icon"), (what + (" (read only)" if link.read_only else ""), "")],
      [started], [valid], [relay], [logins],
      [(sessions + (f" · {pages_text(open_pages)}" if open_pages else ""), "")]]))
    sessions = [s for s in link.sessions if s.kind]
    if link.kind == "drive":
      # one row per folder: its newest session; the ones before it are its reconnects (sshfs, the helper reconnect)
      groups = {}
      for s in sessions:
        groups.setdefault(s.path or f"?{s.id}", []).append(s) # (a folder not known yet: a row of its own)
      shown = [(group[-1], group[:-1]) for group in groups.values()]
    else:
      shown = [(s, []) for s in sessions]
    for s, before in shown:
      duration = int((s.ended or now) - s.started)
      here = s.ended is None and this_view(s)
      level, words = share.session_health(s)
      recent = [b for b in before[1:] + [s] if now - b.started < share.UNSTABLE] if before else []
      if s.ended is None and recent and level == "good":
        level, words = "warn", f"unstable: reconnected {len(recent)}× in {share.UNSTABLE // 60} min"
      state = f"{'open' if s.ended is None else 'ended'} · {duration // 60}:{duration % 60:02d}"
      dim = "" if s.ended is None else "dim"
      rows.append((f"session|{link.id}|{s.id}", [
        [(f"  └ {s.id}", ""), *([(" ◀ this view", "bold green")] if here else [])],
        [health_part(level, words)],
        [(f"{s.path or '(folder not known yet)'} · {state}" if link.kind == "drive" else f"{s.kind} {state}", ""),
         *([(f" · reconnected {len(before)}×", "yellow")] if before else [])],
        [(f"{clock(s.started, now)}", dim)], [],
        [(f"{s.client or 'client ?'}" + (f", key {s.key[:20]}…" if s.key else ""), dim)],
        [(f"{humanize.naturalsize(s.bytes_in)} in, {humanize.naturalsize(s.bytes_out)} out" + (f", {s.term} {s.size[0]}×{s.size[1]}" if s.term else ""), dim)],
        [("click: disconnect", "red")] if s.ended is None and not web else []]))
  return rows

def row_of(key):
  """A row's key -> ("link", the link's id, None) or ("session", the link's id, the session's id)"""
  kind, link_id, *rest = key.split("|")
  return kind, link_id, rest[0] if rest else None

def disconnect_question(session, this_view=False, web=False):
  """Disconnect of a session asks -> (title, the message as parts, the button's label). this_view: it is the session
  of the browser that looks (web: asked in a page of the web UI: the page came through the session's link)"""
  link = session.link
  message = [(f"End the {session.kind} of link {link.id} ({link.title}) from {session.client or 'a client'}?"
              + (" A mounted drive fails until it is unmounted." if session.kind == "drive" else ""), "")]
  if this_view:
    message.append(("\n\n" + (DISCONNECT_THIS_PAGE if web else DISCONNECT_THIS_VIEW), "bold red"))
  return f"Disconnect session {session.id}", message, "Disconnect"

# ---- what happens to a link, as notifications
def link_notice(kind, link, session, message):
  """What an event of a link (ShareManager's) says -> (message, severity, seconds), None: nothing. "relay": only that
  it is lost (the caller says it once per loss)"""
  what = f"link {link.id} ({link.title})"
  if kind == "login":
    return f"{session.kind} opened through {what}" + (f", key {session.key}" if session.key else ""), "information", 8
  if kind == "failure":
    return f"{what}: {message}", "warning", 8
  if kind == "locked":
    return f"{what} locked after {share.MAX_FAILURES} wrong passwords", "error", 15
  if kind == "ended" and session is not None and session.kind:
    return f"{session.kind} through {what} ended", "information", 4
  if kind == "relay" and link.relay_state == "broken":
    return f"{what}: {'Tailscale' if link.tailscale else 'relay lost'}: {message}", "warning", 10
  if kind == "closed" and message != "revoked":
    return f"{what} takes no more logins: {message}", "information", 5
  return None

CHANGES = ("created", "extended", "password", "revoked") # (what someone did to a link: every view hears it)

def by_text(by):
  """Who did it, in words: by None: the user at slurp's terminal; else a page of the web UI, by the id of the web
  link its browser came through ("": not known)"""
  if phone_id(by) is not None:
    return phoneview.FROM
  return "in slurp's terminal" if by is None else f"from a browser (through web link {by})" if by else "from a browser"

def change_notice(kind, link, by=None):
  """What every view hears when someone made, extended or revoked a link or gave it a new password (decision 2 of
  M4) -> (message, severity, seconds). Never its password or its token"""
  what = f"{'web ' if link.kind == 'web' else ''}link {link.id} ({link.title})"
  if kind == "created":
    lifetime = "until slurp quits" if link.expires is None else f"until {end_text(link.expires)}"
    return f"{what} made {by_text(by)}: {lifetime}", "warning" if link.kind == "web" else "information", 10
  if kind == "extended":
    return f"{what} extended {by_text(by)}: until {end_text(link.expires)}", "warning" if link.kind == "web" else "information", 10
  if kind == "password":
    return f"{what} got a new password {by_text(by)}: the old one stops working", "information", 8
  return f"{what} revoked {by_text(by)}", "information", 8

# ---- a tab's drive on the machine slurp runs on (links/mounts.py)
DRIVE_STATES_SHOWN = ("mounting", "mounted", "broken", "reconnecting") # (the footer names these)

def drive_data(drive):
  """A drive as plain data (made where the drive may be read: on the app's loop): what the functions below take"""
  c = drive.cluster.connection
  return {"state": drive.state, "path": drive.path, "read_only": drive.read_only, "remote": drive.remote, "error": drive.error,
          "messages": tuple(drive.messages[-3:]), "started": drive.started, "mounted_at": drive.mounted_at,
          "source": drive.source, "server": drive.server, "foreign": tuple(drive.foreign) if drive.foreign else None,
          "attempts": drive.attempts, "retry_at": drive.retry_at, "pid": drive.proc.pid if drive.proc is not None else None,
          "tab_ready": c is not None and bool(c.ready), "keep": getattr(drive, "keep", True)}

def drive_state_text(d, now=None):
  """The state of a drive on the machine slurp runs on in words, as parts (d: drive_data)"""
  now = now or time.time()
  state, path = d["state"], d["path"]
  if state == "mounted":
    since = f" since {datetime.fromtimestamp(d['mounted_at']):%H:%M:%S}" if d["mounted_at"] else ""
    return one(f"mounted at {path}{since}" + (" (read only)" if d["read_only"] else ""), "bold green")
  if state == "mounting":
    return one(f"connecting … {now - d['started']:.0f} s ({path})", "yellow")
  if state == "broken":
    return one(f"mounted at {path}, but the files do not answer (connection lost? sshfs reconnects when the "
               "tab is connected again; or Remount)", "bold red")
  if state == "unmounting":
    return one("unmounting …", "yellow")
  if state == "reconnecting":
    waiting = "waiting for the session of the tab" if not d["tab_ready"] else f"next attempt in {max(0, d['retry_at'] - now):.0f} s"
    return one(f"connection lost: mounted again when the tab is connected ({waiting}"
               + (f", attempt {d['attempts']}" if d["attempts"] else "") + ")", "bold yellow")
  if state == "failed":
    return one(f"failed: {d['error']}", "red")
  if state == "foreign":
    source, kind = d["foreign"] or ("?", "?")
    return one(f"{path}: mounted, but not by slurp ({source}, {kind})", "yellow")
  return one(f"not mounted (path {path})", "dim")

def drive_rows(d, now=None):
  """The drive section of the connection window: [(label, parts)]"""
  rows = [("State", drive_state_text(d, now)), ("Path", one(d["path"] + (" (read only)" if d["read_only"] else "")))]
  if d["source"]:
    rows.append(("Files", one(f"{d['source']}, through the session of this tab (sshfs"
                              + (f", {d['server']}" if d["server"] else ", the cluster's sftp") + ")")))
  if d["pid"] is not None:
    rows.append(("sshfs", one(f"pid {d['pid']}, started {datetime.fromtimestamp(d['started']):%H:%M:%S}"
                              + (", reconnects by itself when the session is back" if d["state"] == "broken" else ""))))
  if d["messages"] and d["state"] in ("failed", "broken", "mounting"):
    rows.append(("Messages", one("\n".join(d["messages"]), "dim")))
  return rows

def drive_buttons(d):
  """Which buttons of the drive section fit its state: {"mount", "unmount", "remount", "force": bool}"""
  state, ours = d["state"], d["pid"] is not None
  return {"mount": state in ("unmounted", "failed"), "unmount": state in ("mounted", "mounting", "broken", "reconnecting", "foreign"),
          "remount": ours and state in ("mounted", "broken"), "force": state in ("mounted", "broken", "foreign")}

DRIVE_TIPS = {"mount": "choose the path and mount (Drive, F)", "remount": "unmount and mount again (e.g. when it does not answer)",
              "force": "also when files are in use (lazy: it goes when they are closed)"}

def force_question(d):
  """Force unmount asks -> (title, message, the button's label)"""
  return ("Force unmount", f"Unmount {d['path']} even if files are in use there? "
          "Programs using them get errors; it is gone when they close them.", "Force unmount")

# the window Map a directory (the terminal's DriveScreen; the web UI's web/drive.py)
DRIVE_HERE_TEXT = ("sshfs through the session of this tab (no login); slurp shows its state in the connection window "
                   "and unmounts it when it quits.")
DRIVE_OWN_TITLE = "On your own machine"
DRIVE_OWN_TEXT = ("A link: sshfs on Linux and macOS, SSHFS-Win on Windows, WinSCP, file managers; wherever your "
                  "machine is (through a relay).")
DRIVE_FIELD_TIPS = {"place": "the directory of the cluster: home, scratch, project, …",
                    "remote": "the directory of the cluster to map (~ and relative paths: in your home); remembered for this tab",
                    "path": "an empty or new directory on the machine slurp runs on; remembered for this tab"}
DRIVE_KEEP_LABEL = "Keep mapped"
DRIVE_KEEP_TEXT = ("mounted again whenever slurp starts and this tab is connected, until you unmount it or close the "
                   "tab (it goes through slurp's session: while slurp does not run, it is not there)")
LOCAL_TAB = "this is the local tab: its files are already on the machine slurp runs on"
NO_PATH = "give a path"
NO_SFTP = "no sftp-server on the machine slurp runs on: a drive is not possible" # (a drive link of the local tab)

def drive_title(name):
  return f"Map a directory: {name}"

def drive_here_title(hostname=None):
  return f"On the machine slurp runs on ({hostname or socket.gethostname()})"

def drive_here_text(local_reason=None):
  return DRIVE_HERE_TEXT + (f"\nNot possible: {local_reason}" if local_reason else "")

def local_reason(cluster):
  """Why the tab cannot have a drive on the machine slurp runs on (None: it can)"""
  from .links import mounts
  return LOCAL_TAB if not cluster.destination else mounts.available()

def place_of(remote, places, home):
  """The entry of the place list for the path typed in: its place, or OTHER_PLACE (places: [(label, path)], none
  yet: the home)"""
  remote = (remote or "").strip().rstrip("/") or "/"
  return remote if remote in [path for _, path in (places or [("Home", home)])] else OTHER_PLACE

def drive_ours(d):
  """The window's Unmount in place of Mount here, its fields not to change: something of slurp's is mounted, or
  being mounted or unmounted"""
  return d["state"] in ("mounting", "mounted", "broken", "unmounting", "reconnecting")

def no_directory(remote, name):
  return f"{remote} is no directory on {name}"

def drive_error(name, err):
  return f"drive of {name}: {err}"

def no_links():
  """The snapshot of links and drives (ui/webcore_links.py) before the first one is built, or of a core without links"""
  return {"links": (), "pages": {}, "drives": {}, "footer": {None: []}, "deadline": None, "host_key": None, "host": "",
          "can_link": "", "can_web": "", "web_ui": True}

# ---- the footer: open links and sessions, the drives (they must stay visible)
def footer_parts(active, live, drives):
  """active: the links still taking logins or with sessions, live: their open sessions (their numbers), drives:
  [(path, state)] of the drives -> parts ([]: nothing to say): " · ⇄ 2 links, 1 session open", " · ⛁ path (…)" each"""
  parts = []
  if active:
    parts.append((f" · ⇄ {active} link{'s' if active != 1 else ''}" + (f", {live} session{'s' if live != 1 else ''} open" if live else ""),
                  "bold magenta"))
  for path, state in drives:
    if state in DRIVE_STATES_SHOWN:
      parts.append((f" · ⛁ {path}" + {"mounting": " …", "broken": " (not answering)", "reconnecting": " (reconnecting)"}.get(state, ""),
                    "bold red" if state in ("broken", "reconnecting") else "bold magenta"))
  return parts
