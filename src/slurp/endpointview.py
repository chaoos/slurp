"""The endpoints as data, for both frontends (the TUI: EndpointsScreen and NewEndpointScreen in
ui/screens/transfers.py, ui/screens/endpoint.py, rclone_form.py and globus.py; the web UI: web/endpoints.py and
web/endpoint_forms.py): their list, an endpoint's window, the forms of the kinds and the Globus login, what their
actions ask and refuse. An endpoint's state with its mark is in transferview.py (the transfers show it too). No
Textual, no Rich."""

import re
import time
from datetime import datetime

from . import transferview as TV
from .transfer import endpoints as E, globus as G, model as M, rclone as RC, secrets as S


# ---- what of an endpoint goes to a browser (the foundation's part of this module: the app's snapshot is made with
# it, ui/webcore_transfers.py; the list, the window and the forms follow below)
USERINFO = re.compile(r"(\b[A-Za-z][A-Za-z0-9+.-]*://[^/?#@\s:]*:)[^/?#\s]*@") # (scheme://user:password@, to the last @ before the path)

def without_password(text):
  """A text with the password of a URL's user part masked (https://me:secret@host/dav -> https://me:***@host/dav),
  in every URL in it: an address, a setting or a message that goes to a browser carries none"""
  return USERINFO.sub(r"\1***@", text) if isinstance(text, str) else text

def has_userinfo(url):
  """Does a URL name a user or a password before its host (https://me:secret@host, https://me@host)? The web UI's
  forms refuse such a URL: the user and the password have their own fields, and the password goes to the keyring"""
  return bool(re.match(r"\s*[A-Za-z][A-Za-z0-9+.-]*://[^/?#]*@", url or ""))

def public(value):
  """Settings (or any plain data of an endpoint) as they go to a browser: each text without_password, a copy"""
  if isinstance(value, dict):
    return {key: public(v) for key, v in value.items()}
  if isinstance(value, (list, tuple)):
    return type(value)(public(v) for v in value)
  return without_password(value)


# ---- the list (the Endpoints subtab). An endpoint of the moment is plain data here: {"id", "name", "kind", "where",
# "state", "words", "connected", "is_tab"} (data_of; the web UI's snapshot has these keys, and more)
TITLE = "Endpoints" # (the title of what the list says)
COLUMNS = [("name", "Name"), ("kind", "Kind"), ("where", "Where"), ("state", "Status"), ("used", "Used by")]
# where a text names a key of the terminal (the web UI names its control, or drops it: web/endpoints.py)
HINTS = {"open": "Enter: its window · ", "untested": " (Test, t)"}
TIPS = {"reload": "test the S3 and Globus endpoints again", "connect": "log in to it", "test": "does it answer?",
        "edit": "its settings (a cluster tab: its SSH settings)", "edit_window": "its settings and secrets",
        "globus": "a cluster tab: the Globus collection of its site, so that Globus can move its data",
        "copy": "where it is: s3://…, //server/share, the URL, the collection"}

def data_of(e):
  """An endpoint of the moment (transfer/endpoints.py: Endpoint) as plain data"""
  return {"id": e.id, "name": e.name, "kind": e.kind, "where": e.where, "state": e.state, "words": e.words,
          "connected": e.connected, "is_tab": e.is_tab}

def kind_word(kind):
  return E.KINDS.get(kind, kind)

def state_parts(e):
  return TV.endpoint_state_parts(e["state"], e["words"])

def used_text(n):
  return f"{n} transfer{'s' if n != 1 else ''}" if n else ""

def list_row(e, n):
  """A row of the list: its cells by the columns' keys (name, state: parts), n: how many transfers use it"""
  return {"id": e["id"], "name": [(e["name"], "bold")], "kind": kind_word(e["kind"]), "where": e["where"],
          "state": state_parts(e), "used": used_text(n)}

def note_parts(e, users=(), hint=HINTS["open"]):
  """The note under the list, of the endpoint chosen (None: nothing): what it is, and the transfers that use it (their
  names)"""
  if e is None:
    return []
  out = [(hint, "dim")] if hint else []
  out += [(e["name"], "bold"), (f" · {kind_word(e['kind'])}", ""), (f" · {e['where']}" if e["where"] else "", ""), (" · ", ""),
          *state_parts(e)]
  if users:
    out.append(("\nused by: " + ", ".join(users[:8]) + (" …" if len(users) > 8 else ""), "dim"))
  return out

