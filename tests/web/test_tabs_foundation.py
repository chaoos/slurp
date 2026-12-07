"""The tabs themselves in a browser, the foundation of M5's stage 1 (web/tabs.py, the stubs of its parts, the hooks in
web/view.py, the note in web/login.py): + and ✕ in the header and the click on the connection's words reach the parts;
what someone did to a tab is shown in every browser with who did it; a tab added for a page is shown with its login;
Reconnect from a page shows the tab's login there; the tab's shared login says that Cloudflare carries what is typed.
The app's commands over the stand-in app (fake_tabs.py): the form's data, Browse…'s listing (names only), the check's
command, a tab added, saved (looked at again), closed (asked, refused), the connection window's snapshot."""
import sys

import pytest

from endpointkit import by_testid, click
from nicekit import emit
from tabskit import came_through, notes, opened, said, ssh_home, tab_buttons, until, values, with_tabs

pytest.importorskip("nicegui")

from slurp import sshform as SF  # noqa: E402


def test_the_header_reaches_the_parts(check, core, monkeypatch, tmp_path):
  from endpointkit import button, closed, dialogs, field, opened as dialog_opened, text_of, type_in
  from test_pages import simulate, tab_labels
  ssh_home(tmp_path, monkeypatch)
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    came_through(user, server, "w1")
    check("+ once in the header, a ✕ in each tab (not in Transfers)", len(tab_buttons(user, "+")) == 1 and len(tab_buttons(user, "✕")) == 3
          and tab_labels(user) == ["Local", "daint ●", "jureca ○"], (tab_buttons(user, "+"), tab_labels(user)))
    check("the server knows which tab the page shows (who else shows a tab: asked when one is closed)", server.showing == {user.client.id: 11}, server.showing)
    click(tab_buttons(user, "+")[0])
    form = await dialog_opened(user, core)
    check("+: the form of a new tab (web/sshform.py), which asks", by_testid(form, "ssh-form") is not None and text_of(form).startswith(SF.NEW_TITLE)
          and button(form, "Add") is not None and form.props.get("no-backdrop-dismiss") is True, text_of(form)[:80])
    type_in(field(form, "SSH destination"), "eiger")
    click(button(form, "Add"))
    await until(core, lambda: view.shown not in (10, 11, 12), 3)
    await closed(user, core)
    uid = view.shown
    check("…Add: the tab it added is shown in this browser, with its login at once (it asked); the form is gone", dialogs(user) == []
          and view.rows[uid]["name"] == "eiger" and view.panels[uid].asked and view.tabs.value == str(uid) and tab_labels(user)[-1] == "eiger ○",
          (dialogs(user), view.shown, tab_labels(user)))
    check("…the terminal keeps showing what it shows; the tab logs in", ("add_cluster", "eiger", False) in core.calls and ("connect", uid) in core.calls, core.calls)
    check("…every view hears who added it (this browser too: its answer)", notes(user)[-1] == "tab eiger added from a browser (through web link w1): ssh eiger"
          and core.xfer.notes[-1][:3] == ("tab eiger added from a browser (through web link w1): ssh eiger", "information", "eiger"), (notes(user), core.xfer.notes))
    check("…the server follows the tab shown", server.showing[user.client.id] == uid)
    emit(tab_buttons(user, "✕")[1], "click.stop", {})
    question = await dialog_opened(user, core)
    check("✕ of a tab: its question (web/tabsbar.py), for that tab; the click does not choose the tab", by_testid(question, "tab-close-question") is not None
          and text_of(question).startswith("Close the tab daint?") and button(question, "Close tab") is not None and view.shown == uid, text_of(question))
    click(button(question, "No"))
    await closed(user, core)
    check("…No: the tab stays", 11 in view.rows and 11 in core.clusters)
    click(view.connection)
    window = await dialog_opened(user, core)
    await until(core, lambda: "eiger" in text_of(window), 2)
    check("a click on the connection's words: the window of the tab shown (web/connwindow.py)", by_testid(window, "conn-window") is not None
          and "eiger" in text_of(by_testid(window, "conn-title")) and core.conn_viewers == {(user.client.id, "connection"): uid}, (text_of(window)[:80], core.conn_viewers))
    click(button(window, "Close"))
    await closed(user, core)
    await until(core, lambda: core.conn_viewers == {}, 2)
    view.tabs.set_value("transfers")
    await until(core, lambda: view.in_transfers, 2)
    click(view.connection)
    await until(core, lambda: False, 0.2)
    check("…none while it shows Transfers (which no page shows as a tab)", dialogs(user) == [] and core.conn_viewers == {} and server.showing[user.client.id] is None,
          (dialogs(user), server.showing))
    why = await core.tab_close(uid, by="")
    await until(core, lambda: uid not in view.rows, 2)
    check("a tab closed: gone from the page, said with who closed it", why == "" and uid not in view.rows and notes(user)[-1] == "tab eiger closed from a browser"
          and len(tab_buttons(user, "✕")) == 3, (why, notes(user)))
  simulate(core, scenario)


