"""The setup of a link through Tailscale in the web UI (web/linksetup.py; NiceGUI's simulated browser), against a
stand-in tailscale command (tests/fake_tailscale.py): a web link: its intro, no logins nor password (the address is
the key), a way to choose (automatic, each free service, the name, the address) and what each means, one that does
not work here refused in the dialog, the link made with its way; a shell: its rows as any, what Tailscale means for
it; Tailscale not installed: the note, Create refused. Against the app's own commands over a ShareManager whose links
start nothing."""
import getpass
import json
import os
import sys

import pytest

from endpointkit import button, click, closed, field, opened, top
from test_link_setup import fields_shown, marked, relays, result, start, warning, windows  # noqa: F401 (windows: a fixture)
from weblinkkit import came_through, control_of, until, with_tabs
from weblinkkit import opened as page

pytest.importorskip("nicegui")
pytest.importorskip("asyncssh")

from slurp.links import tailscale  # noqa: E402

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DNS = "box.tail1234.ts.net"


@pytest.fixture
def fake(tmp_path, monkeypatch):
  """Tailscale on the machine slurp runs on (the stand-in): logged in, the user its operator, HTTPS certificates, the
  service plots free, slurp's taken by a configuration of someone else's -> write(**data): change what it says"""
  from slurp.config import update_config
  wrapper = tmp_path / "tailscale"
  wrapper.write_text(f"#!/bin/sh\nexec {sys.executable} {os.path.join(TESTS, 'fake_tailscale.py')} \"$@\"\n")
  wrapper.chmod(0o755)
  path = tmp_path / "tailscale.json"
  monkeypatch.setenv("FAKE_TAILSCALE", str(path))
  update_config(tailscale=str(wrapper))
  def write(**data):
    current = json.loads(path.read_text()) if path.exists() else {}
    path.write_text(json.dumps({**current, **data}))
    tailscale._cached, tailscale._config_cached = (0.0, None, None), (0.0, None)
  write(status={"BackendState": "Running", "Self": {"DNSName": DNS + ".", "TailscaleIPs": ["100.64.0.7"],
                                                    "Capabilities": ["service-host", "services/slurp", "services/plots"]},
                "CertDomains": [DNS], "CurrentTailnet": {"MagicDNSSuffix": "tail1234.ts.net"}},
        prefs={"OperatorUser": getpass.getuser()},
        serve={"Services": {"svc:slurp": {"TCP": {"443": {"HTTPS": True}}, "Web": {}}}})
  return write


def way(dialog):
  return marked(dialog, "link-way")


