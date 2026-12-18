"""+ and ✕ of the header's tabs in a browser (web/tabsbar.py), in NiceGUI's simulated browser: where they are and what
they say; + opens the form of a new tab (part A's: a stand-in here, which adds through the app's own command) and
shows the tab it added in this browser, with its login; ✕ asks the terminal's question (the app's words), No keeps
the tab, Close tab closes it; what the app refuses is said (unsaved edits in slurp's terminal, its tab is closed), a
tab closed by another view while its question is open; the last tab closed: what a page without tabs says, and +
still adds. Against the app's own commands over the stand-in app (fake_tabs.py)."""
import asyncio
import logging

import pytest

from endpointkit import button, by_testid, click, dialogs, text_of, top
from nicekit import emit
from tabskit import came_through, notes, opened, said, tab_buttons, until, values, with_tabs

pytest.importorskip("nicegui")

QUESTION = "tab-close-question"


def errors(caplog):
  """What was logged as an error or with a traceback (a handler of the page that raised: NiceGUI logs it)"""
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

def tips(element):
  """The tooltips of an element (each an element beside it that names it as its target)"""
  from nicegui import ui
  return [e.text for e in element.client.elements.values() if isinstance(e, ui.tooltip) and e.props.get("target") == f"#{element.html_id}"]

def close_of(view, uid):
  """The ✕ of a tab of the header"""
  return by_testid(view.tab_items[uid], "tab-close")

def press_close(view, uid):
  emit(close_of(view, uid), "click.stop", {})

async def question(user, core, n=1, t=3):
  """The close question, once it is open (n dialogs) -> its dialog (None: not)"""
  await until(core, lambda: len(dialogs(user)) >= n and by_testid(top(user), QUESTION) is not None, t)
  found = top(user)
  return found if found is not None and by_testid(found, QUESTION) is not None else None

def form_of(core, monkeypatch, answers):
  """Part A's form of a new tab, stood in for: it adds what the next of answers says through the app's command (values
  of the form; None: Cancel; an asyncio.Event: it waits for it first, then cancels) -> the views it was opened for"""
  from slurp.web import sshform, tabs
  calls = []
  async def new_tab(view):
    calls.append(view)
    answer = answers.pop(0)
    if isinstance(answer, asyncio.Event):
      await answer.wait()
      return None
    if answer is None:
      return None
    return (await core.tab_add(answer, by=tabs.by(view))).get("uid")
  monkeypatch.setattr(sshform, "new_tab", new_tab)
  return calls