def test_the_forms_commands(check, core, monkeypatch, tmp_path):
  from test_pages import simulate
  home = ssh_home(tmp_path, monkeypatch, "Host daint\n  HostName daint.alps.cscs.ch\n  User me\n\nHost eiger*\n  User me\n")
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    await opened(user, server, core)
    form = await core.ssh_form()
    check("a new tab's form: empty, the Hosts of ~/.ssh/config of the machine slurp runs on, the sites' clusters, the names taken",
          form["uid"] is None and form["title"] == "A new SSH connection" and form["values"] == SF.empty_values() and form["hosts"] == ["daint"]
          and form["hint"].endswith(" Yours: daint") and form["mark"] is None and form["names"] == ["Local", "daint", "jureca"]
          and any(c["id"] == "cscs-alps/daint" for c in form["sites"]) and "config" not in form, {k: v for k, v in form.items() if k != "sites"})
    monkeypatch.setattr(SF.sshsetup, "effective_config", lambda destination, full: ({"user": ["me"], "hostname": ["daint.alps.cscs.ch"], "port": ["22"]}, ""))
    form = await core.ssh_form(11)
    check("a tab's: its values, its mark, the other tabs' names, what applies (the block of ~/.ssh/config, ssh -G); no sites",
          form["title"] == "The SSH connection daint" and form["values"]["destination"] == "daint" and not form["full"] and form["mark"] == SF.mark(daint)
          and form["names"] == ["Local", "jureca"] and form["sites"] == [] and "Host daint\n  HostName daint.alps.cscs.ch\n  User me" in SF.plain(form["config"])
          and "me@daint.alps.cscs.ch port 22" in SF.plain(form["config"]), form)
    check("…the local tab has none, as in the terminal; a closed tab: said", (await core.ssh_form(10)) == {"error": "Local is the machine slurp runs on: it has no SSH connection"}
          and (await core.ssh_form(99)) == {"error": "its tab is closed"})
    site = await core.ssh_site("cscs-alps/daint", "me")
    check("a site's cluster: what it fills in, what it needs, in a page's words", site["fill"]["host"] and site["fill"]["name"] == "daint"
          and site["name"][0][1] == "bold" and "login pane" not in SF.plain(site["info"]) and (await core.ssh_site("no/such"))["error"], site)
    listing = await core.ssh_browse()
    check("Browse…: ~/.ssh of the machine slurp runs on, names only (nothing of a key)", listing["shown"] == "~/.ssh"
          and listing["entries"] == [("config", False), ("id_ed25519", False), ("id_ed25519.pub", False)] and listing["current"] == ""
          and "PRIVATE KEY" not in repr(listing), listing)
    check("…a directory asked for; one that is not there; what a page sent that is no path", (await core.ssh_browse(str(home)))["entries"] == [(".ssh", True)]
          and "error" in await core.ssh_browse(str(home / "nope")) and (await core.ssh_browse("a\x1bb")) == {"error": "a field has a character that is not text"})
    check("…the file chosen", await core.ssh_browse_chosen("~/.ssh/nope", str(home / ".ssh" / "id_ed25519")) == "~/.ssh/id_ed25519")
    found = await core.ssh_validate(values(name="jureca", host="h", port="x", identities="~/.ssh/nope"), "Add")
    check("Add: what keeps it from being taken, and the marks (an identity file that is not there)", found["errors"] == [
      "the port x is no port number (1 to 65535)", "a tab is called jureca already"] and found["missing"] == ["identities"] and found["marks"]["identities"][1]
          and found["said"] == "Add: ~/.ssh/nope does not exist on the machine slurp runs on (marked red). Add anyway: click it again", found)
    found = await core.ssh_validate(values(name="jureca", destination="jureca"), "Add", uid=12)
    check("…a tab's own name is not taken; Test does not ask for the name", found["errors"] == [] and found["said"] == ""
          and (await core.ssh_validate(values(name="jureca", destination="x"), "Test"))["errors"] == [], found)
    check("the marks as the form is typed", (await core.ssh_marks(values(identities="~/.ssh/id_ed25519.pub")))["missing"] == ["identities"]
          and (await core.ssh_marks(values(identities="~/.ssh/id_ed25519"))) == {"marks": {k: (False, False, "") for k in SF.requirable()}, "missing": []})
    test = await core.ssh_check(values(destination="daint", pre_login="sign"))
    check("Test: the check's command, for a terminal of the page", test["what"] == "daint" and test["title"] == "Check of the connection to daint"
          and test["argv"][:3] == [sys.executable, "-m", "slurp.cluster.sshcheck"] and '"pre_login": "sign"' in test["argv"][3], test)
    check("…the machine slurp runs on: nothing to check; a setting that is none: said; a tab's", await core.ssh_check(values()) == {"nothing": SF.NOTHING_TO_CHECK}
          and await core.ssh_check(values(host="h", port="x")) == {"error": "the port x is no port number (1 to 65535)"}
          and (await core.tab_check(12))["what"] == "jureca" and "error" in await core.tab_check(10))
    check("what a page sends is checked: no form, a field that is no text", await core.tab_add("x") == {"error": "no form"}
          and await core.tab_add(values(pre_login="a\nb")) == {"error": "a field has a character that is not text"}
          and await core.tab_add({**values(), "host": 5}) == {"error": "a field has a character that is not text"})
  simulate(core, scenario)


