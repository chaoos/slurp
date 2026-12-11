"""What both frontends show of links and drives (slurp/linkview.py): the setup's relay and its warning, a link's
window as rows and commands, its masked copy for a browser, the table of links and sessions, Extend, the ending
warning, the countdown, the drive's state and buttons, the footer"""
import time
import types

from slurp import linkview as LV
from slurp.links import share as sh


def link(kind="shell", **kw):
  return sh.Link(kind, f"{kind} on daint", "daint", lambda: [], **{"relay": "ssh-j.com", **kw})


def session(l, sid="s1", kind="shell", **kw):
  s = sh.Session(l, sid, kind=kind, client="OpenSSH_9.6", **kw)
  l.sessions.append(s)
  return s


def test_setup_relay(check, monkeypatch, tmp_path):
  monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
  check("the relays a kind can take: Cloudflare and the same machine for web links only", not {"cloudflare", "local"} & {r[0] for r in LV.relay_choices("shell")}
        and [r[0] for r in LV.relay_choices("web")][:4] == ["local", "direct", "tailscale", "cloudflare"])
  check("the choice of a setting", [LV.relay_choice(r) for r in ("ssh-j.com", "sshj://my.host", "direct://h:22", "me@relay", "sshreach://u@fw1.sshreach.me:1", "pinggy")]
        == [("sshj", ""), ("custom", "sshj://my.host"), ("direct", ""), ("custom", "me@relay"), ("sshreach", "u@fw1.sshreach.me:1"), ("pinggy", "")])
  check("the relay of a choice and its fields", LV.relay_from("sshj") == "ssh-j.com" and LV.relay_from("direct", host="login.example.org", port="2222") == "direct://login.example.org:2222"
        and LV.relay_from("direct", fqdn="here.example.org") == "direct://here.example.org" and LV.relay_from("custom", custom=" me@relay ") == "me@relay"
        and LV.relay_from("sshreach", sshreach="u@fw1.sshreach.me:10248") == "sshreach://u@fw1.sshreach.me:10248")
  def refused(*a, **kw):
    try:
      LV.relay_from(*a, **kw)
    except ValueError as e:
      return str(e)
  check("not valid: said", refused("custom") == LV.NO_RELAY and refused("custom", custom="ssh-j.com") == "ssh-j.com: that is one of the choices above, pick it there"
        and refused("direct", host="h", port="x") == "the port x is not a number" and "sshreach.me: give" in refused("sshreach", sshreach="nothing"))
  check("typed into the custom field: that choice (a direct one: its host and port)", LV.choice_typed("ssh-j.com") == ("sshj", None, None)
        and LV.choice_typed("direct://h.example.org:2200") == ("direct", "h.example.org", "2200") and LV.choice_typed("me@relay") == ("custom", None, None))
  check("the rows a choice shows", LV.shown_fields("direct") == {"direct": True, "sshreach": False, "custom": False, "tailscale": False, "ssh": True}
        and not LV.shown_fields("cloudflare")["ssh"])
  parts, public, relay = LV.setup_warning("shell", "sshj")
  check("the warning of a public relay: yellow, with what it gives", public and relay == "ssh-j.com" and parts[0][1] == "yellow"
        and "a PUBLIC relay" in parts[0][0] and "gets a shell as you" in parts[0][0], parts)
  parts, public, relay = LV.setup_warning("drive", "custom")
  check("not valid: what the choice is (dim), then what is wrong (red)", not public and relay == "" and [s for _, s in parts] == ["dim", "red"]
        and parts[0][0].startswith("Relay (user@host): a plain OpenSSH jump host") and parts[1][0] == LV.NO_RELAY, parts)
  parts, public, _ = LV.setup_warning("shell", "direct", host="login.example.org", port="2222")
  check("direct: who listens where", not public and "login.example.org port 2222" in parts[0][0] and parts[0][1] == "yellow", parts)
  check("an own relay: dim", LV.warning_text("me@relay", "shell") == [(LV.OWN_NOTE.format(relay="me@relay"), "dim")])
  check("what a setup starts with: the default relay, the fully qualified name", LV.setup_values("shell")["chosen"] == "sshj"
        and LV.setup_values("shell")["fqdn"] and LV.setup_values("shell")["port"] == "", LV.setup_values("shell"))
  LV.keep_relay("shell", "direct", "direct://login.example.org:2222")
  check("the relay is kept: direct, its host and port for the machine slurp runs on", LV.relay_setting("shell") == "direct"
        and LV.direct_setting() == ("login.example.org", "2222") and LV.setup_values("shell")["chosen"] == "direct", LV.direct_setting())
  LV.keep_relay("web", "cloudflare", "cloudflare")
  check("web links: their own setting (only they can go through Cloudflare)", LV.relay_setting("web") == "cloudflare" and LV.relay_setting("shell") == "direct")
  LV.keep_relay("shell", "custom", "me@relay")
  check("a custom relay: kept for its field too", LV.relay_setting() == "me@relay" and LV.setup_values("shell")["custom"] == "me@relay")
  check("the texts: titles, logins, expiry", LV.setup_title("web", "this slurp on x") == "Remote web access: this slurp on x"
        and LV.setup_title("drive", "daint /home") == "Drive for your own machine: daint /home" and LV.default_uses("shell") == 1
        and LV.default_uses("web") == 0 and LV.expiry_choices()[-1] == ("until slurp quits", -1) and "(Own terminal: no asyncssh)" in LV.shell_choice_text("no asyncssh"))


