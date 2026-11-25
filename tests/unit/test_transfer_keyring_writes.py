"""What the views keep of the keyring (secrets.kept) while slurp itself writes to it from a thread (a login, a save):
a view that reads during the write has the answer of before, and it is not kept as the one after"""
import threading

import keyring
from keyring.backend import KeyringBackend

from slurp.transfer import secrets as S


class Slow(KeyringBackend):
  """A keyring in memory whose writes take as long as the test says (writing: one goes on; go: it may end)"""
  priority = 1

  def __init__(self):
    super().__init__()
    self.secrets = {}
    self.writing, self.go = threading.Event(), threading.Event()

  def get_password(self, service, username):
    return self.secrets.get((service, username))

  def set_password(self, service, username, password):
    self.writing.set()
    self.go.wait(10)
    self.secrets[(service, username)] = password

  def delete_password(self, service, username):
    self.writing.set()
    self.go.wait(10)
    self.secrets.pop((service, username), None)


def test_a_read_during_a_write_is_not_kept(check):
  ring = Slow()
  keyring.set_keyring(ring) # (the tests' own is put back after each test: conftest.py)
  holder = {}
  there = lambda: S.kept(holder, "there", lambda: S.get("token") is not None)
  check("nothing there", there() is False)
  for what, write, after in (("written", lambda: S.put("token", "x"), True), ("deleted", lambda: S.delete("token"), False)):
    ring.writing.clear(); ring.go.clear()
    thread = threading.Thread(target=write, daemon=True)
    thread.start()
    check(f"{what}, from a thread: the write goes on", ring.writing.wait(5))
    check("…a view reads meanwhile: as before", there() is not after)
    ring.go.set()
    thread.join(5)
    check(f"…{what}: the view's next read is of after it (what it read during the write is not kept)", there() is after, there())


class Locked(KeyringBackend):
  """A keyring in memory that refuses to be read while it is locked, and counts how often it is asked"""
  priority = 1

  def __init__(self):
    super().__init__()
    self.secrets, self.locked, self.reads = {}, True, 0

  def get_password(self, service, username):
    self.reads += 1
    if self.locked:
      raise RuntimeError("the collection is locked")
    return self.secrets.get((service, username))

  def set_password(self, service, username, password):
    self.secrets[(service, username)] = password

  def delete_password(self, service, username):
    self.secrets.pop((service, username), None)


def test_a_refused_read_is_not_kept_for_long(check, monkeypatch):
  """A locked keyring: "not there" is no answer to keep until a Reload: unlocked, it is seen within a few seconds;
  while it is locked it is not asked every second all the same"""
  ring = Locked()
  ring.secrets[(S.SERVICE, "token")] = "x"
  keyring.set_keyring(ring) # (the tests' own is put back after each test: conftest.py)
  clock = [1000.0]
  monkeypatch.setattr(S.time, "monotonic", lambda: clock[0])
  holder = {}
  there = lambda: S.kept(holder, "there", lambda: S.get("token") is not None)
  check("locked: as if it were not there", there() is False and ring.reads == 1, ring.reads)
  check("…asked again and again: the keyring is not (it may block, or ask the user)", not any(there() for _ in range(5)) and ring.reads == 1, ring.reads)
  ring.locked = False
  clock[0] += S.REFUSED_FOR + 0.1
  check("unlocked: seen after a few seconds, without a Reload", there() is True and ring.reads == 2, ring.reads)
  clock[0] += 10 * S.REFUSED_FOR
  check("…and that answer is kept (the keyring gave it)", there() is True and ring.reads == 2, ring.reads)
  ring.locked = True
  S.forget()
  check("locked again, a Reload: not there", there() is False)
  ring.locked = False
  S.forget()
  check("…unlocked, a Reload: there at once", there() is True)