def test_the_identity_files_are_looked_at_in_a_thread(check, core, monkeypatch, tmp_path):
  """Add, Save and Test of a form stat the identity files typed (a path under a mount that hangs would stop every
  page): in a thread, never on NiceGUI's loop, what is said of them too"""
  import threading
  from test_pages import simulate
  ssh_home(tmp_path, monkeypatch)
  with_tabs(core)
  looked, real = [], SF.field_problem
  monkeypatch.setattr(SF, "field_problem", lambda key, value: looked.append((key, threading.get_ident())) or real(key, value))
  async def scenario(user, server):
    loop = threading.get_ident()
    found = await core.ssh_validate(values(destination="x", identities="~/.ssh/nope"), "Add")
    check("Add with an identity file that is not there: said", found["said"].startswith("Add: ~/.ssh/nope does not exist"), found)
    check("…it was looked at in a thread only, never on the loop", any(key == "identities" for key, _ in looked)
          and all(thread != loop for _, thread in looked), (loop, looked))
    looked.clear()
    await core.ssh_marks(values(identities="~/.ssh/nope"))
    check("…the marks as the form is typed too", looked and all(thread != loop for _, thread in looked), (loop, looked))
  simulate(core, scenario)


def test_ssh_reads_the_tests_config_only(check, monkeypatch, tmp_path):
  """What the form's looks run of ssh (ssh -G: what applies) reads the test's ~/.ssh/config, not the user's"""
  ssh_home(tmp_path, monkeypatch, config="Host only-in-the-test\n  HostName 192.0.2.7\n  Port 2207\n")
  conf = SF.config_look("only-in-the-test", {})["conf"]
  check("ssh -G of a Host of the test's config: its settings", conf is not None and conf.get("hostname") == ["192.0.2.7"]
        and conf.get("port") == ["2207"], conf and (conf.get("hostname"), conf.get("port")))


