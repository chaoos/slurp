"""Adding and closing tabs with more than one view (web/tabsbar.py with the page as it is, NiceGUI's simulated
browser): two browsers and slurp's terminal showing one tab (the close question says who else shows it; Close tab
closes it for all of them, each shows another tab and hears who closed it; a tab added in one browser is shown there
only); a tab closed by another view while this page has a directory's subtab with a search running, a shell, and
dialogs of that tab open: its work ends, its dialogs go, the page shows another tab, nothing raises; New endpoint… → SSH. Against the
app's own commands over the stand-in app (fake_tabs.py); part A's form of a new tab is stood in for."""
import logging
import time

import pytest

from endpointkit import button, by_testid, click, dialogs, text_of, to_endpoints, top
from tabskit import came_through, notes, opened, tab_buttons, until, values, view_of, with_tabs
from test_tabsbar import errors, form_of, press_close, question

pytest.importorskip("nicegui")


def second_browser():
  """Another browser's page of the same web UI (its own client) -> its User"""
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  return User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))

def panel_button(view, uid, text):
  """A button of a tab's panel (beside its subtabs) whose label ends with text"""
  from nicegui import ui
  return next(e for e in view.panels[uid].box.descendants() if isinstance(e, ui.button) and (e.text or "").endswith(text))


