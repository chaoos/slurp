"""The parts of the Transfers tab working together on one page (NiceGUI's simulated browser; each part has its own
tests, with the others stood in for: here none is): the list opens a transfer in its view, Edit… there opens the wizard
on it, Save shows in the view, its subtab and the list; the list's New transfer through the wizard, Add, its view, Run
now, its run, Delete; a subtab that closes ends what its view began. An endpoint's card in a transfer's view and the
wizard's ends open the endpoints' own dialogs over them (the form with its secrets, a test, the Globus login), and
follow what these did. The logins over the wizard: a tab's shared login, and your login of a direct route in its
terminal. What was typed into a secret's field is gone with its dialog."""
import gc
import logging
import os

import pytest

from endpointkit import SRC, button, closed, dialogs, field, globus_here, rclone_here, text_of as all_text, top, type_in
from nicekit import emit
from transferkit import shown, text_of, texts, to_transfers, until, with_tabs
from wizardkit import click, enter, files, text_of as wizard_text, tip

pytest.importorskip("nicegui")

from slurp.transfer import endpoints as E, globus as G, model as M, secrets as S  # noqa: E402

PASSED = {"done": True, "steps": {"facts": {"state": "ok", "text": "rsync 3.2.7 on Local"}}, "routes": {"same-fs": {"ok": True, "runs_on": ["detached"]}},
          "recommended": "same-fs", "remaining_bytes": 500005, "remaining_files": 2}
AK, SK, PW, CODE, TOKEN = "AKIA-typed-together", "sk/typed+together", "pass word together", "the-code-together", "the-token-together"
ASKS = 'printf "Password: "; read answer; test "$answer" = hunter2-together && echo "got it"'


def wizard_of(user):
  """The wizard that is open in the user's page (None: none)"""
  from slurp.web.transferwizard import Wizard
  return next((o for o in gc.get_objects() if isinstance(o, Wizard) and o.client is user.client and not o.closed
               and getattr(o, "dialog", None) is not None and not o.dialog.is_deleted and o.dialog.value), None)

async def the_wizard(user, core):
  """The wizard the page opened, once it is filled -> it"""
  await until(core, lambda: wizard_of(user) is not None, 3)
  w = wizard_of(user)
  if w is not None:
    await until(core, lambda: w.src_row["select"].options, 3)
  return w

async def view_of_transfer(core, panel, tid):
  """The view of the transfer's subtab, once the snapshot has its details"""
  name = f"transfer {tid}"
  await until(core, lambda: name in panel.views and (panel.entry(tid) or {}).get("details") is not None)
  return panel.views[name][2] if name in panel.views else None

def listeners(panel, uid=None, topic="transfers"):
  return len(panel.hub.subscribers.get((uid, topic), []))

def row_names(lst):
  return [texts(r["name"]) for r in lst.table.rows]