def test_add_save_close(check, core, monkeypatch, tmp_path):
  from test_pages import simulate
  ssh_home(tmp_path, monkeypatch) # (its forms look at ~/.ssh/config and run ssh -G: the test's, not the user's)
  local, daint, jureca = with_tabs(core)
  core.rows[1] = dict(core.rows[1], in_tui=True)
  async def scenario(user, server):
    view = await opened(user, server, core)
    came_through(user, server, "w1")
    check("a name another tab has: refused, nothing added", await core.tab_add(values(destination="x", name="daint"), by="w1") == {"error": "a tab is called daint already"}
          and len(core.rows) == 3)
    added = await core.tab_add(values(host="eiger.cscs.ch", user="me", options="ProxyCommand=nc %h %p", pre_login="cscs-key sign"), by="w1")
    await until(core, lambda: added.get("uid") in view.rows, 2)
    text = "tab me@eiger.cscs.ch added from a browser (through web link w1): ssh me@eiger.cscs.ch; Run before login: cscs-key sign; ProxyCommand: nc %h %p"
    check("a tab with commands, added from a browser: every view sees them, as a warning", added["name"] == "me@eiger.cscs.ch"
          and core.xfer.said[-1] == ("me@eiger.cscs.ch", text, "warning", 10, "w1") and notes(user)[-1] == text and core.xfer.notes[-1][0] == text, core.xfer.said)
    check("…the local machine: an empty form", (await core.tab_add(values(), by=""))["name"] == "Local" and said(core)[-1] == "tab Local added from a browser: the machine slurp runs on")
    # ---- a tab's settings
    form = await core.ssh_form(12)
    saved = await core.tab_save(12, {**form["values"], "pre_login": "sign"}, form["mark"], by="w1")
    check("Save: the tab has them; every view hears what changed", saved["ok"] and not saved["same"] and jureca.pre_login == "sign" and said(core)[-1]
          == "the SSH settings of the tab jureca were changed from a browser (through web link w1): Run before login: sign", (saved, said(core)[-1]))
    again = await core.tab_save(12, {**form["values"], "pre_login": "other"}, form["mark"], by="")
    check("another view's Save with the mark it opened with: changed meanwhile, nothing saved (the form stays)", again == {
      "error": "the SSH settings of jureca were changed meanwhile (elsewhere): close the form and open it again", "changed": True}
          and jureca.pre_login == "sign", again)
    told = len(core.xfer.said)
    same = await core.tab_save(12, {**form["values"], "pre_login": "sign"}, saved["mark"], by="")
    check("the same again: saved, nothing changed, nobody told", same["ok"] and same["same"] and len(core.xfer.said) == told, same)
    check("refused: a name another tab has, no destination, a closed tab", (await core.tab_save(12, {**form["values"], "name": "daint"}, saved["mark"]))["error"] == "a tab is called daint already"
          and (await core.tab_save(12, values(), saved["mark"]))["error"] == SF.NO_DESTINATION and await core.tab_save(99, values(), "") == {"error": "its tab is closed"})
    daint.connection.destination, daint.connection.ssh_options, daint.connection.pre_login, daint.connection.pre_login_fallback = "daint", [], "", False
    form = await core.ssh_form(11)
    await core.tab_save(11, {**form["values"], "name": "Alps"}, form["mark"], by="w1")
    await until(core, lambda: view.rows[11]["name"] == "Alps", 2)
    check("a tab renamed: the pages follow at once", view.rows[11]["name"] == "Alps" and said(core)[-1].endswith(": now called Alps"), (view.rows[11], said(core)[-1]))
    # ---- closing
    asked = await core.tab_close_question(11, user.client.id)
    check("✕: the terminal's question, and who else shows the tab (this page is not counted)", asked["name"] == "Alps" and asked["question"] == (
      "Close the tab Alps?", "This ends its SSH session and its job list. It closes in every view: in slurp's terminal and in every browser, with the shells "
      "and subtabs each has open in it (slurp's terminal shows it now).", "Close tab"), asked)
    server.showing["other-page"] = 11
    core.xfer.close_ends[11] = {"shells": 2, "transfers": 1}
    asked = await core.tab_close_question(11, user.client.id)
    check("…another page shows it too; the terminal's shells and the transfers under way", "its 2 shells in slurp's terminal and the connection of 1 transfer under way" in asked["question"][1]
          and asked["question"][1].endswith("(slurp's terminal shows it now and 1 other page of the web UI shows it)."), asked)
    core.xfer.unsaved[11] = ["job.sh"]
    refused = "Alps is not closed: job.sh has unsaved changes in slurp's terminal (save or close there first)"
    check("unsaved edits in slurp's terminal in that tab: refused, also when asked to close all the same", await core.tab_close_question(11) == {"refused": refused, "name": "Alps"}
          and await core.tab_close(11, by="w1") == refused and 11 in core.clusters)
    core.xfer.unsaved.clear()
    check("closed: every view hears who did it; again: closed already", await core.tab_close(11, by="w1") == "" and said(core)[-1] == "tab Alps closed from a browser (through web link w1)"
          and await core.tab_close(11) == "its tab is closed" and await core.tab_close_question(11) == {"error": "its tab is closed"}, said(core)[-1])
    await until(core, lambda: 11 not in view.rows, 2)
    check("…the page shows another tab", 11 not in view.rows and view.shown in view.rows, view.shown)
  simulate(core, scenario)


