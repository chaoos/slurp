"""The app's side of Options in a browser (ui/webcore_options.py), against the real app: what the dialog shows (no
secret; the terminal's look marked as such), its check, its Save (only what was changed, on the config as it is now;
the terminal's look refused from a browser), a rule muted from a browser; who did it said to the terminal and to every
browser (the topic "options"), the terminal's windows checking again when the muted rules changed; and what the
terminal's own Options and Mute … everywhere tell the browsers."""
import asyncio

from slurp import optionsview as OV
from slurp.config import load_config, update_config
from slurp.ui.app import Slurp
from slurp.ui.screens.options import OptionsScreen

from test_web_core_tabs import heard, notes, until, web_runs


def published(pushed):
  return [data for _uid, topic, data in pushed if topic == "options"]


def test_options_from_a_browser(check):
  async def main():
    update_config(drive_mounts={"lab": {"path": "/tmp/x", "read_only": True}}, progress_files={"1": "a"}, checks_muted=["R07"],
                  tabs=[{"destination": ""}], link_relay_custom="me@relay")
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, pushed, _server = web_runs(app)
      shown = await core.options()
      v = shown["values"]
      check("the dialog's snapshot: what the terminal's Options shows", v["checks_muted"] == ["R07"] and v["web_shell_minutes"] == "5"
            and v["theme"] == app.theme and shown["look"] == list(OV.LOOK) and shown["active"] == "terminal"
            and [e["id"] for e in shown["remembered"]] == ["drive:lab", "progress_files", "array_progress_patterns"]
            and shown["tabs"] == ("Tabs at the next start", "Local") and shown["path"].startswith("Stored in ")
            and ("R07", next(t for i, t in shown["rules"] if i == "R07")) in shown["rules"], {k: shown[k] for k in ("values", "look", "remembered")})
      check("…nothing of the config but Options' fields (no keyring, no relay's own login)", "me@relay" not in repr(shown))
      check("validate: what Save would write, the look marked", await core.options_validate({**v, "theme": "nord", "web_shell_minutes": "7"}, v)
            == {"changes": ["theme", "web_shell_minutes"], "errors": [], "warnings": [], "look": ["theme"]})
      answer = await core.options_save({**v, "theme": "nord", "web_shell_minutes": "7"}, v, by="w1", page="p1")
      check("the terminal's look changed from a browser: refused, nothing written", answer.get("error", "").endswith("the terminal's, set in slurp's terminal")
            and "web_shell_minutes" not in load_config() and not published(pushed), answer)
      check("a value out of range: its errors, nothing written", (await core.options_save({**v, "web_shell_minutes": "99999"}, v, by="w1"))
            == {"errors": ["Browser shells: 0 to 1440 minutes"]} and not published(pushed))
      check("…a field that is no text: refused", "error" in await core.options_save({**v, "link_relay": "a\x1bb"}, v))
      update_config(terminal_scrollback=50) # (meanwhile, elsewhere)
      class Checking(OptionsScreen.__mro__[1]): # (a window of the terminal that shows findings: it checks again)
        checked = 0
        def recheck(self):
          Checking.checked += 1
      app.push_screen(Checking())
      await pilot.pause(0.1)
      answer = await core.options_save({**v, "web_shell_minutes": "7", "checks_muted": ["R08"]}, v, forget=["drive:lab", "nothing"], by="w1", page="p1")
      cfg = load_config()
      check("Save from a browser: only what was changed there, on the config as it is now", answer == {"ok": True, "saved": ["checks_muted", "drive_mounts", "web_shell_minutes"]}
            and cfg["web_shell_minutes"] == 7 and cfg["checks_muted"] == ["R08"] and cfg["drive_mounts"] == {} and cfg["terminal_scrollback"] == 50
            and cfg["progress_files"] == {"1": "a"}, (answer, cfg))
      said = "options saved from a browser (through web link w1): Muted rules, What slurp remembers, Browser shells: kept after their page goes (minutes)"
      check("…every browser hears it (but the page that did it says its own answer), the terminal too", published(pushed)[-1:] == [
        {"keys": ["checks_muted", "drive_mounts", "web_shell_minutes"], "by": "w1", "said": said, "said_web": said, "page": "p1"}] and await heard(pilot, app, said), published(pushed))
      check("…the muted rules changed: the terminal's windows check again", Checking.checked == 1, Checking.checked)
      check("nothing changed: nothing written, nobody told", await core.options_save(dict(v), v, by="w1") == {"ok": True, "saved": []} and len(published(pushed)) == 1)
      # ---- a rule muted from a browser (Mute … everywhere)
      check("Mute … everywhere from a browser: the config, every view told who did it", await core.options_mute("S07", True, by="", page="p2") == ""
            and load_config()["checks_muted"] == ["R08", "S07"] and published(pushed)[-1]["said"] == "rule S07 muted from a browser"
            and published(pushed)[-1]["page"] == "p2" and await heard(pilot, app, "rule S07 muted from a browser") and Checking.checked == 2)
      check("…the job window's Mute (mute_rule) is the same", await core.mute_rule("R09", by="w2", page="p3") is None and "R09" in load_config()["checks_muted"]
            and published(pushed)[-1] == {"keys": ["checks_muted"], "by": "w2", "said": "rule R09 muted from a browser (through web link w2)", "said_web": "rule R09 muted from a browser (through web link w2)", "page": "p3"})
      check("…reported again", await core.options_mute("R09", False) == "" and "R09" not in load_config()["checks_muted"]
            and await core.options_mute("NOPE") == "there is no rule NOPE")
      app.pop_screen()
      # ---- the terminal's own Options and Mute: the browsers hear them
      before = len(published(pushed))
      app.action_options()
      await until(pilot, lambda: isinstance(app.screen, OptionsScreen) and app.screen.query("#op-relay"))
      app.screen.query_one("#op-relay").value = "serveo.net"
      await pilot.click("#op-save")
      await until(pilot, lambda: not isinstance(app.screen, OptionsScreen))
      check("the terminal's Save: the browsers hear what it saved, the terminal says its own words", published(pushed)[before:] == [
        {"keys": ["link_relay"], "by": None, "said": "options saved in slurp's terminal: Relay", "said_web": "options saved in slurp's terminal: Relay", "page": None}]
        and await heard(pilot, app, "options saved") and not any("in slurp's terminal" in n for n in notes(app)), (published(pushed)[before:], notes(app)))
  asyncio.run(main())


