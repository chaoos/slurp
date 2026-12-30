"""A page with the terminals of web/termkeys.py for test_web_termkeys.py: a shell's (fitted as web/shells.py does it;
what it sends in #sent, as JSON), a tab's login (100 columns, never resized), and the SSH check in its dialog (the real
one: web/sshcheck.py), whose command says its terminal's size and echoes what is typed. python termkeys_page.py PORT"""
import json
import sys
from types import SimpleNamespace

from nicegui import context, ui

from slurp.web import shells, termkeys, theme
from slurp.web.sshcheck import CheckTerminal

CHECK = 'echo "size $(stty size)"; printf "Enter passphrase: "; stty -echo; read answer; stty echo; echo; echo "got $answer, size $(stty size)"'
ptys = set()


@ui.page("/", viewport="width=device-width, initial-scale=1, interactive-widget=resizes-content")
def page():
  theme.field_defaults()
  ui.add_head_html(theme.head())
  client = context.client
  sent = []
  def typed(e):
    sent.append(e.data)
    said.text = json.dumps(sent)
  with ui.header().classes("slurp-header"):
    ui.label("slurp").props('data-testid="menu"')
  with ui.column().classes("w-full gap-1"):
    said = ui.label("[]").props("id=sent").style("height: 20px; overflow: hidden")
    results = ui.label("").props("id=result")
    term = termkeys.terminal({"scrollback": 500}, typed, copy=(shells.COPY_SCREEN, lambda r: results.set_text(json.dumps(r)))) \
      .classes("w-full slurp-shell").props('data-testid="shell"')
  with ui.card().classes("w-full q-pa-sm slurp-login"):
    ui.label("Login to the cluster").props('data-testid="login-title"')
    login = termkeys.terminal({"cols": 100, "rows": 30}, typed).classes("slurp-term-fixed").props('data-testid="login"')
  def check():
    view = SimpleNamespace(client=client, server=SimpleNamespace(shells=SimpleNamespace(ptys=ptys)))
    CheckTerminal(view, {"title": "Check of the connection to daint", "argv": ["sh", "-c", CHECK]})
  ui.button("Check…", on_click=check)
  ui.button("Shell's focus", on_click=lambda: termkeys.focus(term))
  ui.button("Login's focus", on_click=lambda: termkeys.focus(login))
  async def fit():
    await client.connected()
    await client.run_javascript(shells.WATCH.replace("ID", str(term.id)).replace("SIZE", "return null;"))
    ui.label("ready").props("id=ready")
  ui.timer(0, fit, once=True)

ui.run(host="127.0.0.1", port=int(sys.argv[1]), show=False, reload=False) # (without host NiceGUI listens on every network interface)
