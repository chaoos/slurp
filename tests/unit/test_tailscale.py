"""Links through Tailscale (links/tailscale.py, links/share.py, linkview.py), against a stand-in tailscale command
(tests/fake_tailscale.py): not installed, not logged in; the ways of a web link and which one is taken; a web link by
a Tailscale Service (configured, watched, cleared at its end; one slurp did not configure is never touched; one a slurp
that is gone configured is cleared at the next start), by the machine's name (tailscale serve in the foreground, a
free port, gone with the link), by the tailnet address (passed to the web view); a shell through the tailnet address;
what the setup says."""
import asyncio
import fcntl
import json
import os
import shutil
import subprocess
import sys
import types

import pytest

from slurp import linkview as LV, phoneview
from slurp.config import update_config
from slurp.links import share, tailscale

HERE = os.path.dirname(os.path.abspath(__file__))
SUFFIX = "tail1234.ts.net"
DNS = f"box.{SUFFIX}"


def status(backend="Running", services=("slurp", "plots"), https=True, ip="127.0.0.1"):
  caps = ["https", *(["service-host"] if services else []), *(f"services/{s}" for s in services)]
  return {"BackendState": backend, "Self": {"DNSName": DNS + ".", "TailscaleIPs": [ip, "fd7a::1"], "Capabilities": caps},
          "CertDomains": [DNS] if https else [], "CurrentTailnet": {"MagicDNSSuffix": SUFFIX}}


class Fake:
  """The stand-in's answers and what it was asked"""
  def __init__(self, path):
    self.path = path

  def set(self, **data):
    with open(self.path + ".lock", "w") as lock: # (as fake_tailscale.py: its processes change the file too)
      fcntl.flock(lock, fcntl.LOCK_EX)
      current = self.read() if os.path.exists(self.path) else {}
      with open(self.path + ".part", "w") as f:
        json.dump({**current, **data}, f)
      os.replace(self.path + ".part", self.path)
    tailscale._cached, tailscale._config_cached = (0.0, None, None), (0.0, None)

  def read(self):
    with open(self.path) as f:
      return json.load(f)

  def calls(self):
    return self.read().get("calls", [])

  def services(self):
    return self.read().get("serve", {}).get("Services", {})


@pytest.fixture
def fake(tmp_path, monkeypatch):
  wrapper = tmp_path / "tailscale"
  wrapper.write_text(f"#!/bin/sh\nexec {sys.executable} {os.path.join(os.path.dirname(HERE), 'fake_tailscale.py')} \"$@\"\n")
  wrapper.chmod(0o755)
  monkeypatch.setenv("FAKE_TAILSCALE", str(tmp_path / "tailscale.json"))
  update_config(tailscale=str(wrapper))
  f = Fake(str(tmp_path / "tailscale.json"))
  f.set(status=status(), prefs={"OperatorUser": __import__("getpass").getuser()}, serve={})
  return f


def run(coro):
  return asyncio.run(coro)

async def until(cond, t=10):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()

async def web_server():
  """A stand-in web view: says what it was asked for"""
  async def handle(reader, writer):
    head = await reader.readuntil(b"\r\n\r\n")
    body = b"web view: " + head.split(b"\r\n")[0]
    writer.write(b"HTTP/1.0 200 OK\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
    await writer.drain()
    writer.close()
  return await asyncio.start_server(handle, "127.0.0.1", 0)

def web_link(relay="tailscale", port=0):
  return share.Link("web", "this slurp", "", lambda: [], relay=relay, web_port=port, web_token="TOKEN", expiry=600)

async def ended(manager, link):
  manager.revoke(link)
  for _ in range(100):
    manager.tick()
    if link.relay_state in ("closed", "broken") and (link.task is None or link.task.done()):
      break
    await asyncio.sleep(0.05)
  await manager.stopped()


def test_not_installed_and_not_running(check, monkeypatch, fake):
  update_config(tailscale="")
  which = shutil.which
  monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "tailscale" else which(name, *a, **k))
  monkeypatch.setattr(tailscale, "MAC_APP", "/nonexistent")
  tailscale._cached = (0.0, None, None)
  parts, public, relay = LV.setup_warning("web", "tailscale")
  check("not installed: the note says to install it (slurp installs nothing), red; Create refused", relay == "" and not public
        and parts == [(tailscale.NOT_INSTALLED, "red")] and "https://tailscale.com/download" in tailscale.NOT_INSTALLED, parts)
  with pytest.raises(ValueError, match="not installed"):
    LV.relay_from("tailscale")
  check("…the choice is offered all the same (the note is its box)", "tailscale" in [r[0] for r in LV.relay_choices("shell")]
        and "tailscale" in [r[0] for r in LV.relay_choices("web")])
  update_config(tailscale=str(fake.path).replace(".json", ""))
  fake.set(status=status(backend="NeedsLogin"))
  parts, _, relay = LV.setup_warning("shell", "tailscale")
  check("not logged in: said", relay == "" and "not logged in" in LV.plain(parts) and "sudo tailscale up" in LV.plain(parts), parts)
  fake.set(status=status(backend="Stopped"))
  check("not running: said", "not logged in" in LV.plain(LV.setup_warning("web", "tailscale")[0]))
  why = "failed to connect to local tailscaled; it doesn't appear to be running"
  mac = "failed to connect to local Tailscale service; is Tailscale running?"
  for platform, said, how in (("linux", why + " (sudo systemctl start tailscaled ?)", "start it there (sudo systemctl start tailscaled)"),
                              ("linux", why, "start its daemon there (tailscaled)"),
                              ("darwin", mac, "start it there (the Tailscale app, or its daemon tailscaled)")): # (Homebrew's comes without the app)
    monkeypatch.setattr(tailscale, "run", lambda *a, said=said, **k: (1, "", said + "\n"))
    monkeypatch.setattr(tailscale.sys, "platform", platform)
    with pytest.raises(tailscale.Unavailable) as e:
      tailscale.state()
    check(f"its daemon does not run, {platform}: what starts it, not \"tailscale up\", which asks it", str(e.value) == f"Tailscale is not running on the machine slurp runs on: {how}",
          e.value)
    check("…the command to copy", phoneview.command(str(e.value)) == ("sudo systemctl start tailscaled" if "systemctl" in how else ""), phoneview.command(str(e.value)))


