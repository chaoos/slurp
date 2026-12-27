"""A page that is away (web/away.py): a locked phone, another app in front, a network that went. NiceGUI keeps it, and
it goes on where it was when it is back. Meanwhile it asks the cluster nothing, quiet news that nobody on it asked for
is dropped, and a terminal that may show a password prompt ends after a short drop's time. (That each view's own timer
rests: with that view's tests. A browser's shells: test_shells.py. In a real browser: tests/e2e/test_web_away.py.)"""
import asyncio
from types import SimpleNamespace as NS

import pytest

from nicekit import back, disconnect, emit
from test_transfer_login import dialogs, part, typed, written  # noqa: F401 (written: a fixture)

pytest.importorskip("nicegui")

from slurp.web import away  # noqa: E402


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


class Page:
  """A page's client, as away.py uses it: its connections come and go"""
  def __init__(self):
    self.has_socket_connection = False
    self.connect, self.disconnect, self.delete, self.inside = [], [], [], 0
  def on_connect(self, fn):
    self.connect.append(fn)
  def on_disconnect(self, fn):
    self.disconnect.append(fn)
  def on_delete(self, fn):
    self.delete.append(fn)
  def comes(self):
    self.has_socket_connection = True
    for fn in self.connect:
      fn()
  def goes(self, there=False):
    """One of its connections ends (there: a newer one is up already)"""
    self.has_socket_connection = there
    for fn in self.disconnect:
      fn()
  def __enter__(self):
    self.inside += 1
  def __exit__(self, *exc):
    self.inside -= 1


def test_when_a_page_is_away(check, monkeypatch):
  now = [1000.0]
  monkeypatch.setattr(away, "time", NS(monotonic=lambda: now[0]))
  page = Page()
  check("a page nobody watches (a test's): never away", not away.away(page) and away.away_for(page) == 0 and not away.unheard(page, "information"))
  away.watch(page)
  check("a page that is being built has no connection yet: not away", not away.away(page) and not away.unheard(page, "information"))
  async def scenario():
    page.comes()
    check("connected: not away", not away.away(page))
    page.goes()
    now[0] += 7
    check("its connection went: away, since then", away.away(page) and away.away_for(page) == 7)
    page.comes()
    page.goes(there=True)
    check("back; the old connection's end noticed only after that: it is there", not away.away(page))
    page.goes()
    now[0] += away.NEWS
    check("quiet news of the first minute away is kept: the answer to what was done on it just before may be among it",
          not away.unheard(page, "information"))
    now[0] += 1
    check("…later it is dropped, a warning or an error never", away.unheard(page, "information") and away.unheard(page, "")
          and not away.unheard(page, "warning") and not away.unheard(page, "error"))
    page.comes()
    check("…it is back: heard again", not away.unheard(page, "information"))
  asyncio.run(scenario())


def test_what_ends_after_a_short_drop(check, monkeypatch):
  monkeypatch.setattr(away, "RECONNECT", 0.2)
  page, ended = Page(), []
  away.watch(page)
  async def scenario():
    page.comes()
    def broken():
      ended.append("broken")
      raise ValueError("a bug")
    away.when_away(page, broken)
    forget = away.when_away(page, lambda: ended.append(("prompt", page.inside)))
    page.goes()
    await asyncio.sleep(0.1)
    page.comes()
    await asyncio.sleep(0.25)
    check("a drop shorter than that: nothing ends", ended == [])
    page.goes()
    await asyncio.sleep(0.1)
    page.goes()
    await asyncio.sleep(0.15)
    check("away for longer: it ends, in its page's context, counted from the first moment; one that fails does not keep the others",
          ended == ["broken", ("prompt", 1)], ended)
    page.comes()
    page.goes()
    await asyncio.sleep(0.25)
    check("…each time it is away", len(ended) == 4, ended)
    page.comes()
    forget()
    page.goes()
    await asyncio.sleep(0.25)
    check("…until it is forgotten (its dialog closed)", len(ended) == 5 and ended[-1] == "broken", ended)
    late = away.when_away(page, lambda: ended.append("late"))
    await asyncio.sleep(0.25)
    check("opened while the page is away (asked for just before): ends too", ended[-1] == "late")
    late()
    page.comes()
    page.goes()
    for fn in page.delete:
      fn()
    n = len(ended)
    await asyncio.sleep(0.25)
    check("the page gone: nothing more (what ends with its page: hub.when_gone)", len(ended) == n, ended)
  asyncio.run(scenario())


