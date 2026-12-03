"""The SSH form in the web UI (web/sshform.py, web/sshbrowse.py; NiceGUI's simulated browser): the form of a new tab
and of a tab's SSH settings with what the terminal's has (every field with its placeholder and tooltip, the Hosts of
~/.ssh/config suggested, the full settings collapsed or open, Run before login, what applies following the typing),
Add and Save through the app's commands with the web link the page came through, what the app refuses said in the
form, which stays open with what was typed ("changed meanwhile" too), the marks of an identity file that is not there
with "Add anyway", the tab closed while its form is open, and Browse… (names only: nothing of a key file anywhere in
the page). Against the app's own commands over the stand-in app (fake_tabs.py); the form's looks at the machine are
real, in the test's home. (From a site: test_sshform_site.py; Test and the check: test_sshform_check.py.)"""
import asyncio

import pytest

from endpointkit import button, by_testid, click, closed, dialogs, field, opened, seen, text_of, top, type_in
from nicekit import emit
from tabskit import came_through, notes, said, ssh_home, until, with_tabs
from tabskit import opened as page

pytest.importorskip("nicegui")

from slurp import sshform as SF  # noqa: E402

CONFIG = "Host daint\n  HostName daint.alps.cscs.ch\n  User me\n\nHost eiger*\n  User me\n"


def start(view, work, *args):
  """A function of the form's as a click's handler runs it: a task in the page -> it (its result: the function's)"""
  from nicegui import background_tasks
  async def run():
    with view.area:
      return await work(view, *args)
  return background_tasks.create(run(), name="the SSH form", context=view.client)

def tips(element):
  """The tooltips of an element (a dialog: all in it)"""
  from nicegui import ui
  if isinstance(element, ui.dialog):
    return [t.text for t in element.descendants() if isinstance(t, ui.tooltip)]
  return [t.text for t in element.client.elements.values() if isinstance(t, ui.tooltip) and t.props.get("target") == f"#{element.html_id}"]

def result(dialog):
  return by_testid(dialog, "ssh-form-result").text

def mark(dialog, label):
  """How a field is marked: "" (not), "required" (yellow), "missing" (red), and the hint below it"""
  f = field(dialog, label)
  key = next(key for _label, key, _ in (*SF.FIELDS, (SF.PRE_LOGIN[0], "pre_login", "")) if _label == label)
  hint = by_testid(dialog, f"ssh-hint-{key}")
  return f.props.get("data-mark", ""), hint.text if hint.visible else ""

def full(dialog):
  """The collapsed part of the form (the full settings)"""
  from nicegui import ui
  return next(e for e in dialog.descendants() if isinstance(e, ui.expansion))

def options(dialog):
  from nicegui import ui
  return next(e for e in dialog.descendants() if isinstance(e, ui.textarea))

def fallback(dialog):
  from nicegui import ui
  return next(e for e in dialog.descendants() if isinstance(e, ui.checkbox))

def labels(dialog):
  """The buttons of a dialog, as they say"""
  from nicegui import ui
  return [b.text for b in dialog.descendants() if isinstance(b, ui.button) and seen(b, dialog)]

def everything(user):
  """All a page holds that a browser gets: every element's text, value and props"""
  out = []
  for e in user.client.elements.values():
    out.append(repr((getattr(e, "text", None), getattr(e, "value", None), dict(e.props), getattr(e, "rows", None))))
  return "\n".join(out)

def effective(monkeypatch, asked=None):
  """ssh -G of the machine slurp runs on, stood in for: it answers by the destination or host asked"""
  def answer(destination, settings):
    if asked is not None:
      asked.append((destination, dict(settings or {})))
    host = (settings or {}).get("host") or destination
    return {"user": [(settings or {}).get("user") or "me"], "hostname": [f"{host}.example"], "port": [str((settings or {}).get("port") or 22)]}, ""
  monkeypatch.setattr(SF.sshsetup, "effective_config", answer)


