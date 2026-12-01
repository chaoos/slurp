"""The list of links and sessions in the web UI (web/linklist.py; NiceGUI's simulated browser): the dialog of the
header's control, with the terminal's columns, rows and texts (slurp/linkview.py) from the masked copies of the app's
snapshot: links, their sessions, a drive's folders, health, the link this page came through, the pages of the web UI
open through a web link; it follows the snapshot and counts time itself; a click chooses a row: the note says what it
is, the bar acts on it (Open: the link's window; Disconnect: the terminal's question, the app's refusal said here; on
the link the page came through: that it may end this page); the app hears that it is shown and that it is not, in
every way out; the Transfers tab lists the web links, without a drive. Against the app's own commands over a real
ShareManager whose links start nothing (fake_links.py)."""
import gc
import time

import pytest

from endpointkit import button, by_testid, click, closed, dialogs, text_of, top
from nicekit import emit
from transferkit import texts
from weblinkkit import came_through, control_of, notes, opened, until, with_tabs

pytest.importorskip("nicegui")

from slurp import linkview as LV  # noqa: E402

KEEP = "no-backdrop-dismiss"


def list_of(user):
  """The list's dialog of the user's page, as its object (web/linklist.py's LinkList)"""
  from slurp.web.linklist import LinkList
  return next((o for o in gc.get_objects() if isinstance(o, LinkList) and o.client is user.client and getattr(o, "dialog", None) is not None
               and not o.dialog.is_deleted), None)

async def open_list(user, core):
  """A click on the header's words -> the list's object, once its dialog is open"""
  emit(control_of(user).button, "click", {})
  await until(core, lambda: list_of(user) is not None and list_of(user).dialog.value, 3)
  return list_of(user)

def cells(row):
  """A row's cells as texts, in the columns' order"""
  return [texts(row[f"c{i}"]) for i in range(len(LV.LINK_COLUMNS))]

def rows_of(found):
  return {r["id"]: r for r in found.table.rows}

def choose(found, key):
  emit(found.table, "rowClick", [{}, rows_of(found)[key], 0])

def page_text(user):
  """Everything a page has: every element's text, value and props (a table's rows are props), and what it was told"""
  return " ".join(str(getattr(e, "text", "") or "") + str(getattr(e, "value", "") or "") + str(e.props) for e in user.client.elements.values()) \
    + " ".join(user.notify.messages)

class Conn:
  """A session's SSH connection: closed or not"""
  closed = False
  def close(self):
    self.closed = True


