"""A page with two terminals (ui.xterm: a shell's and a login's, as web/shells.py and web/login.py make them) for
test_web_shell_background.py; the second one comes a moment later. Dark and Light switch the page.
python shell_bg_page.py PORT"""
import sys

from nicegui import ui

from slurp.web import theme


@ui.page("/")
def page():
  ui.add_head_html(theme.head())
  dark = ui.dark_mode(False)
  ui.button("Dark", on_click=dark.enable)
  ui.button("Light", on_click=dark.disable)
  ui.xterm().style("height: 8rem; width: 40rem").classes("shell")
  box = ui.column()
  def login():
    with box:
      ui.xterm({"cols": 60, "rows": 8}).style("height: 8rem; width: 40rem").classes("login")
  ui.timer(0.5, login, once=True)

ui.run(host="127.0.0.1", port=int(sys.argv[1]), show=False, reload=False) # (without host NiceGUI listens on every network interface)