def test_reconnect_disconnect_and_the_window(check, core):
  from test_pages import simulate
  from slurp.web import tabs
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    came_through(user, server, "w1")
    view.tabs.set_value("10")
    check("a window nobody shows: no snapshot", core.connection(12) is None)
    heard = []
    end = tabs.subscribe_connection(view, 12, lambda: heard.append(core.connection(12)))
    snapshot = await core.connection_shown((user.client.id, "connection"), 12)
    check("the window opens: its snapshot (plain, to read only), a tab without a session", snapshot is core.connection(12) and snapshot["name"] == "jureca"
          and snapshot["state"] == "new" and snapshot["level"] == "warn" and snapshot["rows"][0] == ("Status", (("not connected", "dim"),))
          and snapshot["buttons"] == {"check": True, "reconnect": True, "disconnect": True, "settings": True}
          and snapshot["showing"] == {"terminal": False, "browsers": 0}, snapshot)
    await until(core, lambda: len(heard) >= 2, 3)
    rows = dict(core.connection(12)["rows"])
    check("…what it asked of the machine comes in a moment (ssh -G), published by the tab's topic", heard and rows.get("Destination") == (("jureca → me@daint.alps.cscs.ch:22", ""),), rows)
    with view.area: # (as a click's handler: in the page's context)
      why = await tabs.reconnect(view, 12)
    await until(core, lambda: any("reconnect asked" in m for m in notes(user)), 2)
    check("Reconnect from this page: it shows the tab and will show its login at once; the app logs in again", why == "" and view.shown == 12 and view.panels[12].asked
          and ("reconnect", 12) in core.calls, (why, view.shown, core.calls))
    check("…the views showing the tab are told who asked", notes(user)[-1] == "jureca: reconnect asked from a browser (through web link w1): its session ends, it logs in again"
          and core.xfer.told[-1] == (12, notes(user)[-1], "w1"), (notes(user), core.xfer.told))
    with view.area:
      local_why, closed_why = await tabs.reconnect(view, 10), await tabs.reconnect(view, 99)
    check("…the local tab: refused; a closed one", local_why == "Local is the machine slurp runs on: it has no SSH connection"
          and closed_why == "its tab is closed" and await tabs.disconnect(view, 12) == "jureca is not connected", (local_why, closed_why))
    view.tabs.set_value("10")
    count = len(notes(user))
    check("Disconnect: the app ends the session", await tabs.disconnect(view, 11) == "" and ("disconnect", 11) in core.calls and daint.connection is None)
    await until(core, lambda: False, 0.2)
    check("…a page that does not show the tab is not told (the tab's own notice)", len(notes(user)) == count and core.xfer.told[-1][1]
          == "daint: disconnected from a browser (through web link w1): it stays so until Connect or Reconnect", notes(user)[count:])
    await core.connection_unshown((user.client.id, "connection"))
    end()
    check("the window closed: no snapshot is kept or built", core.connection(12) is None and core.conn_viewers == {} and core.conn_facts == {})
    await core.connection_shown((user.client.id, "connection"), 12)
    await core.tab_close(12)
    core.pump()
    check("its tab closed while the window is open: the snapshot says so (None)", 12 in core.conn_data and core.connection(12) is None)
    core.connections_update(())
    check("a page that went without saying so shows nothing any more", core.conn_viewers == {} and core.conn_data == {})
  simulate(core, scenario)


def test_the_shared_login_says_cloudflare(check, core, monkeypatch):
  from nicegui import ui
  from test_pages import simulate
  monkeypatch.setattr(ui.xterm, "write", lambda self, data: None)
  monkeypatch.setattr(ui.xterm, "run_terminal_method", lambda self, name, *args, **kw: None)
  with_tabs(core)
  core.cloudflare = frozenset({"cf1"})
  async def scenario(user, server):
    view = await opened(user, server, core)
    view.tabs.set_value("12")
    note = by_testid(view.panels[12].box, "cloudflare-note")
    check("the login's note is there, not shown before a login is", note is not None and not note.visible and "Cloudflare carries what is typed here" in note.text, note)
    came_through(user, server, "cf1")
    core.login = {"session": 7, "snapshot": b"Password: ", "size": (80, 24), "done": False, "code": None, "title": "SSH login: jureca"}
    core.rows[2] = dict(core.rows[2], state="connecting", wanted=True, needs_login=False, login={"session": 7, "done": False, "code": None, "may_need_user": True})
    server.push(None, "tabs", core.tabs())
    await until(core, lambda: note.visible, 3)
    check("a page that came through a Cloudflare web link: said over the login's terminal (a password is typed there)", note.visible and view.panels[12].login.card.visible)
    view.tabs.set_value("11")
    core.rows[1] = dict(core.rows[1], state="connecting", wanted=True, ready=False, login={"session": 8, "done": False, "code": None, "may_need_user": True})
    came_through(user, server, "ssh1")
    server.push(None, "tabs", core.tabs())
    await until(core, lambda: view.panels[11].login.session == 7, 3)
    check("…one that came through an SSH web link: no note", not by_testid(view.panels[11].box, "cloudflare-note").visible and view.panels[11].login.card.visible)
  simulate(core, scenario)
