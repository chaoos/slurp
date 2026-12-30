"""The phones' way in as the app keeps it up (ui/webcore_phones.py): there while a phone is signed in or a dialog asks, else
not; with stand-ins for the session holder and the links' manager"""
import asyncio
import types

import pytest

from slurp.config import load_config, update_config
from slurp.links import holder, phones, share
from slurp.ui import webcore_phones
from slurp.ui.webcore_phones import PhoneCommands

IPHONE = "Mozilla/5.0 (iPhone; x) Version/18.1 Mobile/15E148 Safari/604.1"


class Manager(share.ShareManager):
  """...whose way in is ready at once"""
  def __init__(self, app):
    super().__init__()
    self.app, self.ends = app, []
  def start_phones(self, link):
    self.phones, link.task = link, asyncio.ensure_future(asyncio.sleep(99))
    link.relay_state, link.public_host, link.relay_port, link.https = "ready", "box.tail1234.ts.net", link.keep_port or 8500, True
    link.keep_port = link.relay_port
  async def stop_phones(self, at_once=False):
    if self.phones is not None:
      self.ends.append(at_once)
      self.phones.task.cancel()
      self.app.webui.request("web_unlink", link=self.phones.id)
    self.phones = None

class WebUI:
  """...with the holder behind it: it has the phones' file while they have a way in"""
  running, lost, store, view, why = False, 0, None, None, None
  def __init__(self):
    self.asked, self.published, self.started = [], [], 0
  def start(self):
    self.started += 1
    return {"port": 5}, self.why
  def link_changed(self, link):
    link.web_address_sent = link.address()
  def publish(self, *a):
    self.published.append(a)
  def request(self, cmd, **kw):
    self.asked.append((cmd, kw))
    if cmd == "web_unlink":
      if self.store is not None:
        self.store.close()
      self.store = None
      return {"ok": True}
    if cmd == "web_link":
      try:
        self.store = self.store or phones.Phones()
      except OSError as e:
        return {"error": str(e)}
      if self.lost: # (done, but the answer came too late)
        self.lost -= 1
        return None
      return {"token": ""}
    if self.store is None:
      return {"error": "no phone is let in"}
    if cmd == "web_phones":
      return {"phones": self.store.listed(), "waiting": [], "view": self.view}
    if cmd == "web_phone_code":
      return self.store.new_code(kw["by"])
    if cmd == "web_phone_number":
      phone = self.store.let_in(kw["number"], kw["came"])
      return {"phone": phone["id"], "name": phone["name"]}
    if cmd == "web_phone_remove":
      return {"name": self.store.remove(kw["phone"])}
    return {"ok": True}

@pytest.fixture
def core(tmp_path, monkeypatch):
  monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
  monkeypatch.setattr(holder, "under_holder", lambda: True)
  c = PhoneCommands()
  c.loop, c.link_pages = None, {}
  c.app = types.SimpleNamespace(webui=WebUI(), web_port=None, notify=lambda *a, **k: None)
  c.app.link_manager = Manager(c.app)
  return c

def signed_in():
  p = phones.Phones()
  p.let_in(p.ask_in(None, IPHONE)["number"])
  p.close()

async def settle(c, times=3):
  """Some ticks of the app"""
  for _ in range(times):
    c.phones_check()
    for _ in range(200):
      await asyncio.sleep(0.005)
      if c.phone_task is None and c.phone_asking is None:
        break

def later(c):
  c.phone_next = c.phone_look = 0.0 # (a minute later)


def test_nothing_without_a_phone(check, core):
  async def run():
    await settle(core)
    check("no phone, no dialog: nothing starts, nothing is asked of the holder", core.app.link_manager.phones is None and core.app.webui.started == 0
          and core.app.webui.asked == [] and not core.phones_on(), core.app.webui.asked)
    data = await core.phones()
    check("a dialog opens: it is being made", data["address"] == "" and data["why"] == "")
    await settle(core)
    link = core.app.link_manager.phones
    core.phones_event("relay", link)
    await asyncio.sleep(0.05)
    data = await core.phones()
    check("…there", data["address"] == "https://box.tail1234.ts.net:8500" and data["phones"] == [] and core.phones_on(), data)
    core.phone_asked = -1e9
    await settle(core)
    check("nobody asks any more: gone, its pages first", core.app.link_manager.phones is None and core.app.link_manager.ends == [False]
          and not core.phones_on())
  asyncio.run(run())


def test_with_a_phone(check, core):
  async def run():
    signed_in()
    await settle(core)
    link = core.app.link_manager.phones
    check("a phone is signed in: there by itself", link is not None and [p["name"] for p in core.phones_known()] == ["iPhone, Safari"], core.phone_why)
    core.phones_event("relay", link)
    check("its port is kept, under a name that lasts", load_config()["phone_port"] == {phones.machine(): 8500}, load_config())
    core.app.web_port = None
    await settle(core, 1)
    check("the web view was stopped: its address goes first (that port is free now)", core.app.link_manager.ends == [True], core.app.link_manager.ends)
    later(core)
    await settle(core)
    check("…there again, at the same port", core.app.link_manager.phones not in (None, link) and core.app.link_manager.phones.keep_port == 8500)
    check("the last phone removed itself", (await core.phone_remove(1, "phone-1"))["name"] == "iPhone, Safari" and core.phones_known() == ())
    await settle(core)
    check("nothing is left open", core.app.link_manager.phones is None)
  asyncio.run(run())


