"""The Globus login in the web UI (NiceGUI's simulated browser): the terminal's two steps (the app slurp logs in as:
its client id, asked once; then Globus's login page), the page a link that opens in a new tab of this browser, the
code Globus shows pasted back: it goes to the app, which exchanges it and keeps the login in the keyring of the
machine slurp runs on; a code Globus does not take is said; logged in, what waited for it goes on (the endpoint's
test). The code's field is never updated by the page, the code and the token are nowhere but on their way; a page
that came through a Cloudflare web link says that Cloudflare carries what is typed"""
import logging

import pytest

from endpointkit import SRC, UUID, button, by_testid, choose, click, closed, field, globus_here, opened, rows_of, seen, text_of, to_endpoints, top, type_in
from nicekit import emit
from transferkit import texts, until, with_tabs


def copy_icons(dialog):
  """The tooltips of the copy buttons shown (an icon alone, beside what it copies)"""
  from nicegui import ui
  from slurp.web import theme
  tips = {t.props.get("target"): t.text for t in dialog.descendants() if isinstance(t, ui.tooltip)}
  return [tips.get(f"#{b.html_id}") for b in dialog.descendants()
          if isinstance(b, ui.button) and b.icon == theme.icon("copy") and not b.text]


pytest.importorskip("nicegui")

from slurp.transfer import endpoints as E, globus as G, secrets as S  # noqa: E402

CODE, TOKEN = "the-code-globus-showed", "the-refresh-token-of-the-login"


def links(dialog):
  from nicegui import ui
  return [e for e in dialog.descendants() if isinstance(e, ui.link) and seen(e, dialog)]

def status(dialog):
  line = by_testid(dialog, "globus-login-status")
  return line.text, " ".join(line.classes)


def test_the_login_its_two_steps_and_the_code(check, core, monkeypatch, caplog):
  from test_pages import simulate
  caplog.set_level(logging.DEBUG)
  globus_here(monkeypatch, CODE, TOKEN, client=False)
  with_tabs(core)
  core.manager.endpoint_store.add(E.EndpointDef("g1", "Alps", "globus", {"collection": SRC, "collection_name": "CSCS scratch", "needs_consent": True, "path": "/data"}, []))
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    panel, view = await to_endpoints(user, core)
    choose(view, "Alps")
    check("a Globus endpoint without a login: not set up, Connect logs in", texts(rows_of(view)["Alps"]["state"]) == "○ not set up · log in to Globus"
          and view.buttons["connect"].enabled)
    click(view.buttons["connect"])
    dialog = await opened(user, core)
    words = text_of(dialog)
    check("Connect: the Globus login, a dialog that asks (a click beside it does not close it); no client id yet: first, its app",
          dialog.props.get("no-backdrop-dismiss") is True and "Log in to Globus: first, its app" in words and "Step 1 of 2: the Globus app slurp logs in as" in words
          and "  4. copy its Client UUID and paste it here." in words and by_testid(dialog, "cloudflare-note") is None, words)
    first = links(dialog)
    check("…the Globus developers page: a link that opens in a new tab of this browser, which does not get at this page",
          [(l.text, l.props["href"], l.props["target"], l.props.get("rel")) for l in first] ==
          [("Open the Globus developers page", "https://app.globus.org/settings/developers", "_blank", "noopener noreferrer")] and set(copy_icons(dialog)) == {"copy its link"}
          and button(dialog, "Log in") is None, [(l.text, dict(l.props)) for l in first])
    emit(first[0], "click", {})
    check("…opened: said (a new browser tab; the terminal's words of its own browser are not used)", status(dialog)[0] ==
          "opened in a new browser tab (nothing opened? Copy its link with ⧉: https://app.globus.org/settings/developers)", status(dialog))
    client = field(dialog, "the Client UUID, e.g. 01234567-89ab-cdef-0123-456789abcdef")
    type_in(client, "slurp")
    click(button(dialog, "Use it"))
    ok = await until(core, lambda: "Client UUID looks like" in status(dialog)[0], 2)
    check("what is no Client UUID is refused, in red", ok and status(dialog) == ("a Client UUID looks like 01234567-89ab-cdef-0123-456789abcdef", "text-red-8"), status(dialog))
    type_in(client, f" {UUID} ")
    click(button(dialog, "Use it"))
    ok = await until(core, lambda: "Step 2 of 2: log in" in text_of(dialog), 3)
    words = text_of(dialog)
    check("Use it: kept for the app (its config); then the login: step 2 of 2, the terminal's words, the keyring said to be the one of the machine slurp runs on",
          ok and G.client_id() == UUID and "Log in to Globus: first, its app" not in words and "Step 1 of 2" not in words
          and "slurp keeps the login in the keyring of the machine slurp runs on; Globus moves the data, not slurp." in words, words)
    page = links(dialog)
    url = page[0].props["href"] if page else ""
    check("…Globus's login page: its address shown as a link, and as Open the login page: both open it in a new tab of this browser",
          [l.text for l in page] == [url, "Open the login page"] and url.startswith("https://auth.globus.org/") and UUID in url
          and all(l.props["href"] == url and l.props["target"] == "_blank" and l.props.get("rel") == "noopener noreferrer" for l in page), [(l.text, dict(l.props)) for l in page])
    check("…with the consent its collection needs; Copy its link and Another app… are there", status(dialog) == ("with the consent for 1 collection (their data)", "text-grey-6")
          and set(copy_icons(dialog)) == {"copy its link"} and button(dialog, "Another app…") is not None and button(dialog, "Log in") is not None, status(dialog))
    emit(page[1], "click", {})
    check("…opened: said", status(dialog)[0] == "opened in a new browser tab (nothing opened? Copy its link with ⧉ into a browser)", status(dialog))
    code = field(dialog, "the code Globus shows after the login")
    check("the code's field: a password field, which no password manager is to fill", code.props.get("type") == "password" and code.props.get("autocomplete") == "off")
    sent = []
    code.update = lambda: sent.append(1)
    handle = next(iter(core.endpoint_logins))
    click(button(dialog, "Log in"))
    await until(core, lambda: "paste the code" in status(dialog)[0], 2)
    check("Log in without a code: paste it first", status(dialog) == ("paste the code Globus shows after the login", "text-amber-9"), status(dialog))
    type_in(code, "a-wrong-code")
    click(button(dialog, "Log in"))
    ok = await until(core, lambda: "did not take" in status(dialog)[0], 3)
    check("a code Globus does not take: why, in red; the dialog stays, the same login can be tried again",
          ok and status(dialog) == ("Globus did not take the code: invalid_grant", "text-red-8") and top(user) is dialog and list(core.endpoint_logins) == [handle]
          and S.get(G.TOKEN) is None, status(dialog))
    click(button(dialog, "Another app…"))
    ok = await until(core, lambda: "Step 1 of 2" in text_of(dialog), 3)
    check("Another app…: its step again, with the client id there is; the login begun is given up", ok and client.value == UUID and core.endpoint_logins == {}
          and button(dialog, "Log in") is None, (client.value, core.endpoint_logins))
    click(button(dialog, "Use it"))
    await until(core, lambda: "Step 2 of 2: log in" in text_of(dialog) and len(core.endpoint_logins) == 1, 3)
    type_in(code, f" {CODE} ")
    emit(code, "keydown.enter", {})
    ok = await closed(user, core)
    check("the code Globus showed (Enter in its field, or Log in): logged in, the login in the keyring; said; the dialog closes, the app keeps no login begun",
          ok and S.get(G.TOKEN) == TOKEN and "logged in to Globus" in user.notify.messages and core.endpoint_logins == {}, user.notify.messages)
    ok = await until(core, lambda: texts(rows_of(view)["Alps"]["state"]) == "● connected · CSCS scratch")
    check("…and what waited for it goes on: the endpoint is tested, connected (quietly)", ok and not any("Alps: connected" in m for m in user.notify.messages),
          rows_of(view)["Alps"])
    check("the code was never sent back to the browser (its field is not updated)", sent == [], sent)
    await until(core, lambda: False, 0.3)
    everywhere = {"the snapshot": repr(core.transfers()), "what this browser was told": repr(user.notify.messages), "the terminal's notes": repr(core.xfer.notes),
                  "the log": caplog.text, "the page": repr([(e.props, getattr(e, "text", "")) for e in user.client.elements.values()])}
    for where, text in everywhere.items():
      check(f"neither a code nor the token in {where}", not any(secret in text for secret in (CODE, TOKEN, "a-wrong-code")), where)
  simulate(core, scenario)