def actions(e):
  """What the bar offers for the endpoint chosen: {"connect", "disconnect", "test", "edit", "delete": can it be
  clicked, "globus": is Globus link… shown (a cluster tab)}; None (no endpoints): nothing"""
  if e is None:
    return {"connect": False, "disconnect": False, "test": False, "edit": False, "delete": False, "globus": False}
  local = e["kind"] == "local"
  return {"connect": not (e["connected"] or local), "disconnect": e["connected"] and not local, "test": True,
          "edit": not local, "delete": not e["is_tab"], "globus": e["kind"] == "tab"}

def stated(e):
  return f"{e['name']}: {e['state']}" + (f" ({e['words']})" if e["words"] else "")

def tab_test(e):
  """Test of a tab or of this machine says how it is -> (message, severity, title, seconds)"""
  return stated(e), "information", TITLE, 5

def not_open(name):
  return f"{name}: its tab is closed"

NOTHING_TO_SET = "the machine slurp runs on has nothing to set"
TABS_STAY = "the machine slurp runs on and the cluster tabs are endpoints as long as they are open: close a tab to remove it"

def in_use_words(name, why):
  return f"{name} cannot be deleted: {why}"

def in_use(name, users):
  return in_use_words(name, E.InUse(list(users)))

def delete_refusal(e, users=()):
  """Why the endpoint cannot be deleted -> (message, severity, title, seconds), or None: it can (after the question)"""
  if e["is_tab"]:
    return TABS_STAY, "warning", TITLE, None
  if users:
    return in_use(e["name"], users), "warning", TITLE, 10
  return None

def delete_question(name):
  return "Delete the endpoint?", f"{name}: its settings and its secrets in the keyring go away.", "Delete"

# ---- New endpoint…: which kind
NEW_TITLE = "New endpoint"
NEW_KINDS = [("ssh", "SSH: a cluster (it opens as a tab)"), ("s3", "S3 or S3-compatible storage"), ("globus", "Globus collection"),
             ("smb", "SMB share (Windows, Samba)"), ("webdav", "WebDAV (Nextcloud, ownCloud, SharePoint, …)")]
NEW_NOTE = "The machine slurp runs on and the cluster tabs are endpoints already."

def kind_choices(available):
  """The kinds New endpoint… offers: [(kind, its words, with why it cannot be made here, that why or "")];
  available: {kind: "" (it can) or why not}, a kind it does not name: not here yet"""
  out = []
  for kind, words in NEW_KINDS:
    why = available.get(kind, "not here yet")
    out.append((kind, words + (f"  ({why})" if why else ""), why))
  return out

# ---- an endpoint's window (one that is no tab): its parts as rows [(label, parts)]; a part that only says something:
# one row without a label (None)
WINDOW_PARTS = (("settings", "Settings"), ("server", "Server"), ("connection", "Connection"), ("used", "Used by"),
                ("course", "Course of its tests"))
# (the settings of a kind, as its form names them; the others: their names)
LABELS = {
  "s3": [("provider", "Provider"), ("endpoint", "Endpoint URL"), ("region", "Region"), ("bucket", "Bucket"), ("path", "Its folder")],
  "smb": [("host", "Server"), ("port", "Port"), ("share", "Share"), ("user", "User"), ("domain", "Domain"), ("path", "Its folder")],
  "webdav": [("url", "URL"), ("vendor", "Vendor"), ("user", "User"), ("path", "Its folder")],
  "globus": [("collection_name", "Collection"), ("collection", "Its id"), ("path", "Its folder")],
}
SECRET_LABELS = {"access_key": "access key", "secret_key": "secret key", "session_token": "session token", "password": "password",
                 "bearer_token": "token", "refresh_token": "Globus login"}
LEVELS = {"connected": "good", "connecting": "warn", "needs you": "warn", "not connected": "warn"} # (the others: bad)
STYLES = {"good": "green", "warn": "yellow", "bad": "red"}
DISCONNECTED = "disconnected (tested again when used)" # (a line of its course)

