"""The app's side of the web UI, for the endpoints (the Endpoints subtab, an endpoint's window, its forms, the Globus
login): commands of WebCore (ui/webui.py), each an async method that runs its work on Textual's loop through
self.call(...) where it changes the app's shared state. What the pages read of the endpoints is in the transfers'
snapshot (webcore_transfers.py: "endpoints", "kinds"); what an endpoint's window and the forms show besides it
(the keyring, the Globus login, rclone's version, what a server says of itself) is asked here, in threads: the keyring
may wait for its user, rclone is a process, Globus and a server are the network. Neither loop waits for them.

What was read from the keyring is kept (transfer/secrets.py: kept): a command that connects or tests an endpoint calls
secrets.forget() first, on Textual's loop, as the terminal's connect_endpoint and test_endpoint do; a window or a form
that opens: panel.need_endpoints(who) of its page (web/transfers.py: it reads again).

SECRETS. What is typed in a page's form (S3 keys, a password, a token, the code of the Globus login) comes here as an
argument, goes to the keyring of the machine slurp runs on (or, for a form's Test, into rclone's environment) and
nowhere else: not into the snapshot, not into what a command returns or tells, not into the log (a refusal names the
field, never its value; an error of rclone or Globus is said in their own words: rclone.said, globus.why; any other
error by its kind only). What the keyring has never leaves the app: a form's Test adds it here to what was typed, the
pages only hear whether it is there. A password written into a URL is masked in everything that goes back
(endpointview.without_password); the forms refuse such a URL."""

import asyncio
import logging
import secrets as tokens

from .. import endpointview as EV
from ..transfer import endpoints as E, globus as G, rclone as RC, secrets as S
from .webcore_transfers import ForBrowsers

log = logging.getLogger("slurp")

LOGINS_KEPT = 8 # Globus logins begun and not finished (each: its page's dialog): the oldest goes
LONGEST = 2000  # characters of a field of a form
NOT_TEXT = "a field of the form is not a line of text"
LOGIN_GONE = "this login is no longer there (slurp was restarted, or too many were begun): Cancel, and log in again"


def text_refusal(*values):
  """Why what a page sent as the fields of a form is not taken ("": it is): each a line of text, not endless"""
  for value in values:
    if not isinstance(value, str) or len(value) > LONGEST or any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
      return NOT_TEXT
  return ""

def fields_of(values, known):
  """The fields of a form as a page sent them: only those the form has, each as text -> ({key: text}, why not)"""
  if not isinstance(values, dict):
    return {}, NOT_TEXT
  out = {key: values.get(key) or "" for key in known}
  return out, text_refusal(*out.values())


class Unsaved:
  """The endpoints' store, for the part of a save that runs in a thread (endpoints.save_with_secrets: checked first,
  then the secrets to the keyring): its definition is added after, on Textual's loop"""
  def __init__(self, store):
    self.store = store

  def check(self, definition):
    self.store.check(definition)

  def add(self, definition):
    pass


class EndpointCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""
  endpoint_logins = None # a handle -> the Globus login a page began (globus.Login: its verifier stays here)
  endpoint_saving = None # one save at a time (a name is checked, then the keys are written, then it is stored)

  # ---- what the app is asked (overridden where there is no app: tests/web/fake_endpoints.py)
  def disconnect_tab(self, cluster, by=""):
    from .. import connview as CV
    self.app.disconnect(cluster)
    self.app.tab_told(cluster, CV.disconnect_notice(cluster.name, by), by) # (a browser's Disconnect: the views showing the tab are told who did it)

  def cloudflare_links(self):
    """(on Textual's loop) The ids of the web links that go through Cloudflare"""
    return {link.id for link in self.app.web_links() if link.cloudflare}

  # ---- the endpoints as they are now
  def tab_of(self, eid):
    """The tab of an endpoint's id (None: none, or closed)"""
    return next((c for c in list(self.app.clusters) if E.tab_id(c) == eid), None) if E.is_tab(eid) else None

  def find_endpoint(self, eid):
    """(it only reads; a defined one's state may ask the keyring: in a thread) The endpoint as it is now; None: it is
    gone (deleted, its tab closed)"""
    m = self.app.transfers
    if E.is_tab(eid):
      if eid != E.LOCAL and self.tab_of(eid) is None:
        return None
    elif m.endpoint_store.get(eid) is None:
      return None
    return E.resolve(ForBrowsers(self), m.endpoint_store, {"endpoint": eid}, m.endpoint_status)

  @staticmethod
  def globus_facts():
    """(in a thread: the keyring, the config) Can Globus be used here, is there a login, what it has consent for"""
    ok, why = G.available()
    logged = bool(ok and G.logged_in())
    return {"ok": ok, "why": why, "logged_in": logged, "consented": tuple(G.consented()), "client": bool(G.client_id())}

  async def endpoint_facts(self):
    """What an endpoint's window and the forms show besides the snapshot -> {"keyring": why it cannot be used ("": it
    can), "globus": {"ok", "why", "logged_in", "consented": the collections the login has consent for, "client": is
    there a client id}}"""
    return await asyncio.to_thread(lambda: {"keyring": S.available()[1], "globus": self.globus_facts()})

  async def rclone_version(self):
    """rclone's version on the machine slurp runs on -> (major, minor, patch); (): none there"""
    return tuple(await asyncio.to_thread(RC.version) or ())

  async def endpoint_probe(self, eid):
    """What the server of a defined endpoint says of itself (its software, protocol, space; it asks the server, with
    the endpoint's secrets from the keyring) -> ((label, value), …); None: the endpoint is gone"""
    d = await self.call(self.app.transfers.endpoint_store.get, eid)
    if d is None:
      return None
    def ask():
      from ..transfer import probe
      try:
        return probe.server_info(d)
      except Exception as err:
        return EV.not_asked(type(err).__name__)
    return tuple((str(label), EV.without_password(str(value))) for label, value in await asyncio.to_thread(ask))

  async def endpoint_site_globus(self, eid):
    """What the site's rule pack names for Globus, for the link of a tab (its endpoint's id) -> text ("": nothing)"""
    def named():
      from ..transfer.manager import site_of
      cluster = self.tab_of(eid)
      return str(site_of(cluster).get("globus") or "") if cluster is not None else ""
    return await self.call(named)

  async def link_is_cloudflare(self, link):
    """Does the web link of that id (the one a page came through: WebServer.pages) go through Cloudflare? What is
    typed in such a page passes Cloudflare's servers, which end the HTTPS: a form that takes a secret says so"""
    return bool(link) and await self.call(lambda: link in self.cloudflare_links())

  # ---- Connect, Test, Disconnect
  async def endpoint_connect(self, eid, tell, quiet=True, logged_in_now=False):
    """Connect (Log in) of an endpoint: what the keyring has is read again, then (endpointview.connect_step) its test
    starts (its end is told: tell(message, severity, title, seconds); quiet: only when it does not connect), or the
    page is to show something first -> ("test", kind): started; ("edit", kind): its form (its secrets are missing);
    ("login", collections, why): the Globus login, then again (logged_in_now: after it: the test, also of one whose
    login had expired); ("say", …): told (also: it was deleted, the card of a transfer that still names it); ("tab",
    uid): a tab: its own login, in its tab; None: its tab is gone"""
    await self.call(S.forget)
    def look():
      e = self.find_endpoint(eid)
      if e is None:
        return None, None
      if e.is_tab:
        return e, ("tab", self.uid_of(e.cluster) if e.cluster is not None else None)
      return e, EV.connect_step(EV.data_of(e), e.definition.settings, self.globus_facts() if e.kind == "globus" else None, logged_in_now)
    e, step = await asyncio.to_thread(look)
    if e is None:
      if E.is_tab(eid):
        return None
      step = EV.connect_step(EV.data_of(E.deleted(eid))) # (deleted: said, as the terminal says it)
    if step[0] == "say":
      tell(*step[1:])
    elif step[0] == "test":
      def start():
        now = self.find_endpoint(eid)
        if now is None or now.definition is None:
          return False
        def tested(state, words):
          note = EV.tested_note(now.name, state, EV.without_password(words), quiet)
          if note is not None:
            tell(*note)
        m = self.app.transfers
        if quiet and (m.endpoint_status.get(now.id) or ("",))[0] == "connecting":
          # (a test of it is under way: a transfer's view shown tests an endpoint that was just saved by itself, before
          # the form's own test after Save comes here: not a second rclone or Globus round at once; its state shows)
          return True
        (m.test_s3 if step[1] == "rclone" else m.test_globus)(now, tested)
        return True
      if not await self.call(start):
        return None
    return step

  async def endpoint_test(self, eid, tell):
    """Test: a tab or this machine says how it is; another one: as Connect, its result told either way -> as
    endpoint_connect (a tab: ("say", …))"""
    if E.is_tab(eid):
      await self.call(S.forget)
      e = await self.call(self.find_endpoint, eid)
      if e is None:
        return None
      note = EV.tab_test(EV.data_of(e))
      tell(*note)
      return ("say", *note)
    return await self.endpoint_connect(eid, tell, quiet=False)

  async def endpoint_disconnect(self, eid, window=False, by=""):
    """Disconnect: a tab: its session ends, it stays disconnected until Connect (by: the web link the page came
    through: the views showing the tab are told who did it); a defined one: not connected until it is used or tested
    again (window: from its window: a line in its course) -> whether anything was disconnected"""
    def off():
      m = self.app.transfers
      if E.is_tab(eid):
        cluster = self.tab_of(eid)
        if cluster is None or not cluster.destination or cluster.connection is None:
          return False
        self.disconnect_tab(cluster, by or "")
        self.transfers_changed(None)
        return True
      if m.endpoint_store.get(eid) is None or (m.endpoint_status.get(eid) or ("",))[0] != "connected":
        return False
      m.endpoint_status[eid] = ("not connected", "")
      if window:
        m.endpoint_event(eid, EV.DISCONNECTED, "not connected")
      m.changed(None, save=False) # (every view hears of it)
      return True
    return await self.call(off)

  # ---- the forms: Test, Save
  def saving(self):
    if self.endpoint_saving is None:
      self.endpoint_saving = asyncio.Lock()
    return self.endpoint_saving

  @staticmethod
  def rclone_fields(kind, values, keys):
    """A form's fields as a page sent them -> (its settings, the secrets typed, why they are not taken)"""
    if kind not in EV.FIELDS:
      return None, None, f"endpoints of the kind {kind} are not there yet"
    values, why = fields_of(values, [f[0] for f in EV.FIELDS[kind]])
    keys, why_keys = fields_of(keys, [f[0] for f in EV.SECRET_FIELDS[kind]])
    s = EV.rclone_settings(kind, values) if not why else {}
    return s, EV.typed_keys(kind, keys) if not why_keys else {}, why or why_keys or EV.userinfo_refusal(kind, s)

  async def endpoint_form_test(self, kind, values, keys, eid=None, write=False):
    """Test of an S3, SMB or WebDAV endpoint's form: the settings as they are in the form (values: {key: text}), with
    the secrets typed (keys: {name: value}) and, of the endpoint edited (eid), those the keyring has: added here, they
    do not go to the page. write: also a marker written and deleted. Nothing of the app changes
    -> (True, what it lists), (False, why not), (None, what is missing first)"""
    s, typed, why = self.rclone_fields(kind, values, keys)
    if why:
      return None, why
    old = await self.call(self.app.transfers.endpoint_store.get, eid) if eid else None
    def test():
      have = {name: S.get(S.user(old.id, name)) for name in old.secrets} if old is not None and old.kind == kind else {}
      have.update(typed)
      have = {name: value for name, value in have.items() if value}
      refused = EV.test_refusal(kind, s, have)
      if refused:
        return None, refused
      try:
        ok, words = EV.rclone_test(kind, s, have, bool(write))
      except Exception as err: # (not rclone's own words: its kind only, whatever it holds)
        return False, f"the test failed ({type(err).__name__})"
      return ok, EV.without_password(words)
    return await asyncio.to_thread(test)

  async def endpoint_save(self, kind, name, values, keys, eid=None):
    """Save of an S3, SMB or WebDAV endpoint's form (eid None: Add): checked here again, as the form checks it (its
    name, what is required, the secrets it needs: typed, or in the keyring), then its secrets to the keyring of the
    machine slurp runs on, then its definition into the store (endpoints.save_with_secrets: a secret the keyring
    refuses: those written before it are put back, nothing is saved). One edited that was deleted meanwhile is not
    put back; a save refused at the store (its name taken, or it was deleted, while its keys were written): its keys
    as they were before -> (its id, "") or (None, why not: the form stays open and says it)"""
    s, typed, why = self.rclone_fields(kind, values, keys)
    why = why or text_refusal(name)
    if why:
      return None, why
    async with self.saving():
      store = self.app.transfers.endpoint_store
      old = await self.call(store.get, eid) if eid else None
      if eid and (old is None or old.kind != kind):
        return None, EV.GONE
      defs = await self.call(list, store.defs)
      def keep():
        have = set(old.secrets) - set(S.missing(old)) if old is not None else set()
        d, refused = EV.rclone_draft(kind, name, s, typed, old, defs, have, S.available())
        if refused:
          return None, refused[0], None
        try:
          undo = E.save_with_secrets(Unsaved(store), d, typed)
        except (ValueError, RuntimeError) as e: # (their words name no value: the keyring's refusal says its kind)
          return None, str(e), None
        return d, "", undo
      d, why, undo = await asyncio.to_thread(keep)
      if d is None:
        return None, why
      def store_it():
        m = self.app.transfers
        if eid and m.endpoint_store.get(eid) is None:
          return EV.GONE
        return EV.save_globus(m, d) # (its definition; its state of this session forgotten, the views told)
      why = await self.call(store_it)
      if why: # (its name taken, or it was deleted, while its keys were written)
        if why == EV.GONE: # (none of an endpoint that is not there stays in the keyring)
          await asyncio.to_thread(lambda: [S.delete(S.user(d.id, key)) for key in typed])
        else: # (none of one that is there is replaced, none of one that is not added stays: each as it was before)
          await asyncio.to_thread(undo)
        return None, why
      return d.id, ""

  @staticmethod
  def globus_fields(settings, tab=False):
    """A Globus form's settings as a page sent them -> (the settings, why they are not taken)"""
    if not isinstance(settings, dict):
      return None, NOT_TEXT
    c = {"id": settings.get("collection") or "", "name": settings.get("collection_name") or "", "needs_consent": bool(settings.get("needs_consent"))}
    paths = {key: settings.get(key) or "" for key in (("tab_path", "collection_path") if tab else ("path",))}
    why = text_refusal(c["id"], c["name"], *paths.values())
    return (None, why) if why else (EV.globus_settings({**c, "id": c["id"].strip()}, paths, tab), "")

  async def endpoint_save_globus(self, name, settings, eid=None):
    """Save of a Globus endpoint's form (eid None: Add): its name and its collection, checked here again; it has no
    secrets of its own (the one Globus login) -> (its id, "") or (None, why not)"""
    s, why = self.globus_fields(settings)
    why = why or text_refusal(name)
    if why:
      return None, why
    def save():
      m = self.app.transfers
      old = m.endpoint_store.get(eid) if eid else None
      if eid and (old is None or old.kind != "globus"):
        return None, EV.GONE
      d, refused = EV.globus_draft(name, s, old, m.endpoint_store.defs)
      if refused:
        return None, refused[0]
      why = EV.save_globus(m, d)
      return (None, why) if why else (d.id, "")
    async with self.saving():
      return await self.call(save)

  async def endpoint_link(self, eid, link, tell):
    """The link of a tab (its endpoint's id) to a Globus collection, set (link: the form's settings) or removed
    (None): said (tell) -> "" or why not"""
    s = None
    if link is not None:
      s, why = self.globus_fields(link, tab=True)
      if why or not s["collection"]:
        return why or EV.CHOOSE_TO_SAVE
    def set_it():
      cluster = self.tab_of(eid)
      if cluster is None or not cluster.destination:
        return EV.not_open(eid[4:] if eid.startswith("tab:") else eid)
      EV.set_link(self.app.transfers, eid, s)
      tell(EV.linked_words(cluster.name, s), "information", EV.TITLE, 5)
      return ""
    return await self.call(set_it)

  async def endpoint_delete(self, eid, tell):
    """Delete (its question is the page's: endpointview.delete_question): out of the store, its secrets out of the
    keyring -> True: it is gone (also: was gone before); False: not now (transfers use it: told, they are named)"""
    def remove():
      m = self.app.transfers
      d = m.endpoint_store.get(eid)
      if d is None:
        return True, None
      gone, why = EV.remove(m, eid)
      if why:
        tell(EV.in_use_words(d.name, why), "warning", EV.TITLE, 10)
        return False, None
      return True, gone
    ok, d = await self.call(remove)
    if d is not None:
      await asyncio.to_thread(EV.delete_keys, d)
    return ok

  # ---- Globus: the login (its page in the browser, the code it shows pasted back), its collections
  async def globus_client(self):
    """The client id of the Globus app slurp logs in as ("": none yet: the login asks for one first)"""
    return await asyncio.to_thread(G.client_id)

  async def globus_set_client(self, value):
    """The Client UUID of the Globus app, pasted: kept in slurp's config, for every view -> "" or why it is not one"""
    cid = G.collection_id(value) if isinstance(value, str) and len(value) <= LONGEST else ""
    if not cid:
      return EV.CLIENT_REFUSAL
    await asyncio.to_thread(G.set_client_id, cid)
    return ""

  async def globus_login_start(self, collections=()):
    """A Globus login begins (with the consent to these collections): -> {"login": its handle (for
    globus_login_finish), "url": Globus's login page, to open in the browser, "consents": for how many collections}, or
    {"client": ""}: no client id yet (globus_set_client first), or {"error": why}. The login itself (its verifier)
    stays in the app; its URL holds no secret"""
    wanted = [c for c in collections if isinstance(c, str) and not text_refusal(c)]
    def begin():
      if not G.client_id():
        return {"client": ""}
      try:
        return G.Login(wanted)
      except G.GlobusError as e:
        return {"error": e.words}
      except Exception as e:
        return {"error": f"the Globus login cannot begin ({type(e).__name__})"}
    login = await asyncio.to_thread(begin)
    if isinstance(login, dict):
      return login
    logins = self.endpoint_logins = self.endpoint_logins if self.endpoint_logins is not None else {}
    handle = tokens.token_hex(8)
    logins[handle] = login
    for old in list(logins)[:-LOGINS_KEPT]:
      del logins[old]
    return {"login": handle, "url": login.url(), "consents": len(login.collections)}

  async def globus_login_finish(self, handle, code):
    """The code Globus showed after the login, pasted: exchanged at Globus, the login (a refresh token) to the keyring
    of the machine slurp runs on; every view hears that there is a login -> "" (logged in) or why not"""
    login = (self.endpoint_logins or {}).get(handle)
    if login is None:
      return LOGIN_GONE
    code = code.strip() if isinstance(code, str) and len(code) <= LONGEST else ""
    if not code:
      return EV.NO_CODE
    _, why = await asyncio.to_thread(EV.attempt(lambda: login.finish(code)))
    if why:
      return EV.without_password(why)
    self.endpoint_logins.pop(handle, None)
    await self.call(lambda: self.app.transfers.changed(None, save=False))
    return ""

  async def globus_login_drop(self, handle):
    """A login begun is given up (its dialog closed)"""
    (self.endpoint_logins or {}).pop(handle, None)

  async def globus_logout(self):
    """The Globus login forgotten (revoked at Globus where it can be, out of the keyring, its consents with it); every
    view hears of it. (The terminal has no control for it, nor has the web UI: for whoever adds one to both)"""
    await asyncio.to_thread(G.logout)
    await self.call(lambda: self.app.transfers.changed(None, save=False))

  async def globus_search(self, text):
    """Collections that match a text at Globus (its id: that one) -> ((their rows' data: {"id", "name", "type",
    "owner", "needs_consent"}), "") or (None, why not)"""
    if text_refusal(text) or not text.strip():
      return None, NOT_TEXT
    found, why = await asyncio.to_thread(EV.attempt(lambda: G.search(G.client(), text.strip())))
    if why:
      return None, why
    return tuple({"id": c["id"], "name": c["name"], "type": c.get("type", ""), "owner": c.get("owner", ""),
                  "needs_consent": bool(c.get("needs_consent"))} for c in found), ""

  async def globus_test(self, settings, tab=False):
    """Test of a Globus form: the collection as Globus names it, its folder listed -> ({"name", "needs_consent"}, how
    many entries, "") or (None, 0, why not)"""
    s, why = self.globus_fields(settings, tab)
    if why or not s["collection"]:
      return None, 0, why or EV.CHOOSE_FIRST
    found, why = await asyncio.to_thread(EV.attempt(lambda: EV.globus_test(s)))
    if why:
      return None, 0, why
    info, n = found
    return {"name": info["name"], "needs_consent": bool(info["needs_consent"])}, n, ""
