"""Open on a phone in words (phoneview.py), and who did something when it was from a phone"""
import asyncio
import time
import types

from slurp import linkview, optionsview, phoneview as PV, sshform
from slurp.links import share, tailscale

NOW = time.time()

def phone(pid, name, via=(), links=(), by="", seen=NOW, at=NOW):
  return {"id": pid, "name": name, "at": at, "seen": seen, "via": list(via), "links": list(links), "by": by}

def told(phones=(), links=(), **k):
  return {"address": "https://box.tail1234.ts.net:8500", "why": "", "another": False, "phones": list(phones), "waiting": [], "open": {},
          "links": list(links), **k}


def test_what_the_state_says(check):
  say = lambda waiting=(), **code: PV.state_text(told(waiting=list(waiting), code=code))
  check("nobody yet", say(state="waiting") == ("", False))
  check("who scanned", say(["Mac"], state="waiting", scanned="iPhone, Safari")[0] == "iPhone, Safari scanned it: type its number. "
        "Mac waits without a code: type its number if it is yours.")
  check("too old; a stranger does not hide it", say(["Mac"], state="gone") == (
    "This code is too old: take a new one. Mac waits without a code: type its number if it is yours.", True), say(["Mac"], state="gone"))
  check("many", say(["Mac"] * 40, state="waiting")[0].startswith("40 devices wait"))
  check("in; wrong numbers", say(state="used", phone="iPhone, Safari") == ("iPhone, Safari is signed in.", False) and say(state="wrong")[1])
  check("no address yet; why not", PV.state_text(told(address="")) == (PV.STARTING, False) and PV.state_text(told(address="", why="no")) == ("no", True))


def test_the_command_to_copy(check):
  check("not Tailscale's operator", PV.command(tailscale.NOT_OPERATOR).startswith("sudo tailscale set --operator="))
  check("not logged in", PV.command("Tailscale is not logged in on the machine slurp runs on: log it in there (sudo tailscale up)") == "sudo tailscale up")
  check("not installed: that comes first", PV.command(tailscale.NOT_INSTALLED) == "")
  check("no certificates, another slurp: none", PV.command("the tailnet has no HTTPS certificates (its admin turns them on: DNS, HTTPS Certificates)") == ""
        and PV.command("another slurp on this machine lets the phones in") == "")


def test_the_list(check):
  at = time.mktime((2027, 1, 3, 12, 0, 0, 0, 0, -1))
  data = told([phone(3, "iPhone, Safari", by="web link ab12", at=at, seen=at + 7200), phone(4, "iPad, Safari", at=at)], open={"phone-4": 2})
  check("seen last, by whom; open now, this one", [(name, what.replace(PV.ago(at + 7200), "…")) for _, name, what in PV.rows(data, "phone-4")]
        == [("iPhone, Safari", "since 3 Jan 2027, last seen …, let in by web link ab12"), ("iPad, Safari (this one)", "since 3 Jan 2027, open now")],
        PV.rows(data, "phone-4"))
  check("open on another page", PV.rows(data)[1][1:] == ("iPad, Safari", "since 3 Jan 2027, open now"), PV.rows(data))
  data["phones"] = [phone(5, "Mac, Safari", at=at), *reversed(data["phones"])]
  check("one is opened, another one signs in: those that stand there keep their places, the new one is first",
        [row[0] for row in PV.rows(data, drawn=PV.rows(told([phone(3, "iPhone, Safari"), phone(4, "iPad, Safari")])))] == [5, 3, 4] and [row[0] for row in PV.rows(data)] == [5, 4, 3], PV.rows(data))
  check("the page's own phone: open, whatever was counted yet", PV.phone_text(phone(4, "iPad, Safari", at=at, by="iPhone, Safari"), 0, True)
        == ("iPad, Safari (this one)", "since 3 Jan 2027, open now, let in by iPhone, Safari"))
  check("how long ago", [PV.ago(NOW - s, NOW) for s in (5, 600, 7200, 3 * 86400)] == ["just now", "10 min ago", "2 h ago", "3 days ago"])


def test_remove_asks(check):
  phones = [phone(1, "iPhone, Safari"), phone(2, "Android phone, Chrome", via=[1]), phone(3, "iPhone, Home Screen"), phone(4, "Mac, Safari", via=[2, 1])]
  links = [("ab12", "this slurp on box", "web", ("phone-1",)), ("cd34", "shell on daint", "shell", ("ef56", "phone-2")),
           ("99aa", "shell on daint", "shell", ())]
  title, message, button = PV.remove_question(phones[0], told(phones, links))
  text = "".join(t for t, _ in message)
  check("its name, the button", (title, button) == ("Remove iPhone, Safari", "Remove"))
  check("what it let in, also through one of those", "It let in Android phone, Chrome and Mac, Safari: remove them too if you lost this phone." in text, text)
  check("the links made on it and on those",
        "Links made from these phones stay open: web link ab12 (this slurp on box), link cd34 (shell on daint). Revoke them too" in text, text)
  check("what may be the same phone", "iPhone, Home Screen may be the same phone" in text, text)
  text = PV.remove_question(phones[0], told([*phones, phone(5, "iPhone, Firefox", via=[1])], links))[1][0][0]
  check("…not the one it let in: it is named once", "iPhone, Home Screen may be the same phone" in text and text.count("iPhone, Firefox") == 1, text)
  text = PV.remove_question(phones[3], told(phones, links), mine=True)[1][0][0]
  check("one with nothing of it: only that; this page is on it",
        text == "It is signed out at once, and its shells end. This page is open on it: it ends too.", text)
  check("one link", "Links made from it stay open: link cd34 (shell on daint). Revoke that too"
        in PV.remove_question(phones[1], told(phones[:3], links))[1][0][0])