def test_the_list_a_transfers_view_and_the_wizard(check, core, tmp_path, monkeypatch):
  from test_pages import simulate
  from test_transfers_list import answer
  from slurp.web.transfers import label_of
  from slurp.web.transferview import TransferView
  monkeypatch.setenv("HOME", str(tmp_path))
  src, dst = files(tmp_path)
  with_tabs(core)
  t = core.transfer("copy", None, None, paths=[str(src)], path=str(dst), route="same-fs", runs_on="detached", plan=dict(PASSED))
  m = core.manager
  async def scenario(user, server):
    from nicegui import ui
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    lst, name = panel.list, f"transfer {t.id}"
    await until(core, lambda: row_names(lst) == ["copy"])
    # ---- the list → its view → Edit… → the wizard → Save → the view, its subtab, the list
    click(lst.open_button)
    view = await view_of_transfer(core, panel, t.id)
    check("Open of the row chosen: the transfer's own view in its subtab, with its details", isinstance(view, TransferView) and panel.subtabs.value == name
          and "copy" in text_of(view.head) and view.buttons["run"].enabled and view.buttons["edit"].visible, view and text_of(view.head))
    hearing = listeners(panel) # (who hears of the snapshot now: the panel, its list, this view)
    click(view.buttons["edit"])
    w = await the_wizard(user, core)
    labels = [e.text for e in w.dialog.descendants() if isinstance(e, ui.label)] if w is not None else []
    await until(core, lambda: w.save.button.enabled, 3)
    check("Edit… of its view: the wizard on it, as it is: its name, its ends and paths, its route; Save at once", w is not None and "Edit the transfer" in labels
          and w.editing.id == t.id and (w.src_id, w.dst_id, w.paths, w.dest_path) == ("local", "local", [str(src)], str(dst))
          and (w.name.value, w.route.value, w.runs_on.value) == ("copy", "same-fs", "detached") and w.save.button.enabled, (labels, w and tip(w.save)))
    check("…the endpoints are in the snapshot for it, the transfer's details too (its view is still the subtab shown)",
          core.transfers()["endpoints"] is not None and panel.entry(t.id)["details"] is not None and any(n.startswith("wizard") for n in panel.needs), panel.needs)
    click(w.goto[4])
    w.name.value = "copy, renamed"
    click(w.goto[2])
    w.bwlimit.value = "12"
    click(w.save)
    ok = await until(core, lambda: t.name == "copy, renamed" and w.dialog.is_deleted)
    check("Save: the transfer's settings, the wizard closed", ok and t.options.get("bwlimit") == "12" and t.state == "new" and wizard_of(user) is None, (t.name, t.options))
    ok = await until(core, lambda: "copy, renamed" in text_of(view.head) and panel.views[name][0].label == label_of("copy, renamed"))
    check("…its view says the new name, its subtab is labelled with it and still the one shown", ok and panel.subtabs.value == name
          and panel.views[name][2] is view, (text_of(view.head), panel.views[name][0].label))
    ok = await until(core, lambda: core.transfers()["endpoints"] is None)
    check("…the endpoints are no longer asked for, the wizard hears no more of the snapshot", ok and not any(n.startswith("wizard") for n in panel.needs)
          and listeners(panel) == hearing, (panel.needs, listeners(panel), hearing))
    # ---- the list's Edit…: Cancel leaves everything; Save opens its subtab
    panel.show("list")
    ok = await until(core, lambda: row_names(lst) == ["copy, renamed"])
    check("the list, shown again: its row has the new name", ok, row_names(lst))
    click(lst.edit_button)
    w = await the_wizard(user, core)
    check("Edit… of the list: the same wizard, on the row chosen", w is not None and w.editing.id == t.id and w.name.value == "copy, renamed")
    click(button(w.dialog, "Cancel"))
    ok = await until(core, lambda: w.closed and w.dialog.is_deleted)
    check("Cancel: nothing changed, the list stays the subtab shown", ok and t.name == "copy, renamed" and panel.subtabs.value == "list", panel.subtabs.value)
    click(lst.edit_button)
    w = await the_wizard(user, core)
    await until(core, lambda: w.save.button.enabled, 3)
    click(w.save)
    ok = await until(core, lambda: w.dialog.is_deleted and panel.subtabs.value == name)
    check("Save: its subtab is shown (the one there is: no second view of it)", ok and panel.views[name][2] is view and listeners(panel) == hearing,
          (panel.subtabs.value, listeners(panel), hearing))
    # ---- New transfer of the list, through the wizard: Add, its view, Run now, its run
    panel.show("list")
    click(next(b for b in lst.box.descendants() if isinstance(b, ui.button) and b.text.endswith("New transfer")))
    w = await the_wizard(user, core)
    check("New transfer: a new wizard, on this machine (as the terminal's from its Transfers tab)", w is not None and w.editing is None and w.src_id == "local"
          and w.paths == [], w and w.src_id)
    enter(w.src_path, str(src))
    await until(core, lambda: w.paths == [str(src)])
    w.dst_row["select"].value = "local"
    await until(core, lambda: w.dst_id == "local", 2)
    w.dst_path.value = str(tmp_path / "second")
    await until(core, lambda: w.dest_path == str(tmp_path / "second"))
    for _ in range(3):
      click(w.next)
    ok = await until(core, lambda: w.step == 3 and w.plan.get("done") and w.route.value == "same-fs", 40)
    check("its check, done: the same filesystem is the route", ok, w.plan)
    click(w.next)
    w.name.value = "second"
    click(w.add)
    ok = await until(core, lambda: len(m.transfers) == 2 and f"transfer {m.transfers[-1].id}" in panel.views, 5)
    new = m.transfers[-1]
    second = await view_of_transfer(core, panel, new.id)
    check("Add: the transfer is the app's, not started; its own view opens in its subtab, the one shown", ok and new.name == "second" and new.state == "new"
          and isinstance(second, TransferView) and panel.subtabs.value == f"transfer {new.id}" and "second" in text_of(second.head)
          and "NOT STARTED" in text_of(second.status), (panel.subtabs.value, second and text_of(second.status)))
    await until(core, lambda: second.buttons["run"].enabled, 3)
    click(second.buttons["run"])
    ok = await until(core, lambda: new.state == "done", 60)
    check("Run now in its view: the app runs it, the files are copied", ok and sorted(os.listdir(tmp_path / "second" / "run42")) == ["b.txt", "sub"],
          (new.state, new.message, new.log[-3:]))
    ok = await until(core, lambda: "DONE" in text_of(second.status) and second.buttons["runs"].text.startswith("ran 1 time"))
    check("…its view follows: done, ran 1 time", ok, (text_of(second.status), second.buttons["runs"].text))
    click(second.buttons["runs"])
    check("its runs, in the subtab; ← Back: the transfer again", second.mode == "runs" and not shown(second.box))
    second.show_mode("details")
    panel.show("list")
    row = next(r for r in lst.table.rows if r["id"] == new.id)
    check("the list: its row says done", "done" in texts(row["state"]) and row_names(lst) == ["copy, renamed", "second"], row)
    # ---- a subtab that closes ends what its view began
    drawn = []
    refresh = second.refresh
    second.refresh = lambda: (drawn.append(1), refresh())[1]
    panel.show(new.id)
    await until(core, lambda: core.transfer_viewers.get(panel.viewer, ((),))[0] == (new.id,) and new.id in m.shown)
    before = listeners(panel)
    check("its subtab shown: the app looks at it (its details, its run)", new.id in m.shown and panel.entry(new.id)["details"] is not None, core.transfer_viewers)
    panel.close_view(f"transfer {new.id}")
    ok = await until(core, lambda: new.id not in m.shown and core.transfer_viewers.get(panel.viewer, ((),))[0] != (new.id,))
    check("✕ of its subtab: the transfer stays, the app no longer looks at it for this browser, the view hears no more of the snapshot",
          ok and m.get(new.id) is new and f"transfer {new.id}" not in panel.views and listeners(panel) == before - 1, (listeners(panel), before))
    del drawn[:]
    new.message = "changed after its subtab closed"
    m.changed(new)
    await until(core, lambda: False, 1.3)
    second.tick()
    check("…and draws nothing more (neither on a change nor each second)", drawn == [], drawn)
    # ---- Delete in its view: gone everywhere
    panel.show(t.id)
    await until(core, lambda: panel.subtabs.value == name)
    click(view.buttons["delete"])
    await answer(user, core, "Delete")
    ok = await until(core, lambda: m.get(t.id) is None and name not in panel.views and row_names(lst) == ["second"])
    check("Delete in a transfer's view: gone from the app, its subtab closed, the list shown without it", ok and panel.subtabs.value == "list", (panel.subtabs.value, row_names(lst)))
  simulate(core, scenario)