def test_the_ways(check, fake):
  found = tailscale.state()
  check("what Tailscale is here", found == {"dns": DNS, "ip": "127.0.0.1", "https": True, "services": ["plots", "slurp"],
                                            "suffix": SUFFIX, "operator": True}, found)
  check("automatic: a free service, slurp's own name first", tailscale.choose("", found, {}) == ("service", "slurp"))
  config = {"Services": {"svc:slurp": {"TCP": {"443": {}}, "Web": {}}}}
  check("…a service with a configuration slurp did not make is not free: the next one", tailscale.choose("", found, config) == ("service", "plots"))
  config["Services"]["svc:plots"] = {"TCP": {"443": {}}}
  check("…none free: the machine's name", tailscale.choose("", found, config) == ("name", ""))
  with pytest.raises(tailscale.Unavailable, match="slurp does not touch it"):
    tailscale.choose("service/slurp", found, config)
  check("…the way chosen: that one", tailscale.choose("address", found, config) == ("address", "")
        and tailscale.choose("service/plots", found, {}) == ("service", "plots"))
  plain = dict(found, operator=False)
  check("not Tailscale's operator: only the tailnet address", tailscale.choose("", plain, {}) == ("address", "")
        and all("operator" in why for w, _, why in tailscale.ways(plain, {})[:2]), tailscale.ways(plain, {}))
  nocert = dict(found, https=False, services=[])
  ways = tailscale.ways(nocert, {})
  check("no HTTPS certificates, no service: the address; why the others do not work", tailscale.choose("", nocert, {}) == ("address", "")
        and "HTTPS certificates" in ways[1][2] and "not approved" in ways[0][2], ways)
  check("the ports of the machine's own and foreground configurations are taken",
        tailscale.used_ports({"TCP": {"443": {}}, "Foreground": {"x": {"TCP": {"8443": {}}}}}) == {443, 8443})
  check("settings: the way of a web link, checked", share.tailscale_relay("") == "tailscale" and share.tailscale_relay("service/slurp") == "tailscale://service/slurp"
        and share.parse_relay("tailscale://name") == ("tailscale", "name"))
  for bad in ("nowhere", "service/Bad_Name", "name/x"):
    with pytest.raises(ValueError):
      share.tailscale_relay(bad)


