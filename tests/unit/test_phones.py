"""The phones signed in (links/phones.py): what the holder's tests do not reach (tests/web/test_holder_phones.py)"""
import json
import os

import pytest

from slurp.links import phones

IPHONE = "Mozilla/5.0 (iPhone; x) Version/18.1 Mobile/15E148 Safari/604.1"

@pytest.fixture
def path(tmp_path):
  return str(tmp_path / "phones.json")

@pytest.fixture
def store(path):
  p = phones.Phones(path)
  yield p
  p.close()

def sign_in(store, came=(), **k):
  """-> (its entry, its key)"""
  a = store.ask_in(None, IPHONE, **k)
  return store.let_in(a["number"], came), store.fetch(a["secret"])[1]


def test_waiting_without_a_code(check, store):
  mine = store.ask_in(None, IPHONE, peer="100.64.0.1")
  for n in range(20):
    store.ask_in(None, IPHONE, peer="100.64.0.2")
  check("another device cannot push mine out", store.fetch(mine["secret"])[0] == "waiting" and len(store.waiting()) == 3, store.waiting())
  for n in range(phones.BARE_MOST - 3):
    store.ask_in(None, IPHONE, peer=f"100.64.1.{n}")
  with pytest.raises(phones.Refused, match="Too many"):
    store.ask_in(None, IPHONE, peer="100.64.9.9")
  code = store.new_code()
  scanned = store.ask_in(code["code"], IPHONE, peer="100.64.9.9")
  check("a code goes on; who scanned it is said to who made it, not among the others", len(scanned["number"]) == 4
        and store.code_state(code["ref"]) == {"state": "waiting", "scanned": "iPhone, Safari"} and len(store.waiting()) == phones.BARE_MOST)
  numbers = [w["number"] for w in store.waits.values()]
  check("no two show the same number", len(set(numbers)) == len(numbers))
  check("mine is let in", store.let_in(mine["number"])["name"] == "iPhone, Safari")


def test_numbers(check, store, monkeypatch):
  a = store.ask_in(None, IPHONE)
  check("another script's digits, spaces around", store.let_in(" " + "".join(chr(0x660 + int(c)) for c in a["number"]) + " ")["id"] == 1)
  with pytest.raises(phones.Refused, match="No phone waits"):
    store.let_in(a["number"])
  b = store.ask_in(None, IPHONE)
  wrong = f"{(int(b['number']) + 1) % 10000:04}"
  for said in ("2 tries left", "1 try left", "begin again on the phone"):
    with pytest.raises(phones.Refused, match=said):
      store.let_in(wrong)
  check("three wrong ones: it is told, and its number is good no more", store.fetch(b["secret"]) == ("wrong", None))
  with pytest.raises(phones.Refused):
    store.let_in(b["number"])
  c, now = store.ask_in(None, IPHONE), phones.time.monotonic()
  monkeypatch.setattr(phones.time, "monotonic", lambda: now + phones.CODE_FOR + 1)
  check("too late", store.fetch(c["secret"]) == ("gone", None) and store.waiting() == [])


def test_a_third_wrong_number_while_another_phone_waits(check, store):
  a = store.ask_in(None, IPHONE)
  free = lambda: next(n for n in (f"{i:04}" for i in range(5)) if n not in {w["number"] for w in store.waits.values()})  # noqa: E731
  for _ in range(2):
    with pytest.raises(phones.Refused):
      store.let_in(free())
  b = store.ask_in(None, IPHONE)
  with pytest.raises(phones.Refused, match="look again .2 tries left."):
    store.let_in(free())
  check("the first one is over; one that began later is not, and is not told to begin again", store.fetch(a["secret"]) == ("wrong", None)
        and store.let_in(b["number"])["id"] == 1)


def test_the_tries_of_two_phones(check, store):
  """Said is what the one with the fewest left has: the next wrong number is one for both"""
  a = store.ask_in(None, IPHONE)
  free = lambda: next(n for n in (f"{i:04}" for i in range(5)) if n not in {w["number"] for w in store.waits.values()})  # noqa: E731
  with pytest.raises(phones.Refused, match="2 tries left"):
    store.let_in(free())
  b = store.ask_in(None, IPHONE)
  for said, over in (("1 try left", []), ("1 try left", [a]), ("begin again on the phone", [a, b])):
    with pytest.raises(phones.Refused, match=said):
      store.let_in(free())
    check(f"{said}: over for {len(over)}", [w for w in (a, b) if store.fetch(w["secret"]) == ("wrong", None)] == over)


