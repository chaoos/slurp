"""A keyring that was locked when the endpoints were first listed (its secrets: "not there"): what was read then is
read again when a view asks for more than the list: Connect or Test of an endpoint, the wizard opened, an endpoint's
window opened, a browser's page that begins to show the endpoints (before: until a Reload)"""
import asyncio
import types

import keyring
from keyring.backend import KeyringBackend

from slurp.transfer import endpoints as E, globus as G, probe, rclone as RC, secrets as S
from slurp.ui.app import Slurp
from slurp.ui.screens.endpoint import EndpointScreen
from slurp.ui.screens.transfers import TransferWizard


class Locked(KeyringBackend):
  """A keyring in memory that refuses to be read while it is locked"""
  priority = 1

  def __init__(self):
    super().__init__()
    self.secrets, self.locked = {}, False

  def get_password(self, service, username):
    if self.locked:
      raise RuntimeError("the collection is locked")
    return self.secrets.get((service, username))

  def set_password(self, service, username, password):
    self.secrets[(service, username)] = password

  def delete_password(self, service, username):
    self.secrets.pop((service, username), None)


def test_read_again_when_a_view_asks(check, monkeypatch):
  ring = Locked()
  keyring.set_keyring(ring) # (the tests' own is put back after each test: conftest.py)
  monkeypatch.setattr(S, "REFUSED_FOR", 10 ** 6) # (not healed by the time alone, in this test)
  monkeypatch.setattr(RC, "installed", lambda: True)
  monkeypatch.setattr(RC, "version", lambda: (1, 60, 1))
  monkeypatch.setattr(G, "sdk", lambda: object())
  monkeypatch.setattr(probe, "server_info", lambda definition: [("Server", "a fake")])

  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 50)) as pilot:
      await pilot.pause(0.5)
      m = app.transfers
      store = m.endpoint_store
      store.add(E.EndpointDef("s1", "bucket", "s3", {"bucket": "b"}, ["access_key", "secret_key"]))
      S.put(S.user("s1", "access_key"), "AK"); S.put(S.user("s1", "secret_key"), "SK")
      tested, forms = [], []
      monkeypatch.setattr(m, "test_s3", lambda endpoint, done=None, write=False: tested.append(endpoint.state))
      monkeypatch.setattr(app, "edit_endpoint", lambda endpoint, kind: forms.append(kind))
      def read_while_locked():
        """The list as it was read while the keyring was locked; then it is unlocked -> the endpoint as listed"""
        ring.locked = True
        S.forget()
        listed = app.endpoint_named("s1")
        ring.locked = False
        return listed
      listed = read_while_locked()
      check("locked when it was listed: not set up; unlocked: still so (kept)", listed.state == "not set up"
            and app.endpoint_named("s1").state == "not set up", listed.state)
      app.connect_endpoint(listed)
      check("Connect: the keyring is read again: it is set up, and tested (not its form)", tested == ["not connected"] and forms == [], (tested, forms))
      app.test_endpoint(read_while_locked())
      check("Test: the same", tested == ["not connected"] * 2 and forms == [], (tested, forms))
      read_while_locked()
      await app.run_action("transfer_data"); await pilot.pause(0.5)
      wizard = app.screen
      state = next((e.state for e in getattr(wizard, "endpoints", ()) if e.id == "s1"), None)
      check("the wizard opens: the endpoints it offers are read again", isinstance(wizard, TransferWizard) and state == "not connected", state)
      wizard.dismiss(None); await pilot.pause(0.3)
      read_while_locked()
      app.push_screen(EndpointScreen("s1")); await pilot.pause(0.8)
      check("an endpoint's window opens: read again", isinstance(app.screen, EndpointScreen) and app.screen.endpoint().state == "not connected",
            app.screen.endpoint().state if isinstance(app.screen, EndpointScreen) else app.screen)
      app.screen.dismiss(); await pilot.pause(0.3)
      # ---- a browser's page
      core = app.webui.core
      core.loop = asyncio.get_running_loop()
      app.webui.server = types.SimpleNamespace(running=True, pages={"p1": ""}, keep_fresh=lambda: None, socket_ok=lambda: True,
                                               push=lambda uid, topic, data=None: None)
      try:
        read_while_locked()
        snap = await core.transfers_shown(("p1", "wizard"), endpoints=True)
        state = next(e["state"] for e in snap["endpoints"] if e["id"] == "s1")
        check("a browser's page begins to show the endpoints (their subtab, a wizard): read again", state == "not connected", state)
        read_while_locked()
        snap = await core.transfers_shown(("p1", "wizard"), endpoints=True)
        state = next(e["state"] for e in snap["endpoints"] if e["id"] == "s1")
        check("…said again by the same view: not read again (it shows them already)", state == "not set up", state)
      finally: # (the stand-in server goes before the app ends: it cannot be stopped)
        app.webui.server = None
      await pilot.press("q")
  asyncio.run(main())