def test_setup_texts(check, fake):
  parts, public, relay = LV.setup_warning("web", "tailscale")
  text = LV.plain(parts)
  check("a web link: what it means, each way with whether it works here, the one taken; not a third party's", relay == "tailscale" and not public
        and "no third party" in text and f"✓ a Tailscale Service: https://slurp.{SUFFIX}/" in text and f"✓ this machine's name: https://{DNS}" in text
        and f"✓ this machine's tailnet address: http://{DNS}" in text and text.endswith("This link: a Tailscale Service slurp"), text)
  check("…the ways to choose: automatic, each free service, the name, the address", LV.tailscale_ways() == [
    ("", "automatic"), ("service/slurp", "Tailscale Service slurp"), ("service/plots", "Tailscale Service plots"),
    ("name", "this machine's name"), ("address", "this machine's tailnet address")], LV.tailscale_ways())
  parts, _, relay = LV.setup_warning("web", "tailscale", tailscale="name")
  check("…a way chosen: that one", relay == "tailscale://name" and LV.plain(parts).endswith("This link: this machine's name"))
  fake.set(prefs={})
  parts, _, relay = LV.setup_warning("web", "tailscale", tailscale="name")
  check("…one that does not work here: why, red; Create refused", relay == "" and parts[-1][1] == "red" and "operator" in parts[-1][0], parts[-1])
  with pytest.raises(ValueError, match="operator"):
    LV.relay_from("tailscale", tailscale="name")
  parts, _, relay = LV.setup_warning("shell", "tailscale")
  check("a shell: slurp listens on the tailnet address, the client connects to the name", relay == "tailscale"
        and "tailnet address (127.0.0.1)" in LV.plain(parts) and f"connects to {DNS}" in LV.plain(parts), parts)
  check("the rows: no logins nor key for a web link (the address is the key), a way; a shell's as any",
        LV.shown_fields("tailscale", "web") == {"direct": False, "sshreach": False, "custom": False, "tailscale": True, "ssh": False}
        and LV.shown_fields("tailscale", "shell")["ssh"] and not LV.shown_fields("tailscale", "shell")["tailscale"])
  LV.keep_relay("web", "tailscale", "tailscale://name")
  check("the relay is kept: a web link's with its way; a shell's without", LV.relay_choice(LV.relay_setting("web")) == ("tailscale", "name")
        and LV.relay_setting("shell") != "tailscale://name")


def test_a_web_link_by_a_service(check, fake):
  async def scenario():
    server = await web_server()
    port = server.sockets[0].getsockname()[1]
    m = share.ShareManager()
    link = m.create(web_link(port=port))
    await until(lambda: link.relay_state == "ready")
    check("a web link: automatic took the free service slurp; https://slurp.<tailnet>/ with its token; no logins, no password",
          link.way == "service" and link.service == "slurp" and link.url() == f"https://slurp.{SUFFIX}/?token=TOKEN"
          and link.uses is None and link.auth == "token" and link.by_address, (link.relay_state, link.relay_error, link.url()))
    check("…the service passes to the web view; written down (to clear it after a crash)", tailscale.proxy_of(fake.read()["serve"], "slurp")
          == f"http://127.0.0.1:{port}" and tailscale.records()["slurp"]["port"] == port, fake.services())
    commands = share.client_commands(link)
    check("…what the user opens: its address, in a browser in the tailnet", commands[0][1] == link.url() and "tailnet" in commands[0][0], commands)
    await ended(m, link)
    check("the link ends: the service is cleared, and forgotten", "svc:slurp" not in fake.services() and tailscale.records() == {}
          and ["serve", "clear", "svc:slurp"] in fake.calls(), fake.services())
    server.close()
  run(scenario())


def test_a_service_someone_changed(check, fake):
  async def scenario():
    m = share.ShareManager()
    m.WATCH = 0.2
    link = m.create(web_link(relay="tailscale://service/plots", port=4321))
    await until(lambda: link.relay_state == "ready")
    fake.set(serve={"Services": {"svc:plots": {"TCP": {"443": {}}, "Web": {"x:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:9"}}}}}}})
    await until(lambda: link.relay_state == "broken", 5)
    check("a service configured anew outside slurp: the link says so, slurp leaves it alone", link.relay_state == "broken"
          and "outside slurp" in link.relay_error and tailscale.records() == {}, link.relay_error)
    await ended(m, link)
    check("…and does not clear it at the end", "svc:plots" in fake.services() and ["serve", "clear", "svc:plots"] not in fake.calls())
  run(scenario())


def test_a_crashed_slurps_service(check, fake):
  fake.set(serve={"Services": {"svc:slurp": {"TCP": {"443": {}}, "Web": {"s:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:5555"}}}}},
                               "svc:plots": {"TCP": {"443": {}}, "Web": {"p:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:7777"}}}}}}})
  dead = subprocess.Popen(["true"])
  dead.wait()
  tailscale.write_records({"slurp": {"port": 5555, "link": "a", "pid": dead.pid}, "plots": {"port": 6666, "link": "b", "pid": dead.pid}})
  check("a slurp that is gone: its services are cleared at the next start, one changed since is left alone; both forgotten",
        sorted(tailscale.clear_stale()) == ["plots", "slurp"] and list(fake.services()) == ["svc:plots"] and tailscale.records() == {}, fake.services())


