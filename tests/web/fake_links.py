"""The fake core's part for links and drives (nicekit.FakeCore): the app's own commands and snapshot
(ui/webcore_links.py's LinkCommands, as they are) over the stand-in app (fake_transfers.TransferApp, which is a
LinkApp too) with a REAL ShareManager (links/share.py) whose links start nothing: no server, no relay, no cloudflared
(a link is ready when the test says so). The drives are stand-ins (no sshfs, no mount); what a command asks of a
cluster (is it a directory, the sftp-server, the places) and of the session holder is answered from the test's knobs.

A test's knobs (core.xfer is the stand-in app):
  core.link(kind="shell", tab="daint", ready=True, **fields) -> a live Link, created through the manager (inside a
    scenario: it needs the running loop); core.ready(link), core.session(link, kind="shell", **fields) -> a Session
    (logged in: the manager's event), core.end(session)
  core.manager_links (the ShareManager), core.xfer.notes (what the terminal was told), core.xfer.published
  core.xfer.holder: {"port", "token"} the holder's web_start answers (None: no answer), core.xfer.tokens: {link id:
    token} it gave, core.xfer.token_refusal (why it makes none), core.xfer.ended (the web links whose pages were told)
  core.can_web ("": a web link can be made; else why not), core.sftp_server ("": none found), core.drive_dirs, core.places, core.dirs (the paths that are directories on a
    cluster), core.local_reason (why no drive here), core.xfer.drives (uid -> FakeDrive), FakeDrive.fail (the error of
    its next mount or unmount)
  core.pump(): a second of the app (the manager's tick, the snapshot; the transfers' too)"""
import asyncio
import time

from slurp import linkview as LV
from slurp.links import share
from slurp.ui.webcore_links import LinkCommands, empty


class Manager(share.ShareManager):
  """The app's ShareManager, whose links start no server and no tunnel: they are ready when the test says so"""
  async def _run(self, link):
    if link.relay_state == "starting":
      link.relay_state = "connecting"
      self.events("relay", link, None, "")


class FakeDrive:
  """A tab's drive on the machine slurp runs on, without sshfs: its states as mounts.LocalDrive's"""
  def __init__(self, cluster, events):
    self.cluster, self.events = cluster, events
    self.path, self.read_only, self.remote = f"/home/me/mnt/{cluster.name}", False, ""
    self.state, self.error, self.messages = "unmounted", "", []
    self.started = self.mounted_at = None
    self.source = self.server = ""
    self.foreign, self.attempts, self.retry_at, self.proc = None, 0, 0.0, None
    self.fail = "" # the error of the next mount or unmount
    self.calls = []
    self.keep = True # Keep mapped

  async def mount(self, path, read_only, sftp_server="", remote=None, keep=None):
    self.calls.append(("mount", path, read_only, sftp_server, remote))
    if keep is not None:
      self.keep = keep
    if self.fail:
      err, self.fail = self.fail, ""
      return err
    self.path, self.read_only, self.remote = path, read_only, self.remote if remote is None else remote
    self.server, self.source = sftp_server, f"{self.cluster.destination}:{self.remote or '~'}"
    self.state, self.started, self.mounted_at = "mounted", time.time(), time.time()
    self.proc = type("Proc", (), {"pid": 4711, "returncode": None})()
    self.events("mounted", self, "")
    return ""

  async def unmount(self, lazy=False):
    self.calls.append(("unmount", lazy))
    if self.fail:
      err, self.fail = self.fail, ""
      return err
    if self.state != "unmounted":
      self.state, self.proc, self.mounted_at = "unmounted", None, None
      self.events("ended", self, "")
    return ""

  async def remount(self, sftp_server=None):
    self.calls.append(("remount",))
    return await self.unmount() or await self.mount(self.path, self.read_only, self.server)

  def poll(self):
    return self.state


