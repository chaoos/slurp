"""W when the web UI cannot run: it says why once, and the web links open the terminal page. NiceGUI itself is not
started here (a stand-in: tests/web has its own tests)."""
import asyncio

from slurp.ui.app import Slurp
from slurp.ui.screens.links import LinkSetupScreen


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
