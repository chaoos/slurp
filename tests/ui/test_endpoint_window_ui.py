"""An endpoint's window asks rclone for its version in a thread: the window is there at once, the terminal is not held
while rclone answers (rclone version ran on the UI thread: up to 20 s for one that hangs)"""
import asyncio
import threading

from slurp.transfer import endpoints as E, probe, rclone as RC
from slurp.ui.app import Slurp
from slurp.ui.screens.endpoint import EndpointScreen


def shown(widget):
  """The text a Static shows (a Rich table too)"""
  from rich.console import Console
  console = Console(width=200, record=True, file=open("/dev/null", "w"))
  console.print(widget.content)
  return console.export_text()


async def until(pilot, cond, seconds=10):
  for _ in range(int(seconds / 0.1)):
    if cond():
      return True
    await pilot.pause(0.1)
  return cond()


def test_rclone_asked_in_a_thread(check, monkeypatch):
  asked, answer = [], threading.Event()
  def version():
    asked.append(threading.current_thread())
    answer.wait(20)
    return (1, 60, 1)
  monkeypatch.setattr(RC, "installed", lambda: True)
  monkeypatch.setattr(RC, "version", version)
  monkeypatch.setattr(probe, "server_info", lambda definition: [("Server", "a fake")])

  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 50)) as pilot:
      await pilot.pause(0.5)
      app.transfers.endpoint_store.add(E.EndpointDef("w1", "dav", "webdav", {"url": "https://files.example.org"}, []))
      ui = threading.current_thread()
      app.push_screen(EndpointScreen("w1"))
      there = await until(pilot, lambda: isinstance(app.screen, EndpointScreen) and bool(app.screen.query("#epd-connection")) and bool(asked), 3)
      check("the window is there while rclone has not answered", there and not answer.is_set(), asked)
      check("…asked in a thread of its own, not on the UI thread", asked and asked[0] is not ui, asked)
      connection = lambda: " ".join(shown(app.screen.query_one("#epd-connection")).split())
      check("…and says that it asks", "rclone on the machine slurp runs on (asking for its version …)" in connection(), connection())
      check("…its other parts shown meanwhile", "https://files.example.org" in shown(app.screen.query_one("#epd-settings"))
            and await until(pilot, lambda: "a fake" in shown(app.screen.query_one("#epd-server")), 3))
      answer.set()
      check("answered: its version", await until(pilot, lambda: "Reached by rclone 1.60.1 on the machine slurp runs on" in connection(), 5), connection())
      check("asked once", len(asked) == 1, asked)
      app.screen.dismiss(); await pilot.pause(0.2)
      await pilot.press("q")
    answer.set()
  asyncio.run(main())


def test_no_rclone_here(check, monkeypatch):
  monkeypatch.setattr(RC, "version", lambda: None)
  monkeypatch.setattr(probe, "server_info", lambda definition: [])

  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 50)) as pilot:
      await pilot.pause(0.5)
      app.transfers.endpoint_store.add(E.EndpointDef("w1", "dav", "webdav", {"url": "https://files.example.org"}, []))
      app.push_screen(EndpointScreen("w1"))
      said = lambda: (isinstance(app.screen, EndpointScreen) and bool(app.screen.query("#epd-connection"))
                      and "rclone: not installed on the machine slurp runs on" in shown(app.screen.query_one("#epd-connection")))
      check("no rclone on this machine: said, as before", await until(pilot, said, 5))
      await pilot.press("escape"); await pilot.pause(0.2)
      await pilot.press("q")
  asyncio.run(main())
