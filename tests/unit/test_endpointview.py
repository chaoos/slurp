"""The endpoints as data (slurp/endpointview.py), for both frontends: without Textual and without Rich: the list's
rows, the note and what the bar offers for the one chosen, what its actions say and refuse, the kinds New endpoint…
offers, an endpoint's window as rows, the forms' fields and what Save makes of them (S3, SMB, WebDAV, Globus, a tab's
link), the Globus login's texts, what Connect does next, what a saved form becomes in the stores"""
import time
import types

from slurp import endpointview as EV, transferview as TV
from slurp.transfer import endpoints as E, model as M, secrets as S


def end(eid, name, kind, where="", state="not connected", words=""):
  return {"id": eid, "name": name, "kind": kind, "where": where, "state": state, "words": words,
          "connected": state == "connected", "is_tab": kind in ("tab", "local")}

LOCAL = end("local", "Local", "local", "this machine", "connected", "always")
DAINT = end("tab:daint", "daint", "tab", "daint", "connected", "12 ms")
JEDI = end("tab:jedi", "jedi", "tab", "jedi", "not connected", "needs login")
BUCKET = end("b1", "bucket", "s3", "eu · runs", "failed", "access denied")


def plain(parts):
  return TV.plain(parts)

def rows_text(rows):
  return [(label, plain(parts)) for label, parts in rows]


class Manager:
  """The manager, as the saved forms ask it: its stores, its transfers, what it says changed"""
  def __init__(self, tmp_path):
    self.endpoint_store = E.EndpointStore(str(tmp_path / "e.json"))
    self.endpoint_status, self.transfers, self.changes = {}, [], []

  def changed(self, t=None, save=True):
    self.changes.append(t)


def test_the_list(check):
  check("the terminal's columns", [label for _, label in EV.COLUMNS] == ["Name", "Kind", "Where", "Status", "Used by"])
  row = EV.list_row(DAINT, 2)
  check("a row: its name (bold), its kind in words, where, its state with its mark, how many transfers use it",
        (row["id"], row["name"], row["kind"], row["where"], plain(row["state"]), row["used"]) ==
        ("tab:daint", [("daint", "bold")], "ssh (cluster tab)", "daint", "● connected · 12 ms", "2 transfers"), row)
  check("…one transfer, none", EV.used_text(1) == "1 transfer" and EV.used_text(0) == "", EV.used_text(1))
  check("a state with its mark in its colour, the words of a connected one plain",
        EV.state_parts(BUCKET) == [("✗", "red"), (" ", ""), ("failed · access denied", "red")] and EV.state_parts(DAINT)[2][1] == "", EV.state_parts(BUCKET))
  check("the note of the one chosen: the terminal's hint of its key, what it is, its state",
        plain(EV.note_parts(BUCKET)) == "Enter: its window · bucket · S3 · eu · runs · ✗ failed · access denied", plain(EV.note_parts(BUCKET)))
  note = EV.note_parts(BUCKET, [f"t{i}" for i in range(10)], hint="")
  check("…a frontend's own hint (none), the transfers that use it (eight of them, then …)",
        plain(note) == "bucket · S3 · eu · runs · ✗ failed · access denied\nused by: t0, t1, t2, t3, t4, t5, t6, t7 …", plain(note))
  check("…no endpoint chosen: nothing", EV.note_parts(None) == [])
  can = {e["name"]: EV.actions(e) for e in (LOCAL, DAINT, JEDI, BUCKET)}
  check("what the bar offers: this machine nothing but Test",
        can["Local"] == {"connect": False, "disconnect": False, "test": True, "edit": False, "delete": False, "globus": False}, can["Local"])
  check("…a connected tab: Disconnect, Edit…, Globus link…, not Delete; one not connected: Connect",
        can["daint"] == {"connect": False, "disconnect": True, "test": True, "edit": True, "delete": False, "globus": True}
        and can["jedi"]["connect"] and not can["jedi"]["disconnect"], can)
  check("…a defined one: Connect, Edit…, Delete, no Globus link…",
        can["bucket"] == {"connect": True, "disconnect": False, "test": True, "edit": True, "delete": True, "globus": False}, can["bucket"])
  check("…none chosen (no rows): nothing", not any(EV.actions(None).values()))


