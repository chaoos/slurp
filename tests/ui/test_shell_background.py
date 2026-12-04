"""A shell's background in a dark theme: darker than the rest, not black (easier on the eye); a light theme's as before.
The terminal's (TerminalView:dark) and a browser's (xterm.js's theme, set by the page's script as the page turns dark
or light: web/shells.py)"""
import asyncio

from slurp.ui.app import Slurp
from slurp.ui.terminal import TerminalView


def test_in_the_terminal(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(120, 40)) as pilot:
      await pilot.pause(0.3)
      app.open_shell(["sh"], "sh", via=None)
      await pilot.pause(0.5)
      app.theme = "textual-dark"
      await pilot.pause(0.3)
      view = app.screen.query_one(TerminalView)
      shell, screen = view.rich_style.bgcolor.triplet, app.screen.rich_style.bgcolor.triplet
      check("dark: darker than the screen, not black", sum(shell) < sum(screen) and sum(shell) > 0, (shell, screen))
      app.theme = "textual-light"
      await pilot.pause(0.3)
      shell, screen = view.rich_style.bgcolor.triplet, app.screen.rich_style.bgcolor.triplet
      check("light: the screen's, as before", shell == screen, (shell, screen))
  asyncio.run(main())


def test_in_a_browser(check):
  from slurp.web import shells
  script = shells.WATCH
  check("a dark page's shells: their own background, darker than the page's, not black; a light page's: xterm's",
        f'{{background: "{shells.SHELL_DARK_BG}"}}' in script and "body--dark" in script and shells.SHELL_DARK_BG not in ("#000", "#000000")
        and "DARK_BG" not in script and "MutationObserver" in script)
  check("…darker than the dark page's background (theme --s-bg)", "--s-bg: #161618" in __import__("slurp.web.theme", fromlist=["CSS"]).CSS
        and int(shells.SHELL_DARK_BG[1:3], 16) < 0x16)
