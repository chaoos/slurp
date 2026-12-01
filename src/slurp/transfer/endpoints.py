"""Endpoints: what the user picks as the source or the destination of a transfer.

- This machine: built in, once (id "local"), named as the local tab ("Local"), always connected.
- Cluster tabs: every open tab with an SSH destination is an endpoint (id "tab:<destination>"); its status follows the
  tab's login. They are not stored: a transfer keeps its tab reference (model.tab_ref) to find it, or to open it again.
- Defined endpoints (S3, Globus, SMB, WebDAV): created in the Transfers tab, stored in $XDG_STATE_HOME/slurp/endpoints.json
  without their secrets; the secrets are only in the OS keyring (secrets.py).

Their status is of the moment (not stored): not set up (a secret is missing), not connected, connecting, needs you (a
tab's login waits for input), connected, failed (why), expired (a token), tab not open."""

import json
import os
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, field

from ..state import log
from . import model as M

LOCAL = "local"
KINDS = {"local": "slurp's machine", "tab": "ssh (cluster tab)", "s3": "S3", "globus": "Globus", "smb": "SMB", "webdav": "WebDAV"}
SECRETS = {"s3": ["access_key", "secret_key", "session_token"], "globus": ["refresh_token"], "smb": ["password"],  # (webdav: password or token)
           "webdav": ["password"]}
OPTIONAL_SECRETS = {"session_token"} # (an S3 session token: only for temporary keys)
DEFINED = ("s3", "globus", "smb", "webdav") # (the kinds the user defines)

def tab_id(cluster):
  """The endpoint id of a tab (this machine: local)"""
  return f"tab:{cluster.destination}" if cluster.destination else LOCAL

def ref_id(ref):
  """The endpoint id of a transfer's end ({"endpoint", "tab", …}); one of an older transfer: from its tab"""
  if ref.get("endpoint"):
    return ref["endpoint"]
  tab = ref.get("tab") or {}
  return f"tab:{tab['destination']}" if tab.get("destination") else LOCAL

def is_tab(eid):
  return eid == LOCAL or eid.startswith("tab:")

@dataclass
class EndpointDef:
  """An endpoint the user defined (not a tab, not this machine)"""
  id: str
  name: str
  kind: str
  settings: dict = field(default_factory=dict) # per kind; never a secret
  secrets: list = field(default_factory=list)  # the names of its secrets in the keyring
  created: float = field(default_factory=time.time)

  def where(self):
    """Where it points, in a few words"""
    s = self.settings
    if self.kind == "s3":
      return " · ".join(x for x in (s.get("region", ""), (s.get("bucket", "") + ("/" + s["prefix"].strip("/") if s.get("prefix") else ""))) if x)
    if self.kind == "globus":
      return s.get("collection_name") or s.get("collection", "")
    if self.kind == "smb":
      return f"//{s.get('host', '')}/{s.get('share', '')}" + (f" as {s['user']}" if s.get("user") else "")
    if self.kind == "webdav":
      return s.get("url", "")
    return ""

def store_path():
  return os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "slurp", "endpoints.json")

class InUse(Exception):
  """An endpoint that transfers use cannot be deleted"""
  def __init__(self, names):
    self.names = names
    shown = ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
    super().__init__(f"transfers use it: {shown}")

class EndpointStore:
  """The defined endpoints, and what is linked to tabs (a Globus collection), written atomically"""
  def __init__(self, path=None):
    self.path = path or store_path()
    self.lock = threading.Lock()
    self.defs = []
    self.links = {} # tab id -> {"collection", "collection_name", "tab_path", "collection_path"}
    self.load()

  def load(self):
    try:
      with open(self.path) as f:
        data = json.load(f)
    except FileNotFoundError:
      data = {}
    except (OSError, ValueError) as e:
      log.warning(f"cannot read {self.path}: {e}")
      data = {}
    self.defs = []
    for item in data.get("endpoints", []) if isinstance(data, dict) else []:
      try:
        self.defs.append(EndpointDef(**{k: v for k, v in item.items() if k in EndpointDef.__dataclass_fields__}))
      except TypeError as e:
        log.warning(f"an endpoint in {self.path} cannot be read: {e}")
    self.links = dict(data.get("links") or {}) if isinstance(data, dict) else {}

  def save(self):
    with self.lock:
      data = {"endpoints": [asdict(d) for d in self.defs], "links": self.links}
      try:
        from ..private import make_dirs
        make_dirs(os.path.dirname(self.path)) # (slurp's state directory only for the user)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path), prefix=".endpoints.")
        with os.fdopen(fd, "w") as f:
          json.dump(data, f, indent=1)
        os.replace(tmp, self.path)
      except OSError as e:
        log.warning(f"cannot write {self.path}: {e}")

  def get(self, eid):
    return next((d for d in self.defs if d.id == eid), None)

  def check(self, definition):
    """ValueError (why) if the definition cannot be saved: another endpoint has its name"""
    if any(d.name == definition.name and d.id != definition.id for d in self.defs):
      raise ValueError(f"an endpoint is called {definition.name} already")

  def add(self, definition):
    self.check(definition)
    old = self.get(definition.id)
    if old is not None:
      self.defs[self.defs.index(old)] = definition
    else:
      self.defs.append(definition)
    self.save()

  def remove(self, eid, transfers=()):
    """Delete an endpoint (refused while transfers use it: InUse names them)"""
    users = [t.name for t in transfers if eid in (ref_id(t.source), ref_id(t.dest))]
    if users:
      raise InUse(users)
    d = self.get(eid)
    if d is not None:
      self.defs.remove(d)
      self.save()
    return d

