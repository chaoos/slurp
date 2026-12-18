"""Which of the link setup's dialogs a click beside them closes (NiceGUI's simulated browser: the props Quasar's QDialog
gets): all of them ask (where a shell opens, the setup of a shell, a drive and a web link, the question before
cloudflared is downloaded), so they close only by their buttons and Esc, and what was typed stays"""
import pytest

from endpointkit import button, click, closed, dialogs, field, opened, text_of, top, type_in
from test_link_setup import relays, start, windows  # noqa: F401 (windows: a fixture)
from test_link_setup_web import cloudflared  # noqa: F401 (a fixture)
from weblinkkit import until, with_tabs
from weblinkkit import opened as page

pytest.importorskip("nicegui")
pytest.importorskip("asyncssh")

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_the_link_setups_dialogs_stay_open_on_a_click_beside(check, core, windows, cloudflared):  # noqa: F811
  from nicegui import ui
  from test_pages import simulate
  with_tabs(core)
  async def scenario(user, server):
    view = await page(user, server, core)
    def asks(what, dialog, closes="Cancel"):
      check(f"{what}: a click beside it does not close it (its buttons and Esc do)", dialog.props.get(KEEP) is True and "persistent" not in dialog.props, dialog.props)
      check(f"{what}: …with a button that closes it without an answer", button(dialog, closes) is not None, [b.text for b in dialog.descendants() if isinstance(b, ui.button)])
    view.panels[11].open_shell()
    where = await opened(user, core)
    check("where a shell opens: its dialog", "From your own terminal: slurp makes a one-time link" in text_of(where), text_of(where))
    asks("where a shell opens", where)
    click(button(where, "Cancel"))
    await closed(user, core)
    for kind, title in (("shell", "Shell from your own terminal: "), ("drive", "Drive for your own machine: "), ("web", "Remote web access: ")):
      task = start(view, kind, 11)
      dialog = await opened(user, core)
      check(f"the setup of a {kind} link: its dialog", text_of(dialog).startswith(title), text_of(dialog)[:60])
      asks(f"the setup of a {kind} link", dialog)
      click(button(dialog, "Cancel"))
      check(f"the setup of a {kind} link: Cancel closes it, nothing made", await task is None and dialogs(user) == [] and not core.manager_links.links)
    task = start(view, "web", 11)
    setup = await opened(user, core)
    relays(setup).value = "custom"
    type_in(field(setup, "Relay host"), "me@relay.example.org")
    relays(setup).value = "cloudflare"
    click(button(setup, "Create link"))
    await until(core, lambda: len(dialogs(user)) == 2, 3)
    question = top(user)
    check("the question before cloudflared is downloaded: a second dialog over the setup", len(dialogs(user)) == 2 and question is not setup and setup.value
          and text_of(question).startswith("Download cloudflared?"), len(dialogs(user)))
    asks("Download cloudflared?", question, closes="No")
    click(button(question, "No"))
    await closed(user, core, 1)
    check("…No: the setup is still there, with what was typed", top(user) is setup and field(setup, "Relay host").value == "me@relay.example.org"
          and relays(setup).value == "cloudflare")
    click(button(setup, "Cancel"))
    check("…its Cancel closes it", await task is None and dialogs(user) == [] and not core.manager_links.links and windows == [])
  simulate(core, scenario)