def test_the_form_of_a_new_tab(check, core, monkeypatch, tmp_path):
  from nicegui import ui
  from test_pages import simulate
  from slurp.web import sshform
  ssh_home(tmp_path, monkeypatch, CONFIG)
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    came_through(user, server, "w1")
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    check("the form of a new tab: its title and note, as the terminal's", text_of(form).startswith(SF.NEW_TITLE + SF.NOTE), text_of(form)[:120])
    check("…it asks: a click beside it does not close it, Esc does", form.props.get("no-backdrop-dismiss") is True and "persistent" not in form.props
          and "no-esc-dismiss" not in form.props, form.props)
    inputs = [(e.props.get("label"), e.props.get("placeholder")) for e in form.descendants() if type(e) is ui.input]
    check("every field of the terminal's, in its order, with its placeholder", inputs == [
      SF.NAME, SF.DESTINATION, *[(label, placeholder) for label, _key, placeholder in SF.FIELDS], SF.PRE_LOGIN], inputs)
    check("…the labels: Name, SSH destination, Host, User, Port, Jump hosts, Identity files, Run before login", [i[0] for i in inputs] == [
      "Name", "SSH destination", "Host", "User", "Port", "Jump hosts", "Identity files", "Run before login"], [i[0] for i in inputs])
    check("…all empty, the checkbox of the command before the login off", all(not e.value for e in form.descendants() if isinstance(e, (ui.input, ui.textarea)))
          and fallback(form).value is False and fallback(form).text == SF.FALLBACK_LABEL)
    check("the Hosts of ~/.ssh/config of the machine slurp runs on: suggested for the destination, and said below it",
          field(form, "SSH destination").props.get("_autocomplete") == ["daint"] and by_testid(form, "ssh-hosts-hint").text == SF.hosts_hint(["daint"])
          and by_testid(form, "ssh-hosts-hint").text.endswith(" Yours: daint"), field(form, "SSH destination").props)
    check("the full settings: collapsed, titled as the terminal's; the ssh options with what they are, and where a ProxyCommand runs",
          full(form).value is False and full(form).props.get("label") == SF.FULL_TITLE and SF.OPTIONS_LABEL in text_of(form)
          and by_testid(form, "ssh-options-note").text == "ssh runs on the machine slurp runs on: a ProxyCommand is a command there", full(form).props)
    check("Run before login says where it runs (the machine slurp runs on) and where it is answered (a page's words: the login's terminal)",
          "a command on slurp's machine before every login" in field(form, "Run before login").props["placeholder"]
          and tips(field(form, "Run before login")) == [SF.web_words(SF.PRE_LOGIN_TIP)] and "in the login's terminal" in tips(field(form, "Run before login"))[0]
          and "login pane" not in text_of(form) + "".join(tips(form)), (tips(field(form, "Run before login")), field(form, "Run before login")))
    check("the buttons: From a site's Choose… and Clear (not shown: none chosen), Browse…, Test, Cancel, Add; no what applies (a tab's only)",
          labels(form) == ["Choose…", "Browse…", "Test", "Cancel", "Add"] and by_testid(form, "ssh-config") is None, labels(form))
    check("…their tooltips, the terminal's", tips(button(form, "Browse…")) == [SF.BROWSE_TIP] and tips(button(form, "Test")) == [SF.TEST_TIP]
          and tips(button(form, "Add")) == [SF.ADD_TIP] and tips(button(form, "Choose…")) == [SF.site_choose_tip(len(core_sites))]
          and "the machine slurp runs on" in SF.BROWSE_TIP, (tips(button(form, "Browse…")), tips(button(form, "Test")), tips(button(form, "Add")), tips(button(form, "Choose…")), len(core_sites)))
    # ---- what the app refuses is said in the form, which stays with what was typed
    type_in(field(form, "Name"), "daint")
    type_in(field(form, "SSH destination"), "eiger")
    click(button(form, "Add"))
    await until(core, lambda: result(form), 3)
    check("a name another tab has: said in the form, which stays open with what was typed; nothing added", result(form) == "a tab is called daint already"
          and top(user) is form and field(form, "Name").value == "daint" and field(form, "SSH destination").value == "eiger" and len(core.rows) == 3
          and button(form, "Add").enabled, (result(form), core.rows))
    type_in(field(form, "Name"), "Eiger")
    check("…typing on: what was refused is of what was typed before", result(form) == "")
    type_in(field(form, "Host"), "eiger.cscs.ch")
    type_in(field(form, "Port"), "x")
    type_in(options(form), "ForwardAgent")
    click(button(form, "Add"))
    await until(core, lambda: result(form), 3)
    check("a port that is none, an option that is none: said, each", result(form) == "the port x is no port number (1 to 65535); the option ForwardAgent has no value (Key=Value)"
          or result(form).startswith("the port x is no port number (1 to 65535); "), result(form))
    type_in(field(form, "Port"), "")
    type_in(options(form), "")
    type_in(field(form, "Host"), "")
    type_in(field(form, "Run before login"), "a\tb")
    click(button(form, "Add"))
    await until(core, lambda: result(form), 3)
    check("a character that is no text: said", result(form) == "a field has a character that is not text", result(form))
    type_in(field(form, "Run before login"), "")
    real = core.tab_add
    answers = [{"error": "the tab was not added"}, RuntimeError("slurp is ending")]
    async def tab_add(values, by=""):
      answer = answers.pop(0)
      if isinstance(answer, Exception):
        raise answer
      return answer
    core.tab_add = tab_add
    for why in ("the tab was not added", "slurp is ending"):
      click(button(form, "Add"))
      await until(core, lambda: result(form) == why, 3)
      check(f"what Add itself refuses ({why}): said, the form stays, Add can be clicked again", result(form) == why and top(user) is form
            and field(form, "Name").value == "Eiger" and button(form, "Add").enabled and button(form, "Test").enabled, result(form))
    core.tab_add = real
    # ---- Add
    count = len(notes(user))
    click(button(form, "Add"))
    click(button(form, "Add")) # (a double click: one tab)
    uid = await task
    await until(core, lambda: uid in view.rows, 3)
    check("Add: the tab is added by the app (the terminal does not jump to it), it logs in; the form closes with its uid",
          dialogs(user) == [] and view.rows[uid]["name"] == "Eiger" and core.calls.count(("add_cluster", "eiger", False)) == 1 and ("connect", uid) in core.calls
          and len(core.rows) == 4, (uid, core.calls))
    check("…with the web link the page came through (the app says who did it, to every view; the form says nothing itself)",
          core.xfer.said[-1][4] == "w1" and notes(user)[count:] == ["tab Eiger added from a browser (through web link w1): ssh eiger"], notes(user)[count:])
    check("…the form does not show the tab itself (who asked for it does: the header's +)", view.shown == 11, view.shown)
    # ---- the full settings, the commands
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    type_in(field(form, "Host"), "h.example")
    type_in(field(form, "User"), "me")
    type_in(field(form, "Port"), "2222")
    type_in(field(form, "Jump hosts"), "me@gw.example")
    type_in(options(form), "ProxyCommand=nc %h %p\nForwardAgent=yes")
    type_in(field(form, "Run before login"), "sign-key")
    fallback(form).set_value(True)
    emit(field(form, "Name"), "keydown.enter", {})
    uid = await task
    cluster = core.clusters[uid]
    check("a tab with full settings, ssh options and a command before the login (Enter in the name: Add, as the terminal)",
          cluster.ssh == {"host": "h.example", "user": "me", "port": "2222", "jump": "me@gw.example", "options": ["ProxyCommand=nc %h %p", "ForwardAgent=yes"]}
          and cluster.pre_login == "sign-key" and cluster.pre_login_fallback is True, (cluster.ssh, cluster.pre_login))
    check("…every view sees the commands typed in a browser (the app's notice)", said(core)[-1] == (
      "tab me@h.example:2222 added from a browser (through web link w1): ssh me@h.example port 2222 through me@gw.example; "
      "Run before login: sign-key (only when the login fails without it); ProxyCommand: nc %h %p; ssh options: ForwardAgent=yes"), said(core)[-1])
    # ---- Cancel
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    type_in(field(form, "SSH destination"), "nowhere")
    rows = len(core.rows)
    click(button(form, "Cancel"))
    check("Cancel: no tab", await task is None and dialogs(user) == [] and len(core.rows) == rows)
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    click(button(form, "Add"))
    uid = await task
    check("an empty form: a tab of the machine slurp runs on, as the terminal's +", core.clusters[uid].destination is None
          and said(core)[-1] == "tab Local added from a browser (through web link w1): the machine slurp runs on", said(core)[-1])
  core_sites = SF.site_clusters()
  simulate(core, scenario)


