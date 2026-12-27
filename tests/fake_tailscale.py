"""A stand-in for the tailscale command (tests/unit/test_tailscale.py): what it answers is a JSON file (the path in
$FAKE_TAILSCALE): {"status": what status --json says, "prefs": debug prefs, "serve": the serve configuration, "fail":
{subcommand: stderr: it fails}, "calls": every call (appended)}. serve --service=… --bg sets the service's
configuration, serve clear removes it; serve --https=P <target> (the foreground) adds a "Foreground" entry, prints the
address and runs until it is ended (then the entry goes, as Tailscale drops it)."""
import fcntl
import json
import os
import signal
import sys
import time

PATH = os.environ["FAKE_TAILSCALE"]


def change(fn):
  with open(PATH + ".lock", "w") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    with open(PATH) as f:
      data = json.load(f)
    out = fn(data)
    with open(PATH + ".part", "w") as f:
      json.dump(data, f)
    os.replace(PATH + ".part", PATH) # (a test looks at it meanwhile: never at half a file)
    return out

def entry(port, target, host):
  return {"TCP": {str(port): {"HTTPS": True}}, "Web": {f"{host}:{port}": {"Handlers": {"/": {"Proxy": target}}}}}


def main(args):
  data = change(lambda d: d.setdefault("calls", []).append(args) or d)
  failing = data.get("fail", {}).get(" ".join(args[:2])) or data.get("fail", {}).get(args[0] if args else "")
  if failing:
    print(failing, file=sys.stderr)
    return 1
  if args == ["version"]:
    print("1.99.0\n  tailscale commit: fake")
  elif args == ["status", "--json"]:
    print(json.dumps(data["status"]))
  elif args == ["debug", "prefs"]:
    print(json.dumps(data.get("prefs", {})))
  elif args == ["serve", "status", "--json"]:
    print(json.dumps(data.get("serve", {})))
  elif args[:2] == ["serve", "clear"]:
    change(lambda d: d.setdefault("serve", {}).setdefault("Services", {}).pop(args[2], None))
  elif args[0] == "serve" and any(a.startswith("--service=") for a in args):
    service = next(a for a in args if a.startswith("--service=")).split("=", 1)[1]
    suffix = data["status"]["CurrentTailnet"]["MagicDNSSuffix"]
    change(lambda d: d.setdefault("serve", {}).setdefault("Services", {}).__setitem__(service, entry(443, args[-1], f"{service[4:]}.{suffix}")))
  elif args[0] == "serve" and any(a.startswith("--https=") for a in args):
    port = int(next(a for a in args if a.startswith("--https=")).split("=", 1)[1])
    host = data["status"]["Self"]["DNSName"].rstrip(".")
    key, ends = str(os.getpid()), {signal.SIGTERM, signal.SIGINT}
    def gone(*_):
      change(lambda d: d.get("serve", {}).get("Foreground", {}).pop(key, None))
      sys.exit(0)
    signal.pthread_sigmask(signal.SIG_BLOCK, ends) # (its end may come as soon as the entry is there: the entry goes with it all the same)
    change(lambda d: d.setdefault("serve", {}).setdefault("Foreground", {}).__setitem__(key, entry(port, args[-1], host)))
    for s in ends:
      signal.signal(s, gone)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, ends)
    print(f"Available within your tailnet:\n\nhttps://{host}" + ("" if port == 443 else f":{port}") + f"/\n|-- proxy {args[-1]}\n\nPress Ctrl+C to exit.", flush=True)
    while True:
      time.sleep(0.2)
  else:
    print(f"fake tailscale: no {' '.join(args)}", file=sys.stderr)
    return 2
  return 0


if __name__ == "__main__":
  sys.exit(main(sys.argv[1:]))