def test_what_the_actions_say(check):
  check("Test of a tab says how it is", EV.tab_test(JEDI) == ("jedi: not connected (needs login)", "information", "Endpoints", 5), EV.tab_test(JEDI))
  check("a tab and this machine cannot be deleted", EV.delete_refusal(DAINT)[0].startswith("the machine slurp runs on and the cluster tabs are endpoints as long as")
        and EV.delete_refusal(LOCAL)[1] == "warning")
  refused = EV.delete_refusal(BUCKET, ["a", "b", "c", "d", "e", "f", "g"])
  check("one that transfers use: refused, they are named (five, and how many more)",
        refused == ("bucket cannot be deleted: transfers use it: a, b, c, d, e and 2 more", "warning", "Endpoints", 10), refused)
  check("…else it can: its question", EV.delete_refusal(BUCKET) is None and EV.delete_question("bucket") ==
        ("Delete the endpoint?", "bucket: its settings and its secrets in the keyring go away.", "Delete"))
  kinds = EV.kind_choices({"ssh": "", "s3": "needs rclone on this machine (rclone.org/install)", "globus": ""})
  check("New endpoint…: the kinds in the terminal's order; one that cannot be made here says why, one not named: not here yet",
        [k for k, _, _ in kinds] == ["ssh", "s3", "globus", "smb", "webdav"]
        and kinds[1][1:] == ("S3 or S3-compatible storage  (needs rclone on this machine (rclone.org/install))", "needs rclone on this machine (rclone.org/install)")
        and kinds[2][1:] == ("Globus collection", "") and kinds[3][2] == "not here yet", kinds)


