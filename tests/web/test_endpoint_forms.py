"""The endpoints' forms in the web UI (NiceGUI's simulated browser): New endpoint… (which kind; a kind that cannot be
made says why, SSH is the form of a new tab), the form of an S3, SMB or WebDAV endpoint (the terminal's fields, texts and
checks; Test asks the app; Save: refused, the form stays open and says why; saved, it is tested), Edit… (a secret the
keyring has is said to be there, never shown), the form of a Globus endpoint and of a tab's link (Search, the
collection chosen, Test, Remove the link). What is typed into a secret's field goes to the app and the keyring only: its
field is never updated by the page, nothing of it is in the snapshot, in a notification or in the log; a page that
came through a Cloudflare web link says that Cloudflare carries what is typed"""
import logging

import pytest

from endpointkit import (SRC, button, by_testid, choose, click, closed, dialogs, field, globus_here, opened, rclone_here, rows_of, text_of, to_endpoints,
                         top, type_in)
from nicekit import emit
from transferkit import texts, until, with_tabs

pytest.importorskip("nicegui")

from slurp.transfer import endpoints as E, globus as G, rclone as RC, secrets as S  # noqa: E402

AK, SK, PW = "AKIA-typed-in-a-page", "sk/typed+in=a-page", "pass word typed"


def watched(fields):
  """The updates the page sends for these fields from now on (each would carry the field's value back to the browser)"""
  sent = []
  for f in fields:
    f.update = lambda f=f: sent.append(f.props.get("label"))
  return sent

def radio(dialog):
  from nicegui import ui
  return next(e for e in dialog.descendants() if isinstance(e, ui.radio))

def result(dialog):
  line = by_testid(dialog, "endpoint-form-result") or by_testid(dialog, "globus-form-result")
  return line.text, " ".join(line.classes)


