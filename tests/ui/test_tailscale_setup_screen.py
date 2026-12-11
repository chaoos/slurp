"""The terminal's setup of a link through Tailscale (LinkSetupScreen), against a stand-in tailscale command
(tests/fake_tailscale.py): a web link: the way to choose, no logins nor password, what each way means, its intro; a
shell: as any link, what Tailscale means for it; Tailscale not installed: the note, Create refused."""
import asyncio
import getpass
import json
import os
import shutil
import sys

from textual.app import App
from textual.widgets import RadioButton, Select, Static

from slurp.config import update_config
from slurp.links import tailscale
from slurp.ui.screens.links import LinkSetupScreen

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DNS = "box.tail1234.ts.net"


def fake(tmp_path, monkeypatch, **data):
  wrapper = tmp_path / "tailscale"
  wrapper.write_text(f"#!/bin/sh\nexec {sys.executable} {os.path.join(TESTS, 'fake_tailscale.py')} \"$@\"\n")
  wrapper.chmod(0o755)
  path = tmp_path / "tailscale.json"
  monkeypatch.setenv("FAKE_TAILSCALE", str(path))
  update_config(tailscale=str(wrapper))
  path.write_text(json.dumps({"status": {"BackendState": "Running", "Self": {"DNSName": DNS + ".", "TailscaleIPs": ["100.64.0.7"],
                                                                         "Capabilities": ["service-host", "services/slurp"]},
                                         "CertDomains": [DNS], "CurrentTailnet": {"MagicDNSSuffix": "tail1234.ts.net"}},
                              "prefs": {"OperatorUser": getpass.getuser()}, "serve": {}, **data}))
  tailscale._cached, tailscale._config_cached = (0.0, None, None), (0.0, None)


class Host(App):
  def __init__(self, kind):
    super().__init__()
    self.kind = kind

  def on_mount(self):
    self.push_screen(LinkSetupScreen(self.kind, "this slurp" if self.kind == "web" else "shell on x", "x", lambda: [],
                                     web=(8001, "T") if self.kind == "web" else None))


def shown(screen, selector):
  return [w.display for w in screen.query(selector)]

def box(screen):
  return str(screen.query_one("#setup-warning", Static).render())


def test_a_web_link_through_tailscale(check, tmp_path, monkeypatch):
  fake(tmp_path, monkeypatch)
  async def main():
    app = Host("web")
    async with app.run_test(size=(150, 60)) as pilot:
      await pilot.pause(0.2)
      screen = app.screen
      check("Tailscale among the relays; its way hidden while another one is chosen", screen.query("#setup-relay-tailscale")
            and shown(screen, ".setup-for-tailscale") == [False])
      screen.query_one("#setup-relay-tailscale", RadioButton).value = True
      await pilot.pause(0.2)
      check("Tailscale: its way shown; no Logins, no Login with (the address is the key)", shown(screen, ".setup-for-tailscale") == [True]
            and not any(shown(screen, ".setup-ssh-only")), shown(screen, ".setup-ssh-only"))
      way = screen.query_one("#setup-tailscale", Select)
      check("…the ways: automatic, the free service, the name, the address", [v for _, v in way._options if v is not Select.BLANK]
            == ["", "service/slurp", "name", "address"], way._options)
      text = box(screen)
      check("…what it means, each way, the one taken", "no third party sees what passes" in text and "This link: a Tailscale Service slurp" in text, text)
      intro = str(screen.query_one("#setup-web-intro", Static).render())
      check("…its intro: on your devices in your tailnet", intro.startswith("This slurp in your browser, on your devices in your tailnet"), intro)
      way.value = "address"
      await pilot.pause(0.2)
      check("a way chosen: that one; the relay setting with it", "This link: this machine's tailnet address" in box(screen)
            and screen.relay() == "tailscale://address", box(screen))
  asyncio.run(main())


def test_a_shell_through_tailscale_and_none_installed(check, tmp_path, monkeypatch):
  fake(tmp_path, monkeypatch)
  async def main():
    app = Host("shell")
    async with app.run_test(size=(150, 60)) as pilot:
      await pilot.pause(0.2)
      screen = app.screen
      screen.query_one("#setup-relay-tailscale", RadioButton).value = True
      await pilot.pause(0.2)
      check("a shell: Logins and Login with as any, no way; slurp listens on the tailnet address", not screen.query("#setup-tailscale")
            and all(shown(screen, ".setup-ssh-only")) and "tailnet address (100.64.0.7) only" in box(screen) and screen.relay() == "tailscale", box(screen))
      update_config(tailscale="")
      which = shutil.which
      monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "tailscale" else which(name, *a, **k))
      monkeypatch.setattr(tailscale, "MAC_APP", "/nonexistent")
      tailscale._cached = (0.0, None, None)
      screen.query_one("#setup-relay-sshj", RadioButton).value = True
      await pilot.pause(0.1)
      screen.query_one("#setup-relay-tailscale", RadioButton).value = True
      await pilot.pause(0.2)
      check("Tailscale not installed: the note", tailscale.NOT_INSTALLED.split(" (")[0] in box(screen).replace("\n", " "), box(screen))
      try:
        screen.relay()
        refused = ""
      except ValueError as e:
        refused = str(e)
      check("…Create refused with it", refused == tailscale.NOT_INSTALLED, refused)
  asyncio.run(main())