def test_the_window(check):
  d = E.EndpointDef("w1", "cloud", "webdav", {"url": "https://cloud.example.org/dav", "vendor": "nextcloud", "user": "me", "path": "/runs", "odd": 7},
                    ["password", "bearer_token"])
  e = end("w1", "cloud", "webdav", d.where(), "connected", "lists 3 entries")
  title, level = EV.window_title(e)
  check("its title: what it is, its state in the colour of its level", plain(title) == "Endpoint cloud · WebDAV · https://cloud.example.org/dav · ● connected"
        and level == "good" and title[1][1] == "green", (plain(title), level))
  check("…the levels: connecting and not connected warn, the rest is bad", [EV.level_of(s) for s in ("connecting", "not connected", "failed", "expired")] ==
        ["warn", "warn", "bad", "bad"])
  rows = rows_text(EV.settings_rows(d, {"password": True}))
  check("its settings: the kind, its address, each setting under its form's label, another one under its key",
        rows[:7] == [("Kind", "WebDAV"), ("Address", "https://cloud.example.org/dav/runs"), ("URL", "https://cloud.example.org/dav"),
                     ("Vendor", "nextcloud"), ("User", "me"), ("Its folder", "/runs"), ("odd", "7")], rows)
  check("…its secrets: only whether the keyring has each", rows[7] == ("Secrets", "password ✓, token ✗ missing (in the keyring)")
        and ("✗ missing", "red") in EV.settings_rows(d, {"password": True})[7][1], rows[7])
  g = E.EndpointDef("g1", "site", "globus", {"collection": "c-1", "collection_name": "Site data", "needs_consent": True, "path": ""}, [])
  rows = rows_text(EV.settings_rows(g, {}))
  check("a Globus collection: its address, its name and id, that its data needs a consent; no secrets of its own",
        rows == [("Kind", "Globus"), ("Address", "globus:c-1/~/"), ("Collection", "Site data"), ("Its id", "c-1"),
                 ("Consent", "its data needs your consent (asked at the Globus login)")], rows)
  s3 = E.EndpointDef("b1", "bucket", "s3", {"bucket": "runs", "path": "/a"}, [])
  check("the addresses to copy", (EV.address_of(s3), EV.address_of(E.EndpointDef("s", "s", "smb", {"host": "files", "share": "data"}))) ==
        ("s3://runs/a", "//files/data/"), EV.address_of(s3))
  check("its server: being asked, says nothing, its rows", rows_text(EV.server_rows(None)) == [(None, "asking it …")]
        and rows_text(EV.server_rows([])) == [(None, "it says nothing of itself")]
        and rows_text(EV.server_rows([("Software", "Nextcloud 28"), ("Answer", 200)])) == [("Software", "Nextcloud 28"), ("Answer", "200")])
  now = time.time()
  rows = rows_text(EV.connection_rows(e, d, (now - 130, 1.25), (1, 66, 0), "", now=now))
  check("its connection: the state, its last test and how long it took, rclone here, how it is reached, the keyring",
        rows[0] == ("State", "● connected · lists 3 entries") and rows[1][1].endswith("(2 min ago), took 1.2 s") and rows[2] == ("Reached by", "rclone 1.66.0 on the machine slurp runs on")
        and rows[3][1].startswith("as the remote EW1: its settings and secrets in rclone's environment") and rows[4] == ("Keyring", "available"), rows)
  rows = rows_text(EV.connection_rows(e, d, None, None, "needs a keyring", hint=" (Test)"))
  check("…not tested yet (a frontend's own hint), rclone's version being asked, why the keyring cannot be used",
        rows[1] == ("Last test", "not tested in this session yet (Test)") and rows[2][1] == "rclone on the machine slurp runs on (asking for its version …)"
        and rows[4] == ("Keyring", "needs a keyring"), rows)
  check("…no rclone here: said in red", EV.connection_rows(e, d, None, ())[2][1] == [("rclone: not installed on the machine slurp runs on", "red")])
  ge = end("g1", "site", "globus", "Site data", "not connected")
  rows = rows_text(EV.connection_rows(ge, g, None, globus={"ok": True, "why": "", "logged_in": True, "consented": []}))
  check("a Globus collection: reached by Globus, the login, its consent not given yet",
        rows[2:] == [("Reached by", "Globus (its service moves the data; slurp only asks it)"), ("Globus login", "logged in"),
                     ("Consent", "not given yet: Test logs in again, with it")], rows)
  rows = rows_text(EV.connection_rows(ge, g, None, globus={"ok": False, "why": "needs the Python package globus-sdk", "logged_in": False, "consented": []}))
  check("…Globus cannot be used here: why; not logged in", rows[2:] == [("Reached by", "needs the Python package globus-sdk"),
                                                                       ("Globus login", "not logged in (Test logs in)")], rows)
  ref = lambda eid: {"endpoint": eid, "name": eid}
  users = [M.Transfer("t1", "up", ref("local"), ref("w1"), state="running"), M.Transfer("t2", "down", ref("w1"), ref("local")),
           M.Transfer("t3", "other", ref("local"), ref("local"))]
  check("the transfers that use it: from it or to it, their state", rows_text(EV.used_rows("w1", users)) ==
        [("up", "to it · " + M.STATES["running"]), ("down", "from it · " + M.STATES["new"])], rows_text(EV.used_rows("w1", users)))
  check("…none", rows_text(EV.used_rows("nope", users)) == [(None, "no transfer uses it")])
  events = [(now - i, f"line {i}", "connecting" if i % 2 else "failed") for i in range(40, 0, -1)]
  course = EV.course_rows(events)
  check("the course of its tests: the last thirty, each with its time, coloured by its state (a test that began: plain)",
        len(course) == 30 and course[-1][1] == [("line 1", "")] and course[-2][1] == [("line 2", "red")] and len(course[0][0]) == 8, course[-2:])
  check("…none yet", rows_text(EV.course_rows([])) == [(None, "no tests yet in this session")])
  data = {"id": "w1", "name": "cloud", "kind": "webdav", "settings": {"url": "u"}, "secrets": {"password": True}, "created": 5.0}
  made = EV.definition_of(data)
  check("a definition out of the snapshot's plain data (its secrets: their names)",
        (made.id, made.name, made.kind, made.settings, made.secrets, made.created) == ("w1", "cloud", "webdav", {"url": "u"}, ["password"], 5.0), made)


