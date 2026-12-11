"""The login terminal's dialog of a direct route (a password or a one-time code is typed in it) on a page that came
through a Cloudflare web link: it says that Cloudflare carries what is typed, as the endpoints' forms and the Globus
login do; on another page it does not"""
import pytest

from endpointkit import by_testid
from nicekit import emit
from test_transfer_login import dialogs, simulate, written  # noqa: F401 (written: a fixture)
from transferkit import until, view_of, with_tabs

pytest.importorskip("nicegui")


def test_the_login_terminal_says_what_cloudflare_carries(check, core, monkeypatch, written):  # noqa: F811
  from nicegui import background_tasks, ui
  from slurp.web.transfer_login import log_in
  local, daint, jureca = with_tabs(core)
  t = core.transfer("with my login", local, daint, route="direct-push", runs_on="detached", options={"login": "you"})
  core.cloudflare = {"L7"}
  async def login_parts(transfer):
    return {"uid": 10, "cluster": "Local", "command": ["sh", "-c", "sleep 20"], "other": "daint"}
  monkeypatch.setattr(core, "transfer_login_parts", login_parts)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    view = view_of(user)
    answers = []
    async def ask():
      answers.append(await log_in(view, t.id))
    async def shown_and_closed():
      background_tasks.create(ask(), name="login", context=view.client)
      await until(core, lambda: len(dialogs(user)) == 1)
      dialog = dialogs(user)[0]
      note = by_testid(dialog, "cloudflare-note")
      labels = [x.text for x in dialog.descendants() if isinstance(x, ui.label)]
      emit(next(b for b in dialog.descendants() if isinstance(b, ui.button) and b.text == "Close"), "click", {})
      await until(core, lambda: not dialogs(user) and answers)
      return note, labels
    note, labels = await shown_and_closed()
    check("a page that came through another link: the login terminal without the note", note is None and labels[0] == "Log in from Local to daint", labels)
    server.pages[user.client.id] = "L7" # (the page came through that web link: a Cloudflare one)
    answers.clear()
    note, labels = await shown_and_closed()
    check("one that came through a Cloudflare web link: said, over the terminal (a password or a code is typed there)", note is not None
          and note.text.startswith("This page came through a Cloudflare web link: Cloudflare carries what is typed here")
          and labels.index(note.text) == 2, labels)
  simulate(core, scenario)