def level_of(state):
  return LEVELS.get(state, "bad")

def address_of(d):
  """Where it is, to copy: s3://bucket/…, //server/share/…, the URL; a Globus collection: its id and folder"""
  if d.kind in RC.KINDS:
    return RC.address(d, d.settings.get("path") or "/")
  if d.kind == "globus":
    return f"globus:{d.settings.get('collection', '')}{d.settings.get('path') or '/~/'}"
  return ""

def definition_of(data):
  """An endpoint's definition out of plain data (the web UI's snapshot: {"id", "name", "kind", "settings", "secrets":
  names, "created"}) -> an EndpointDef"""
  return E.EndpointDef(data["id"], data["name"], data["kind"], dict(data["settings"]), list(data["secrets"]), data.get("created", 0))

def window_title(e):
  """The window's title -> (parts, its level: good, warn, bad)"""
  level = level_of(e["state"])
  return [(f"Endpoint {e['name']} · {kind_word(e['kind'])}" + (f" · {e['where']}" if e["where"] else ""), ""),
          (f" · ● {e['state']}", STYLES[level])], level

def settings_rows(d, found):
  """Its kind, its address, its settings; its secrets: only whether the keyring has each (found: {name: bool}), never
  a value"""
  rows = [("Kind", [(kind_word(d.kind), "")])]
  address = address_of(d)
  if address:
    rows.append(("Address", [(address, "")]))
  known = LABELS.get(d.kind, [])
  for key, label in known + [(k, k) for k in d.settings if k not in dict(known) and k not in ("needs_consent",)]:
    value = d.settings.get(key)
    if value not in (None, ""):
      rows.append((label, [(str(value), "")]))
  if d.kind == "globus" and d.settings.get("needs_consent"):
    rows.append(("Consent", [("its data needs your consent (asked at the Globus login)", "")]))
  if d.secrets:
    have = []
    for i, name in enumerate(d.secrets):
      there = found.get(name, False)
      have.append((("" if not i else ", ") + SECRET_LABELS.get(name, name) + " ", ""))
      have.append(("✓" if there else "✗ missing", "green" if there else "red"))
    have.append((" (in the keyring)", "dim"))
    rows.append(("Secrets", have))
  return rows

def server_rows(server):
  """What its server says of itself (server: [(label, value)]; None: being asked)"""
  if server is None:
    return [(None, [("asking it …", "yellow")])]
  if not server:
    return [(None, [("it says nothing of itself", "dim")])]
  return [(label, [(str(value), "")]) for label, value in server]

def not_asked(error):
  return [("Server", f"not asked: {error}")]

def connection_rows(e, d, tested, rclone=None, keyring="", globus=None, now=None, hint=HINTS["untested"]):
  """Its state, its last test (tested: (when, seconds) or None), what reaches it: rclone (its version here: a tuple;
  None: being asked, (): none here) and the keyring (why it cannot be used, "": it can), or Globus (globus: {"ok",
  "why", "logged_in", "consented": ids}; None: not asked yet)"""
  rows = [("State", state_parts(e))]
  if tested:
    when, took = tested
    ago = int((time.time() if now is None else now) - when) // 60
    rows.append(("Last test", [(f"{datetime.fromtimestamp(when):%H:%M:%S} ({ago} min ago), took {took:.1f} s", "")]))
  else:
    rows.append(("Last test", [(f"not tested in this session yet{hint}", "dim")]))
  if e["kind"] in RC.KINDS:
    rows.append(("Reached by", [("rclone on the machine slurp runs on (asking for its version …)", "yellow")] if rclone is None else
                 [(f"rclone {'.'.join(map(str, rclone))} on the machine slurp runs on", "")] if rclone else [("rclone: not installed on the machine slurp runs on", "red")]))
    rows.append(("", [(f"as the remote {RC.remote_name(e['id'])}: its settings and secrets in rclone's environment, no config file, "
                       "nothing on a command line", "dim")]))
    rows.append(("Keyring", [(keyring or "available", "")]))
  elif e["kind"] == "globus" and globus is not None:
    ok = globus["ok"]
    rows.append(("Reached by", [("Globus (its service moves the data; slurp only asks it)", "")] if ok else [(globus["why"], "red")]))
    rows.append(("Globus login", [("logged in", "green")] if ok and globus["logged_in"] else [("not logged in (Test logs in)", "yellow")]))
    cid = d.settings.get("collection")
    if cid and ok and globus["logged_in"] and d.settings.get("needs_consent"):
      rows.append(("Consent", [("given", "")] if cid in globus["consented"] else [("not given yet: Test logs in again, with it", "yellow")]))
  return rows