def test_the_rclone_form(check):
  check("its title, new and edited; its note names where the keyring is (the web UI: the machine slurp runs on)",
        EV.rclone_title("smb") == "A new SMB share" and EV.rclone_title("s3", "runs") == "The S3 endpoint runs"
        and EV.rclone_note("webdav").endswith("Its secrets are kept only in the keyring of the machine slurp runs on.")
        and EV.rclone_note("s3", EV.ELSEWHERE).endswith("in the keyring of the machine slurp runs on."), EV.rclone_note("webdav"))
  check("the fields of the kinds: S3's provider is a choice (Other at first), WebDAV's vendor too",
        [f[0] for f in EV.FIELDS["s3"]] == ["provider", "endpoint", "region", "bucket", "path"] and EV.default_of("provider", EV.FIELDS["s3"][0][2]) == "Other"
        and EV.default_of("vendor", EV.FIELDS["webdav"][1][2]) == "other" and [f[0] for f in EV.SECRET_FIELDS["webdav"]] == ["password", "bearer_token"])
  check("a secret's placeholder: that the keyring has it (never its value), optional, or nothing",
        (EV.secret_hint(True, True), EV.secret_hint(False, False), EV.secret_hint(False, True)) == ("(in the keyring: empty keeps it)", "(optional)", ""))
  s = EV.rclone_settings("s3", {"provider": "Ceph", "endpoint": " https://s3.example.org ", "region": "", "bucket": " runs ", "path": "a/b/"})
  check("the settings: stripped, the folder with one slash in front, the empty ones left out",
        s == {"provider": "Ceph", "endpoint": "https://s3.example.org", "bucket": "runs", "path": "/a/b"}, s)
  check("…what is required and missing, in the form's words", EV.missing_setting("smb", {"host": "h"}) == "share" and EV.missing_setting("s3", s) == "")
  keys = EV.typed_keys("s3", {"access_key": " AK ", "secret_key": "", "session_token": None})
  check("the secrets typed: stripped, an empty field is none", keys == {"access_key": "AK"}, keys)
  check("Test needs the settings and the secrets first", EV.test_refusal("s3", {}, keys) == "the bucket first" and EV.test_refusal("s3", s, keys) == "the secret key first"
        and EV.test_refusal("s3", s, {"access_key", "secret_key"}) == "" and EV.test_refusal("webdav", {"url": "u"}, ()) == "")
  check("what a test said", EV.test_result((True, "lists 3 entries")) == ("✓ lists 3 entries", "green") and EV.test_result((False, "access denied")) ==
        ("✗ access denied", "red") and EV.test_result(None) == ("✗ ?", "red"))
  check("a URL with a user or a password in it is refused (the web UI's forms): they have their own fields",
        EV.userinfo_refusal("webdav", {"url": "https://me:pw@cloud.example.org/dav"}).startswith("the URL names a user or a password")
        and EV.userinfo_refusal("s3", {"endpoint": "https://me@s3.example.org"}).startswith("the Endpoint URL names")
        and EV.userinfo_refusal("webdav", {"url": "https://cloud.example.org/dav/me@home"}) == "" and EV.userinfo_refusal("smb", {"host": "me@h"}) == "")
  other = E.EndpointDef("o1", "taken", "s3", {"bucket": "x"}, [])
  draft = lambda name, s, keys, old=None, have=(), keyring=(True, ""): EV.rclone_draft("s3", name, s, keys, old, [other], have, keyring)
  full = {"access_key": "AK", "secret_key": "SK"}
  check("Save checks in the terminal's order: a name", draft(" ", s, full) == (None, ("give it a name", "yellow")))
  check("…what is required", draft("runs", {}, full) == (None, ("the bucket", "yellow")))
  check("…a name no other endpoint has", draft("taken", s, full) == (None, ("an endpoint is called taken already", "yellow")))
  check("…the secrets it needs, typed or in the keyring", draft("runs", s, keys) == (None, ("the secret key (it goes to the keyring)", "yellow")))
  check("…a keyring for what was typed", draft("runs", s, full, keyring=(False, S.NO_KEYRING)) == (None, (S.NO_KEYRING, "red")))
  d, why = draft(" runs ", s, full)
  check("…then the definition: a new id, its name stripped, its settings, the names of its secrets (never a value)",
        why is None and d.name == "runs" and d.kind == "s3" and d.settings == s and d.secrets == ["access_key", "secret_key"] and len(d.id) > 4
        and "AK" not in repr(d) and "SK" not in repr(d), d)
  old = E.EndpointDef("o2", "runs", "s3", {"bucket": "old"}, ["access_key", "secret_key"], 12.0)
  d, why = draft("runs", s, {"session_token": "T"}, old, {"access_key", "secret_key"})
  check("an edited one keeps its id and when it was made; the secrets the keyring has stay, one typed is added (in the form's order)",
        why is None and (d.id, d.created) == ("o2", 12.0) and d.secrets == ["access_key", "secret_key", "session_token"], d)
  check("…its own name is not another's", draft("taken", s, {}, other, {"access_key", "secret_key"})[1] is None)