def test_plus_and_the_crosses(check, core, monkeypatch, caplog):
  from nicegui import ui
  from test_pages import simulate, tab_labels
  from slurp.web import tabs, tabsbar
  caplog.set_level(logging.WARNING)
  with_tabs(core)
  core.rows[1] = dict(core.rows[1], in_tui=True)
  answers = []
  calls = form_of(core, monkeypatch, answers)
  async def scenario(user, server):
    view = await opened(user, server, core)
    came_through(user, server, "w1")
    plus = tab_buttons(user, "+")
    header = next(e for e in user.client.elements.values() if isinstance(e, ui.header))
    order = [e for e in header.default_slot.children if e is view.tabs or e in plus]
    check("+ once, in the header, right after the tabs, with the terminal's words", len(plus) == 1 and order == [view.tabs, plus[0]]
          and plus[0].props.get("data-testid") == "tab-add" and tips(plus[0]) == ["Add a local or SSH cluster"], (order, tips(plus[0])))
    crosses = tab_buttons(user, "✕")
    check("a ✕ in each tab, none in Transfers, with the terminal's words", [c.parent_slot.parent for c in crosses] == [view.tab_items[u] for u in (10, 11, 12)]
          and by_testid(view.transfers_tab, "tab-close") is None and all(tips(c) == ["close the tab"] and c.props.get("data-testid") == "tab-close" for c in crosses)
          and all(b.props.get("icon") == "close" for b in crosses) and plus[0].props.get("icon") == "add", # (icon buttons, in the header's text colour)
          [tips(c) for c in crosses])
    check("…its click does not choose the tab it closes (the browser stops it there)", all(list(c._event_listeners.values())[0].type == "click.stop" and len(c._event_listeners) == 1
                                                                                         for c in crosses), [c._event_listeners for c in crosses])
    # ---- +: the form; Cancel
    answers.append(None)
    click(plus[0])
    await until(core, lambda: len(calls) == 1, 2)
    await until(core, lambda: False, 0.2)
    check("+: the form of a new tab (part A's), for this page; Cancel: nothing added, the page shows what it showed", calls == [view] and view.shown == 11
          and len(core.rows) == 3 and notes(user) == [], (calls, view.shown, notes(user)))
    # ---- two clicks: one form
    wait = asyncio.Event()
    answers.append(wait)
    click(plus[0])
    click(plus[0])
    await until(core, lambda: len(calls) >= 2, 2)
    await until(core, lambda: False, 0.2)
    check("+ clicked twice before the form is there: one form", len(calls) == 2, len(calls))
    wait.set()
    await until(core, lambda: False, 0.2)
    # ---- +: a tab added
    answers.append(values(destination="eiger"))
    click(plus[0])
    await until(core, lambda: view.shown not in (10, 11, 12), 3)
    uid = view.shown
    check("…once the form is closed + opens it again; Add: this browser shows the new tab, with its login at once (it asked for the tab)", len(calls) == 3
          and view.rows[uid]["name"] == "eiger" and view.tabs.value == str(uid) and view.panels[uid].asked and view.panels[uid].box.visible
          and tab_labels(user) == ["Local", "daint ●", "jureca ○", "eiger ○"], (calls, view.shown, tab_labels(user)))
    check("…slurp's terminal keeps showing what it shows; the tab logs in", ("add_cluster", "eiger", False) in core.calls and ("connect", uid) in core.calls
          and core.xfer.cluster is core.clusters[11], core.calls)
    told = "tab eiger added from a browser (through web link w1): ssh eiger"
    check("…who added it: the web link this page came through; said once, by the app (this browser's answer too)", core.xfer.said[-1] == ("eiger", told, "information", 10, "w1")
          and notes(user) == [told], (core.xfer.said, notes(user)))
    check("…the new tab has its ✕", len(tab_buttons(user, "✕")) == 4 and close_of(view, uid) is not None and server.showing[user.client.id] == uid)
    # ---- from the Transfers tab (New endpoint… → SSH calls add_tab)
    view.tabs.set_value("transfers")
    await until(core, lambda: view.in_transfers, 2)
    answers.append(values(host="todi.cscs.ch", user="me", pre_login="cscs-key sign"))
    with view.area:
      added = await tabsbar.add_tab(view)
    check("New endpoint… → SSH (add_tab) while the page shows Transfers: the new tab is shown, as in the terminal", added == view.shown and not view.in_transfers
          and view.rows[added]["name"] == "me@todi.cscs.ch" and view.panels[added].asked, (added, view.shown, view.in_transfers))
    check("…a command it runs before the login is in what every view is told", notes(user)[-1]
          == "tab me@todi.cscs.ch added from a browser (through web link w1): ssh me@todi.cscs.ch; Run before login: cscs-key sign", notes(user)[-1])
    # ---- a tab that is closed again before the page has it
    real = core.tab_add
    async def add_and_close(form, by=""):
      found = await real(form, by=by)
      await core.tab_close(found["uid"], by=None)
      return found
    monkeypatch.setattr(core, "tab_add", add_and_close)
    monkeypatch.setattr(tabs, "WAIT_FOR_TAB", 0.3)
    answers.append(values(destination="gone"))
    before = view.shown
    with view.area:
      lost = await tabsbar.add_tab(view)
    check("a tab closed by another view before this page shows it: the page stays where it is", lost is not None and lost not in view.rows and view.shown == before
          and notes(user)[-1] == "tab gone closed in slurp's terminal", (lost, view.shown, notes(user)[-2:]))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_the_close_question(check, core, caplog):
  from test_pages import simulate, tab_labels
  caplog.set_level(logging.WARNING)
  local, daint, jureca = with_tabs(core)
  core.rows[1] = dict(core.rows[1], in_tui=True)
  async def scenario(user, server):
    view = await opened(user, server, core)
    came_through(user, server, "w1")
    view.tabs.set_value("10")
    # ---- asked, No
    press_close(view, 11)
    dialog = await question(user, core)
    check("✕ of a tab: the terminal's question, in the app's words; the click does not choose the tab", dialog is not None and view.shown == 10
          and text_of(dialog) == "Close the tab daint?" "This ends its SSH session and its job list. It closes in every view: in slurp's terminal and in every browser, "
          "with the shells and subtabs each has open in it (slurp's terminal shows it now)." "No" "Close tab", dialog and text_of(dialog))
    check("…it asks: a click beside it does not close it (its buttons and Esc do)", dialog.props.get("no-backdrop-dismiss") is True and "persistent" not in dialog.props
          and "no-esc-dismiss" not in dialog.props, dialog.props)
    press_close(view, 11)
    await until(core, lambda: False, 0.2)
    check("…✕ again while it asks: no second question", len(dialogs(user)) == 1, len(dialogs(user)))
    click(button(dialog, "No"))
    await until(core, lambda: top(user) is None, 2)
    check("No: the tab stays, nothing is said", top(user) is None and 11 in view.rows and 11 in core.clusters and notes(user) == []
          and not any(c[0] == "close_cluster" for c in core.calls), (notes(user), core.calls))
    # ---- Esc (the browser closes the dialog: its value goes)
    press_close(view, 11)
    dialog = await question(user, core)
    dialog.close()
    await until(core, lambda: top(user) is None, 2)
    await until(core, lambda: False, 0.2)
    check("Esc: as No", 11 in core.clusters and not any(c[0] == "close_cluster" for c in core.calls))
    # ---- what ends in slurp's terminal; the local tab is asked too
    core.xfer.close_ends[11] = {"shells": 2, "others": 1, "transfers": 1}
    press_close(view, 11)
    dialog = await question(user, core)
    check("what the terminal's question counts: its shells and subtabs there, the transfers under way", dialog is not None and "This ends its SSH session, its job list, its 2 shells in "
          "slurp's terminal, its other subtabs (1) in slurp's terminal and the connection of 1 transfer under way (they wait for the tab)." in text_of(dialog),
          dialog and text_of(dialog))
    click(button(dialog, "No"))
    await until(core, lambda: top(user) is None, 2)
    press_close(view, 10)
    dialog = await question(user, core)
    check("the local tab: asked too, as in the terminal (no SSH session ends; this page shows it: it is not counted)", dialog is not None and text_of(dialog)
          == "Close the tab Local?" "This ends its job list. It closes in every view: in slurp's terminal and in every browser, with the shells and subtabs each has open in it."
          "No" "Close tab", dialog and text_of(dialog))
    click(button(dialog, "No"))
    await until(core, lambda: top(user) is None, 2)
    # ---- refused: unsaved edits in slurp's terminal
    core.xfer.unsaved[11] = ["job.sh", "run.sbatch"]
    press_close(view, 11)
    refused = "daint is not closed: job.sh, run.sbatch have unsaved changes in slurp's terminal (save or close there first)"
    await until(core, lambda: refused in notes(user), 2)
    check("unsaved edits in slurp's terminal in that tab: refused, said, nothing is asked", notes(user) == [refused] and top(user) is None and 11 in core.clusters, notes(user))
    core.xfer.unsaved.clear()
    press_close(view, 11)
    dialog = await question(user, core)
    core.xfer.unsaved[11] = ["job.sh"]
    click(button(dialog, "Close tab"))
    again = "daint is not closed: job.sh has unsaved changes in slurp's terminal (save or close there first)"
    await until(core, lambda: again in notes(user), 2)
    check("…edited there while the question was open: the app looks again, refused, said; the tab stays", notes(user)[-1] == again and top(user) is None and 11 in core.clusters
          and 11 in view.rows, notes(user))
    core.xfer.unsaved.clear()
    # ---- Close tab
    press_close(view, 11)
    click(button(await question(user, core), "Close tab"))
    await until(core, lambda: 11 not in view.rows, 2)
    told = "tab daint closed from a browser (through web link w1)"
    check("Close tab: closed through the app, by the web link this page came through; said once, by the app", ("close_cluster", 11) in core.calls
          and core.xfer.said[-1] == ("daint", told, "information", 8, "w1") and notes(user)[-1] == told and notes(user).count(told) == 1 and top(user) is None, notes(user))
    check("…its tab and its ✕ are gone from the header; the page keeps showing its own tab", tab_labels(user) == ["Local", "jureca ○"] and len(tab_buttons(user, "✕")) == 2
          and view.shown == 10 and 11 not in view.tab_items, (tab_labels(user), view.shown))
    # ---- its tab is closed (the page does not know yet; closed while the app is asked)
    count = len(notes(user))
    view.rows[11] = {"id": 11, "name": "daint"} # (a page that has not heard yet)
    from slurp.web import tabsbar
    with view.area:
      closed = await tabsbar.close_tab(view, 11)
    del view.rows[11]
    with view.area:
      unknown = await tabsbar.close_tab(view, 99)
    check("a tab that is closed already: said, nothing asked", closed is False and unknown is False and notes(user)[count:] == ["its tab is closed"] * 2 and top(user) is None,
          notes(user)[count:])
    # ---- closed by another view while the question is open
    press_close(view, 12)
    dialog = await question(user, core)
    count = len(notes(user))
    await core.tab_close(12, by=None)
    await until(core, lambda: top(user) is None, 2)
    check("the tab closed by another view while its question is open: the question goes, the page hears who closed it (nothing else)", top(user) is None
          and notes(user)[count:] == ["tab jureca closed in slurp's terminal"] and tab_labels(user) == ["Local"], notes(user)[count:])
    # ---- the last tab
    press_close(view, 10)
    click(button(await question(user, core), "Close tab"))
    await until(core, lambda: not view.rows, 2)
    check("the last tab closed: the page says that there are none, and how one is added", not view.rows and view.no_tabs.visible and view.shown is None
          and view.no_tabs_label.text == "No tabs. The + button above adds a connection (blank for the machine slurp runs on, or an SSH destination)."
          and tab_labels(user) == [] and len(tab_buttons(user, "+")) == 1 and tab_buttons(user, "✕") == [] and server.showing[user.client.id] is None,
          (view.no_tabs.visible, view.no_tabs_label.text))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)