def test_the_form_of_a_tabs_settings(check, core, monkeypatch, tmp_path):
  from nicegui import ui
  from test_pages import simulate
  from slurp.cluster import sshsetup
  from slurp.web import sshform
  ssh_home(tmp_path, monkeypatch, CONFIG)
  asked = []
  effective(monkeypatch, asked)
  local, daint, jureca = with_tabs(core)
  jureca.ssh = sshsetup.clean({"host": "jureca.fz-juelich.de", "user": "me1", "port": "2200", "jump": "gw.example", "identities": ["~/.ssh/id_ed25519"],
                               "options": ["ForwardAgent=yes"]})
  jureca.name, jureca.destination, jureca.pre_login, jureca.pre_login_fallback = sshsetup.label(jureca.ssh), "jureca.fz-juelich.de", "sign", True
  core.xfer.refresh_row(jureca)
  async def scenario(user, server):
    view = await page(user, server, core)
    came_through(user, server, "w1")
    # ---- a tab with a destination
    task = start(view, sshform.edit_settings, 11)
    form = await opened(user, core)
    check("a tab's SSH settings: titled with its name; its destination; the name empty (the default: it follows the destination)",
          text_of(form).startswith("The SSH connection daint" + SF.NOTE) and field(form, "SSH destination").value == "daint" and field(form, "Name").value == "", text_of(form)[:80])
    check("…Save, with the terminal's tooltip; no From a site (editing keeps its own settings); the full settings collapsed",
          labels(form) == ["Browse…", "Test", "Cancel", "Save"] and tips(button(form, "Save")) == [SF.SAVE_TIP] and by_testid(form, "ssh-site") is None
          and full(form).value is False, labels(form))
    config = by_testid(form, "ssh-config")
    check("what applies, on the machine slurp runs on: the block of its ~/.ssh/config with file and line, and what ssh makes of it all",
          "What applies on the machine slurp runs on" in text_of(form) and "In ~/.ssh/config for daint:\n~/.ssh/config, line 1:\nHost daint\n  HostName daint.alps.cscs.ch\n  User me" in text_of(config)
          and "What ssh makes of it all (ssh -G):\nme@daint.example port 22" in text_of(config), text_of(config))
    asked.clear()
    type_in(field(form, "SSH destination"), "eig")
    type_in(field(form, "SSH destination"), "eiger5")
    await until(core, lambda: "eiger5" in text_of(config), 3)
    check("…it follows the typing, once it pauses (asked once)", "In ~/.ssh/config for eiger5:\n~/.ssh/config, line 5:\nHost eiger*\n  User me" in text_of(config)
          and "me@eiger5.example port 22" in text_of(config) and [a[0] for a in asked] == ["eiger5"], (text_of(config), asked))
    type_in(field(form, "SSH destination"), "")
    await until(core, lambda: text_of(config) == "no destination", 3)
    check("…no destination: said", text_of(config) == "no destination", text_of(config))
    click(button(form, "Save"))
    await until(core, lambda: result(form), 3)
    check("Save without a destination: refused by the app, said in the form, which stays; the tab as it was", result(form) == SF.NO_DESTINATION
          and top(user) is form and daint.destination == "daint", result(form))
    type_in(field(form, "SSH destination"), "daint")
    type_in(field(form, "Name"), jureca.name)
    click(button(form, "Save"))
    await until(core, lambda: result(form), 3)
    check("…a name another tab has", jureca.name == "me1@jureca.fz-juelich.de:2200" and result(form) == f"a tab is called {jureca.name} already" and daint.name == "daint", result(form))
    type_in(field(form, "Name"), "Alps")
    type_in(field(form, "Run before login"), "cscs-key sign")
    count = len(notes(user))
    click(button(form, "Save"))
    saved = await task
    await until(core, lambda: view.rows[11]["name"] == "Alps", 3)
    check("Save: the tab takes them; the form closes", saved is True and dialogs(user) == [] and daint.name == "Alps" and daint.pre_login == "cscs-key sign"
          and view.rows[11]["name"] == "Alps", (saved, daint.name))
    told = "the SSH settings of the tab daint were changed from a browser (through web link w1): now called Alps; Run before login: cscs-key sign (they apply at the next login)"
    check("…every view hears what changed, the command too, and who did it (the app's notice: the form says nothing itself)",
          core.xfer.said[-1][1:] == (told, "warning", 10, "w1") and notes(user)[count:] == [told], (core.xfer.said[-1], notes(user)[count:]))
    # ---- nothing changed
    task = start(view, sshform.edit_settings, 11)
    form = await opened(user, core)
    check("opened again: as saved", field(form, "Name").value == "Alps" and field(form, "Run before login").value == "cscs-key sign")
    count = len(core.xfer.said)
    click(button(form, "Save"))
    check("Save of what is there: it closes, nobody is told", await task is True and dialogs(user) == [] and len(core.xfer.said) == count)
    # ---- a tab with full settings
    task = start(view, sshform.edit_settings, 12)
    form = await opened(user, core)
    values = {e.props.get("label"): e.value for e in form.descendants() if type(e) is ui.input}
    check("a tab with full settings: they are open and filled in, the ssh options and the command before the login with its checkbox too",
          full(form).value is True and values == {"Name": "", "SSH destination": "", "Host": "jureca.fz-juelich.de", "User": "me1", "Port": "2200",
                                                  "Jump hosts": "gw.example", "Identity files": "~/.ssh/id_ed25519", "Run before login": "sign"}
          and options(form).value == "ForwardAgent=yes" and fallback(form).value is True, values)
    config = by_testid(form, "ssh-config")
    check("…what applies: of its host", "In ~/.ssh/config for jureca.fz-juelich.de:\nnothing (not an entry there: the host name as it is)" in text_of(config)
          and "me1@jureca.fz-juelich.de.example port 2200" in text_of(config), text_of(config))
    asked.clear()
    type_in(field(form, "User"), "me2")
    await until(core, lambda: "me2@" in text_of(config), 3)
    check("…it follows the full settings too", "me2@jureca.fz-juelich.de.example port 2200" in text_of(config) and asked[-1][1]["user"] == "me2", text_of(config))
    # ---- another view saves meanwhile (decision L1.9)
    other = await core.ssh_form(12)
    await core.tab_save(12, {**other["values"], "pre_login": "other"}, other["mark"], by="")
    type_in(field(form, "Port"), "2222")
    click(button(form, "Save"))
    await until(core, lambda: result(form), 3)
    check("another view saved its settings since the form opened: Save is refused, said in the form, which stays with what was typed; nothing saved",
          result(form) == "the SSH settings of me1@jureca.fz-juelich.de:2200 were changed meanwhile (another view saved them): close the form and open it again"
          and top(user) is form and field(form, "Port").value == "2222" and field(form, "User").value == "me2" and jureca.ssh["port"] == "2200"
          and jureca.ssh["user"] == "me1" and jureca.pre_login == "other" and button(form, "Save").enabled, (result(form), jureca.ssh))
    click(button(form, "Save"))
    await until(core, lambda: False, 0.3)
    check("…again: refused again (the form must be opened again)", top(user) is form and "changed meanwhile" in result(form) and jureca.ssh["port"] == "2200")
    # ---- two forms of one tab, in two pages' stead: the second to save is refused
    click(button(form, "Cancel"))
    check("Cancel: not saved", await task is False and dialogs(user) == [])
    first = start(view, sshform.edit_settings, 12)
    one = await opened(user, core)
    second = start(view, sshform.edit_settings, 12)
    two = await opened(user, core, 2)
    type_in(field(one, "Port"), "2201")
    type_in(field(two, "Port"), "2202")
    click(button(two, "Save"))
    check("two forms of one tab: the first Save is taken", await second is True and jureca.ssh["port"] == "2202")
    click(button(one, "Save"))
    await until(core, lambda: result(one), 3)
    check("…the other one is refused: changed meanwhile, its form stays", "were changed meanwhile" in result(one) and top(user) is one and jureca.ssh["port"] == "2202", result(one))
    # ---- its tab closed while the form is open
    count = len(notes(user))
    await core.tab_close(12, by="")
    await until(core, lambda: dialogs(user) == [], 3)
    check("its tab closed in some view while the form is open: the form goes, nothing saved; said is who closed the tab, and nothing more", await first is False
          and dialogs(user) == [] and len(notes(user)[count:]) == 1 and notes(user)[-1].endswith(" closed from a browser"), notes(user)[count:])
    # ---- no form
    count = len(notes(user))
    check("the local tab has no SSH settings (as in the terminal): said, no form", await start(view, sshform.edit_settings, 10) is False and dialogs(user) == []
          and notes(user)[count:] == ["Local is the machine slurp runs on: it has no SSH connection"], notes(user)[count:])
    check("a tab that is closed: said", await start(view, sshform.edit_settings, 12) is False and notes(user)[-1] == "its tab is closed" and dialogs(user) == [])
  simulate(core, scenario)