def test_the_globus_form(check):
  check("its title: a tab's link, an endpoint edited, a new one", (EV.globus_title("daint"), EV.globus_title(None, "site"), EV.globus_title()) ==
        ("Link daint to a Globus collection", "The Globus endpoint site", "A new Globus endpoint"))
  check("the login's line: Globus cannot be used (why, no button), logged in, not",
        EV.globus_login_row(False, "needs globus-sdk", False) == ([("needs globus-sdk", "red")], None)
        and EV.globus_login_row(True, "", True) == ([("● logged in to Globus", "green")], "Log in again")
        and EV.globus_login_row(True, "", False)[1] == "Log in to Globus")
  found = {"id": "c-1", "name": "Site data", "type": "GCSv5_mapped_collection", "owner": "ops@site", "needs_consent": True}
  check("a collection found: its row, and as the one chosen", EV.result_row(found) == {"id": "c-1", "name": "Site data", "type": "GCSv5 mapped collection", "owner": "ops@site"}
        and EV.chosen(found) == {"id": "c-1", "name": "Site data", "needs_consent": True})
  c = EV.chosen(found)
  check("the one chosen: its name and id; a consent the login does not have yet is said",
        plain(EV.chosen_parts(c)) == "Collection: Site data  c-1  (needs your consent: the login asks for it)"
        and plain(EV.chosen_parts(c, ["c-1"])) == "Collection: Site data  c-1" and plain(EV.chosen_parts(None)).startswith("No collection chosen yet"),
        plain(EV.chosen_parts(c)))
  check("a login from the form asks for its consent", EV.wanted_consents(c) == ["c-1"] and EV.wanted_consents(None) == []
        and EV.wanted_consents({"id": "c-2", "name": "", "needs_consent": False}) == [])
  uuid = "01234567-89ab-cdef-0123-456789abcdef"
  cid, words = EV.suggestion(f"https://app.globus.org/file-manager?origin_id={uuid}")
  check("what the site names: a collection's id (Search finds it), or only words", cid == uuid and plain(words).startswith("The site suggests https://")
        and EV.suggestion("the JSC page") == ("", [("The site names the JSC page (its Globus page).", "")]) and EV.suggestion("") == ("", []), (cid, words))
  s = EV.globus_settings(c, {"path": " /runs "})
  check("an endpoint's settings: the collection and its folder", s == {"collection": "c-1", "collection_name": "Site data", "needs_consent": True, "path": "/runs"}, s)
  link = EV.globus_settings(c, {"tab_path": " /scratch/me ", "collection_path": ""}, tab=True)
  check("a link's: the tab's folder and the collection's (empty: /)", link == {"collection": "c-1", "collection_name": "Site data", "needs_consent": True,
                                                                              "tab_path": "/scratch/me", "collection_path": "/"}, link)
  check("the folder Test lists: its folder, the link's, else the home there", (EV.globus_folder(s), EV.globus_folder(link), EV.globus_folder({"path": ""})) ==
        ("/runs", "/", "/~/"))
  check("what its test says", EV.globus_tested({"name": "Site data"}, "/runs", 1) == "✓ Site data: /runs lists 1 entry"
        and EV.globus_tested({"name": "Site data"}, "/", 3).endswith("lists 3 entries"))
  check("settings back to the collection chosen", EV.collection_of(s) == c and EV.collection_of({"path": "/x"}) is None)
  other = E.EndpointDef("o1", "taken", "globus", {"collection": "c-9"}, [])
  check("Save: a collection first, a name, one no other has", EV.globus_draft("x", EV.globus_settings(None, {}), None, []) ==
        (None, ("choose a collection first (search, or its id)", "yellow")) and EV.globus_draft(" ", s, None, []) == (None, ("give it a name", "yellow"))
        and EV.globus_draft("taken", s, None, [other]) == (None, ("an endpoint is called taken already", "yellow")))
  d, why = EV.globus_draft(" site ", s, None, [other])
  check("…then the definition: no secrets of its own (the one Globus login)", why is None and (d.name, d.kind, d.settings, d.secrets) == ("site", "globus", s, []), d)
  from slurp.transfer import globus as G
  def fails():
    raise G.GlobusError("expired", "the Globus login expired: Log in again")
  def breaks():
    raise OSError("no network")
  check("a body that asks Globus: its result, or why not (in words, no crash)", EV.attempt(lambda: 3)() == (3, None)
        and EV.attempt(fails)() == (None, "the Globus login expired: Log in again") and EV.attempt(breaks)() == (None, "no network"))