def test_no_two_of_one_number(check, store, monkeypatch):
  drawn = iter([7, 7, 7, 8])
  monkeypatch.setattr(phones.secrets, "randbelow", lambda n: next(drawn))
  check("one that is shown already is drawn again", [store.ask_in(None, IPHONE)["number"] for _ in range(2)] == ["0007", "0008"])


def test_removed_before_it_has_its_key(check, store):
  code = store.new_code()
  a = store.ask_in(code["code"], IPHONE)
  phone = store.let_in(a["number"])
  store.remove(phone["id"])
  check("it hears that it is over, and gets no key; so does who made its code", store.fetch(a["secret"]) == ("gone", None)
        and store.code_state(code["ref"]) == {"state": "gone"}, store.code_state(code["ref"]))


def test_codes(check, store, monkeypatch):
  one, two = store.new_code(), store.new_code("phone-1")
  store.no_codes_of("phone-1")
  with pytest.raises(phones.Refused, match="too old"):
    store.ask_in(two["code"], IPHONE)
  check("the other is good still, and can be asked for by its name only", store.code_state(one["ref"]) == {"state": "waiting"} and one["ref"] not in one["code"]
        and store.code_state(one["code"]) == {"state": "gone"} and store.code_state(two["ref"]) == {"state": "gone"})
  now = phones.time.monotonic()
  monkeypatch.setattr(phones.time, "monotonic", lambda: now + phones.CODE_FOR + 1)
  with pytest.raises(phones.Refused, match="too old"):
    store.ask_in(one["code"], IPHONE)
  check("…said to who made it", store.code_state(one["ref"]) == {"state": "gone"})


def test_who_let_it_in(check, store):
  sign_in(store)
  code = store.new_code("phone-1")
  a = store.ask_in(code["code"], IPHONE)
  store.let_in(a["number"], ["phone-1"])
  sign_in(store, ["ab12"])
  sign_in(store, ["ef56", "phone-2"]) # (a web link made on the second)
  at = {p["id"]: p for p in store.listed()}
  check("said in the list", [at[i]["by"] for i in (1, 2, 3, 4)] == ["", "iPhone, Safari", "web link ab12", "web link ef56"], at)
  check("…through what", [(at[i]["via"], at[i]["links"]) for i in (1, 2, 3, 4)] == [([], []), ([1], []), ([], ["ab12"]), ([2, 1], ["ef56"])], at)
  check("two of a kind are told apart", len({p["name"] for p in at.values()}) == 4, at)
  check("nothing of their keys", not any("key" in p for p in at.values()))
  check("the code: used", store.code_state(code["ref"]) == {"state": "used", "phone": "iPhone, Safari 2"}, store.code_state(code["ref"]))
  store.remove(2)
  check("what came in through one removed since is still said to have come through the first", store.phone(4)["via"] == [2, 1])
  check("the code of one removed: gone", store.code_state(code["ref"])["state"] == "gone")


def test_names(check):
  for agent, touch, icon, want in (
      (IPHONE, True, False, "iPhone, Safari"), (IPHONE, True, True, "iPhone, Home Screen"),
      ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.1 Safari/605.1.15", True, False, "iPad, Safari"),
      ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.1 Safari/605.1.15", False, False, "Mac, Safari"),
      ("Mozilla/5.0 (Linux; Android 10; K) Chrome/131.0.0.0 Mobile Safari/537.36", True, False, "Android phone, Chrome"),
      ("Mozilla/5.0 (Android 15; Mobile; rv:133.0) Gecko/133.0 Firefox/133.0", True, False, "Android phone, Firefox"),
      ("Mozilla/5.0 (Linux; Android 10; K) Chrome/131.0.0.0 Safari/537.36", True, False, "Android tablet, Chrome"), ("curl/8", False, False, "Unknown device"),
      ("<b>x</b>\n\x1b[31m", False, False, "Unknown device")): # (nothing of what it says itself is shown)
    check(want, phones.device_name(agent, touch, icon) == want, phones.device_name(agent, touch, icon))


def test_the_file(check, path):
  with open(path, "w") as f:
    f.write("{broken")
  p = phones.Phones(path)
  _, key = sign_in(p)
  check("one slurp at a time", "another slurp" in phones.taken(path))
  p.close()
  check("then the next", phones.taken(path) == "" and len(phones.load(path)["phones"]) == 1)
  p = phones.Phones(path)
  check("signed in still", p.who(key)["id"] == 1)
  p.remove(1)
  p.close()
  p = phones.Phones(path)
  check("removed: also of the next slurp; its number is not used again (a page of it may be open somewhere)", p.who(key) is None and sign_in(p)[0]["id"] == 2)
  p.close()
  data = json.load(open(path))
  data["phones"] += [{"id": "3", "key": "x"}, 7, {"id": 4, "key": "k", "name": "Mac", "at": 1, "seen": None}]
  with open(path, "w") as f:
    json.dump(data, f)
  check("entries that are none are left out", [x["id"] for x in phones.load(path)["phones"]] == [2])