def test_the_marks_of_an_identity_file(check, core, monkeypatch, tmp_path):
  from test_pages import simulate
  from slurp.web import sshform
  home = ssh_home(tmp_path, monkeypatch)
  (home / ".ssh" / "keys").mkdir()
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    type_in(field(form, "Host"), "h.example")
    type_in(field(form, "Identity files"), "~/.ssh/nope")
    await until(core, lambda: mark(form, "Identity files")[0], 3)
    check("an identity file that is not on the machine slurp runs on: red at once, with what is wrong below it", mark(form, "Identity files") == (
      "missing", "↑ ~/.ssh/nope does not exist on the machine slurp runs on") and "outline" in field(form, "Identity files").style, mark(form, "Identity files"))
    type_in(field(form, "Identity files"), "~/.ssh/id_ed25519.pub")
    await until(core, lambda: "public half" in mark(form, "Identity files")[1], 3)
    check("…the public half: said, with the private key to choose", mark(form, "Identity files") == (
      "missing", "↑ ~/.ssh/id_ed25519.pub is the public half: choose the private key (~/.ssh/id_ed25519)"), mark(form, "Identity files"))
    type_in(field(form, "Identity files"), "~/.ssh/id_ed25519, ~/.ssh/keys")
    await until(core, lambda: "directory" in mark(form, "Identity files")[1], 3)
    check("…a directory", mark(form, "Identity files")[1] == "↑ ~/.ssh/keys is a directory, not a key", mark(form, "Identity files"))
    check("…the other fields are not marked (no site needs them)", all(mark(form, label) == ("", "") for label in ("Host", "User", "Port", "Jump hosts", "Run before login")))
    click(button(form, "Add"))
    await until(core, lambda: result(form), 3)
    check("Add with a marked field: said, nothing added; Add and Test say \"… anyway\" (red): the marks are advice", result(form)
          == "Add: ~/.ssh/keys is a directory, not a key (marked red). Add anyway: press it again" and labels(form)[-3:] == ["Test anyway", "Cancel", "Add anyway"]
          and button(form, "Add anyway").props["color"] == "negative" and button(form, "Test anyway").props["color"] == "negative" and len(core.rows) == 3
          and full(form).value is True, (result(form), labels(form)))
    type_in(field(form, "Identity files"), "~/.ssh/id_ed25519")
    await until(core, lambda: button(form, "Add") is not None, 3)
    check("the field put right: its mark goes, the buttons are as they were", mark(form, "Identity files") == ("", "") and labels(form)[-3:] == ["Test", "Cancel", "Add"]
          and button(form, "Add").props["color"] == "primary" and "outline" not in field(form, "Identity files").style and result(form) == "", labels(form))
    type_in(field(form, "Identity files"), "~/.ssh/nope")
    await until(core, lambda: mark(form, "Identity files")[0], 3)
    click(button(form, "Add"))
    await until(core, lambda: button(form, "Add anyway") is not None, 3)
    check("wrong again: Add anyway", "~/.ssh/nope does not exist on the machine slurp runs on (marked red)" in result(form) and len(core.rows) == 3, result(form))
    click(button(form, "Add anyway"))
    uid = await task
    check("Add anyway: the next click goes on (the key may be made by the command before the login)", core.clusters[uid].ssh["identities"] == ["~/.ssh/nope"]
          and dialogs(user) == [], core.clusters[uid].ssh)
    # ---- a tab's settings whose key is gone
    task = start(view, sshform.edit_settings, uid)
    form = await opened(user, core)
    await until(core, lambda: mark(form, "Identity files")[0], 3)
    check("a tab's settings with an identity file that is not there: red as the form opens", mark(form, "Identity files")[0] == "missing" and full(form).value is True)
    click(button(form, "Save"))
    await until(core, lambda: button(form, "Save anyway") is not None, 3)
    check("…Save: \"Save anyway\" (the terminal says Add of it too)", result(form).startswith("Add: ~/.ssh/nope does not exist") and labels(form)[-3:] == ["Test anyway", "Cancel", "Save anyway"],
          (result(form), labels(form)))
    click(button(form, "Cancel"))
    await task
  simulate(core, scenario)


