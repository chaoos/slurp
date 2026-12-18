"""What listens to the links' manager cannot break it: a link made, extended, given a new password or revoked is so
also when telling it raises (the app's listener notifies, publishes to the web UI's pages and redraws: a create
answered "cannot create the link" for a link that was live, and a revoke left the link's sessions open)"""
import asyncio

from slurp.links import share as sh


class Manager(sh.ShareManager):
  async def _run(self, link): # (no server, no relay)
    pass


class Conn:
  closed = False
  def close(self):
    self.closed = True


def test_a_raising_listener_breaks_neither_create_nor_revoke(check, monkeypatch):
  monkeypatch.setattr(sh, "host_key", lambda: None)
  monkeypatch.setattr(sh, "asyncssh", object())
  monkeypatch.setattr(sh, "audit", lambda text: None)
  seen, at_revoke = [], []
  def events(kind, link, session, message):
    seen.append(kind)
    if kind == "revoked":
      at_revoke.extend(s.conn.closed for s in link.sessions)
    if kind in ("created", "extended", "password", "revoked"):
      raise RuntimeError("the listener's own trouble")
  async def main():
    mgr = Manager(events)
    link = sh.Link("shell", "shell on daint", "daint", lambda: ["true"], relay="ssh-j.com", expiry=600)
    made = mgr.create(link)
    check("create returns the link, and the manager has it", made is link and mgr.links == [link], mgr.links)
    old = link.password
    mgr.new_password(link)
    check("a new password", link.password != old)
    check("extended", mgr.extend(link, 600) is not False and link.expiry == 1200, link.expiry)
    session = sh.Session(link, "s1", kind="shell", conn=Conn())
    link.sessions.append(session)
    mgr.revoke(link)
    check("revoked, and its session closed", link.revoked and session.conn.closed, (link.revoked, session.conn.closed))
    check("the session was closed before anyone was told", at_revoke == [True], at_revoke)
    check("each was told once", [k for k in seen if k in ("created", "extended", "password", "revoked")] == ["created", "password", "extended", "revoked"], seen)
    if link.task is not None:
      await link.task
  asyncio.run(main())
