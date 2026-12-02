"""The app's side of the tabs themselves in a browser (ui/webcore_tabs.py), against the real app: a browser adds a
tab (the terminal does not jump to it; it logs in without taking the terminal's pane), saves a tab's SSH settings
(looked at again: another view's Save meanwhile is refused, in the terminal's own form too), closes a tab (asked with
who else shows it; refused while the terminal has unsaved edits in it), reconnects and disconnects; each add, save and
close is logged with who did it and said to every view, a changed command in the notice; the connection window's
snapshot. The remote tabs go to 127.0.0.1 port 1, which refuses at once: no network, no cluster."""
import asyncio
import os
import shutil
import types

import pytest

from slurp import sshform as SF
from slurp.config import load_config
from slurp.ui.app import Slurp
from slurp.ui.screens.dialogs import AddClusterScreen, ConfirmScreen

NOWHERE = {"host": "127.0.0.1", "port": "1", "user": "nobody", "options": "BatchMode=yes\nConnectTimeout=2"}


@pytest.fixture
def home(monkeypatch, tmp_path):
  home = tmp_path / "home"
  (home / ".ssh").mkdir(parents=True)
  (home / ".ssh" / "config").write_text("Host nowhere\n  HostName 127.0.0.1\n  Port 1\n")
  (home / "job.sh").write_text("#!/bin/bash\n#SBATCH --time=1\necho hi\n")
  monkeypatch.setenv("HOME", str(home))
  monkeypatch.setenv("PATH", "/usr/bin:/bin")
  if shutil.which("squeue"):
    pytest.skip("squeue is on PATH")
  ssh_reads_home(home, monkeypatch)
  return home


def ssh_reads_home(home, monkeypatch):
  """ssh (ssh -G, the logins, the check) reads the test's ~/.ssh/config only: OpenSSH takes the user's config from
  the home of the passwd entry, not from $HOME (a wrapper first on PATH gives it -F)"""
  real = shutil.which("ssh")
  if real is None:
    return
  wrapper = home.parent / "ssh-of-the-test" / "ssh" # (beside the home: its listing stays the test's)
  wrapper.parent.mkdir(exist_ok=True)
  wrapper.write_text(f'#!/bin/sh\nexec {real} -F "{home}/.ssh/config" "$@"\n')
  wrapper.chmod(0o755)
  monkeypatch.setenv("PATH", f"{wrapper.parent}:{os.environ['PATH']}")


def web_runs(app, pages=None):
  """The web UI as running, without NiceGUI: what the app publishes is recorded -> (its core, what was pushed, its server)"""
  pushed = []
  server = types.SimpleNamespace(running=True, pages=dict(pages or {"p1": "w1", "p2": ""}), away=set(), showing={}, keep_fresh=lambda: None,
                                 socket_ok=lambda: True, end_link=lambda link, message=None: None, stop=lambda *a: None,
                                 push=lambda uid, topic, data=None: pushed.append((uid, topic, data)))
  app.webui.server = server
  core = app.webui.core
  core.loop = asyncio.get_running_loop()
  return core, pushed, server


async def until(pilot, cond, t=10):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return cond()


def notes(app):
  """What the terminal was told (the notifications still shown: one goes after its seconds)"""
  return [str(n.message) for n in app._notifications]

async def heard(pilot, app, text):
  """The terminal was told that (a notification is shown a moment after it was made) -> whether"""
  return await until(pilot, lambda: text in notes(app), 3)

def said(pushed, topic="tab-notice"):
  return [data for _, t, data in pushed if t == topic]

def values(**fields):
  return {**SF.empty_values(), **fields}

def log_of():
  return open(f"{os.environ['XDG_STATE_HOME']}/slurp/links.log").read()


