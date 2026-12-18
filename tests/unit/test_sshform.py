"""What both frontends show of the SSH form (slurp/sshform.py): the form's values and what they make, a site's cluster
(what it fills in, its search, what it needs), the marks of the fields to fill in, Browse…'s listing (names only), what
applies to a destination, the check's command and texts, how a tab takes new settings, and what every view is told of
a tab that was added, changed or closed"""
import os
import sys
import types

from slurp import sshform as SF
from slurp.state import ClusterState

SITE = {"id": "cscs-alps/daint", "name": "daint", "title": "Daint", "site": "CSCS Alps", "version": "2026.01.01", "builtin": True,
        "host": "daint.alps.cscs.ch", "jump": "{user}@ela.cscs.ch", "identities": ["~/.ssh/cscs-key"], "options": ["ForwardAgent=yes"],
        "pre_login": "cscs-key sign --user {user}", "pre_login_fallback": True, "required": ["user", "identities"],
        "user_label": "your CSCS user", "needs": [{"command": "cscs-key", "install": "pip install cscs-key"}], "setup": "Register once.",
        "scheduler": "slurm"}


def home(tmp_path, monkeypatch, config=""):
  ssh = tmp_path / "home" / ".ssh"
  ssh.mkdir(parents=True)
  (ssh / "config").write_text(config)
  (ssh / "id_ed25519").write_text("SECRET KEY\n")
  (ssh / "id_ed25519.pub").write_text("public\n")
  (ssh / "keys").mkdir()
  monkeypatch.setenv("HOME", str(tmp_path / "home"))
  return tmp_path / "home"


def test_values_and_what_they_make(check):
  v = SF.empty_values()
  check("an empty form: the machine slurp runs on (an empty destination)", SF.result(v) == "" and SF.settings(v) == {})
  check("a destination alone: itself", SF.result({**v, "destination": " daint "}) == "daint")
  check("…with a name or a command before the login: a dict", SF.result({**v, "destination": "daint", "name": "Alps"}) == {"destination": "daint", "name": "Alps"}
        and SF.result({**v, "destination": "daint", "pre_login": " sign ", "pre_login_fallback": True})
        == {"destination": "daint", "pre_login": "sign", "pre_login_fallback": True})
  full = {**v, "name": "Alps", "host": "daint.cscs.ch", "user": "me", "port": "2222", "jump": "me@ela", "identities": "~/.ssh/a, ~/.ssh/b",
          "options": "ForwardAgent=yes\n\nProxyCommand=nc %h %p\n", "pre_login_fallback": True}
  check("the full settings (cleaned; the fallback without a command: dropped)", SF.result(full) == {"ssh": {
    "name": "Alps", "user": "me", "host": "daint.cscs.ch", "port": "2222", "jump": "me@ela", "identities": ["~/.ssh/a", "~/.ssh/b"],
    "options": ["ForwardAgent=yes", "ProxyCommand=nc %h %p"]}}, SF.result(full))
  check("what keeps it from being taken: a port, an option, a name another tab has",
        SF.errors({**full, "port": "x", "options": "nonsense"}, ["Alps"]) == ["the port x is no port number (1 to 65535)",
                                                                              "'nonsense' is no option: write Key=Value (e.g. ForwardAgent=yes)",
                                                                              "a tab is called Alps already"]
        and SF.errors(full, ["other"]) == [], SF.errors({**full, "port": "x", "options": "nonsense"}, ["Alps"]))
  dash = lambda what, value: f"{what} starts with -: '{value}' (ssh would read it as an option)"
  check("…a destination, host, user or jump host that starts with - (ssh would read it as an option: -oProxyCommand=…)",
        SF.errors({**v, "destination": " -oProxyCommand=touch /tmp/x"}) == [dash("the SSH destination", "-oProxyCommand=touch /tmp/x")]
        and SF.errors({**full, "host": "-oProxyCommand=touch${IFS}x", "user": "-x", "jump": "-J"})
        == [dash("the host", "-oProxyCommand=touch${IFS}x"), dash("the user", "-x"), dash("the jump", "-J")]
        and SF.errors({**v, "destination": "me@-x"}) == [] and SF.errors({**full, "host": "a-b", "jump": "me@ela-1"}) == [],
        SF.errors({**full, "host": "-oProxyCommand=touch${IFS}x", "user": "-x", "jump": "-J"}))
  tab = ClusterState("Alps", "daint.cscs.ch")
  tab.ssh, tab.pre_login, tab.pre_login_fallback = SF.result(full)["ssh"], "sign", True
  values, is_full = SF.values_of(tab)
  check("a tab's values: its full settings, shown open", is_full and values == {**full, "destination": "", "options": "ForwardAgent=yes\nProxyCommand=nc %h %p",
                                                                             "pre_login": "sign", "pre_login_fallback": True}, values)
  values, is_full = SF.values_of(ClusterState("daint", "daint"))
  check("…a destination: its default name stays empty", not is_full and values["destination"] == "daint" and values["name"] == "")
  check("…its own name: shown", SF.values_of(ClusterState("Alps", "daint"))[0]["name"] == "Alps")
  check("the titles", SF.title() == "A new SSH connection" and SF.title("daint") == "The SSH connection daint")
  check("the hint names the Hosts of ~/.ssh/config, twelve at most", SF.hosts_hint([]).endswith(" You have none yet.")
        and SF.hosts_hint([f"h{i}" for i in range(14)]).endswith(" Yours: " + ", ".join(f"h{i}" for i in range(12)) + " …"))