def used_rows(eid, transfers):
  """The transfers that use it: from it or to it, and their state"""
  users = [t for t in transfers if eid in (E.ref_id(t.source), E.ref_id(t.dest))]
  if not users:
    return [(None, [("no transfer uses it", "dim")])]
  return [(t.name, [(("from it" if E.ref_id(t.source) == eid else "to it") + " · ", ""), (M.STATES.get(t.state, t.state), "")]) for t in users]

def course_rows(events):
  """The course of its tests (events: [(time, text, state)]): the last 30, each [(its time, parts)]"""
  if not events:
    return [(None, [("no tests yet in this session", "dim")])]
  return [(f"{datetime.fromtimestamp(when):%H:%M:%S}", [(text, STYLES[level_of(state)] if state != "connecting" else "")])
          for when, text, state in list(events)[-30:]]

# ---- the form of an S3, SMB or WebDAV endpoint
# per kind: its settings (key, label, placeholder or a list to choose from, required) and its secrets (key, label, required)
FIELDS = {
  "s3": [("provider", "Provider", RC.PROVIDERS, False), ("endpoint", "Endpoint URL", "https://… (empty: AWS)", False),
         ("region", "Region", "e.g. eu-central-1 (may be empty for others than AWS)", False), ("bucket", "Bucket", "its name", True),
         ("path", "Its folder", "where Browse… starts, e.g. /runs (empty: the bucket's root)", False)],
  "smb": [("host", "Server", "e.g. files.example.org", True), ("share", "Share", "its name, e.g. data", True),
          ("user", "User", "your user there", True), ("domain", "Domain", "(empty: none, or the server's)", False),
          ("port", "Port", "445", False), ("path", "Its folder", "where Browse… starts (empty: the share's root)", False)],
  "webdav": [("url", "URL", "https://…, e.g. https://cloud.example.org/remote.php/dav/files/me", True),
             ("vendor", "Vendor", ["other", "nextcloud", "owncloud", "sharepoint", "sharepoint-ntlm"], False),
             ("user", "User", "(empty: with a token, or none)", False), ("path", "Its folder", "where Browse… starts (empty: the URL)", False)],
}
SECRET_FIELDS = {
  "s3": [("access_key", "Access key", True), ("secret_key", "Secret key", True), ("session_token", "Session token", False)],
  "smb": [("password", "Password", True)],
  "webdav": [("password", "Password", False), ("bearer_token", "Token", False)],
}
TITLES = {"s3": "S3 endpoint", "smb": "SMB share", "webdav": "WebDAV endpoint"}
NOTES = {
  "s3": "A bucket of AWS S3 or of an S3-compatible store (Ceph, MinIO, a site's object store).",
  "smb": "A share of a Windows or Samba file server (SMB 2 and 3), reached from where rclone runs.",
  "webdav": "A WebDAV folder: Nextcloud, ownCloud, SharePoint, a site's file service.",
}
DEFAULTS = {"provider": "Other", "vendor": "other"}
ELSEWHERE = "the machine slurp runs on" # (where the keyring is)
NAME_HINT = "shown everywhere"
WRITE_LABEL, WRITE_TIP = "as a destination (also write)", "Test also writes a marker (.slurp-test-…) and deletes it"
ASKING = "asking it …"
GONE = "it was deleted meanwhile (elsewhere): its settings are not saved"
# (what is typed in a browser passes Cloudflare's servers when its page came through a Cloudflare web link)
CLOUDFLARE = ("This page came through a Cloudflare web link: Cloudflare carries what is typed here, and can read it "
              "(it ends the HTTPS). An SSH web link, or slurp's terminal, passes it only between this browser and slurp.")

