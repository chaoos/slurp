"""Links through Tailscale: the machine slurp runs on is in the user's tailnet (Tailscale installed and logged in
there, by the user: slurp installs nothing), and the links go through it, to the user's own devices only (the
tailnet's access rules apply; WireGuard end to end, no third party reads what passes).

A web link takes one of three ways, the first that works here unless one is chosen:
- "service": a Tailscale Service the machine may host (the tailnet's admin defined it and approved the machine) and
  that has no configuration yet: slurp configures it (tailscale serve --service=svc:<name>), at
  https://<name>.<tailnet>/, and clears it when the link ends. A service with a configuration slurp did not make is
  never touched. slurp writes down which it configured (in its state directory), so that a slurp that crashed
  clears them at its next start.
- "name": the machine's own name, https://<machine>.<tailnet>:<port>/: tailscale serve in the foreground, a process
  of slurp's (Tailscale drops its configuration when the process ends, however it ends). It needs the user to be
  Tailscale's operator (sudo tailscale set --operator=$USER) and HTTPS certificates in the tailnet.
- "address": the machine's tailnet address, http://<machine>.<tailnet>:<port>/ (or its 100.x address without
  MagicDNS): slurp listens on that address and passes what comes to the web view. Nothing but Tailscale running is
  needed; plain HTTP, inside WireGuard.
Shells and drives: slurp's SSH server listens on the tailnet address; the client connects to the machine's name.

slurp uses tailscale from the config ("tailscale": a path), else from PATH (on macOS also the app's own)."""

import getpass
import json
import os
import shutil
import subprocess
import sys

from ..config import load_config

RELAY = "tailscale"
WAYS = ("service", "name", "address")
WAY_LABELS = {"": "automatic", "service": "a Tailscale Service", "name": "this machine's name (HTTPS)",
              "address": "this machine's tailnet address (HTTP)"}
DOWNLOAD = "https://tailscale.com/download"
NOT_INSTALLED = (f"Tailscale is not installed on the machine slurp runs on. Install it there ({DOWNLOAD}) and log in "
                 "(sudo tailscale up), or set \"tailscale\" in the config to where it is; slurp installs nothing itself.")
MAC_APP = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
SERVICE_PORT = 443
NAME_PORTS = (443, 8443, *range(8444, 8500)) # (the ports tried for a link at the machine's name)
PHONE_PORTS = range(8500, 8520) # (... for the phones signed in: of their own, so that no web link has their port when slurp starts)
TIMEOUT = 20


class Unavailable(Exception):
  """Tailscale cannot carry links here: why (in words)"""


def binary():
  """The tailscale command to use, or None"""
  configured = str(load_config().get("tailscale") or "")
  if configured:
    path = os.path.expanduser(configured)
    return path if os.access(path, os.X_OK) else None
  found = shutil.which("tailscale")
  if found:
    return found
  return MAC_APP if os.access(MAC_APP, os.X_OK) else None