def test_the_holder_lets_none_in_any_more(check, core):
  async def run():
    signed_in()
    await settle(core)
    link = core.app.link_manager.phones
    core.phones_event("relay", link)
    core.app.webui.request("web_unlink", link=link.id)
    await settle(core, 2)
    check("noticed at the next look, its address goes first", core.app.link_manager.ends == [True] and core.app.link_manager.phones is None)
    later(core)
    await settle(core)
    check("started anew", core.app.link_manager.phones not in (None, link) and core.app.webui.store is not None)
    link = core.app.link_manager.phones
    core.app.web_port = 6
    await settle(core)
    later(core)
    await settle(core)
    check("the web view has another port: anew too", core.app.link_manager.phones not in (None, link))
    await core.phones_end()
    later(core)
    await settle(core)
    check("slurp ends: it ends, for good", core.app.link_manager.phones is None)
  asyncio.run(run())


def test_an_answer_that_was_lost(check, core):
  async def run():
    signed_in()
    core.app.webui.lost = 1
    await settle(core)
    check("said", "did not answer" in core.phone_why and core.app.link_manager.phones is None, core.phone_why)
    later(core)
    await settle(core)
    check("not taken for another slurp: there", core.app.link_manager.phones is not None, core.phone_why)
  asyncio.run(run())


def test_another_slurp(check, core):
  async def run():
    signed_in()
    other = phones.Phones()
    await settle(core)
    check("it has them: nothing here, the web view neither", core.app.link_manager.phones is None and core.app.webui.started == 0 and core.app.web_port is None)
    await core.phones()
    await settle(core)
    data = await core.phones()
    check("the dialog says so, and who is signed in", "another slurp" in data["why"] and len(data["phones"]) == 1, data)
    check("Remove: there", "remove it there" in (await core.phone_remove(1)).get("error", ""))
    core.phone_asked = -1e9
    other.close()
    later(core)
    await settle(core)
    check("it ended: this one takes over", core.app.link_manager.phones is not None, core.phone_why)
  asyncio.run(run())


def test_why_it_cannot_start(check, core, monkeypatch):
  from slurp import web
  async def run():
    async def why():
      await core.phones()
      core.phone_next = 0.0
      await settle(core)
      return (await core.phones())["why"]
    monkeypatch.setattr(web, "missing", lambda: "the web UI needs the Python package nicegui (pip install …)")
    check("without nicegui: said, and no web view (a phone would get the terminal page)", "nicegui" in await why() and core.app.webui.started == 0)
    monkeypatch.setattr(web, "missing", lambda: None)
    core.app.webui.why = "the web UI did not start: x"
    check("it did not start: said, no way in", await why() == "the web UI did not start: x" and core.app.link_manager.phones is None)
    monkeypatch.setattr(core.app.webui, "request", lambda cmd, **kw: {"error": "the app sends this over its own connection (web-control)"})
    check("in a shell of another slurp: there", await why() == webcore_phones.NESTED)
    started = core.app.webui.started
    monkeypatch.setattr(core.app.webui, "request", lambda cmd, **kw: {"error": f"unknown request {cmd!r}"})
    check("…of an older one, which knows no phones: there, and no web view is started for it", await why() == webcore_phones.NESTED
          and core.app.webui.started == started, (core.phone_why, core.app.webui.started, started))
    monkeypatch.setattr(holder, "under_holder", lambda: False)
    check("without its session holder", (await core.phones())["why"] == webcore_phones.NO_HOLDER)
  asyncio.run(run())


def test_the_file_cannot_be_read(check, core, monkeypatch, caplog):
  async def run():
    def unreadable():
      raise PermissionError(13, "Permission denied", "phones.json")
    monkeypatch.setattr(phones, "load", unreadable)
    for _ in range(3):
      later(core)
      await settle(core, 1)
    said = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    check("said once, not each minute (a warning comes up in the terminal)", len(said) == 1 and "Permission denied" in said[0], said)
  asyncio.run(run())


