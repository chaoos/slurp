"""A shell's background in a dark theme: darker than the rest, not black (easier on the eye); a light theme's as before.
The terminal's (TerminalView:dark: every shell and login there) and a browser's (every xterm.js of the page: its theme,
set by the page's script as the page turns dark or light: web/theme.py)"""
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
      views = list(app.screen.query(TerminalView))
      screen = app.screen.rich_style.bgcolor.triplet
      shells = [v.rich_style.bgcolor.triplet for v in views]
      check("dark: every terminal of the screen (the shell's, the pane's for a login) darker than the screen, not black",
            len(views) >= 2 and all(0 < sum(s) < sum(screen) for s in shells), (shells, screen))
      app.theme = "textual-light"
      await pilot.pause(0.3)
      screen = app.screen.rich_style.bgcolor.triplet
      shells = [v.rich_style.bgcolor.triplet for v in views]
      check("light: the screen's, as before", all(s == screen for s in shells), (shells, screen))
  asyncio.run(main())


def test_in_a_browser(check):
  from slurp.web import theme
  script = theme.head()
  check("every terminal of a dark page (shells, logins): its own background, darker than the page's, not black; a light page's: xterm's",
        f'{{background: "{theme.TERMINAL_DARK_BG}"}}' in script and "body--dark" in script and ".xterm" in script
        and "DARK_BG" not in script and "MutationObserver" in script)
  check("…darker than the dark page's background (theme --s-bg)", "--s-bg: #161618" in theme.CSS and int(theme.TERMINAL_DARK_BG[1:3], 16) < 0x16)
