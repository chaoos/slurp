"""The setup of a web link in the web UI (web/linksetup.py; NiceGUI's simulated browser): This slurp in your browser…
of the header, what it says in a browser (not of "this terminal"), Cloudflare (no logins, no password; the question
before cloudflared is downloaded: asked, declined, agreed), what the session holder and the app refuse said in the
dialog, the web view kept while the setup is open (web_setup_open on, and off in every way out), and nothing secret in
the page after the link is made. Against the app's own commands over a real ShareManager whose links start nothing."""
import os

import pytest

from endpointkit import button, by_testid, click, closed, dialogs, field, opened, text_of, top
from test_link_setup import KEEP, fields_shown, marked, relays, result, start, warning, windows  # noqa: F401 (windows: a fixture)
from weblinkkit import came_through, control_of, notes, until, with_tabs
from weblinkkit import opened as page

pytest.importorskip("nicegui")
pytest.importorskip("asyncssh")

from slurp import linkview as LV  # noqa: E402


@pytest.fixture
def cloudflared(monkeypatch):
  """Cloudflare links can be made on this machine, cloudflared is not there yet (nothing is downloaded: the fake
  manager's links start nothing) -> {"binary": its path, None: not there}"""
  from slurp.links import cloudflare
  state = {"binary": None, "why": None}
  monkeypatch.setattr(cloudflare, "binary", lambda: state["binary"])
  monkeypatch.setattr(cloudflare, "asset", lambda: "cloudflared-linux-amd64")
  monkeypatch.setattr(cloudflare, "available", lambda: state["why"])
  return state

def intro(dialog):
  return by_testid(dialog, "link-setup-intro").text

def everything(user):
  """All a page holds: every element's text, value and props, and its notifications"""
  out = []
  for e in user.client.elements.values():
    out.append(repr((getattr(e, "text", ""), getattr(e, "value", ""), dict(e.props), getattr(e, "options", ""))))
  return "\n".join(out) + "\n".join(str(m) for m in user.notify.messages)