def test_a_web_link_by_the_machines_name(check, fake):
  fake.set(status=status(services=()), serve={"TCP": {"443": {"HTTPS": True}}})
  async def scenario():
    m = share.ShareManager()
    link = m.create(web_link(port=4321))
    await until(lambda: link.relay_state == "ready")
    check("no service: the machine's name, at a free port (443 is the machine's own), https", link.way == "name"
          and link.url() == f"https://{DNS}:8443/?token=TOKEN" and link.https, (link.relay_state, link.relay_error, link.url()))
    foreground = fake.read()["serve"].get("Foreground", {})
    check("…tailscale serve in the foreground, a process of slurp's", len(foreground) == 1 and link.tunnel is not None, foreground)
    await ended(m, link)
    await until(lambda: not fake.read()["serve"].get("Foreground"), 5)
    check("the link ends: the process ends, its configuration with it", not fake.read()["serve"].get("Foreground"), fake.read()["serve"])
  run(scenario())


def test_a_web_link_by_the_tailnet_address(check, fake):
  async def scenario():
    server = await web_server()
    port = server.sockets[0].getsockname()[1]
    m = share.ShareManager()
    link = m.create(web_link(relay="tailscale://address", port=port))
    await until(lambda: link.relay_state == "ready")
    check("the tailnet address: http://<name>:<port>/ (plain HTTP inside WireGuard)", link.way == "address" and not link.https
          and link.url() == f"http://{DNS}:{link.relay_port}/?token=TOKEN" and link.server.sockets[0].getsockname()[0] == "127.0.0.1",
          (link.relay_state, link.relay_error, link.url()))
    reader, writer = await asyncio.open_connection("127.0.0.1", link.relay_port)
    writer.write(b"GET /?token=TOKEN HTTP/1.0\r\nHost: x\r\n\r\n")
    answer = await reader.read()
    check("…what comes is passed to the web view", answer.endswith(b"web view: GET /?token=TOKEN HTTP/1.0"), answer)
    writer.close()
    await ended(m, link)
    with pytest.raises(OSError):
      await asyncio.open_connection("127.0.0.1", link.relay_port)
    check("the link ends: nothing listens there any more", link.server is None)
    server.close()
  run(scenario())


def test_what_the_holder_is_told_of_an_address(check, monkeypatch):
  """The app tells the session holder a web link's address, through Tailscale with its port: two links have the machine's
  name, one HTTPS and one plain HTTP (tests/web/test_holder_tailscale.py)"""
  from slurp.ui.webui import WebUI
  said = []
  webui = WebUI(None)
  monkeypatch.setattr(webui, "request", lambda cmd, **kw: said.append((cmd, kw)) or {"token": "T"})
  link = web_link(relay="tailscale://address")
  link.public_host, link.relay_port, link.https = DNS, 41234, False
  webui.link_changed(link)
  check("its name, its port, plain HTTP",
        said == [("web_link", {"link": link.id, "change": True, "expires": link.expires, "host": DNS, "port": 41234, "https": False})], said)
  webui.app = types.SimpleNamespace(web_links=lambda: [link])
  check("nothing more to tell", webui.links_to_tell() == [])
  link.relay_port = 41235
  check("another port of the same name: to be told", webui.links_to_tell() == [link])
  said.clear()
  link = web_link(relay="cloudflare")
  link.public_host, link.relay_port = "a-b-c.trycloudflare.com", 443
  webui.link_changed(link)
  check("Cloudflare: a name of this link alone, at any port",
        said == [("web_link", {"link": link.id, "change": True, "expires": link.expires, "host": "a-b-c.trycloudflare.com"})], said)


def test_a_shell_through_the_tailnet(check, fake):
  pytest.importorskip("asyncssh")
  async def scenario():
    m = share.ShareManager()
    link = m.create(share.Link("shell", "shell on x", "x", lambda: ["true"], relay="tailscale", expiry=600))
    await until(lambda: link.relay_state == "ready")
    check("a shell: slurp's SSH server on the tailnet address, the client connects to the machine's name",
          link.server.sockets[0].getsockname()[0] == "127.0.0.1" and link.target() == (DNS, link.port) and link.straight and link.listens
          and link.client_kind == "direct" and not link.by_address, (link.relay_state, link.relay_error, link.target()))
    check("…its command", share.client_commands(link)[0][1] == f"ssh -p {link.port} -o HostKeyAlias={share.host_alias()} slurp@{DNS}",
          share.client_commands(link)[0][1])
    check("…its window: where, healthy", LV.plain(LV.link_rows(link)[2][1]) == f"ready, at {DNS} port {link.port} (Tailscale)"
          and share.link_health(link) == ("good", "listening"), LV.link_rows(link)[2])
    await ended(m, link)
  run(scenario())
