"""The app's side of the web UI, for the tabs themselves: adding a tab, a tab's SSH settings, closing a tab, the check
of a connection, Reconnect and Disconnect, and the connection window (the part that is not links and drives: those are
webcore_links.py's). The commands of WebCore (ui/webui.py), each an async method that runs on Textual's loop
(self.call) what changes the app's state, and in a thread what waits (~/.ssh/config, ssh -G, the site packs, a
directory's listing, /proc and ss): never on an event loop. A command names its tab by its uid, never by its place,
and uses that tab's own connection, never the terminal's active one.

What a form shows and takes is sshform.py's (the terminal's own form draws the same): its values are plain
(sshform.empty_values), checked again here whatever a page sent. The form itself is the page's (a reload loses it).

The connection window reads ONE snapshot per tab (connection(uid)): plain data, built on Textual's loop each second
while some page says that it shows the window (connection_shown), replaced as a whole, never changed after:

  {"uid", "name", "destination" ("": the local tab), "local": bool, "state": the session's ("local", "new",
   "connecting", "ready", "broken", "closed"), "title": parts (connview.title), "level": "good" | "warn" | "bad" (its
   border), "rows": ((label, parts), …; a section's title: (title, None)) (connview.rows, as a page says them),
   "buttons": {"check", "reconnect", "disconnect", "settings": bool},
   "showing": {"terminal": slurp's terminal shows the tab, "browsers": the pages of the web UI that show it}}

None: the tab is closed. Its texts count time: the pages hear of a new one by the tab's topic "connection" (web/hub.py;
data None), published each second while it differs and a page shows it. Nothing in it is a secret: no password, no
passphrase, no key's content (the paths of the identity files and the command before the login are settings; the
login's last lines are what the tab's shared login shows every view).

WHO DID IT (decision R1 of M5): tab_add, tab_save and tab_close take `by`: the id of the web link the page came
through (WebServer.pages: "" if not known; a page passes web/tabs.py's by(view), never its own words). The app logs
each with it and says it to every view (app.tab_said: the topic "tab-notice"), a changed command before the login,
ProxyCommand or ssh option in the notice; Reconnect and Disconnect are said to the views showing that tab
(app.tab_told: the tab's topic "notice")."""

import asyncio
import logging
import time
import types

from .. import connview as CV, sshform as SF
from ..cluster import sshsetup
from ..transferwizard import has_control

log = logging.getLogger("slurp")

GONE = "its tab is closed"
NO_TEXT = "a field has a character that is not text"
LOCAL_TAB = "{name} is the machine slurp runs on: it has no SSH connection"
LIMIT = 4000 # characters of a field of the form (the options: of them all)


def clean(values):
  """What a page sent as a form's values -> (the values, "") or (None, why not): every field a text without control
  characters (the options: lines of such), of a sane length"""
  if not isinstance(values, dict):
    return None, "no form"
  out = SF.empty_values()
  for key in out:
    value = values.get(key, out[key])
    if key == "pre_login_fallback":
      out[key] = value is True
    elif not isinstance(value, str) or len(value) > LIMIT or has_control(value.replace("\n", "") if key == "options" else value):
      return None, NO_TEXT
    else:
      out[key] = value
  return out, ""

def find_site(site_id):
  """(it reads the packs) A site's cluster by its id (None: none)"""
  return next((c for c in SF.site_clusters() if c["id"] == site_id), None) if isinstance(site_id, str) and site_id else None

def marks_of(values, site_id, red, pressed):
  """(it waits: it stats the identity files, reads the packs) sshform.marks -> {"marks", "missing"}"""
  marks, missing = SF.marks(values, find_site(site_id), red=[k for k in red if isinstance(k, str)], pressed=pressed)
  return {"marks": marks, "missing": missing}