def save_with_secrets(store, definition, keys):
  """Save a defined endpoint with the secrets typed for it ({name: value}: to the keyring only). Checked first (its
  name, the keyring: ValueError or RuntimeError with why, nothing written), then its secrets, then its definition; a
  secret the keyring refuses: those written before it are put back as they were (none of an endpoint that is not saved
  stays in the keyring, none of a saved one is replaced), and nothing is saved. What the keyring has is read first, to
  put it back: a keyring that refuses that read (locked: what it has is not known) is not written to at all.
  -> undo(): its secrets as they were before, for a caller whose own part of the save fails after (the web UI stores
  the definition on the app's loop, after this: a name taken meanwhile)"""
  from . import secrets as S
  store.check(definition)
  if keys:
    ok, why = S.available()
    if not ok:
      raise RuntimeError(why)
  before = {}
  for name in keys:
    before[name], why = S.read(S.user(definition.id, name))
    if why: # (it could not be put back: deleted instead, were it taken for "not there")
      raise RuntimeError(f"the keyring cannot be read: {why}")
  def undo(names=tuple(keys)):
    for name in names:
      try:
        if before[name] is None:
          S.delete(S.user(definition.id, name))
        else:
          S.put(S.user(definition.id, name), before[name])
      except RuntimeError as e:
        log.debug(f"putting back a secret of {definition.name}: {e}")
  written = []
  try:
    for name, value in keys.items():
      written.append(name) # (before it is written: a refusal may come after the keyring took it)
      S.put(S.user(definition.id, name), value)
  except RuntimeError:
    undo(written)
    raise
  try:
    store.add(definition)
  except Exception:
    undo()
    raise
  return undo

# ---- the endpoints of the moment: tabs, this machine, the defined ones, with their status
@dataclass
class Endpoint:
  id: str
  name: str
  kind: str
  where: str = ""
  state: str = "not connected"   # not set up, not connected, connecting, needs you, connected, failed, expired, tab not open
  words: str = ""                # the state in a few words (why it failed, its round trip, …)
  cluster: object = None         # a tab (or this machine's stand-in)
  definition: object = None      # an EndpointDef

  @property
  def connected(self):
    return self.state == "connected"

  @property
  def is_tab(self):
    return self.kind in ("tab", "local")

def this_machine(clusters):
  """This machine: the local tab when one is open, else a stand-in for it (always there)"""
  from ..state import ClusterState
  return next((c for c in clusters if not c.destination), None) or ClusterState("Local", None)

def tab_state(cluster, app=None):
  """(state, words) of a tab, as its overview and its dot say"""
  if cluster is None:
    return "tab not open", "its tab is not open"
  if not cluster.destination:
    return "connected", "slurp's machine"
  c = cluster.connection
  if c is not None and c.ready:
    return "connected", f"{c.latency * 1000:.0f} ms" if c.latency is not None else "connected"
  if c is None or c.state in ("new", "closed") or (c.state == "broken" and not c.wanted):
    return "not connected", "needs login"
  if c.state == "connecting" and app is not None and app.login_visible(cluster):
    return "needs you", "its login waits for you (in its tab)"
  return "connecting", "connecting" if c.state == "connecting" else "reconnecting"

def listing(app, store, statuses=None):
  """All endpoints for the list and the wizard: this machine, the remote tabs, then the defined ones"""
  statuses = statuses or {}
  clusters = app.clusters
  out = [Endpoint(LOCAL, this_machine(clusters).name, "local", "slurp's machine", "connected", "always", cluster=this_machine(clusters))]
  for c in clusters:
    if c.destination:
      state, words = tab_state(c, app)
      out.append(Endpoint(tab_id(c), c.name, "tab", c.destination, state, words, cluster=c))
    if c.destination and store.links.get(tab_id(c), {}).get("collection"):
      out[-1].where += f" · Globus: {store.links[tab_id(c)].get('collection_name') or store.links[tab_id(c)]['collection']}"
  for d in sorted(store.defs, key=lambda d: d.name.lower()):
    state, words = statuses.get(d.id) or kept_state(d)
    out.append(Endpoint(d.id, d.name, d.kind, d.where(), state, words, definition=d))
  return out

