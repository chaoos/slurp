"""A page that is away (web/away.py): a locked phone, another app in front, a network that went. NiceGUI keeps it, and
it goes on where it was when it is back. Meanwhile it asks the cluster nothing, quiet news that nobody on it asked for
is dropped, and a terminal that may show a password prompt ends after a short drop's time. (That each view's own timer
rests: with that view's tests. A browser's shells: test_shells.py. In a real browser: tests/e2e/test_web_away.py.)"""
import asyncio
from types import SimpleNamespace as NS

import pytest

from nicekit import back, browser, client_id, connected, disconnect, emit, open_socket, with_front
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
    self.outbox = NS(messages=[])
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


def test_what_a_page_hears_once_it_is_back(check):
  page, heard = Page(), []
  away.watch(page)
  page.comes()
  page.goes()
  def broken():
    raise ValueError("a bug")
  away.once_back(page, "broken", broken)
  for n in range(3):
    away.once_back(page, "jobs", lambda n=n: heard.append((n, page.inside, away.away(page))))
  check("away: not yet", heard == [])
  page.comes()
  check("back: once, the last one, in its page's context, when it is there again; one that fails does not keep the others", heard == [(2, 1, False)], heard)
  page.goes()
  page.comes()
  check("…and that was it", len(heard) == 1, heard)


def test_what_a_page_missed_before_it_was_known_to_be_away(check, core, monkeypatch):
  """It went into a connection that was dead already. NiceGUI sends it again with the texts of then, after what changed since: a
  transfer that had ended said "RUNNING 28 %", until it changed again"""
  from nicegui import core as nicegui
  from nicegui import ui
  from test_pages import simulate
  core.rows[1] = dict(core.rows[1], in_tui=True)
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("user@daint.alps.cscs.ch")
    client, sent = user.client, []
    async def emit(kind, data, **kw):
      sent.append((kind, dict(data)))
    monkeypatch.setattr(nicegui.sio, "emit", emit)
    async def went(what, change):
      sent.clear()
      with client:
        change()
      check(f"(sent: {what})", await until(lambda: sent), sent)
    with client:
      with ui.row() as row:
        said, closed, closed_later = ui.label("10 %"), ui.label("closed"), ui.label("closed later")
    await until(lambda: any(row.id in data for _, data in sent))
    has = client.outbox.next_message_id # (what its browser has; from now on its connection is dead)
    await went("28 %", lambda: (said.set_text("28 %"), closed_later.set_text("…")))
    await went("29 %", lambda: (said.set_text("29 %"), client.run_javascript("one()")))
    await went("one is closed", closed.delete)
    def opened():
      with row:
        ui.table(rows=[{"name": "new"}])
    await went("one that needs its code", opened)
    table = row.default_slot.children[-1]
    was = disconnect(client)
    with client:
      said.set_text("done")
      closed_later.delete()
      client.run_javascript("two()")
    sent.clear()
    await client.handle_handshake("back", was[0], None, was[1], has)
    await until(lambda: any(data.get("code") == "two()" for _, data in sent))
    kinds = [kind for kind, _ in sent]
    check("back: each element once, its code before it, then the scripts in their order", kinds == ["load_js_components", "update", "run_javascript", "run_javascript"]
          and [data["code"] for _, data in sent[2:]] == ["one()", "two()"], sent)
    elements = sent[1][1]
    check("…as they are now", elements[said.id]["text"] == "done" and elements[table.id]["props"]["rows"] == [{"name": "new"}]
          and elements[row.id]["children"] == [said.id, table.id], elements)
    check("…what was closed is gone, whenever that was", elements[closed.id] is None and elements[closed_later.id] is None, elements)
    check("…numbered as the browser counts them", [data["_id"] for _, data in sent] == list(range(has, has + 4)), (has, sent))
    has = client.outbox.next_message_id
    await went("and as they change from then on", lambda: said.set_text("starts again"))
    was = disconnect(client)
    with client:
      said.set_text("done again")
    sent.clear()
    await client.handle_handshake("back again", was[0], None, was[1], has)
    await until(lambda: sent)
    await asyncio.sleep(0.2)
    check("…once more, and no code was missed: none is loaded", [(kind, data.get(said.id, {}).get("text")) for kind, data in sent] == [("update", "done again")], sent)
  simulate(core, scenario)


