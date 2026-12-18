"""Options in two browsers and slurp's terminal (web/options.py with web/view.py; NiceGUI's simulated browser): an
open dialog follows what another view saved (the fields not changed in it take the new values, those changed keep
theirs, the muted rules as checked and unchecked in it, Forget chosen in it stays; said in it), and its Save then
reverts nothing; what came while it saved is followed after; the muted rules changed elsewhere: the page's open job
views and scripts check again (not those of the page that did it, which checked its own). Against the app's own
commands over the stand-in app (fake_options.py: the real app's options_changed)."""
import asyncio
import logging

import pytest

from categorykit import opened, until, view_of, with_categories
from endpointkit import button, by_testid, click, dialogs, top, type_in
from tabskit import came_through, notes
from test_options_page import open_dialog, remembered_config, stand_in_views

pytest.importorskip("nicegui")

from slurp import optionsview as OV  # noqa: E402
from slurp.config import load_config, update_config  # noqa: E402
from slurp.web import options  # noqa: E402


def errors(caplog):
  return [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR or r.exc_info]

def two_pages(core, scenario):
  """scenario(user, other, server): two browsers' pages (through the web links w1 and w2)"""
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  async def both(user, server):
    await opened(user, server, core)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      came_through(user, server, "w1")
      came_through(other, server, "w2")
      await scenario(user, other, server)
    finally:
      await other.http_client.aclose()
  simulate(core, both)


def test_an_open_dialog_follows_another_views_save(check, core, caplog):
  caplog.set_level(logging.WARNING)
  with_categories(core)
  remembered_config()
  update_config(checks_muted=["S02"])
  async def scenario(user, other, server):
    mine = await open_dialog(user, core)
    box = top(user)
    type_in(mine.fields["link_relay"], "serveo.net")
    mine.rules["R07"].set_value(True)
    mine.rules["S02"].set_value(False)
    click(by_testid(box, "options-forget-drive:lab"))
    theirs = await open_dialog(other, core)
    type_in(theirs.fields["web_shell_minutes"], "9")
    type_in(theirs.fields["link_relay"], "pinggy")
    theirs.rules["R05"].set_value(True)
    click(by_testid(top(other), "options-forget-drive:daint"))
    click(button(top(other), "Save"))
    said = "options saved from a browser (through web link w2): Muted rules, What slurp remembers, Relay, Browser shells: kept after their page goes (minutes)"
    ok = await until(core, lambda: mine.changed_line.visible, 3)
    check("the other page saves: this page is told who did it", said in notes(user) and said not in notes(other), (notes(user), notes(other)))
    check("…this dialog says that they changed meanwhile, and how it follows", ok and mine.changed_line.text == options.CHANGED.format(said=said),
          mine.changed_line.text)
    check("…a field not changed here takes the new value; one changed here keeps what was typed", mine.fields["web_shell_minutes"].value == "9"
          and mine.fields["link_relay"].value == "serveo.net", {k: f.value for k, f in mine.fields.items()})
    check("…the muted rules: the new ones, with what was checked and unchecked here", sorted(r for r, b in mine.rules.items() if b.value) == ["R05", "R07"],
          sorted(r for r, b in mine.rules.items() if b.value))
    check("…What slurp remembers: the drive forgotten there is gone; the one forgotten here still says so", by_testid(top(user), "options-entry-drive:daint") is None
          and by_testid(top(user), "options-forget-drive:lab").text == OV.FORGOTTEN and mine.forget == {"drive:lab"}, mine.forget)
    check("…what it showed is the new values (Save compares with them)", mine.shown["web_shell_minutes"] == "9" and mine.shown["link_relay"] == "pinggy"
          and mine.shown["checks_muted"] == ["R05", "S02"], mine.shown)
    click(button(top(user), "Save"))
    ok = await until(core, lambda: not dialogs(user), 3)
    c = load_config()
    check("then this dialog's Save: what was changed here, nothing of the other's reverted", ok and c.get("web_shell_minutes") == 9
          and c.get("link_relay") == "serveo.net" and c.get("checks_muted") == ["R05", "R07"] and c.get("drive_mounts") == {}, c)
    check("…the other page is told", any(n.startswith("options saved from a browser (through web link w1)") for n in notes(other)), notes(other))
    # (slurp's terminal saves while a dialog is open)
    mine = await open_dialog(user, core)
    type_in(mine.fields["terminal_scrollback"], "1234")
    def terminal_saves():
      keys = OV.save({"link_relay": "direct", "terminal_scrollback": 99}, (), None)
      core.xfer.options_changed(keys)
    terminal_saves()
    ok = await until(core, lambda: mine.changed_line.visible, 3)
    check("slurp's terminal saves: the dialog follows and says so", ok and mine.fields["link_relay"].value == "direct"
          and mine.fields["terminal_scrollback"].value == "1234" and "options saved in slurp's terminal: Relay, Scrollback (lines)" in mine.changed_line.text,
          (mine.changed_line.text, mine.fields["link_relay"].value))
    click(button(top(user), "Cancel"))
    await until(core, lambda: not dialogs(user), 2)
    check("no error", not errors(caplog), errors(caplog))
  two_pages(core, scenario)