def test_the_globus_login(check):
  check("the app's step: what to register, in four steps", plain(EV.STEP_CLIENT).startswith("Step 1 of 2: the Globus app slurp logs in as\n")
        and "  4. copy its Client UUID and paste it here." in plain(EV.STEP_CLIENT) and EV.DEVELOPERS == "https://app.globus.org/settings/developers")
  check("the login's step: alone, or the second; where the login is kept (the web UI: the machine slurp runs on)",
        plain(EV.login_note()).startswith("Log in\nOpen Globus's login page") and "in the keyring of the machine slurp runs on; Globus moves the data" in plain(EV.login_note())
        and plain(EV.login_note(True, EV.ELSEWHERE)).startswith("Step 2 of 2: log in\n")
        and "in the keyring of the machine slurp runs on; Globus moves" in plain(EV.login_note(True, EV.ELSEWHERE)), plain(EV.login_note()))
  check("the consents it asks for, counted", (EV.consent_words(0), EV.consent_words(1), EV.consent_words(2)) ==
        ("", "with the consent for 1 collection (their data)", "with the consent for 2 collections (their data)"))
  check("what it says once it is done", EV.LOGGED_IN == ("logged in to Globus", "information", "Globus", 5))


def test_what_connect_does_next(check):
  check("an S3, SMB or WebDAV endpoint that is not set up: its form (its secrets); else its test",
        EV.connect_step(end("b", "b", "s3", state="not set up", words="the keyring has no secret key: Edit…")) == ("edit", "s3")
        and EV.connect_step(end("b", "b", "smb")) == ("test", "rclone") and EV.connect_step(BUCKET) == ("test", "rclone"))
  g = end("g", "site", "globus", state="not set up", words="log in to Globus")
  settings = {"collection": "c-1", "needs_consent": True}
  no, yes = {"ok": True, "why": "", "logged_in": False}, {"ok": True, "why": "", "logged_in": True}
  check("Globus cannot be used here: said, titled with the endpoint", EV.connect_step(g, settings, {"ok": False, "why": "needs globus-sdk", "logged_in": False}) ==
        ("say", "needs globus-sdk", "warning", "site", 10))
  check("no Globus login: the login, with the consent its collection needs", EV.connect_step(g, settings, no) == ("login", ["c-1"], "")
        and EV.connect_step(g, {"collection": "c-1"}, no) == ("login", [], ""))
  expired = end("g", "site", "globus", state="expired", words="the Globus login expired: Log in again")
  consent = end("g", "site", "globus", state="needs consent", words="the collection needs your consent: Log in to Globus again")
  check("a login that expired, a consent that is missing: the login again, saying why",
        EV.connect_step(expired, {"collection": "c-1"}, yes) == ("login", [], "the Globus login expired: Log in again")
        and EV.connect_step(consent, {"collection": "c-1"}, yes) == ("login", ["c-1"], "the collection needs your consent: Log in to Globus again"))
  check("logged in: its test", EV.connect_step(end("g", "site", "globus"), settings, yes) == ("test", "globus"))
  check("…just logged in for it: its test, not the login once more (expired, needs consent: its state of before the login)",
        EV.connect_step(expired, {"collection": "c-1"}, yes, logged_in_now=True) == ("test", "globus")
        and EV.connect_step(consent, {"collection": "c-1"}, yes, logged_in_now=True) == ("test", "globus")
        and EV.connect_step(expired, {"collection": "c-1"}, no, logged_in_now=True)[0] == "login")
  check("a kind that is not there", EV.connect_step(end("x", "x", "ftp"))[:3] == ("say", "x: endpoints of the kind ftp are not there yet", "warning"))
  check("what a test's end says: quiet when it connected (Connect), always for Test; a failure always",
        EV.tested_note("b", "connected", "lists 3 entries") is None
        and EV.tested_note("b", "connected", "lists 3 entries", quiet=False) == ("b: connected (lists 3 entries)", "information", "Endpoints", 8)
        and EV.tested_note("b", "failed", "") == ("b: failed", "warning", "Endpoints", 8))
  check("after a Globus endpoint was saved: no login: log in with its collection; a consent the login lacks: again, with it; else nothing",
        EV.consent_step(settings, "site", False) == (["c-1"], "site: log in to Globus to use it")
        and EV.consent_step(settings, "site", True, []) == (["c-1"], "site: its collection needs your consent to its data: log in to Globus again, with it")
        and EV.consent_step(settings, "site", True, ["c-1"]) is None and EV.consent_step({"collection": "c-1"}, "site", True) is None
        and EV.consent_step({}, "site", False) is None)
  check("what a link says", EV.linked_words("daint", None) == "daint is no longer linked to a Globus collection"
        and EV.linked_words("daint", {"collection": "c-1", "collection_name": "Site data"}) == "daint is linked to Site data"
        and EV.linked_words("daint", {"collection": "c-1"}) == "daint is linked to c-1")