def test_new_link(check):
  l = LV.new_link("drive", "daint /home/me", "daint", "rw", "ro", relay="ssh-j.com", uses=0, expiry=-1, path="/home/me", read_only=True)
  check("a drive, read only: the read-only command, any number of logins, until slurp quits",
        (l.kind, l.argv, l.uses, l.expiry, l.read_only, l.path, l.auth) == ("drive", "ro", None, None, True, "/home/me", "password"), l)
  l = LV.new_link("shell", "shell on daint", "daint", "rw", relay="ssh-j.com", uses=1, expiry=900, read_only=True)
  check("a shell: never read only", (l.argv, l.uses, l.expiry, l.read_only) == ("rw", 1, 900, False))
  l = LV.new_link("web", "this slurp", "daint", list, relay="cloudflare", by_key=True, key="nonsense", web=(8001, "tok"))
  check("through Cloudflare: no key asked; the web view's port and token", (l.auth, l.web_port, l.web_token) == ("password", 8001, "tok"))
  try:
    LV.new_link("shell", "shell", "daint", list, by_key=True, key="nonsense")
    refused = ""
  except ValueError as e:
    refused = str(e)
  check("a key that is none: refused", refused == LV.KEY_REFUSAL, refused)
  key = sh.asyncssh.generate_private_key("ssh-ed25519").export_public_key().decode().strip()
  l = LV.new_link("shell", "shell", "daint", list, by_key=True, key=f" {key}\n")
  check("a public key: the link logs in with it", l.auth == "key" and l.public_key == key and LV.key_refusal(key) == "")