class LinkApp:
  """The app, as the links' commands and their manager ask it (the base of fake_transfers.TransferApp: its clusters,
  notify, publish and webui are that one's)"""
  def setup_links(self):
    self.link_manager = Manager(self.link_event, end_web=self.end_link)
    self.web_setup_pages = set()
    self.web_port = 8001
    self.holder = {"port": 8001, "token": "the-web-views-token"} # what the holder's web_start answers
    self.tokens, self.token_refusal, self.ended, self.drives, self.requests = {}, None, [], {}, []
    self.webui.request, self.webui.link_token = self.request, self.link_token

  # ---- the session holder
  def request(self, cmd, **kw):
    self.requests.append((cmd, kw))
    return dict(self.holder) if cmd == "web_start" and self.holder else None

  def link_token(self, link):
    if self.token_refusal:
      return None, self.token_refusal
    self.tokens[link.id] = f"token-of-{link.id}"
    return self.tokens[link.id], None

  async def end_link(self, link):
    """A web link ended: its pages are told first (the app's WebUI.end_link)"""
    self.ended.append(link.id)
    server = self.core.server
    if server is not None:
      await server._end_pages(link.id, None, delete=False)

  # ---- as ui/app.py, in short: the app's own link_event (a relay's loss said once, who hears a web link and who a
  # tab's), its drive_task, mount/unmount/remount_drive and drive_event (who asked is told until the work ended) are
  # tested against the real app (tests/ui/test_web_core_links_events.py, test_web_core_links_drive_asker.py); these
  # stand-ins say the plain cases, for the pages' tests
  def refresh_status(self):
    pass

  def link_event(self, kind, link, session, message):
    if kind in LV.CHANGES:
      text, severity, seconds = LV.change_notice(kind, link, message)
      if message is not None:
        self.notify(text, title=link.tab, severity=severity, timeout=seconds)
      self.publish(None, "link-notice", (link.tab, text, severity, seconds))
    else:
      said = LV.link_notice(kind, link, session, message)
      if said is not None:
        text, severity, seconds = said
        self.notify(text, title=link.tab, severity=severity, timeout=seconds)
        cluster = next((c for c in self.clusters if c.name == link.tab), None)
        if link.kind == "web":
          self.publish(None, "link-notice", (link.tab, text, severity, seconds))
        elif cluster is not None:
          self.publish(cluster, "notice", (link.tab, text, severity))
    self.core.links_changed()

  def link_argv(self, cluster, args=None, interactive=True):
    return lambda: ["argv", cluster.name, *(args or [])]

  def drive_argv(self, cluster, server, home, read_only):
    return lambda: ["sftp", cluster.name, server, home, *(["-R"] if read_only else [])]

  def link_origin(self, cluster):
    return f"me@{cluster.name}"

  def drive_of(self, cluster):
    if cluster.drive is None:
      cluster.drive = self.drives[cluster.uid] = FakeDrive(cluster, self.drive_event)
    return cluster.drive

  def drive_task(self, cluster, coro, tell=None):
    async def run():
      err = await coro
      if err:
        self.say(LV.drive_error(cluster.name, err), cluster.name, "error", 10, tell)
      self.core.links_changed()
    self.core.link_tasks.append(asyncio.ensure_future(run()))

  def say(self, message, title, severity, seconds, tell):
    self.notify(message, title=title, severity=severity, timeout=seconds)
    if tell is not None:
      tell(message, severity, title, seconds)

  def mount_drive(self, cluster, path, read_only, remote=None, tell=None, keep=None):
    drive = self.drive_of(cluster)
    drive.tell = tell
    self.drive_task(cluster, drive.mount(path, read_only, getattr(cluster, "sftp_server", ""), remote, keep=keep), tell)

  def unmount_drive(self, cluster, lazy=False, tell=None):
    drive = self.drive_of(cluster)
    drive.tell = tell
    self.drive_task(cluster, drive.unmount(lazy), tell)

  def remount_drive(self, cluster, tell=None):
    drive = self.drive_of(cluster)
    drive.tell = tell
    self.drive_task(cluster, drive.remount(), tell)

  def drive_event(self, kind, drive, message):
    if kind == "mounted":
      self.say(f"drive mounted at {drive.path}", drive.cluster.name, "information", 5, getattr(drive, "tell", None))
    elif kind == "ended":
      self.say(f"drive at {drive.path} unmounted", drive.cluster.name, "information", 4, getattr(drive, "tell", None))
    self.core.links_changed()


class FakeLinkCommands(LinkCommands):
  """The app's LinkCommands over the stand-in app; what waits for a cluster is answered from the knobs"""

  def setup_links(self):
    """(FakeCore.__init__) The state WebCore.__init__ makes, and the knobs"""
    self.link_data, self.link_mark, self.link_flush = empty(), None, False
    self.link_viewers, self.link_pages, self.link_probes = {}, {}, {}
    self.link_tasks = []
    self.link_making = set()
    self.sftp_server, self.drive_dirs = "/usr/lib/ssh/sftp-server", [("HOME", "/users/me"), ("SCRATCH", "/scratch/me")]
    self.places = [("Home", "/users/me"), ("Scratch", "/scratch/me")]
    self.dirs = {"/users/me", "/scratch/me"}
    self.local_reason = None
    self.can_web = "" # why no web link can be made here ("": one can; the app: only under the session holder)

  @property
  def manager_links(self):
    return self.app.link_manager

  def web_refusal(self, can_link):
    return self.can_web

  # ---- what the app's commands ask of a cluster
  async def probe_tab(self, cluster):
    return self.sftp_server, list(self.drive_dirs)

  async def places_of(self, cluster, home):
    return list(self.places)

  async def is_dir(self, cluster, path):
    return path in self.dirs

  async def why_not_here(self, cluster):
    return LV.LOCAL_TAB if not cluster.destination else self.local_reason

  # ---- the test's hands
  def link(self, kind="shell", tab="daint", ready=True, by=None, **fields):
    """A live link of the tab, created through the manager (inside a scenario) -> it"""
    fields = {"relay": "cloudflare" if fields.pop("cloudflare", False) else "ssh-j.com", **fields}
    if kind == "web":
      fields = {"web_port": 8001, "web_token": "SECRET-TOKEN", "uses": None, **fields}
    link = share.Link(kind, f"{kind} on {tab}" if kind != "web" else "this slurp on testhost", tab, lambda: ["true"], **fields)
    self.app.link_manager.create(link, by=by)
    if ready:
      self.ready(link)
    self.links_update()
    return link

  def ready(self, link):
    """Its relay is ready (a Cloudflare link: with its address)"""
    link.relay_state, link.port = "ready", 40022
    if link.cloudflare:
      link.public_host, link.relay_port = f"words-{link.id}.trycloudflare.com", 443
    self.app.link_manager.events("relay", link, None, "")

  def session(self, link, kind="shell", sid=None, **fields):
    """A session logged in through the link -> it"""
    session = share.Session(link, sid or f"s{len(link.sessions) + 1}", kind=kind, client="OpenSSH_9.6", **fields)
    link.sessions.append(session)
    link.logins += 1
    self.app.link_manager._started(session)
    return session

  def end(self, session):
    self.app.link_manager._ended(session)

  def pump(self):
    """A second of the app: the links' tick and snapshot (the pages open: as the server knows them), then the
    transfers'"""
    self.app.link_manager.tick()
    self.links_update(dict(self.server.pages) if self.server is not None else None)
    super().pump()
