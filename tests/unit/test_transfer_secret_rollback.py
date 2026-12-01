"""Saving an endpoint with its secrets when the keyring cannot be read (locked): what it has cannot be put back if
the save fails, so nothing is written and the save is refused, saying so (a read that was refused counted as "not
there": the rollback deleted a key that was there). And the save's undo, for a caller whose own part fails after"""
import keyring
from keyring.backend import KeyringBackend

from slurp.transfer import endpoints as E, secrets as S


class Ring(KeyringBackend):
  """A keyring in memory whose reads, and writes of some names, can be refused"""
  priority = 1

  def __init__(self):
    super().__init__()
    self.secrets, self.locked, self.refused, self.writes = {}, False, set(), []

  def get_password(self, service, username):
    if self.locked:
      raise OSError("the collection is locked")
    return self.secrets.get(username)

  def set_password(self, service, username, password):
    self.writes.append(username)
    if username.rsplit(":", 1)[-1] in self.refused:
      raise OSError("the collection is locked")
    self.secrets[username] = password

  def delete_password(self, service, username):
    self.writes.append(username)
    self.secrets.pop(username, None)


def raised(fn, kind):
  try:
    fn()
  except kind as e:
    return str(e)
  return None


def test_a_keyring_that_cannot_be_read_is_not_written_to(check, tmp_path):
  ring = Ring()
  keyring.set_keyring(ring)
  store = E.EndpointStore(str(tmp_path / "endpoints.json"))
  d = E.EndpointDef("s1", "bucket", "s3", {"bucket": "b"}, ["access_key", "secret_key"])
  E.save_with_secrets(store, d, {"access_key": "AK", "secret_key": "SK"})
  check("a secret read: it, and that the keyring answered; one that is not there", S.read(S.user("s1", "access_key")) == ("AK", "")
        and S.read(S.user("s1", "nope")) == (None, ""))
  ring.locked, ring.writes = True, []
  check("…a keyring that refuses the read: not known, with the kind of its refusal (get: as if it were not there)",
        S.read(S.user("s1", "access_key")) == (None, "OSError") and S.get(S.user("s1", "access_key")) is None)
  edited = E.EndpointDef("s1", "bucket", "s3", {"bucket": "another"}, ["access_key", "secret_key"])
  ring.refused = {"secret_key"}
  why = raised(lambda: E.save_with_secrets(store, edited, {"access_key": "NEW", "secret_key": "NEW2"}), RuntimeError)
  check("a save while the keyring cannot be read: refused, saying so", why == "the keyring cannot be read: OSError", why)
  check("…nothing written or deleted: its keys as they were (the rollback deleted the first), its settings too", ring.writes == []
        and ring.secrets == {"endpoint:s1:access_key": "AK", "endpoint:s1:secret_key": "SK"} and store.get("s1").settings == {"bucket": "b"},
        (ring.writes, ring.secrets))
  ring.locked, ring.refused = False, set()
  undo = E.save_with_secrets(store, edited, {"secret_key": "NEW2", "session_token": "TOK"})
  check("it can be read again: saved", ring.secrets == {"endpoint:s1:access_key": "AK", "endpoint:s1:secret_key": "NEW2", "endpoint:s1:session_token": "TOK"}
        and store.get("s1").settings == {"bucket": "another"}, ring.secrets)
  undo()
  check("the save's undo (a caller's own part failed after): each secret as it was before, one that was not there gone",
        ring.secrets == {"endpoint:s1:access_key": "AK", "endpoint:s1:secret_key": "SK"}, ring.secrets)
