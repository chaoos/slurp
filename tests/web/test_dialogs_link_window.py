"""Which of the dialogs of a link's window a click beside them closes (NiceGUI's simulated browser: the props Quasar's
QDialog gets): those that ask (Extend lifetime…, Revoke's question, the warning before a web link ends) close only by
their buttons and Esc; a link's window and the helper's setup only show: a click beside them closes them too"""
import pytest

from endpointkit import button, click, dialogs, top
from test_link_window import KEEP, start, window_of
from weblinkkit import opened, until, with_tabs

pytest.importorskip("nicegui")


def test_the_link_windows_dialogs_that_ask_stay_open_on_a_click_beside(check, core):
  from nicegui import ui
  from test_pages import simulate
  from slurp.web import linkwindow
  with_tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    link = core.link("web", "daint", expiry=3600)
    window, task = await window_of(user, core, view, link)
    check("a link's window (it only shows): a click beside it closes it", window is not None and KEEP not in window.props and "persistent" not in window.props
          and button(window, "Close") is not None, window and window.props)
    async def over(what, opens, closes, asks=True):
      """A dialog opened over the window, checked, closed by its button"""
      opens()
      await until(core, lambda: len(dialogs(user)) == 2, 3)
      dialog = top(user)
      check(f"{what}: its dialog opens", len(dialogs(user)) == 2 and dialog is not window)
      if asks:
        check(f"{what}: a click beside it does not close it (its buttons and Esc do)", dialog.props.get(KEEP) is True and "persistent" not in dialog.props, dialog.props)
      else:
        check(f"{what} (it only shows): a click beside it closes it", KEEP not in dialog.props and "persistent" not in dialog.props, dialog.props)
      check(f"{what}: …with a button that closes it without an answer", button(dialog, closes) is not None, [b.text for b in dialog.descendants() if isinstance(b, ui.button)])
      click(button(dialog, closes))
      await until(core, lambda: len(dialogs(user)) == 1, 3)
      check(f"{what}: …which leaves the window as it was", top(user) is window and not link.revoked)
    await over("Extend lifetime…", lambda: click(button(window, "Extend lifetime…")), "Cancel")
    await over("Revoke", lambda: click(button(window, "⌧ Revoke")), "No")
    await over("the warning before a web link ends", lambda: start(view, linkwindow.warn_ending(view, link.id, "expiry", 200)), "Not now")
    await over("the warning before a relay ends its tunnel", lambda: start(view, linkwindow.warn_ending(view, link.id, "relay", 200)), "Close")
    await over("Set up the helper…", lambda: click(button(window, "Set up the helper…")), "Close", asks=False)
  simulate(core, scenario)