def test_new_endpoint_and_the_s3_form(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.DEBUG)
  answers, seen = [], []
  rclone_here(monkeypatch, answers, seen)
  with_tabs(core)
  core.xfer.kinds["smb"] = "needs rclone on this machine (rclone.org/install)"
  core.manager.endpoint_store.add(E.EndpointDef("o1", "taken", "globus", {"collection": "c-9"}, []))
  async def scenario(user, server):
    from nicegui import ui
    core.server = server
    await user.open("/")
    panel, view = await to_endpoints(user, core)
    new = next(b for b in view.box.descendants() if getattr(b, "text", "").endswith("New endpoint…"))
    click(new)
    dialog = await opened(user, core)
    kinds = radio(dialog)
    options = {o["value"]: o for o in kinds.props["options"]}
    labels = {kinds._values[v]: o for v, o in options.items()}
    check("New endpoint…: a dialog that asks (a click beside it does not close it), the terminal's kinds in its order",
          dialog.props.get("no-backdrop-dismiss") is True and "New endpoint" in text_of(dialog) and list(labels) == ["ssh", "s3", "globus", "smb", "webdav"]
          and "The machine slurp runs on and the cluster tabs are endpoints already." in text_of(dialog), list(labels))
    check("…SSH (a tab) is chosen at first, as in the terminal; a kind that cannot be made here says why",
          labels["ssh"]["label"] == "SSH: a cluster (it opens as a tab)" and not labels["ssh"].get("disable")
          and labels["smb"]["label"].endswith("(needs rclone on this machine (rclone.org/install))") and labels["smb"].get("disable") is True
          and not labels["s3"].get("disable") and kinds.value == "ssh", labels)
    click(button(dialog, "Cancel"))
    await closed(user, core)
    check("…Cancel: nothing", top(user) is None and len(core.manager.endpoint_store.defs) == 1)
    from slurp.web import tabsbar
    added = []
    async def add_tab(view):
      added.append(view)
    monkeypatch.setattr(tabsbar, "add_tab", add_tab)
    click(new)
    click(button(await opened(user, core), "Next"))
    await until(core, lambda: added, 3)
    check("…SSH → Next: the form of a new tab (the header's +), no endpoint's form", len(added) == 1 and top(user) is None, added)
    click(new)
    dialog = await opened(user, core)
    radio(dialog).set_value("s3")
    click(button(dialog, "Next"))
    await until(core, lambda: top(user) is not None and "A new S3 endpoint" in text_of(top(user)), 3)
    form = top(user)
    words = text_of(form)
    check("Next: the form of the kind chosen, a dialog that asks; the terminal's note, the keyring said to be the one of the machine slurp runs on",
          form.props.get("no-backdrop-dismiss") is True and "A bucket of AWS S3 or of an S3-compatible store" in words
          and "Its secrets are kept only in the keyring of the machine slurp runs on." in words and by_testid(form, "cloudflare-note") is None, words)
    provider = field(form, "Provider")
    check("its fields: the terminal's, the provider a choice (Other at first)", isinstance(provider, ui.select) and provider.value == "Other" and "Ceph" in provider.options
          and field(form, "Endpoint URL").props["placeholder"] == "https://… (empty: AWS)" and field(form, "Bucket") is not None and field(form, "Its folder") is not None
          and field(form, "Name").props["placeholder"] == "shown everywhere")
    secrets = [field(form, label) for label in ("Access key", "Secret key", "Session token")]
    check("its secrets: password fields without a button that shows them, which no password manager is to keep; optional said",
          all(f is not None and f.props.get("type") == "password" and "new-password" in str(f.props.get("autocomplete")) and not f.slots.get("append")
              for f in secrets) and [f.props.get("placeholder") for f in secrets] == ["", "", "(optional)"] and all(f.value == "" for f in secrets),
          [f and dict(f.props) for f in secrets])
    sent = watched(secrets)
    add = button(form, "Add")
    click(add)
    await until(core, lambda: result(form)[0], 1)
    check("Add checks as the terminal's form: a name first", result(form) == ("give it a name", "text-amber-9"), result(form))
    type_in(field(form, "Name"), "taken")
    click(add)
    await until(core, lambda: result(form)[0] == "the bucket", 1)
    check("…what is required", result(form)[0] == "the bucket", result(form))
    type_in(field(form, "Bucket"), " runs ")
    click(add)
    await until(core, lambda: "already" in result(form)[0], 1)
    check("…a name no other endpoint has", result(form)[0] == "an endpoint is called taken already", result(form))
    type_in(field(form, "Name"), "bucket")
    type_in(secrets[0], AK)
    click(add)
    await until(core, lambda: "secret key" in result(form)[0], 1)
    check("…the secrets it needs", result(form)[0] == "the secret key (it goes to the keyring)", result(form))
    type_in(field(form, "Endpoint URL"), "https://me:pw@s3.example.org")
    type_in(secrets[1], SK)
    click(add)
    await until(core, lambda: "names a user" in result(form)[0], 1)
    check("…a URL with a user or a password in it is refused: they have their own fields", result(form)[0].startswith("the Endpoint URL names a user or a password")
          and core.manager.endpoint_store.get("o1") is not None and len(core.manager.endpoint_store.defs) == 1, result(form))
    type_in(field(form, "Endpoint URL"), "https://s3.example.org")
    type_in(field(form, "Its folder"), "a/")
    provider.set_value("Ceph")
    answers.append("lists 2 entries")
    click(button(form, "Test"))
    ok = await until(core, lambda: result(form)[0].startswith("✓"))
    check("Test: asked by the app, rclone in a thread with what was typed; what it lists, in green; nothing of the app changes",
          ok and result(form) == ("✓ lists 2 entries", "text-green-8") and not seen[-1]["main"] and SK in seen[-1]["env"].values() and seen[-1]["write"] is False
          and len(core.manager.endpoint_store.defs) == 1, (result(form), seen[-1:]))
    box = next(e for e in form.descendants() if isinstance(e, ui.checkbox))
    box.set_value(True)
    answers.append(RC.RcloneError("it lists, but cannot be written: access denied"))
    click(button(form, "Test"))
    ok = await until(core, lambda: result(form)[0].startswith("✗"))
    check("…as a destination (also write): a marker is written too; what rclone said when it fails, in red",
          ok and box.text == "as a destination (also write)" and seen[-1]["write"] is True and result(form) == ("✗ it lists, but cannot be written: access denied", "text-red-8"),
          result(form))
    answers.append("lists 2 entries")
    click(add)
    ok = await closed(user, core)
    d = next((x for x in core.manager.endpoint_store.defs if x.name == "bucket"), None)
    check("Add: saved by the app (its settings as the terminal's form makes them, the names of its secrets), its keys in the keyring; the form closes",
          ok and d is not None and d.settings == {"provider": "Ceph", "endpoint": "https://s3.example.org", "bucket": "runs", "path": "/a"}
          and d.secrets == ["access_key", "secret_key"] and S.get(S.user(d.id, "access_key")) == AK and S.get(S.user(d.id, "secret_key")) == SK, d)
    ok = await until(core, lambda: "bucket" in rows_of(view) and texts(rows_of(view)["bucket"]["state"]) == "● connected · lists 2 entries")
    check("…then it is tested at once (quietly), and is the row chosen", ok and view.row.id == d.id and not any("bucket: connected" in m for m in user.notify.messages),
          (rows_of(view).get("bucket"), view.row.id))
    check("what was typed into the secrets' fields was never sent back to the browser (their fields are not updated)", sent == [], sent)
    # Edit…
    click(view.buttons["edit"])
    await until(core, lambda: top(user) is not None and "The S3 endpoint bucket" in text_of(top(user)), 3)
    form = top(user)
    secrets = [field(form, label) for label in ("Access key", "Secret key", "Session token")]
    check("Edit…: its form with its settings; its secrets are not there: only that the keyring has them",
          field(form, "Name").value == "bucket" and field(form, "Bucket").value == "runs" and field(form, "Provider").value == "Ceph"
          and field(form, "Its folder").value == "/a" and [f.value for f in secrets] == ["", "", ""]
          and [f.props.get("placeholder") for f in secrets] == ["(in the keyring: empty keeps it)", "(in the keyring: empty keeps it)", "(optional)"]
          and AK not in repr([e.props for e in form.descendants()]) and button(form, "Save") is not None, [f.props.get("placeholder") for f in secrets])
    answers.append("lists 5 entries")
    click(button(form, "Test"))
    ok = await until(core, lambda: result(form)[0].startswith("✓"))
    check("…its Test: with the secrets the keyring has (added in the app: they do not come to the page)", ok and SK in seen[-1]["env"].values()
          and result(form)[0] == "✓ lists 5 entries, can be written"[:len(result(form)[0])], result(form))
    ring = __import__("keyring").get_keyring()
    real = ring.set_password
    def refuses(service, username, password):
      raise OSError("locked")
    monkeypatch.setattr(ring, "set_password", refuses)
    type_in(field(form, "Bucket"), "other")
    type_in(secrets[2], "a-session-token")
    click(button(form, "Save"))
    ok = await until(core, lambda: "refused" in result(form)[0])
    check("a save the app refuses (the keyring takes no secret): the form stays open and says why, in red; nothing is saved",
          ok and result(form) == ("the keyring refused it: OSError", "text-red-8") and top(user) is form and core.manager.endpoint_store.get(d.id).settings["bucket"] == "runs",
          result(form))
    monkeypatch.setattr(ring, "set_password", real)
    answers.append("lists 0 entries")
    click(button(form, "Save"))
    ok = await closed(user, core)
    now = core.manager.endpoint_store.get(d.id)
    check("…Save again, once it takes it: saved (the same endpoint), the secret typed added, the others kept", ok and now.settings["bucket"] == "other"
          and now.secrets == ["access_key", "secret_key", "session_token"] and S.get(S.user(d.id, "secret_key")) == SK
          and S.get(S.user(d.id, "session_token")) == "a-session-token", now)
    # one whose secret is gone: Connect opens its form
    S.delete(S.user(d.id, "secret_key"))
    core.manager.endpoint_status.pop(d.id, None)
    core.manager.changed(None, save=False)
    await until(core, lambda: texts(rows_of(view)["bucket"]["state"]).startswith("○ not set up"))
    click(view.buttons["connect"])
    await until(core, lambda: top(user) is not None and "The S3 endpoint bucket" in text_of(top(user)), 3)
    form = top(user)
    check("Connect of one that is not set up (a secret is missing in the keyring): its form, the secret asked for again",
          form is not None and field(form, "Secret key").props.get("placeholder") == "" and field(form, "Access key").props.get("placeholder") == "(in the keyring: empty keeps it)")
    core.manager.endpoint_store.remove(d.id) # (deleted in another view, while the form is open)
    core.manager.changed(None)
    type_in(field(form, "Secret key"), "late-secret")
    click(button(form, "Save"))
    ok = await until(core, lambda: "deleted meanwhile" in result(form)[0])
    check("Save of one that was deleted meanwhile: said, it is not put back, no key of it is kept", ok and core.manager.endpoint_store.get(d.id) is None
          and S.get(S.user(d.id, "secret_key")) is None and top(user) is form, result(form))
    click(button(form, "Cancel"))
    await closed(user, core)
    # through a Cloudflare web link
    core.cloudflare = {"L1"}
    server.pages[user.client.id] = "L1"
    core.xfer.kinds["smb"] = ""
    core.transfer_kept.clear()
    S.forget()
    click(new)
    dialog = await opened(user, core)
    radio(dialog).set_value("smb")
    click(button(dialog, "Next"))
    await until(core, lambda: top(user) is not None and "A new SMB share" in text_of(top(user)), 3)
    form = top(user)
    note = by_testid(form, "cloudflare-note")
    check("a page that came through a Cloudflare web link: the form says that Cloudflare carries what is typed",
          note is not None and note.text.startswith("This page came through a Cloudflare web link: Cloudflare carries what is typed here"), note and note.text)
    for label, value in (("Name", "share"), ("Server", "files.example.org"), ("Share", "data"), ("User", "me"), ("Password", PW)):
      type_in(field(form, label), value)
    click(button(form, "Add"))
    ok = await closed(user, core)
    smb = next((x for x in core.manager.endpoint_store.defs if x.name == "share"), None)
    check("an SMB share added: its password in the keyring only", ok and smb is not None and smb.settings == {"host": "files.example.org", "share": "data", "user": "me"}
          and smb.secrets == ["password"] and S.get(S.user(smb.id, "password")) == PW, smb)
    await until(core, lambda: False, 0.3)
    everywhere = {"the snapshot": repr(core.transfers()), "what this browser was told": repr(user.notify.messages), "the terminal's notes": repr(core.xfer.notes),
                  "the log": caplog.text, "the store's file": open(core.manager.endpoint_store.path).read(),
                  "the page": repr([(e.props, getattr(e, "text", "")) for e in user.client.elements.values()])}
    for where, text in everywhere.items():
      check(f"no secret in {where}", not any(secret in text for secret in (AK, SK, PW, "a-session-token", "late-secret")), where)
    check("the forms asked for the endpoints only while they were open", panel.needs == {"endpoints"}, panel.needs)
  simulate(core, scenario)


