"""What a page opened and closed again does not stay with the page until it goes (NiceGUI keeps every handler of
client.on_delete, with what it holds): a subscription that ended, a wizard, a login terminal's dialog, a tab's login
shown in a dialog. The page has one handler, which ends what is still open when it goes: each once, a failing one
does not stop the others"""
import pytest

from transferkit import to_transfers, until, view_of
from wizardkit import button, click, opened, tabs

pytest.importorskip("nicegui")

from slurp.web.hub import Hub, open_ends, when_gone  # noqa: E402


class Client:
  """A page's client, as the hub uses it"""
  def __init__(self):
    self.is_deleted = False
    self.handlers = []
  def on_delete(self, fn):
    self.handlers.append(fn)
  def delete(self):
    self.is_deleted = True
    for fn in self.handlers:
      fn()
  def __enter__(self):
    pass
  def __exit__(self, *exc):
    pass


def test_what_ended_is_not_kept(check):
  hub, page = Hub(), Client()
  got = []
  ends = [hub.subscribe(page, 1, "jobs", lambda data, i=i: got.append(i)) for i in range(50)]
  check("fifty subscriptions of a page: one handler of the page's end for all", len(page.handlers) == 1 and open_ends(page) == 50,
        (len(page.handlers), open_ends(page)))
  for end in ends[1:]:
    end()
  check("ended (their subtabs closed): the page keeps nothing of them", open_ends(page) == 1 and len(hub.subscribers[(1, "jobs")]) == 1
        and len(page.handlers) == 1, open_ends(page))
  ends[1]() # (ended twice: nothing)
  hub.dispatch(1, "jobs", "x")
  check("…the one left still hears", got == [0], got)
  called = []
  def fails():
    called.append("fails")
    raise ValueError("a bug")
  forget_first = when_gone(page, lambda: called.append("first"))
  when_gone(page, fails)
  when_gone(page, lambda: (called.append("ends the first"), forget_first()))
  forget = when_gone(page, lambda: called.append("forgotten"))
  when_gone(page, lambda: called.append("last"))
  forget()
  page.delete()
  check("the page goes: what is still open ends, each once, in its order; one that fails does not stop the others; one taken off is not called",
        called == ["first", "fails", "ends the first", "last"] and hub.subscribers[(1, "jobs")] == [] and open_ends(page) == 0, called)


def test_a_wizard_and_its_dialogs_do_not_stay_with_the_page(check, core, monkeypatch):
  from test_pages import simulate
  tabs(core)
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await to_transfers(user, core)
    client = view_of(user).client
    handlers, kept = len(client.delete_handlers), open_ends(client)
    answers = []
    for _ in range(3):
      w = await opened(user, core, answers)
      check("a wizard open: it ends with its page", open_ends(client) > kept, open_ends(client))
      click(button(w.dialog, "Cancel"))
      await until(core, lambda: w.closed)
    await until(core, lambda: len(answers) == 3)
    check("three wizards opened and closed: the page keeps none of them, nor their subscriptions", open_ends(client) == kept
          and len(client.delete_handlers) == handlers, (kept, open_ends(client), handlers, len(client.delete_handlers)))
    # ---- a tab's login shown in a dialog (the wizard's Log in in its tab)
    from slurp.web.login import LoginView
    unviewed = []
    real = core.login_unview
    async def login_unview(sink):
      unviewed.append(sink)
      return await real(sink)
    monkeypatch.setattr(core, "login_unview", login_unview, raising=False)
    with client:
      views = [LoginView(core, view_of(user).hub, client, 11) for _ in range(3)]
    check("three logins shown: each ends with the page", open_ends(client) == kept + 6, open_ends(client)) # (its subscription, and the app told)
    for login in views:
      await login.end()
    check("…closed: the app was told by each, the page keeps none", len(unviewed) == 3 and open_ends(client) == kept, (len(unviewed), open_ends(client)))
    client.delete()
    await until(core, lambda: False, 0.3)
    check("the page goes: the app is not told again of the logins that closed before", len([s for s in unviewed if any(s == v.sink for v in views)]) == 3,
          len(unviewed))
  simulate(core, scenario)