def test_the_table_of_links_and_sessions(check, core):
  from test_pages import simulate
  from slurp.web import linklist
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    await opened(user, server, core)
    found = await open_list(user, core)
    check("a click on the header's words: the list's dialog, of the tab shown; the app hears that it is shown, with the tab whose drive it shows",
          found is not None and found.uid == 11 and core.link_viewers == {(user.client.id, "links"): 11}, core.link_viewers)
    check("it only shows and acts: a click beside it closes it too", KEEP not in found.dialog.props and "persistent" not in found.dialog.props
          and button(found.dialog, "Close") is not None, found.dialog.props)
    check("no links: said, with the page's controls that make one (no key of the terminal); no table, nothing to act on",
          found.title.text == linklist.NO_LINKS and "From your own terminal…, Map a directory… or This slurp in your browser…" in found.title.text
          and not found.table.visible and not found.bar.visible and text_of(found.note) == "", found.title.text)
    shell = core.link("shell", "daint")
    drive = core.link("drive", "daint", read_only=True)
    other = core.link("shell", "jureca")
    web = core.link("web", "daint", cloudflare=True, expiry=None)
    plain = core.link("shell", "daint", ready=False)
    s1 = core.session(shell, term="xterm", size=(120, 40), bytes_in=2048, bytes_out=1024)
    core.session(drive, kind="drive", path="/scratch/me")
    d2 = core.session(drive, kind="drive", path="/scratch/me")
    d3 = core.session(drive, kind="drive", path="/users/me")
    await until(core, lambda: len(found.table.rows) == 7)
    rows = rows_of(found)
    check("the terminal's columns; the links of the tab shown and the web links, in the order made, each with its sessions under it (not another tab's)",
          [c["label"] for c in found.table.columns] == list(LV.LINK_COLUMNS) and list(rows) ==
          [f"link|{shell.id}", f"session|{shell.id}|{s1.id}", f"link|{drive.id}", f"session|{drive.id}|{d2.id}", f"session|{drive.id}|{d3.id}",
           f"link|{web.id}", f"link|{plain.id}"] and other.id not in str(found.table.rows), list(rows))
    check("the title, without the terminal's click", found.title.text == "Links: shells and drives from your own terminal, web views of this slurp"
          and found.table.visible and found.bar.visible, found.title.text)
    c = cells(rows[f"link|{shell.id}"])
    check("a link's row: its id, health, what it is, since when, how long, its relay, its logins",
          c[0] == shell.id and c[1].startswith("●") and c[2] == "❯ shell: shell on daint" and c[7] == "1 open, 1 logins" and all(c[3:7]), c)
    c = cells(rows[f"session|{shell.id}|{s1.id}"])
    check("a session's row, under its link: health, open and for how long, its client, its traffic and terminal; no hint at a click",
          c[0] == f"  └ {s1.id}" and c[2].startswith("shell open · 0:0") and c[5] == "OpenSSH_9.6" and c[6] == "2.0 kB in, 1.0 kB out, xterm 120×40" and c[7] == ""
          and "click: disconnect" not in page_text(user), c)
    c = cells(rows[f"link|{drive.id}"])
    check("a drive link: its tab, read only", c[2] == "⏏ drive: daint (read only)" and c[7] == "3 open, 3 logins", c)
    c = cells(rows[f"session|{drive.id}|{d2.id}"])
    check("…a row per folder: its newest session, the ones before it counted as reconnects", c[2].startswith("/scratch/me · open · 0:0") and c[2].endswith(" · reconnected 1×")
          and cells(rows[f"session|{drive.id}|{d3.id}"])[2].startswith("/users/me · open"), c)
    c = cells(rows[f"link|{web.id}"])
    check("a Cloudflare web link: this whole slurp, no logins", c[2] == "◈ web: this slurp (all tabs)" and c[7] == "the address opens it (no logins)" and c[0] == web.id, c)
    c, used = cells(rows[f"link|{plain.id}"]), cells(rows[f"link|{shell.id}"])
    check("a link whose relay is not ready: its health and state say so; one that was used: no more logins", c[1] == "● connecting" and c[5] == "connecting to the relay ssh-j.com"
          and c[6].startswith("takes logins: once, for 59:5") and c[7] == "0 open, 0 logins" and used[1] == "● healthy" and used[5] == "ready, via ssh-j.com"
          and used[6] == "takes no more logins: used", (c, used))
    came_through(user, server, web)
    await until(core, lambda: "1 page" in cells(rows_of(found)[f"link|{web.id}"])[7])
    c = cells(rows_of(found)[f"link|{web.id}"])
    check("the link this page came through: marked; the pages of the web UI open through a web link: counted (decision 5)",
          c[0] == f"{web.id} ◀ this view" and c[7] == "the address opens it (no logins) · 1 page of the web UI open", c)
    check("nothing secret in the page: the rows come from the masked copies", shell.password and shell.password not in page_text(user)
          and drive.password not in page_text(user) and "SECRET-TOKEN" not in page_text(user))
    # it follows the snapshot, and counts time itself
    s2 = core.session(shell)
    await until(core, lambda: f"session|{shell.id}|{s2.id}" in rows_of(found))
    check("a new session: its row comes", f"session|{shell.id}|{s2.id}" in rows_of(found) and cells(rows_of(found)[f"link|{shell.id}"])[7] == "2 open, 2 logins")
    core.end(s2)
    await until(core, lambda: "ended" in cells(rows_of(found)[f"session|{shell.id}|{s2.id}"])[2])
    check("…ended: said in its row", cells(rows_of(found)[f"session|{shell.id}|{s2.id}"])[2].startswith("shell ended · 0:0"), cells(rows_of(found)[f"session|{shell.id}|{s2.id}"]))
    await until(core, lambda: False, 0.3)
    published, sent = len(core.xfer.published), found.table.rows
    found.draw()
    check("drawn again with nothing new: the rows are not sent again", found.table.rows is sent)
    found.now = lambda: time.time() + 65
    found.draw()
    c = cells(rows_of(found)[f"session|{shell.id}|{s1.id}"])
    check("the durations are counted in the page (a minute later: nothing was published for it), the same rows by their keys",
          c[2].startswith("shell open · 1:0") and len(core.xfer.published) == published and list(rows_of(found))[:2] == [f"link|{shell.id}", f"session|{shell.id}|{s1.id}"], c)
    found.now = time.time
    core.manager_links.revoke(plain)
    await until(core, lambda: "revoked" in " ".join(cells(rows_of(found)[f"link|{plain.id}"])) or "closed" in " ".join(cells(rows_of(found)[f"link|{plain.id}"])))
    check("a link revoked: its row says so", any(word in " ".join(cells(rows_of(found)[f"link|{plain.id}"])) for word in ("revoked", "closed")), cells(rows_of(found)[f"link|{plain.id}"]))
    click(button(found.dialog, "Close"))
    ok = await closed(user, core) and await until(core, lambda: not core.link_viewers, 2)
    check("Close: the dialog is gone, the app hears that the list is not shown any more", ok and core.link_viewers == {} and found.dialog.is_deleted, core.link_viewers)
    before = len(core.xfer.published)
    core.session(shell)
    await until(core, lambda: len(core.xfer.published) > before, 1)
    check("…and nothing of it is drawn after", found.table.is_deleted)
  simulate(core, scenario)