def rclone_title(kind, name=""):
  return f"The {TITLES[kind]} {name}" if name else f"A new {TITLES[kind]}"

def rclone_note(kind, machine=ELSEWHERE):
  return f"{NOTES[kind]} rclone moves the data, on the machine slurp runs on or on a cluster. Its secrets are kept only in the keyring of {machine}."

def default_of(key, hint):
  """What a setting with choices starts with"""
  return DEFAULTS.get(key, hint[0])

def secret_hint(there, required):
  """The placeholder of a secret's field (never its value): there: the keyring has it"""
  return "(in the keyring: empty keeps it)" if there else ("" if required else "(optional)")

def rclone_settings(kind, values):
  """The settings as the form has them (values: {key: what its field holds}): stripped, its folder with one slash in
  front, only those with a value"""
  out = {}
  for key, _label, hint, _required in FIELDS[kind]:
    value = str(values.get(key) or "")
    if not isinstance(hint, list):
      value = value.strip()
    if key == "path":
      value = "/" + value.strip("/") if value.strip("/") else ""
    if value:
      out[key] = value
  return out

def missing_setting(kind, s):
  return next((label.lower() for key, label, _hint, required in FIELDS[kind] if required and not s.get(key)), "")

def typed_keys(kind, values):
  """The secrets typed ({name: value}): an empty field keeps the one in the keyring"""
  return {name: str(values.get(name) or "").strip() for name, _, _ in SECRET_FIELDS[kind] if str(values.get(name) or "").strip()}

def missing_secret(kind, have):
  return next((label.lower() for name, label, required in SECRET_FIELDS[kind] if required and name not in have), "")

def test_refusal(kind, s, have):
  """What Test needs first ("": nothing); have: the names of the secrets typed or in the keyring"""
  missing = missing_setting(kind, s) or missing_secret(kind, set(have))
  return f"the {missing} first" if missing else ""

def rclone_test(kind, s, keys, write=False):
  """The form's Test (blocking: rclone on this machine): the settings as they are in the form, with these secrets
  -> (whether it answered, its words)"""
  d = E.EndpointDef("test", "test", kind, s, list(keys))
  try:
    e = RC.Endpoint(d, keys)
    return True, RC.test(e.env, e.path(s.get("path", "/")), write=write)
  except RC.RcloneError as err:
    return False, str(err)

def test_result(result):
  """What a test said -> (the line, its style)"""
  ok, words = result or (False, "?")
  return ("✓ " if ok else "✗ ") + words, "green" if ok else "red"

def userinfo_refusal(kind, s):
  """A URL of the settings with a user or a password in it (the web UI's forms refuse it: they have their own fields,
  and the password goes to the keyring) -> why, or "" """
  for key, label, _hint, _required in FIELDS.get(kind, ()):
    if key in ("url", "endpoint") and has_userinfo(s.get(key, "")):
      return f"the {label} names a user or a password (…@host): the user and the password have their own fields, the password goes to the keyring"
  return ""

def rclone_draft(kind, name, s, keys, old, defs, have, keyring=(True, "")):
  """What Save (Add) of the form makes: name, s (rclone_settings), keys (typed_keys), old: the definition edited
  (None: a new one), defs: the endpoints there are, have: the names of its secrets the keyring has, keyring:
  secrets.available() -> (the EndpointDef, None), or (None, (why not, its style))"""
  name = name.strip()
  if not name:
    return None, ("give it a name", "yellow")
  missing = missing_setting(kind, s)
  if missing:
    return None, (f"the {missing}", "yellow")
  if any(x.name == name and (old is None or x.id != old.id) for x in defs):
    return None, (f"an endpoint is called {name} already", "yellow")
  have = set(have)
  missing = missing_secret(kind, set(keys) | have)
  if missing:
    return None, (f"the {missing} (it goes to the keyring)", "yellow")
  ok, why = keyring
  if not ok and keys:
    return None, (why, "red")
  secrets = [n for n, _, _ in SECRET_FIELDS[kind] if n in set(keys) | have]
  return E.EndpointDef(old.id if old else M.new_id(), name, kind, s, secrets, old.created if old else time.time()), None

