"""A link's window in a browser (web/linkwindow.py: the TUI's LinkScreen, with ExtendScreen), in NiceGUI's simulated
browser against the app's own commands over a real ShareManager whose links start nothing (fake_links.py): what it
shows of a shell, a drive, an SSH web link and a Cloudflare link in each of their states (waiting for the relay, ready,
with a session, used up, expired, revoked; a password or a key; each relay), kept current from the snapshot and counted
in the page; the commands with Copy, the helper box; that neither a password nor a token is anywhere in the page or in
what was sent to it, except in a Copy on its way to the clipboard and the helper's link on its way to the helper; New
password, Extend lifetime… and Revoke with their refusals; the page that revokes the link it came through; a link
that goes while its window is open."""
import asyncio
import json
import re
import time

import pytest

from endpointkit import button, by_testid, click, dialogs, seen, text_of, top
from weblinkkit import came_through, notes, opened, until, with_tabs

pytest.importorskip("nicegui")

from slurp import linkview as LV  # noqa: E402

CLIPBOARD = re.compile(r".*navigator\.clipboard.*", re.S)
FRAME = re.compile(r".*slurp-helper-frame.*", re.S)
TOKEN = "SECRET-TOKEN" # (fake_links.py: a web link's)
KEEP = "no-backdrop-dismiss"
STATE = ["Started", "Valid", "Relay", "Logins"]
# a time of day as the window says it, with the day once it is not today's (a link made in the hour before midnight
# ends tomorrow: linkview.clock in its rows, linkview.end_text in Extend's line)
CLOCK = r"(?:\d{4}-\d\d-\d\d )?\d\d:\d\d"
END = r"(?:\w{3} \d\d \w{3} )?\d\d:\d\d"


class Browser:
  """What the simulated browser gets: everything the page sends it (the elements as they are sent, the messages), what
  a Copy puts on its clipboard (clipboard False: it does not let the page), what the helper's frame is sent to"""

  def __init__(self, user):
    self.user, self.sent, self.copied, self.helper, self.clipboard = user, [], [], [], True
    self.opens = True # what the helper's frame answers (False: the browser refused it)
    outbox = user.client.outbox
    emit = outbox._emit
    async def record(message):
      self.sent.append((message[1], json.dumps(message[2], default=str, ensure_ascii=False)))
      await emit(message)
    outbox._emit = record
    user.javascript_rules[CLIPBOARD] = self.copy
    user.javascript_rules[FRAME] = self.open

  def copy(self, match):
    if self.clipboard:
      self.copied.append(json.loads(re.search(r"writeText\((.*)\)\.then\(\(\) => true", match.group(0), re.S).group(1)))
    return self.clipboard

  def open(self, match):
    if self.opens:
      self.helper.append(json.loads(re.search(r"location\.href = (.*); return true;", match.group(0), re.S).group(1)))
    return self.opens

  def leaks(self, *secrets):
    """Which of the secrets (their numbers: a failed check names no secret) are in the page: in an element as it is (its
    text, value, props, slots), in anything sent to the browser but a Copy's and the helper's script, in a notification"""
    texts = [json.dumps(e._to_dict(), default=str, ensure_ascii=False) for e in self.user.client.elements.values()]
    texts += [data for kind, data in self.sent if not (kind == "run_javascript" and ("navigator.clipboard" in data or "slurp-helper-frame" in data))]
    texts += notes(self.user)
    return [i for i, secret in enumerate(secrets) if secret and any(secret in t for t in texts)]


def state_of(dialog):
  """The window's state: {label: its text}"""
  cells = by_testid(dialog, "link-state").default_slot.children[0].default_slot.children
  return {cells[i].text: "".join(part.text for part in cells[i + 1].default_slot.children) for i in range(0, len(cells), 2)}

def style_of(dialog, label):
  """The classes of a row's first part"""
  cells = by_testid(dialog, "link-state").default_slot.children[0].default_slot.children
  return next(" ".join(cells[i + 1].default_slot.children[0].classes) for i in range(0, len(cells), 2) if cells[i].text == label)

def commands_of(dialog):
  """What the window offers to copy: {its test id: [title, the text shown, note]}"""
  from nicegui import ui
  out = {}
  for box in by_testid(dialog, "link-commands").descendants():
    name = box.props.get("data-testid", "")
    if name.startswith(("link-command-", "link-password")):
      out[name] = [e.text for e in box.descendants() if isinstance(e, ui.label)]
  return out

def copy_of(dialog, name):
  """The Copy button of one of them"""
  from nicegui import ui
  return next(b for b in by_testid(dialog, name).descendants() if isinstance(b, ui.button))

def tip_of(dialog, element):
  """The tooltip of an element of the dialog"""
  return next((e.text for e in dialog.descendants() if e.props.get("target") == f"#{element.html_id}"), None)

def shown_button(dialog, text):
  found = button(dialog, text)
  return found is not None and found.visible

def start(view, coro):
  """coro as a click's handler runs it: a task in the page's context (its exception stays with it, for the test)"""
  from nicegui import background_tasks
  return background_tasks.create(coro, name="a test's click", handle_exceptions=False, context=view.client)

async def window_of(user, core, view, link, n=1):
  """The link's window opened -> (its dialog, the task that shows it)"""
  from slurp.web import linkwindow
  task = start(view, linkwindow.open_link(view, link.id if hasattr(link, "id") else link))
  await until(core, lambda: len(dialogs(user)) >= n and by_testid(top(user), "link-state") is not None, 3)
  return top(user), task

async def ended(core, task, t=3):
  """The task ended, without an exception"""
  await until(core, task.done, t)
  return task.done() and task.exception() is None

