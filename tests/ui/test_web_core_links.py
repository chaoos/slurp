"""The app's side of links and drives in a browser (ui/webcore_links.py), against the real app: what the pages read is
one snapshot of masked copies (never a password or a token), published as the topic "links" when what every page shows
changed (what only a list shows: while a page shows one); a browser makes, extends, re-passwords and revokes links as
the terminal, with its refusals, each said to every view and logged with who did it; a Copy's text is the answer of
one command; the pages open per web link; the setup of a web link in several browsers; a drive's mount told to the
browser that asked. The links are direct ones on 127.0.0.1: no relay, no network."""
import asyncio
import time
import types

import pytest

from slurp import linkview as LV
from slurp.config import load_config
from slurp.links import share
from slurp.ui.app import Slurp

pytestmark = pytest.mark.skipif(share.asyncssh is None, reason="needs asyncssh")

DIRECT = {"chosen": "direct", "host": "127.0.0.1", "port": "", "uses": 1, "expiry": 3600}


def web_runs(app, pages=None):
  """The web UI as running, without NiceGUI: what the app publishes is recorded -> (its core, what was pushed, its server)"""
  pushed, ended = [], []
  server = types.SimpleNamespace(running=True, pages=dict(pages or {"p1": ""}), keep_fresh=lambda: None, socket_ok=lambda: True, ended=ended,
                                 end_link=lambda link, message=None: ended.append(link), stop=lambda *a: None,
                                 push=lambda uid, topic, data=None: pushed.append((uid, topic, data)))
  app.webui.server = server
  core = app.webui.core
  core.loop = asyncio.get_running_loop()
  return core, pushed, server


def teller():
  told = []
  return told, lambda *a: told.append(a)


async def until(pilot, cond, t=10):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return cond()


def notes(app):
  return [str(n.message) for n in app._notifications]

def said(pushed, topic="link-notice"):
  return [data for _, t, data in pushed if t == topic]

def copy_of(core, link_id):
  return next((l for l in core.links()["links"] if l.id == link_id), None)


class Connection(types.SimpleNamespace):
  """A tab's connection that is ready, as far as the app's tick and the links' commands read it (what else: None)"""
  def __getattr__(self, name):
    return None


class Drive:
  """A drive without sshfs (mounts.LocalDrive's fields and coroutines)"""
  def __init__(self, cluster, events):
    self.cluster, self.events = cluster, events
    self.path, self.read_only, self.remote, self.state, self.error, self.messages = "/home/me/mnt/jedi", False, "", "unmounted", "", []
    self.started = self.mounted_at = self.foreign = self.proc = None
    self.source = self.server = ""
    self.attempts, self.retry_at, self.fail, self.calls = 0, 0.0, "", []

  async def mount(self, path, read_only, sftp_server="", remote=None, keep=None):
    self.calls.append(("mount", path, read_only, sftp_server, remote))
    if self.fail:
      return self.fail
    self.path, self.read_only, self.remote, self.state, self.started, self.mounted_at = path, read_only, remote or "", "mounted", time.time(), time.time()
    self.events("mounted", self, "")
    return ""

  async def unmount(self, lazy=False):
    self.calls.append(("unmount", lazy))
    self.state = "unmounted"
    self.events("ended", self, "")
    return ""

  async def remount(self, sftp_server=None):
    self.calls.append(("remount",))
    return ""

  def poll(self):
    return self.state

  def stop(self):
    pass

  async def stopped(self, timeout=5):
    pass