def test_a_links_window(check):
  now = time.time()
  l = link(); l.created, l.relay_state, l.relay_port = now - 60, "ready", 0
  rows = dict(LV.link_rows(l, now=now, host_key=("SHA256:abc", "slurp-1234")))
  check("its state: started, valid, relay, logins, the password, the host key, its sessions",
        list(rows) == ["Started", "Valid", "Relay", "Logins", "Password", "Host key", "Sessions"] and rows["Password"] == [(l.password, "bold")]
        and rows["Relay"] == [("ready, via ssh-j.com", "green")] and rows["Logins"][0][0].startswith("takes logins: once, for 59:00 more")
        and rows["Host key"] == [("SHA256:abc  (your ssh shows it on the first connect, as slurp-1234)", "")]
        and rows["Sessions"] == [("0 open, 0 logins so far", "")], rows)
  session(l); l.logins, l.failures = 1, 2
  rows = dict(LV.link_rows(l, session_here=True, now=now, host_key=("f", "a")))
  check("a session of the browser that looks: said", rows["Sessions"] == [("1 open, 1 logins so far, 2 wrong passwords", ""), (LV.THIS_VIEW_SESSION, "bold")], rows["Sessions"])
  check("its title", LV.link_title(l) == f"Link {l.id}: shell · shell on daint" and LV.link_title(link("drive", read_only=True)).endswith(" · read only"))
  commands = LV.link_commands(l)
  check("what it shows to copy: the password, then the commands", commands[0] == ("password", "Password", l.password, "")
        and commands[1][0] == "command 0" and commands[1][2].startswith("ssh -J ") and [c[0] for c in commands[1:]] == [f"command {i}" for i in range(len(commands) - 1)], commands)
  check("a Copy's text and what it is called", LV.copy_text(l, "password") == (l.password, f"the password of link {l.id}")
        and LV.copy_text(l, "command 0") == (sh.client_commands(l)[0][1], sh.client_commands(l)[0][0]) and LV.copy_text(l, "command 99") is None
        and LV.copy_text(l, "nonsense") is None and LV.copy_text(l, "address") is None)
  l.relay_state = "broken"
  check("…no command of a link whose relay is not ready (it would have no port, or the address that is gone); its password still",
        not l.ready() and LV.copy_text(l, "command 0") is None and LV.copy_text(l, "password") == (l.password, f"the password of link {l.id}"))
  l.relay_state = "ready"
  check("a long command: cut, Copy has all of it", LV.shown_command("x" * 401) == "x" * 90 + " … (401 characters: use Copy)" and LV.shown_command("x" * 400) == "x" * 400)
  w = link("web", relay="cloudflare", web_token="SECRET-TOKEN", web_port=8001); w.auth, w.uses, w.relay_state, w.public_host, w.relay_port = "token", None, "ready", "a-b.trycloudflare.com", 443
  rows = dict(LV.link_rows(w, this_view=True, now=now))
  check("a Cloudflare link: its address, this view; no password, no host key, no sessions", "Password" not in rows and "Host key" not in rows and "Sessions" not in rows
        and rows["Address"] == [("https://a-b.trycloudflare.com/?token=SECRET-TOKEN", "bold"), (LV.THIS_VIEW_LINK, "bold")], rows)
  check("…its address to copy", LV.copy_text(w, "address") == (w.url(), f"the address of link {w.id}") and LV.copy_text(w, "password") is None)
  web = LV.link_commands(w, web_ui=True, web=True)
  check("in a page of the web UI: beside slurp's terminal (decision 13)", "beside slurp's terminal" in web[0][3] and "beside this terminal" in LV.link_commands(w, web_ui=True)[0][3], web[0][3])
  check("…the terminal page: slurp's terminal in the browser, not \"this very screen\"; so is what a Copy of it is called",
        web[1][1] == "Or the terminal page: slurp's terminal in the browser" and web[1][3].startswith("one view of slurp's terminal is active at a time: as long as the terminal itself is")
        and LV.copy_text(w, "command 1", web=True) == (w.url("/terminal"), web[1][1]) and LV.copy_text(w, "command 1")[1] == sh.TERMINAL_PAGE[0]
        and not any("this very screen" in c[1] + c[3] or "this one is" in c[3] or "this terminal" in c[3] for c in web), web[1])
  rows = dict(LV.link_rows(w, this_view=True, now=now, web=True))
  check("…the link the page came through: said in the page's words, at a Cloudflare link's address", rows["Address"][1] == ("  ◀ this page came through this link", "bold"), rows["Address"])
  sw = link("web", web_token="SECRET-TOKEN", web_port=8001); sw.relay_state = "ready"
  rows = dict(LV.link_rows(sw, this_view=True, now=now, host_key=("f", "a"), web=True))
  check("…at the sessions of an SSH web link (a page knows its link, not its session), in the same words", rows["Sessions"][1:] == [(LV.THIS_PAGE_ROW, "bold")]
        and dict(LV.link_rows(sw, this_view=True, now=now, host_key=("f", "a")))["Sessions"][1:] == [], rows["Sessions"])
  table = dict(LV.link_table([w, sw, l], now, this_view_link=lambda link: link is sw, web=True))
  check("…in the table: that link's row is marked, whatever its relay; no \"click: disconnect\" (a page has a button)", table[f"link|{sw.id}"][0] == [(sw.id, ""), (" ◀ this page", "bold green")]
        and table[f"link|{w.id}"][0] == [(w.id, "")] and table[f"session|{l.id}|{l.sessions[0].id}"][7] == []
        and dict(LV.link_table([l], now))[f"session|{l.id}|{l.sessions[0].id}"][7] == [("click: disconnect", "red")], table[f"link|{sw.id}"][0])
  check("…Revoke and Disconnect of that link: that this may end this page", LV.revoke_question(sw, True, web=True)[1][-1] == ("\n\n" + LV.REVOKE_THIS_PAGE, "bold red")
        and LV.disconnect_question(l.sessions[0], True, web=True)[1][-1] == ("\n\n" + LV.DISCONNECT_THIS_PAGE, "bold red")
        and "may end this page" in LV.REVOKE_THIS_PAGE and "may end this page" in LV.DISCONNECT_THIS_PAGE and len(LV.revoke_question(sw, False, web=True)[1]) == 1)
  check("…the helper's box and its setup: the page opens the link itself, slurp is open in the browser",
        "hands the link to this browser" in LV.helper_note(l, web=True) and "In slurp's web view" in LV.helper_note(l)
        and all("when slurp is open in your browser" in LV.helper_setup(s)["text"] and "(not" in LV.helper_setup(s)["text"]
                and "when slurp is open" not in LV.helper_setup(s, web=True)["text"] and "the browser):" not in LV.helper_setup(s, web=True)["text"]
                and "Where the browser does not" in LV.helper_setup(s, web=True)["text"] for s in ("Windows", "Linux")))
  tunnel = sh.client_commands(sw)[0]
  check("a web link's tunnel: the password it asks for is above the commands", "It asks for the password (above)" in tunnel[2], tunnel[2])
  title, message, button = LV.revoke_question(l, this_view=True)
  check("Revoke asks: its open sessions end; the browser's own link: said in red", title == f"Revoke link {l.id}" and button == "Revoke"
        and message == [("No more logins with it, and its 1 open session end.", ""), ("\n\n" + LV.REVOKE_THIS_VIEW, "bold red")], message)
  check("…none open", LV.revoke_question(link())[1] == [("No more logins with it.", "")])
  check("Extend is offered while it has an end and is not revoked", LV.can_extend(l) and not LV.can_extend(link(expiry=None)) and not LV.can_extend(link(revoked=True)))
  check("what its commands depend on", LV.commands_key(l) == (True, 0, l.password))