def test_two_browsers_and_the_terminal(check, core, monkeypatch, caplog):
  from test_pages import simulate, tab_labels
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  core.rows[1] = dict(core.rows[1], in_tui=True)
  answers = []
  form_of(core, monkeypatch, answers)
  async def scenario(user, server):
    view = await opened(user, server, core)
    other = second_browser()
    await other.open("/")
    theirs = view_of(other)
    came_through(user, server, "w1")
    came_through(other, server, "w2")
    check("two browsers, both on the tab slurp's terminal shows", view.shown == 11 and theirs.shown == 11 and theirs is not view
          and server.showing == {user.client.id: 11, other.client.id: 11}, server.showing)
    # ---- a tab added in one browser
    answers.append(values(destination="eiger"))
    click(tab_buttons(user, "+")[0])
    await until(core, lambda: view.shown != 11 and len(theirs.rows) == 4, 3)
    uid = view.shown
    told = "tab eiger added from a browser (through web link w1): ssh eiger"
    check("+ in one browser: it shows the new tab; the other browser gets the tab in its header and keeps showing its own", view.rows[uid]["name"] == "eiger"
          and theirs.shown == 11 and theirs.tabs.value == "11" and uid not in theirs.panels and tab_labels(other) == ["Local", "daint ●", "jureca ○", "eiger ○"]
          and len(tab_buttons(other, "✕")) == 4, (view.shown, theirs.shown, tab_labels(other)))
    check("…the terminal keeps its tab; every view hears who added it, once", ("add_cluster", "eiger", False) in core.calls and core.xfer.cluster is core.clusters[11]
          and notes(user) == [told] and notes(other) == [told] and core.xfer.notes[-1][0] == told, (notes(user), notes(other), core.xfer.notes))
    # ---- the close question: who else shows the tab
    press_close(theirs, uid)
    dialog = await question(other, core)
    check("…of a tab only another browser shows", dialog is not None and "(1 other page of the web UI shows it)." in text_of(dialog) and top(user) is None,
          dialog and text_of(dialog))
    click(button(dialog, "No"))
    await until(core, lambda: top(other) is None, 2)
    view.tabs.set_value("11")
    press_close(view, 11)
    dialog = await question(user, core)
    check("✕ of a tab the terminal and another browser show too: the question says so (the asking page is not counted)", dialog is not None and text_of(dialog).endswith(
      "It closes in every view: in slurp's terminal and in every browser, with the shells and subtabs each has open in it (slurp's terminal shows it now and 1 other page "
      "of the web UI shows it).NoClose tab"), dialog and text_of(dialog))
    click(button(dialog, "No"))
    await until(core, lambda: top(user) is None, 2)
    theirs.tabs.set_value("transfers")
    await until(core, lambda: theirs.in_transfers, 2)
    press_close(view, 11)
    dialog = await question(user, core)
    check("…a browser that shows Transfers shows no tab", dialog is not None and text_of(dialog).endswith("(slurp's terminal shows it now).NoClose tab"), dialog and text_of(dialog))
    click(button(dialog, "No"))
    await until(core, lambda: top(user) is None, 2)
    theirs.tabs.set_value("11")
    await until(core, lambda: theirs.shown == 11 and not theirs.in_transfers, 2)
    # ---- both ask; one closes
    press_close(view, 11)
    mine = await question(user, core)
    press_close(theirs, 11)
    asked = await question(other, core)
    count = len(notes(user)), len(notes(other))
    click(button(mine, "Close tab"))
    await until(core, lambda: 11 not in view.rows and 11 not in theirs.rows and top(other) is None, 3)
    told = "tab daint closed from a browser (through web link w1)"
    check("Close tab in one browser: the tab is gone in both; each shows another tab, as the terminal: the one it showed before (the tab it added), or, "
          "having shown no other, the tab now in its place", ("close_cluster", 11) in core.calls and view.shown == uid and theirs.shown == 12
          and view.panels[uid].box.visible and theirs.panels[12].box.visible and tab_labels(user) == tab_labels(other) == ["Local", "jureca ○", "eiger ○"]
          and 11 not in view.panels and 11 not in theirs.panels, (view.shown, theirs.shown, tab_labels(other)))
    check("…both hear who closed it, once; the terminal too", notes(user)[count[0]:] == [told] and notes(other)[count[1]:] == [told] and core.xfer.notes[-1][0] == told,
          (notes(user)[count[0]:], notes(other)[count[1]:]))
    check("…the other browser's question of that tab is gone with it", top(other) is None and asked.is_deleted, asked.is_deleted)
    check("…the app knows what each shows now", server.showing == {user.client.id: uid, other.client.id: 12}, server.showing)
    # ---- the other one closes the rest: this page has no tabs, + adds
    for name, tab in (("Local", 10), ("jureca", 12), ("eiger", uid)):
      press_close(theirs, tab)
      click(button(await question(other, core), "Close tab"))
      await until(core, lambda: tab not in view.rows, 3)
    check("every tab closed in the other browser: both say that there are none; who closed the last", view.no_tabs.visible and theirs.no_tabs.visible and tab_labels(user) == []
          and notes(user)[-1] == "tab eiger closed from a browser (through web link w2)" and view.shown is None, (tab_labels(user), notes(user)[-1]))
    answers.append(values())
    click(tab_buttons(user, "+")[0])
    await until(core, lambda: view.shown is not None and len(theirs.rows) == 1, 3)
    check("+ in a page without tabs: its new tab is shown; the other browser shows it too (the only one, as a page that opens)", view.rows[view.shown]["name"] == "Local"
          and not view.no_tabs.visible and not theirs.no_tabs.visible and theirs.shown == view.shown, (view.shown, theirs.shown))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_a_tab_closed_by_another_view_under_a_page_at_work(check, core, monkeypatch, caplog, tmp_path):
  """The page shows a tab with a directory's subtab (a search of the subdirectories runs in a worker), a shell of its
  own and dialogs of the tab open; the tab is closed from another browser, then the next one in slurp's terminal"""
  import slurp.web.shells as web_shells
  from nicegui import ui
  from slurp.cluster import listing
  from slurp.web.dirview import DirView
  from test_pages import tab_labels
  from test_shells import shells_of, simulate, terms
  caplog.set_level(logging.WARNING)
  monkeypatch.setattr(ui.xterm, "write", lambda self, data: None)
  monkeypatch.setattr(ui.xterm, "run_terminal_method", lambda self, name, *args, **kw: None)
  monkeypatch.setattr(web_shells, "TAB_CHECK", 0.1)
  monkeypatch.setenv("HOME", str(tmp_path))
  monkeypatch.setenv("SHELL", "/bin/sh")
  (tmp_path / "work" / "run").mkdir(parents=True)
  batches = []
  def search_batch(dirs, text): # (a tree without end, a batch at a time)
    batches.append(dirs)
    time.sleep(0.05)
    return [], [f"{d}/sub" for d in dirs]
  monkeypatch.setattr(listing, "search_batch", search_batch)
  local, daint, jureca = with_tabs(core)
  local.places = [("Home", str(tmp_path / "work"))]
  async def scenario(user, server):
    view = await opened(user, server, core)
    other = second_browser()
    await other.open("/")
    theirs = view_of(other)
    came_through(other, server, "w2")
    view.tabs.set_value("10")
    await until(core, lambda: view.shown == 10 and 10 in view.panels, 2)
    panel = view.panels[10]
    # a directory's subtab, searching its subdirectories (a worker of the page, a batch at a time)
    panel.open_view("dir 1", lambda box: DirView(panel, box, str(tmp_path / "work"), crumbs=["Local"]), label="work")
    folder = panel.views["dir 1"][2]
    await until(core, lambda: len(folder.table.rows) >= 2, 3)
    folder.search.set_value("*.never")
    folder.recursive.set_value(True)
    await until(core, lambda: len(batches) >= 3, 5)
    # a shell of this browser's on the tab
    click(panel_button(view, 10, "Shell on the cluster"))
    await until(core, lambda: top(user) is not None and button(top(user), "In slurp") is not None, 3)
    click(button(top(user), "In slurp"))
    await until(core, lambda: len(shells_of(server)) == 1 and shells_of(server)[0].pty is not None and len(terms(user)) == 1, 5)
    shell = shells_of(server)[0] if shells_of(server) else None
    # dialogs of the tab: where a second shell opens, Open a directory…
    click(panel_button(view, 10, "Shell on the cluster"))
    await until(core, lambda: len(dialogs(user)) == 1, 3)
    click(panel_button(view, 10, "Open a directory…"))
    await until(core, lambda: len(dialogs(user)) == 2, 3)
    check("the page at work on its tab: a directory's subtab with a search running, a shell, two dialogs", len(batches) >= 3 and shell is not None and not shell.done
          and list(panel.views) == ["dir 1", f"shell {shell.id}"] and len(dialogs(user)) == 2, (len(batches), list(panel.views), len(dialogs(user))))
    # ---- another browser closes the tab
    press_close(theirs, 10)
    click(button(await question(other, core), "Close tab"))
    await until(core, lambda: 10 not in view.rows and shell.done, 5)
    check("the tab closed from another browser: this page shows another tab, its panel of the closed one is gone", view.shown == 11 and view.tabs.value == "11"
          and 10 not in view.panels and panel.box.is_deleted and view.panels[11].box.visible and tab_labels(user) == ["daint ●", "jureca ○"], (view.shown, tab_labels(user)))
    check("…it hears who closed it", notes(user)[-1] == "tab Local closed from a browser (through web link w2)", notes(user))
    check("…its shell of that tab ended", shell.done and shells_of(server) == [] and terms(user) == [], shells_of(server))
    await until(core, lambda: False, 0.3)
    after = len(batches)
    await until(core, lambda: False, 0.5)
    check("…the search of its directory's subtab stopped", len(batches) <= after + 1, (after, len(batches)))
    check("…the dialogs of that tab (where a shell opens, Open a directory…) went with it, as closed without an answer", dialogs(user) == [] and shells_of(server) == []
          and list(view.panels) == [11] and list(view.panels[11].views) == [], (len(dialogs(user)), list(view.panels)))
    # ---- the next one: closed in slurp's terminal, with its window Map a directory and the setup of a link to its shell open
    click(panel_button(view, 11, "Map a directory…"))
    await until(core, lambda: top(user) is not None and by_testid(top(user), "drive-window-title") is not None, 3)
    window = top(user)
    click(panel_button(view, 11, "Shell on the cluster"))
    await until(core, lambda: len(dialogs(user)) == 2 and button(top(user), "From your own terminal…") is not None, 3)
    click(button(top(user), "From your own terminal…"))
    await until(core, lambda: len(dialogs(user)) == 2 and by_testid(top(user), "link-setup") is not None, 3)
    setup = top(user)
    check("the window Map a directory of the next tab and the setup of a link to its shell: open, the app follows its drive for the window",
          by_testid(window, "drive-window-title") is not None and by_testid(setup, "link-setup") is not None and core.link_viewers == {(user.client.id, "drive 11"): 11},
          (len(dialogs(user)), core.link_viewers))
    await core.tab_close(11, by=None)
    await until(core, lambda: 11 not in view.rows and not dialogs(user) and not core.link_viewers, 3)
    check("a tab closed in slurp's terminal: the page moves on and hears it", view.shown == 12 and 11 not in view.panels and notes(user)[-1] == "tab daint closed in slurp's terminal",
          (view.shown, notes(user)[-1]))
    check("…its window and the setup went with it; the app is told that the window is closed; no link was made, nothing mounted", dialogs(user) == [] and core.link_viewers == {}
          and core.manager_links.links == [] and all(d.calls == [] for d in core.xfer.drives.values()), (len(dialogs(user)), core.link_viewers))
    await until(core, lambda: False, 1.2) # (the window's timer drew each second: ended with it)
    # ---- the last one, while the page shows Transfers
    view.tabs.set_value("transfers")
    await until(core, lambda: view.in_transfers, 2)
    await core.tab_close(12, by="w2")
    await until(core, lambda: not view.rows, 3)
    check("the last tab closed while the page shows Transfers: it stays there, told", view.in_transfers and not view.rows and not view.no_tabs.visible
          and notes(user)[-1] == "tab jureca closed from a browser (through web link w2)" and tab_labels(user) == [], (view.in_transfers, notes(user)[-1]))
    check("nothing raised, in either page", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_new_endpoint_ssh_adds_a_tab(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  answers = [values(destination="eiger")]
  calls = form_of(core, monkeypatch, answers)
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel, endpoints = await to_endpoints(user, core)
    new = next(b for b in endpoints.box.descendants() if getattr(b, "text", "").endswith("New endpoint…"))
    click(new)
    await until(core, lambda: top(user) is not None and button(top(user), "Next") is not None, 3)
    click(button(top(user), "Next")) # (SSH is chosen at first)
    await until(core, lambda: not view.in_transfers, 3)
    check("New endpoint… → SSH → Next: the form of a new tab, as +; added: the page leaves Transfers for the new tab, as the terminal", calls == [view]
          and view.shown not in (10, 11, 12) and view.rows[view.shown]["name"] == "eiger" and view.panels[view.shown].asked and top(user) is None, (calls, view.shown))
    check("…said by the app", notes(user) == ["tab eiger added from a browser: ssh eiger"], notes(user))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_the_page_goes_while_it_asks(check, core, caplog):
  from test_pages import simulate
  from slurp.web import tabsbar
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    press_close(view, 11)
    dialog = await question(user, core)
    check("its question is open", dialog is not None and tabsbar.busy.get(view) == {11}, tabsbar.busy.get(view))
    user.client.delete()
    await until(core, lambda: tabsbar.busy.get(view) == set(), 3)
    check("the page goes while the question is open: nothing is closed, nothing waits on", tabsbar.busy.get(view) == set() and 11 in core.clusters
          and not any(c[0] == "close_cluster" for c in core.calls), (tabsbar.busy.get(view), core.calls))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)