def test_links_from_a_browser(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        local = app.clusters[0]
        core = app.webui.core
        check("before the web UI runs: an empty snapshot, a change costs nothing", core.links()["links"] == () and core.link_mark is None)
        core, pushed, server = web_runs(app)
        ok = await until(pilot, lambda: core.link_mark is not None)
        check("it runs: the snapshot, published once (nothing changes: not again)", ok and said(pushed, "links") == [None]
              and core.links()["links"] == () and core.links()["footer"] == {None: [], local.uid: []} and core.links()["deadline"] is None
              and core.links()["drives"] == {} and core.links()["can_link"] == "", (said(pushed, "links"), core.links()))
        await pilot.pause(2.2)
        check("…each second it is built, and published only when it changed", said(pushed, "links") == [None], said(pushed, "links"))
        setup = await core.link_setup(local.uid, "shell")
        check("a setup's data: what it is of, its title, the relay chosen last and its fields, the relays a shell can take",
              setup["what"] == "shell on the machine slurp runs on" and setup["title"] == "Shell from your own terminal: shell on the machine slurp runs on" and setup["values"]["chosen"] == "sshj"
              and setup["values"]["fqdn"] and "cloudflare" not in [r[0] for r in setup["relays"]] and (setup["uses"], setup["expiry"]) == (1, 3600), setup)
        for options, why in (({**DIRECT, "chosen": "nonsense"}, "choose a relay from the list"), ({**DIRECT, "uses": 7}, "choose the logins and the expiry from the lists"),
                             ({**DIRECT, "expiry": 5}, "choose the logins and the expiry from the lists"), ({**DIRECT, "chosen": "cloudflare"}, "choose a relay from the list"),
                             ({**DIRECT, "host": "a\x1bb"}, "a field has a character that is not text"), ({**DIRECT, "port": "x"}, "the port x is not a number"),
                             ({**DIRECT, "chosen": "custom"}, LV.NO_RELAY), ({**DIRECT, "by_key": True, "key": "nonsense"}, LV.KEY_REFUSAL)):
          got = await core.link_create(local.uid, "shell", options, by="w1")
          check(f"what a page sends is checked: {why}", got == {"error": why}, got)
        check("…nothing was made", app.link_manager.links == [] and await core.link_create(local.uid, "nonsense", DIRECT) == {"error": "no such link"})
        told = len(notes(app))
        got = await core.link_create(local.uid, "shell", {**DIRECT, "uses": 0}, by="w1")
        there = [l.id for l in core.links()["links"]] # (at once: the page opens the link's window from the snapshot when Create link returns)
        link = app.link_manager.links[0] if app.link_manager.links else None
        check("…the snapshot has it when Create link returns (not only a turn of the app's loop later: the page found \"that link is gone\")", link is not None and there == [link.id], there)
        check("Create link: the app's link, as the terminal makes it; its id for the page", link is not None and got == {"link": link.id}
              and (link.kind, link.title, link.tab, link.uses, link.expiry, link.auth, link.relay) == ("shell", "shell on the machine slurp runs on", local.name, None, 3600, "password", "direct://127.0.0.1"), got)
        check("…its command: of the tab the page shows", callable(link.argv) and link.argv()[-1:] == ["-l"], link.argv())
        check("…the relay is kept, as the terminal keeps it", load_config().get("link_relay") == "direct" and LV.direct_setting()[0] == "127.0.0.1", load_config())
        ok = await until(pilot, lambda: copy_of(core, link.id) is not None and copy_of(core, link.id).relay_state == "ready")
        copy = copy_of(core, link.id)
        check("the snapshot has its masked copy: no password, nothing live; published", ok and copy is not link and copy.password == LV.MASK and copy.server is None
              and copy.argv is None and link.password not in repr(vars(copy)) and len(said(pushed, "links")) >= 2 and copy.ready(), vars(copy) if copy else None)
        check("…the footer's words for its tab", core.links()["footer"][local.uid] == [(" · ⇄ 1 link", "bold magenta")] and core.links()["footer"][None] == [], core.links()["footer"])
        check("…the host key of slurp's server, for its window", core.links()["host_key"] == (share.host_fingerprint(), share.host_alias()))
        made = [m for m in said(pushed) if "made" in m[1]]
        check("every view hears who made it: the browsers and the terminal; never its password", len(made) == 1 and made[0][0] == local.name
              and made[0][1].startswith(f"link {link.id} (shell on the machine slurp runs on) made from a browser (through web link w1): until ") and made[0][2:] == ("information", 10)
              and any("made from a browser (through web link w1)" in n for n in notes(app)[told:]) and link.password not in repr(pushed) + repr(notes(app)), (made, notes(app)[told:]))
        log = open(f"{__import__('os').environ['XDG_STATE_HOME']}/slurp/links.log").read()
        check("…and the log of links", f"link {link.id} created" in log and "(from the web UI, a browser that came through web link w1)" in log and link.password not in log, log)
        check("a Copy's text: the real one, as the answer of its command only", await core.link_copy(link.id, "password") == (link.password, f"the password of link {link.id}")
              and (await core.link_copy(link.id, "command 0"))[0].startswith("ssh ") and (await core.link_copy(link.id, "helper"))[0].startswith("slurp://shell?")
              and await core.link_copy(link.id, "address") is None and await core.link_copy("nosuch", "password") is None and await core.link_copy(link.id, 7) is None)
        old = link.password
        check("New password", await core.link_new_password(link.id, by="w1") == (True, "") and link.password != old and copy_of(core, link.id).password == LV.MASK
              and any("got a new password from a browser (through web link w1)" in m[1] for m in said(pushed)) and link.password not in repr(pushed))
        before = link.expires
        got = await core.link_extend(link.id, 7200, by="w1")
        check("Extend lifetime…: its end later, said as the terminal says it", got == (True, f"link {link.id} extended: until {LV.end_text(link.expires)}")
              and round(link.expires - before) == 7200 and any("extended from a browser" in m[1] for m in said(pushed)), got)
        check("…a time that is none of the choices: refused", await core.link_extend(link.id, 5, by="w1") == (False, "choose how much longer from the list")
              and await core.link_extend("nosuch", 3600) == (False, "that link is gone"))
        # what only a list shows: published while a page shows one
        session = share.Session(link, "s1", kind="shell", client="OpenSSH_9.6")
        link.sessions.append(session); link.logins = 1
        app.link_manager._started(session)
        ok = await until(pilot, lambda: len(copy_of(core, link.id).sessions) == 1)
        check("a login: the snapshot has the session's copy, the footer counts it; said in the terminal (its tab's browsers hear it)",
              ok and core.links()["footer"][local.uid][0][0] == " · ⇄ 1 link, 1 session open" and copy_of(core, link.id).sessions[0] is not session
              and any(f"shell opened through link {link.id}" in n for n in notes(app)) and any(t == "notice" for _, t, _ in pushed), core.links()["footer"])
        await pilot.pause(1.2)
        n = len(said(pushed, "links"))
        session.bytes_in = 4096
        await pilot.pause(2.2)
        check("its traffic: not published while no page shows a list", len(said(pushed, "links")) == n and copy_of(core, link.id).sessions[0].bytes_in == 4096, said(pushed, "links"))
        snapshot = await core.links_shown(("p1", "list"), local.uid)
        check("a page says that it shows the list: it gets the snapshot of the moment, and is a viewer", [l.id for l in snapshot["links"]] == [link.id]
              and snapshot["links"][0].sessions[0].bytes_in == 4096 and core.link_viewers == {("p1", "list"): local.uid}, core.link_viewers)
        await pilot.pause(1.2) # (what its opening published is behind)
        n = len(said(pushed, "links"))
        session.bytes_in = 8192
        ok = await until(pilot, lambda: len(said(pushed, "links")) > n, 4)
        check("…its traffic is published now, while a page shows the list", ok and len(said(pushed, "links")) > n and copy_of(core, link.id).sessions[0].bytes_in == 8192
              and core.link_viewers == {("p1", "list"): local.uid}, (len(said(pushed, "links")), n, core.link_viewers))
        await core.links_unshown(("p1", "list"))
        await core.links_shown(("gone", "list"))
        await pilot.pause(1.3)
        check("a page that went without saying so shows nothing any more", core.link_viewers == {}, core.link_viewers)
        check("Disconnect of a session", await core.session_disconnect(link.id, "nosuch") == (False, "that session has ended already")
              and await core.session_disconnect(link.id, "s1") == (True, ""))
        app.link_manager._ended(session)
        check("…one that ended: refused", await core.session_disconnect(link.id, "s1") == (False, "that session has ended already"))
        told = len(notes(app))
        check("Revoke", await core.link_revoke(link.id, by="w1") == (True, "") and link.revoked
              and any(m[1] == f"link {link.id} (shell on the machine slurp runs on) revoked from a browser (through web link w1)" for m in said(pushed))
              and any("revoked from a browser" in n for n in notes(app)[told:]))
        ok = await until(pilot, lambda: core.links()["footer"][local.uid] == [])
        check("…nothing open any more; again: refused, as the terminal's disabled button", ok and await core.link_revoke(link.id, by="w1") == (False, f"link {link.id} has ended already")
              and await core.link_new_password(link.id) == (False, f"link {link.id} takes no more logins")
              and (await core.link_extend(link.id, 3600))[0] is False)
        # the terminal's own: the browsers hear it, the terminal is not told what it did
        own = share.Link("shell", "shell on this machine", local.name, lambda: ["true"], relay="direct://127.0.0.1")
        told, heard = len(notes(app)), len(said(pushed))
        app.link_manager.create(own)
        app.link_manager.new_password(own)
        app.link_manager.revoke(own)
        await pilot.pause(0.3)
        check("a link made, re-passworded and revoked in the terminal: every browser hears it, the terminal is not told what it did itself",
              [m[1].split(") ", 1)[1].split(":")[0] for m in said(pushed)[heard:]] == ["made in slurp's terminal", "got a new password in slurp's terminal", "revoked in slurp's terminal"]
              and not any("in slurp's terminal" in n for n in notes(app)[told:]), (said(pushed)[heard:], notes(app)[told:]))
        check("a tab that is gone", await core.link_setup(4711, "shell") == {"error": "its tab is closed"} and await core.link_create(4711, "shell", DIRECT) == {"error": "its tab is closed"})
        job = types.SimpleNamespace(running=True, jid="123", rec={"JobIDRaw": "123"}, annotated=True) # (annotated: the app's tick reads it while the job is listed)
        local.jobs["123"] = job
        node = await core.link_setup(local.uid, "shell", job="123", node="nid001")
        check("a shell on a node of a running job: its title; a node that is none, a job that does not run: refused", node["what"] == "shell on nid001 · job 123"
              and "error" in await core.link_setup(local.uid, "shell", job="123", node="nid001; rm -rf") and "error" in await core.link_setup(local.uid, "shell", job="9", node="nid001"), node)
        got = await core.link_create(local.uid, "shell", DIRECT, by="w1", job="123", node="nid001")
        made = app.link_manager.links[-1]
        check("…made: its session runs the step on that node", "link" in got and made.title == "shell on nid001 · job 123" and "--jobid=123" in made.argv() and made.argv()[-2:] == ["bash", "-l"], made.argv())
        del local.jobs["123"]
      finally:
        await app.link_manager.stopped()
  asyncio.run(main())


def test_a_web_link_from_a_browser(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        local = app.clusters[0]
        core, pushed, server = web_runs(app, {"p1": "w1", "p2": "w1"})
        asked, answers = [], {"web_start": {"port": 8123, "token": "the-web-views"}, "web_link": {"token": "its-own-token"}, "web_unlink": {"ok": True}, "web_stop": {"ok": True}}
        def request(cmd, timeout=5, **kw):
          asked.append((cmd, kw))
          return answers.get(cmd)
        app.webui.request = request
        check("without the session holder: no web link, said as the terminal says it", (await core.link_setup(local.uid, "web"))["error"].startswith("remote web access needs slurp started as usual"))
        monkeypatch.setattr(core, "web_refusal", lambda can_link: "") # (under its holder: a page of the web UI is always that)
        setup = await core.link_setup(None, "web")
        check("the setup of a web link: Cloudflare among its relays, the two intros (the URL opens the web UI)", "cloudflare" in [r[0] for r in setup["relays"]]
              and setup["title"].startswith("Remote web access: this slurp on ") and setup["intro"] == (LV.WEB_UI_INTRO, LV.WEB_UI_INTRO_CLOUDFLARE) and setup["uses"] == 0, setup)
        await core.web_setup_open("p1")
        await core.web_setup_open("p2")
        app.web_port = 8123
        stopped = []
        app.webui.stop = lambda: stopped.append(1)
        app.stop_web_if_unused()
        await core.web_setup_open("p1", on=False)
        app.stop_web_if_unused()
        check("its setup open in two browsers: the web view stays until the last closed it", stopped == [] and app.web_setup_pages == {"p2"} and app.web_port == 8123, app.web_setup_pages)
        answers["web_start"] = None
        got = await core.link_create(local.uid, "web", {**DIRECT, "uses": 0}, by="w1")
        check("the holder does not answer: said, nothing made", got == {"error": "the web view did not start: no answer from the session holder"} and app.link_manager.links == [], got)
        answers.update(web_start={"port": 8123, "token": "the-web-views"}, web_link={"error": "no more"})
        got = await core.link_create(local.uid, "web", {**DIRECT, "uses": 0}, by="w1")
        check("…it makes no token: refused", got["error"].startswith("cannot create the link: the session holder made no token for the link") and app.link_manager.links == [], got)
        answers["web_link"] = {"token": "its-own-token"}
        got = await core.link_create(local.uid, "web", {**DIRECT, "uses": 0, "expiry": 900}, by="w1")
        link = app.link_manager.links[0]
        check("Create link: a web link with a token of its own, to the web view's port", got == {"link": link.id} and (link.kind, link.web_port, link.web_token, link.uses, link.expiry)
              == ("web", 8123, "its-own-token", None, 900) and link.tab == local.name and ("web_link", {"link": link.id, "expires": link.expires}) in asked, (got, asked))
        ok = await until(pilot, lambda: copy_of(core, link.id) is not None and copy_of(core, link.id).relay_state == "ready")
        copy = copy_of(core, link.id)
        everything = repr(vars(copy)) + repr(share.client_commands(copy)) + repr(LV.link_rows(copy, host_key=("f", "a"))) + repr(pushed)
        check("the snapshot: its token as dots, also in its commands; the real one only as a Copy's answer", ok and "its-own-token" not in everything and f"token={LV.MASK}" in everything
              and "token=its-own-token" in (await core.link_copy(link.id, "command 1"))[0], everything[:400])
        check("…made from a browser: a warning to every view", any(m[1].startswith(f"web link {link.id} (this slurp on ") and "made from a browser (through web link w1)" in m[1]
                                                                   and m[2] == "warning" for m in said(pushed)), said(pushed))
        deadline = core.links()["deadline"]
        check("…the web link that ends first: for the countdown, counted in the page", deadline == {"link": link.id, "what": "expiry", "when": link.expires}, deadline)
        server.pages.update(p1=link.id, p2=link.id, p3="other")
        ok = await until(pilot, lambda: core.links()["pages"] == {link.id: 2})
        check("the pages of the web UI open through it: counted (decision 5), in the terminal's table too", ok and app.webui.link_pages() == {link.id: 2}
              and LV.plain(LV.link_table([link], pages=app.webui.link_pages())[0][1][7]).endswith(" · 2 pages of the web UI open"), core.links()["pages"])
        server.away = {"p1"} # (its socket dropped: loaded again, or its browser tab closed; NiceGUI keeps it for some seconds)
        ok = await until(pilot, lambda: core.links()["pages"] == {link.id: 1})
        check("…a page whose socket dropped is not counted while it is kept (a page loaded again is one page, not two)", ok, core.links()["pages"])
        server.away = set()
        ok = await until(pilot, lambda: core.links()["pages"] == {link.id: 2})
        check("…back: counted again", ok, core.links()["pages"])
        check("…a page that went has no setup open any more", app.web_setup_pages == {"p2"})
        server.pages.pop("p2")
        ok = await until(pilot, lambda: app.web_setup_pages == set())
        check("…dropped with its page", ok, app.web_setup_pages)
        login = len(said(pushed))
        session = share.Session(link, "w1", kind="web", client="OpenSSH_9.6")
        link.sessions.append(session); link.logins = 1
        app.link_manager._started(session)
        check("a login through a web link: to every browser, whatever tab it shows (decision 10)", any(f"web opened through link {link.id}" in m[1] for m in said(pushed)[login:]), said(pushed)[login:])
        app.link_manager._ended(session)
        check("Revoke of a web link from a browser", await core.link_revoke(link.id, by=link.id) == (True, ""))
        ok = await until(pilot, lambda: link.web_ended)
        check("…its pages are told first, the holder forgets its token", ok and server.ended == [link.id] and ("web_unlink", {"link": link.id}) in asked, (server.ended, asked[-3:]))
      finally:
        app.webui.server = None
        await app.link_manager.stopped()
  asyncio.run(main())


def test_a_drive_from_a_browser(check):
  async def main():
    from slurp.state import ClusterState
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        local = app.clusters[0]
        core, pushed, server = web_runs(app)
        jedi = ClusterState("jedi", "jedi")
        jedi.uid = 4242
        jedi.connection = Connection(ready=True, state="ready", wanted=True, latency=0.01, home="/users/me", user="me", close=lambda: None, generation=7,
                                     identity="me@jedi", responding=lambda: None, command_argv=lambda args, interactive=True: ["ssh", "jedi", *args])
        jedi.ready_generation, jedi.loaded = 7, True # (as connected before: the app's tick has nothing to do for it)
        app.clusters.append(jedi)
        asked = []
        async def probe_tab(cluster):
          asked.append(("probe", cluster.name))
          return "/usr/lib/ssh/sftp-server", [("HOME", "/users/me"), ("SCRATCH", "/scratch/me")]
        async def places_of(cluster, home):
          return [("Home", home), ("Scratch", "/scratch/me")]
        async def is_dir(cluster, path):
          asked.append(("isdir", cluster.name, path))
          return path in ("/users/me", "/scratch/me")
        async def why_not_here(cluster):
          return LV.LOCAL_TAB if not cluster.destination else None
        core.probe_tab, core.places_of, core.is_dir, core.why_not_here = probe_tab, places_of, is_dir, why_not_here
        await until(pilot, lambda: jedi.uid in core.links()["drives"])
        check("a remote tab whose drive nobody looked at: none yet; the local tab has none", core.links()["drives"] == {jedi.uid: None}, core.links()["drives"])
        jedi.drive = drive = Drive(jedi, app.drive_event)
        window = await core.drive_window(jedi.uid)
        check("the window Map a directory: the tab's places, where it would be mounted, on which machine", window["name"] == "jedi" and window["home"] == "/users/me"
              and window["places"] == [("Home", "/users/me"), ("Scratch", "/scratch/me")] and window["local_reason"] is None and window["host"]
              and window["drive"]["state"] == "unmounted" and window["drive"]["path"] == "/home/me/mnt/jedi" and jedi.sftp_server == "/usr/lib/ssh/sftp-server", window)
        check("…of the local tab: not possible, why", (await core.drive_window(local.uid))["local_reason"] == LV.LOCAL_TAB)
        told, tell = teller()
        check("Mount here: a path is needed; the directory must be one of the cluster's", await core.drive_mount(jedi.uid, " ", False, "~", tell) == LV.NO_PATH
              and await core.drive_mount(jedi.uid, "/mnt/x", False, "nosuch", tell) == "/users/me/nosuch is no directory on jedi" and drive.calls == [], drive.calls)
        before = len(notes(app))
        got = await core.drive_mount(jedi.uid, "/mnt/x", True, "/scratch/me", tell)
        ok = await until(pilot, lambda: bool(told))
        check("…mounted, with the tab's sftp-server: said to the browser that asked, and in the terminal (decision 4)", got == "" and ok
              and drive.calls == [("mount", "/mnt/x", True, "/usr/lib/ssh/sftp-server", "/scratch/me")] and told == [("drive mounted at /mnt/x", "information", "jedi", 5)]
              and "drive mounted at /mnt/x" in notes(app)[before:], (drive.calls, told, notes(app)[before:]))
        ok = await until(pilot, lambda: (core.links()["drives"].get(jedi.uid) or {}).get("state") == "mounted")
        check("the snapshot: its state; the footer's words for its tab", ok and core.links()["footer"][jedi.uid] == [(" · ⛁ /mnt/x", "bold magenta")]
              and core.links()["footer"][local.uid] == [] and LV.drive_buttons(core.links()["drives"][jedi.uid])["unmount"], core.links()["footer"])
        told.clear()
        check("Unmount", await core.drive_unmount(jedi.uid, tell) == "" and await until(pilot, lambda: bool(told)) and told == [("drive at /mnt/x unmounted", "information", "jedi", 4)]
              and drive.calls[-1] == ("unmount", False), told)
        check("Force unmount, Remount", await core.drive_unmount(jedi.uid, tell, lazy=True) == "" and await core.drive_remount(jedi.uid, tell) == ""
              and await until(pilot, lambda: drive.calls[-2:] == [("unmount", True), ("remount",)]), drive.calls)
        told.clear()
        drive.fail = "sshfs: no such directory"
        await core.drive_mount(jedi.uid, "/mnt/x", False, "~", tell)
        ok = await until(pilot, lambda: bool(told))
        check("a mount that fails: why, to the browser that asked and the terminal", ok and told == [("drive of jedi: sshfs: no such directory", "error", "jedi", 10)]
              and "drive of jedi: sshfs: no such directory" in notes(app), told)
        told.clear()
        drive.fail = ""
        app.mount_drive(jedi, "/mnt/y", False, "/users/me") # (in the terminal)
        await until(pilot, lambda: "drive mounted at /mnt/y" in notes(app))
        check("one mounted in the terminal: not told to a browser that asked before", told == [] and "drive mounted at /mnt/y" in notes(app), told)
        setup = await core.link_setup(jedi.uid, "drive")
        check("the setup of a drive link: where it starts, read only possible (the sftp-server was found)", setup["what"] == "jedi /users/me" and setup["path"] == "/users/me"
              and setup["read_only"] is True and setup["title"] == "Drive for your own machine: jedi /users/me", setup)
        got = await core.link_create(jedi.uid, "drive", {**DIRECT, "uses": 0, "read_only": True}, by="w1")
        link = app.link_manager.links[-1]
        check("…made: read only, its folders and its name on the user's machine", got == {"link": link.id} and link.read_only and link.path == "/users/me"
              and link.dirs == [("HOME", "/users/me"), ("SCRATCH", "/scratch/me")] and link.origin == "me@jedi"
              and link.argv() == ["ssh", "jedi", "/usr/lib/ssh/sftp-server", "-R", "-d", "/users/me"], (got, link.argv()))
        jedi.connection.ready = False
        check("a tab that is not logged in: log in first", await core.link_setup(jedi.uid, "shell") == {"error": "jedi: log in first"}
              and await core.drive_mount(jedi.uid, "/mnt/x", False, "~", tell) == "jedi: log in first" and await core.drive_window(jedi.uid) == {"error": "jedi: log in first"})
        check("the local tab: nothing to unmount", await core.drive_unmount(local.uid, tell) == LV.LOCAL_TAB and await core.drive_unmount(99, tell) == "its tab is closed")
      finally:
        jedi.drive = None
        app.clusters.remove(jedi)
        await app.link_manager.stopped()
  asyncio.run(main())