# ---- the form of a Globus endpoint, and of a tab's link to a collection
GLOBUS_NOTE = ("A Globus collection is a place Globus moves data from and to (a site's storage, a guest collection). Globus moves "
               "the data between collections itself: not through the machine slurp runs on, and on without slurp.")
GLOBUS_TAB_NOTE = " Linked to a collection, the tab's transfers to and from other collections can go through Globus."
GLOBUS_NAME_HINT = "shown everywhere, e.g. CSCS Globus"
SEARCH_LABEL, SEARCH_HINT = "Find the collection", "its name (a search at Globus), or its id"
RESULT_COLUMNS = (("name", "Collection"), ("type", "Kind"), ("owner", "Owner"), ("id", "Id"))
FOLDER_HINT = "where Browse… starts (empty: your home there, /~/)"
TAB_FOLDER_HINT, COLLECTION_FOLDER_LABEL = "e.g. /capstor/scratch/cscs/me (empty: /)", "…in the collection"
COLLECTION_FOLDER_HINT = "the same folder as the collection names it (empty: /)"
LINK_NOTE = "The paths of transfers under the folder of the tab are that folder in the collection."
GLOBUS_TEST_TIP = "the collection, and its folder listed"
ASKING_GLOBUS, NOTHING_FOUND = "asking Globus …", "nothing found"
CHOOSE_FIRST, CHOOSE_TO_SAVE = "choose a collection first", "choose a collection first (search, or its id)"
UNLINK = "Remove the link"

def globus_title(tab_name=None, name=""):
  return f"Link {tab_name} to a Globus collection" if tab_name is not None else (f"The Globus endpoint {name}" if name else "A new Globus endpoint")

def globus_login_row(ok, why, logged):
  """The form's line of the Globus login -> (parts, the label of its button; None: no button: Globus cannot be used)"""
  if not ok:
    return [(why, "red")], None
  if logged:
    return [("● logged in to Globus", "green")], "Log in again"
  return [("○ not logged in to Globus: searching and testing need the login", "yellow")], "Log in to Globus"

def collection_of(settings):
  """The collection chosen, of an endpoint's or a link's settings ({"id", "name", "needs_consent"}; None: none)"""
  if not settings.get("collection"):
    return None
  return {"id": settings.get("collection", ""), "name": settings.get("collection_name", ""), "needs_consent": settings.get("needs_consent", False)}

def chosen(c):
  """A collection Globus found, as the one chosen"""
  return {"id": c["id"], "name": c["name"], "needs_consent": c.get("needs_consent", False)}

def result_row(c):
  """A collection Globus found, as a row of the results (by RESULT_COLUMNS' keys)"""
  return {"id": c["id"], "name": c["name"], "type": c["type"].replace("_", " "), "owner": c.get("owner", "")}

def suggestion(text):
  """What the site's rule pack names for Globus -> (the collection's id in it, "" if none; the line that says so)"""
  cid = G.collection_id(text) if text else ""
  if cid:
    return cid, [("The site suggests ", ""), (text, "bold"), (": Search finds it.", "")]
  return "", ([(f"The site names {text} (its Globus page).", "")] if text else [])

def chosen_parts(c, consented=()):
  if not c:
    return [("No collection chosen yet: search for it, or paste its id.", "dim")]
  return [("Collection: ", "bold"), (c["name"] or c["id"], "bold cyan"), (f"  {c['id']}", ""),
          ("  (needs your consent: the login asks for it)" if c.get("needs_consent") and c["id"] not in consented else "", "yellow")]

def wanted_consents(c):
  """The collections whose consent a login from the form asks for"""
  return [c["id"]] if c and c.get("needs_consent") else []

def globus_settings(c, values, tab=False):
  """The settings as the form has them: the collection chosen, and its folder (a tab's link: the two folders)"""
  c = c or {}
  out = {"collection": c.get("id", ""), "collection_name": c.get("name", ""), "needs_consent": c.get("needs_consent", False)}
  if not tab:
    return {**out, "path": str(values.get("path") or "").strip()}
  return {**out, "tab_path": str(values.get("tab_path") or "").strip() or "/",
          "collection_path": str(values.get("collection_path") or "").strip() or "/"}