def test_a_sites_cluster(check, monkeypatch):
  fill = SF.site_fill(SITE, "me")
  check("what it fills in (the user filled in; the destination emptied)", fill == {
    "name": "daint", "destination": "", "host": "daint.alps.cscs.ch", "port": "", "jump": "me@ela.cscs.ch", "identities": "~/.ssh/cscs-key",
    "options": "ForwardAgent=yes", "pre_login": "cscs-key sign --user me", "pre_login_fallback": True}, fill)
  empty = SF.site_fill(SITE)
  check("…no user yet: the jump host without one, {user} stays in the command", empty["jump"] == "ela.cscs.ch" and empty["pre_login"] == "cscs-key sign --user {user}")
  check("the fields that want the user follow it", SF.site_follows_user(SITE, empty, "", "me") == {"jump": "me@ela.cscs.ch", "pre_login": "cscs-key sign --user me"}
        and SF.site_follows_user(SITE, fill, "me", "you") == {"jump": "you@ela.cscs.ch", "pre_login": "cscs-key sign --user you"})
  check("…unless changed by hand; no site: nothing", SF.site_follows_user(SITE, {**fill, "jump": "mine@gw"}, "me", "you") == {"pre_login": "cscs-key sign --user you"}
        and SF.site_follows_user(None, fill, "me", "you") == {})
  parts = SF.site_login_parts(SITE, which=lambda name: None)
  text = SF.plain(parts)
  check("what its login is, in the terminal's words", text.startswith("CSCS Alps (site pack 2026.01.01, built in): logs in through the jump host ela.cscs.ch with "
        "~/.ssh/cscs-key; first cscs-key sign --user {user} on the machine slurp runs on, in the login pane (when a login without it fails). "
        "Fill in your CSCS user (User).\n"), text)
  check("…what it needs and is not there: red, with how to install it", ("✖ cscs-key is not installed on the machine slurp runs on: ", "red") in parts
        and ("pip install cscs-key\n", "") in parts and text.endswith("Register once.\n"))
  found = SF.site_login_parts({**SITE, "builtin": False, "scheduler": "pbs"}, web=True, which=lambda name: "/usr/bin/" + name)
  check("…found: green; a page names the login's terminal, not the pane; your own pack and another batch system: said",
        ("✔ cscs-key: /usr/bin/cscs-key\n", "green") in found and "in the login's terminal (when" in SF.plain(found) and "login pane" not in SF.plain(found)
        and found[-1] == ("From your own pack: check what it fills in (its command is run on the machine slurp runs on).\n", "yellow")
        and any("Its batch system is PBS, not Slurm" in t and s == "yellow" for t, s in found), found)
  check("its row, how it logs in", SF.site_row(SITE) == ("Daint", "CSCS Alps", "daint.alps.cscs.ch", "via ela.cscs.ch, cscs-key", "2026.01.01")
        and SF.site_row({**SITE, "builtin": False, "version": ""})[4] == "- (yours)")
  other = {**SITE, "id": "fzj/jureca", "name": "jureca", "title": "JURECA", "site": "Jülich", "host": "jureca.fz-juelich.de", "jump": "", "pre_login": ""}
  check("the search: every word, in the cluster, its site, host or pack; jülich, juelich, julich", [c["id"] for c in SF.site_matches([SITE, other], "julich")] == ["fzj/jureca"]
        and [c["id"] for c in SF.site_matches([SITE, other], "Jülich jureca")] == ["fzj/jureca"] and SF.site_matches([SITE, other], "daint jureca") == []
        and [c["id"] for c in SF.site_matches([other, SITE])] == ["cscs-alps/daint", "fzj/jureca"])
  check("…the line under the list", SF.site_count(1, 2, "Jülich") == "1 of 2 clusters match julich · from the site packs (built in, and yours in ~/.config/slurp/rules)"
        and SF.site_count(2, 2).startswith("2 of 2 clusters · "))
  check("the search's hint names keys in the terminal only", "↑ ↓" in SF.SITE_SEARCH and SF.web_words(SF.SITE_SEARCH).endswith("cineca)"))
  check("the form's line", SF.site_name_parts(SITE) == [("Daint", "bold"), (" · CSCS Alps", "")] and SF.site_name_parts(None) == [("(none: fill in yourself)", "dim")])