def run(*args, timeout=TIMEOUT):
  """tailscale <args> (blocking) -> (exit code, stdout, stderr); Unavailable: there is none"""
  path = binary()
  if path is None:
    configured = load_config().get("tailscale")
    raise Unavailable(f"the tailscale of the config ({configured}) is not an executable file" if configured else NOT_INSTALLED)
  try:
    done = subprocess.run([path, *args], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
  except subprocess.TimeoutExpired:
    raise Unavailable(f"tailscale {args[0]} did not answer within {timeout} s") from None
  except OSError as e:
    raise Unavailable(f"cannot run tailscale: {e}") from None
  return done.returncode, done.stdout, done.stderr

def version():
  """Its version ("" if there is none)"""
  try:
    code, out, _ = run("version", timeout=10)
  except Unavailable:
    return ""
  return out.splitlines()[0].strip() if code == 0 and out.strip() else ""

def first_line(text, fallback):
  lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
  return lines[0] if lines else fallback

def operator():
  """The user may change Tailscale's serve configuration: root, or Tailscale's operator"""
  if hasattr(os, "geteuid") and os.geteuid() == 0:
    return True
  try:
    code, out, _ = run("debug", "prefs")
    return code == 0 and (json.loads(out).get("OperatorUser") or "") == getpass.getuser()
  except (Unavailable, ValueError):
    return False

def state():
  """What Tailscale is here (blocking): {"dns": the machine's name in the tailnet ("" without MagicDNS), "ip": its
  IPv4 address, "https": HTTPS certificates for its name, "services": the services it may host, "suffix": the
  tailnet's domain, "operator": the user may serve}; Unavailable: not installed, not running, not logged in"""
  code, out, err = run("status", "--json")
  try:
    data = json.loads(out) if out.strip() else {}
  except ValueError:
    data = {}
  backend = data.get("BackendState") or ""
  if backend != "Running":
    if backend in ("NeedsLogin", "NoState", "Stopped") or "logged out" in (err or "").lower():
      raise Unavailable("Tailscale is not logged in on the machine slurp runs on: log it in there (sudo tailscale up)")
    said = first_line(err, backend)
    if said.startswith("failed to connect to local") and "appears to be running as" not in said: # (nothing runs that "up" could ask)
      raise Unavailable("Tailscale is not running on the machine slurp runs on: "
                        + ("start it there (sudo systemctl start tailscaled)" if "systemctl start tailscaled" in said
                           else "start it there (the Tailscale app, or its daemon tailscaled)" if sys.platform == "darwin" else "start its daemon there (tailscaled)"))
    raise Unavailable("Tailscale is not running on the machine slurp runs on" + (f" ({said})" if said else "") + ": start it there (sudo tailscale up)")
  me = data.get("Self") or {}
  dns = (me.get("DNSName") or "").rstrip(".")
  ips = [ip for ip in me.get("TailscaleIPs") or [] if ":" not in ip]
  if not ips:
    raise Unavailable("Tailscale has no IPv4 address for the machine slurp runs on")
  caps = me.get("Capabilities") or []
  suffix = ((data.get("CurrentTailnet") or {}).get("MagicDNSSuffix") or data.get("MagicDNSSuffix") or "").rstrip(".")
  return {"dns": dns, "ip": ips[0], "https": bool(dns) and dns in (data.get("CertDomains") or []),
          "services": sorted(c.removeprefix("services/") for c in caps if c.startswith("services/")) if "service-host" in caps else [],
          "suffix": suffix, "operator": operator()}

CACHE = 5 # seconds a state() is used again (a setup asks at each change of its fields)
_cached = (0.0, None, None)

def state_cached():
  """state(), at most CACHE seconds old"""
  global _cached
  import time
  when, found, why = _cached
  if time.monotonic() - when > CACHE:
    try:
      found, why = state(), None
    except Unavailable as e:
      found, why = None, e
    _cached = (time.monotonic(), found, why)
  if why is not None:
    raise why
  return found

_config_cached = (0.0, None)

def serve_config_cached():
  """serve_config(), at most CACHE seconds old (what a setup shows: a link takes it anew)"""
  global _config_cached
  import time
  when, config = _config_cached
  if config is None or time.monotonic() - when > CACHE:
    config = serve_config()
    _config_cached = (time.monotonic(), config)
  return config

def serve_config():
  """Tailscale's serve configuration of this machine (blocking) -> {"Services": …, "TCP": …, "Foreground": …}"""
  code, out, err = run("serve", "status", "--json")
  if code != 0:
    raise Unavailable(f"tailscale serve status: {first_line(err or out, f'exit {code}')}")
  try:
    return json.loads(out) if out.strip() else {}
  except ValueError:
    return {}

def service_name(name):
  return name if name.startswith("svc:") else f"svc:{name}"

def proxy_of(config, service):
  """Where a service's configuration passes its HTTPS port to ("" if it has none), None: it has another one"""
  entry = (config.get("Services") or {}).get(service_name(service))
  if not entry:
    return ""
  targets = [h.get("Proxy") for web in (entry.get("Web") or {}).values() for h in (web.get("Handlers") or {}).values()]
  return targets[0] if len(targets) == 1 and set((entry.get("TCP") or {})) == {str(SERVICE_PORT)} else None

def free_services(found, config):
  """The services this machine may host that have no configuration (slurp may take them), "slurp" first"""
  free = [s for s in found["services"] if not (config.get("Services") or {}).get(service_name(s))]
  return sorted(free, key=lambda s: (s != "slurp", s))

def used_ports(config):
  """The ports the machine's own serve configuration (and every foreground one) takes"""
  ports = {int(p) for p in (config.get("TCP") or {}) if str(p).isdigit()}
  for entry in (config.get("Foreground") or {}).values():
    ports |= {int(p) for p in (entry.get("TCP") or {}) if str(p).isdigit()}
  return ports

def ways(found, config):
  """[(way, detail, why not: "" if it works here)] for a web link; detail: the service ("service"), else "" """
  free = free_services(found, config)
  taken = [s for s in found["services"] if s not in free]
  if not found["services"]:
    service = ("service", "", "the tailnet's admin has not approved this machine for a Tailscale Service")
  elif not free:
    service = ("service", "", f"every service this machine may host has a configuration slurp did not make ({', '.join(taken)}): "
                              "slurp does not touch it")
  elif not found["operator"]:
    service = ("service", free[0], NOT_OPERATOR)
  else:
    service = ("service", free[0], "")
  if not found["operator"]:
    name = ("name", "", NOT_OPERATOR)
  elif not found["https"]:
    name = ("name", "", "the tailnet has no HTTPS certificates (its admin turns them on: DNS, HTTPS Certificates)")
  else:
    name = ("name", "", "")
  return [service, name, ("address", "", "")]

NOT_OPERATOR = f"you are not Tailscale's operator on this machine (sudo tailscale set --operator={getpass.getuser()})"

def choose(way, found, config):
  """The way a web link takes: (way, service or "") for the setting's way ("": the first that works; "service/<name>":
  that service); Unavailable: that way does not work here"""
  wanted, _, service = way.partition("/")
  options = ways(found, config)
  if not wanted:
    return next((w, d) for w, d, why in options if not why)
  if wanted not in WAYS:
    raise Unavailable(f"Tailscale: no way {wanted!r} (service, name, address)")
  _, detail, why = next(o for o in options if o[0] == wanted)
  if wanted == "service" and service:
    if service not in found["services"]:
      raise Unavailable(f"this machine may not host the service {service}")
    if service not in free_services(found, config):
      raise Unavailable(f"the service {service} has a configuration slurp did not make: slurp does not touch it")
    detail = service
  if why:
    raise Unavailable(why)
  return wanted, detail

def host_of(found):
  """The name the client connects to: the machine's in the tailnet, else its address"""
  return found["dns"] or found["ip"]

# ---- services slurp configured: written down, cleared at the end (also after a crash, at the next start)
def records_path(make=False):
  from ..private import make_state_dir, state_dir
  return os.path.join(make_state_dir() if make else state_dir(), "tailscale-services.json")

def records():
  """{service: {"port", "link", "pid"}} of the services slurps configured (and have not cleared yet)"""
  try:
    with open(records_path()) as f:
      data = json.load(f)
    return data if isinstance(data, dict) else {}
  except (OSError, ValueError):
    return {}

def write_records(data):
  path = records_path(make=True)
  part = path + ".part"
  fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
  with os.fdopen(fd, "w") as f:
    json.dump(data, f)
  os.replace(part, path)

def record(service, port, link):
  data = records()
  data[service] = {"port": port, "link": link, "pid": os.getpid()}
  write_records(data)

def forget(service):
  data = records()
  if data.pop(service, None) is not None:
    write_records(data)

def target(port):
  return f"http://127.0.0.1:{port}"

def serve_service(service, port):
  """Configure the service to pass to the web view's port (blocking) -> "" or why not"""
  code, out, err = run("serve", f"--service={service_name(service)}", f"--https={SERVICE_PORT}", "--bg", "--yes", target(port))
  return "" if code == 0 else f"tailscale serve: {first_line(err or out, f'exit {code}')}"

def clear_service(service, port):
  """Clear the service's configuration if it still is slurp's (passes to that port) (blocking) -> whether it did"""
  try:
    if proxy_of(serve_config(), service) != target(port):
      return False
    code, _, _ = run("serve", "clear", service_name(service))
    return code == 0
  except Unavailable:
    return False

def alive(pid):
  try:
    os.kill(int(pid), 0)
    return True
  except (OSError, ValueError, TypeError):
    return False

def clear_stale():
  """Clear the services a slurp that is gone configured (it crashed, or was killed) (blocking)"""
  data = records()
  stale = {s: r for s, r in data.items() if not alive(r.get("pid")) or r.get("pid") == os.getpid()}
  for service, entry in stale.items():
    clear_service(service, entry.get("port"))
    forget(service)
  return list(stale)

# sh: the command ends once sh's own stdin does, i.e. slurp did, however (macOS: a process cannot ask the system for that)
WATCHED = 'exec 3<&0; "$@" </dev/null 3<&- & p=$!; { cat <&3 >/dev/null; kill $p; } >/dev/null 2>&1 & trap "kill $p" TERM INT; wait $p'

def name_argv(port, web_port):
  """The foreground tailscale serve of a link at the machine's name"""
  return [binary() or "tailscale", "serve", f"--https={port}", "--yes", target(web_port)]