def test_what_a_saved_form_becomes(check, tmp_path):
  m = Manager(tmp_path)
  d = E.EndpointDef("b1", "bucket", "s3", {"bucket": "runs"}, ["access_key", "secret_key"])
  m.endpoint_status["b1"] = ("failed", "before")
  check("an S3 endpoint saved: its definition in the store, its secrets in the keyring only, its state of this session forgotten, the views told",
        EV.save_rclone(m, d, {"access_key": "AK", "secret_key": "SK"}) == "" and m.endpoint_store.get("b1") is d and S.get(S.user("b1", "secret_key")) == "SK"
        and "SK" not in open(m.endpoint_store.path).read() and m.endpoint_status == {} and m.changes == [None], (m.endpoint_status, m.changes))
  again = E.EndpointDef("b2", "bucket", "s3", {"bucket": "other"}, ["access_key", "secret_key"])
  check("a second one of its name: refused with why, nothing written (no key of it in the keyring)",
        EV.save_rclone(m, again, {"access_key": "A2", "secret_key": "S2"}) == "an endpoint is called bucket already" and m.endpoint_store.get("b2") is None
        and S.get(S.user("b2", "access_key")) is None and m.changes == [None], m.changes)
  g = E.EndpointDef("g1", "site", "globus", {"collection": "c-1"}, [])
  check("a Globus endpoint saved; one of a name there is: why", EV.save_globus(m, g) == "" and m.endpoint_store.get("g1") is g
        and EV.save_globus(m, E.EndpointDef("g2", "site", "globus", {}, [])) == "an endpoint is called site already")
  m.endpoint_status["link:tab:daint"] = ("connected", "x")
  EV.set_link(m, "tab:daint", {"collection": "c-1", "tab_path": "/", "collection_path": "/"})
  check("a tab's link set: stored, its state of this session forgotten", E.EndpointStore(m.endpoint_store.path).links == {"tab:daint": {"collection": "c-1", "tab_path": "/", "collection_path": "/"}}
        and "link:tab:daint" not in m.endpoint_status, m.endpoint_store.links)
  EV.set_link(m, "tab:daint", None)
  check("…and removed", E.EndpointStore(m.endpoint_store.path).links == {})
  m.transfers = [types.SimpleNamespace(name="up", source={"endpoint": "local"}, dest={"endpoint": "b1"})]
  check("Delete of one a transfer uses: refused, why; it and its keys stay", EV.delete(m, "b1") == "transfers use it: up" and m.endpoint_store.get("b1") is d
        and S.get(S.user("b1", "access_key")) == "AK")
  m.transfers = []
  check("…else it goes, its keys with it", EV.delete(m, "b1") == "" and m.endpoint_store.get("b1") is None and S.get(S.user("b1", "access_key")) is None
        and S.get(S.user("b1", "secret_key")) is None)
  check("…one that is gone already: nothing to say", EV.delete(m, "b1") == "")


def test_no_textual_and_no_rich():
  import subprocess
  import sys
  code = "import sys, slurp.endpointview; bad = [m for m in sys.modules if m.split('.')[0] in ('textual', 'rich', 'nicegui')]; sys.exit(1 if bad else 0)"
  assert subprocess.run([sys.executable, "-c", code]).returncode == 0