def test_the_row_chosen_open_and_disconnect(check, core, monkeypatch):
  from test_pages import simulate
  from slurp.web import linklist, linkwindow
  with_tabs(core)
  windows = []
  async def open_link(view, link_id):
    windows.append(link_id)
  monkeypatch.setattr(linkwindow, "open_link", open_link)
  async def scenario(user, server):
    await opened(user, server, core)
    shell, web = core.link("shell", "daint"), core.link("web", "daint", expiry=None)
    s1, s2 = core.session(shell), core.session(shell)
    w1 = core.session(web, kind="web")
    for s in (s1, s2, w1):
      s.conn = Conn()
    found = await open_list(user, core)
    await until(core, lambda: len(found.table.rows) == 5)
    can = lambda: sorted(name for name, b in found.buttons.items() if b.enabled)
    check("the first row is the one chosen (a radio mark), the note below says what it is; a link: Open, not Disconnect",
          found.row.id == f"link|{shell.id}" and [r["id"] for r in found.table.selected] == [f"link|{shell.id}"] and "<q-radio" in found.table.slots["body-selection"].template
          and text_of(found.note) == f"Link {shell.id}: shell · shell on daint" and can() == ["open"], (text_of(found.note), can()))
    click(found.buttons["open"])
    await until(core, lambda: windows == [shell.id], 2)
    check("Open: the link's window (web/linkwindow.py), by its id", windows == [shell.id], windows)
    emit(found.table, "open", web.id)
    await until(core, lambda: len(windows) == 2, 2)
    check("a click on a link's id: its window, and its row is the one chosen", windows == [shell.id, web.id] and found.row.id == f"link|{web.id}", (windows, found.row.id))
    choose(found, f"session|{shell.id}|{s1.id}")
    check("a click chooses a row: an open session: Disconnect too", found.row.id == f"session|{shell.id}|{s1.id}" and can() == ["disconnect", "open"]
          and text_of(found.note) == f"Session {s1.id} of link {shell.id} (shell on daint)", (can(), text_of(found.note)))
    click(found.buttons["open"])
    await until(core, lambda: len(windows) == 3, 2)
    check("…Open of a session's row: its link's window", windows[-1] == shell.id, windows)
    click(found.buttons["disconnect"])
    await until(core, lambda: len(dialogs(user)) == 2, 2)
    ask = top(user)
    check("Disconnect: the terminal's question, in a dialog that asks (a click beside it does not close it); no warning for a link this page did not come through",
          ask is not found.dialog and ask.props.get(KEEP) is True and text_of(ask) ==
          f"Disconnect session {s1.id}End the shell of link {shell.id} (shell on daint) from OpenSSH_9.6?NoDisconnect", text_of(ask))
    click(button(ask, "No"))
    await closed(user, core, 1)
    check("…No: nothing happens, the list stays", not s1.conn.closed and found.dialog.value and len(dialogs(user)) == 1)
    click(found.buttons["disconnect"])
    await until(core, lambda: len(dialogs(user)) == 2, 2)
    click(button(top(user), "Disconnect"))
    await until(core, lambda: s1.conn.closed, 2)
    check("…Disconnect: the app disconnects that session (and no other)", s1.conn.closed and not s2.conn.closed and len(dialogs(user)) == 1)
    core.end(s1)
    await until(core, lambda: can() == ["open"])
    check("an ended session: no Disconnect, its note says so", can() == ["open"] and text_of(found.note).endswith(" · ended"), text_of(found.note))
    # the app's refusal: it ended while the question was open
    choose(found, f"session|{shell.id}|{s2.id}")
    click(found.buttons["disconnect"])
    await until(core, lambda: len(dialogs(user)) == 2, 2)
    s2.ended = time.time() # (the app has not said so yet)
    click(button(top(user), "Disconnect"))
    await until(core, lambda: "that session has ended already" in notes(user), 2)
    check("a session that ended meanwhile: the app's refusal, said in this page", "that session has ended already" in notes(user) and not s2.conn.closed, notes(user))
    # the link this page came through (per link: decision 8)
    came_through(user, server, web)
    choose(found, f"link|{web.id}")
    found.draw()
    check("the link this page came through (an SSH web link: the page knows its link, not its session): marked in its row, its note says so",
          text_of(found.note) == f"Link {web.id}: web · this slurp on testhost · this page came through this link"
          and cells(rows_of(found)[f"link|{web.id}"])[0] == f"{web.id} ◀ this view" and "this view" not in cells(rows_of(found)[f"session|{web.id}|{w1.id}"])[0]
          and "this view" not in cells(rows_of(found)[f"link|{shell.id}"])[0], (text_of(found.note), cells(rows_of(found)[f"link|{web.id}"])[0]))
    choose(found, f"session|{web.id}|{w1.id}")
    check("…a session of it: Disconnect may end this page", text_of(found.note).endswith("this page came through this link: Disconnect may end this page"), text_of(found.note))
    click(found.buttons["disconnect"])
    await until(core, lambda: len(dialogs(user)) == 2, 2)
    check("…its question warns that this may end this page", linklist.MAY_END_PAGE in text_of(top(user)) and "may end this page" in linklist.MAY_END_PAGE
          and "this very view" not in text_of(top(user)), text_of(top(user)))
    told = len(notes(user))
    real = core.session_disconnect
    async def ends_the_page(link_id, session_id):
      await real(link_id, session_id)
      user.client._deleted = True # (its tunnel ended: the page is gone when the answer comes)
      return False, "an answer for a page that is gone"
    monkeypatch.setattr(core, "session_disconnect", ends_the_page)
    click(button(top(user), "Disconnect"))
    await until(core, lambda: w1.conn.closed, 2)
    await until(core, lambda: False, 0.2)
    user.client._deleted = False
    check("…and after it the page is not touched (it may be gone)", w1.conn.closed and len(notes(user)) == told, notes(user)[told:])
    monkeypatch.setattr(core, "session_disconnect", real)
    # the link is gone while its row is chosen
    for d in dialogs(user)[1:]:
      d.submit(False)
    choose(found, f"link|{shell.id}")
    core.manager_links.links.remove(shell)
    core.links_update()
    await until(core, lambda: f"link|{shell.id}" not in rows_of(found))
    check("a link that is gone: its rows go, the row in its place is the one chosen", f"link|{shell.id}" not in rows_of(found) and found.row.id == f"link|{web.id}", found.row.id)
    asked = len(windows)
    emit(found.table, "open", shell.id)
    await until(core, lambda: "that link is gone" in notes(user), 2)
    check("…its window, asked for by a click that was on its way: said, none opened", "that link is gone" in notes(user) and len(windows) == asked, notes(user)[-2:])
    found.dialog.close() # (a click beside it)
    ok = await until(core, lambda: not core.link_viewers and found.dialog.is_deleted, 2)
    check("a click beside the list closes it: the app hears that it is not shown any more", ok, core.link_viewers)
  simulate(core, scenario)


