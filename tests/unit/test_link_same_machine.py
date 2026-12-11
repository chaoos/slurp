"""A web link on the same machine (the relay "local": links/share.py, linkview.py): the browser runs on the machine
slurp runs on and opens the web view at http://localhost:<its port>/?token=… itself: no SSH server, no tunnel, ready
at once, closed with the link; web links only; what the setup says and keeps; opened in a desktop browser there
(linkview.open_here), never in a browser of the terminal."""
import asyncio
import os
import sys

import pytest

from slurp import linkview as LV
from slurp.links import share


def web_link(relay="local", port=8123, **kw):
  return share.Link("web", "this slurp", "", lambda: [], relay=relay, web_port=port, web_token="TOKEN", expiry=600, **kw)

async def until(cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def test_the_relay_and_its_link(check):
  check("the setting: local (or localhost)", share.parse_relay("local") == ("local", "localhost") == share.parse_relay("localhost"))
  link = web_link()
  check("its address: the web view's own at localhost, with the link's token", link.local and link.by_address and link.straight
        and link.url() == "http://localhost:8123/?token=TOKEN" and link.url("/terminal") == "http://localhost:8123/terminal?token=TOKEN"
        and link.target() == ("localhost", 8123), (link.url(), link.target()))
  check("…not run by a third party", not share.is_public("local"))
  commands = share.client_commands(link)
  check("what to open: the address, and the terminal page (no ssh, no password)", [c[1] for c in commands]
        == ["http://localhost:8123/?token=TOKEN", "http://localhost:8123/terminal?token=TOKEN"]
        and commands[0][0].startswith("Open in your browser (on the machine slurp runs on") and not any("ssh" in c[1] for c in commands), commands)


def test_it_runs_and_ends(check):
  async def scenario():
    m = share.ShareManager()
    link = m.create(web_link())
    check("made: no logins to count, its token is the key", link.uses is None and link.auth == "token")
    await until(lambda: link.relay_state == "ready")
    check("ready at once: no server of slurp's, no tunnel", link.relay_state == "ready" and link.ready() and link.server is None
          and link.tunnel is None, (link.relay_state, link.relay_error))
    check("…its state says where", LV.link_state(link)[0] == ("ready, at http://localhost:8123 (this machine)", "green"), LV.link_state(link))
    m.revoke(link)
    for _ in range(100):
      m.tick()
      if link.relay_state == "closed" and link.task.done():
        break
      await asyncio.sleep(0.05)
    check("revoked: closed", link.relay_state == "closed" and link.task.done(), link.relay_state)
    await m.stopped()
  asyncio.run(scenario())


def test_web_links_only(check, monkeypatch, tmp_path):
  monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
  check("a shell or a drive has no such choice", all("local" not in [r[0] for r in LV.relay_choices(k)] for k in ("shell", "drive"))
        and [r[0] for r in LV.relay_choices("web")][0] == "local")
  shell = share.Link("shell", "shell on x", "x", lambda: [], relay="local")
  with pytest.raises(ValueError, match="web link only"):
    share.ShareManager().create(shell)
  LV.keep_relay("web", "local", LV.relay_from("local"))
  check("kept as the web links' relay; a shell does not take it", LV.relay_setting("web") == "local" and LV.relay_choice("local") == ("local", "")
        and LV.relay_setting("shell") == share.DEFAULT_RELAY, (LV.relay_setting("web"), LV.relay_setting("shell")))


def test_the_setup(check):
  check("no Logins, no Login with: the address is the key", LV.shown_fields("local", "web") == {"direct": False, "sshreach": False, "custom": False,
                                                                                               "tailscale": False, "ssh": False})
  parts, public, relay = LV.setup_warning("web", "local")
  text = LV.plain(parts)
  check("what it means: the browser on this very machine, localhost is the whole machine's", relay == "local" and not public
        and text.startswith("Same machine: the browser runs on the machine slurp runs on") and "another user too" in text, text)
  check("a key chosen before is of no use", LV.new_link("web", "this slurp", "", lambda: [], relay="local", by_key=True, key="").auth == "password")
  check("its intro", LV.web_intro("local", True) == LV.WEB_UI_INTRO_LOCAL and LV.web_intro("local", False) == LV.WEB_INTRO_LOCAL)


@pytest.mark.skipif(sys.platform != "linux", reason="xdg-open")
def test_opened_on_the_desktop(check, monkeypatch, tmp_path):
  said = tmp_path / "opened"
  opener = tmp_path / "xdg-open"
  opener.write_text(f"#!/bin/sh\nprintf '%s' \"$1\" > {said}\n")
  opener.chmod(0o755)
  monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
  monkeypatch.delenv("DISPLAY", raising=False)
  monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
  check("no display: not opened (never a browser in the terminal), said why", LV.open_here("http://localhost:1/?token=T")
        == "no desktop on this machine: no display" and not said.exists())
  monkeypatch.setenv("DISPLAY", ":0")
  check("a desktop: its opener opens the address", LV.open_here("http://localhost:1/?token=T") is None
        and said.read_text() == "http://localhost:1/?token=T")
  opener.write_text("#!/bin/sh\nexit 3\n")
  check("…one that fails: said", LV.open_here("http://localhost:1/?token=T") == "xdg-open failed (exit 3)")
