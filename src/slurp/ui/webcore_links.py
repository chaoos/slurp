"""The app's side of the web UI, for links (shells and drives for the user's own terminal, web links) and a tab's drive
on the machine slurp runs on: what the pages read, and the commands of WebCore (ui/webui.py), each an async method
that runs on Textual's loop (self.call) what changes the app's state, and in a thread what waits (a tab's connection,
the session holder, the resolver, files): never on an event loop.

What the pages read is ONE snapshot (links()): plain data and copies, built on Textual's loop (links_update: each
second while the web UI runs, and at once when a link or a drive says something changed) and replaced as a whole,
never changed after:

  {"links": the links, in the order they were made: MASKED copies (linkview.masked: a share.Link with its sessions,
     to read only, as a browser may know it: its password and the token of its URL are dots, also in what is made of
     the copy: url(), share.client_commands, linkview.link_rows; no server, tunnel, task or command),
   "pages": {a web link's id: the pages of the web UI open through it now},
   "drives": {a tab's uid: linkview.drive_data of its drive on the machine slurp runs on; None: none yet (a remote tab
     whose drive nobody looked at: as not mounted), no entry: the local tab has none},
   "footer": {a tab's uid: parts, None: parts}: what the terminal's footer says of links and drives (linkview.
     footer_parts: " · ⇄ 2 links, 1 session open", " · ⛁ path"), for a tab: of its links, the web links and its drive;
     None: of the web links alone (a page that shows no tab),
   "deadline": None, or {"link": id, "what": "expiry" | "relay", "when": epoch} of the web link that ends first (the
     countdown ⏱: counted in the page from "when", nothing is published each second),
   "host_key": (fingerprint, alias) of slurp's SSH server, None while no link needed it,
   "host": the name of the machine slurp runs on,
   "can_link": "" or why no link can be made here (asyncssh), "can_web": "" or why no web link,
   "web_ui": True (a web link's URL opens the web UI: for share.client_commands)}

The texts that count time ("1:02 more", a session's duration) are made in the page from the copies (linkview's
functions with the time of the moment), each second while it shows them. The pages hear of a new snapshot by the topic
"links" (web/hub.py; data None). It is published when what every page shows changed (the links, their states and
counts, the drives' states), and what only a list or a window shows (traffic, heartbeats, the pages' count) only
while some page says that it shows one (links_shown).

SECRETS (decision 3 of M4): a link's password and the token of its URL never go to a page but as the answer of
link_copy (a Copy the user clicked: the page hands it to the clipboard and shows it nowhere), and never into a
notification or a log.

The commands take ids (a tab's uid, a link's, a session's), never an object a page kept, and `by`: the id of the web
link the page came through (WebServer.pages: "" if not known): what a browser makes, extends, revokes or gives a new
password is logged with it and said to every view (decision 2: app.link_event). What a command says later goes to the
browser that clicked: tell(message, severity, title, seconds), called on Textual's loop (web/cancel.py: on_page(client,
notify))."""

import asyncio
import logging
import os
import re
import socket

from .. import files, linkview as LV
from ..transferwizard import has_control
from ..cluster import remote
from ..links import share

log = logging.getLogger("slurp")

GONE = "that link is gone"
ENDING = "slurp is ending"
NODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,254}")
KINDS = ("shell", "drive", "web")


empty = LV.no_links # (the snapshot before the first one is built)

def find(snapshot, link_id):
  """A link's copy in a snapshot (None: gone)"""
  return next((l for l in snapshot["links"] if l.id == link_id), None)

def slow_mark(link):
  """What every page shows of a link (the header's words, the countdown) and what its window is built of"""
  return (link.id, link.kind, link.tab, link.title, link.relay, link.uses, link.expiry, link.auth, link.read_only, link.logins,
          link.failures, link.revoked, link.locked, link.port, link.relay_port, link.public_host, link.relay_until, link.relay_note,
          link.relay_state, link.relay_error, link.web_ended, link.web_ending is not None, link.password, link.web_token,
          tuple((s.id, s.kind, s.ended is None, s.path) for s in link.sessions), tuple(link.dirs), link.origin)

def fast_mark(link):
  """What only a list or a window shows of a link: traffic, heartbeats, the relay's losses"""
  return (len(link.relay_losses), tuple((s.bytes_in, s.bytes_out, s.latency, s.ping_sent, s.term, s.size, s.client, s.key, s.ended,
                                         tuple(s.web_ports)) for s in link.sessions))