def test_the_endpoints_dialogs_over_a_view_and_the_wizard(check, core, tmp_path, monkeypatch, caplog):
  from nicegui import app
  from test_pages import simulate
  from test_transfer_page import card
  caplog.set_level(logging.DEBUG)
  monkeypatch.setenv("HOME", str(tmp_path))
  answers, seen = [], []
  rclone_here(monkeypatch, answers, seen)
  globus_here(monkeypatch, CODE, TOKEN)
  local, daint, jureca = with_tabs(core)
  m = core.manager
  store = m.endpoint_store
  store.add(E.EndpointDef("b1", "bucket", "s3", {"bucket": "results", "region": "eu"}, ["access_key", "secret_key"]))
  store.add(E.EndpointDef("s1", "share", "smb", {"host": "nas.example.org", "share": "data", "user": "me"}, ["password"]))
  store.add(E.EndpointDef("g1", "alps", "globus", {"collection": SRC, "collection_name": "CSCS scratch", "path": "/data"}, []))
  t = M.Transfer(M.new_id(), "to the bucket", {"endpoint": E.tab_id(daint), "name": "daint", "tab": M.tab_ref(daint), "paths": ["/data/run"]},
                 {"endpoint": "b1", "name": "bucket", "path": "runs/1"}, route="rclone-here", runs_on="slurp")
  m.add(t)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    panel.open_transfer(t.id)
    view = await view_of_transfer(core, panel, t.id)
    # ---- a card of a transfer's view → the endpoint's form → back in the view
    await until(core, lambda: card(view, "dst")[2] is not None)
    dst = card(view, "dst")
    check("an S3 endpoint without its keys, on its card: not set up, Edit…; Run now waits for it", dst[0].startswith("Destination  ○ not set up") and dst[2] == "⇄ Edit…"
          and view.buttons["run"].tip.text.startswith("first bucket: "), (dst, view.buttons["run"].tip.text))
    click(view.cards["dst"][2])
    await until(core, lambda: top(user) is not None and "bucket" in all_text(top(user)), 3)
    form = top(user)
    check("Edit… of the card: the endpoint's own form, a dialog that asks, over the transfer's view", form is not None and form.props.get("no-backdrop-dismiss") is True
          and field(form, "Access key") is not None and field(form, "Secret key") is not None and panel.subtabs.value == f"transfer {t.id}", form and all_text(form))
    secret_fields = [field(form, "Access key"), field(form, "Secret key")]
    type_in(secret_fields[0], AK)
    type_in(secret_fields[1], SK)
    click(button(form, "Save"))
    ok = await closed(user, core)
    check("Save: its keys in the keyring of the machine slurp runs on; the form closed", ok and S.get(S.user("b1", "access_key")) == AK
          and S.get(S.user("b1", "secret_key")) == SK, dialogs(user))
    ok = await until(core, lambda: card(view, "dst")[0].startswith("Destination  ● connected"), 5)
    await until(core, lambda: False, 0.3)
    check("…it is tested, once (rclone, on the machine slurp runs on, with its keys: the view's own test of an endpoint not tested yet and the form's test "
          "after Save are one), and the card follows: connected, no button; Run now can",
          ok and card(view, "dst")[2] is None and view.buttons["run"].enabled and len(seen) == 1 and not seen[0]["main"]
          and not view.buttons["run"].tip.text.startswith("first"), (card(view, "dst"), view.buttons["run"].tip.text, len(seen)))
    check("what was typed went with the form: its fields are deleted, no element of the page has it", all(f.is_deleted for f in secret_fields)
          and not any(f in user.client.elements.values() for f in secret_fields))
    # ---- a card's Connect: the endpoints' own (a test, asked by the app)
    m.endpoint_status["b1"] = ("failed", "the bucket does not answer")
    m.changed(t)
    ok = await until(core, lambda: card(view, "dst")[2] == "⇄ Connect")
    click(view.cards["dst"][2])
    ok = ok and await until(core, lambda: len(seen) == 2 and card(view, "dst")[0].startswith("Destination  ● connected"), 5)
    check("an endpoint that failed: Connect on its card tests it again; connected, no dialog", ok and dialogs(user) == [], (card(view, "dst"), len(seen)))
    # ---- the wizard's end → Edit… (its form over the wizard) → back in the wizard
    click(view.buttons["edit"])
    w = await the_wizard(user, core)
    check("Edit… of the view: the wizard, its destination the bucket, connected", w is not None and w.dst_id == "b1"
          and wizard_text(w.dst_row["state"]).startswith("● S3: connected") and not shown(w.dst_row["connect"]), w and wizard_text(w.dst_row["state"]))
    click(w.goto[1])
    w.dst_row["select"].value = "s1"
    await until(core, lambda: w.dst_id == "s1" and shown(w.dst_row["connect"]), 3)
    check("another end chosen, one that is not set up: Edit…", w.dst_row["connect"].text.endswith("Edit…") and "not set up" in wizard_text(w.dst_row["state"]),
          wizard_text(w.dst_row["state"]))
    click(w.dst_row["connect"])
    await until(core, lambda: len(dialogs(user)) == 2, 3)
    form = top(user)
    check("Edit…: the endpoint's form over the wizard, which stays as it is", len(dialogs(user)) == 2 and form is not w.dialog and field(form, "Password") is not None
          and field(form, "Server").value == "nas.example.org" and w.dialog.value and w.step == 1 and w.dst_id == "s1", [all_text(d)[:40] for d in dialogs(user)])
    password = field(form, "Password")
    type_in(password, PW)
    click(button(form, "Save"))
    ok = await closed(user, core, 1)
    check("Save: its password in the keyring; the form closed, the wizard open", ok and S.get(S.user("s1", "password")) == PW and dialogs(user) == [w.dialog]
          and password.is_deleted, dialogs(user))
    ok = await until(core, lambda: wizard_text(w.dst_row["state"]).startswith("● SMB: connected"), 5)
    check("…the wizard follows: its end is connected, no button; its list says so", ok and not shown(w.dst_row["connect"])
          and w.dst_row["select"].options["s1"] == "share  (SMB)" and w.step == 1, (wizard_text(w.dst_row["state"]), w.dst_row["select"].options))
    # ---- a Globus end → its login (over the wizard) → back in the wizard
    w.dst_row["select"].value = "g1"
    await until(core, lambda: w.dst_id == "g1" and shown(w.dst_row["connect"]), 3)
    check("a Globus endpoint without a login: Log in", w.dst_row["connect"].text.endswith("Log in"), (w.dst_row["connect"].text, wizard_text(w.dst_row["state"])))
    click(w.dst_row["connect"])
    await until(core, lambda: len(dialogs(user)) == 2 and field(top(user), "the code Globus shows after the login") is not None, 3)
    login = top(user)
    check("Log in: the Globus login over the wizard", login is not w.dialog and "Log in to Globus" in all_text(login) and w.dialog.value, all_text(login)[:200])
    code = field(login, "the code Globus shows after the login")
    type_in(code, CODE)
    emit(code, "keydown.enter", {})
    ok = await closed(user, core, 1)
    check("the code pasted: logged in (the login in the keyring), its dialog closed, the wizard open", ok and S.get(G.TOKEN) == TOKEN and dialogs(user) == [w.dialog]
          and code.is_deleted, dialogs(user))
    ok = await until(core, lambda: wizard_text(w.dst_row["state"]).startswith("● Globus: connected"), 5)
    check("…and the wizard follows: connected (the endpoint was tested after the login)", ok and not shown(w.dst_row["connect"]), wizard_text(w.dst_row["state"]))
    check("the wizard still needs the endpoints, the forms no longer", [n for n in panel.needs if not n.startswith("wizard")] == [] and len(panel.needs) == 1, panel.needs)
    click(button(w.dialog, "Cancel"))
    ok = await until(core, lambda: w.closed and core.transfers()["endpoints"] is None)
    check("Cancel: the transfer as it was (its destination the bucket), the endpoints no longer asked for", ok and t.dest["endpoint"] == "b1" and panel.needs == set(),
          (t.dest, panel.needs))
    # ---- the Endpoints subtab beside them: who uses an endpoint
    panel.show("endpoints")
    await until(core, lambda: panel.endpoints is not None and any(r["title"] == "bucket" for r in panel.endpoints.table.rows), 3)
    rows = {r["title"]: r for r in panel.endpoints.table.rows}
    check("the Endpoints subtab: the three, connected; the bucket used by the transfer", all(texts(rows[n]["state"]).startswith("● connected") for n in ("bucket", "share", "alps"))
          and "1" in str(rows["bucket"].get("users", rows["bucket"])), {n: texts(r["state"]) for n, r in rows.items()})
    await until(core, lambda: False, 0.3)
    everywhere = {"the snapshot": repr(core.transfers()), "what this browser was told": repr(user.notify.messages), "the terminal's notes": repr(core.xfer.notes),
                  "the log": caplog.text, "the store's file": open(store.path).read(), "NiceGUI's storage": repr((dict(app.storage.general), app.storage._users)),
                  "the page": repr([(e.props, getattr(e, "text", "")) for e in user.client.elements.values()])}
    for where, text in everywhere.items():
      check(f"no secret in {where}", not any(secret in text for secret in (AK, SK, PW, CODE, TOKEN)), where)
  simulate(core, scenario)