def test_a_page_without_tabs_adds_one(check, core, monkeypatch, caplog):
  from test_pages import simulate, tab_labels
  caplog.set_level(logging.WARNING)
  core.rows.clear()
  answers = [values()]
  form_of(core, monkeypatch, answers)
  async def scenario(user, server):
    view = await opened(user, server, core)
    check("a page of a slurp without tabs: it says so, + is there", view.no_tabs.visible and len(tab_buttons(user, "+")) == 1 and tab_labels(user) == [], tab_labels(user))
    click(tab_buttons(user, "+")[0])
    await until(core, lambda: view.shown is not None, 3)
    check("+ with an empty form: a tab of the machine slurp runs on, shown", view.rows[view.shown]["name"] == "Local" and not view.no_tabs.visible
          and tab_labels(user) == ["Local"] and view.panels[view.shown].box.visible and said(core) == ["tab Local added from a browser: the machine slurp runs on"]
          and notes(user) == said(core), (tab_labels(user), notes(user)))
    press_close(view, view.shown)
    click(button(await question(user, core), "Close tab"))
    await until(core, lambda: not view.rows, 2)
    check("…closed again: no tabs", view.no_tabs.visible and notes(user)[-1] == "tab Local closed from a browser", notes(user))
    check("nothing raised", errors(caplog) == [], errors(caplog))
  simulate(core, scenario)