def test_the_jobs_are_drawn_once_a_page_is_back(check, core, monkeypatch):
  """However often they change while it is away: with thousands of jobs each time takes a part of a second, in which no
  other page of slurp's goes on, and a page is kept for minutes"""
  from slurp.web import joblist
  from test_joblist import lab_tab
  from test_pages import simulate
  core.rows[1] = dict(core.rows[1], in_tui=True)
  cluster = core.clusters[11] = lab_tab()
  drawn, real = [], joblist.JobList.refresh
  def refresh(self):
    drawn.append(self.client)
    real(self)
  monkeypatch.setattr(joblist.JobList, "refresh", refresh)
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("4 queued")
    def changed():
      server.hub.dispatch(11, "jobs", None)
      return len(drawn)
    n = len(drawn)
    check("a page that is there: drawn as they change", changed() == n + 1, (n, drawn))
    was = disconnect(user.client)
    await until(lambda: away.away(user.client))
    n, listed = len(drawn), lambda: {r["key"] for r in user.client.slurp_view.panels[11].jobs.table.rows} # noqa: E731
    gone = [jid for jid in cluster.jobs if jid in listed()][:2]
    for jid in gone:
      del cluster.jobs[jid]
      changed()
    check("away: not at all", len(gone) == 2 and len(drawn) == n and listed() >= set(gone), (gone, len(drawn) - n))
    await back(user.client, was)
    check("back: once, with all that changed", await until(lambda: len(drawn) == n + 1) and drawn[-1] is user.client and not listed() & set(gone), (len(drawn) - n, listed()))
    check("…and from then on as they change", changed() == n + 2, len(drawn) - n)
  simulate(core, scenario)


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
    answers, waiting = [], len(user.client.slurp_presence.ends)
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
    ok = await until(lambda: first.done, 10) # (after 3 s more it is killed, where a hangup is ignored: a run under nohup)
    check("away for longer: it is ended", ok and first.proc.poll() is not None and not server.shells.ptys)
    await back(user.client, was, "back-2")
    check("…the dialog is there when the page is back, and says so", dialogs(user) == [dialog] and answers == []
          and said() == "ended while this page was away · Again, or Close", said())
    emit(part(dialog, ui.button, "Again"), "click", {})
    ok = await until(lambda: typed(written).count("Password: ") == 2 and len(server.shells.ptys) == 1)
    second = next(iter(server.shells.ptys))
    check("Again: once more, in the same terminal", ok and second.running and "answer what it asks" in said(), said())
    disconnect(user.client)
    await until(lambda: second.done, 10)
    emit(part(dialog, ui.button, "Close"), "click", {})
    ok = await until(lambda: task.done() and not dialogs(user))
    check("Close closes it: not logged in", ok and answers == [None if kind == "check" else False], answers)
    check("…nothing of it waits any more", len(user.client.slurp_presence.ends) == waiting)
  simulate(core, scenario)


# ---- the page's own time, with real sockets through the holder

CLOSED = ("CLOSE", "CLOSED", "CLOSING")

def test_the_times(check):
  """The page and the ticket its socket needs are kept for the same time; NiceGUI's pings stay as they were"""
  from slurp.links import holder
  async def scenario(front):
    from nicegui import Client, core
    async with browser() as s:
      async with s.get(front.base + f"/?token={front.holder.web_token}") as r:
        cid = client_id(await r.text())
    check("a page without a connection is kept for 5 minutes, and so is its browser's ticket", away.KEEP == holder.WEB_GRACE == 300
          and Client.instances[cid].page.resolve_reconnect_timeout() == 300)
    check("a dead connection is found as soon as before", (core.sio.eio.ping_interval, core.sio.eio.ping_timeout) == (12, 6),
          (core.sio.eio.ping_interval, core.sio.eio.ping_timeout))
  with_front(scenario)


def test_a_page_goes_on_after_more_than_a_short_drop(check, monkeypatch):
  monkeypatch.setattr(away, "RECONNECT", 0.5)
  async def scenario(front):
    from nicegui import Client
    base = front.base
    token = (await front.command("web_link", link="L1"))["token"]
    async with browser() as s:
      async with s.get(base + f"/?token={token}") as r:
        cid = client_id(await r.text())
      _, ws, answer = await open_socket(s, base, cid)
      page = Client.instances.get(cid)
      check("open", connected(answer) and front.server.browsers() == 1, answer)
      await ws.close()
      await asyncio.sleep(2)
      check("away for longer than a short drop: kept, open in no browser", Client.instances.get(cid) is page and front.server.browsers() == 0
            and away.away_for(page) > 1.5, front.server.pages)
      async with s.get(base + f"/?token={token}", headers={"NiceGUI-Check": "connect_error"}, allow_redirects=False) as r:
        check("…it asks whether it is still there: yes", r.status == 204, r.status)
      status, ws, answer = await open_socket(s, base, cid)
      check("…it is back: the same page", connected(answer) and Client.instances.get(cid) is page and not away.away(page)
            and front.server.browsers() == 1, (status, answer))
      async with browser() as other:
        status, _, _ = await open_socket(other, base, cid)
        check("another browser, which knows its id: not", status == 403, status)
      await ws.close()
  with_front(scenario)