def test_a_browser_adds_saves_and_closes_tabs(check, home):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await until(pilot, lambda: app.main is not None and app.cluster.loader is None)
        core, pushed, server = web_runs(app)
        first = app.clusters[0]
        # ---- adding
        form = await core.ssh_form()
        check("a new tab's form: the Hosts of ~/.ssh/config of the machine slurp runs on, the names taken", form["hosts"] == ["nowhere"]
              and form["names"] == [first.name] and form["values"] == SF.empty_values(), {k: v for k, v in form.items() if k != "sites"})
        got = await core.tab_add(values(), by="w1")
        local = app.clusters[-1]
        check("a browser adds a local tab: the terminal keeps showing its own", got == {"uid": local.uid, "name": "Local"} and len(app.clusters) == 2
              and app.cluster is first and not local.destination, (got, app.cluster_index))
        text = "tab Local added from a browser (through web link w1): the machine slurp runs on"
        check("…every view hears who added it: the terminal and every browser", await heard(pilot, app, text) and notes(app).count(text) == 1 and said(pushed)[-1] == ("Local", text, "information", 10), (notes(app), said(pushed)))
        check("…the pages have the tabs at once; the log has it; it is kept for the next start", [r["id"] for r in said(pushed, "tabs")[-1]] == [first.uid, local.uid]
              and text in log_of() and len(load_config()["tabs"]) == 2, (said(pushed, "tabs")[-1:], load_config().get("tabs")))
        got = await core.tab_add(values(**NOWHERE, name="nowhere", pre_login="true"), by="w1")
        remote = app.clusters[-1]
        check("a browser adds a tab of a cluster with a command before the login: added as the terminal's +", got == {"uid": remote.uid, "name": "nowhere"}
              and remote.destination == "127.0.0.1" and remote.ssh["port"] == "1" and remote.pre_login == "true" and app.cluster is first, (got, remote))
        text = ("tab nowhere added from a browser (through web link w1): ssh nobody@127.0.0.1 port 1; Run before login: true; "
                "ssh options: BatchMode=yes, ConnectTimeout=2")
        check("…the command and the ssh options are in the notice of every view, a warning", await heard(pilot, app, text) and said(pushed)[-1] == ("nowhere", text, "warning", 10)
              and text in log_of(), (notes(app)[-1], said(pushed)[-1]))
        check("…it logs in, not in the terminal's pane (the terminal did not ask)", remote.connection is not None and remote.login_terminal is not None
              and not remote.view.show_login and app.shell is not remote.login_terminal, (remote.connection, remote.view.show_login))
        ok = await until(pilot, lambda: remote.connection.state == "broken" and any(r["id"] == remote.uid and r["state"] == "broken" for r in core.tabs()), 20)
        check("…the login fails fast (nothing listens there): the tab's state follows", ok and any(r["id"] == remote.uid and r["state"] == "broken" for r in core.tabs()),
              (remote.connection.state, remote.connection.error))
        check("a name another tab has, a setting that is none: refused, nothing added", await core.tab_add(values(destination="x", name="nowhere")) == {"error": "a tab is called nowhere already"}
              and (await core.tab_add(values(host="h", port="99999")))["error"].startswith("the port 99999 is no port number") and len(app.clusters) == 3)
        dash = "the SSH destination starts with -: '-oProxyCommand=touch /tmp/x' (ssh would read it as an option)"
        check("…a destination that starts with - (an ssh option): refused by Add and by Test, nothing added, no check",
              await core.tab_add(values(destination="-oProxyCommand=touch /tmp/x"), by="w1") == {"error": dash}
              and await core.ssh_check(values(destination="-oProxyCommand=touch /tmp/x")) == {"error": dash}
              and (await core.ssh_validate(values(destination="-oProxyCommand=touch /tmp/x")))["errors"] == [dash] and len(app.clusters) == 3)
        # ---- the connection window's snapshot
        snapshot = await core.connection_shown(("p1", "connection"), remote.uid)
        rows = dict(snapshot["rows"])
        check("its connection window: the snapshot, as a page says it", snapshot["name"] == "nowhere" and snapshot["level"] == "bad" and snapshot["state"] == "broken"
              and rows["Status"][0][0].startswith("failed: ") and rows["Before the login"] == (("true  (runs in the login's terminal before every login)", ""),)
              and "Events" in rows and snapshot["buttons"]["reconnect"] and snapshot["showing"] == {"terminal": False, "browsers": 0}, snapshot)
        ok = await until(pilot, lambda: dict(core.connection(remote.uid)["rows"]).get("Destination", ((" …",),))[0][0].endswith(":1"), 10)
        check("…ssh -G's answer comes from a thread, published by the tab's topic", ok and (remote.uid, "connection", None) in pushed, dict(core.connection(remote.uid)["rows"]).get("Destination"))
        server.showing.update(p1=remote.uid, p2=remote.uid)
        check("…who shows the tab: the pages open now", core.showing(remote.uid) == {"terminal": False, "browsers": 2} and core.showing(remote.uid, "p1")["browsers"] == 1
              and core.showing(first.uid) == {"terminal": True, "browsers": 0})
        # ---- disconnect, reconnect
        check("Disconnect from a browser", await core.tab_disconnect(remote.uid, by="w1") == "" and remote.connection.state == "closed" and not remote.connection.wanted)
        text = "nowhere: disconnected from a browser (through web link w1): it stays so until Connect or Reconnect"
        check("…told to the views showing the tab (the terminal: a browser did it)", await heard(pilot, app, text) and notes(app).count(text) == 1 and said(pushed, "notice")[-1] == ("nowhere", text, "information"),
              (notes(app), said(pushed, "notice")[-1:]))
        check("Reconnect from a browser: a new login, not in the terminal's pane", await core.tab_reconnect(remote.uid, by="") == "" and remote.connection.wanted
              and not remote.view.show_login and app.shell is not remote.login_terminal
              and await heard(pilot, app, "nowhere: reconnect asked from a browser: its session ends, it logs in again"), notes(app)[-2:])
        check("…the local tab has no connection", await core.tab_reconnect(local.uid) == "Local is the machine slurp runs on: it has no SSH connection"
              and await core.tab_disconnect(99999) == "its tab is closed")
        await core.tab_disconnect(remote.uid, by="") # (no more attempts while the test goes on)
        # ---- its SSH settings
        form = await core.ssh_form(remote.uid)
        check("its form: its values, shown open; the other tabs' names", form["full"] and form["values"]["host"] == "127.0.0.1" and form["values"]["pre_login"] == "true"
              and form["values"]["name"] == "nowhere" and form["names"] == [first.name, "Local"] and form["mark"] == SF.mark(remote), form["values"])
        saved = await core.tab_save(remote.uid, {**form["values"], "pre_login": "echo hi", "options": "BatchMode=yes\nProxyCommand=nc %h %p"}, form["mark"], by="w1")
        text = ("the SSH settings of the tab nowhere were changed from a browser (through web link w1): Run before login: echo hi; ProxyCommand: nc %h %p; "
                "ssh options: BatchMode=yes")
        check("Save from a browser: the tab and its session have them; every view sees the changed commands", saved["ok"] and not saved["same"] and remote.pre_login == "echo hi"
              and remote.connection.pre_login == "echo hi" and await heard(pilot, app, text) and said(pushed)[-1] == ("nowhere", text, "warning", 10) and text in log_of(),
              (saved, notes(app)[-1]))
        check("…kept for the next start", load_config()["tabs"][2].get("pre_login") == "echo hi", load_config()["tabs"][2])
        again = await core.tab_save(remote.uid, {**form["values"], "pre_login": "other"}, form["mark"], by="")
        check("a form opened before that Save: changed meanwhile, nothing saved", again.get("changed") is True and "changed meanwhile" in again["error"] and remote.pre_login == "echo hi", again)
        # (the terminal's own form: opened, a browser saves meanwhile, its Save is refused too, the form stays)
        app.edit_ssh_settings(remote)
        await until(pilot, lambda: isinstance(app.screen, AddClusterScreen))
        form = await core.ssh_form(remote.uid)
        await core.tab_save(remote.uid, {**form["values"], "pre_login": "date"}, form["mark"], by="")
        app.screen.add_pressed()
        await pilot.pause(0.2)
        check("the terminal's form, saved after a browser saved: refused there too, the form stays (decision L1.9)", isinstance(app.screen, AddClusterScreen)
              and await heard(pilot, app, "the SSH settings of nowhere were changed meanwhile (another view saved them): close the form and open it again")
              and isinstance(app.screen, AddClusterScreen) and remote.pre_login == "date", notes(app)[-1])
        app.screen.dismiss(None)
        await until(pilot, lambda: not isinstance(app.screen, AddClusterScreen))
        app.apply_ssh_settings(remote, {"ssh": dict(remote.ssh)})
        await heard(pilot, app, "nowhere: SSH settings saved")
        text = "the SSH settings of the tab nowhere were changed in slurp's terminal: Run before login: none any more (it was: date)"
        check("the terminal's own Save: it is told how it went, the browsers what changed and where", "nowhere: SSH settings saved" in notes(app)
              and text not in notes(app) and said(pushed)[-1] == ("nowhere", text, "information", 10) and text in log_of(), (notes(app)[-2:], said(pushed)[-1]))
        # ---- closing
        server.showing.update(p1=remote.uid, p2=first.uid)
        asked = await core.tab_close_question(remote.uid, "p1")
        check("✕ from a browser: the terminal's question, nobody else shows the tab", asked == {"name": "nowhere", "question": (
          "Close the tab nowhere?", "This ends its SSH session and its job list. It closes in every view: in slurp's terminal and in every browser, with the shells and "
          "subtabs each has open in it.", "Close tab")}, asked)
        asked = await core.tab_close_question(first.uid, "p1")
        check("…the tab the terminal and another page show: said", asked["question"][1] == (
          "This ends its job list. It closes in every view: in slurp's terminal and in every browser, with the shells and subtabs each has open in it "
          "(slurp's terminal shows it now and 1 other page of the web UI shows it)."), asked)
        from slurp.ui.screens.files import open_path
        from slurp.ui.screens.script import ScriptScreen
        open_path(app, ["Local"], str(home / "job.sh"))
        ok = await until(pilot, lambda: isinstance(app.screen, ScriptScreen) and app.screen.ctx is not None)
        app.screen.action_edit()
        await pilot.pause(0.2)
        app.screen.query_one("#script-text").insert("# changed\n")
        ok = ok and await until(pilot, lambda: app.unsaved_in(first) == ["job.sh"], 5)
        refused = f"{first.name} is not closed: job.sh has unsaved changes in slurp's terminal (save or close there first)"
        check("a script with unsaved edits in slurp's terminal in that tab: a browser cannot close it (the terminal cannot be asked)", ok
              and await core.tab_close_question(first.uid, "p1") == {"refused": refused, "name": first.name} and await core.tab_close(first.uid, by="w1") == refused
              and first in app.clusters and app.unsaved_in(remote) == [], (app.unsaved_in(first), await core.tab_close_question(first.uid, "p1")))
        tabs = len(said(pushed, "tabs"))
        check("Close tab from a browser: closed for every view", await core.tab_close(remote.uid, by="w1") == "" and remote not in app.clusters and app.cluster is first
              and remote.connection.state == "closed", app.clusters)
        text = "tab nowhere closed from a browser (through web link w1)"
        check("…every view hears who closed it; the pages lose it at once; the log has it", await heard(pilot, app, text) and said(pushed)[-1] == ("nowhere", text, "information", 8)
              and len(said(pushed, "tabs")) > tabs and remote.uid not in [r["id"] for r in said(pushed, "tabs")[-1]] and text in log_of(), (notes(app)[-2:], said(pushed)[-1]))
        check("…its window's snapshot says so; again: closed already", await until(pilot, lambda: core.conn_data.get(remote.uid, 0) is None, 3)
              and await core.tab_close(remote.uid) == "its tab is closed" and len(load_config()["tabs"]) == 2)
        # ---- the terminal's own + and ✕ are said to the browsers
        app.add_cluster({"destination": "", "name": "Mine"})
        await pilot.pause(0.2)
        check("the terminal's +: the browsers hear it, the terminal is not told what it did", said(pushed)[-1] == ("Mine", "tab Mine added in slurp's terminal: the machine slurp runs on", "information", 10)
              and not any("tab Mine added" in n for n in notes(app)), (said(pushed)[-1], notes(app)))
        app.confirm_close_cluster(len(app.clusters) - 1)
        await until(pilot, lambda: isinstance(app.screen, ConfirmScreen))
        app.screen.dismiss(True)
        await until(pilot, lambda: len(app.clusters) == 2)
        check("the terminal's ✕, after its question: the browsers hear it", said(pushed)[-1] == ("Mine", "tab Mine closed in slurp's terminal", "information", 8), said(pushed)[-1])
      finally:
        for cluster in list(app.clusters):
          if cluster.connection is not None:
            cluster.connection.wanted = False
            cluster.connection.close()
  asyncio.run(main())