def test_a_web_links_setup(check, core, windows, cloudflared):  # noqa: F811
  from test_pages import simulate
  from slurp.config import load_config
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    came_through(user, server, "weblink1")
    setups = lambda: set(core.xfer.web_setup_pages)  # noqa: E731 (the app's set of the moment: it is replaced)
    control = control_of(user)
    click(control.web) # (This slurp in your browser…)
    dialog = await opened(user, core)
    words = text_of(dialog)
    check("This slurp in your browser…: the setup of a web link, a dialog that asks", dialog.props.get(KEEP) is True
          and words.startswith(f"Remote web access: this slurp on {os.uname().nodename}"), words[:80])
    check("…the web view does not stop while it is open", setups() == {user.client.id}, setups())
    check("…how it goes, in a browser's words: the terminal's steps, the third one the web's own (nothing of \"this terminal\")",
          intro(dialog).startswith("This slurp in your browser, from anywhere: an ssh tunnel through the relay") and "  2. It says that the tunnel is open" in intro(dialog)
          and "  3. Open the URL in your browser: slurp's web UI, as this page (beside slurp's terminal" in intro(dialog)
          and "this terminal" not in words and "this very screen" not in words and "while this one is" not in words, intro(dialog))
    check("…its relays: the same machine, Tailscale and Cloudflare too; any number of logins; what a web link gives", list(relays(dialog).options)[:5] == ["local", "direct", "tailscale", "cloudflare", "sshj"]
          and relays(dialog).value == "sshj" and field(dialog, "Logins").value == 0
          and "gets this slurp itself, with all its tabs, shells and drives as you on the cluster" in warning(dialog)[0], (relays(dialog).options, warning(dialog)[0]))
    # ---- Cloudflare
    relays(dialog).value = "cloudflare"
    text, classes, public = warning(dialog)
    check("Cloudflare: no Logins and no Login with (the address is the key), only Expires after", fields_shown(dialog) == ["Expires after"]
          and not marked(dialog, "link-auth").visible, fields_shown(dialog))
    check("…its intro and what it means (a third party's, which can read everything)", intro(dialog).startswith("This slurp in your browser, from anywhere, through Cloudflare:")
          and "its window has an https:// address to copy" in intro(dialog) and "this terminal" not in intro(dialog) and "this very screen" not in intro(dialog)
          and public and text == LV.CLOUDFLARE_NOTE and classes == ["text-amber-9"], (intro(dialog), text[:60], public))
    marked(dialog, "link-auth").value = "key" # (hidden: of no use through Cloudflare)
    check("…a key chosen before does not show its field", fields_shown(dialog) == ["Expires after"], fields_shown(dialog))
    marked(dialog, "link-auth").value = "password"
    field(dialog, "Expires after").value = 900
    click(button(dialog, "Create link"))
    await until(core, lambda: top(user) is not dialog, 3)
    question = top(user)
    check("cloudflared is not on the machine slurp runs on: asked before anything is downloaded", question is not dialog and question.props.get(KEEP) is True
          and text_of(question).startswith("Download cloudflared?") and "It is not on the machine slurp runs on yet." in text_of(question)
          and button(question, "Download") is not None and not core.manager_links.links, text_of(question)[:200])
    click(button(question, "No"))
    await closed(user, core, 1)
    check("…No: no link, the setup stays as it was (another relay can be chosen)", top(user) is dialog and not core.manager_links.links and result(dialog) == ""
          and button(dialog, "Create link").enabled and relays(dialog).value == "cloudflare" and field(dialog, "Expires after").value == 900
          and setups() == {user.client.id} and core.xfer.requests == [], (result(dialog), core.xfer.requests))
    click(button(dialog, "Create link"))
    await until(core, lambda: top(user) is not dialog, 3)
    click(button(top(user), "Download"))
    await until(core, lambda: bool(windows), 3)
    links = core.manager_links.links
    link = links[0] if links else None
    check("…Download: the web link through Cloudflare, with a token of its own from the session holder, 15 minutes",
          len(links) == 1 and link.kind == "web" and link.relay == "cloudflare" and link.expiry == 900 and link.uses is None and link.auth == "token"
          and link.web_port == 8001 and link.web_token == f"token-of-{link.id}" and core.xfer.requests == [("web_start", {})],
          link and (link.kind, link.relay, link.expiry, link.uses, link.auth, link.web_port, link.web_token, core.xfer.requests))
    await closed(user, core)
    check("…the setup closes, its window opens (part C's); the setup is no longer open for the app", windows == [link.id] and dialogs(user) == [] and setups() == set(), (windows, setups()))
    await until(core, lambda: any("made from a browser" in m for m in notes(user)), 2)
    check("…said to every view, with the link the browser came through", any(m.startswith(f"web link {link.id} (this slurp on {os.uname().nodename}) made from a browser (through web link weblink1): until ")
                                                                             for m in notes(user)), notes(user))
    held = everything(user)
    check("…nothing secret in the page: not the link's token, not the web view's own, not the link's password",
          link.web_token not in held and "the-web-views-token" not in held and (not link.password or link.password not in held))
    check("…Cloudflare is the web links' relay from now on (the shells' and drives' stays)", load_config().get("link_relay_web") == "cloudflare" and "link_relay" not in load_config(), load_config())
    # ---- cloudflared there: no question; the next setup starts with Cloudflare
    cloudflared["binary"] = "/usr/local/bin/cloudflared"
    task = start(view, "web", 11)
    dialog = await opened(user, core)
    check("the next setup starts with Cloudflare, its rows and its intro", relays(dialog).value == "cloudflare" and fields_shown(dialog) == ["Expires after"]
          and intro(dialog).startswith("This slurp in your browser, from anywhere, through Cloudflare:"), relays(dialog).value)
    click(button(dialog, "Create link"))
    made = await task
    check("cloudflared is there: no question, the link", made == core.manager_links.links[-1].id and len(core.manager_links.links) == 2 and windows[-1] == made and setups() == set(), made)
    # ---- Cloudflare is not possible here
    cloudflared["why"] = "no cloudflared for this machine (an armv6 Linux)"
    task = start(view, "web", None) # (a page that shows no tab)
    dialog = await opened(user, core)
    text, classes, public = warning(dialog)
    check("Cloudflare links cannot work on the machine slurp runs on: the box says why (red)", text == "Cloudflare: no cloudflared for this machine (an armv6 Linux)"
          and classes == ["text-red-8"] and not public, (text, classes))
    click(button(dialog, "Create link"))
    await until(core, lambda: result(dialog) != "", 1)
    check("…Create link: refused in the dialog", result(dialog) == "Cloudflare: no cloudflared for this machine (an armv6 Linux)" and top(user) is dialog
          and len(core.manager_links.links) == 2 and setups() == {user.client.id}, result(dialog))
    # ---- through a relay, and what the session holder refuses
    relays(dialog).value = "pinggy"
    check("another relay: Logins and Login with are back, the relay's intro", fields_shown(dialog) == ["Logins", "Expires after"] and marked(dialog, "link-auth").visible
          and intro(dialog).startswith("This slurp in your browser, from anywhere: an ssh tunnel"), fields_shown(dialog))
    core.xfer.holder = None
    click(button(dialog, "Create link"))
    await until(core, lambda: result(dialog).startswith("the web view"), 2)
    check("the session holder does not answer: said in the dialog, which stays open", result(dialog) == "the web view did not start: no answer from the session holder"
          and top(user) is dialog and len(core.manager_links.links) == 2 and setups() == {user.client.id}, result(dialog))
    core.xfer.holder = {"port": 8001, "token": "the-web-views-token"}
    core.xfer.token_refusal = "the holder is too old"
    click(button(dialog, "Create link"))
    await until(core, lambda: result(dialog).startswith("cannot create"), 2)
    check("…it gives the link no token: said, as the terminal says it", result(dialog) == "cannot create the link: the holder is too old" and top(user) is dialog
          and len(core.manager_links.links) == 2 and relays(dialog).value == "pinggy", result(dialog))
    core.xfer.token_refusal = None
    click(button(dialog, "Create link"))
    made = await task
    link = core.manager_links.links[-1]
    check("then: a web link through the relay, with a password and its own token", made == link.id and len(core.manager_links.links) == 3 and link.relay == "pinggy"
          and link.auth == "password" and link.password and link.web_token == f"token-of-{link.id}" and windows[-1] == made and setups() == set(), (made, link.relay))
    held = everything(user)
    check("…neither in the page", link.password not in held and link.web_token not in held)
    # ---- the other ways out
    task = start(view, "web", 11)
    dialog = await opened(user, core)
    check("a setup open: kept for the app", setups() == {user.client.id})
    click(button(dialog, "Cancel"))
    check("Cancel: no link, and the setup is no longer open for the app", await task is None and setups() == set() and len(core.manager_links.links) == 3)
    task = start(view, "web", 11)
    dialog = await opened(user, core)
    dialog.close() # (Esc)
    check("Esc: the same", await task is None and setups() == set() and dialogs(user) == [])
    core.can_web = "remote web access needs slurp started as usual (slurp)"
    await until(core, lambda: not control.web.visible, 2)
    check("no web link can be made here (no session holder): the header has no entry", not control.web.visible)
    check("…a setup asked for all the same: refused by the app, said, nothing kept open", await start(view, "web", 11) is None and setups() == set() and dialogs(user) == []
          and "remote web access needs slurp started as usual (slurp)" in notes(user), notes(user))
  simulate(core, scenario)


