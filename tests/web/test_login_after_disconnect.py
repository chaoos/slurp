"""A tab's login in a browser after Disconnect: the browser that showed it (Connect there, its login typed) no longer
shows it, ended, once the tab is disconnected; a failed login stays to be read; Connect again shows the new one
(web/view.py TabPanel.refresh, as the TUI's login_visible with show_login)"""
import types

import pytest

pytest.importorskip("nicegui")

from slurp.web.view import TabPanel # noqa: E402


def stub():
  thing = lambda: types.SimpleNamespace(visible=False, content="")
  panel = types.SimpleNamespace(login_shown_for=None, asked=False, asked_over=None, attached_for=None, login=types.SimpleNamespace(session=None, card=thing()),
                                connect_note=thing(), connect_bar=thing(), connect_button=thing(),
                                jobs=types.SimpleNamespace(centred=False, refresh_status=lambda: None),
                                view=types.SimpleNamespace(core=types.SimpleNamespace(cluster=lambda uid: None)), uid="t")
  panel.login.attach = lambda: None
  return panel

def row(state, wanted, ready=False, session=1, done=False, need=False):
  return {"destination": "lab", "state": state, "wanted": wanted, "ready": ready, "needs_login": not ready,
          "login": {"session": session, "done": done, "code": None, "may_need_user": need}}

def shown(panel, r, monkeypatch):
  panel.row = r
  panel.login.session = panel.login_shown_for # (as attach would have it: the one it shows)
  TabPanel.refresh(panel)
  return panel.login.card.visible


def test_disconnect_hides_the_ended_login(check, monkeypatch):
  monkeypatch.setattr("nicegui.background_tasks.create", lambda coro, name=None: None)
  p = stub()
  p.asked = True # (Connect clicked in this browser)
  check("Connect: its login shows", shown(p, row("connecting", True), monkeypatch))
  check("logged in: hidden", not shown(p, row("ready", True, ready=True), monkeypatch))
  check("Disconnect (the login ended, the tab not ready): it does not come back, ended",
        not shown(p, row("closed", False, done=True), monkeypatch))
  p = stub()
  p.asked = True
  shown(p, row("connecting", True), monkeypatch)
  check("Disconnect while logging in: hidden too", not shown(p, row("closed", False, done=True), monkeypatch))
  p.asked, p.asked_over = True, 1 # (as connect() remembers it: the login there then)
  check("…Connect again: before the app has the new login, the old one does not show",
        not shown(p, row("closed", False, done=True), monkeypatch))
  check("…the new login shows", shown(p, row("connecting", True, session=2), monkeypatch))
  check("a failed login (a wrong passphrase: the tab still wanted): stays, to read why", shown(p, row("broken", True, session=2, done=True), monkeypatch))
  p = stub()
  p.asked, p.asked_over = True, 1
  check("Connect, and the login fails before this browser sees it run (no such host): its error is shown",
        shown(p, row("broken", True, session=2, done=True), monkeypatch))


def test_the_next_login_and_one_attach_each(check, monkeypatch):
  created = []
  monkeypatch.setattr("nicegui.background_tasks.create", lambda coro, name=None: created.append(name))
  p = stub()
  p.asked = True
  check("Connect: the login without the command before it shows", shown(p, row("connecting", True, session=1), monkeypatch))
  check("…the view asked for it once", created == ["login view"], created)
  p.login.session = 2 # (the app's next login, with the command: the view has drawn it already, the row still names 1)
  for _ in range(5):
    TabPanel.refresh(p)
  check("…not asked again on each redraw while the row names the one before", len(created) == 1, created)
  check("its session ended, its terminal not yet (the app looked in that moment, and looks again a second later): it stays",
        shown(p, row("broken", True, session=1), monkeypatch))
  check("the row names the next login: shown at once, not hidden until it prints", shown(p, row("connecting", True, session=2), monkeypatch))