class TabCommands:
  """(a part of WebCore: self.app, self.call, self.cluster, self.update, self.tabs are WebCore's; its state:
  WebCore.__init__: conn_viewers, conn_data, conn_facts)"""

  # ---- the tabs themselves
  def tabs_changed(self):
    """(on Textual's loop) A tab was added, closed or changed: the pages have the tabs as they are now, at once (else
    with the next second)"""
    try:
      if self.app.webui.running:
        self.update()
        self.app.webui.publish(None, "tabs", self.tabs())
    except Exception:
      log.exception("the web UI: a change of the tabs")

  def showing(self, uid, but=None):
    """(on Textual's loop) Who shows the tab now -> {"terminal": slurp's terminal does, "browsers": how many pages of
    the web UI do (open in a browser now; but: without that page, a client id)}"""
    server = self.web_server()
    shown, away = dict(getattr(server, "showing", None) or {}), set(getattr(server, "away", None) or ())
    cluster = self.cluster(uid)
    return {"terminal": bool(cluster is not None and self.app.clusters and cluster is self.app.cluster and not self.app.in_transfers),
            "browsers": sum(1 for page, tab in shown.items() if tab == uid and page != but and page not in away)}

  def web_server(self):
    """The web UI's server (web/server.py's WebServer: which tab each page shows), None while it does not run"""
    return getattr(self.app.webui, "server", None)

  def tab_names(self, but=None):
    """(on Textual's loop) The names of the tabs (but: without that one)"""
    return [c.name for c in list(self.app.clusters) if c is not but]

  # ---- the SSH form (web/sshform.py): a new tab, a tab's SSH settings
  async def ssh_form(self, uid=None):
    """What the form shows when it opens: {"uid" (None: a new tab), "name" (the tab's; None), "title", "values"
    (sshform.empty_values, or the tab's), "full": its full settings are filled in (shown open), "mark": the tab's
    settings as they are (to pass to tab_save; None), "names": the other tabs' names, "hosts": the Host names of
    ~/.ssh/config of the machine slurp runs on, "hint" (sshform.hosts_hint), "sites": the site packs' clusters (a new
    tab only: [] else), "config": what applies to it (ssh_config; a tab only)}, or {"error": why not} (its tab is
    closed; the local tab has no SSH settings, as the terminal offers none there)"""
    def tab():
      cluster = self.cluster(uid)
      if cluster is None:
        return {"error": GONE}
      if not cluster.destination:
        return {"error": LOCAL_TAB.format(name=cluster.name)}
      values, full = SF.values_of(cluster)
      return {"uid": uid, "name": cluster.name, "title": SF.title(cluster.name), "values": values, "full": full, "mark": SF.mark(cluster),
              "names": self.tab_names(cluster)}
    if uid is None:
      data = {"uid": None, "name": None, "title": SF.NEW_TITLE, "values": SF.empty_values(), "full": False, "mark": None,
              "names": await self.call(self.tab_names)}
    else:
      data = await self.call(tab)
      if "error" in data:
        return data
    hosts, sites = await asyncio.to_thread(lambda: (SF.config_hosts(), SF.site_clusters() if uid is None else []))
    data.update(hosts=hosts, hint=SF.hosts_hint(hosts), sites=sites)
    if uid is not None:
      data["config"] = await self.ssh_config(data["values"])
    return data

  async def ssh_site_clusters(self):
    """The clusters of the site packs, for the chooser (sshform.site_matches, site_row, site_count draw them)"""
    return await asyncio.to_thread(SF.site_clusters)

  async def ssh_site(self, site_id, user=""):
    """A site's cluster chosen in From a site: {"entry" (its pack's: "required", "site", "user_label", …), "fill": the
    form's values it sets (sshform.site_fill, with the user filled in), "name": parts of the form's line, "info": parts
    (what its login is, what it needs on the machine slurp runs on: found or not, what to do once), "user_placeholder"},
    or {"error"}"""
    def look():
      entry = find_site(site_id)
      if entry is None:
        return {"error": "that cluster is not in the site packs (any more)"}
      return {"entry": entry, "fill": SF.site_fill(entry, user if isinstance(user, str) and not has_control(user) else ""),
              "name": SF.site_name_parts(entry), "info": SF.site_login_parts(entry, web=True), "user_placeholder": SF.user_placeholder(entry)}
    return await asyncio.to_thread(look)

  async def ssh_site_user(self, site_id, values, before, user):
    """The user changed in a form filled in from a site: {"jump" | "pre_login": its new value} of the fields that
    follow it (sshform.site_follows_user; before: the user they followed last)"""
    values, why = clean(values)
    if why or not all(isinstance(v, str) and not has_control(v) for v in (before, user)):
      return {}
    return await asyncio.to_thread(lambda: SF.site_follows_user(find_site(site_id), values, before, user.strip()))

  async def ssh_marks(self, values, site_id=None, red=(), pressed=False):
    """The fields to fill in, as the form is now (sshform.marks: it looks whether the identity files are there, on
    the machine slurp runs on) -> {"marks": {key: (marked, red, hint)}, "missing": [keys]}; red: the keys that are red
    now, pressed: Add, Save or Test was clicked"""
    values, why = clean(values)
    if why:
      return {"marks": {}, "missing": []}
    return await asyncio.to_thread(marks_of, values, site_id, red, pressed is True)

  async def ssh_validate(self, values, action="Add", uid=None, site_id=None, red=()):
    """Add, Save or Test was clicked: {"errors": [what keeps the form from being taken: a port that is none, an
    option that is none, a name another tab has], "marks", "missing" (ssh_marks, pressed), "said": what to say of the
    marked fields ("": none are; the next click goes on: "… anyway")}. action: "Add" or "Test" (the terminal says Add
    of Save too). Nothing is added or saved by it: tab_add and tab_save check again"""
    values, why = clean(values)
    if why:
      return {"errors": [why], "marks": {}, "missing": [], "said": ""}
    names = await self.call(lambda: self.tab_names(self.cluster(uid) if uid is not None else None))
    action = action if action in ("Add", "Test") else "Add"
    def look(): # (what is said of the marks looks at the identity files again: in the thread too, never on a loop)
      found = marks_of(values, site_id, red, True)
      return {**found, "said": SF.missing_text(action, found["missing"], values).replace("press it again", "click it again") # (a page's words)
              if found["missing"] else ""}
    return {"errors": SF.errors(values, names if action == "Add" else ()), **await asyncio.to_thread(look)}

  async def ssh_config(self, values):
    """What applies to the destination as the form has it now: parts (the blocks of ~/.ssh/config of the machine slurp
    runs on, with file and line, and what ssh makes of it all: ssh -G)"""
    values, why = clean(values)
    if why:
      return [(why, "red")]
    return await asyncio.to_thread(lambda: SF.config_parts(SF.config_look(values["destination"].strip(), SF.settings(values))))

  async def ssh_browse(self, path=None, field=""):
    """Browse…: a directory of the machine slurp runs on, listed for the identity files' field (names only: no file
    is opened): sshform.browse_listing with "current": the field's last file (to mark), or {"error"}. path None: where
    Browse… starts for the field as typed (its last file's directory, else ~/.ssh, else the home); else as typed in
    its field (sshform.browse_target: a file: its directory, with "select": the file)"""
    if not all(isinstance(v, str) and not has_control(v) and len(v) <= LIMIT for v in (path or "", field)):
      return {"error": NO_TEXT}
    def look():
      _paths, current, start = SF.browse_start(field)
      where, select = SF.browse_target(path) if path else (start, "")
      return {**SF.browse_listing(where), "current": current, **({"select": select} if select else {})}
    return await asyncio.to_thread(look)

  async def ssh_browse_chosen(self, field, path):
    """The identity files' field once a file was chosen in Browse… (sshform.browse_chosen: it replaces the last one
    if that is not there, else it is added)"""
    if not all(isinstance(v, str) and not has_control(v) and len(v) <= LIMIT for v in (path, field)):
      return field if isinstance(field, str) else ""
    return await asyncio.to_thread(SF.browse_chosen, field, path)

  # ---- the check of a connection in a terminal (the page's own: web/sshform.py runs it, as a browser's shells)
  def check_of(self, destination, full, pre_login, fallback):
    what = SF.check_what(destination, full)
    return {"what": what, "title": SF.check_title(what), "argv": SF.check_argv(destination, full, pre_login, fallback)}

  async def ssh_check(self, values):
    """Test of a form: {"what", "title", "argv": the check's command, for a terminal of the page on the machine slurp
    runs on (cluster/sshcheck.py: it asks what the login asks)}, {"error": what is wrong with the settings}, or
    {"nothing": the machine slurp runs on has nothing to check}. The marks are the page's to ask first (ssh_validate)"""
    values, why = clean(values)
    if why:
      return {"error": why}
    destination, full = values["destination"].strip(), SF.settings(values)
    errors = SF.setting_errors(values)
    if errors:
      return {"error": "; ".join(errors)}
    if not destination and not full:
      return {"nothing": SF.NOTHING_TO_CHECK}
    return self.check_of(destination, full, values["pre_login"].strip(), values["pre_login_fallback"])

  async def tab_check(self, uid):
    """Check… of a tab (its connection window): as ssh_check, of the tab's settings as they are; {"error"}: its tab is
    closed, the local tab"""
    def of():
      cluster = self.cluster(uid)
      if cluster is None or not cluster.destination:
        return {"error": GONE if cluster is None else LOCAL_TAB.format(name=cluster.name)}
      return self.check_of(cluster.destination, cluster.ssh, cluster.pre_login, cluster.pre_login_fallback)
    return await self.call(of)

  # ---- adding a tab, saving its settings, closing it
  async def tab_add(self, values, by=""):
    """Add of the form: the tab is added as the terminal's + adds it, but the terminal keeps showing what it shows
    (add_cluster(activate=False)), and it logs in (its login shows in a browser that shows the tab and asked, or once
    it waits for input) -> {"uid", "name"}, or {"error": why not} (a setting that is none, a name another tab has).
    The marked fields are only advice (ssh_validate): not looked at here"""
    values, why = clean(values)
    if why:
      return {"error": why}
    def add():
      errors = SF.errors(values, self.tab_names())
      if errors:
        return {"error": "; ".join(errors)}
      cluster = self.app.add_cluster(SF.result(values), activate=False, by=by)
      if cluster is None:
        return {"error": "the tab was not added"}
      self.app.connect_from_view(cluster)
      self.tabs_changed()
      return {"uid": cluster.uid, "name": cluster.name}
    return await self.call(add)

  async def tab_save(self, uid, values, mark, by=""):
    """Save of a tab's SSH settings: it looks again (decision L1.9 of M5) -> {"ok": True, "mark": the settings as they
    are now, "same": nothing of them changed (nobody is told)}, or {"error": why not}; with "changed": True when
    another view saved since the form was opened (mark: ssh_form's): the form stays, nothing is saved. A tab with a
    session takes them at its next login (said in the notice every view gets)"""
    values, why = clean(values)
    if why:
      return {"error": why}
    def save():
      cluster = self.cluster(uid)
      if cluster is None:
        return {"error": GONE}
      if SF.mark(cluster) != mark:
        return {"error": SF.CHANGED_MEANWHILE.format(name=cluster.name), "changed": True}
      errors = SF.errors(values, self.tab_names(cluster))
      if errors:
        return {"error": "; ".join(errors)}
      why = self.app.apply_ssh_settings(cluster, SF.result(values), by=by)
      if why:
        return {"error": why}
      self.tabs_changed()
      return {"ok": True, "mark": SF.mark(cluster), "same": SF.mark(cluster) == mark}
    return await self.call(save)

  async def tab_close_question(self, uid, page=None):
    """✕ of a tab: {"question": (title, message, button): the terminal's question, and who else shows the tab
    (sshform.close_question; page: the asking page's client id, not counted), "name"}, {"refused": why it cannot be
    closed from a browser now: a script has unsaved edits in slurp's terminal in that tab (decision L1.3 of M5)}, or
    {"error": its tab is closed}"""
    def ask():
      cluster = self.cluster(uid)
      if cluster is None:
        return {"error": GONE}
      unsaved = self.app.unsaved_in(cluster)
      if unsaved:
        return {"refused": SF.unsaved_refusal(cluster.name, unsaved), "name": cluster.name}
      return {"question": SF.close_question(cluster.name, **self.app.close_facts(cluster), showing=self.showing(uid, page), web=True),
              "name": cluster.name}
    return await self.call(ask)

  async def tab_close(self, uid, by=""):
    """Close tab: as the terminal's (its loads, shells, SSH session and drive end; every view loses it) -> "" or why
    not (closed already; unsaved edits in slurp's terminal, looked at again)"""
    def close():
      cluster = self.cluster(uid)
      if cluster is None:
        return GONE
      unsaved = self.app.unsaved_in(cluster)
      if unsaved:
        return SF.unsaved_refusal(cluster.name, unsaved)
      self.app.close_cluster(cluster, by=by)
      self.tabs_changed()
      return ""
    return await self.call(close)

  # ---- Reconnect, Disconnect (the connection window)
  async def tab_reconnect(self, uid, by=""):
    """Reconnect: the tab's session ends and it logs in again; the login shows in the browser that asked (its page
    shows it: web/tabs.py's reconnect), in the terminal only once it waits for input (decision L1.7 of M5) -> "" or
    why not"""
    def reconnect():
      cluster = self.cluster(uid)
      if cluster is None or not cluster.destination:
        return GONE if cluster is None else LOCAL_TAB.format(name=cluster.name)
      self.app.reconnect_from_view(cluster, by)
      self.tabs_changed()
      return ""
    return await self.call(reconnect)

  async def tab_disconnect(self, uid, by=""):
    """Disconnect: the tab's session ends, it stays disconnected until Connect or Reconnect -> "" or why not"""
    def disconnect():
      cluster = self.cluster(uid)
      if cluster is None or not cluster.destination:
        return GONE if cluster is None else LOCAL_TAB.format(name=cluster.name)
      if cluster.connection is None:
        return f"{cluster.name} is not connected"
      self.app.disconnect(cluster, by=by, tell=True)
      self.tabs_changed()
      return ""
    return await self.call(disconnect)

  # ---- the connection window (web/connwindow.py)
  def connection(self, uid):
    """(any loop) The tab's last snapshot (the module's docstring), to read only; None: nobody shows its window, or
    its tab is closed"""
    return self.conn_data.get(uid)

  async def connection_shown(self, viewer, uid):
    """A page says that it shows the tab's connection window: its snapshot is built each second from now on, and what
    it asks of the machine slurp runs on (ssh -G, the ssh process's TCP connection) is asked in threads. viewer: (the
    page's client id, a name of the view) -> the snapshot (None: its tab is closed)"""
    def show():
      self.conn_viewers[viewer] = uid
      self.connections_update()
      return self.conn_data.get(uid)
    return await self.call(show)

  async def connection_unshown(self, viewer):
    """The page shows it no more (its dialog closed)"""
    def drop():
      self.conn_viewers.pop(viewer, None)
      self.connections_update()
    await self.call(drop)

  def connections_gone(self):
    """(on Textual's loop) The web UI does not run (any more): no page shows a window"""
    self.conn_viewers, self.conn_data, self.conn_facts = {}, {}, {}

  def connections_update(self, pages=None):
    """(on Textual's loop: each second while the web UI runs, and when a window opens) The snapshots of the tabs whose
    window some page shows, each published (its tab's topic "connection") when it differs. pages: the client ids of
    the pages open now (None: not known): a page that went without saying so shows nothing any more. A window that only
    pages show that are away stays as it is until one is back"""
    try:
      if pages is not None:
        self.conn_viewers = {v: uid for v, uid in self.conn_viewers.items() if v[0] in pages}
      shown = set(self.conn_viewers.values())
      looked_at = {uid for v, uid in self.conn_viewers.items() if v[0] not in self.pages_away}
      for uid in [u for u in self.conn_data if u not in shown]:
        self.conn_data.pop(uid, None)
        self.conn_facts.pop(uid, None)
      for uid in shown:
        if uid not in looked_at and uid in self.conn_data:
          continue
        cluster = self.cluster(uid)
        new = self.connection_snapshot(cluster) if cluster is not None else None
        if uid not in self.conn_data or self.conn_data[uid] != new:
          self.conn_data[uid] = new
          self.app.webui.publish(cluster if cluster is not None else types.SimpleNamespace(uid=uid), "connection", None)
    except Exception:
      log.exception("the web UI: a connection window's snapshot")

  def connection_snapshot(self, cluster):
    """(on Textual's loop) The tab's connection as its window shows it now"""
    facts = self.connection_asks(cluster)
    title, level = CV.title(cluster)
    c = cluster.connection
    rows = CV.rows(cluster, facts["config"], facts["tcp"], self.app.RECONNECT_DELAYS, web=True)
    return {"uid": cluster.uid, "name": cluster.name, "destination": cluster.destination or "", "local": not cluster.destination,
            "state": "local" if not cluster.destination else c.state if c is not None else "new",
            "title": tuple(tuple(p) for p in title), "level": level,
            "rows": tuple((label, None if parts is None else tuple(tuple(p) for p in parts)) for label, parts in rows),
            "buttons": {**CV.buttons(cluster), "settings": bool(cluster.destination)}, "showing": self.showing(cluster.uid)}

  def connection_asks(self, cluster):
    """(on Textual's loop) What a tab's window asks of the machine slurp runs on, as last answered -> {"config": ssh
    -G's (None: not yet), "tcp": the ssh process's TCP connections (None: not yet)}; asked again in a thread when it
    is due: ssh -G once per destination and settings, ss every 2 s while the ssh process runs (as the terminal's
    window)"""
    facts = self.conn_facts.setdefault(cluster.uid, {"config": None, "key": None, "tcp": None, "tcp_at": 0.0, "busy": set()})
    if not cluster.destination:
      return facts
    key = (cluster.destination, tuple(sshsetup.ssh_args(cluster.ssh)))
    if facts["key"] != key and "config" not in facts["busy"]:
      def got_config(config):
        facts["config"], facts["key"] = config or {}, key
      self.connection_ask(facts, "config", lambda: self.look_config(*key), got_config)
    c = cluster.connection
    proc = c.proc if c is not None else None
    if proc is not None and proc.poll() is None and time.monotonic() - facts["tcp_at"] >= 2 and "tcp" not in facts["busy"]:
      facts["tcp_at"] = time.monotonic()
      pid = proc.pid
      def got_tcp(conns):
        facts["tcp"] = conns
      self.connection_ask(facts, "tcp", lambda: self.look_tcp(pid), got_tcp)
    return facts

  def connection_ask(self, facts, what, work, got):
    """work() in a thread, got(its result) on this loop (Textual's); one of a kind at a time per tab"""
    facts["busy"].add(what)
    def done(future):
      facts["busy"].discard(what)
      try:
        got(future.result())
      except Exception as e:
        log.debug(f"the connection window's {what}: {e!r}")
    try:
      asyncio.get_running_loop().run_in_executor(None, work).add_done_callback(done)
    except RuntimeError: # (no loop: slurp is ending)
      facts["busy"].discard(what)

  # (what waits: the fake core of the web tests answers them itself)
  def look_config(self, destination, args):
    return CV.ssh_config(destination, args)

  def look_tcp(self, pid):
    return CV.tcp_connections(CV.process_tree(pid))
