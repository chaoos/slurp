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
