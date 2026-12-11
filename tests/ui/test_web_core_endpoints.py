"""The app's side of the endpoints in a browser (ui/webcore_endpoints.py), with the real app: Save checks first and
writes the keys after (the keyring only; a refusal comes back as why, nothing half saved); Connect and Test read the
keyring again first, start the manager's test and tell its end to the browser that asked, or return what the page is to
show first (the form, the Globus login); Delete with its refusal; a tab's Globus link; the Globus login (the URL, the
code, the client id); the search, the tests, what a server says, rclone's version: in threads, never on Textual's loop;
no secret in the snapshot, in what is told or returned, or in the log; whether a web link goes through Cloudflare"""
import asyncio
import logging
import threading
import types

from slurp.transfer import globus as G, model as M, rclone as RC, secrets as S
from slurp.ui.app import Slurp

SECRETS = ("AKIA-not-for-anyone", "sk/very+secret=", "pass word!", "code-from-globus", "refresh-token-1")
UUID = "01234567-89ab-cdef-0123-456789abcdef"
SRC = "11111111-1111-1111-1111-111111111111"


def web_runs(app, pages=("p1",)):
  """The web UI as running, without NiceGUI: what the app publishes is recorded -> (its core, what was pushed, its server)"""
  pushed = []
  server = types.SimpleNamespace(running=True, pages={p: "" for p in pages}, keep_fresh=lambda: None, socket_ok=lambda: True,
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


def row(core, eid):
  return next((e for e in core.transfers()["endpoints"] or () if e["id"] == eid), None)


def rclone_here(monkeypatch, answers, threads):
  """rclone on this machine, stood in for: its tests answer from answers (a list of words, or errors), each records its thread"""
  monkeypatch.setattr(RC, "installed", lambda: True)
  monkeypatch.setattr(RC, "obscure", lambda value: "obscured")
  def test(env, p, write=False):
    threads.append((threading.current_thread() is threading.main_thread(), dict(env), p, write))
    answer = answers.pop(0) if answers else "lists 0 entries"
    if isinstance(answer, Exception):
      raise answer
    return answer + (", can be written" if write else "")
  monkeypatch.setattr(RC, "test", test)


def test_save_connect_test_delete(check, monkeypatch, caplog):
  caplog.set_level(logging.DEBUG)
  answers, threads = [], []
  rclone_here(monkeypatch, answers, threads)
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        core, pushed, server = web_runs(app)
        told, tell = teller()
        m = app.transfers
        await core.transfers_shown(("p1", "endpoints"), endpoints=True)
        s3 = {"provider": "Ceph", "endpoint": "https://s3.example.org", "bucket": " runs ", "path": "a/"}
        check("Save checks first, as the form: a name", await core.endpoint_save("s3", " ", s3, {}) == (None, "give it a name"))
        check("…what is required", await core.endpoint_save("s3", "runs", {"provider": "Ceph"}, {}) == (None, "the bucket"))
        check("…the secrets it needs", await core.endpoint_save("s3", "runs", s3, {"access_key": SECRETS[0]}) == (None, "the secret key (it goes to the keyring)"))
        check("…nothing was written: no key in the keyring, no endpoint", S.get(S.user("x", "access_key")) is None and m.endpoint_store.defs == []
              and not [k for k in __import__("keyring").get_keyring().secrets], m.endpoint_store.defs)
        check("…a URL with a user or a password in it is refused (they have their own fields)",
              (await core.endpoint_save("s3", "runs", {**s3, "endpoint": "https://me:pw@s3.example.org"}, {}))[1].startswith("the Endpoint URL names a user or a password"))
        check("…what is no line of text, a kind there is not", await core.endpoint_save("s3", "ru\nns", s3, {}) == (None, "a field of the form is not a line of text")
              and await core.endpoint_save("s3", "runs", {**s3, "bucket": 7}, {}) == (None, "a field of the form is not a line of text")
              and (await core.endpoint_save("ftp", "runs", {}, {}))[1] == "endpoints of the kind ftp are not there yet")
        eid, why = await core.endpoint_save("s3", " runs ", s3, {"access_key": f" {SECRETS[0]} ", "secret_key": SECRETS[1]})
        d = m.endpoint_store.get(eid)
        check("then it is saved: its definition in the store (its settings as the form makes them, the names of its secrets), its keys in the keyring",
              why == "" and d is not None and (d.name, d.kind, d.settings, d.secrets) == ("runs", "s3", {"provider": "Ceph", "endpoint": "https://s3.example.org",
                                                                                               "bucket": "runs", "path": "/a"}, ["access_key", "secret_key"])
              and S.get(S.user(eid, "access_key")) == SECRETS[0] and S.get(S.user(eid, "secret_key")) == SECRETS[1], (why, d))
        ok = await until(pilot, lambda: row(core, eid) is not None)
        check("…every view hears of it: in the snapshot, with whether the keyring has its secrets (never a value)",
              ok and row(core, eid)["definition"]["secrets"] == {"access_key": True, "secret_key": True} and row(core, eid)["state"] == "not connected", row(core, eid))
        check("a second one of its name: why, and none of its keys stays in the keyring",
              await core.endpoint_save("s3", "runs", s3, {"access_key": "A2-not-kept", "secret_key": "S2-not-kept"}) == (None, "an endpoint is called runs already")
              and len(m.endpoint_store.defs) == 1 and "A2-not-kept" not in __import__("keyring").get_keyring().secrets.values())
        again, why = await core.endpoint_save("s3", "runs2", {**s3, "bucket": "other"}, {"session_token": "tok-3-kept"}, eid)
        d = m.endpoint_store.get(eid)
        check("Edit…: the same endpoint, an empty field keeps the secret in the keyring, one typed is added", (again, why) == (eid, "") and d.name == "runs2"
              and d.settings["bucket"] == "other" and d.secrets == ["access_key", "secret_key", "session_token"] and S.get(S.user(eid, "secret_key")) == SECRETS[1]
              and S.get(S.user(eid, "session_token")) == "tok-3-kept", d)
        # a keyring that refuses the second key: nothing is saved, the first is put back as it was
        ring = __import__("keyring").get_keyring()
        real = ring.set_password
        def refuses(service, username, password):
          if username.endswith(":secret_key") and password == "new-sk":
            raise OSError("locked")
          real(service, username, password)
        monkeypatch.setattr(ring, "set_password", refuses)
        answer = await core.endpoint_save("s3", "runs2", {**s3, "bucket": "third"}, {"access_key": "new-ak", "secret_key": "new-sk"}, eid)
        check("a keyring that refuses a key: why (its kind, no value), nothing saved, the key written before it put back",
              answer == (None, "the keyring refused it: OSError") and m.endpoint_store.get(eid).settings["bucket"] == "other"
              and S.get(S.user(eid, "access_key")) == SECRETS[0], (answer, S.get(S.user(eid, "access_key"))))
        monkeypatch.setattr(ring, "set_password", real)
        # Connect: the keyring read again first; its test started, its end told to who asked
        before = S.changes
        answers.append("lists 3 entries")
        step = await core.endpoint_connect(eid, tell)
        check("Connect: what was read from the keyring is forgotten first; its test starts", step == ("test", "rclone") and S.changes > before, (step, S.changes, before))
        ok = await until(pilot, lambda: m.endpoint_status.get(eid, ("",))[0] == "connected")
        check("…rclone ran in a thread, with the keys of the keyring in its environment (nowhere else)", ok and threads and threads[-1][0] is False
              and SECRETS[1] in threads[-1][1].values() and threads[-1][2].endswith("other/a"), threads[-1:])
        check("…connected: quiet (nothing told)", told == [], told)
        await until(pilot, lambda: (row(core, eid) or {}).get("state") == "connected")
        check("…the snapshot follows: its state, its last test, its course", row(core, eid)["words"] == "lists 3 entries" and row(core, eid)["tested"] is not None
              and [e[2] for e in row(core, eid)["events"]] == ["connecting", "connected"], row(core, eid))
        answers.append(RC.RcloneError("access denied (403)"))
        step = await core.endpoint_test(eid, tell)
        ok = await until(pilot, lambda: len(told) == 1)
        check("Test: its result is told to the browser that asked, not to the terminal", ok and step == ("test", "rclone")
              and told == [("runs2: failed (access denied (403))", "warning", "Endpoints", 8)] and not any("access denied" in str(n.message) for n in app._notifications), told)
        answers.append("lists 1 entry")
        del told[:]
        await core.endpoint_test(eid, tell)
        ok = await until(pilot, lambda: len(told) == 1)
        check("…also when it connects", ok and told == [("runs2: connected (lists 1 entry)", "information", "Endpoints", 8)], told)
        check("Disconnect of a defined one: not connected until it is used again; from its window: a line in its course",
              await core.endpoint_disconnect(eid, window=True) is True and m.endpoint_status[eid] == ("not connected", "")
              and m.endpoint_events[eid][-1][1:] == ("disconnected (tested again when used)", "not connected") and await core.endpoint_disconnect(eid) is False)
        S.delete(S.user(eid, "secret_key")) # (gone from the keyring, outside slurp's forms)
        m.endpoint_status.pop(eid, None)
        step = await core.endpoint_connect(eid, tell)
        check("Connect of one whose secret is missing: the page is to show its form", step == ("edit", "s3"), step)
        del told[:]
        gone = ("say", "this endpoint was deleted", "warning", "Endpoints", None)
        check("…of one that was deleted (a transfer's card still names it): said, as the terminal says it", await core.endpoint_connect("nope", tell) == gone
              and await core.endpoint_test("nope", tell) == gone and told == [gone[1:], gone[1:]], told)
        check("…of a tab that is gone: nothing", await core.endpoint_connect("tab:nope", tell) is None and await core.endpoint_test("tab:nope", tell) is None
              and len(told) == 2, told)
        del told[:]
        step = await core.endpoint_test("local", tell)
        check("Test of this machine (a tab): how it is, said", step[0] == "say" and told == [("Local: connected (always)", "information", "Endpoints", 5)], told)
        check("Connect of a tab: its own login, in its tab", await core.endpoint_connect("local", tell) == ("tab", app.clusters[0].uid))
        # the form's Test: the settings as typed, the keyring's secrets added here
        del threads[:]
        check("the form's Test needs what is missing first", await core.endpoint_form_test("s3", {"provider": "Ceph"}, {}) == (None, "the bucket first")
              and await core.endpoint_form_test("s3", s3, {"access_key": "typed-ak"}) == (None, "the secret key first"))
        answers.append("lists 2 entries")
        result = await core.endpoint_form_test("s3", s3, {"secret_key": "typed-sk"}, eid, write=True)
        env = threads[-1][1] if threads else {}
        check("…of an endpoint edited: what was typed, and the rest from the keyring (added in the app: it does not go to the page); in a thread; as a "
              "destination: also written", result == (True, "lists 2 entries, can be written") and threads[-1][0] is False and threads[-1][3] is True
              and "typed-sk" in env.values() and SECRETS[0] in env.values(), (result, threads[-1:]))
        answers.append(RC.RcloneError("no such bucket (404)"))
        check("…what rclone said when it fails; nothing of the app changed by it", await core.endpoint_form_test("s3", s3, {"access_key": "a", "secret_key": "b"}) ==
              (False, "no such bucket (404)") and m.endpoint_store.get(eid).settings["bucket"] == "other")
        # Delete
        ref = M.tab_ref(app.clusters[0])
        t = M.Transfer(M.new_id(), "up", {"endpoint": "local", "tab": ref, "paths": ["/x"]}, {"endpoint": eid, "path": "/y"})
        m.add(t)
        del told[:]
        check("Delete of one a transfer uses: refused, told with their names; it stays, its keys too", await core.endpoint_delete(eid, tell) is False
              and told == [("runs2 cannot be deleted: transfers use it: up", "warning", "Endpoints", 10)] and m.endpoint_store.get(eid) is not None
              and S.get(S.user(eid, "access_key")) == SECRETS[0], told)
        m.delete_transfer(t.id)
        check("…else it goes, its keys out of the keyring", await core.endpoint_delete(eid, tell) is True and m.endpoint_store.get(eid) is None
              and S.get(S.user(eid, "access_key")) is None and S.get(S.user(eid, "session_token")) is None and await core.endpoint_delete(eid, tell) is True)
        check("Save of one that was deleted meanwhile: it is not put back, and no key of it stays",
              await core.endpoint_save("s3", "runs2", s3, {"access_key": "late-ak", "secret_key": "late-sk"}, eid) == (None, "it was deleted meanwhile (elsewhere): its settings are not saved")
              and m.endpoint_store.defs == [] and S.get(S.user(eid, "access_key")) is None)
        # SMB and WebDAV, a password in a URL
        answer = await core.endpoint_save("webdav", "cloud", {"url": "https://me:pw@cloud.example.org/dav", "vendor": "nextcloud"}, {"password": SECRETS[2]})
        check("a WebDAV URL with a password in it: refused, nothing kept", answer[0] is None and answer[1].startswith("the URL names a user or a password")
              and SECRETS[2] not in ring.secrets.values(), answer)
        wid, why = await core.endpoint_save("webdav", "cloud", {"url": "https://cloud.example.org/dav", "vendor": "nextcloud", "user": "me"}, {"password": SECRETS[2]})
        sid, why2 = await core.endpoint_save("smb", "share", {"host": "files", "share": "data", "user": "me"}, {"password": SECRETS[2]})
        check("WebDAV and SMB saved: the password in the keyring only", (why, why2) == ("", "") and S.get(S.user(wid, "password")) == SECRETS[2]
              and S.get(S.user(sid, "password")) == SECRETS[2] and SECRETS[2] not in open(m.endpoint_store.path).read())
        from slurp.transfer import probe
        asked = []
        monkeypatch.setattr(probe, "server_info", lambda d: asked.append(threading.current_thread() is threading.main_thread()) or
                            [("Software", "Nextcloud 28"), ("Answer", "HTTP 200 to OPTIONS of https://me:pw@cloud.example.org")])
        rows = await core.endpoint_probe(wid)
        check("what its server says of itself: asked in a thread; a password in a URL is masked on the way back", asked == [False]
              and rows == (("Software", "Nextcloud 28"), ("Answer", "HTTP 200 to OPTIONS of https://me:***@cloud.example.org")) and await core.endpoint_probe("nope") is None, rows)
        seen = []
        monkeypatch.setattr(RC, "version", lambda: seen.append(threading.current_thread() is threading.main_thread()) or (1, 66, 0))
        check("rclone's version: asked in a thread", await core.rclone_version() == (1, 66, 0) and seen == [False])
        monkeypatch.setattr(RC, "version", lambda: None)
        check("…none here", await core.rclone_version() == ())
        facts = await core.endpoint_facts()
        check("what the windows show besides the snapshot: the keyring can be used, Globus and its login",
              facts["keyring"] == "" and set(facts["globus"]) == {"ok", "why", "logged_in", "consented", "client"} and facts["globus"]["logged_in"] is False, facts)
        # no secret anywhere but the keyring
        await pilot.pause(0.2)
        texts = {"the snapshot": repr(core.transfers()), "what was told": repr(told), "what was pushed": repr(pushed), "the log": caplog.text,
                 "the terminal's notifications": repr([n.message for n in app._notifications]), "the store's file": open(m.endpoint_store.path).read()}
        for where, text in texts.items():
          check(f"no secret in {where}", not any(secret in text for secret in (*SECRETS, "typed-sk", "typed-ak", "tok-3-kept", "new-sk", "new-ak", "late-sk")), where)
        # a web link through Cloudflare
        monkeypatch.setattr(app, "web_links", lambda: [types.SimpleNamespace(id="L1", cloudflare=True), types.SimpleNamespace(id="L2", cloudflare=False)])
        check("whether the web link of a page goes through Cloudflare", await core.link_is_cloudflare("L1") is True and await core.link_is_cloudflare("L2") is False
              and await core.link_is_cloudflare("") is False and await core.link_is_cloudflare("L9") is False)
      finally: # (the stand-in server goes before the app ends: it cannot be stopped)
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())