def test_masked(check):
  l = link("web", web_token="SECRET-TOKEN", web_port=8001); l.relay_state = "ready"
  l.server, l.tunnel, l.task = object(), object(), object()
  s = session(l); s.conn, s.proc = object(), object(); s.web_ports.add(4711)
  m = LV.masked(l)
  check("a copy: its password and its token as dots, nothing live", m is not l and m.password == LV.MASK and m.web_token == LV.MASK
        and (m.argv, m.server, m.tunnel, m.task) == (None, None, None, None) and m.id == l.id and l.web_token == "SECRET-TOKEN" and l.password != LV.MASK)
  check("…its sessions: copies, without their connections", len(m.sessions) == 1 and m.sessions[0] is not s and m.sessions[0].link is m
        and (m.sessions[0].conn, m.sessions[0].proc) == (None, None) and m.sessions[0].web_ports == {4711} and m.live_sessions == m.sessions)
  everything = repr(LV.link_rows(m, host_key=("f", "a"))) + repr(LV.link_commands(m)) + repr(LV.copy_text(m, "password")) + repr(sh.client_commands(m)) + m.url()
  check("what is made of the copy has neither", "SECRET-TOKEN" not in everything and l.password not in everything and f"token={LV.MASK}" in everything, everything[:300])
  check("it reads as the link does", m.open() == l.open() and m.expires == l.expires and m.ready() == l.ready() and m.target() == l.target()
        and LV.link_state(m) == LV.link_state(l))
  k = link(auth="key", public_key="ssh-ed25519 AAAA")
  check("a key link: no password, its key not copied", LV.masked(k).password == "" and LV.masked(k).public_key == "")
  l.web_ending = object()
  check("one that is being ended: not to extend", not LV.can_extend(LV.masked(l)))