def test_the_list_per_tab_and_in_the_transfers_tab(check, core):
  from test_pages import simulate
  from slurp.web import linklist
  local, daint, jureca = with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    shell, web, here = core.link("shell", "daint"), core.link("web", "daint", expiry=None), core.link("shell", "Local")
    found = await open_list(user, core)
    section = by_testid(found.dialog, "drive-title")
    check("a cluster's tab: its drive first, titled with where it mounts (decision 4), then the table", found.drive_box.visible and section is not None
          and section.text == f"Drive of daint · On the machine slurp runs on ({core.links()['host']})"
          and [r["link"] for r in found.table.rows] == [shell.id, web.id], section and section.text)
    emit(control_of(user).button, "click", {}) # (a second click while it is open)
    await until(core, lambda: False, 0.2)
    check("one list per page", len(dialogs(user)) == 1, len(dialogs(user)))
    click(button(found.dialog, "Close"))
    await until(core, lambda: not core.link_viewers and found.dialog.is_deleted, 2)
    view.tabs.set_value("10")
    await until(core, lambda: view.shown == 10, 2)
    found = await open_list(user, core)
    check("the local tab: no drive (its files are on the machine slurp runs on), its links and the web links", found.uid == 10 and not found.drive_box.visible
          and [r["link"] for r in found.table.rows] == [web.id, here.id] and found.title.text == linklist.TITLE, [r["link"] for r in found.table.rows])
    click(button(found.dialog, "Close"))
    await until(core, lambda: not core.link_viewers and found.dialog.is_deleted, 2)
    view.tabs.set_value("transfers")
    await until(core, lambda: view.in_transfers, 2)
    found = await open_list(user, core)
    check("the Transfers tab (no tab of a cluster): the web links only, no drive; the app shows no tab's drive for it",
          found.uid is None and not found.drive_box.visible and [r["link"] for r in found.table.rows] == [web.id] and found.title.text == linklist.WEB_TITLE
          and core.link_viewers == {(user.client.id, "links"): None}, (found.title.text, core.link_viewers))
    core.manager_links.links.remove(web)
    core.links_update()
    await until(core, lambda: not found.table.rows)
    check("…none: said, with the control that makes one", found.title.text == "Links: no web link. This slurp in your browser… makes one." and not found.table.visible, found.title.text)
    click(button(found.dialog, "Close"))
    ok = await closed(user, core) and await until(core, lambda: not core.link_viewers, 2)
    check("…closed: not shown any more", ok and not core.link_viewers)
    view.tabs.set_value("12")
    await until(core, lambda: view.shown == 12 and not view.in_transfers, 2)
    found = await open_list(user, core)
    check("a tab that is not logged in: its drive section all the same (not mounted: Mount… only)", found.uid == 12 and found.drive_box.visible
          and [b.text for b in found.drive_box.descendants() if hasattr(b, "text") and b.visible and b.text in ("⏏ Mount…", "Unmount", "Remount", "Force unmount")] == ["⏏ Mount…"])
    check("an old link that ended long ago is not listed (the terminal's rule)", linklist.shown_links(view, 11) == [l for l in core.links()["links"] if l.id == shell.id]
          and linklist.shown_links(view, 11, time.time() + 4000) == linklist.shown_links(view, 11))
  simulate(core, scenario)