def globus_folder(s):
  """The folder the form's Test lists"""
  return s.get("path") or s.get("collection_path") or "/~/"

def globus_test(s):
  """The form's Test (blocking: asks Globus): the collection, and its folder listed -> (what Globus says of the
  collection, how many entries); GlobusError: why not"""
  tc = G.client()
  info = G.collection(tc, s["collection"])
  return info, len(G.ls(tc, s["collection"], globus_folder(s)))

def globus_tested(info, folder, n):
  return f"✓ {info['name']}: {folder} lists {n} entr{'ies' if n != 1 else 'y'}"

def attempt(work):
  """work() as (result, None) or (None, why): a Globus error is the user's to read, not a crash"""
  def run():
    try:
      return work(), None
    except G.GlobusError as e:
      return None, e.words
    except Exception as e:
      return None, str(e)
  return run

def globus_draft(name, s, old, defs):
  """What Save (Add) of a Globus endpoint's form makes -> (the EndpointDef, None), or (None, (why not, its style))"""
  if not s.get("collection"):
    return None, (CHOOSE_TO_SAVE, "yellow")
  name = name.strip()
  if not name:
    return None, ("give it a name", "yellow")
  definition = E.EndpointDef(old.id if old else M.new_id(), name, "globus", s, [], old.created if old else time.time())
  if any(x.name == name and x.id != definition.id for x in defs):
    return None, (f"an endpoint is called {name} already", "yellow")
  return definition, None

# ---- the Globus login
DEVELOPERS = "https://app.globus.org/settings/developers"
LOGIN_TITLE, LOGIN_TITLE_APP = "Log in to Globus", "Log in to Globus: first, its app"
STEP_CLIENT = [("Step 1 of 2: the Globus app slurp logs in as\n", "bold"),
               ("Globus lets programs log in only as an app registered with it, and slurp has none of its own yet. Register "
                "one (once, a minute; it is free):\n"
                "  1. open app.globus.org/settings/developers (the button below) and log in there;\n"
                "  2. \"Register a thick client or script that will be installed and run by users on their devices\";\n"
                "  3. a project (any, e.g. a new one called slurp), the app's name: slurp; "
                "redirect: https://auth.globus.org/v2/web/auth-code;\n"
                "  4. copy its Client UUID and paste it here.", "")]
CLIENT_HINT = "the Client UUID, e.g. 01234567-89ab-cdef-0123-456789abcdef"
CLIENT_REFUSAL = "a Client UUID looks like 01234567-89ab-cdef-0123-456789abcdef"
CODE_HINT = "the code Globus shows after the login"
NO_CODE = "paste the code Globus shows after the login"
LOGGING_IN = "logging in …"
LOGGED_IN = ("logged in to Globus", "information", "Globus", 5) # (message, severity, title, seconds)
OTHER_APP_TIP = "the client id of another Globus app"
DEVELOPERS_OPENED = f"opened in the browser (nothing opened? Copy its link: {DEVELOPERS})"
LOGIN_OPENED = "opened in the browser (nothing opened, e.g. over SSH? Copy its link into a browser)"

def login_note(second=False, machine=ELSEWHERE):
  """The words of the login's step (second: the app's step was shown before it)"""
  return [("Step 2 of 2: log in\n" if second else "Log in\n", "bold"),
          ("Open Globus's login page (or copy its link into a browser), log in there with your institution, allow slurp, "
           "and paste the code Globus then shows into the field below. slurp keeps the login in the keyring of "
           f"{machine}; Globus moves the data, not slurp.", "")]

def consent_words(n):
  return f"with the consent for {n} collection{'s' if n != 1 else ''} (their data)" if n else ""