def test_a_login_that_is_there_cancel_and_cloudflare(check, core, monkeypatch):
  from test_pages import simulate
  globus_here(monkeypatch, CODE, TOKEN)
  with_tabs(core)
  core.manager.endpoint_store.add(E.EndpointDef("g1", "Alps", "globus", {"collection": SRC, "collection_name": "CSCS scratch", "path": "/data"}, []))
  core.cloudflare = {"L7"}
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    server.pages[user.client.id] = "L7" # (the page came through that web link: a Cloudflare one)
    panel, view = await to_endpoints(user, core)
    choose(view, "Alps")
    click(view.buttons["test"])
    dialog = await opened(user, core)
    await until(core, lambda: "Log in" in text_of(dialog) and len(links(dialog)) == 2, 3)
    words = text_of(dialog)
    check("Test of a Globus endpoint without a login: the login; a client id is there: the login at once (not a second step), no consent asked",
          "Step 2 of 2" not in words and "Step 1 of 2" not in words and "Open Globus's login page (or copy its link into a browser)" in words
          and status(dialog)[0] == "" and button(dialog, "Use it") is None, words)
    note = by_testid(dialog, "cloudflare-note")
    check("a page that came through a Cloudflare web link: said in the login (the code is typed here)", note is not None
          and "Cloudflare carries what is typed here" in note.text, note and note.text)
    click(button(dialog, "Cancel"))
    ok = await closed(user, core)
    check("Cancel: not logged in, nothing tested, the login begun is given up", ok and S.get(G.TOKEN) is None and core.endpoint_logins == {}
          and "g1" not in core.manager.endpoint_status, (core.endpoint_logins, core.manager.endpoint_status))
    core.manager.endpoint_status["g1"] = ("expired", "the Globus login expired: Log in again")
    S.put(G.TOKEN, "an-old-token")
    core.manager.changed(None, save=False)
    await until(core, lambda: texts(rows_of(view)["Alps"]["state"]).startswith("◌ expired"))
    click(view.buttons["connect"])
    dialog = await opened(user, core)
    await until(core, lambda: len(links(dialog)) == 2, 3)
    check("a login that expired: Connect logs in again, saying why", "the Globus login expired: Log in again" in text_of(dialog), text_of(dialog))
    type_in(field(dialog, "the code Globus shows after the login"), CODE)
    click(button(dialog, "Log in"))
    ok = await closed(user, core) and await until(core, lambda: texts(rows_of(view)["Alps"]["state"]) == "● connected · CSCS scratch")
    check("…logged in: the new login in the keyring; then its test, not the login once more (its state of before the login does not count); connected: quiet",
          ok and S.get(G.TOKEN) == TOKEN and not any("Alps: connected" in m for m in user.notify.messages), user.notify.messages)
  simulate(core, scenario)