def test_marks(check, tmp_path, monkeypatch):
  home(tmp_path, monkeypatch)
  v = {**SF.empty_values(), **SF.site_fill(SITE)}
  marks, missing = SF.marks(v, SITE)
  check("a site's required fields while empty: marked, not red; an identity file that is not there: red at once, with why",
        missing == ["user", "identities"] and marks["user"] == (True, False, "")
        and marks["identities"] == (True, True, "↑ ~/.ssh/cscs-key does not exist on the machine slurp runs on") and marks["host"] == (False, False, ""), marks)
  marks, missing = SF.marks({**v, "identities": ""}, SITE, pressed=True)
  check("pressed with them empty: red, each with what to fill in", marks["user"] == (True, True, "↑ fill in your CSCS user: CSCS Alps needs it")
        and marks["identities"][2] == "↑ fill in the private key whose public half you registered at CSCS Alps (Browse… finds it): it logs in with a key only", marks)
  marks, _ = SF.marks({**v, "identities": ""}, SITE, red=["user"])
  check("one that was red stays red while empty; filled in: no mark", marks["user"][1] and not marks["identities"][1]
        and SF.marks({**v, "user": "me", "identities": "~/.ssh/id_ed25519"}, SITE) == ({k: (False, False, "") for k in SF.requirable()}, []))
  check("a wrong identity file is marked without a site too: a directory, the public half",
        SF.marks({**SF.empty_values(), "identities": "~/.ssh/keys, ~/.ssh/id_ed25519.pub"})[0]["identities"]
        == (True, True, "↑ ~/.ssh/keys is a directory, not a key; ~/.ssh/id_ed25519.pub is the public half: choose the private key (~/.ssh/id_ed25519)"))
  check("what is said when Add is pressed with marks", SF.missing_text("Add", ["user", "identities"], {"identities": "~/.ssh/nope"})
        == "Add: fill in the user; ~/.ssh/nope does not exist on the machine slurp runs on (marked red). Add anyway: press it again")
  check("the buttons then", SF.anyway_label("Test", True) == "Test anyway" and SF.anyway_label("Save", False) == "Save")


def test_browse(check, tmp_path, monkeypatch):
  h = home(tmp_path, monkeypatch)
  ssh = str(h / ".ssh")
  check("where Browse… starts: ~/.ssh; the last file's directory if it is one", SF.browse_start("")[2] == ssh and SF.browse_start("~/.ssh/keys/k")[2] == ssh + "/keys"
        and SF.browse_start("~/.ssh/a, /nowhere/b") == (["~/.ssh/a", "/nowhere/b"], "/nowhere/b", ssh))
  listing = SF.browse_listing(ssh)
  check("a directory's listing: names only, directories first", listing == {"path": ssh, "shown": "~/.ssh", "parent": str(h), "more": False, "entries": [
    ("keys", True), ("config", False), ("id_ed25519", False), ("id_ed25519.pub", False)]}, listing)
  check("…nothing of a file is in it", "SECRET" not in repr(listing))
  check("…one that cannot be listed: why", SF.browse_listing(ssh + "/nope")["error"].startswith("~/.ssh/nope: ") and SF.browse_listing("/")["parent"] is None)
  check("a path typed in Browse…: ~ and a relative one are in the home; a file: its directory and the file", SF.browse_target("~/.ssh") == (ssh, "")
        and SF.browse_target(".ssh/id_ed25519") == (ssh, "id_ed25519") and SF.browse_target("") == (str(h), "") and SF.browse_target("/nope/x") == ("/nope/x", ""),
        (SF.browse_target(".ssh/id_ed25519"), SF.browse_target("")))
  check("the chosen file: with ~, it replaces a last one that is not there, else it is added",
        SF.browse_chosen("", ssh + "/id_ed25519") == "~/.ssh/id_ed25519" and SF.browse_chosen("~/.ssh/nope", ssh + "/id_ed25519") == "~/.ssh/id_ed25519"
        and SF.browse_chosen("/etc/hostname, ~/.ssh/nope", "/etc/hosts") == "/etc/hostname, /etc/hosts"
        and SF.browse_chosen("~/.ssh/id_ed25519", ssh + "/config") == "~/.ssh/id_ed25519, ~/.ssh/config")


