"""Saving an endpoint with its secrets: checked first, its keys written after (a save that failed half way left keys in
the keyring under an id no definition has, or replaced the keys of an endpoint whose settings were not saved)"""
import keyring
from keyring.backend import KeyringBackend

from slurp.transfer import endpoints as E, secrets as S


class Refusing(KeyringBackend):
  """A keyring in memory that refuses the names in refused (as a locked collection does)"""
  priority = 1

  def __init__(self):
    super().__init__()
    self.secrets, self.refused = {}, set()

  def get_password(self, service, username):
    return self.secrets.get(username)

  def set_password(self, service, username, password):
    if username.rsplit(":", 1)[-1] in self.refused:
      raise OSError("the collection is locked")
    self.secrets[username] = password

  def delete_password(self, service, username):
    self.secrets.pop(username, None)


def raised(fn, kind):
  try:
    fn()
  except kind as e:
    return str(e)
  return None


def test_checked_first(check, tmp_path):
  ring = Refusing()
  keyring.set_keyring(ring) # (the tests' own is put back after each test: conftest.py)
  store = E.EndpointStore(str(tmp_path / "endpoints.json"))
  new = lambda eid, name: E.EndpointDef(eid, name, "s3", {"bucket": "b"}, ["access_key", "secret_key"])
  E.save_with_secrets(store, new("s1", "bucket"), {"access_key": "AK", "secret_key": "SK"})
  check("saved: its definition, its keys in the keyring", store.get("s1") is not None and E.EndpointStore(store.path).get("s1") is not None
        and ring.secrets == {"endpoint:s1:access_key": "AK", "endpoint:s1:secret_key": "SK"}, ring.secrets)
  why = raised(lambda: E.save_with_secrets(store, new("s2", "bucket"), {"access_key": "AK2", "secret_key": "SK2"}), ValueError)
  check("a name taken: refused, said", why == "an endpoint is called bucket already", why)
  check("…none of its keys written", not any(k.startswith("endpoint:s2:") for k in ring.secrets) and store.get("s2") is None, ring.secrets)
  ring.refused = {"secret_key"}
  why = raised(lambda: E.save_with_secrets(store, new("s3", "other"), {"access_key": "AK3", "secret_key": "SK3"}), RuntimeError)
  check("the keyring refuses its second key: said", why == "the keyring refused it: OSError", why)
  check("…the first one is not left behind, nothing saved", not any(k.startswith("endpoint:s3:") for k in ring.secrets) and store.get("s3") is None
        and E.EndpointStore(store.path).get("s3") is None, ring.secrets)
  edited = E.EndpointDef("s1", "bucket", "s3", {"bucket": "another"}, ["access_key", "secret_key"])
  why = raised(lambda: E.save_with_secrets(store, edited, {"access_key": "NEW", "secret_key": "NEW2"}), RuntimeError)
  check("an edit the keyring refuses half way: its keys as they were, its settings too", why is not None
        and ring.secrets == {"endpoint:s1:access_key": "AK", "endpoint:s1:secret_key": "SK"} and store.get("s1").settings == {"bucket": "b"}, ring.secrets)
  ring.refused = set()
  E.save_with_secrets(store, edited, {"secret_key": "NEW2"})
  check("an edit with one key typed: that one replaced, the settings saved", ring.secrets == {"endpoint:s1:access_key": "AK", "endpoint:s1:secret_key": "NEW2"}
        and store.get("s1").settings == {"bucket": "another"}, ring.secrets)
  E.save_with_secrets(store, E.EndpointDef("w1", "dav", "webdav", {"url": "https://x"}), {})
  check("no secret typed: saved", store.get("w1") is not None)


def test_no_keyring(check, tmp_path, monkeypatch):
  store = E.EndpointStore(str(tmp_path / "endpoints.json"))
  monkeypatch.setattr(S, "available", lambda: (False, S.NO_KEYRING))
  why = raised(lambda: E.save_with_secrets(store, E.EndpointDef("s1", "bucket", "s3", {"bucket": "b"}, ["access_key"]), {"access_key": "AK"}), RuntimeError)
  check("no keyring here: said before anything is saved", why == S.NO_KEYRING and store.defs == [], why)
  E.save_with_secrets(store, E.EndpointDef("w1", "dav", "webdav", {"url": "https://x"}), {})
  check("an endpoint without secrets needs none", store.get("w1") is not None)