async def eventually(cond, t=3):
  """Wait until cond(), while the app does nothing (no pump: nothing is published)"""
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def test_a_shell_links_window_in_its_states(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.web import linkwindow
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    browser = Browser(user)
    link = core.link("shell", "daint", ready=False)
    dialog, task = await window_of(user, core, view, link)
    state = state_of(dialog)
    check("its window: a dialog that only shows (a click beside it closes it too)", dialog is not None and KEEP not in dialog.props and "persistent" not in dialog.props,
          dialog and dialog.props)
    check("…the terminal's title", by_testid(dialog, "link-title").text == f"Link {link.id}: shell · shell on daint", by_testid(dialog, "link-title").text)
    check("…the terminal's rows", list(state) == [*STATE, "Password", "Host key", "Sessions"], list(state))
    check("waiting for its relay: said, in yellow; no commands yet, nothing to copy, no helper",
          state["Relay"] == "connecting to the relay ssh-j.com" and "text-amber-9" in style_of(dialog, "Relay")
          and text_of(by_testid(dialog, "link-commands")) == LV.COMMANDS_WAIT and commands_of(dialog) == {} and by_testid(dialog, "link-helper") is None, state["Relay"])
    check("…it takes logins: once, for an hour; started now", re.fullmatch(rf"takes logins: once, for 59:\d\d more \(until {CLOCK}\)", state["Logins"]) is not None
          and re.fullmatch(rf"{CLOCK} \(0:0\d ago\)", state["Started"]) is not None and "text-green-8" in style_of(dialog, "Valid"), (state["Logins"], state["Started"], state["Valid"]))
    check("…its password: dots; the host key of slurp's server; no session",
          state["Password"] == LV.MASK and state["Host key"].startswith("SHA256:") and state["Sessions"] == "0 open, 0 logins so far", {k: state[k] for k in ("Host key", "Sessions")})
    warning = by_testid(dialog, "link-warning")
    check("…what a public relay means (the setup's warning, again)", warning is not None and text_of(warning).startswith("ssh-j.com: a PUBLIC relay run by a third party"),
          warning and text_of(warning)[:60])
    check("…the page is no Cloudflare one: no note", by_testid(dialog, "cloudflare-note") is None)
    check("…the app follows what it shows while it is open", any(name.startswith("link window") for _, name in core.link_viewers), list(core.link_viewers))
    check("…its buttons: New password, Extend lifetime…, Revoke, Close", all(shown_button(dialog, b) for b in ("New password", "Extend lifetime…", "Revoke", "Close"))
          and button(dialog, "Revoke").enabled)
    # its relay is ready: the commands
    core.ready(link)
    await until(core, lambda: commands_of(dialog))
    state, commands = state_of(dialog), commands_of(dialog)
    check("its relay ready: said, in green", state["Relay"] == "ready, via ssh-j.com" and "text-green-8" in style_of(dialog, "Relay"), state["Relay"])
    check("…the password first, as dots, then the command for the user's machine, each with its copy icon",
          list(commands) == ["link-password", "link-command-0", "link-command-1", "link-command-2"] and commands["link-password"] == ["Password", LV.MASK]
          and commands["link-command-0"][0] == "Linux, macOS, Windows (OpenSSH)" and commands["link-command-0"][1].startswith("ssh -J ")
          and commands["link-command-0"][2] == "works in a terminal, cmd or PowerShell; asks for the password"
          and all((copy_of(dialog, name).text, copy_of(dialog, name).icon) == ("", "sym_o_content_copy") for name in commands), {k: v[0] for k, v in commands.items()})
    helper = by_testid(dialog, "link-helper")
    check("…the helper box: what it does for a shell, the web's own note (no terminal, no web view), its three buttons",
          helper is not None and text_of(helper).startswith(LV.HELPER_TITLE + "It opens a terminal window with the shell at once")
          and "Nothing happens? Then the helper is not set up there: Set up the helper… (once), or Copy helper link" in text_of(helper)
          and "web view" not in text_of(helper) and "from a terminal" not in text_of(helper)
          and all(button(helper, b) is not None for b in ("Open on my computer", "Copy helper link", "Set up the helper…"))
          and not by_testid(helper, "link-helper-said").visible, helper and text_of(helper))
    # a login: its session
    drawn = by_testid(dialog, "link-commands").default_slot.children[:]
    core.session(link)
    await until(core, lambda: state_of(dialog)["Sessions"].startswith("1 open"))
    state = state_of(dialog)
    check("a login through it: its session, and no more logins (it was for one)", state["Sessions"] == "1 open, 1 logins so far"
          and state["Logins"] == "takes no more logins: used" and "text-amber-9" in style_of(dialog, "Logins")
          and state["Valid"] == "no more logins: used; its sessions go on", state)
    check("…New password is not offered any more (no login to take); the commands stay as they were drawn",
          not shown_button(dialog, "New password") and by_testid(dialog, "link-commands").default_slot.children == drawn)
    # time, counted in the page
    published = len(core.xfer.published)
    monkeypatch.setattr(linkwindow, "now", lambda: time.time() + 600)
    ok = await eventually(lambda: "(10:0" in state_of(dialog)["Started"])
    check("ten minutes later: counted in the page, nothing published for it", ok and len(core.xfer.published) == published, state_of(dialog)["Started"])
    monkeypatch.setattr(linkwindow, "now", time.time)
    # the session ends: nothing left
    core.end(link.sessions[0])
    await until(core, lambda: not button(dialog, "Revoke").enabled)
    state = state_of(dialog)
    check("its session ended: nothing left of it, Revoke has nothing to do", not button(dialog, "Revoke").enabled and state["Sessions"] == "0 open, 1 logins so far"
          and "text-grey-6" in style_of(dialog, "Logins") and state["Valid"] == "no more logins: used", state)
    check("nothing secret in the page, in all of this", browser.leaks(link.password) == [], browser.leaks(link.password))
    click(button(dialog, "Close"))
    ok = await until(core, lambda: not dialogs(user)) and await ended(core, task)
    check("Close closes it; the app is told that nothing shows the links any more", ok and not core.link_viewers, list(core.link_viewers))
  simulate(core, scenario)


def test_a_drive_links_window_and_the_kinds_of_login_and_relay(check, core):
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    browser = Browser(user)
    drive = core.link("drive", "daint", path="/users/me", read_only=True, uses=None, expiry=None, origin="me@daint", dirs=[("HOME", "/users/me")])
    dialog, task = await window_of(user, core, view, drive)
    state, commands = state_of(dialog), commands_of(dialog)
    check("a drive link, read only: said in the title", by_testid(dialog, "link-title").text == f"Link {drive.id}: drive · drive on daint · read only")
    check("…any number of logins, until slurp quits: no Extend lifetime…", state["Logins"] == "takes logins: any number of logins, until slurp quits"
          and state["Valid"] == "until slurp quits" and not shown_button(dialog, "Extend lifetime…") and shown_button(dialog, "New password"), state)
    titles = [v[0] for v in commands.values()]
    check("…its commands: the password, sshfs, Windows (the small window, by hand, WinSCP …)", titles[:2] == ["Password", "Linux, macOS (sshfs): one command"]
          and any(t.startswith("Windows: map the drive with a small window") for t in titles) and len(titles) >= 5
          and commands["link-command-0"][1].startswith("mkdir -p ~/daint && sshfs -o ProxyJump=") and "/users/me" in commands["link-command-0"][1], titles)
    helper = by_testid(dialog, "link-helper")
    check("…the helper: it maps a folder", helper is not None and "It maps a folder ($HOME, $SCRATCH, $PROJECT, … or one you type)" in text_of(helper))
    long = next((v for v in commands.values() if "characters: use Copy" in v[1]), None)
    check("…a long command is cut as in the terminal (Copy has all of it)", long is None or re.search(r" … \(\d+ characters: use Copy\)$", long[1]) is not None, long and long[1][-60:])
    click(button(dialog, "Close"))
    await until(core, lambda: not dialogs(user))
    # a public key: no password anywhere
    key = core.link("shell", "daint", auth="key", public_key="ssh-ed25519 AAAAC3Nza me@laptop", relay="me@relay.example.org", ready=False)
    key.relay_port = 2222 # (an own relay gives the link a port)
    core.ready(key)
    dialog, task = await window_of(user, core, view, key)
    state, commands = state_of(dialog), commands_of(dialog)
    check("a link for a public key: no password (not as dots either), no New password, no helper (it logs in with a password)",
          list(state) == [*STATE, "Login", "Host key", "Sessions"] and state["Login"] == "with your public key only" and "link-password" not in commands and "link-command-0" in commands
          and not shown_button(dialog, "New password") and by_testid(dialog, "link-helper") is None and LV.MASK not in text_of(dialog), list(state))
    check("…through a relay of the user's own: no warning (no third party)", by_testid(dialog, "link-warning") is None
          and state["Relay"] == "ready, via me@relay.example.org port 2222" and "me@relay.example.org" in commands["link-command-0"][1], state["Relay"])
    check("…the key is not in the page", browser.leaks("AAAAC3Nza") == [])
    click(button(dialog, "Close"))
    await until(core, lambda: not dialogs(user))
    # direct: no relay
    direct = core.link("shell", "daint", relay="direct://login.example.org:40022")
    dialog, task = await window_of(user, core, view, direct)
    state, commands = state_of(dialog), commands_of(dialog)
    check("a direct link: where the user's machine connects to; no jump host in its command", state["Relay"] == "ready, directly at login.example.org port 40022"
          and by_testid(dialog, "link-warning") is None and " -J " not in commands["link-command-0"][1] and "login.example.org" in commands["link-command-0"][1],
          (state["Relay"], commands["link-command-0"][1]))
    # its relay lost
    direct.relay_state, direct.relay_error = "broken", "connection refused"
    core.manager_links.events("relay", direct, None, "connection refused")
    await until(core, lambda: "relay lost" in state_of(dialog)["Relay"])
    check("its relay lost: said, in red; nothing to copy until it is back", state_of(dialog)["Relay"] == "relay lost: connection refused (trying again)"
          and "text-red-8" in style_of(dialog, "Relay") and commands_of(dialog) == {} and text_of(by_testid(dialog, "link-commands")) == LV.COMMANDS_WAIT, state_of(dialog)["Relay"])
    core.ready(direct)
    await until(core, lambda: commands_of(dialog))
    check("…back: the commands again", list(commands_of(dialog))[:2] == ["link-password", "link-command-0"] and state_of(dialog)["Relay"].startswith("ready, directly at"))
    # expired
    direct.expiry = 1
    direct.created = time.time() - 5
    await until(core, lambda: "expired" in state_of(dialog)["Logins"])
    state = state_of(dialog)
    check("expired: no more logins, said dim; Extend lifetime… is still offered (the terminal's), New password not",
          state["Logins"] == "takes no more logins: expired" and state["Valid"] == "no more logins: expired" and "text-grey-6" in style_of(dialog, "Valid")
          and shown_button(dialog, "Extend lifetime…") and not shown_button(dialog, "New password") and not button(dialog, "Revoke").enabled, state)
    check("nothing secret in the page", browser.leaks(drive.password, direct.password) == [], browser.leaks(drive.password, direct.password))
  simulate(core, scenario)


def test_web_links_windows_and_the_page_that_came_through_one(check, core):
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    browser = Browser(user)
    web = core.link("web", "daint", expiry=7200)
    dialog, task = await window_of(user, core, view, web)
    state, commands = state_of(dialog), commands_of(dialog)
    check("an SSH web link: the rows of an SSH link", by_testid(dialog, "link-title").text == f"Link {web.id}: web · this slurp on testhost"
          and list(state) == [*STATE, "Password", "Host key", "Sessions"] and state["Password"] == LV.MASK, list(state))
    titles = [v[0] for v in commands.values()]
    check("…its commands: the password, the tunnel, the URL of the web UI, the terminal page, PuTTY",
          titles[:3] == ["Password", "1. The tunnel: Linux, macOS, Windows (OpenSSH)", "2. Then open in your browser"] and titles[-1] == "PuTTY" and len(titles) == 5, titles)
    check("…the URLs with their token as dots", commands["link-command-1"][1] == f"http://localhost:8000/?token={LV.MASK}"
          and commands["link-command-2"][1] == f"http://localhost:8000/terminal?token={LV.MASK}", commands["link-command-1"][1])
    check("…their notes say \"beside slurp's terminal\" (a browser has no \"this terminal\")", "beside slurp's terminal (both work at the same time)" in commands["link-command-1"][2]
          and "this terminal" not in text_of(dialog), commands["link-command-1"][2])
    check("…the terminal page: \"slurp's terminal\", not \"this very screen\" (the page is no terminal)", commands["link-command-2"][0] == "Or the terminal page: slurp's terminal in the browser"
          and commands["link-command-2"][2].startswith("one view of slurp's terminal is active at a time: as long as the terminal itself is, the browser shows a lock screen")
          and "this very screen" not in text_of(dialog) and "this one" not in text_of(dialog), commands["link-command-2"])
    helper = by_testid(dialog, "link-helper")
    check("…the helper: it opens this slurp in the browser", helper is not None and "It opens this slurp in your browser (the tunnel runs in the helper" in text_of(helper))
    check("…not the page's own link: nothing says so", "this page" not in text_of(dialog) and "this view" not in text_of(dialog))
    core.session(web, kind="web")
    await until(core, lambda: state_of(dialog)["Sessions"].startswith("1 open"))
    check("a browser logged in through it: its session", state_of(dialog)["Sessions"] == "1 open, 1 logins so far", state_of(dialog)["Sessions"])
    came_through(user, server, web)
    await eventually(lambda: "this page" in state_of(dialog)["Sessions"], 2.5)
    check("the page came through it: said (per link: a page does not know its session)",
          state_of(dialog)["Sessions"] == "1 open, 1 logins so far  ◀ this page came through this link", state_of(dialog)["Sessions"])
    click(button(dialog, "Close"))
    await until(core, lambda: not dialogs(user))
    # Cloudflare
    cloud = core.link("web", "daint", cloudflare=True, ready=False, expiry=None)
    dialog, task = await window_of(user, core, view, cloud)
    state = state_of(dialog)
    check("a Cloudflare link, its tunnel not ready: no logins and no password, its address comes", list(state) == [*STATE, "Address"]
          and state["Address"] == "comes when the tunnel is ready" and state["Relay"] == "connecting to Cloudflare"
          and state["Logins"] == "the address opens it, until slurp quits" and commands_of(dialog) == {}, state)
    check("…no New password; what Cloudflare means (the setup's warning)", not shown_button(dialog, "New password") and not shown_button(dialog, "Extend lifetime…")
          and text_of(by_testid(dialog, "link-warning")).startswith("Cloudflare: a free quick tunnel (no account)."), text_of(by_testid(dialog, "link-warning"))[:50])
    core.ready(cloud)
    await until(core, lambda: commands_of(dialog))
    state, commands = state_of(dialog), commands_of(dialog)
    address = f"https://words-{cloud.id}.trycloudflare.com/?token={LV.MASK}"
    check("…ready: its address, the token as dots, in its row and in what is copied", state["Address"] == address
          and state["Relay"] == f"ready, at https://words-{cloud.id}.trycloudflare.com (Cloudflare)" and list(commands) == ["link-command-0", "link-command-1"]
          and commands["link-command-0"][:2] == ["Open in your browser (anywhere: nothing to install, no password)", address]
          and commands["link-command-1"][1] == f"https://words-{cloud.id}.trycloudflare.com/terminal?token={LV.MASK}", (state["Address"], commands))
    check("…no helper (its address opens in any browser); the address is the key: said", by_testid(dialog, "link-helper") is None
          and commands["link-command-0"][2].startswith("the address is the key: whoever has it gets this slurp") and "beside slurp's terminal" in commands["link-command-0"][2])
    check("…this page came through no Cloudflare link: no note", by_testid(dialog, "cloudflare-note") is None)
    click(button(dialog, "Close"))
    await until(core, lambda: not dialogs(user))
    # the page came through the Cloudflare link
    came_through(user, server, cloud)
    core.cloudflare = {cloud.id}
    dialog, task = await window_of(user, core, view, cloud)
    note = by_testid(dialog, "cloudflare-note")
    check("the page came through the Cloudflare link: said at its address", state_of(dialog)["Address"] == address + LV.THIS_PAGE_ROW, state_of(dialog)["Address"])
    check("…and that Cloudflare carries what Copy and Open on my computer send (both send the real value to the browser)", note is not None and note.text == LV.CLOUDFLARE_COPY
          and note.text.startswith("This page came through a Cloudflare web link: Cloudflare carries what Copy and Open on my computer send to this browser, and can read it"), note and note.text)
    click(button(dialog, "Close"))
    await until(core, lambda: not dialogs(user))
    dialog, task = await window_of(user, core, view, web)
    check("…in the window of another link too (its Copy passes Cloudflare as well)", by_testid(dialog, "cloudflare-note") is not None
          and "this page" not in state_of(dialog)["Sessions"], state_of(dialog)["Sessions"])
    check("neither a password nor a token in the page, in all of this", browser.leaks(web.password, TOKEN) == [], browser.leaks(web.password, TOKEN))
  simulate(core, scenario)


def test_copy_hands_the_real_text_to_the_clipboard_only(check, core, monkeypatch):
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    browser = Browser(user)
    shell, web, cloud = core.link("shell", "daint"), core.link("web", "daint"), core.link("web", "daint", cloudflare=True)
    secrets = (shell.password, web.password, TOKEN)
    dialog, task = await window_of(user, core, view, shell)
    click(copy_of(dialog, "link-password"))
    await until(core, lambda: browser.copied)
    check("Copy of the password: the real one, to the clipboard; said, not shown", browser.copied == [shell.password]
          and f"copied the password of link {shell.id} (the browser's clipboard)" in notes(user) and browser.leaks(*secrets) == [], (len(browser.copied), browser.leaks(*secrets)))
    check("(the test's own eyes see what the page shows and what was sent to it: the dots, the command)", browser.leaks(LV.MASK, "ssh -J ", "no such text") == [0, 1]
          and any(kind == "update" and LV.MASK in data for kind, data in browser.sent) and any(kind == "notify" for kind, _ in browser.sent), browser.leaks(LV.MASK, "ssh -J "))
    click(copy_of(dialog, "link-command-0"))
    await until(core, lambda: len(browser.copied) == 2)
    check("Copy of a command: all of it", len(browser.copied) == 2 and browser.copied[1].startswith("ssh -J ")
          and browser.copied[1] == commands_of(dialog)["link-command-0"][1] and "copied Linux, macOS, Windows (OpenSSH) (the browser's clipboard)" in notes(user), notes(user)[-1:])
    click(button(dialog, "Copy helper link"))
    await until(core, lambda: len(browser.copied) == 3)
    check("Copy helper link: the slurp:// link, with how to open it by hand", len(browser.copied) == 3 and browser.copied[2].startswith("slurp://shell?v=1&") and f"id={shell.id}" in browser.copied[2]
          and shell.password not in browser.copied[2]
          and f"copied the helper link of link {shell.id} (Windows: Win+R, paste, Enter; Linux: xdg-open 'link') (the browser's clipboard)" in notes(user), notes(user)[-1:])
    click(button(dialog, "Open on my computer"))
    await until(core, lambda: browser.helper)
    said = by_testid(dialog, "link-helper-said")
    await until(core, lambda: said.visible, 2)
    check("Open on my computer: the page opens the helper's link itself, in a frame nobody sees; what happens next is said in the helper's box",
          browser.helper == [browser.copied[2]] and len(browser.copied) == 3 and said.visible and said.text == LV.HELPER_OPENED and LV.HELPER_OPENED not in notes(user), said.text)
    from slurp.web import linkwindow
    from nicegui import ui
    answers = ui.run_javascript
    async def no_answer(code, timeout=1):
      raise TimeoutError("JavaScript did not respond within 5.0 s")
    for opens, why in ((False, "it did not let the page"), (None, "it did not answer in time")):
      browser.opens = opens
      monkeypatch.setattr(ui, "run_javascript", answers if opens is not None else no_answer)
      click(button(dialog, "Open on my computer"))
      await eventually(lambda: said.text != LV.HELPER_OPENED and why in said.text)
      monkeypatch.setattr(ui, "run_javascript", answers)
      check(f"…a browser that did not open it ({why}): said so in the helper's box, with the button that copies it; not \"hands the link to the slurp helper\"",
            said.visible and said.text == linkwindow.HELPER_NOT_OPENED.format(why=why) and "Copy helper link" in said.text and "text-amber-9" in said.classes
            and "text-green-8" not in said.classes and len(browser.helper) == 1 and len(browser.copied) == 3 and browser.leaks(*secrets) == [], (said.text, said.classes))
    browser.opens = True
    click(button(dialog, "Open on my computer"))
    await eventually(lambda: said.text == LV.HELPER_OPENED)
    check("…opened after all: said as before", said.text == LV.HELPER_OPENED and "text-green-8" in said.classes and len(browser.helper) == 2, said.text)
    del browser.helper[1:]
    browser.clipboard = False # (a page not served over https)
    before = len(dialogs(user))
    click(copy_of(dialog, "link-password"))
    await until(core, lambda: any("not copied" in m for m in notes(user)))
    check("a browser that gives the page no clipboard: said, and shown nowhere (no dialog with the text)", len(dialogs(user)) == before and len(browser.copied) == 3
          and any(m.startswith(f"the password of link {shell.id}: not copied. This browser does not let the page") for m in notes(user)) and browser.leaks(*secrets) == [], notes(user)[-1:])
    browser.clipboard = True
    click(button(dialog, "Close"))
    await until(core, lambda: not dialogs(user))
    # a web link: the token
    dialog, task = await window_of(user, core, view, web)
    click(copy_of(dialog, "link-command-1"))
    await until(core, lambda: len(browser.copied) == 4)
    check("Copy of a web link's URL: with its real token, which the page shows as dots", browser.copied[3:] == [f"http://localhost:8000/?token={TOKEN}"]
          and commands_of(dialog)["link-command-1"][1] == f"http://localhost:8000/?token={LV.MASK}" and browser.leaks(*secrets) == [], browser.leaks(*secrets))
    click(button(dialog, "Open on my computer"))
    await until(core, lambda: len(browser.helper) == 2)
    check("…Open on my computer of a web link: its helper link carries the token, to the helper only", len(browser.helper) == 2
          and browser.helper[1].startswith("slurp://web?") and f"tok={TOKEN}" in browser.helper[1] and web.password not in browser.helper[1] and browser.leaks(*secrets) == [],
          browser.leaks(*secrets))
    click(button(dialog, "Close"))
    await until(core, lambda: not dialogs(user))
    dialog, task = await window_of(user, core, view, cloud)
    click(copy_of(dialog, "link-command-0"))
    await until(core, lambda: len(browser.copied) == 5)
    check("…a Cloudflare link's address: the same", browser.copied[4:] == [f"https://words-{cloud.id}.trycloudflare.com/?token={TOKEN}"] and browser.leaks(*secrets) == [])
    # a relay lost since the window drew its commands (within the last second: the page does not know yet)
    cloud.relay_state, n = "broken", len(browser.copied)
    click(copy_of(dialog, "link-command-0"))
    await eventually(lambda: LV.COMMANDS_WAIT in notes(user))
    check("a Copy of a command whose link is not ready any more: refused in the terminal's words, nothing copied, nothing said to be",
          len(browser.copied) == n and notes(user)[-1] == LV.COMMANDS_WAIT and browser.leaks(*secrets) == [], notes(user)[-1:])
    cloud.relay_state = "ready"
    # what is not there any more
    core.manager_links.links.remove(cloud) # (the app dropped it; the page's snapshot does not know yet)
    click(copy_of(dialog, "link-command-0"))
    await eventually(lambda: "that is not there (any more)" in notes(user))
    check("a Copy of what the app has no more: said, nothing copied", len(browser.copied) == 5 and notes(user)[-1] == "that is not there (any more)", notes(user)[-1:])
    click(button(dialog, "Close"))
    await eventually(lambda: not dialogs(user))
    dialog, task = await window_of(user, core, view, shell)
    core.manager_links.links.remove(shell)
    click(button(dialog, "Open on my computer"))
    await eventually(lambda: notes(user)[-1] == "that is not there (any more)")
    check("…Open on my computer the same: nothing is opened", len(browser.helper) == 2 and notes(user)[-1] == "that is not there (any more)", notes(user)[-1:])
    check("the app's log and what the terminal was told have none of them either", not any(s in str(n) for n in core.xfer.notes for s in secrets))
  simulate(core, scenario)


def test_new_password(check, core):
  from test_pages import simulate
  from slurp.web import linkwindow
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    browser = Browser(user)
    link = core.link("shell", "daint", uses=None)
    old = link.password
    dialog, task = await window_of(user, core, view, link)
    drawn = by_testid(dialog, "link-commands").default_slot.children[:]
    check("New password: its tooltip says what happens to the old one", tip_of(dialog, button(dialog, "New password")) == "the old one stops working")
    click(button(dialog, "New password"))
    await until(core, lambda: link.password != old)
    await until(core, lambda: any("new password" in m for m in notes(user)))
    said = [m for m in notes(user) if "new password" in m]
    check("New password: the app makes one (no question, as the terminal)", link.password != old and len(link.password) == 20)
    check("…said once, by the app, to every view (with who did it), not by the page too", said == [f"link {link.id} (shell on daint) got a new password from a browser: the old one stops working"], said)
    check("…the page still shows dots: nothing to draw again, neither password in it", state_of(dialog)["Password"] == LV.MASK
          and by_testid(dialog, "link-commands").default_slot.children == drawn and browser.leaks(old, link.password) == [], browser.leaks(old, link.password))
    click(copy_of(dialog, "link-password"))
    await until(core, lambda: browser.copied)
    check("…Copy hands out the new one", browser.copied == [link.password])
    came_through(user, server, "abcd1234")
    click(button(dialog, "New password"))
    await until(core, lambda: any("through web link abcd1234" in m for m in notes(user)))
    check("from a page that came through a web link: said with that link", any(m == f"link {link.id} (shell on daint) got a new password from a browser (through web link abcd1234): "
          "the old one stops working" for m in notes(user)), notes(user)[-1:])
    # refused
    core.manager_links.revoke(link) # (in slurp's terminal; the page's snapshot follows in a moment)
    before = link.password
    await start(view, linkwindow.LinkWindow(view, link.id).new_password())
    check("of a link that takes no more logins (revoked meanwhile): refused, said to this page", link.password == before and notes(user)[-1] == f"link {link.id} takes no more logins", notes(user)[-1:])
    await until(core, lambda: not shown_button(dialog, "New password"))
    check("…and the button goes with the next snapshot", not shown_button(dialog, "New password"))
    await start(view, linkwindow.LinkWindow(view, "nosuch").new_password())
    check("of a link that is gone: said", notes(user)[-1] == "that link is gone", notes(user)[-1:])
  simulate(core, scenario)


def test_extend_lifetime(check, core):
  from nicegui import ui
  from test_pages import simulate
  from slurp.web import linkwindow
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    link = core.link("shell", "daint", uses=None)
    end = link.expires
    dialog, task = await window_of(user, core, view, link)
    click(button(dialog, "Extend lifetime…"))
    await until(core, lambda: len(dialogs(user)) == 2)
    ask = top(user)
    choice = next(e for e in ask.descendants() if isinstance(e, ui.select))
    check("Extend lifetime…: its dialog over the window, one that asks (only its buttons and Esc close it)", ask is not dialog and ask.props.get(KEEP) is True
          and "persistent" not in ask.props and text_of(ask).startswith(f"Extend the lifetime of link {link.id}"), ask.props)
    check("…Longer by: the terminal's choices, an hour first", choice.props.get("label") == "Longer by" and list(choice.options.values()) == [label for label, _ in LV.EXTEND_CHOICES]
          and choice.value == 3600, choice.options)
    until_text = lambda: text_of(by_testid(ask, "extend-until"))
    first = until_text()
    check("…until when it is valid now, and with that much more", re.fullmatch(rf"now until {END} → until {END}", first) is not None, first)
    choice.set_value(7 * 86400)
    await eventually(lambda: until_text() != first)
    check("…it follows the choice (a week: with the day)", re.fullmatch(rf"now until {END} → until \w{{3}} \d\d \w{{3}} \d\d:\d\d", until_text()) is not None, until_text())
    click(button(ask, "Cancel"))
    await until(core, lambda: len(dialogs(user)) == 1)
    check("Cancel: nothing extended, the window stays", link.expires == end and top(user) is dialog and not any("extended" in m for m in notes(user)))
    click(button(dialog, "Extend lifetime…"))
    await until(core, lambda: len(dialogs(user)) == 2)
    ask = top(user)
    next(e for e in ask.descendants() if isinstance(e, ui.select)).set_value(2 * 3600)
    click(button(ask, "Extend"))
    await until(core, lambda: link.expires != end)
    await until(core, lambda: any("extended" in m for m in notes(user)))
    said = [m for m in notes(user) if "extended" in m]
    check("Extend: two hours more, from its end", abs(link.expires - (end + 7200)) < 2 and len(dialogs(user)) == 1, link.expires - end)
    check("…said once, by the app, to every view", len(said) == 1 and said[0].startswith(f"link {link.id} (shell on daint) extended from a browser: until "), said)
    await until(core, lambda: "for 179:" in state_of(dialog)["Logins"] or "for 180:" in state_of(dialog)["Logins"])
    check("…the window follows", re.search(r"for 1(79|80):\d\d more", state_of(dialog)["Logins"]) is not None, state_of(dialog)["Logins"])
    answer = start(view, linkwindow.extend(view, link.id))
    await until(core, lambda: len(dialogs(user)) == 2)
    click(button(top(user), "Cancel"))
    await until(core, answer.done)
    check("extend() answers whether it was extended: not after Cancel", answer.result() is False)
    end = link.expires
    answer = start(view, linkwindow.extend(view, link.id))
    await until(core, lambda: len(dialogs(user)) == 2)
    click(button(top(user), "Extend"))
    await until(core, answer.done)
    check("…it was: an hour more", answer.result() is True and abs(link.expires - (end + 3600)) < 2)
    # refusals
    web = core.link("web", "daint")
    answer = start(view, linkwindow.extend(view, web.id))
    await until(core, lambda: len(dialogs(user)) == 2)
    core.manager_links.revoke(web) # (meanwhile, in slurp's terminal: it ends, its token is gone)
    await until(core, lambda: web.web_ended)
    click(button(top(user), "Extend"))
    await until(core, answer.done)
    check("a web link that ended meanwhile: refused, said to this page, with why", answer.result() is False
          and notes(user)[-1] == f"web link {web.id} cannot be extended: it ended: its URL opens nothing any more (make a new one)", notes(user)[-2:])
    forever = core.link("shell", "daint", expiry=None)
    answer = start(view, linkwindow.extend(view, forever.id))
    await until(core, lambda: len(dialogs(user)) == 2)
    click(button(top(user), "Extend"))
    await until(core, answer.done)
    check("one without an end: refused by the app (the window does not offer it)", answer.result() is False and notes(user)[-1] == f"link {forever.id} cannot be extended", notes(user)[-1:])
    check("one that is gone: said, no dialog", await start(view, linkwindow.extend(view, "nosuch")) is False and notes(user)[-1] == "that link is gone" and len(dialogs(user)) == 1)
  simulate(core, scenario)


def test_revoke(check, core):
  from test_pages import simulate
  from slurp.web import linkwindow
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    link = core.link("shell", "daint", uses=None)
    core.session(link); core.session(link)
    dialog, task = await window_of(user, core, view, link)
    click(button(dialog, "Revoke"))
    await until(core, lambda: len(dialogs(user)) == 2)
    ask = top(user)
    check("Revoke asks: a dialog that only its buttons and Esc close", ask.props.get(KEEP) is True and "persistent" not in ask.props, ask.props)
    check("…the terminal's question, with its sessions", text_of(ask) == f"Revoke link {link.id}No more logins with it, and its 2 open sessions end.NoRevoke", text_of(ask))
    check("…nothing about this page (it came through no link)", "this page" not in text_of(ask))
    click(button(ask, "No"))
    await until(core, lambda: len(dialogs(user)) == 1)
    check("No: not revoked, the window stays", not link.revoked and top(user) is dialog)
    click(button(dialog, "Revoke"))
    await until(core, lambda: len(dialogs(user)) == 2)
    click(button(top(user), "Revoke"))
    await until(core, lambda: link.revoked)
    await until(core, lambda: "revoked" in state_of(dialog)["Logins"])
    state = state_of(dialog)
    check("Revoke: revoked by the app; the window stays and says so", link.revoked and len(dialogs(user)) == 1 and state["Logins"] == "takes no more logins: revoked"
          and state["Valid"].startswith("no more logins: revoked"), state)
    check("…nothing more to do with it: no New password, no Extend lifetime…, Revoke off", not shown_button(dialog, "New password") and not shown_button(dialog, "Extend lifetime…")
          and (not button(dialog, "Revoke").enabled or bool(link.live_sessions)), state)
    said = [m for m in notes(user) if "revoked" in m]
    check("…said once, by the app", said == [f"link {link.id} (shell on daint) revoked from a browser"], said)
    for s in list(link.live_sessions):
      core.end(s)
    await until(core, lambda: not button(dialog, "Revoke").enabled)
    answer = start(view, linkwindow.revoke(view, link.id))
    await until(core, lambda: len(dialogs(user)) == 2)
    check("…the question of a link without sessions", text_of(top(user)).startswith(f"Revoke link {link.id}No more logins with it."), text_of(top(user)))
    click(button(top(user), "Revoke"))
    await until(core, answer.done)
    check("a link that has ended already: refused, said to this page", answer.result() is False and notes(user)[-1] == f"link {link.id} has ended already", notes(user)[-1:])
    check("one that is gone: said, no question", await start(view, linkwindow.revoke(view, "nosuch")) is False and notes(user)[-1] == "that link is gone" and len(dialogs(user)) == 1)
  simulate(core, scenario)


def test_revoke_of_the_link_the_page_came_through(check, core, monkeypatch):
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    web, other = core.link("web", "daint"), core.link("web", "daint")
    core.session(web, kind="web")
    came_through(user, server, web)
    dialog, task = await window_of(user, core, view, other)
    click(button(dialog, "Revoke"))
    await until(core, lambda: len(dialogs(user)) == 2)
    check("another web link: no warning about this page", "this page" not in text_of(top(user)), text_of(top(user)))
    click(button(top(user), "No"))
    await until(core, lambda: len(dialogs(user)) == 1)
    click(button(dialog, "Close"))
    await until(core, lambda: not dialogs(user))
    dialog, task = await window_of(user, core, view, web)
    click(button(dialog, "Revoke"))
    await until(core, lambda: len(dialogs(user)) == 2)
    ask = top(user)
    warning = by_testid(ask, "revoke-text").default_slot.children[-1]
    check("the link this page came through: the question warns that this may end this page (decision 8), in bold red",
          text_of(ask).startswith(f"Revoke link {web.id}No more logins with it, and its 1 open session end.\n\nThis page came through this link: revoking it may end this page")
          and "text-red-8" in warning.classes and "text-weight-bold" in warning.classes and "this very view" not in text_of(ask), text_of(ask))
    # the app ends the link's pages while it revokes: this one is deleted before the answer is back
    real, told = core.link_revoke, len(notes(user))
    async def revoke_and_end(link_id, by=""):
      await real(link_id, by=by)
      await asyncio.sleep(0.1)
      user.client.delete() # (WebServer._end_pages: "Session ended.", then the page is gone)
      return False, "said to a page that is gone"
    monkeypatch.setattr(core, "link_revoke", revoke_and_end)
    click(button(ask, "Revoke"))
    ok = await ended(core, task, 5)
    check("Revoke: revoked, said to be done from a browser through that very link; its pages were told (the app's end of a web link)",
          web.revoked and core.xfer.ended == [web.id] and any(f"web link {web.id} (this slurp on testhost) revoked from a browser (through web link {web.id})" in n[0] for n in core.xfer.notes),
          core.xfer.notes[-1:])
    check("…the page is gone meanwhile: its window ends without an error, nothing is said to it or drawn in it", ok and user.client.is_deleted
          and not any("said to a page that is gone" in m for m in notes(user)[told:]), (task.done(), notes(user)[told:]))
    await until(core, lambda: not core.link_viewers, 2)
    check("…and nothing of it stays with the app", not core.link_viewers, list(core.link_viewers))
  simulate(core, scenario)


def test_a_link_that_goes_while_its_window_is_open(check, core):
  from test_pages import simulate
  from slurp.web import linkwindow
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    link = core.link("shell", "daint")
    dialog, task = await window_of(user, core, view, link)
    core.manager_links.links.remove(link) # (the app dropped it)
    core.links_changed()
    ok = await until(core, lambda: not dialogs(user)) and await ended(core, task)
    check("the link is gone from the app: its window closes and says so", ok and notes(user)[-1] == "that link is gone" and not core.link_viewers, notes(user)[-1:])
    await start(view, linkwindow.open_link(view, link.id))
    check("the window of a link that is gone: said, no dialog", not dialogs(user) and notes(user)[-2:] == ["that link is gone"] * 2, notes(user)[-2:])
    # two windows of one link (the ending warning's "Its window" over one that is open): each its own
    link = core.link("shell", "daint")
    first, task1 = await window_of(user, core, view, link)
    second, task2 = await window_of(user, core, view, link, n=2)
    check("a link shown twice in a page: two windows, each followed by the app", first is not second and len(core.link_viewers) == 2, list(core.link_viewers))
    click(button(second, "Close"))
    await until(core, lambda: len(dialogs(user)) == 1)
    core.session(link)
    await until(core, lambda: state_of(first)["Sessions"].startswith("1 open"))
    check("…one closed: the other goes on", await ended(core, task2) and len(core.link_viewers) == 1 and state_of(first)["Sessions"].startswith("1 open") and seen(first))
  simulate(core, scenario)


def test_a_secret_does_not_arrive_after_the_page_said_it_was_not_copied(check, core, monkeypatch):
  """NiceGUI keeps what it could not send, and what it sent in the last seconds, to send it when the page's socket is
  back: a Copy's script would put the password on the clipboard long after "not copied". A page without a socket is
  sent no secret, and a script that got no answer in time is withdrawn (web/clipboard.py: run_secret)"""
  from test_pages import simulate
  from nicegui import ui
  from slurp.web import clipboard, linkwindow
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    browser = Browser(user)
    shell, web = core.link("shell", "daint"), core.link("web", "daint")
    dialog, task = await window_of(user, core, view, shell)
    outbox = user.client.outbox
    held = lambda: [m[2].get("code", "") for m in list(outbox.messages) + [e[2] for e in outbox.message_history] if m[1] == "run_javascript"]  # noqa: E731
    secret = lambda: any(s in code for code in held() for s in (shell.password, TOKEN))  # noqa: E731
    # no answer in time: the script is withdrawn, wherever NiceGUI holds it
    answers = ui.run_javascript
    sent = []
    async def no_answer(code, timeout=1):
      user.client.run_javascript(code) # (enqueued, as NiceGUI does; nobody answers)
      sent.append(code)
      raise TimeoutError("JavaScript did not respond within 5.0 s")
    monkeypatch.setattr(ui, "run_javascript", no_answer)
    click(copy_of(dialog, "link-password"))
    await eventually(lambda: any("not copied" in m for m in notes(user)))
    monkeypatch.setattr(ui, "run_javascript", answers)
    check("a Copy that got no answer: said so, and why", len(sent) == 1 and shell.password in sent[0]
          and f"the password of link {shell.id}: not copied. {clipboard.NO_ANSWER}" in notes(user), notes(user)[-1:])
    await eventually(lambda: not outbox.messages)
    check("…its script is withdrawn: what NiceGUI holds to send (again) has no secret, and none reached the clipboard", not secret() and browser.copied == []
          and "return false;" in held(), held())
    check("…what was sent meanwhile had none either", browser.leaks(shell.password, TOKEN) == [], browser.leaks(shell.password, TOKEN))
    # the page's socket is down: nothing is sent
    socket = next(iter(user.client._socket_to_document_id), "")
    tab = user.client.tab_id
    user.client.handle_disconnect(socket)
    before = len(held())
    click(copy_of(dialog, "link-password"))
    await eventually(lambda: any(m[1] == "notify" and "not connected" in str(m[2]) for m in outbox.messages))
    check("a Copy while the page has no socket: no script with the password waits for it to come back", not user.client.has_socket_connection and not secret()
          and len(held()) == before, held())
    check("…said so (the page shows it once it is connected again)", any(m[1] == "notify" and f"the password of link {shell.id}: not copied. {clipboard.NOT_CONNECTED}" in str(m[2])
                                                                           for m in outbox.messages), [m[1] for m in outbox.messages])
    click(button(dialog, "Open on my computer"))
    said = by_testid(dialog, "link-helper-said")
    await eventually(lambda: said.visible)
    check("Open on my computer the same: nothing sent, said in the helper's box", not secret() and len(held()) == before and browser.helper == []
          and said.text == linkwindow.HELPER_NOT_OPENED.format(why=linkwindow.NOT_CONNECTED), said.text)
    user.client.tab_id = tab # (connected again)
    user.client._socket_to_document_id[socket] = "document"
    await eventually(lambda: not outbox.messages)
    check("connected again: nothing lands on the clipboard, nothing is opened", browser.copied == [] and browser.helper == [] and browser.leaks(shell.password, TOKEN) == [])
    click(copy_of(dialog, "link-password"))
    await until(core, lambda: browser.copied)
    check("…and a Copy copies", browser.copied == [shell.password], len(browser.copied))
    check("the web link is not in any of it", web.web_token not in repr(held()))
  simulate(core, scenario)


def test_withdraw_reaches_what_is_not_sent_and_what_is_kept(check):
  import types
  from slurp.web import clipboard
  waiting, kept, other = {"code": "copy(SECRET)", "request_id": "r1"}, {"code": "copy(SECRET)", "_id": 3}, {"code": "scroll()"}
  box = types.SimpleNamespace(messages=[("c", "run_javascript", waiting), ("c", "notify", {"message": "x"}), ("c", "run_javascript", other)],
                              message_history=[(3, 0.0, ("c", "run_javascript", kept)), (4, 0.0, ("c", "update", {}))])
  clipboard.withdraw(types.SimpleNamespace(outbox=box), "copy(SECRET)")
  check("the script not sent yet and the one kept to send again run nothing; the others stay", waiting == {"code": "return false;", "request_id": "r1"}
        and kept == {"code": "return false;", "_id": 3} and other == {"code": "scroll()"}, (waiting, kept, other))
  clipboard.withdraw(types.SimpleNamespace(), "copy(SECRET)") # (a NiceGUI that keeps them elsewhere: logged, not raised)
