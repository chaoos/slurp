"""Options: how long a shell of the web UI keeps running after its page lost its connection (minutes; 0: 15 seconds), beside
the scrollback of shells; a value out of range is said and not saved, the default is not written"""
import asyncio

from slurp.config import load_config, web_shell_seconds
from slurp.ui.app import Slurp
from slurp.ui.screens.options import OptionsScreen


async def until(pilot, cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def test_browser_shells_option(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 50)) as pilot:
      await until(pilot, lambda: app.main is not None)
      app.push_screen(OptionsScreen())
      await until(pilot, lambda: isinstance(app.screen, OptionsScreen) and app.screen.query("#op-web-shell"))
      op = app.screen
      field = op.query_one("#op-web-shell")
      label = [str(lb.render()) for lb in op.query("Label") if "Browser shells" in str(lb.render())]
      check("in Shells, after the scrollback: Browser shells: kept after their page goes (minutes), 5 by default",
            field.value == "5" and label == ["Browser shells: kept after their page goes (minutes)"]
            and field.region.y > op.query_one("#op-scrollback").region.y, (field.value, label))
      field.value = "99999"
      await pilot.click("#op-save"); await pilot.pause(0.3)
      check("out of range: said, not saved", isinstance(app.screen, OptionsScreen) and "web_shell_minutes" not in load_config()
            and any("Browser shells: 0 to 1440 minutes" in n.message for n in app._notifications), [n.message for n in app._notifications])
      field.value = "0"
      await pilot.click("#op-save")
      await until(pilot, lambda: not isinstance(app.screen, OptionsScreen))
      check("0: saved (they end after a short drop's time)", load_config().get("web_shell_minutes") == 0 and web_shell_seconds() == 0, load_config())
      app.push_screen(OptionsScreen())
      await until(pilot, lambda: isinstance(app.screen, OptionsScreen) and app.screen.query("#op-web-shell"))
      check("shown again as saved", app.screen.query_one("#op-web-shell").value == "0")
      app.screen.query_one("#op-web-shell").value = "5"
      await pilot.click("#op-save")
      await until(pilot, lambda: not isinstance(app.screen, OptionsScreen))
      check("the default again: not written (as the progress settings)", load_config().get("web_shell_minutes", "gone") is None
            and web_shell_seconds() == 300, load_config())
  asyncio.run(main())