# ---- what Connect, Test and a change of an endpoint do: decided here, each frontend opens its own windows
def connect_step(e, settings=None, globus=None, logged_in_now=False):
  """What Connect (Log in) of an endpoint that is no tab does next: ("edit", kind): its form (its secrets are
  missing); ("login", the collections whose consent to ask for, why: said in the login): the Globus login, then
  again; ("test", "rclone" or "globus"): its test; ("say", message, severity, title, seconds). e: as it is now,
  settings: its definition's, globus: {"ok", "why", "logged_in"}; logged_in_now: the login was just made for it: its
  state is of before the login (expired, needs consent: the test finds out whether it still is)"""
  if e["kind"] in E.RCLONE_KINDS:
    return ("edit", e["kind"]) if e["state"] == "not set up" else ("test", "rclone")
  if e["kind"] == "?": # (the end of a transfer whose endpoint was deleted: endpoints.deleted)
    return "say", e["words"], "warning", TITLE, None
  if e["kind"] != "globus":
    return "say", f"{e['name']}: endpoints of the kind {e['kind']} are not there yet", "warning", TITLE, None
  if not globus["ok"]:
    return "say", globus["why"], "warning", e["name"], 10
  settings = settings or {}
  if not globus["logged_in"] or (e["state"] in ("expired", "needs consent") and not logged_in_now):
    wanted = [settings["collection"]] if settings.get("collection") and (settings.get("needs_consent") or e["state"] == "needs consent") else []
    return "login", wanted, e["words"] if e["state"] in ("expired", "needs consent") else ""
  return ("test", "globus")

def tested_note(name, state, words, quiet=True):
  """What a test's end says -> (message, severity, title, seconds); None: nothing (quiet, and it is connected)"""
  if quiet and state == "connected":
    return None
  return f"{name}: {state}" + (f" ({words})" if words else ""), "information" if state == "connected" else "warning", TITLE, 8

def consent_step(settings, name, logged_in, consented=()):
  """After a Globus endpoint or a tab's link was saved: a collection that needs a consent the login does not have (or
  no login at all) -> (the collections to log in with, why: said in the login); None: nothing to do first"""
  cid = settings.get("collection")
  if cid and (not logged_in or (settings.get("needs_consent") and cid not in consented)):
    return [cid], (f"{name}: its collection needs your consent to its data: log in to Globus again, with it" if logged_in
                   else f"{name}: log in to Globus to use it")
  return None

def linked_words(name, link):
  """What a tab's link, set or removed (None), says"""
  if link is None:
    return f"{name} is no longer linked to a Globus collection"
  return f"{name} is linked to {link.get('collection_name') or link['collection']}"

# ---- what a saved form becomes (the manager's stores; on the UI thread) -> why not, "" when it is done
def save_rclone(manager, definition, keys):
  """An S3, SMB or WebDAV endpoint saved: checked first, then its secrets (to the keyring only), then its definition"""
  try:
    E.save_with_secrets(manager.endpoint_store, definition, keys)
  except (ValueError, RuntimeError) as e:
    return str(e)
  saved(manager, definition.id)
  return ""

def save_globus(manager, definition):
  try:
    manager.endpoint_store.add(definition)
  except ValueError as e:
    return str(e)
  saved(manager, definition.id)
  return ""

def saved(manager, eid):
  """Its state of this session is no longer its state: the views hear of it"""
  manager.endpoint_status.pop(eid, None)
  manager.changed(None)

def set_link(manager, eid, link):
  """A tab's link to a Globus collection, set or removed (None)"""
  store = manager.endpoint_store
  if link is None:
    store.links.pop(eid, None)
  else:
    store.links[eid] = link
  store.save()
  saved(manager, f"link:{eid}")

def remove(manager, eid):
  """An endpoint out of the store (refused while transfers use it) -> (its definition; None: there was none, why not)"""
  try:
    d = manager.endpoint_store.remove(eid, manager.transfers)
  except E.InUse as e:
    return None, str(e)
  manager.endpoint_status.pop(eid, None)
  manager.changed(None)
  return d, ""

def delete_keys(definition):
  """The secrets of an endpoint that was deleted, out of the keyring (they go with it)"""
  for name in definition.secrets:
    S.delete(S.user(definition.id, name))

def delete(manager, eid):
  """An endpoint deleted, its keys with it -> why not ("": it is gone)"""
  d, why = remove(manager, eid)
  if d is not None:
    delete_keys(d)
  return why