def test_the_table_of_links(check):
  now = time.time()
  shell, drive, web, other = link(), link("drive", read_only=True), link("web", relay="cloudflare"), link()
  other.tab = "jureca"
  web.auth, web.uses = "token", None
  old = link(); old.created, old.revoked, old.relay_state = now - 7200, True, "closed"
  check("a tab's links: its own and the web links, not those closed for more than an hour", LV.shown_links([shell, drive, web, other, old], "daint", now) == [shell, drive, web])
  s = session(shell, "aa11", started=now - 65); s.bytes_in, s.term, s.size = 2048, "xterm", (80, 24)
  session(drive, "d1", "drive", path="/scratch/me", started=now - 400).ended = now - 300
  session(drive, "d2", "drive", path="/scratch/me", started=now - 200)
  session(drive, "d3", "drive", started=now - 10)
  rows = LV.link_table([shell, drive, web], now, this_view=lambda session: session is s, pages={web.id: 2, shell.id: 5})
  keys = [k for k, _ in rows]
  check("a link's row, under it its sessions; a drive: one row per folder, its newest session", keys == [f"link|{shell.id}", f"session|{shell.id}|aa11",
        f"link|{drive.id}", f"session|{drive.id}|d2", f"session|{drive.id}|d3", f"link|{web.id}"], keys)
  cells = dict(rows)
  text = lambda key: [LV.plain(c) for c in cells[key]]
  check("eight cells each, as the columns", all(len(c) == len(LV.LINK_COLUMNS) for c in cells.values()))
  check("a shell link", text(f"link|{shell.id}")[0] == shell.id and text(f"link|{shell.id}")[2] == "shellshell: shell on daint" and cells[f"link|{shell.id}"][2][0] == ("shell", "icon")
        and text(f"link|{shell.id}")[7] == "1 open, 0 logins", text(f"link|{shell.id}"))
  check("…its session: this view, how long, its client, its traffic", cells[f"session|{shell.id}|aa11"][0] == [("  └ aa11", ""), (" ◀ this view", "bold green")]
        and text(f"session|{shell.id}|aa11")[2] == "shell open · 1:05" and text(f"session|{shell.id}|aa11")[5] == "OpenSSH_9.6"
        and text(f"session|{shell.id}|aa11")[6] == "2.0 kB in, 0 Bytes out, xterm 80×24" and cells[f"session|{shell.id}|aa11"][7] == [("click: disconnect", "red")], cells[f"session|{shell.id}|aa11"])
  check("a drive: read only; its folder, reconnected; one not known yet", text(f"link|{drive.id}")[2] == "drivedrive: daint (read only)"
        and cells[f"session|{drive.id}|d2"][2] == [("/scratch/me · open · 3:20", ""), (" · reconnected 1×", "yellow")]
        and text(f"session|{drive.id}|d3")[2] == "(folder not known yet) · open · 0:10", cells[f"session|{drive.id}|d2"])
  check("a web link: this slurp; the pages of the web UI open through it (only a web link's)", text(f"link|{web.id}")[2] == "webweb: this slurp (all tabs)"
        and text(f"link|{web.id}")[7] == "the address opens it (no logins) · 2 pages of the web UI open" and "page" not in text(f"link|{shell.id}")[7], text(f"link|{web.id}"))
  check("a row's key", LV.row_of(f"session|{shell.id}|aa11") == ("session", shell.id, "aa11") and LV.row_of(f"link|{web.id}") == ("link", web.id, None))
  title, message, button = LV.disconnect_question(drive.sessions[1], this_view=True)
  check("Disconnect asks", title == "Disconnect session d2" and button == "Disconnect" and message[0][0] == f"End the drive of link {drive.id} (drive on daint) from OpenSSH_9.6? "
        "A mounted drive fails until it is unmounted." and message[1] == ("\n\n" + LV.DISCONNECT_THIS_VIEW, "bold red"), message)
  check("health as a part", LV.health_part("good", "healthy") == ("● healthy", "bold green") and LV.health_part(None, "closed") == ("○ closed", "dim"))