def test_two_quick_clicks_open_one_setup(check, core, windows, cloudflared):  # noqa: F811
  """A second click on This slurp in your browser… while the first one's setup is asked of the app or open: one dialog
  (two were opened, and closing the first told the app that the page has no setup open: the web view could stop)"""
  from test_pages import simulate
  from slurp.web import linksetup
  with_tabs(core)
  async def scenario(user, server):
    await page(user, server, core)
    setups = lambda: set(core.xfer.web_setup_pages)  # noqa: E731
    control = control_of(user)
    click(control.web)
    click(control.web) # (before the first one's dialog is there)
    dialog = await opened(user, core)
    await until(core, lambda: len(dialogs(user)) > 1, 0.5)
    check("two quick clicks: one setup", len(dialogs(user)) == 1 and setups() == {user.client.id}, (len(dialogs(user)), setups()))
    click(control.web) # (while it is open)
    await until(core, lambda: len(dialogs(user)) > 1, 0.5)
    check("a click while it is open: still one, and the web view still held", len(dialogs(user)) == 1 and setups() == {user.client.id}, (len(dialogs(user)), setups()))
    click(button(dialog, "Cancel"))
    await closed(user, core)
    await until(core, lambda: not setups())
    check("closed: nothing held, for the page or in the module", setups() == set() and getattr(linksetup, "OPEN", None) == set(), setups())
    click(control.web)
    dialog = await opened(user, core)
    check("…and it opens again", dialog is not None and setups() == {user.client.id})
    click(button(dialog, "Cancel"))
    await closed(user, core)
  simulate(core, scenario)


def test_the_web_intro_follows_the_terminals():
  from slurp.web import linksetup
  text = linksetup.web_intro(LV.web_intro(False, True), False)
  assert text.startswith(LV.WEB_INTRO[:LV.WEB_INTRO.index("  3. ")]) and text.endswith(linksetup.WEB_STEP)
  assert linksetup.web_intro("another text", False) == "another text" # (the terminal's text without its third step: as it is)
  assert linksetup.web_intro(LV.web_intro(False, True), True) == linksetup.WEB_CLOUDFLARE
  for said in (text, linksetup.WEB_CLOUDFLARE):
    assert "this terminal" not in said and "this very screen" not in said and "this machine" not in said