@pytest.mark.skipif(not os.getuid(), reason="root reads every file")
def test_a_file_that_cannot_be_read(check, path):
  """It is not taken for empty: the next phone let in would sign out all others"""
  p = phones.Phones(path)
  sign_in(p)
  p.close()
  os.chmod(path, 0)
  with pytest.raises(OSError):
    phones.load(path)
  check("said", "Permission denied" in phones.taken(path), phones.taken(path))
  os.chmod(path, 0o600)
  check("…and its lock is not kept", phones.taken(path) == "" and len(phones.load(path)["phones"]) == 1)


def test_a_removal_that_cannot_be_written(check, path, store, monkeypatch):
  _, key = sign_in(store)
  real = os.replace
  def full(*_):
    raise OSError(28, "No space left on device")
  monkeypatch.setattr(phones.os, "replace", full)
  with pytest.raises(OSError, match="Remove it again"):
    store.remove(1)
  check("out at once, in the list still", store.who(key) is None and not store.there(1) and len(store.listed()) == 1)
  waits = store.ask_in(None, IPHONE)
  with pytest.raises(OSError):
    store.let_in(waits["number"])
  check("one that cannot be written down is not in: its number can be typed again", store.fetch(waits["secret"]) == ("waiting", None)
        and len(store.listed()) == 1)
  monkeypatch.setattr(phones.os, "replace", real)
  store.remove(1)
  check("again: written", store.listed() == [] and phones.load(path)["phones"] == [])


def test_the_machines_name(check, monkeypatch):
  """A Mac's host name comes from the network it is in: a phone to be removed must not be missing in the list there"""
  names = lambda: phones.os.path.basename(phones.file_path())
  check("its host name", names() == f"phones-{os.uname().nodename}.json", names())
  asked = []
  class Out:
    stdout = '  | {\n  |   "IOPlatformSerialNumber" = "C02"\n  |   "IOPlatformUUID" = "9D3A7E1C-0000-5AAA-8BBB-0123456789AB"\n  | }\n'
  def run(argv, **k):
    asked.append(argv)
    return Out
  monkeypatch.setattr(phones.sys, "platform", "darwin")
  monkeypatch.setattr(phones.subprocess, "run", run)
  phones.mac_id.cache_clear()
  try:
    one = names()
    monkeypatch.setattr(phones.os, "uname", lambda: type("U", (), {"nodename": "dhcp-17.uni.example"}))
    check("a Mac's own id, whatever its name is just now", one == names() == "phones-9D3A7E1C-0000-5AAA-8BBB-0123456789AB.json" and len(asked) == 1,
          (one, names(), asked))
    phones.mac_id.cache_clear()
    Out.stdout = ""
    check("one that does not say its id: its name", names() == "phones-dhcp-17.uni.example.json", names())
  finally:
    phones.mac_id.cache_clear()


def test_the_apps_files(check):
  import struct
  from slurp.links import phoneapp, phonepage
  told = json.loads(phoneapp.served("slurp.webmanifest")[0])
  check("the manifest: an app of its own, of the whole address", [told[k] for k in ("name", "display", "start_url", "scope")]
        == ["slurp", "standalone", "/", "/"])
  for icon in [*told["icons"], {"src": "/slurp-app-180.png", "sizes": "180x180"}]:
    data, kind = phoneapp.served(icon["src"][1:])
    check(f"{icon['src']} is of that size", kind == "image/png" and "x".join(map(str, struct.unpack(">II", data[16:24]))) == icon["sizes"])
  import re
  named = re.findall(r'href="/([^"]+)"', phoneapp.HEAD)
  check("the pages name the manifest, and the icon that an iPhone takes", named == ["slurp.webmanifest", "slurp-app-180.png"], named)
  check("each is a file that is answered", all(re.fullmatch(phoneapp.NAME, name) for name in [*named, "slurp-worker.js"]))
  for page in (phonepage.PAGE, phoneapp.AWAY):
    check("the pages load nothing from elsewhere", not re.search(r"(?:src|href|url\(|fetch\()\W*https?:", page))