def test_lifetime(check):
  now = time.time()
  l = link("web"); l.created, l.expiry = now - 100, 100 + 240
  check("Extend's line: until when now, and with that much more", [s for _, s in LV.extend_text(l, 3600, now)] == ["dim", "", "bold"]
        and LV.extend_text(l, 3600, now)[0][0] == f"now until {LV.end_text(l.expires)}" and LV.extend_text(l, 3600, now)[2][0] == f"until {LV.end_text(l.expires + 3600)}")
  gone = link(); gone.created, gone.expiry = now - 100, 50
  check("…one that ended: from now", LV.extend_text(gone, 3600, now)[0] == ("ended", "dim") and LV.extend_text(gone, 3600, now)[2][0] == f"until {LV.end_text(now + 3600)}")
  check("what is said", LV.extended_text(l) == f"link {l.id} extended: until {LV.end_text(l.expires)}" and LV.extended_text(l, web=True).startswith(f"web link {l.id} extended")
        and LV.not_extended_text(l) == f"link {l.id} cannot be extended: it ended: its URL opens nothing any more (make a new one)")
  left, first, what = LV.web_deadline([link(), l, gone], now)
  check("the web link that ends first (shell links do not count)", first is l and what == "expiry" and round(left) == 240, (left, what))
  l.relay_state, l.relay_until = "ready", now + 60
  check("…its relay's end, when that comes first", LV.web_deadline([l], now)[2] == "relay" and round(LV.web_deadline([l], now)[0]) == 60)
  check("none: None", LV.web_deadline([link()], now) is None and LV.web_deadline([], now) is None)
  check("the countdown", [LV.timer_text(s) for s in (245.9, 3600, 3723)] == ["⏱ 4:05", "⏱ 1:00:00", "⏱ 1:02:03"])
  check("warned once per link, what and end", LV.warn_key(l, "expiry") == (l.id, "expiry", round(l.expires)) and LV.warn_key(l, "relay") == (l.id, "relay", round(l.relay_until)))
  texts = LV.ending_texts(l, "expiry", 240)
  check("the warning: it ends, Extend", texts["title"] == f"The web link {l.id} ends in 4 min" and texts["close"] == "Not now" and texts["extend"] == "Extend lifetime…"
        and texts["text"].startswith('"web on daint" ends then'), texts)
  texts = LV.ending_texts(link("web", relay="pinggy"), "relay", 20)
  check("…its relay ends its tunnel: nothing to extend", "ends its tunnel in 1 min" in texts["title"] and texts["close"] == "Close" and texts["extend"] is None
        and texts["text"].startswith("The free pinggy relay"), texts)


def test_notices(check):
  l = link()
  s = session(l)
  check("a link's events in words", LV.link_notice("login", l, s, "") == (f"shell opened through link {l.id} (shell on daint)", "information", 8)
        and LV.link_notice("failure", l, None, "wrong password from 1.2.3.4") == (f"link {l.id} (shell on daint): wrong password from 1.2.3.4", "warning", 8)
        and LV.link_notice("locked", l, None, "")[1:] == ("error", 15) and LV.link_notice("ended", l, s, "")[0] == f"shell through link {l.id} (shell on daint) ended"
        and LV.link_notice("closed", l, None, "expired")[0].endswith("takes no more logins: expired") and LV.link_notice("closed", l, None, "revoked") is None
        and LV.link_notice("relay", l, None, "") is None)
  l.relay_state = "broken"
  check("…its relay lost", LV.link_notice("relay", l, None, "no route") == (f"link {l.id} (shell on daint): relay lost: no route", "warning", 10))
  w = link("web", web_token="SECRET-TOKEN")
  said = [LV.change_notice(kind, w, by) for kind in LV.CHANGES for by in (None, "abcd1234")]
  check("what someone did to a link, for every view: who did it, never its password or token", all(w.password not in m and "SECRET-TOKEN" not in m for m, _, _ in said)
        and said[0][0].startswith(f"web link {w.id} (web on daint) made in slurp's terminal: until ") and said[0][1] == "warning"
        and said[3][0].startswith(f"web link {w.id} (web on daint) extended from a browser (through web link abcd1234): until ")
        and said[5][0] == f"web link {w.id} (web on daint) got a new password from a browser (through web link abcd1234): the old one stops working"
        and said[6][0] == f"web link {w.id} (web on daint) revoked in slurp's terminal", said)
  check("a browser whose link is not known", LV.change_notice("revoked", w, "")[0].endswith("revoked from a browser"))
  check("a shell link: information", LV.change_notice("created", l)[1] == "information" and LV.change_notice("created", link(expiry=None))[0].endswith(": until slurp quits"))


def drive(**kw):
  d = types.SimpleNamespace(state="unmounted", path="/home/me/mnt/daint", read_only=False, remote="", error="", messages=[], started=None,
                            mounted_at=None, source="", server="", foreign=None, attempts=0, retry_at=0.0, proc=None,
                            cluster=types.SimpleNamespace(connection=types.SimpleNamespace(ready=True)))
  vars(d).update(kw)
  return LV.drive_data(d)