def test_the_terminals_open_options_follow_a_browsers_save(check):
  """The terminal's Options open while a browser saves: the fields not changed there take the new values, those changed
  there keep theirs (the muted rules too), it says so; its Save then writes what it shows (a value set back to what
  it showed when it opened is written)"""
  async def main():
    update_config(checks_muted=["R07"])
    app = Slurp()
    async with app.run_test(size=(140, 50)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, _server = web_runs(app)
      app.action_options()
      await until(pilot, lambda: isinstance(app.screen, OptionsScreen) and app.screen.query("#op-relay"))
      op = app.screen
      op.query_one("#op-relay").value = "serveo.net" # (changed here)
      op.query_one("#op-muted").select("R08")
      v = (await core.options())["values"]
      answer = await core.options_save({**v, "web_shell_minutes": "20", "link_relay": "pinggy", "checks_muted": ["S07"]}, v, by="w1", page="p1")
      await pilot.pause(0.1)
      said = "options saved from a browser (through web link w1): Muted rules, Relay, Browser shells: kept after their page goes (minutes)"
      check("a browser saved", answer.get("ok"), answer)
      check("…the terminal's dialog: the field not changed there shows the new value, the one changed there keeps its own",
            op.query_one("#op-web-shell").value == "20" and op.query_one("#op-relay").value == "serveo.net", op.values())
      check("…the muted rules: the browser's, with the one checked there", sorted(op.query_one("#op-muted").selected) == ["R08", "S07"],
            op.query_one("#op-muted").selected)
      check("…it says so", op.query_one("#op-changed").display and str(op.query_one("#op-changed").render()) == OV.CHANGED.format(said=said),
            str(op.query_one("#op-changed").render()))
      op.query_one("#op-web-shell").value = "5" # (what it showed when it opened)
      await pilot.click("#op-save")
      await until(pilot, lambda: not isinstance(app.screen, OptionsScreen))
      cfg = load_config()
      check("its Save: what it shows is written, the minutes set back too", cfg.get("web_shell_minutes") is None and cfg.get("link_relay") == "serveo.net"
            and cfg.get("checks_muted") == ["R08", "S07"], cfg)
  asyncio.run(main())


def test_the_terminals_open_options_follow_a_browsers_forget(check):
  """The terminal's Options open while a browser forgets what slurp remembers: its list of what slurp remembers shows
  what is left (a Forget chosen there of what is left stays chosen; Save forgets it)"""
  async def main():
    update_config(drive_mounts={"a": {"path": "/x"}, "b": {"path": "/y"}}, progress_files={"1": "/p"})
    app = Slurp()
    async with app.run_test(size=(140, 50)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, _pushed, _server = web_runs(app)
      app.action_options()
      await until(pilot, lambda: isinstance(app.screen, OptionsScreen) and app.screen.query("#op-relay"))
      op = app.screen
      forgets = lambda: {str(b.name): (str(b.label), b.disabled) for b in op.query(".op-forget")}
      check("what slurp remembers: two drives, progress files", set(forgets()) == {"drive:a", "drive:b", "progress_files"}, forgets())
      forget = next(b for b in op.query(".op-forget") if b.name == "drive:b")
      in_sight = lambda: op.query_one("#op-body").region.contains_region(forget.region)
      await until(pilot, lambda: in_sight() or forget.scroll_visible(animate=False), 5) # (below the dialog's fold)
      check("…each beside its button, in sight", in_sight(), (op.query_one("#op-body").region, forget.region))
      await pilot.click(forget)
      await pilot.pause(0.1)
      v = (await core.options())["values"]
      answer = await core.options_save(v, v, forget=["drive:a", "progress_files"], by="w1", page="p1")
      await pilot.pause(0.2)
      check("a browser forgot a drive and the progress files", answer.get("ok"), answer)
      check("…the terminal's list shows what is left: the drive chosen there still chosen", forgets() == {"drive:b": (OV.FORGOTTEN, True)}, forgets())
      check("…the progress files: none remembered", any("0 remembered" in str(w.render()) for w in op.query("#op-remembered Static")))
      await pilot.click("#op-save")
      await until(pilot, lambda: not isinstance(app.screen, OptionsScreen))
      check("its Save forgets the drive chosen there", not load_config().get("drive_mounts"), load_config().get("drive_mounts"))
  asyncio.run(main())


def test_the_terminals_mute_everywhere_tells_the_browsers(check):
  """Mute … everywhere of a finding in the terminal's window: the config, the browsers told who did it (the terminal
  says its own words, once), the window checks again"""
  from textual.screen import ModalScreen
  from slurp.checks import engine as checks
  from slurp.ui.screens.checks import MUTED, FindingsView

  class Window(ModalScreen):
    rechecked = 0
    def compose(self):
      yield FindingsView()
    def recheck(self):
      Window.rechecked += 1

  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      core, pushed, _server = web_runs(app)
      window = Window()
      app.push_screen(window)
      await pilot.pause(0.1)
      window.query_one(FindingsView).show([checks.Finding(checks.RULES["R07"], "found")])
      await pilot.pause(0.1)
      before = len(published(pushed))
      window.query_one(".fv-mute").press()
      await pilot.pause(0.2)
      check("in the config", load_config().get("checks_muted") == ["R07"], load_config())
      check("the browsers told who did it", published(pushed)[before:] == [
        {"keys": ["checks_muted"], "by": None, "said": "rule R07 muted in slurp's terminal", "said_web": "rule R07 muted in slurp's terminal", "page": None}], published(pushed)[before:])
      check("the terminal says its own words, once", notes(app).count(MUTED.format("R07")) == 1
            and not any("in slurp's terminal" in n for n in notes(app)), notes(app))
      check("the window checks again", Window.rechecked == 1, Window.rechecked)
  asyncio.run(main())