def test_the_globus_form_and_a_tabs_link(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.transfer import manager
  globus_here(monkeypatch)
  local, daint, jureca = with_tabs(core)
  monkeypatch.setattr(manager, "site_of", lambda cluster: {"globus": f"https://app.globus.org/file-manager?origin_id={SRC}"} if cluster is daint else {})
  async def scenario(user, server):
    from nicegui import ui
    core.server = server
    await user.open("/")
    panel, view = await to_endpoints(user, core)
    new = next(b for b in view.box.descendants() if getattr(b, "text", "").endswith("New endpoint…"))
    click(new)
    dialog = await opened(user, core)
    radio(dialog).set_value("globus")
    click(button(dialog, "Next"))
    await until(core, lambda: top(user) is not None and "A new Globus endpoint" in text_of(top(user)), 3)
    form = top(user)
    state = lambda: text_of(by_testid(form, "globus-login-state"))
    chosen = lambda: text_of(by_testid(form, "globus-chosen"))
    check("the form of a Globus endpoint: a dialog that asks, the terminal's note; not logged in: said, with the button that logs in",
          form.props.get("no-backdrop-dismiss") is True and "A Globus collection is a place Globus moves data from and to" in text_of(form)
          and state() == "○ not logged in to Globus: searching and testing need the login" and button(form, "Log in to Globus") is not None
          and chosen() == "No collection chosen yet: search for it, or paste its id." and by_testid(form, "cloudflare-note") is None, (state(), chosen()))
    type_in(field(form, "Find the collection"), "cscs")
    click(button(form, "Search"))
    ok = await until(core, lambda: result(form)[0] == "log in to Globus")
    check("Search without a login: why, in red", ok and result(form) == ("log in to Globus", "text-red-8"), result(form))
    click(button(form, "Add"))
    await until(core, lambda: "choose a collection" in result(form)[0], 1)
    check("Add without a collection: choose one first", result(form)[0] == "choose a collection first (search, or its id)", result(form))
    S.put(G.TOKEN, "the-refresh-token") # (logged in meanwhile, e.g. in the terminal)
    click(button(form, "Search"))
    table = next(e for e in form.descendants() if isinstance(e, ui.table))
    ok = await until(core, lambda: len(table.rows) == 2)
    check("Search: the collections Globus finds, in the terminal's columns", ok and table.visible and [c["label"] for c in table.columns] == ["Collection", "Kind", "Owner", "Id"]
          and table.rows[0] == {"id": SRC, "name": "CSCS scratch", "type": "GCSv5 mapped collection", "owner": "site"} and result(form)[0] == "", table.rows)
    emit(table, "rowClick", [{}, table.rows[0], 0])
    check("a click on one chooses it: named with its id, the consent it needs said; an empty name is filled with its name",
          chosen() == f"Collection: CSCS scratch  {SRC}  (needs your consent: the login asks for it)" and field(form, "Name").value == "CSCS scratch", chosen())
    click(button(form, "Test"))
    ok = await until(core, lambda: result(form)[0].startswith("✓"))
    check("Test: the collection, its folder listed (your home there)", ok and result(form) == ("✓ CSCS scratch: /~/ lists 1 entry", "text-green-8"), result(form))
    type_in(field(form, "Its folder"), "/nope")
    click(button(form, "Test"))
    ok = await until(core, lambda: result(form)[0].startswith("✗"))
    check("…a folder that is not there: why", ok and result(form) == ("✗ NotFound: /nope", "text-red-8"), result(form))
    type_in(field(form, "Its folder"), "/data")
    type_in(field(form, "Name"), " Alps ")
    click(button(form, "Add"))
    ok = await until(core, lambda: any(d.name == "Alps" for d in core.manager.endpoint_store.defs))
    d = next((x for x in core.manager.endpoint_store.defs if x.name == "Alps"), None)
    check("Add: saved, without secrets of its own", ok and d.kind == "globus" and d.secrets == [] and d.settings ==
          {"collection": SRC, "collection_name": "CSCS scratch", "needs_consent": True, "path": "/data"}, d)
    await until(core, lambda: len(dialogs(user)) == 1 and "Log in to Globus" in text_of(top(user)) and "Alps" in text_of(top(user)), 3)
    login = top(user)
    check("…its collection needs a consent the login does not have: the Globus login again, saying why, asking for it",
          login is not None and "Alps: its collection needs your consent to its data: log in to Globus again, with it" in text_of(login)
          and "with the consent for 1 collection (their data)" in text_of(login), login and text_of(login))
    click(button(login, "Cancel"))
    await closed(user, core)
    ok = await until(core, lambda: "Alps" in rows_of(view))
    check("…Cancel: it is there, not tested", ok and view.row.id == d.id and d.id not in core.manager.endpoint_status, core.manager.endpoint_status)
    # a tab's link
    choose(view, "daint")
    click(view.buttons["globus"])
    await until(core, lambda: top(user) is not None and "Link daint to a Globus collection" in text_of(top(user)), 3)
    form = top(user)
    check("Globus link… of a tab: its form (no name); logged in; what the site names for Globus is suggested, its id in the search field",
          field(form, "Name") is None and "Linked to a collection, the tab's transfers to and from other collections can go through Globus." in text_of(form)
          and text_of(by_testid(form, "globus-login-state")) == "● logged in to Globus" and button(form, "Log in again") is not None
          and f"The site suggests https://app.globus.org/file-manager?origin_id={SRC}: Search finds it." in text_of(form)
          and field(form, "Find the collection").value == SRC and button(form, "Remove the link") is None and button(form, "Add") is not None, text_of(form))
    click(button(form, "Search"))
    ok = await until(core, lambda: "Collection: CSCS scratch" in text_of(by_testid(form, "globus-chosen")))
    check("Search of an id: that one collection, chosen at once; the suggestion goes", ok and "The site suggests" not in text_of(form), text_of(form))
    type_in(field(form, "A folder on daint"), "/scratch/me")
    click(button(form, "Add"))
    ok = await until(core, lambda: "tab:daint" in core.manager.endpoint_store.links)
    check("Add: the link is stored (the folder in the collection: /), said to this browser", ok and core.manager.endpoint_store.links["tab:daint"] ==
          {"collection": SRC, "collection_name": "CSCS scratch", "needs_consent": True, "tab_path": "/scratch/me", "collection_path": "/"}
          and "daint is linked to CSCS scratch" in user.notify.messages, (core.manager.endpoint_store.links, user.notify.messages))
    await until(core, lambda: len(dialogs(user)) == 1 and "its collection needs your consent" in text_of(top(user)), 3)
    click(button(top(user), "Cancel"))
    await closed(user, core)
    ok = await until(core, lambda: rows_of(view)["daint"]["where"] == "daint · Globus: CSCS scratch")
    check("…the list shows the link in the tab's row", ok, rows_of(view)["daint"])
    click(view.buttons["globus"])
    await until(core, lambda: top(user) is not None and "Link daint" in text_of(top(user)), 3)
    form = top(user)
    check("the link again: its collection and folders, Save, and Remove the link", "Collection: CSCS scratch" in text_of(by_testid(form, "globus-chosen"))
          and field(form, "A folder on daint").value == "/scratch/me" and field(form, "…in the collection").value == "/" and button(form, "Save") is not None
          and button(form, "Remove the link") is not None)
    click(button(form, "Remove the link"))
    ok = await closed(user, core)
    check("Remove the link: gone, said", ok and core.manager.endpoint_store.links == {} and user.notify.messages[-1] == "daint is no longer linked to a Globus collection",
          user.notify.messages)
    check("nothing of this went to the terminal", core.xfer.notes == [], core.xfer.notes)
  simulate(core, scenario)