def default_state(definition):
  """(state, words) of a defined endpoint not connected yet in this session"""
  if definition.kind in ("s3", "smb", "webdav"):
    from . import rclone as RC, secrets as S
    ok, why = RC.available()
    if not ok:
      return "not set up", why
    have = set(definition.secrets) - set(S.missing(definition))
    missing = [n for n in RC.REQUIRED.get(definition.kind, []) if n not in have]
    if missing:
      return "not set up", f"the keyring has no {' and no '.join(RC.SECRET_WORDS.get(m, m) for m in missing)}: Edit…"
    return "not connected", ""
  if definition.kind == "globus":
    from . import globus as G
    ok, why = G.available()
    if not ok:
      return "not set up", why
    return ("not connected", "") if G.logged_in() else ("not set up", "log in to Globus")
  return "not connected", ""

def kept_state(definition):
  """default_state as the lists and the windows ask for it, every second: it reads the keyring (and looks for rclone),
  so its answer is kept with the definition until slurp writes to the keyring (a save, a Globus login), a Reload, or
  the definition is saved again (a new one)"""
  from . import secrets as S
  return S.kept(vars(definition).setdefault("kept", {}), "state", lambda: default_state(definition))

def secrets_there(definition):
  """{name: is it in the keyring?} of an endpoint's secrets (its window; never a value), kept as kept_state"""
  from . import secrets as S
  def ask():
    ok = S.available()[0]
    return {name: bool(ok and S.get(S.user(definition.id, name))) for name in definition.secrets}
  return S.kept(vars(definition).setdefault("kept", {}), "secrets", ask)

# ---- Globus: the collections of a transfer's ends
def collection_of(store, ref):
  """(collection id, a function: a path of the end -> its path in the collection) of a transfer's end: a Globus
  endpoint, or a tab linked to a collection; (None, None) for an end without one"""
  from . import globus as G
  eid = ref_id(ref)
  d = store.get(eid)
  if d is not None and d.kind == "globus":
    return d.settings.get("collection") or None, lambda p: p
  link = store.links.get(eid) or {}
  if link.get("collection"):
    return link["collection"], lambda p: G.to_collection(link, p)
  return None, None

def is_globus(store, ref):
  """Is the end a Globus endpoint (only Globus can move its data)?"""
  d = store.get(ref_id(ref))
  return d is not None and d.kind == "globus"

def globus_possible(store, source, dest):
  """Can Globus move the data between the ends (both have a collection)?"""
  return collection_of(store, source)[0] is not None and collection_of(store, dest)[0] is not None

RCLONE_KINDS = ("s3", "smb", "webdav") # (the kinds rclone moves the data of)

def is_rclone(store, ref):
  """Is the end an endpoint rclone reaches (S3, SMB, WebDAV)?"""
  d = store.get(ref_id(ref))
  return d is not None and d.kind in RCLONE_KINDS

is_s3 = is_rclone # (its first name)

def rclone_pair(store, source, dest):
  """rclone moves it: an end is an S3, SMB or WebDAV endpoint"""
  return is_rclone(store, source) or is_rclone(store, dest)

def rclone_routes(store, source, dest):
  """The rclone routes of a pair: rclone here (this machine and S3, or S3 and S3), or with a tab: on its cluster
  (first: the data does not pass this machine), or here, reaching the cluster over slurp's SSH (where the cluster has
  no rclone)"""
  if not rclone_pair(store, source, dest):
    return []
  tab = next((ref for ref in (source, dest) if ref_id(ref).startswith("tab:")), None)
  if tab is not None and not (is_rclone(store, source) and is_rclone(store, dest)):
    return ["rclone-cluster", "rclone-here"]
  return ["rclone-here"]

def globus_only(store, source, dest):
  """Only Globus can move it (an end is a Globus endpoint)"""
  return is_globus(store, source) or is_globus(store, dest)

def deleted(eid):
  """The endpoint of an end whose endpoint was deleted"""
  return Endpoint(eid, "(deleted)", "?", "", "failed", "this endpoint was deleted")

def resolve(app, store, ref, statuses=None):
  """The endpoint of a transfer's end; a tab that is not open: one in the state "tab not open" (with its name)"""
  eid = ref_id(ref)
  if eid == LOCAL:
    m = this_machine(app.clusters)
    return Endpoint(LOCAL, m.name, "local", "slurp's machine", "connected", "always", cluster=m)
  if eid.startswith("tab:"):
    cluster = M.find_tab(app.clusters, ref.get("tab") or {"destination": eid[4:]})
    state, words = tab_state(cluster, app)
    name = cluster.name if cluster is not None else M.tab_name(ref.get("tab") or {"destination": eid[4:]})
    return Endpoint(eid, name, "tab", eid[4:], state, words, cluster=cluster)
  d = store.get(eid)
  if d is None:
    return deleted(eid)
  state, words = (statuses or {}).get(eid) or kept_state(d)
  return Endpoint(d.id, d.name, d.kind, d.where(), state, words, definition=d)

def ref_of(endpoint, **more):
  """A transfer's end for an endpoint (a tab: with its tab reference, to find it again)"""
  ref = {"endpoint": endpoint.id, "name": endpoint.name, **more}
  if endpoint.kind == "tab" and endpoint.cluster is not None:
    ref["tab"] = M.tab_ref(endpoint.cluster)
  elif endpoint.kind == "local":
    ref["tab"] = {"destination": None, "name": endpoint.name}
  return ref