def test_revoke_names_the_phones(check):
  link = share.Link("web", "this slurp on box", "", lambda: [], id="ab12")
  phones = [phone(1, "iPhone, Safari", links=["ab12"]), phone(2, "iPad, Safari")]
  text = "".join(t for t, _ in linkview.revoke_question(link, phones=phones)[1])
  check("let in through it: it stays", text == "No more logins with it.\n\niPhone, Safari was let in through it and stays signed in: remove it in "
        "Open on a phone… if it is not yours.", text)
  phones.append(phone(3, "Mac, Safari", links=["ab12", "x"]))
  check("two", "iPhone, Safari and Mac, Safari were let in through it and stay signed in: remove them"
        in linkview.revoke_question(link, phones=phones)[1][1][0])
  check("none: nothing of it", len(linkview.revoke_question(link)[1]) == 1)


def test_who_did_it(check):
  said = [linkview.by_text("phone-3"), sshform.by_text("phone-3"), optionsview.where_text("phone-3")]
  check("from a phone, not through a web link that nobody finds", said == ["from a phone"] * 3, said)
  check("others as before", linkview.by_text("ab12") == sshform.by_text("ab12") == optionsview.where_text("ab12") == "from a browser (through web link ab12)"
        and linkview.by_text(None) == "in slurp's terminal")
  share.phone_names = {"phone-3": "iPhone, Safari"}
  try:
    check("the log: which", share.by_whom("phone-3") == " (from a phone: iPhone, Safari)" and share.by_whom("phone-4") == " (from a phone: phone-4)")
  finally:
    share.phone_names = {}


def test_the_log_names_the_phone(check, caplog, monkeypatch):
  """The notices say "from a phone", slurp's log which one"""
  from slurp.ui.app import Slurp
  from slurp.ui.scratchsearch import ScratchSearch
  caplog.set_level("INFO")
  monkeypatch.setattr(share, "phone_names", {"phone-3": "iPhone, Safari"})
  said = []
  app = types.SimpleNamespace(notify=lambda text, **k: said.append(text), new_version=None, update_changed=lambda *a: None,
                              webui=types.SimpleNamespace(core=types.SimpleNamespace(tabs_changed=lambda: None), publish=lambda *a: None))
  search = types.SimpleNamespace(worker=types.SimpleNamespace(abort=types.SimpleNamespace(set=lambda: None)), directory="/scratch/me",
                                 cluster=types.SimpleNamespace(name="daint"), changed=lambda: None)
  for by, who in (("phone-3", "from a phone (iPhone, Safari)"), ("ab12", "from a browser (through web link ab12)")):
    caplog.clear()
    Slurp.tab_said(app, "daint", sshform.closed_notice("daint", by), by)
    Slurp.skip_version(app, "9.9", by)
    ScratchSearch.abort(search, by)
    search.worker = types.SimpleNamespace(abort=types.SimpleNamespace(set=lambda: None))
    logged = [r.message for r in caplog.records if r.name == "slurp"]
    check(f"a tab closed, an update skipped, a search aborted {who}", logged == [f"tab daint closed {who}", f"slurp 9.9 skipped {who}",
          f"daint: the search of old files in /scratch/me aborted {who}"], logged)
  check("the notices: not which", said[0] == "tab daint closed from a phone" and not any("iPhone" in t for t in said), said)


def test_how_a_link_was_made(check):
  """Kept with a link: the web link of the page it was made on, the one that that was made on, …"""
  async def run():
    m = share.ShareManager()
    links = [m.create(share.Link("web", "", "", lambda: [], id=i, relay=share.LOCAL, web_port=9), by)
             for i, by in (("a", None), ("b", "a"), ("c", "b"), ("d", "phone-3"), ("e", "d"))]
    check("the chain", [l.came for l in links] == [[], ["a"], ["b", "a"], ["phone-3"], ["d", "phone-3"]], [l.came for l in links])
    check("who comes in through one; a phone; not known; the terminal", (m.came("c"), m.came("phone-3"), m.came(""), m.came(None))
          == (["c", "b", "a"], ["phone-3"], [], []))
    for link in links:
      link.task.cancel()
  asyncio.run(run())
