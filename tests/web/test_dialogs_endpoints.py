"""Which of the endpoints' dialogs a click beside them closes (NiceGUI's simulated browser: the props Quasar's QDialog
gets): those that ask (New endpoint…, the forms, the Globus login, Delete's question) close only by their buttons and
Esc, and what was typed stays; an endpoint's window only shows: a click beside it closes it too"""
import pytest

from endpointkit import button, choose, click, closed, dialogs, globus_here, opened, rclone_here, text_of, to_endpoints, top
from nicekit import emit
from transferkit import until, with_tabs

pytest.importorskip("nicegui")

from slurp.transfer import endpoints as E, secrets as S  # noqa: E402

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does, unlike persistent)


def test_the_endpoints_dialogs_that_ask_stay_open_on_a_click_beside(check, core, monkeypatch):
  from nicegui import ui
  from test_pages import simulate
  rclone_here(monkeypatch, [], [])
  globus_here(monkeypatch)
  with_tabs(core)
  core.manager.endpoint_store.add(E.EndpointDef("b1", "bucket", "s3", {"bucket": "runs"}, ["access_key", "secret_key"]))
  for name in ("access_key", "secret_key"):
    S.put(S.user("b1", name), "x")
  core.manager.endpoint_store.add(E.EndpointDef("g1", "Alps", "globus", {"collection": "c-1", "collection_name": "CSCS scratch"}, []))
  core.manager.endpoint_store.add(E.EndpointDef("w1", "cloud", "webdav", {"url": "https://cloud.example.org/dav"}, []))
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel, view = await to_endpoints(user, core)
    new = next(b for b in view.box.descendants() if getattr(b, "text", "").endswith("New endpoint…"))
    async def shown(what, row, open_it, words, closes):
      """Open a dialog by its control -> it; then close it by its button"""
      if row:
        choose(view, row)
      open_it()
      await until(core, lambda: top(user) is not None and words in text_of(top(user)), 3)
      dialog = top(user)
      check(f"{what}: its dialog opens", dialog is not None and words in text_of(dialog), dialog and text_of(dialog)[:200])
      return dialog
    async def asks(what, row, open_it, words, closes="Cancel"):
      dialog = await shown(what, row, open_it, words, closes)
      if dialog is None:
        return
      check(f"{what}: a click beside it does not close it (its buttons and Esc do)", dialog.props.get(KEEP) is True and "persistent" not in dialog.props, dialog.props)
      check(f"{what}: …with a button that closes it without an answer", button(dialog, closes) is not None, [b.text for b in dialog.descendants() if isinstance(b, ui.button)])
      click(button(dialog, closes))
      await closed(user, core)
    await asks("New endpoint…", None, lambda: click(new), "New endpoint")
    await asks("Edit… of an S3 endpoint", "bucket", lambda: click(view.buttons["edit"]), "The S3 endpoint bucket")
    await asks("Edit… of a WebDAV endpoint", "cloud", lambda: click(view.buttons["edit"]), "The WebDAV endpoint cloud")
    await asks("Edit… of a Globus endpoint", "Alps", lambda: click(view.buttons["edit"]), "The Globus endpoint Alps")
    await asks("Globus link… of a tab", "daint", lambda: click(view.buttons["globus"]), "Link daint to a Globus collection")
    await asks("the Globus login (Connect of a Globus endpoint)", "Alps", lambda: click(view.buttons["connect"]), "Log in to Globus")
    await asks("Delete", "cloud", lambda: click(view.buttons["delete"]), "Delete the endpoint?", closes="No")
    # the login over a form: both ask
    choose(view, "Alps")
    click(view.buttons["edit"])
    form = await opened(user, core)
    await until(core, lambda: button(form, "Log in to Globus") is not None, 3)
    click(button(form, "Log in to Globus"))
    await until(core, lambda: len(dialogs(user)) == 2, 3)
    login = top(user)
    check("the Globus login over a Globus form: a second dialog that asks, the form stays under it", len(dialogs(user)) == 2 and login is not form
          and login.props.get(KEEP) is True and form.value, len(dialogs(user)))
    click(button(login, "Cancel"))
    await closed(user, core, 1)
    check("…Cancel of the login: the form is still there, as it was", top(user) is form)
    click(button(form, "Cancel"))
    await closed(user, core)
    # read only
    emit(view.table, "open", "w1")
    window = await shown("an endpoint's window", None, lambda: None, "Endpoint cloud", "Close")
    check("an endpoint's window (read only): a click beside it closes it", window is not None and KEEP not in window.props and "persistent" not in window.props
          and button(window, "Close") is not None, window and window.props)
    click(button(window, "Close"))
    ok = await closed(user, core) and await until(core, lambda: panel.needs == {"endpoints"}, 2)
    check("…Close closes it; nothing asks for the endpoints but the subtab", ok and panel.needs == {"endpoints"}, panel.needs)
  simulate(core, scenario)
