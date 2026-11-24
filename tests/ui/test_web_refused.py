"""W when the web UI cannot run: it says why once, and the web links open the terminal page. When the session holder
does not take the web UI, it does not run either, so the Web dialog says what the notice says. W of a slurp started in
a shell of another slurp (whose holder takes the web commands only from its own app): it says so at once, and nothing
stays started. NiceGUI itself is not started here (a stand-in: tests/web has its own tests)."""
import asyncio

from slurp.ui.app import Slurp
from slurp.ui.screens.links import LinkSetupScreen

NESTED_ERROR = "the app sends this over its own connection (web-control)" # (the holder's answer, holder.control)


async def until(pilot, cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


class StandIn:
  """The web UI's server, without NiceGUI"""
  made = []

  def __init__(self, core):
    self.running, self.version, self.stops = False, "4.1.0", []
    StandIn.made.append(self)

  def start(self):
    self.running = True
    return "/nowhere/n1.sock"

  def stop(self, message="Session ended."):
    self.stops.append(message)
    self.running = False

  def socket_ok(self):
    return True

  def keep_fresh(self):
    pass

  def browsers(self):
    return 0

  def end_link(self, link, message="Session ended."):
    pass


def holder_answering(monkeypatch, web_app_error="", server=StandIn):
  """The holder as the app sees it: web_start answers; web_app with the web UI's socket is refused with web_app_error
  (if there is one)"""
  import slurp.links.holder as holder
  import slurp.web as web
  import slurp.web.server as web_server
  calls = []
  def control(cmd, timeout=5, **kw):
    calls.append((cmd, kw))
    if cmd == "web_start":
      return {"port": 45678, "token": "tk42"}
    if cmd == "web_app" and kw and web_app_error:
      return {"error": web_app_error}
    return {"ok": True}
  StandIn.made.clear()
  monkeypatch.setattr(web, "missing", lambda: None)
  monkeypatch.setattr(web_server, "WebServer", server)
  monkeypatch.setattr(holder, "under_holder", lambda: True)
  monkeypatch.setattr(holder, "control", control)
  return calls


def test_web_ui_that_does_not_start(check, monkeypatch):
  from slurp.web.server import StartFailed
  class Failing(StandIn):
    def start(self):
      raise StartFailed("the web UI did not start: SystemExit(1)")
  holder_answering(monkeypatch, server=Failing)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None)
      await pilot.press("W")
      ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen))
      notes = [n.message for n in app._notifications]
      check("W: the web UI did not start, said once with why (not twice over), the web link opens the terminal page",
            ok and "the web UI did not start: SystemExit(1): the web link opens the terminal page (this screen in the "
                   "browser)" in notes, notes)
      await pilot.press("escape")
  asyncio.run(main())


def test_holder_refuses_the_web_ui(check, monkeypatch):
  calls = holder_answering(monkeypatch, "not a socket of this user in a private directory")
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None)
      await pilot.press("W")
      ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen) and app.screen.query("#setup-web-intro"))
      notes = [n.message for n in app._notifications]
      check("W: the notice says why, and that the web link opens the terminal page",
            "the session holder did not take the web UI: not a socket of this user in a private directory: the web link "
            "opens the terminal page (this screen in the browser)" in notes, notes)
      check("…the web UI does not run (stopped, its pages not told: there are none), the holder has none",
            not app.webui.running and StandIn.made and StandIn.made[-1].stops == [None] and ("web_app", {}) in calls,
            (StandIn.made and StandIn.made[-1].stops, calls))
      intro = str(app.screen.query_one("#setup-web-intro").render()) if ok else ""
      check("…so the Web dialog says the same: the URL shows this screen, Take over (not the web UI, no /terminal)",
            "Take over" in intro and "web UI" not in intro and "/terminal" not in intro, intro)
      await pilot.press("escape")
  asyncio.run(main())


def test_w_in_a_slurp_in_a_slurp_shell(check, monkeypatch):
  calls = holder_answering(monkeypatch, NESTED_ERROR)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None)
      await pilot.press("W")
      said = await until(pilot, lambda: any("another slurp" in n.message for n in app._notifications))
      notes = [n.message for n in app._notifications]
      check("W says at once that the web links are the other slurp's",
            said and "remote web access: this slurp runs in a shell of another slurp, whose web links these are: make "
                     "them there" in notes, notes)
      check("…without the Web dialog, and without the notice of the terminal page (no web link from here)",
            not isinstance(app.screen, LinkSetupScreen) and not any("terminal page" in m for m in notes), (app.screen, notes))
      stopped = await until(pilot, lambda: any(c == "web_stop" for c, _ in calls))
      check("…nothing stays started: its web UI, and the web view it asked for",
            not app.webui.running and StandIn.made[-1].stops == [None] and stopped and app.web_port is None, calls)
  asyncio.run(main())
