"""The web UI's page in NiceGUI's simulated browser (no JavaScript): the app's tabs (its core) in the header, the one
this browser shows, the state of its connection, Connect, the tab's shared login."""
import asyncio

import pytest

from nicekit import tab

pytest.importorskip("nicegui")


def simulate(core, scenario):
  """Run scenario(user, server) against the web UI's pages (a User of NiceGUI's: a simulated browser tab)"""
  async def run():
    from nicegui.testing.user_simulation import user_simulation
    from slurp.web import pages
    from slurp.web.server import WebServer
    async with user_simulation() as user:
      server = WebServer(core)
      pages.build(server) # (after the simulation began: it clears the pages)
      await scenario(user, server)
  asyncio.run(run())


def tab_labels(user, transfers=False):
  """The labels of the app's tabs in the header, in their order (transfers: with the Transfers tab, which is always
  there, first: test_transfers_tab.py)"""
  from nicegui import ui
  tabs = min(user.find(ui.tabs).elements, key=lambda e: e.id, default=None) # (the header's: made first)
  def label(t): # (its dot and its spinner as the terminal's marks: ● connected, ◌ connecting, ○ not; ⟳ its list loads)
    dot = getattr(t, "slurp_dot", None)
    kind = next((c for c in dot.classes if c in ("good", "warn", "bad", "busy", "idle")), None) if dot is not None else None
    mark = {"busy": "◌", "idle": "○"}.get(kind, "●" if kind else "")
    spin = getattr(t, "slurp_spin", None)
    return " ".join(w for w in (t.label, mark, "⟳" if spin is not None and spin.visible else "") if w)
  return [label(t) for t in tabs.default_slot.children if transfers or t.props.get("name") != "transfers"] if tabs is not None else []


async def until(cond, t=3):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def test_the_tabs_and_their_connections(check, core):
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("slurp")
    check("the app's tabs in the header, a remote one with the dot of its connection",
          tab_labels(user) == ["Local", "daint ●", "jureca ○"], tab_labels(user))
    await user.should_see("user@daint.alps.cscs.ch · healthy · 12 ms") # (its dot: the pill's)
    check("it starts on the tab the TUI shows (daint): where, and the state of its connection", True)
    core.rows[2] = dict(core.rows[2], connection="◌ connecting", state="connecting", needs_login=False)
    core.rows.append(tab(13, "new", "new", "○ not connected", "warn", "new", "new", ready=False, needs_login=True))
    server.push(None, "tabs", core.tabs()) # (as the app publishes them: from another thread, through NiceGUI's loop)
    ok = await until(lambda: len(tab_labels(user)) == 4)
    check("it follows what the app publishes: a connection's new state, a new tab",
          ok and tab_labels(user) == ["Local", "daint ●", "jureca ◌", "new ○"], tab_labels(user))
    core.rows[1] = dict(core.rows[1], loading=True, status_page="https://status.cscs.ch/")
    server.push(None, "tabs", core.tabs())
    from nicegui import ui
    def status_links():
      return [e for e in user.client.elements.values() if isinstance(e, ui.link) and e.visible and e.props.get("href") == "https://status.cscs.ch/"]
    ok = await until(lambda: tab_labels(user)[1] == "daint ● ⟳" and status_links())
    check("its list loading: ⟳ on its tab; the login failing: its site's status page, linked (a new browser tab)",
          ok and status_links()[0].text == "check status.cscs.ch", tab_labels(user))
    del core.rows[1]
    server.push(None, "tabs", core.tabs())
    ok = await until(lambda: len(tab_labels(user)) == 3)
    check("a tab closed in the TUI: gone; the browser shows another one", ok and tab_labels(user) == ["Local", "jureca ◌", "new ○"],
          tab_labels(user))
    core.rows.clear()
    server.push(None, "tabs", core.tabs())
    await user.should_see("No tabs. The + button above adds a connection")
    check("every tab closed in the TUI: none, and how to add one", tab_labels(user) == [], tab_labels(user))
    check("the page knows which web link it came through (none here: no holder in front)", list(server.pages.values()) == [""], server.pages)
  simulate(core, scenario)


def visible(element):
  """Shown: it and every element it is in"""
  while element is not None:
    if not element.visible:
      return False
    element = element.parent_slot.parent if element.parent_slot is not None else None
  return True


def test_connect_and_the_login(check, core, monkeypatch):
  from nicegui import ui
  written = []
  monkeypatch.setattr(ui.xterm, "write", lambda self, data: written.append(data))
  monkeypatch.setattr(ui.xterm, "run_terminal_method", lambda self, name, *args, **kw: written.append((name, *args)))
  async def scenario(user, server):
    await user.open("/")
    tabs = min(user.find(ui.tabs).elements, key=lambda e: e.id) # (the header's, made first; a set has no order)
    tabs.value = "12" # (the browser shows jureca)
    await user.should_see("Not connected to jureca")
    def shown(kind, cond):
      return [e for e in user.client.elements.values() if isinstance(e, kind) and cond(e) and visible(e)]
    check("not connected, no jobs: Connect in place of the table; the list's controls stay (since, scope, Reload)",
          not shown(ui.table, lambda e: any(c["name"] == "jobid" for c in e.columns)) and shown(ui.button, lambda e: e.text == "Reload")
          and shown(ui.select, lambda e: e.value == "1d"))
    user.find("Connect").click()
    ok = await until(lambda: ("connect", 12) in core.calls)
    check("Connect: the app connects the tab", ok, core.calls)
    core.login = {"session": 7, "snapshot": b"\x1b[2J(jureca) Password: ", "size": (80, 24), "done": False, "code": None,
                  "title": "SSH login: jureca"}
    core.rows[2] = dict(core.rows[2], state="connecting", wanted=True, needs_login=False,
                        login={"session": 7, "done": False, "code": None, "may_need_user": False})
    server.push(None, "tabs", core.tabs())
    await user.should_see("SSH login: jureca")
    await user.should_see("Connecting to jureca …")
    check("…its login shows in this browser at once (it asked): its size, its screen as it is",
          ("resize", 80, 24) in written and "\x1b[2J(jureca) Password: " in written, written)
    term = list(user.find(ui.xterm).elements)[0]
    await core_typed(term, "secret\r\x1b[?62;22c")
    ok = await until(lambda: any(c[0] == "login_write" for c in core.calls))
    check("the browser's keys go to the login, without xterm.js's own answers to terminal queries",
          ok and ("login_write", 12, b"secret\r") in core.calls, core.calls)
    core.sinks[0]("data", "Permission denied\r\n".encode())
    ok = await until(lambda: "Permission denied\r\n" in written)
    check("the login's output as it comes", ok, written[-3:])
    core.sinks[0]("ended", 255)
    await user.should_see("ended (exit code 255)")
    core.rows[2] = dict(core.rows[2], state="broken", wanted=True, needs_login=True, login={"session": 7, "done": True, "code": 255, "may_need_user": False})
    server.push(None, "tabs", core.tabs())
    await user.should_see("Log in again")
    user.find("Log in again").click()
    ok = await until(lambda: ("login_again", 12) in core.calls)
    check("an ended login stays here, with Log in again", ok, core.calls)
  simulate(core, scenario)


async def core_typed(term, text):
  """What xterm.js sends when the user types (its data event)"""
  from nicegui.events import GenericEventArguments
  for listener in term._event_listeners.values():
    if listener.type == "data":
      await asyncio.sleep(0)
      listener.handler(GenericEventArguments(sender=term, client=term.client, args=text))