class LinkCommands:
  """(a part of WebCore: self.app, self.call, self.cluster, self.on_tab are WebCore's; its state: WebCore.__init__)"""

  # ---- what the pages read
  def links(self):
    """(any loop) The last snapshot (the module's docstring): to read only"""
    return self.link_data

  def links_changed(self):
    """(on Textual's loop; from a thread: handed over to it) A link or a drive changed: the snapshot is built again,
    once for all that changed in this turn of the loop. Nothing while the web UI does not run"""
    try:
      if not self.app.webui.running or self.link_flush:
        return
      self.link_flush = True
      try:
        here = asyncio.get_running_loop()
      except RuntimeError:
        here = None
      loop = getattr(self, "loop", None) or here
      if loop is None:
        self.flush_links()
      elif loop is here:
        loop.call_soon(self.flush_links)
      else:
        try:
          loop.call_soon_threadsafe(self.flush_links)
        except RuntimeError: # (Textual's loop ended)
          self.link_flush = False
    except Exception:
      log.exception("the web UI: a change of the links")

  def flush_links(self):
    self.link_flush = False
    self.links_update()

  def links_update(self, pages=None, away=()):
    """(on Textual's loop: each second while the web UI runs, and when something changed) The snapshot again,
    published when it differs. pages: {a page's client id: the web link it came through} of the pages open now (None:
    not known): a page that went without saying so shows nothing any more, and has no setup open. away: those of
    them whose socket dropped (a page loaded again, a closed browser tab: NiceGUI keeps it for some seconds, in case
    it comes back): not counted as open through their link"""
    try:
      if pages is not None:
        self.link_viewers = {v: uid for v, uid in self.link_viewers.items() if v[0] in pages}
        self.app.web_setup_pages = {p for p in self.app.web_setup_pages if p in pages or p in self.link_making}
        self.link_pages = {p: link for p, link in pages.items() if p not in away}
      new, mark = self.links_snapshot()
      old, self.link_data, self.link_mark = self.link_mark, new, mark
      if old is None or old[0] != mark[0] or self.link_viewers and old[1] != mark[1]:
        self.app.webui.publish(None, "links", None)
    except Exception:
      log.exception("the web UI: the links' snapshot")

  def links_snapshot(self):
    """(on Textual's loop) (the snapshot as it is now, its mark: (what every page shows, what only a list or a window
    shows))"""
    app = self.app
    links = list(app.link_manager.links)
    pages = {}
    for link_id in self.link_pages.values():
      pages[link_id] = pages.get(link_id, 0) + 1
    pages = {l.id: pages[l.id] for l in links if l.kind == "web" and pages.get(l.id)}
    drives, footer = {}, {}
    web = [l for l in links if l.kind == "web"]
    def said(shown, drive):
      active = [l for l in shown if not l.finished]
      return LV.footer_parts(len(active), sum(len(l.live_sessions) for l in active), [(drive.path, drive.state)] if drive is not None else [])
    footer[None] = said(web, None)
    for cluster in list(app.clusters):
      if cluster.destination:
        drives[cluster.uid] = LV.drive_data(cluster.drive) if cluster.drive is not None else None
      footer[cluster.uid] = said([l for l in links if l.kind == "web" or l.tab == cluster.name], cluster.drive)
    deadline = LV.web_deadline(web)
    if deadline is not None:
      _, link, what = deadline
      deadline = {"link": link.id, "what": what, "when": link.expires if what == "expiry" else link.relay_until}
    host_key = None
    if any(not l.by_address for l in links): # (made when its first link was: read here, never made here)
      host_key = (share.host_fingerprint(), share.host_alias())
    can_link = share.available() or ""
    can_web = self.web_refusal(can_link)
    new = {"links": tuple(LV.masked(l) for l in links), "pages": pages, "drives": drives, "footer": footer, "deadline": deadline,
           "host_key": host_key, "host": socket.gethostname(), "can_link": can_link, "can_web": can_web, "web_ui": True}
    slow = (tuple(slow_mark(l) for l in links), tuple(sorted((uid, None if d is None else (d["path"], d["state"])) for uid, d in drives.items())),
            repr(footer), deadline and tuple(deadline.items()), host_key, can_link, can_web)
    fast = (tuple(fast_mark(l) for l in links), repr(pages), repr(drives))
    return new, (slow, fast)

  async def links_shown(self, viewer, uid=None):
    """A view of a page says that it shows links now (the list, a link's window, a drive's window): the snapshot
    follows their traffic and health too, each second. viewer: (the page's client id, a name of the view); uid: the
    tab whose drive it shows with them (None: none): that tab gets its drive's state, as when the terminal's
    connection window opens -> the snapshot with it"""
    def show():
      self.link_viewers[viewer] = uid
      cluster = self.cluster(uid) if uid is not None else None
      if cluster is not None and cluster.destination:
        self.app.drive_of(cluster).poll()
      self.links_update()
      return self.link_data
    return await self.call(show)

  async def links_unshown(self, viewer):
    """The view shows them no more (its dialog closed)"""
    await self.call(lambda: self.link_viewers.pop(viewer, None))

  def links_gone(self):
    """(on Textual's loop) The web UI does not run (any more): no page shows anything, none has a setup open"""
    self.link_viewers, self.link_pages, self.link_mark = {}, {}, None # (its next start publishes what there is then)
    self.app.web_setup_pages = set(self.link_making)

  # ---- finding what a command names
  def link_of(self, link_id):
    """(on Textual's loop) The link of an id (None: gone)"""
    return next((l for l in self.app.link_manager.links if l.id == link_id), None)

  def tab_ready(self, cluster):
    """"" if a link or a drive of the tab can be set up, else why not (as the terminal: log in first)"""
    if cluster is None:
      return "its tab is closed"
    if cluster.destination and (cluster.connection is None or not cluster.connection.ready):
      return f"{cluster.name}: log in first"
    return ""

  async def in_tab(self, cluster, work):
    """work() in a thread with the tab's own connection (never the terminal's active tab's) -> its result"""
    connection = cluster.connection if cluster.destination else None
    return await asyncio.to_thread(remote.run_with, connection, work)

  # ---- what waits for a cluster or looks at the machine (threads; the fake core of the web tests answers them itself)
  async def probe_tab(self, cluster):
    """The cluster's sftp-server and the folders a drive link offers ($HOME, $SCRATCH, …), as the terminal looks them
    up before its drive window -> (the server's path or "", [(name, path)])"""
    home = files.home_of(cluster)
    probe = "for p; do [ -x \"$p\" ] && echo \"$p\" && exit 0; done; exit 0"
    def work():
      from ..cluster.storage import drive_dirs
      out = remote.run(["sh", "-c", probe, "sh", *share.SFTP_SERVERS])
      try:
        dirs = drive_dirs(home)
      except Exception:
        dirs = [("HOME", home)] if home else []
      return out, dirs
    out, dirs = await self.in_tab(cluster, work)
    return ((out or "").strip().splitlines()[0] if (out or "").strip() else ""), list(dirs)

  async def places_of(self, cluster, home):
    """The places of a tab: [(label, path)] of its home, $SCRATCH, $PROJECT, …"""
    return await self.in_tab(cluster, lambda: files.find_places(home))

  async def is_dir(self, cluster, path):
    return await self.in_tab(cluster, lambda: remote.fs_isdir(path))

  async def why_not_here(self, cluster):
    """Why the tab cannot have a drive on the machine slurp runs on (None: it can; looks for sshfs)"""
    return await asyncio.to_thread(LV.local_reason, cluster)

  # ---- a link's setup (web/linksetup.py)
  def link_subject(self, cluster, kind, job=None, node=None):
    """(any loop; reads the tab) What a link of the tab is of -> {"what": its name ("shell on daint"), "args": the
    command of a shell's session (None: the login shell)}, or {"error"}. job, node: a shell on that node of the
    running job (its id in the tab's list)"""
    from ..shells import node_shell, shell_place
    if kind == "web":
      return {"what": f"this slurp on {os.uname().nodename}", "args": None}
    why = self.tab_ready(cluster)
    if why:
      return {"error": why}
    if kind == "drive":
      home = files.home_of(cluster)
      return {"what": f"{cluster.name} {home}", "args": None, "home": home}
    if job is None:
      return {"what": f"shell on {shell_place(cluster)}", "args": None}
    found = cluster.jobs.get(job)
    if found is None or not found.running:
      return {"error": "the job is not running"}
    if not isinstance(node, str) or not NODE.fullmatch(node):
      return {"error": "the nodes of the job are not known yet, try again in a moment"}
    args, title = node_shell(found, node)
    return {"what": title, "args": args}

  async def drive_probe(self, cluster):
    """The tab's sftp-server and drive folders, looked up and kept with the tab (as the terminal: cluster.sftp_server)
    -> (the server's path or "", [(name, path)])"""
    path, dirs = await self.probe_tab(cluster)
    def keep():
      cluster.sftp_server = path
    await self.call(keep)
    self.link_probes[cluster.uid] = (path, list(dirs))
    return path, list(dirs)

  async def link_setup(self, uid, kind, job=None, node=None):
    """What the setup of a link shows before anything is typed: {"kind", "what", "title" (linkview.setup_title),
    "values" (linkview.setup_values: the relay chosen last, its fields, "fqdn"), "relays" (linkview.relay_choices),
    "uses" (the default), "expiry" (the default), a drive: "path" (its start directory), "read_only" (possible: the
    cluster's sftp-server was found), a web link: "intro" (linkview.web_intro's two texts: (relay, Cloudflare)),
    "tailscale_ways" (linkview.tailscale_ways: the ways through Tailscale)}, or
    {"error": why not} (log in first, no asyncssh, no session holder, …). uid: the tab the page shows (a web link:
    the tab it is listed with; None: none). job, node: a shell on a node of a running job"""
    if kind not in KINDS:
      return {"error": f"no such link: {kind}"}
    cluster = self.cluster(uid) if uid is not None else None
    snapshot = self.links_snapshot_now()
    refusal = snapshot["can_web"] if kind == "web" else snapshot["can_link"] and f"From your own terminal: {snapshot['can_link']}"
    if refusal:
      return {"error": refusal}
    subject = self.link_subject(cluster, kind, job, node)
    if "error" in subject:
      return subject
    data = {"kind": kind, "what": subject["what"], "title": LV.setup_title(kind, subject["what"]), "relays": LV.relay_choices(kind),
            "uses": LV.default_uses(kind), "expiry": share.DEFAULT_EXPIRY}
    if kind == "drive":
      try:
        path, _dirs = await self.drive_probe(cluster)
      except (OSError, EOFError, TimeoutError, remote.Cancelled) as e:
        return {"error": f"{cluster.name}: {e}"}
      if not path and not cluster.destination:
        return {"error": LV.NO_SFTP}
      data.update(path=subject["home"], read_only=bool(path))
    if kind == "web":
      data["intro"] = (LV.web_intro(False, True), LV.web_intro(True, True))
      data["tailscale_ways"] = await asyncio.to_thread(LV.tailscale_ways) # (Tailscale is asked)
    data["values"] = await asyncio.to_thread(LV.setup_values, kind) # (the config, the resolver)
    return data

  def links_snapshot_now(self):
    """(any loop) The snapshot, or what it would say of what can be made here before the first one is built"""
    if self.link_mark is not None:
      return self.link_data
    can_link = share.available() or ""
    return {**self.link_data, "can_link": can_link, "can_web": self.web_refusal(can_link)}

  def web_refusal(self, can_link):
    """"" if a web link can be made here, else why not (as the terminal's W says it): slurp runs without its session
    holder, or links cannot be made at all (can_link)"""
    from ..links import holder
    return ("" if holder.under_holder() else NO_HOLDER) or (f"remote web access {can_link}" if can_link else "")

  async def link_create(self, uid, kind, options, by="", job=None, node=None):
    """Create link of a setup: the link is made and started, as the terminal's -> {"link": its id} (the page opens its
    window: its copy comes with the next snapshot), {"error": why not} (a relay that is not valid, a key that is none,
    log in first, the holder's refusal, …), or {"ask": "download", "question": (title, message, button)}: cloudflared
    is not there yet (nothing is downloaded without asking: again with options["download"] True).
    options: {"chosen": the relay's id (linkview.RELAYS), "custom", "sshreach", "host", "port" (its fields), "fqdn"
    (link_setup's), "uses": 1 or 0 (any number), "expiry": seconds or -1 (until slurp quits), "by_key": bool, "key": the
    public key, "read_only": bool (a drive), "download": bool}; what a page sends is checked here"""
    if kind not in KINDS or not isinstance(options, dict):
      return {"error": "no such link"}
    text = {name: options.get(name) if isinstance(options.get(name), str) else "" for name in ("chosen", "custom", "sshreach", "host", "port", "fqdn", "key", "tailscale")}
    if any(has_control(value) for name, value in text.items() if name != "key") or len(text["key"]) > 20000:
      return {"error": "a field has a character that is not text"}
    uses, expiry = options.get("uses"), options.get("expiry")
    if uses not in (0, 1) or isinstance(uses, bool) or expiry not in [s for _, s in LV.expiry_choices()] or isinstance(expiry, bool):
      return {"error": "choose the logins and the expiry from the lists"}
    if text["chosen"] not in [r[0] for r in LV.relay_choices(kind)]:
      return {"error": "choose a relay from the list"}
    cluster = self.cluster(uid) if uid is not None else None
    subject = self.link_subject(cluster, kind, job, node)
    if "error" in subject:
      return subject
    def relay(): # (a thread: the resolver, cloudflared's file, Tailscale)
      found = LV.relay_from(text["chosen"], text["custom"], text["sshreach"], text["host"], text["port"], text["fqdn"] or None,
                            text["tailscale"] if kind == "web" else "")
      return found, LV.needs_download(found)
    try:
      relay, download = await asyncio.to_thread(relay)
    except ValueError as e:
      return {"error": str(e)}
    if download and options.get("download") is not True:
      return {"ask": "download", "question": await asyncio.to_thread(LV.download_question)}
    by_key = options.get("by_key") is True
    if by_key and relay not in (share.CLOUDFLARE, share.LOCAL) and not (kind == "web" and share.parse_relay(relay)[0] == share.TAILSCALE) and LV.key_refusal(text["key"].strip()):
      return {"error": LV.KEY_REFUSAL}
    read_only = kind == "drive" and options.get("read_only") is True
    server, dirs = "", []
    if kind == "drive":
      try:
        server, dirs = self.link_probes.get(uid) or await self.drive_probe(cluster)
      except (OSError, EOFError, TimeoutError, remote.Cancelled) as e:
        return {"error": f"{cluster.name}: {e}"}
      if not server and not cluster.destination:
        return {"error": LV.NO_SFTP}
      if read_only and not server:
        return {"error": f"read only: {LV.NO_READ_ONLY}"}
    web = None
    making = object()
    if kind == "web": # (the web view stays while its link is made, as while the terminal's setup is open)
      await self.web_making(making)
    try:
      if kind == "web":
        reply = await asyncio.to_thread(self.app.webui.request, "web_start") # (it runs: its port, its own token)
        if not reply or not reply.get("port"):
          return {"error": f"the web view did not start: {(reply or {}).get('error', 'no answer from the session holder')}"}
        web = (reply["port"], reply.get("token") or "")
      def make():
        there = self.cluster(uid) if uid is not None else None
        if kind != "web":
          why = self.tab_ready(there)
          if why:
            return None, why
        app = self.app
        home = subject.get("home", "")
        if kind == "drive":
          argv, read_only_argv = app.drive_argv(there, server, home, False), app.drive_argv(there, server, home, True) if server else None
        else:
          argv, read_only_argv = (lambda: []) if kind == "web" else app.link_argv(there, subject["args"]), None
        tab = there.name if there is not None else next((c.name for c in app.clusters), "")
        try:
          link = LV.new_link(kind, subject["what"], tab, argv, read_only_argv, relay=relay, uses=uses, expiry=expiry, by_key=by_key,
                             key=text["key"], path=home if kind == "drive" else "", read_only=read_only, web=web)
        except ValueError as e:
          return None, str(e)
        LV.keep_relay(kind, text["chosen"], relay)
        if kind == "drive":
          link.dirs, link.origin = list(dirs), app.link_origin(there)
        return link, ""
      link, why = await self.call(make)
      if link is None:
        return {"error": why}
      if kind == "web": # (a token of its own first: once the link ended, its URL opens nothing)
        token, why = await asyncio.to_thread(self.app.webui.link_token, link)
        if why is not None:
          return {"error": LV.no_link(why)}
        if token:
          link.web_token = token
      def create():
        try:
          self.app.link_manager.create(link, by=by)
        except Exception as e:
          return LV.no_link(e)
        if kind == "web":
          self.app.web_port = web[0]
        self.app.refresh_status()
        self.flush_links() # (the snapshot has the link when this returns: the page opens its window at once, from it)
        return ""
      why = await self.call(create)
      return {"error": why} if why else {"link": link.id}
    finally:
      if kind == "web":
        await self.web_making(making, on=False)

  async def web_making(self, making, on=True):
    """A web link is being made for a page (or no more). On Textual's loop, as every change of the app's state: its
    tick walks these sets and replaces them (links_update, links_gone), a change from NiceGUI's loop meanwhile was
    "Set changed size during iteration", or an entry lost with the set replaced"""
    def keep():
      for pages in (self.link_making, self.app.web_setup_pages):
        (pages.add if on else pages.discard)(making)
    try:
      await self.call(keep)
    except RuntimeError: # (slurp is ending: its loop is closed)
      if on:
        raise

  async def web_setup_open(self, client_id, on=True):
    """A page has the setup of a web link open (or no more): the web view does not stop meanwhile (the terminal's
    web_setup_open, for every browser: counted by page; a page that went is dropped)"""
    def keep():
      (self.app.web_setup_pages.add if on else self.app.web_setup_pages.discard)(client_id)
    await self.call(keep)

  # ---- a link (web/linkwindow.py, web/linklist.py)
  async def on_link(self, link_id, fn):
    """fn(the link) on Textual's loop -> its result; (False, GONE) if it is gone"""
    def run():
      link = self.link_of(link_id)
      if link is None:
        return False, GONE
      result = fn(link)
      self.app.refresh_status()
      self.links_changed()
      return result
    return await self.call(run)

  async def link_copy(self, link_id, what):
    """What a Copy of a link puts on the clipboard: the real text, for the page to hand to the browser's clipboard and
    never to show -> (text, what it is called), None (the link is gone, it has no such thing), or (None, why not): a
    command of a link that is not ready (its relay was lost since the page drew it: the terminal's words). what:
    "password", "command <n>" (linkview.link_commands), "helper" (its slurp:// link: also what Open on my computer
    opens), "address" (a Cloudflare link's URL)"""
    def text():
      link = self.link_of(link_id)
      if link is None or not isinstance(what, str):
        return None
      if what.startswith("command ") and not link.ready():
        return None, LV.COMMANDS_WAIT
      return LV.copy_text(link, what, True, web=True)
    return await self.call(text)

  async def link_extend(self, link_id, seconds, by=""):
    """Extend lifetime… -> (True, what is said: "link X extended: until …") or (False, why not)"""
    def extend(link):
      if seconds not in [s for _, s in LV.EXTEND_CHOICES] or isinstance(seconds, bool):
        return False, "choose how much longer from the list"
      web = link.kind == "web"
      if not LV.can_extend(link) or not self.app.link_manager.extend(link, seconds, by=by):
        return False, LV.not_extended_text(link, web) if web and (link.web_ended or link.web_ending is not None) else f"link {link.id} cannot be extended"
      return True, LV.extended_text(link, web)
    return await self.on_link(link_id, extend)

  async def link_new_password(self, link_id, by=""):
    """New password (the old one stops working) -> (True, "") or (False, why not)"""
    def new(link):
      if link.auth != "password" or not link.open():
        return False, f"link {link.id} takes no more logins" if link.auth == "password" else f"link {link.id} has no password"
      self.app.link_manager.new_password(link, by=by)
      return True, ""
    return await self.on_link(link_id, new)

  async def link_revoke(self, link_id, by=""):
    """Revoke: no more logins, and its sessions end (a web link: its pages say "Session ended." first, also the one
    that asked: its answer may never arrive) -> (True, "") or (False, why not)"""
    def revoke(link):
      if link.finished:
        return False, f"link {link.id} has ended already"
      self.app.link_manager.revoke(link, by=by)
      return True, ""
    return await self.on_link(link_id, revoke)

  async def session_disconnect(self, link_id, session_id):
    """Disconnect a session of a link -> (True, "") or (False, why not: it ended meanwhile)"""
    def disconnect(link):
      session = next((s for s in link.sessions if s.id == session_id), None)
      if session is None or session.ended is not None:
        return False, "that session has ended already"
      self.app.link_manager.disconnect(session)
      return True, ""
    return await self.on_link(link_id, disconnect)

  # ---- the slurp helper's setup (the link window's Set up the helper…)
  async def helper_setup(self, system):
    """The helper's setup for "Windows" or "Linux": linkview.helper_setup (its text, the file's name, what is said)
    with "command": the setup command to copy"""
    def read():
      from ..links import linux as linhelper
      from ..links.windows import winhelper
      return {**LV.helper_setup(system, web=True), "command": (winhelper if system == "Windows" else linhelper).setup_command()}
    return await asyncio.to_thread(read)

  async def helper_file(self, system):
    """The helper's setup file -> (its name, its bytes): the page offers them to its browser (web/download.py:
    offer_bytes)"""
    def read():
      from ..links import linux as linhelper
      from ..links.windows import winhelper
      module = winhelper if system == "Windows" else linhelper
      return module.SETUP_NAME, module.setup_file()
    return await asyncio.to_thread(read)

  # ---- a tab's drive on the machine slurp runs on (web/drive.py)
  async def drive_window(self, uid):
    """What the window Map a directory shows: {"name": the tab's, "home", "places": [(label, path)] (home, scratch,
    project, …), "host": the machine slurp runs on, "local_reason": why no drive there (None: possible), "drive":
    linkview.drive_data (its path, the directory, read only as chosen before), "can_link": "" or why no link}, or
    {"error": why not} (log in first). The cluster's sftp-server and its folders are looked up (a thread, the tab's
    connection), as before the terminal's window; its drive is in the snapshot from now on"""
    cluster = self.cluster(uid)
    why = self.tab_ready(cluster)
    if why:
      return {"error": why}
    home = files.home_of(cluster)
    try:
      await self.drive_probe(cluster)
      places = cluster.places
      if places is None and home:
        places = await self.places_of(cluster, home)
    except (OSError, EOFError, TimeoutError, remote.Cancelled) as e:
      return {"error": f"{cluster.name}: {e}"}
    reason = await self.why_not_here(cluster)
    def data():
      if places and cluster.places is None:
        cluster.places = list(places)
      drive = self.app.drive_of(cluster)
      self.links_changed()
      return {"name": cluster.name, "home": home, "places": [tuple(p) for p in (cluster.places or [("Home", home)]) if p[1]],
              "host": socket.gethostname(), "local_reason": reason, "drive": LV.drive_data(drive), "can_link": share.available() or ""}
    return await self.call(data)

  async def drive_mount(self, uid, path, read_only, remote_dir, tell, keep=None):
    """Mount here: the directory of the tab's cluster (remote_dir: ~ and relative paths in the home) at path on the
    machine slurp runs on (keep: Keep mapped, True: mounted again as slurp starts; None: as before) -> "" (it is being
    mounted: how it went is told, to the terminal too) or why not"""
    cluster = self.cluster(uid)
    why = self.tab_ready(cluster)
    if why:
      return why
    if not all(isinstance(v, str) and not has_control(v) for v in (path, remote_dir)):
      return "a path has a character that is not text"
    path = path.strip()
    if not path:
      return LV.NO_PATH
    where = files.expand_path(remote_dir or "~", files.home_of(cluster))
    try:
      isdir = await self.is_dir(cluster, where)
    except (OSError, EOFError, TimeoutError, remote.Cancelled) as e:
      return f"{cluster.name}: {e}"
    if not isdir:
      return LV.no_directory(where, cluster.name)
    def mount():
      there = self.cluster(uid)
      if there is None:
        return "its tab is closed"
      self.app.mount_drive(there, path, read_only is True, where, tell=tell, keep=None if keep is None else keep is True)
      return ""
    return await self.call(mount)

  async def drive_do(self, uid, what, tell):
    def act():
      cluster = self.cluster(uid)
      if cluster is None or not cluster.destination:
        return "its tab is closed" if cluster is None else LV.LOCAL_TAB
      {"unmount": lambda: self.app.unmount_drive(cluster, tell=tell), "force": lambda: self.app.unmount_drive(cluster, lazy=True, tell=tell),
       "remount": lambda: self.app.remount_drive(cluster, tell=tell)}[what]()
      return ""
    return await self.call(act)

  async def drive_unmount(self, uid, tell, lazy=False):
    """Unmount (lazy: Force unmount, also when files are in use) -> "" or why not; how it went is told"""
    return await self.drive_do(uid, "force" if lazy else "unmount", tell)

  async def drive_remount(self, uid, tell):
    """Remount: unmount and mount again -> "" or why not; how it went is told"""
    return await self.drive_do(uid, "remount", tell)


NO_HOLDER = ("remote web access needs slurp started as usual (slurp): this one runs without the session "
             "holder (--no-holder, --serve, or not in a terminal)")