def test_what_applies(check, tmp_path, monkeypatch):
  h = home(tmp_path, monkeypatch, "Host daint\n  HostName daint.alps.cscs.ch\n  User me\n")
  monkeypatch.setattr(SF.sshsetup, "effective_config", lambda destination, full: (
    {"user": ["me"], "hostname": ["daint.alps.cscs.ch"], "port": ["22"], "proxyjump": ["ela"], "proxycommand": ["none"],
     "identityfile": [str(h / ".ssh/id_ed25519"), "~/.ssh/nope"]}, ""))
  monkeypatch.setattr(SF.sshsetup, "config_blocks", lambda target: [(str(h / ".ssh/config"), 1, "Host daint\n  User me")])
  look = SF.config_look("daint", {})
  check("what was looked up: the blocks, ssh -G, the identity files that are there", look["target"] == "daint" and look["keys"] == ["~/.ssh/id_ed25519"], look)
  check("in words", SF.plain(SF.config_parts(look)) == "In ~/.ssh/config for daint:\n~/.ssh/config, line 1:\nHost daint\n  User me\n\n"
        "What ssh makes of it all (ssh -G):\nme@daint.alps.cscs.ch port 22, through ela\nkeys: ~/.ssh/id_ed25519\n", SF.plain(SF.config_parts(look)))
  check("no destination; not an entry; ssh does not take it", SF.config_parts(SF.config_look("", {})) == [("no destination", "dim")]
        and ("nothing (not an entry there: the host name as it is)\n", "dim") in SF.config_parts({**look, "blocks": [], "conf": None, "err": ""})
        and SF.config_parts({**look, "conf": None, "err": "bad port"})[-1] == ("\nssh does not take it: bad port\n", "red"))


def test_the_check(check):
  argv = SF.check_argv("daint", {"host": "daint.cscs.ch"}, "sign", True)
  check("its command: slurp's own check, with the settings", argv[:3] == [sys.executable, "-m", "slurp.cluster.sshcheck"]
        and '"pre_login": "sign"' in argv[3] and '"pre_login_fallback": true' in argv[3] and '"host": "daint.cscs.ch"' in argv[3], argv)
  check("what it is of", SF.check_what("daint") == "daint" and SF.check_what("x", {"host": "h", "user": "me"}) == "me@h"
        and SF.check_title("me@h") == "Check of the connection to me@h")
  check("its state: the terminal names its keys", SF.check_status(False) == ("running · answer what it asks in the terminal (it has the keys) · Ctrl-] closes", "yellow")
        and SF.check_status(True) == ("done · Again checks once more, Esc or Close closes", "green"))
  check("…a page its buttons", SF.check_status(False, web=True) == ("running · answer what it asks in the terminal · Close ends it", "yellow")
        and SF.check_status(True, web=True) == ("done · Again checks once more, Close closes", "green"))