def test_a_links_end_ends_its_pages_that_are_away(check):
  """At once, not after the minutes they are kept: the pages, their browser's ticket, their sockets; also those of a page
  that came back"""
  async def scenario(front):
    from nicegui import Client
    h, base = front.holder, front.base
    token = (await front.command("web_link", link="L1"))["token"]
    kept = (await front.command("web_link", link="L2"))["token"]
    probe = {"NiceGUI-Check": "connect_error"}
    async with browser() as s, browser() as other:
      ids = []
      for tab in ("tab-1", "tab-2"):
        async with s.get(base + f"/?token={token}") as r:
          ids.append(client_id(await r.text()))
        _, ws, answer = await open_socket(s, base, ids[-1], tab=tab)
        assert connected(answer), answer
        await ws.close()
      _, back_again, answer = await open_socket(s, base, ids[1], tab="tab-2")
      async with other.get(base + f"/?token={kept}") as r:
        ids.append(client_id(await r.text()))
      _, ws, _ = await open_socket(other, base, ids[2])
      await ws.close()
      await until(lambda: away.away(Client.instances[ids[0]]) and away.away(Client.instances[ids[2]]))
      check("a page of the link is away, one came back; one of another link is away", connected(answer) and front.server.browsers() == 1
            and [away.away(Client.instances[i]) for i in ids] == [True, False, True])
      await asyncio.to_thread(front.server.end_link, "L1", None)
      check("the link ends: both pages are gone from the web UI at once, the other link's is kept", list(front.server.pages) == [ids[2]]
            and [i in Client.instances for i in ids] == [False, False, True], front.server.pages)
      await front.command("web_unlink", link="L1")
      closed = await back_again.receive(timeout=5)
      while closed.type.name == "TEXT": # (what was on its way)
        closed = await back_again.receive(timeout=5)
      check("…the socket of the one that came back is closed", closed.type.name in CLOSED, closed)
      check("…no ticket of it is left", [t.link for t in h.web_ui_tickets.values()] == ["L2"], h.web_ui_tickets)
      for i, tab in zip(ids, ("tab-1", "tab-2")):
        status, _, _ = await open_socket(s, base, i, tab=tab)
        check(f"…{tab} comes back: refused", status == 403, status)
      async with s.get(base + f"/?token={token}", headers=probe, allow_redirects=False) as r:
        check("…it asks whether it is still there: no", r.status == 403, r.status)
      status, ws, answer = await open_socket(other, base, ids[2])
      check("the other link's page comes back as it was", connected(answer), (status, answer))
      await ws.close()
  with_front(scenario)


def test_a_page_that_closes_as_its_link_ends_does_not_hold_the_others(check, monkeypatch):
  """Between slurp's look at which pages are open and its word to each: NiceGUI waits until the one that closed is back; the
  link's shells would go on as long, and slurp would keep its other pages (that one is given up after minutes)"""
  async def scenario(front):
    from nicegui import Client
    server, base = front.server, front.base
    token, ended = (await front.command("web_link", link="L1"))["token"], []
    monkeypatch.setattr(server.shells, "end", ended.append)
    async with browser() as s:
      ids, sockets = [], []
      for tab in ("tab-1", "tab-2"):
        async with s.get(base + f"/?token={token}") as r:
          ids.append(client_id(await r.text()))
        _, ws, answer = await open_socket(s, base, ids[-1], tab=tab)
        assert connected(answer), answer
        sockets.append(ws)
      await sockets[1].close() # (the second one is away: nothing to wait for)
      await until(lambda: away.away(Client.instances[ids[1]]))
      async def ends():
        job = asyncio.ensure_future(server._end_pages("L1", "Session ended.", delete=True))
        await asyncio.sleep(0) # (it has looked …)
        disconnect(Client.instances[ids[0]]) # (… and that one closes)
        return bool((await asyncio.wait([job], timeout=2))[0])
      check("a page closes just when slurp ends the pages of its link: that does not wait for it", await asyncio.to_thread(server.call, ends(), 5))
      check("…both pages are gone from the web UI, and the link's shells end", [i in Client.instances for i in ids] == [False, False]
            and ended == ["L1"], (list(server.pages), ended))
  with_front(scenario)


def test_a_reload_leaves_no_page_behind_for_minutes(check, monkeypatch):
  monkeypatch.setattr(away, "RECONNECT", 0.6)
  async def scenario(front):
    from nicegui import Client
    base = front.base
    async with browser() as s:
      ids, sockets = [], []
      async def load(tab):
        async with s.get(base + f"/?token={front.holder.web_token}") as r:
          ids.append(client_id(await r.text()))
        _, ws, answer = await open_socket(s, base, ids[-1], tab=tab)
        assert connected(answer), answer
        sockets.append(ws)
      there = lambda: [i in Client.instances for i in ids] # noqa: E731
      await load("tab-2")
      await sockets[-1].close() # (another browser tab, away)
      for _ in range(3):
        await load("tab-1")
        if len(ids) < 4:
          await sockets[-1].close()
      check("three loads of a browser tab: the pages before are there for a moment", there() == [True] * 4, there())
      ok = await until(lambda: there() == [True, False, False, True], 3)
      check("…then only the last one; another browser tab's page that is away is kept", ok and front.server.browsers() == 1, there())
      await load("tab-1") # (the page before still has its connection: a slow relay)
      await asyncio.sleep(1)
      check("the page before has its connection: it stays", there() == [True, False, False, True, True], there())
      await sockets[3].close()
      ok = await until(lambda: there() == [True, False, False, False, True], 3)
      check("…until that went", ok, there())
      await sockets[4].close()
      await asyncio.sleep(1.2)
      check("the last page is away: kept", there()[-1] and not there()[3], there())
  with_front(scenario)