class FakeGlobus:
  def get_endpoint(self, cid):
    return {"display_name": "CSCS scratch", "entity_type": "GCSv5_mapped_collection", "owner_string": "site"}

  def endpoint_search(self, text, limit=20):
    return [{"id": SRC, "display_name": "CSCS scratch", "entity_type": "GCSv5_mapped_collection", "owner_string": "site"}] if "cscs" in text.lower() else []

  def operation_ls(self, cid, path="/"):
    if path.startswith("/nope"):
      raise G.GlobusError("failed", f"NotFound: {path}")
    return [{"name": "data", "type": "dir", "size": 1, "last_modified": "2026-11-18 10:00:00+00:00"}]


def test_globus(check, monkeypatch, caplog):
  caplog.set_level(logging.DEBUG)
  fake = FakeGlobus()
  threads = []
  monkeypatch.delenv("SLURP_GLOBUS_CLIENT_ID", raising=False)
  def client():
    threads.append(threading.current_thread() is threading.main_thread())
    if not S.get(G.TOKEN):
      raise G.GlobusError("not set up", "log in to Globus")
    return fake
  monkeypatch.setattr(G, "client", client)
  def finish(self, code):
    threads.append(threading.current_thread() is threading.main_thread())
    if code != SECRETS[3]:
      raise G.GlobusError("failed", "Globus did not take the code: invalid_grant")
    S.put(G.TOKEN, SECRETS[4])
  monkeypatch.setattr(G.Login, "finish", finish)
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        core, pushed, server = web_runs(app)
        told, tell = teller()
        m = app.transfers
        await core.transfers_shown(("p1", "endpoints"), endpoints=True)
        check("no client id yet: the login asks for one first", await core.globus_client() == "" and await core.globus_login_start() == {"client": ""})
        check("…what is no Client UUID is refused", await core.globus_set_client("slurp") == "a Client UUID looks like 01234567-89ab-cdef-0123-456789abcdef"
              and await core.globus_set_client(None) != "" and await core.globus_client() == "")
        check("…one pasted (also within a line of text) is kept, for every view", await core.globus_set_client(f" Client UUID: {UUID.upper()} ") == ""
              and await core.globus_client() == UUID and G.client_id() == UUID)
        begun = await core.globus_login_start([SRC])
        check("the login begins: Globus's login page to open, the consent asked for; the login itself stays in the app (a handle)",
              set(begun) == {"login", "url", "consents"} and begun["url"].startswith("https://auth.globus.org/") and UUID in begun["url"] and begun["consents"] == 1
              and core.endpoint_logins[begun["login"]].collections == [SRC], begun)
        check("the code: none pasted; a handle there is not", await core.globus_login_finish(begun["login"], "  ") == "paste the code Globus shows after the login"
              and (await core.globus_login_finish("nope", "x")).startswith("this login is no longer there"))
        check("…one Globus does not take: why, the login can be tried again", await core.globus_login_finish(begun["login"], "wrong") ==
              "Globus did not take the code: invalid_grant" and begun["login"] in core.endpoint_logins and not G.logged_in())
        pushed.clear()
        why = await core.globus_login_finish(begun["login"], f" {SECRETS[3]} ")
        check("…the right one: logged in (the token in the keyring), in a thread; the login is done with; every view hears of it",
              why == "" and S.get(G.TOKEN) == SECRETS[4] and threads[-1] is False and core.endpoint_logins == {}, (why, threads))
        facts = (await core.endpoint_facts())["globus"]
        check("…the windows' facts follow", facts["ok"] and facts["logged_in"] and facts["client"], facts)
        other = await core.globus_login_start()
        await core.globus_login_drop(other["login"])
        check("a login given up (its dialog closed) is dropped", core.endpoint_logins == {})
        for _ in range(12):
          await core.globus_login_start()
        check("…logins begun and never finished do not pile up", len(core.endpoint_logins) == 8, len(core.endpoint_logins))
        del threads[:]
        found, why = await core.globus_search("cscs")
        check("Search: the collections Globus finds, as plain data; asked in a thread", why == "" and threads == [False]
              and found == ({"id": SRC, "name": "CSCS scratch", "type": "GCSv5_mapped_collection", "owner": "site", "needs_consent": True},), found)
        check("…nothing found; nothing typed", await core.globus_search("zzz") == ((), "") and (await core.globus_search(" "))[0] is None)
        settings = {"collection": SRC, "collection_name": "", "needs_consent": False, "path": "/data"}
        info, n, why = await core.globus_test(settings)
        check("Test of the form: the collection as Globus names it, its folder listed", (info, n, why) == ({"name": "CSCS scratch", "needs_consent": True}, 1, ""), (info, n, why))
        check("…a folder that is not there: why; no collection: chosen first", await core.globus_test({**settings, "path": "/nope"}) == (None, 0, "NotFound: /nope")
              and await core.globus_test({"collection": ""}) == (None, 0, "choose a collection first"))
        check("Save: a collection first, a name", await core.endpoint_save_globus("site", {"collection": ""}) == (None, "choose a collection first (search, or its id)")
              and await core.endpoint_save_globus(" ", settings) == (None, "give it a name"))
        gid, why = await core.endpoint_save_globus("site", {**settings, "collection_name": "CSCS scratch", "needs_consent": True})
        d = m.endpoint_store.get(gid)
        check("…then saved: no secrets of its own", why == "" and (d.name, d.kind, d.secrets) == ("site", "globus", []) and d.settings ==
              {"collection": SRC, "collection_name": "CSCS scratch", "needs_consent": True, "path": "/data"}, d)
        check("…a second of its name: why; Edit… keeps its id", await core.endpoint_save_globus("site", settings) == (None, "an endpoint is called site already")
              and await core.endpoint_save_globus("site2", settings, gid) == (gid, "") and m.endpoint_store.get(gid).name == "site2"
              and await core.endpoint_save_globus("x", settings, "nope") == (None, "it was deleted meanwhile (elsewhere): its settings are not saved"))
        step = await core.endpoint_connect(gid, tell)
        ok = await until(pilot, lambda: m.endpoint_status.get(gid, ("",))[0] == "connected")
        check("Connect of a Globus endpoint, logged in: its test (the collection, its folder)", step == ("test", "globus") and ok and told == [], (step, m.endpoint_status))
        S.delete(G.TOKEN)
        m.endpoint_status.pop(gid, None)
        step = await core.endpoint_connect(gid, tell)
        check("…not logged in: the page is to show the Globus login", step == ("login", [], ""), step)
        m.endpoint_status[gid] = ("needs consent", "the collection needs your consent: Log in to Globus again")
        S.put(G.TOKEN, SECRETS[4])
        step = await core.endpoint_connect(gid, tell)
        check("…a consent is missing: the login again, with the collection, saying why",
              step == ("login", [SRC], "the collection needs your consent: Log in to Globus again"), step)
        step = await core.endpoint_connect(gid, tell, logged_in_now=True)
        ok = await until(pilot, lambda: m.endpoint_status.get(gid, ("",))[0] == "connected")
        check("…after that login: its test, not the login once more (its state is of before the login)", step == ("test", "globus") and ok, (step, m.endpoint_status))
        await core.globus_logout()
        check("the login forgotten: out of the keyring", S.get(G.TOKEN) is None and not (await core.endpoint_facts())["globus"]["logged_in"])
        # a tab's link
        from slurp.state import ClusterState
        jedi = ClusterState("jedi", "jedi")
        app.clusters.append(jedi)
        link = {"collection": SRC, "collection_name": "CSCS scratch", "needs_consent": True, "tab_path": " /scratch/me ", "collection_path": ""}
        del told[:]
        check("a tab's link to a collection: stored, said", await core.endpoint_link("tab:jedi", link, tell) == "" and m.endpoint_store.links["tab:jedi"] ==
              {"collection": SRC, "collection_name": "CSCS scratch", "needs_consent": True, "tab_path": "/scratch/me", "collection_path": "/"}
              and told == [("jedi is linked to CSCS scratch", "information", "Endpoints", 5)], (m.endpoint_store.links, told))
        ok = await until(pilot, lambda: (row(core, "tab:jedi") or {}).get("link") is not None)
        check("…the snapshot has it: the tab's where names the collection", ok and row(core, "tab:jedi")["where"] == "jedi · Globus: CSCS scratch", row(core, "tab:jedi"))
        check("…no collection: refused; a tab that is not open: said", await core.endpoint_link("tab:jedi", {"collection": ""}, tell) == "choose a collection first (search, or its id)"
              and await core.endpoint_link("tab:gone", link, tell) == "gone: its tab is closed")
        del told[:]
        check("…removed: said", await core.endpoint_link("tab:jedi", None, tell) == "" and m.endpoint_store.links == {}
              and told == [("jedi is no longer linked to a Globus collection", "information", "Endpoints", 5)], told)
        from slurp.transfer import manager
        monkeypatch.setattr(manager, "site_of", lambda cluster: {"globus": f"https://app.globus.org/?origin_id={SRC}"} if cluster is jedi else {})
        check("what the site names for Globus, for the link's form", await core.endpoint_site_globus("tab:jedi") == f"https://app.globus.org/?origin_id={SRC}"
              and await core.endpoint_site_globus("local") == "" and await core.endpoint_site_globus("tab:gone") == "")
        # a tab disconnected
        jedi.connection = types.SimpleNamespace(ready=True, state="ready", wanted=True, latency=0.01, close=lambda: None)
        off = []
        monkeypatch.setattr(app, "disconnect", lambda cluster: off.append(cluster))
        check("Disconnect of a tab: the app's own (its session ends); this machine has none", await core.endpoint_disconnect("tab:jedi") is True and off == [jedi]
              and await core.endpoint_disconnect("local") is False)
        app.clusters.remove(jedi)
        await pilot.pause(0.2)
        texts = {"the snapshot": repr(core.transfers()), "what was told": repr(told), "what was pushed": repr(pushed), "the log": caplog.text,
                 "the config": open(__import__("slurp.config", fromlist=["config_path"]).config_path()).read()}
        for where, text in texts.items():
          check(f"neither the code nor the token in {where}", SECRETS[3] not in text and SECRETS[4] not in text, where)
      finally: # (the stand-in server goes before the app ends: it cannot be stopped)
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())