def test_a_tab_takes_settings(check):
  tab = ClusterState("daint", "daint")
  tab.connection = types.SimpleNamespace(ready=True, destination="daint", ssh_options=[], pre_login="", pre_login_fallback=False)
  before = SF.mark(tab)
  done = SF.apply(tab, {"ssh": {"host": "daint.cscs.ch", "user": "me", "options": ["ProxyCommand=nc %h %p", "ForwardAgent=yes"]}, "pre_login": "sign"})
  check("full settings: the tab and its session have them, for the next login", done["changed"] and done["ready"] and tab.destination == "daint.cscs.ch"
        and tab.name == "me@daint.cscs.ch" and tab.pre_login == "sign" and tab.connection.destination == "daint.cscs.ch"
        and tab.connection.pre_login == "sign" and "ProxyCommand=nc %h %p" in tab.connection.ssh_options, (done, tab.connection))
  check("its mark differs then (another form's Save looks again)", SF.mark(tab) != before and SF.mark(tab) == SF.mark(tab))
  what, command = SF.changes(done["before"], done["after"])
  check("what changed, the commands among it", command and what == [
    "now called me@daint.cscs.ch", "ssh daint → ssh me@daint.cscs.ch", "Run before login: sign", "ProxyCommand: nc %h %p", "ssh options: ForwardAgent=yes"], what)
  said = SF.settings_notice(done["before"], done["after"], "w1", ready=True)
  check("what every view is told: who did it, the commands, when they apply", said == (
    "the SSH settings of the tab daint were changed from a browser (through web link w1): now called me@daint.cscs.ch; ssh daint → ssh me@daint.cscs.ch; "
    "Run before login: sign; ProxyCommand: nc %h %p; ssh options: ForwardAgent=yes (they apply at the next login)", "warning", 10), said)
  check("…in slurp's terminal: who, not a warning", SF.settings_notice(done["before"], done["after"])[:2] == (
    said[0].replace("from a browser (through web link w1)", "in slurp's terminal").replace(" (they apply at the next login)", ""), "information"))
  same = SF.apply(tab, {"ssh": {"host": "daint.cscs.ch", "user": "me", "options": ["ProxyCommand=nc %h %p", "ForwardAgent=yes"]}, "pre_login": "sign"})
  check("the same again: nothing changed, nothing said", not same["changed"] and SF.settings_notice(same["before"], same["after"], "") is None)
  gone = SF.apply(tab, {"destination": "daint", "name": "Alps"})
  check("a command taken away: said with what it was", "Run before login: none any more (it was: sign)" in SF.settings_notice(gone["before"], gone["after"], "")[0]
        and tab.name == "Alps" and tab.ssh is None)
  check("no destination: refused, the tab as it was", SF.apply(tab, "") == {"error": SF.NO_DESTINATION} and SF.apply(tab, {"destination": " "})["error"]
        and tab.destination == "daint")
  check("what the view that saved is told", SF.saved_text("daint", True) == ("daint: the new SSH settings apply at the next login (Reconnect, R)", 8)
        and SF.saved_text("daint", True, web=True)[0].endswith("(Reconnect)") and SF.saved_text("daint", False) == ("daint: SSH settings saved", 4))


def test_notices_and_the_close_question(check):
  fact = {"name": "daint", "destination": "daint", "ssh": None, "pre_login": "", "pre_login_fallback": False}
  check("a tab added: who, where it logs in", SF.added_notice(fact) == ("tab daint added in slurp's terminal: ssh daint", "information", 10)
        and SF.added_notice({**fact, "name": "Local", "destination": None}, "")[0] == "tab Local added from a browser: the machine slurp runs on")
  check("…with a command, from a browser: shown, a warning", SF.added_notice({**fact, "pre_login": "sign", "pre_login_fallback": True}, "w1") == (
    "tab daint added from a browser (through web link w1): ssh daint; Run before login: sign (only when the login fails without it)", "warning", 10))
  check("a tab closed", SF.closed_notice("daint", "w1") == ("tab daint closed from a browser (through web link w1)", "information", 8))
  check("the terminal's question: what ends", SF.close_question("daint", shells=2, others=1, transfers=1) == (
    "Close the tab daint?", "This ends its SSH session, its job list, its 2 shells, its other subtabs (1) and the connection of 1 transfer under way "
    "(they wait for the tab).", "Close tab") and SF.close_question("Local", remote=False)[1] == "This ends its job list."
        and SF.close_question("daint")[1] == "This ends its SSH session and its job list.")
  asked = SF.close_question("daint", shells=1, showing={"terminal": True, "browsers": 2}, web=True)[1]
  check("a browser's: the terminal's shells named as its, and who else shows the tab", asked == (
    "This ends its SSH session, its job list and its 1 shell in slurp's terminal. It closes in every view: in slurp's terminal and in every browser, "
    "with the shells and subtabs each has open in it (slurp's terminal shows it now and 2 other pages of the web UI show it)."), asked)
  check("…nobody else", SF.close_question("daint", showing={"terminal": False, "browsers": 0}, web=True)[1].endswith("each has open in it.")
        and "(1 other page of the web UI shows it)" in SF.showing_text({"terminal": False, "browsers": 1}))
  check("unsaved edits in slurp's terminal: why a browser cannot close it", SF.unsaved_refusal("daint", ["job.sh"])
        == "daint is not closed: job.sh has unsaved changes in slurp's terminal (save or close there first)"
        and " have unsaved " in SF.unsaved_refusal("daint", ["a.sh", "b.sh"]))
  check("os is the machine's (no cluster asked)", os.path.expanduser("~") == os.environ["HOME"])
