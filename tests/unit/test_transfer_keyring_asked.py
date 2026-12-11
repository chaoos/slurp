"""The keyring is not read every second: what the endpoints' list and window show of it (is an endpoint set up? is
there a Globus login? which secrets are there?) is read once and kept, until slurp writes to the keyring (a save, a
login), a Reload, a definition saved again, or another keyring"""
import types

import keyring
import pytest
from keyring.backend import KeyringBackend

from slurp.transfer import endpoints as E, globus as G, manager as MG, model as M, rclone as RC, secrets as S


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


@pytest.fixture
def ring(monkeypatch):
  ring = Counting()
  keyring.set_keyring(ring) # (the tests' own is put back after each test: conftest.py)
  monkeypatch.setattr(RC, "installed", lambda: True)
  monkeypatch.setattr(G, "sdk", lambda: object())
  return ring


def setup(tmp_path):
  store = E.EndpointStore(str(tmp_path / "endpoints.json"))
  store.add(E.EndpointDef("s1", "bucket", "s3", {"bucket": "b"}, ["access_key", "secret_key"]))
  store.add(E.EndpointDef("g1", "CSCS", "globus", {"collection": "c0ffee"}))
  app = types.SimpleNamespace(clusters=[types.SimpleNamespace(name="Local", destination=None, connection=None, ssh=None, pre_login="")],
                              notify=lambda *a, **k: None, call_from_thread=lambda fn, *args: fn(*args))
  return app, store


def states(app, store):
  return {e.id: (e.state, e.words) for e in E.listing(app, store) if e.definition is not None}


def test_listing_reads_it_once(check, ring, tmp_path):
  app, store = setup(tmp_path)
  first = states(app, store)
  check("the list: its keys are missing, no Globus login (read from the keyring)", first["s1"][0] == "not set up" and "keyring has no access key" in first["s1"][1]
        and first["g1"] == ("not set up", "log in to Globus") and ring.reads == 3, (first, ring.reads))
  for _ in range(5): # (as the list, redrawn every second, and a transfer's end resolved)
    again = states(app, store)
    E.resolve(app, store, {"endpoint": "s1"})
  check("again and again: the same, the keyring not read", again == first and ring.reads == 3, (again, ring.reads))
  S.put(S.user("s1", "access_key"), "AK"); S.put(S.user("s1", "secret_key"), "SK")
  now = states(app, store)
  check("slurp wrote its keys: read again, set up", now["s1"] == ("not connected", "") and ring.reads == 6, (now, ring.reads))
  states(app, store)
  check("…once", ring.reads == 6, ring.reads)
  S.put(G.TOKEN, "a token")
  check("a Globus login: seen at once", states(app, store)["g1"] == ("not connected", "") and G.logged_in())
  reads = ring.reads
  check("is there a login, asked every second: not read again", all(G.logged_in() for _ in range(5)) and ring.reads == reads, ring.reads - reads)
  S.delete(G.TOKEN)
  check("logged out: seen at once", not G.logged_in() and states(app, store)["g1"] == ("not set up", "log in to Globus"))
  check("asked directly (the check of a run): never a kept answer", E.default_state(store.get("s1")) == ("not connected", ""))


def test_asked_again(check, ring, tmp_path):
  app, store = setup(tmp_path)
  states(app, store)
  ring.secrets[(S.SERVICE, S.user("s1", "access_key"))] = "AK" # (written by another program: slurp does not see it)
  ring.secrets[(S.SERVICE, S.user("s1", "secret_key"))] = "SK"
  check("changed outside slurp: as it was read", states(app, store)["s1"][0] == "not set up")
  m = MG.Manager(app, M.Store(str(tmp_path / "transfers.json")), store)
  m.test_s3 = lambda endpoint, done=None, write=False: None # (no rclone run here)
  m.reload()
  reads = ring.reads
  check("Reload: read again", states(app, store)["s1"] == ("not connected", "") and ring.reads == reads, (states(app, store), ring.reads - reads))
  del ring.secrets[(S.SERVICE, S.user("s1", "secret_key"))]
  check("…and kept again", states(app, store)["s1"] == ("not connected", ""))
  d = store.get("s1")
  store.add(E.EndpointDef(d.id, d.name, d.kind, dict(d.settings), list(d.secrets), d.created))
  check("its definition saved again: read again", states(app, store)["s1"][0] == "not set up" and "secret key" in states(app, store)["s1"][1])
  other = Counting()
  other.secrets = {(S.SERVICE, S.user("s1", n)): "x" for n in ("access_key", "secret_key")}
  keyring.set_keyring(other)
  check("another keyring: read from it", states(app, store)["s1"] == ("not connected", "") and other.reads == 3, other.reads)


def test_the_window_secrets(check, ring, tmp_path):
  """Which of its secrets the keyring has (the endpoint's window): read once"""
  app, store = setup(tmp_path)
  d = store.get("s1")
  S.put(S.user("s1", "access_key"), "AK")
  reads = ring.reads
  found = [E.secrets_there(d) for _ in range(5)]
  check("which are there: read once for each", found[0] == {"access_key": True, "secret_key": False} and found[-1] == found[0]
        and ring.reads == reads + 2, (found[0], ring.reads - reads))
  S.put(S.user("s1", "secret_key"), "SK")
  check("one written: seen", E.secrets_there(d) == {"access_key": True, "secret_key": True})