def test_the_terminal_tests_after_a_login_for_an_expired_one(check, monkeypatch):
  """The terminal's Connect of a Globus endpoint whose login expired: the login, then its test (the login's dialog came
  back, each time: its state of before the login said expired)"""
  from slurp.transfer import endpoints as E
  from slurp.ui.screens.globus import GlobusLoginScreen
  from textual.widgets import Input
  fake = FakeGlobus()
  monkeypatch.setenv("SLURP_GLOBUS_CLIENT_ID", UUID)
  monkeypatch.setattr(G, "client", lambda: fake)
  monkeypatch.setattr(G.Login, "finish", lambda self, code: S.put(G.TOKEN, SECRETS[4]))
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      m = app.transfers
      m.endpoint_store.add(E.EndpointDef("g1", "site", "globus", {"collection": SRC, "collection_name": "CSCS scratch", "path": "/data"}, []))
      S.put(G.TOKEN, "an-old-token")
      m.endpoint_status["g1"] = ("expired", "the Globus login expired: Log in again")
      app.connect_endpoint(app.endpoint_named("g1"))
      ok = await until(pilot, lambda: isinstance(app.screen, GlobusLoginScreen))
      check("Connect of one whose login expired: the Globus login", ok, app.screen)
      await until(pilot, lambda: len(app.screen.query("#gl-code")) == 1)
      app.screen.query_one("#gl-code", Input).value = "a-code"
      await pilot.click("#gl-done")
      ok = await until(pilot, lambda: m.endpoint_status.get("g1", ("",))[0] == "connected")
      check("logged in: its test follows, it is connected; the login's dialog does not come back", ok and not isinstance(app.screen, GlobusLoginScreen)
            and S.get(G.TOKEN) == SECRETS[4], (m.endpoint_status, app.screen))
      await pilot.press("q")
  asyncio.run(main())