def test_a_change_while_it_saves_is_followed_after(check, core):
  with_categories(core)
  async def scenario(user, other, server):
    mine = await open_dialog(user, core)
    real = core.options_save
    hold = asyncio.Event()
    async def held(*args, **kw):
      await hold.wait()
      return {"errors": ["Browser shells: 0 to 1440 minutes"]}
    core.options_save = held
    click(button(top(user), "Save"))
    await until(core, lambda: mine.saving, 2)
    shown = (await core.options())["values"]
    await real({**shown, "web_shell_minutes": "9"}, shown, by="w2", page=view_of(other).client.id)
    await until(core, lambda: mine.missed is not None, 2)
    check("another view saves while this dialog saves: kept for after", mine.missed is not None and not mine.changed_line.visible
          and mine.fields["web_shell_minutes"].value == "5")
    hold.set()
    ok = await until(core, lambda: mine.changed_line.visible, 3)
    check("…the Save refused: said, then the dialog follows what came", ok and by_testid(top(user), "options-result").text == "Browser shells: 0 to 1440 minutes"
          and mine.fields["web_shell_minutes"].value == "9" and mine.missed is None, mine.fields["web_shell_minutes"].value)
    click(button(top(user), "Cancel"))
  two_pages(core, scenario)


def test_muted_rules_changed_elsewhere_check_the_views_again(check, core, monkeypatch):
  with_categories(core)
  async def scenario(user, other, server):
    mine, theirs = stand_in_views(view_of(user), monkeypatch), stand_in_views(view_of(other), monkeypatch)
    answer = await core.options_mute("R07", True, by="w2", page=view_of(other).client.id)
    ok = await until(core, lambda: len(mine) == 2, 2)
    check("Mute … everywhere from the other page: this page's job view and script check again; the other page's not (it checked its own)",
          answer == "" and ok and sorted(mine) == ["job", "script"] and theirs == [], (mine, theirs))
    check("…said in this page, with who did it", "rule R07 muted from a browser (through web link w2)" in notes(user), notes(user))
    mine.clear()
    core.xfer.options_changed(["checks_muted"], said=OV.muted_text("R07"))
    ok = await until(core, lambda: len(mine) == 2 and len(theirs) == 2, 2)
    check("slurp's terminal muted one: both pages' views check again", ok and sorted(mine) == sorted(theirs) == ["job", "script"], (mine, theirs))
    mine.clear(), theirs.clear()
    shown = (await core.options())["values"]
    await core.options_save({**shown, "terminal_scrollback": "77"}, shown, by="w2", page=view_of(other).client.id)
    await until(core, lambda: "options saved from a browser (through web link w2): Scrollback (lines)" in notes(user), 2)
    check("a Save of something else: no view checks again", mine == [] and theirs == [], (mine, theirs))
    d = await open_dialog(other, core)
    d.rules["R07"].set_value(False)
    click(button(top(other), "Save"))
    ok = await until(core, lambda: len(mine) == 2 and len(theirs) == 2, 2)
    check("the other page's Options reports R07 again: its views check again (as the terminal's after its Save), and this page's",
          ok and sorted(mine) == sorted(theirs) == ["job", "script"] and "R07" not in load_config().get("checks_muted", []), (mine, theirs))
  two_pages(core, scenario)