def test_the_logins_over_the_wizard(check, core, tmp_path, monkeypatch):
  from nicegui import ui
  from test_transfer_login import dialogs as terminals, simulate
  from wizardkit import at_route
  monkeypatch.setenv("HOME", str(tmp_path))
  src, dst = files(tmp_path)
  local, daint, jureca = with_tabs(core)
  written = []
  monkeypatch.setattr(ui.xterm, "write", lambda self, data: written.append(data))
  monkeypatch.setattr(ui.xterm, "run_terminal_method", lambda self, name, *args, **kw: written.append((name, *args)))
  typed = lambda: "".join(x for x in written if isinstance(x, str))
  asked, done, checks = [], [], []
  async def login_parts(transfer):
    asked.append(transfer)
    return {"uid": 10, "cluster": "Local", "command": ["sh", "-c", ASKS], "other": "Local"}
  monkeypatch.setattr(core, "transfer_login_parts", login_parts)
  async def login_done(transfer, ok):
    done.append((getattr(transfer, "id", transfer), ok))
  monkeypatch.setattr(core, "transfer_login_done", login_done)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel = await to_transfers(user, core)
    w = await at_route(user, core, src, dst)
    real = core.transfer_check
    async def transfer_check(draft, report, finished):
      checks.append((draft.id, draft.route, dict(draft.options)))
      return await real(draft, report, finished)
    monkeypatch.setattr(core, "transfer_check", transfer_check, raising=False)
    # ---- your login of a direct route: its terminal, over the wizard
    w.plan["routes"]["direct-push"] = {"ok": False, "why": "Permission denied (publickey)", "keyable": True, "askable": True, "rrsync": True, "runs_on": ["detached"]}
    w.show_plan()
    w.route.value = "direct-push"
    w.login.value = "you"
    check("a direct route with your login now: Log in now…", shown(w.login_row) and w.login_state.text.startswith("not open yet"), w.login_state.text)
    click(button(w.dialog, "Log in now…"))
    ok = await until(core, lambda: len(terminals(user)) == 1 and "Password: " in typed(), 5)
    dialog = terminals(user)[0] if terminals(user) else None
    check("Log in now…: the login terminal in its dialog over the wizard, for the wizard's draft; the login asks", ok and len(asked) == 1
          and (asked[0].id, asked[0].route, asked[0].options) == (w.tid, "direct-push", {"login": "you"}) and w.dialog.value and w.step == 3, (asked, typed()))
    check("…only its buttons close it (Esc is the terminal's); the wizard under it closes by its buttons or Esc", dialog.props.get("no-esc-dismiss") is True
          and dialog.props.get("no-backdrop-dismiss") is True and w.dialog.props.get("no-backdrop-dismiss") is True and w.dialog.props.get("no-esc-dismiss") is None,
          (dialog.props, w.dialog.props))
    term = next(x for x in dialog.descendants() if isinstance(x, ui.xterm))
    emit(term, "data", "\x1b")
    await until(core, lambda: False, 0.2)
    check("Esc goes to the terminal: both stay open", terminals(user) == [dialog] and w.dialog.value and not w.closed and done == [])
    before = len(checks)
    emit(term, "data", "\x7fhunter2-together\r")
    ok = await until(core, lambda: done == [(w.tid, True)] and terminals(user) == [], 8)
    check("answered: logged in, its dialog closes itself, the app is told; the wizard is as it was", ok and "got it" in typed() and w.dialog.value and w.step == 3
          and w.route.value == "direct-push" and w.login.value == "you", (done, typed()))
    ok = await until(core, lambda: len(checks) > before, 5)
    check("…and its route is checked again (through your login)", ok and checks[-1] == (w.tid, "direct-push", {"login": "you"}), checks)
    await until(core, lambda: w.plan.get("done"), 40)
    check("nothing of what was typed is kept by the page", "hunter2-together" not in repr([(e.props, getattr(e, "text", "")) for e in user.client.elements.values()]))
    # ---- a tab's shared login, over the wizard
    click(w.goto[1])
    w.dst_row["select"].value = "tab:jureca"
    await until(core, lambda: w.dst_id == "tab:jureca", 2)
    import types
    jureca.connection = types.SimpleNamespace(ready=False, state="connecting", wanted=True, latency=None, home="")
    core.rows[2] = dict(core.rows[2], login={"may_need_user": True})
    ok = await until(core, lambda: shown(w.dst_row["login"]), 3)
    check("a tab whose login waits for you: Log in in its tab", ok and "needs you" in wizard_text(w.dst_row["state"]), wizard_text(w.dst_row["state"]))
    core.login = {"session": 7, "snapshot": b"(jureca) Password: ", "size": (80, 24), "done": False, "code": None, "title": "Login to jureca"}
    hearing = listeners(panel, 12, "login")
    click(w.dst_row["login"])
    ok = await until(core, lambda: len(dialogs(user)) == 2 and ("login_view", 12) in core.calls, 3)
    over = top(user)
    check("Log in in its tab: the tab's shared login in a dialog over the wizard, which hears of the tab's logins", ok and over is not w.dialog
          and listeners(panel, 12, "login") == hearing + 1 and "(jureca) Password: " in typed() and w.dialog.value, (listeners(panel, 12, "login"), hearing))
    click(button(over, "Close"))
    ok = await until(core, lambda: over.is_deleted and ("login_unview",) in core.calls, 3)
    check("Close: it hears no more of them (its subscription ended with it, not with the page)", ok and listeners(panel, 12, "login") == hearing
          and w.dialog.value and w.step == 1, listeners(panel, 12, "login"))
    views = core.calls.count(("login_view", 12))
    server.push(12, "login", ("new", None)) # (a new login of the tab, later)
    await until(core, lambda: False, 0.3)
    check("…a later login of the tab is not drawn into it", core.calls.count(("login_view", 12)) == views, core.calls)
    click(button(w.dialog, "Cancel"))
    await until(core, lambda: w.closed)
  simulate(core, scenario)