def test_the_job_list_is_not_refreshed_for_a_page_that_is_away(check, core, monkeypatch):
  from slurp import joblist
  from test_joblist import lab_tab
  from test_pages import simulate
  monkeypatch.setattr(joblist, "refresh_seconds", lambda: 1)
  monkeypatch.setattr(joblist, "auto_refresh", lambda: True)
  core.rows[1] = dict(core.rows[1], in_tui=True)
  cluster = core.clusters[11] = lab_tab()
  cluster.connection = NS(ready=True, identity="user@daint")
  asked = lambda: sum(c[0] == "refresh_due" for c in core.calls) # noqa: E731
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("4 queued")
    check("shown: refreshed when it is due", await until(lambda: asked() >= 1), core.calls)
    was = disconnect(user.client)
    await asyncio.sleep(0.2)
    n = asked()
    await asyncio.sleep(2.5)
    check("its page away: the cluster is not asked", asked() == n, (n, asked()))
    await back(user.client, was)
    check("…it is back: refreshed within a second (it is due)", await until(lambda: asked() > n, 1.5))
  simulate(core, scenario)


def test_the_news_of_a_page_that_is_away(check, core, monkeypatch):
  """Five minutes of quiet news at once is what nobody reads; a warning is kept. What the page did itself is answered
  by itself, not by these"""
  from test_pages import simulate
  core.rows[1] = dict(core.rows[1], in_tui=True) # (the browser starts on daint)
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("user@daint.alps.cscs.ch")
    said = user.notify.messages
    def news(n):
      server.push(11, "notice", ("daint", f"connected {n}", "information"))
      server.push(None, "transfer-notice", ("t1", "upload", f"run {n} done", "information", 5))
      server.push(None, "link-notice", ("web link", f"a login {n}", "information", 5))
      server.push(None, "tab-notice", ("daint", f"tab added {n}", "information", 5))
      server.push(None, "options", {"keys": [], "by": None, "said": f"saved {n}", "said_web": f"saved {n}"})
      server.push(11, "notice", ("daint", f"broke {n}", "warning"))
      server.push(None, "transfer-notice", ("t1", "upload", f"run {n} failed", "error", 5))
    news(1)
    check("the page is there: all of it", await until(lambda: len(said) == 7), said)
    was = disconnect(user.client)
    news(2)
    check("a minute away or less: all of it too", await until(lambda: len(said) == 14), said)
    monkeypatch.setattr(away, "NEWS", 0.0) # (away for longer)
    news(3)
    await asyncio.sleep(0.3)
    check("longer: only what warns", said[14:] == ["broke 3", "run 3 failed"], said[14:])
    await back(user.client, was)
    news(4)
    check("it is back: all of it", await until(lambda: len(said) == 23), said[16:])
  simulate(core, scenario)


@pytest.mark.parametrize("kind", ["check", "login"])
def test_a_terminal_that_asks_for_a_password_does_not_wait_for_a_page_that_is_away(check, core, monkeypatch, written, kind):  # noqa: F811
  """The check of an SSH connection and your login of a transfer: as long as a short drop, not as long as NiceGUI keeps
  the page. The dialog stays, says what happened, and can be gone on with or closed"""
  from nicegui import ui
  from slurp.web import sshcheck, transfer_login
  from test_transfer_login import simulate
  from transferkit import view_of
  monkeypatch.setattr(away, "RECONNECT", 0.4)
  asks = ["sh", "-c", 'printf "Password: "; read answer; echo "got $answer"; sleep 30']
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("Local")
    view = view_of(user)
    answers = []
    async def ask():
      with view.client:
        terminal = (sshcheck.CheckTerminal(view, {"title": "Check of the connection to daint", "argv": asks}) if kind == "check" else
                    transfer_login.LoginTerminal(view, "Log in from daint to jureca", "A terminal on daint", asks))
      answers.append(await terminal.answer())
    task = asyncio.create_task(ask())
    ok = await until(lambda: len(dialogs(user)) == 1 and "Password: " in typed(written))
    dialog = dialogs(user)[0]
    said = lambda: next(x.text for x in dialog.descendants() if str(x.props.get("data-testid")).endswith("-status")) # noqa: E731
    first = next(iter(server.shells.ptys))
    was = disconnect(user.client)
    await asyncio.sleep(0.2)
    await back(user.client, was)
    await asyncio.sleep(0.4)
    check("a short drop: it goes on", ok and first.running and "answer what it asks" in said(), said())
    was = disconnect(user.client)
    ok = await until(lambda: first.done)
    check("away for longer: it is ended", ok and first.proc.poll() is not None and not server.shells.ptys)
    await back(user.client, was, "back-2")
    check("…the dialog is there when the page is back, and says so", dialogs(user) == [dialog] and answers == []
          and said() == "ended while this page was away · Again, or Close", said())
    emit(part(dialog, ui.button, "Again"), "click", {})
    ok = await until(lambda: typed(written).count("Password: ") == 2 and len(server.shells.ptys) == 1)
    second = next(iter(server.shells.ptys))
    check("Again: once more, in the same terminal", ok and second.running and "answer what it asks" in said(), said())
    disconnect(user.client)
    await until(lambda: second.done)
    emit(part(dialog, ui.button, "Close"), "click", {})
    ok = await until(lambda: task.done() and not dialogs(user))
    check("Close closes it: not logged in", ok and answers == [None if kind == "check" else False], answers)
    check("…nothing of it waits any more", not user.client.slurp_presence.ends)
  simulate(core, scenario)