def test_browse(check, core, monkeypatch, tmp_path):
  from nicegui import ui
  from test_pages import simulate
  from slurp.web import sshbrowse, sshform
  home = ssh_home(tmp_path, monkeypatch, keys=("id_ed25519", "cscs-key"))
  (home / ".ssh" / "old").mkdir()
  (home / ".ssh" / "old" / "id_rsa").write_text("PRIVATE KEY CONTENT (never shown)\n")
  (home / ".hidden").write_text("x")
  with_tabs(core)
  def names(dialog):
    table = next(e for e in dialog.descendants() if isinstance(e, ui.table))
    return table, [row["shown"] for row in table.rows]
  def row_click(table, name):
    emit(table, "rowClick", [{}, {"name": name}, 0])
  def status(dialog):
    return by_testid(dialog, "ssh-browse-status").text
  async def scenario(user, server):
    view = await page(user, server, core)
    task = start(view, sshform.new_tab)
    form = await opened(user, core)
    click(button(form, "Browse…"))
    browse = await opened(user, core, 2)
    table, shown = names(browse)
    check("Browse…: a dialog over the form, titled as the terminal's (the machine slurp runs on); it asks", browse is not form and form.value
          and text_of(browse).startswith(SF.BROWSE_TITLE) and browse.props.get("no-backdrop-dismiss") is True and "persistent" not in browse.props
          and labels(browse) == ["↑ Up", "Reload", "Cancel", "Choose"], (text_of(browse)[:80], labels(browse)))
    check("it starts in ~/.ssh: the names, directories first, hidden files too", by_testid(browse, "ssh-browse-path").value == "~/.ssh" and shown == [
      "old/", "config", "cscs-key", "cscs-key.pub", "id_ed25519", "id_ed25519.pub"] and status(browse) == "~/.ssh: 5 files · " + sshbrowse.HINT, (shown, status(browse)))
    check("…nothing is chosen yet: Choose cannot be clicked", not button(browse, "Choose").enabled)
    row_click(table, "old")
    await until(core, lambda: by_testid(browse, "ssh-browse-path").value == "~/.ssh/old", 3)
    check("a click on a directory: into it", names(browse)[1] == ["id_rsa"] and status(browse).startswith("~/.ssh/old: 1 file · "), names(browse)[1])
    click(button(browse, "↑ Up"))
    await until(core, lambda: by_testid(browse, "ssh-browse-path").value == "~/.ssh", 3)
    click(button(browse, "↑ Up"))
    await until(core, lambda: by_testid(browse, "ssh-browse-path").value == "~", 3)
    check("↑ Up: the directory above, and the one above that (the home: its hidden files too)", names(browse)[1] == [".ssh/", ".hidden"], names(browse)[1])
    (home / "locked").mkdir()
    (home / "locked").chmod(0)
    click(button(browse, "↑ Up"))
    await until(core, lambda: by_testid(browse, "ssh-browse-path").value != "~", 3)
    row_click(table, "home")
    await until(core, lambda: by_testid(browse, "ssh-browse-path").value == "~", 3)
    row_click(table, "locked")
    await until(core, lambda: "locked" in status(browse), 3)
    check("a directory that cannot be listed: said, the list stays", status(browse).startswith("~/locked: ") and by_testid(browse, "ssh-browse-path").value == "~"
          and "locked/" in names(browse)[1], status(browse))
    (home / "locked").chmod(0o700)
    row_click(table, ".ssh")
    await until(core, lambda: by_testid(browse, "ssh-browse-path").value == "~/.ssh", 3)
    row_click(table, "cscs-key")
    await until(core, lambda: button(browse, "Choose").enabled, 2)
    check("a click on a file chooses it (marked); nothing is taken yet", button(browse, "Choose").enabled and {c["sel"] for c in table.columns} == {"cscs-key"}
          and top(user) is browse and field(form, "Identity files").value == "")
    click(button(browse, "Choose"))
    await closed(user, core, 1)
    check("Choose: the field has the file, with ~ for the home", field(form, "Identity files").value == "~/.ssh/cscs-key" and top(user) is form, field(form, "Identity files").value)
    click(button(form, "Browse…"))
    browse = await opened(user, core, 2)
    table, shown = names(browse)
    check("Browse… again: in the directory of the field's file, that file chosen", by_testid(browse, "ssh-browse-path").value == "~/.ssh"
          and {c["sel"] for c in table.columns} == {"cscs-key"} and button(browse, "Choose").enabled, {c["sel"] for c in table.columns})
    row_click(table, "id_ed25519")
    await until(core, lambda: {c["sel"] for c in table.columns} == {"id_ed25519"}, 2)
    click(button(browse, "Choose"))
    await closed(user, core, 1)
    check("…another file: added (the field's last one is there: more keys, commas)", field(form, "Identity files").value == "~/.ssh/cscs-key, ~/.ssh/id_ed25519",
          field(form, "Identity files").value)
    type_in(field(form, "Identity files"), "~/.ssh/cscs-key, ~/.ssh/nope")
    click(button(form, "Browse…"))
    browse = await opened(user, core, 2)
    table, shown = names(browse)
    check("…the last one typed is not there: nothing chosen", not button(browse, "Choose").enabled and {c["sel"] for c in table.columns} == {""})
    row_click(table, "id_ed25519")
    await until(core, lambda: {c["sel"] for c in table.columns} == {"id_ed25519"}, 2)
    click(button(browse, "Choose"))
    await closed(user, core, 1)
    check("…the file chosen replaces it", field(form, "Identity files").value == "~/.ssh/cscs-key, ~/.ssh/id_ed25519", field(form, "Identity files").value)
    # ---- the path typed, the filter, Reload (the terminal's picker has them)
    click(button(form, "Browse…"))
    browse = await opened(user, core, 2)
    path, find = by_testid(browse, "ssh-browse-path"), by_testid(browse, "ssh-browse-filter")
    check("the path is a field, the filter below it, with the terminal's tooltip and placeholder", isinstance(path, ui.input) and isinstance(find, ui.input)
          and tips(path) == [sshbrowse.PATH_TIP] and find.props.get("placeholder") == sshbrowse.FILTER and tips(button(browse, "Reload")) == [sshbrowse.RELOAD_TIP],
          (tips(path), find.props.get("placeholder")))
    type_in(path, "~/.ssh/old")
    emit(path, "keydown.enter", {})
    await until(core, lambda: names(browse)[1] == ["id_rsa"], 3)
    check("a directory typed, Enter: there", path.value == "~/.ssh/old" and names(browse)[1] == ["id_rsa"] and not button(browse, "Choose").enabled, (path.value, names(browse)[1]))
    type_in(path, ".ssh/cscs-key")
    emit(path, "keydown.enter", {})
    await until(core, lambda: path.value == "~/.ssh" and button(browse, "Choose").enabled, 3)
    table = names(browse)[0]
    check("a file typed (relative: in the home of the machine slurp runs on): its directory, the file chosen", path.value == "~/.ssh"
          and {c["sel"] for c in table.columns} == {"cscs-key"} and button(browse, "Choose").enabled, (path.value, {c["sel"] for c in table.columns}))
    type_in(path, "~/nowhere")
    emit(path, "keydown.enter", {})
    await until(core, lambda: "nowhere" in status(browse), 3)
    check("…one that is not there: said, the list stays", status(browse).startswith("~/nowhere: ") and names(browse)[1][0] == "old/", status(browse))
    type_in(find, "id_*")
    await until(core, lambda: names(browse)[1] == ["old/", "id_ed25519", "id_ed25519.pub"], 2)
    check("the filter: the files whose name matches (a pattern), the directories stay; the file chosen that it hides is chosen no more",
          names(browse)[1] == ["old/", "id_ed25519", "id_ed25519.pub"] and status(browse) == "~/.ssh: 2 of 5 files match id_* · " + sshbrowse.HINT
          and not button(browse, "Choose").enabled, (names(browse)[1], status(browse)))
    type_in(find, "ed25")
    await until(core, lambda: names(browse)[1] == ["old/", "id_ed25519", "id_ed25519.pub"], 2)
    check("…a part of the name", status(browse).startswith("~/.ssh: 2 of 5 files match ed25 · "), status(browse))
    row_click(names(browse)[0], "id_ed25519")
    await until(core, lambda: button(browse, "Choose").enabled, 2)
    (home / ".ssh" / "id_ed25519_new").write_text("PRIVATE KEY CONTENT (never shown)\n")
    click(button(browse, "Reload"))
    await until(core, lambda: "id_ed25519_new" in names(browse)[1], 3)
    check("Reload: the directory listed again, a new file there; the filter and the file chosen stay", names(browse)[1] == ["old/", "id_ed25519", "id_ed25519.pub", "id_ed25519_new"]
          and {c["sel"] for c in names(browse)[0].columns} == {"id_ed25519"} and button(browse, "Choose").enabled and find.value == "ed25", names(browse)[1])
    (home / ".ssh" / "id_ed25519_new").unlink()
    click(button(browse, "Cancel"))
    await closed(user, core, 1)
    click(button(form, "Browse…"))
    browse = await opened(user, core, 2)
    row_click(names(browse)[0], "config")
    click(button(browse, "Cancel"))
    await closed(user, core, 1)
    check("Cancel: the field as it was", field(form, "Identity files").value == "~/.ssh/cscs-key, ~/.ssh/id_ed25519" and top(user) is form)
    # ---- a listing that is cut
    monkeypatch.setattr(SF, "BROWSE_LIMIT", 3)
    click(button(form, "Browse…"))
    browse = await opened(user, core, 2)
    check("a directory with more entries than are listed for a browser: said", names(browse)[1] == ["old/", "config", "cscs-key"]
          and status(browse) == "~/.ssh: 2 files · only the first 3 entries are listed · " + sshbrowse.HINT, status(browse))
    # ---- nothing of a key file's content, anywhere in the page
    all_of_it = everything(user)
    check("NOTHING of a key file is in the page: not in a text, a value or a prop of any element (names only)", "PRIVATE KEY" not in all_of_it
          and "ssh-ed25519 AAAA" not in all_of_it and "cscs-key" in all_of_it, [line for line in all_of_it.splitlines() if "PRIVATE" in line or "AAAA" in line])
    click(button(browse, "Cancel"))
    await closed(user, core, 1)
    # ---- where it starts when ~/.ssh is not there; a start that cannot be listed
    click(button(form, "Cancel"))
    await task
    import shutil
    shutil.rmtree(home / ".ssh")
    check("no ~/.ssh: Browse… starts in the home", await start_browse(view, user, "") == "~")
    click(button(top(user), "Cancel"))
    await closed(user, core)
    count = len(notes(user))
    async def refuse(path=None, field=""):
      return {"error": "~: Permission denied"}
    core.ssh_browse = refuse
    check("where it starts cannot be listed: said, no dialog", await start(view, sshform.browse, "") is None and dialogs(user) == []
          and notes(user)[count:] == ["~: Permission denied"], notes(user)[count:])
  async def start_browse(view, user, typed):
    start(view, sshform.browse, typed)
    browse = await opened(user, core)
    return by_testid(browse, "ssh-browse-path").value
  simulate(core, scenario)


def test_what_the_form_cannot_open(check, core, monkeypatch, tmp_path):
  from test_pages import simulate
  from slurp.web import sshform
  ssh_home(tmp_path, monkeypatch)
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    async def ending(uid=None):
      raise RuntimeError("slurp is ending")
    monkeypatch.setattr(core, "ssh_form", ending)
    check("slurp is ending: said, no form", await start(view, sshform.new_tab) is None and await start(view, sshform.edit_settings, 11) is False
          and dialogs(user) == [] and notes(user)[-2:] == ["slurp is ending", "slurp is ending"], notes(user))
    await asyncio.sleep(0)
  simulate(core, scenario)
