"""The app's side of the web UI (ui/webui.py): a browser's command runs on Textual's loop (where the app's state
changes), without holding NiceGUI's loop meanwhile; the tabs by their ids, which stay when another tab closes."""
import asyncio
import threading
import time

from slurp.state import ClusterSession
from slurp.ui.webui import WebCore


class App:
  def __init__(self, clusters):
    self.clusters = clusters


def test_a_command_runs_on_textuals_loop(check):
  textual = asyncio.new_event_loop() # (Textual's loop, on a thread of its own here)
  threading.Thread(target=textual.run_forever, daemon=True).start()
  core = WebCore(App([]))
  core.loop = textual
  async def nicegui():
    ran = []
    def command(x):
      ran.append((threading.current_thread() is not threading.main_thread(), asyncio.get_running_loop() is textual))
      time.sleep(0.3)
      return x * 2
    ticks = []
    async def other_browser(): # (NiceGUI's loop goes on meanwhile: other browsers are served)
      for _ in range(5):
        ticks.append(time.monotonic())
        await asyncio.sleep(0.05)
    result, _ = await asyncio.gather(core.call(command, 21), other_browser())
    check("a command runs on Textual's loop, its result comes back", result == 42 and ran == [(True, True)], (result, ran))
    check("…NiceGUI's loop is not held meanwhile", len(ticks) == 5 and ticks[-1] - ticks[0] < 0.29, ticks)
    def failing():
      raise ValueError("no")
    try:
      await core.call(failing)
      error = None
    except ValueError as e:
      error = e
    check("…its error comes back raised", str(error) == "no", error)
  asyncio.run(nicegui())
  textual.call_soon_threadsafe(textual.stop)


def test_tabs_by_id(check):
  a, b, c = ClusterSession("a"), ClusterSession("b", "b"), ClusterSession("c", "c")
  app = App([a, b, c])
  core = WebCore(app)
  check("each tab has an id of its own", len({a.uid, b.uid, c.uid}) == 3)
  app.clusters.remove(b)
  check("a tab is found by its id, also after another one closed; a closed tab: None",
        core.cluster(c.uid) is c and core.cluster(b.uid) is None)


def test_a_login_in_a_browser_loses_nothing(check):
  """A browser that shows a login gets its screen as it is first and then what follows, through one ordered channel
  (the sink): output that comes before the answer reaches the browser is drawn after the screen, not lost under it"""
  import types
  textual = asyncio.new_event_loop()
  threading.Thread(target=textual.run_forever, daemon=True).start()
  terminal = types.SimpleNamespace(taps=[], size=(80, 24), done=False, code=None, title="ssh lab",
                                   snapshot=lambda: b"Password: ")
  tab = ClusterSession("lab", "lab")
  tab.login_terminal = terminal
  core = WebCore(App([tab]))
  core.loop = textual
  got = []
  def sink(kind, data):
    got.append((kind, data))
    if kind == "reset": # (the login prints right then: before the browser has the answer)
      for tap in terminal.taps:
        tap("data", b"*")
  async def browser():
    return await core.login_view(tab.uid, sink)
  first = asyncio.run(browser())
  check("the answer: the screen as it is", first["snapshot"] == b"Password: " and first["session"] == id(terminal), first)
  check("…the same screen through the sink first, then the output that came meanwhile",
        [k for k, _ in got] == ["reset", "data"] and got[0][1]["snapshot"] == b"Password: " and got[1][1] == b"*", got)
  textual.call_soon_threadsafe(textual.stop)
