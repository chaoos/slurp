"""A page with a shell's terminal (ui.xterm, web/shells.py's WATCH script) for test_web_shell_background.py: Dark and
Light buttons switch the page. python shell_bg_page.py PORT"""
import sys

from nicegui import ui

from slurp.web import shells, theme


@ui.page("/")
async def page():
  ui.add_head_html(theme.head())
  dark = ui.dark_mode(False)
  ui.button("Dark", on_click=dark.enable)
  ui.button("Light", on_click=dark.disable)
  term = ui.xterm().style("height: 10rem; width: 40rem").props("id=term")
  await ui.context.client.connected()
  await ui.run_javascript(shells.WATCH.replace("ID", str(term.id)).replace("SIZE", "return null;"))

ui.run(port=int(sys.argv[1]), show=False, reload=False)
