"""The Endpoints subtab and an endpoint's window, redrawn every second: the keyring is not read for it every second
(a round trip to its service each time; a locked keyring may block the terminal)"""
import asyncio

import keyring
from keyring.backend import KeyringBackend

from slurp.transfer import endpoints as E, globus as G, probe, rclone as RC, secrets as S
from slurp.ui.app import Slurp
from slurp.ui.screens.endpoint import EndpointScreen
from slurp.ui.screens.transfers import EndpointsScreen


class Counting(KeyringBackend):
  """A keyring in memory that counts how often it is read"""
  priority = 1

  def __init__(self):
    super().__init__()
    self.secrets, self.reads = {}, 0

  def get_password(self, service, username):
    self.reads += 1
    return self.secrets.get((service, username))

  def set_password(self, service, username, password):
    self.secrets[(service, username)] = password

  def delete_password(self, service, username):
    self.secrets.pop((service, username), None)


def shown(widget):
  """The text a Static shows (a Rich table too)"""
  from rich.console import Console
  console = Console(width=200, record=True, file=open("/dev/null", "w"))
  console.print(widget.content)
  return console.export_text()


def test_not_read_every_second(check, monkeypatch):
  ring = Counting()
  keyring.set_keyring(ring) # (the tests' own is put back after each test: conftest.py)
  monkeypatch.setattr(RC, "installed", lambda: True)
  monkeypatch.setattr(RC, "version", lambda: (1, 60, 1))
  monkeypatch.setattr(G, "sdk", lambda: object())
  monkeypatch.setattr(probe, "server_info", lambda definition: [("Server", "a fake")])

  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 50)) as pilot:
      await pilot.pause(0.5)
      store = app.transfers.endpoint_store
      store.add(E.EndpointDef("s1", "bucket", "s3", {"bucket": "b"}, ["access_key", "secret_key"]))
      store.add(E.EndpointDef("g1", "CSCS", "globus", {"collection": "c0ffee"}))
      S.put(S.user("s1", "access_key"), "AK")
      await app.run_action("endpoints"); await pilot.pause(1.2)
      table = app.screen.query_one("#ep-list")
      rows = {str(table.get_row_at(i)[0]): str(table.get_row_at(i)[3]) for i in range(table.row_count)}
      check("the list: what the keyring has decides", isinstance(app.screen, EndpointsScreen) and "no secret key" in rows.get("bucket", "")
            and "log in to Globus" in rows.get("CSCS", ""), rows)
      reads = ring.reads
      await pilot.pause(2.6)
      check("…redrawn every second: the keyring not read again", ring.reads == reads, ring.reads - reads)
      S.put(S.user("s1", "secret_key"), "SK"); await pilot.pause(1.3)
      rows = {str(table.get_row_at(i)[0]): str(table.get_row_at(i)[3]) for i in range(table.row_count)}
      check("a key written by slurp: seen at the next redraw", "not connected" in rows.get("bucket", ""), rows)
      for eid, want in (("s1", "access key ✓, secret key ✓"), ("g1", "not logged in")):
        app.push_screen(EndpointScreen(eid)); await pilot.pause(1.5)
        window = app.screen
        text = " ".join(shown(window.query_one(f"#epd-{part}")) for part in ("settings", "connection")) if isinstance(window, EndpointScreen) else ""
        check(f"{eid}: its window says what the keyring has", want in " ".join(text.split()), text)
        reads = ring.reads
        await pilot.pause(2.6)
        check(f"{eid}: …redrawn every second: the keyring not read again", ring.reads == reads, ring.reads - reads)
        window.dismiss(); await pilot.pause(0.3)
      await pilot.press("q")
  asyncio.run(main())