def test_a_web_link_through_tailscale(check, core, windows, fake):  # noqa: F811
  from test_pages import simulate
  from slurp.config import load_config
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    came_through(user, server, "weblink1")
    click(control_of(user).web) # (This slurp in your browser…)
    dialog = await opened(user, core)
    check("Tailscale among the relays, after direct; the way not shown for another relay", list(relays(dialog).options)[:3] == ["local", "direct", "tailscale"]
          and "Way" not in fields_shown(dialog), (relays(dialog).options, fields_shown(dialog)))
    relays(dialog).value = "tailscale"
    text, classes, public = warning(dialog)
    check("Tailscale: the way, Expires after; no Logins, no Login with (the address is the key)", fields_shown(dialog) == ["Way", "Expires after"]
          and not marked(dialog, "link-auth").visible, fields_shown(dialog))
    check("…the ways: automatic, the free service (not slurp's: someone else's), the name, the address",
          way(dialog).options == {"": "automatic", "service/plots": "Tailscale Service plots", "name": "this machine's name",
                                  "address": "this machine's tailnet address"} and way(dialog).value == "", way(dialog).options)
    check("…what it means: not a third party's; each way, the one taken", not public and "no third party sees what passes" in text
          and "✓ a Tailscale Service: https://plots.tail1234.ts.net/" in text and text.endswith("This link: a Tailscale Service plots"), text)
    check("…its intro: an address in your tailnet", by_testid_text(dialog).startswith("This slurp in your browser, on your devices in your tailnet:"))
    way(dialog).value = "address"
    check("a way chosen: that one", warning(dialog)[0].endswith("This link: this machine's tailnet address"), warning(dialog)[0][-80:])
    fake(prefs={})
    relays(dialog).value = "sshj" # (asked again only when the setup opens: a new one)
    click(button(dialog, "Cancel"))
    await closed(user, core)
    task = start(view, "web", 11)
    dialog = await opened(user, core)
    relays(dialog).value = "tailscale"
    way(dialog).value = "name"
    click(button(dialog, "Create link"))
    await until(core, lambda: "operator" in result(dialog), 2)
    check("a way that does not work here (not Tailscale's operator): said in the dialog, nothing made", "operator" in result(dialog)
          and not core.manager_links.links and top(user) is dialog, result(dialog))
    way(dialog).value = "address"
    field(dialog, "Expires after").value = 900
    click(button(dialog, "Create link"))
    made = await task
    links = core.manager_links.links
    link = links[0] if links else None
    check("the tailnet address: the web link through Tailscale, that way, no logins, the token its key", made == (link and link.id)
          and link.relay == "tailscale://address" and link.uses is None and link.auth == "token" and link.expiry == 900,
          link and (link.relay, link.uses, link.auth))
    check("…kept for the next web link (the shells' and drives' stays)", load_config().get("link_relay_web") == "tailscale://address"
          and "link_relay" not in load_config(), load_config())
  simulate(core, scenario)


def by_testid_text(dialog):
  from endpointkit import by_testid
  return by_testid(dialog, "link-setup-intro").text


def test_a_shell_through_tailscale(check, core, windows, fake):  # noqa: F811
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    task = start(view, "shell", 11)
    dialog = await opened(user, core)
    relays(dialog).value = "tailscale"
    text, _, public = warning(dialog)
    check("a shell: Logins and Login with as any; no way; slurp listens on the tailnet address", "Way" not in fields_shown(dialog)
          and "Logins" in fields_shown(dialog) and marked(dialog, "link-auth").visible and not public
          and "tailnet address (100.64.0.7) only" in text and f"connects to {DNS}" in text, (fields_shown(dialog), text))
    fake(status={"BackendState": "Stopped", "Self": {}})
    click(button(dialog, "Cancel"))
    await closed(user, core)
    await task
    task = start(view, "shell", 11)
    dialog = await opened(user, core)
    relays(dialog).value = "tailscale"
    text, classes, _ = warning(dialog)
    check("Tailscale not running: said, red", "not running" in text or "not logged in" in text, text)
    click(button(dialog, "Create link"))
    await until(core, lambda: result(dialog) != "", 2)
    check("…Create refused, said in the dialog", ("not running" in result(dialog) or "not logged in" in result(dialog))
          and not core.manager_links.links, result(dialog))
    click(button(dialog, "Cancel"))
    await task
  simulate(core, scenario)


def test_tailscale_not_installed(check, core, windows):  # noqa: F811
  from test_pages import simulate
  with_tabs(core)
  tailscale._cached = (0.0, None, None)
  async def scenario(user, server):
    view = await page(user, server, core)
    task = start(view, "web", 11)
    dialog = await opened(user, core)
    relays(dialog).value = "tailscale"
    text, classes, _ = warning(dialog)
    check("not installed: the note (install it, slurp installs nothing), red", text == tailscale.NOT_INSTALLED and classes == ["text-red-8"], (text, classes))
    click(button(dialog, "Create link"))
    await until(core, lambda: result(dialog) != "", 2)
    check("…Create refused", result(dialog) == tailscale.NOT_INSTALLED and not core.manager_links.links, result(dialog))
    click(button(dialog, "Cancel"))
    await task
  simulate(core, scenario)