def test_drive(check):
  now = time.time()
  check("not mounted", LV.drive_state_text(drive()) == [("not mounted (path /home/me/mnt/daint)", "dim")]
        and LV.drive_buttons(drive()) == {"mount": True, "unmount": False, "remount": False, "force": False} and not LV.drive_ours(drive()))
  d = drive(state="mounted", mounted_at=now, read_only=True, source="daint:/users/me", started=now, proc=types.SimpleNamespace(pid=4711))
  check("mounted by slurp: where, since when; Unmount, Remount, Force unmount", LV.drive_state_text(d)[0][0].startswith("mounted at /home/me/mnt/daint since ")
        and LV.drive_state_text(d)[0][0].endswith(" (read only)") and LV.drive_state_text(d)[0][1] == "bold green"
        and LV.drive_buttons(d) == {"mount": False, "unmount": True, "remount": True, "force": True} and LV.drive_ours(d))
  rows = dict(LV.drive_rows(d))
  check("its rows", list(rows) == ["State", "Path", "Files", "sshfs"] and rows["Path"] == [("/home/me/mnt/daint (read only)", "")]
        and rows["Files"] == [("daint:/users/me, through the session of this tab (sshfs, the cluster's sftp)", "")] and rows["sshfs"][0][0].startswith("pid 4711, started "), rows)
  d = drive(state="reconnecting", attempts=2, retry_at=now + 7)
  check("lost: when it is tried again", LV.drive_state_text(d, now) == [("connection lost: mounted again when the tab is connected (next attempt in 7 s, attempt 2)", "bold yellow")])
  d = drive(state="reconnecting", cluster=types.SimpleNamespace(connection=None))
  check("…its tab not connected: waiting", "(waiting for the session of the tab)" in LV.drive_state_text(d)[0][0])
  d = drive(state="foreign", foreign=("server:/x", "nfs"))
  check("something else is mounted there: Unmount and Force unmount, no Remount", LV.drive_state_text(d) == [("/home/me/mnt/daint: mounted, but not by slurp (server:/x, nfs)", "yellow")]
        and LV.drive_buttons(d) == {"mount": False, "unmount": True, "remount": False, "force": True})
  d = drive(state="failed", error="no such directory", messages=["a", "b", "c", "d"])
  check("failed: why, its last messages; Mount again", LV.drive_state_text(d) == [("failed: no such directory", "red")] and dict(LV.drive_rows(d))["Messages"] == [("b\nc\nd", "dim")]
        and LV.drive_buttons(d)["mount"])
  check("Force unmount asks", LV.force_question(d) == ("Force unmount", "Unmount /home/me/mnt/daint even if files are in use there? Programs using them get errors; "
                                                         "it is gone when they close them.", "Force unmount"))
  places = [("Home", "/users/me"), ("Scratch", "/scratch/me")]
  check("the place of a path typed in", LV.place_of("/scratch/me/", places, "/users/me") == "/scratch/me" and LV.place_of("/else", places, "/users/me") == LV.OTHER_PLACE
        and LV.place_of("/users/me", None, "/users/me") == "/users/me" and LV.place_of("", places, "/users/me") == LV.OTHER_PLACE)
  check("the window's texts", LV.drive_title("daint") == "Map a directory: daint" and "(node1" in LV.drive_here_title("node1")
        and LV.drive_here_text("no sshfs").endswith("\nNot possible: no sshfs") and LV.no_directory("/x", "daint") == "/x is no directory on daint")
  check("why a tab cannot have one: the local tab", LV.local_reason(types.SimpleNamespace(destination=None)) == LV.LOCAL_TAB)


def test_footer(check):
  check("nothing open: nothing", LV.footer_parts(0, 0, []) == [] and LV.footer_parts(0, 0, [("/m", "unmounted"), ("/n", "failed")]) == [])
  check("links and sessions", LV.footer_parts(1, 0, []) == [(" · ⇄ 1 link", "bold magenta")] and LV.footer_parts(2, 1, [])[0][0] == " · ⇄ 2 links, 1 session open"
        and LV.footer_parts(2, 3, [])[0][0] == " · ⇄ 2 links, 3 sessions open")
  check("the drives: one that does not answer in red", LV.footer_parts(0, 0, [("/m", "mounted"), ("/n", "broken"), ("/o", "mounting"), ("/p", "reconnecting")])
        == [(" · ⛁ /m", "bold magenta"), (" · ⛁ /n (not answering)", "bold red"), (" · ⛁ /o …", "bold magenta"), (" · ⛁ /p (reconnecting)", "bold red")])