def test_their_folder_cannot_be_read(check, core, monkeypatch, caplog):
  """(a home whose ticket ran out) The way in fails at the file's lock, the list at the file: two reasons in turn, each minute"""
  async def run():
    warned = lambda: [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    async def minutes(n):
      caplog.clear()
      for _ in range(n):
        later(core)
        await settle(core, 2)
      return warned()
    signed_in()
    await settle(core)
    core.app.web_port = None # (the web view stopped: the way in ends)
    await settle(core, 1)
    load = phones.load
    def no_folder(name):
      def fail(*_):
        raise PermissionError(13, "Permission denied", name)
      return fail
    monkeypatch.setattr(phones, "load", no_folder("phones.json"))
    monkeypatch.setattr(phones, "taken", lambda: "[Errno 13] Permission denied: 'phones.json.lock'")
    said = await minutes(4)
    check("a phone is signed in: said once", len(core.phone_list) == 1 and core.app.link_manager.phones is None and len(said) == 1, (said, core.phone_list))
    monkeypatch.setattr(phones, "load", load)
    check("it can be read again: nothing said", await minutes(1) == [])
    monkeypatch.setattr(phones, "load", no_folder("phones.json"))
    said = await minutes(2)
    check("...and no more: said again", len(said) == 1, said)
  asyncio.run(run())


def test_remove_without_a_way_in(check, core):
  async def run():
    signed_in()
    check("removed in the file", (await core.phone_remove(1)) == {"name": "iPhone, Safari"} and not phones.load()["phones"])
    check("again", "already" in (await core.phone_remove(1))["error"])
  asyncio.run(run())


def test_how_a_phone_is_removed(check, core):
  async def run():
    signed_in()
    await settle(core)
    webui = core.app.webui
    webui.running, webui.server = True, types.SimpleNamespace(end_link=lambda link: webui.asked.append(("its pages are told", link)))
    webui.asked.clear()
    answer = await core.phone_remove(1)
    steps = [(cmd, kw) for cmd, kw in webui.asked if cmd != "web_phones"]
    check("its key is gone first, then its pages hear it, then what is open is cut", answer == {"name": "iPhone, Safari"} and steps
          == [("web_phone_remove", {"phone": 1}), ("its pages are told", "phone-1"), ("web_phone_cut", {"phone": 1})], (answer, steps))
    check("every view hears it", [x[2][1] for x in webui.published] == ["iPhone, Safari was removed"], webui.published)
  asyncio.run(run())


def test_who_types_the_number(check, core):
  """Kept with the phone: the web link of the page, and what that came through; in slurp's terminal the web link of the
  terminal page, when that is the active view"""
  async def run():
    await core.phones()
    await settle(core)
    a = share.Link("web", "", "", lambda: [], id="a")
    b = share.Link("web", "", "", lambda: [], id="b", came=["a"])
    core.app.link_manager.links += [a, b]
    store = core.app.webui.store
    said = []
    for by, view in ((None, None), ("b", None), (None, "a"), ("phone-2", None)):
      core.app.webui.view = view
      code = await core.phone_code(by)
      answer = await core.phone_number(store.ask_in(code["code"], IPHONE)["number"], by)
      said.append(answer["phone"])
    check("what it came through", [(p["links"], p["via"]) for p in sorted(store.listed(), key=lambda p: p["id"])]
          == [([], []), (["b", "a"], []), (["a"], []), (["b", "a"], [2])], store.listed())
    check("a code of a page ends with its web link: made in its name", [kw["by"] for cmd, kw in core.app.webui.asked if cmd == "web_phone_code"]
          == [None, "b", "a", "phone-2"])
    check("every view heard of each", len(core.app.webui.published) == 4 and core.app.webui.published[0][2][1] == "iPhone, Safari is signed in",
          core.app.webui.published)
    check("known here at once, by name in the log", len(core.phones_known()) == 4 and share.by_whom("phone-1") == " (from a phone: iPhone, Safari)")
  asyncio.run(run())


def test_another_port(check, core):
  async def run():
    update_config(phone_port={phones.machine(): 8500, "another-machine": 8503})
    await core.phones()
    await settle(core)
    link = core.app.link_manager.phones
    check("(the port kept)", link.keep_port == 8500)
    check("not while its port is its own", await core.phone_another() != "" and link.keep_port == 8500)
    link.relay_state, link.relay_error, link.port_taken = "broken", "port 8500 … is taken …", 1
    check("not offered at once (a slurp that is ending has it a moment longer)", not (await core.phones())["another"])
    link.port_taken = core.TAKEN
    check("offered", (await core.phones())["another"])
    check("forgotten, for this machine only", await core.phone_another() == "" and link.keep_port == 0 and link.again
          and load_config()["phone_port"] == {"another-machine": 8503}, load_config())
    link.relay_state, link.relay_port, link.keep_port = "ready", 8501, 8501 # (as ShareManager does it)
    tell, core.app.webui.link_changed = core.app.webui.link_changed, lambda link: None # (the holder does not answer)
    core.phones_event("relay", link)
    await asyncio.sleep(0.05)
    check("another port of the same name: not shown until the holder has heard it", (await core.phones())["address"] == "")
    core.app.webui.link_changed = tell
    await settle(core)
    check("it hears it again: shown", (await core.phones())["address"] == "https://box.tail1234.ts.net:8501", await core.phones())
  asyncio.run(run())


def test_a_port_that_cannot_be_kept(check, core, monkeypatch):
  async def run():
    from slurp import config
    said = []
    core.app.notify = lambda text, **k: said.append(text)
    signed_in()
    await settle(core)
    def full(*a, **k):
      raise OSError(28, "No space left on device")
    monkeypatch.setattr(config.os, "replace", full)
    core.phones_event("relay", core.app.link_manager.phones)
    core.phones_event("relay", core.app.link_manager.phones)
    check("said, once", said == [webcore_phones.UNKEPT], said)
  asyncio.run(run())
