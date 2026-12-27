"""slurp on a phone, signed in by a QR code and a number (docs/remote/phone.md): the codes, the phones that wait with their
number, the phones signed in. The session holder has it (links/holder.py): it decides who comes in, the app only asks it.

A code is in the link's fragment (…/phone#CODE): it is in no request and no log until the phone sends it back, on a tap.
It is taken from one browser, within CODE_FOR seconds, and signs nobody in by itself: whoever saw it on the screen could
have scanned it first. The phone shows a number drawn here, and is let in once that is typed where slurp is open. Without
a code a phone can ask for a number too (the icon on an iPhone's home screen has cookies of its own and scans nothing).

A phone let in gets a key of its own, kept here as its hash only, in a file of this machine's (its address is this
machine's; several login nodes often share one home). It has no end: Remove signs it out."""

import functools
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time

from ..private import make_state_dir, state_dir

CODE_FOR = 120         # seconds a code is good for, and then the number of the phone that scanned it
WRONG_MOST = 3         # numbers typed wrong, and the phones that wait are to begin again
BARE_MOST = 50         # phones that wait without a code, at once: a wrong number then hits another's in 1 of 200
PEER_MOST = 2          # ... of one device of the tailnet (its own oldest goes)
COOKIE_FOR = 34560000  # seconds: 400 days, the most Chrome keeps a cookie; anew each time the phone opens the page
SEEN_EVERY = 600       # seconds: when a phone was last seen, written down at most so often
KEY = re.compile(r"[\w-]{43}", re.ASCII)
PHONE = "phone-"       # what a phone signed in is as a web link of its own: phone-<its id>

removed = set() # (the hashes of) the keys removed in this process: out for good, also if the file could not be written


class Refused(ValueError):
  """What a phone, or who types its number, is told"""

class Taken(OSError):
  """Another slurp on this machine lets the phones in"""


def hashed(secret):
  return hashlib.sha256(secret.encode(errors="surrogatepass")).hexdigest() # (JSON may carry half a character)

def phone_id(link):
  """The id of the phone that is this web link (phone-3), None: it is none"""
  number = link[len(PHONE):] if isinstance(link, str) and link.startswith(PHONE) else ""
  return int(number) if number.isdecimal() else None

KINDS = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Macintosh", "Mac"), ("Windows", "Windows computer"), ("Linux", "Linux computer"))
BROWSERS = (("FxiOS", "Firefox"), ("Firefox", "Firefox"), ("CriOS", "Chrome"), ("EdgiOS", "Edge"), ("Edg", "Edge"), ("SamsungBrowser", "Samsung Internet"),
            ("OPR", "Opera"), ("Chrome", "Chrome"), ("Safari", "Safari"))

def device_name(agent, touch=False, icon=False):
  """A phone by its browser's User-Agent: "iPhone, Safari". touch: it has a touch screen (an iPad says it is a Mac, which
  has none); icon: opened by its icon on an iPhone's home screen, which signs in for itself: "iPhone, Home Screen" """
  kind = next((name for word, name in KINDS if word in agent), "Unknown device")
  if kind == "Android":
    kind = "Android phone" if "Mobile" in agent else "Android tablet"
  elif kind == "Mac" and touch:
    kind = "iPad"
  browser = "Home Screen" if icon else next((name for word, name in BROWSERS if word in agent), "")
  return f"{kind}, {browser}" if browser else kind


# ---- the file
@functools.cache
def mac_id():
  """The id of this Mac (IOPlatformUUID), "" if it does not say"""
  try:
    out = subprocess.run(["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], capture_output=True, text=True, timeout=5).stdout
  except (OSError, subprocess.SubprocessError):
    return ""
  m = re.search(r'"IOPlatformUUID" = "([0-9A-Fa-f-]+)"', out)
  return m[1] if m else ""

def machine():
  """The name this machine's phones and their port are kept under: it must last, else the phones are signed out, and one to
  be removed is not in the list. Its host name; a Mac takes that from the network it is in, so there its id"""
  return (mac_id() if sys.platform == "darwin" else "") or os.uname().nodename

def file_path(make=False):
  return os.path.join(make_state_dir() if make else state_dir(), f"phones-{re.sub(r'[^A-Za-z0-9_.-]', '_', machine())}.json")

def load(path=None):
  """{"next": the next phone's id, "phones": [{id, key (its hash), name, at, seen, via (the ids of the phones it was let in
  through: who let it in, who that one, …), links (the web links it was let in through), by (in words)}]}. OSError: it is
  there but cannot be read (not taken for empty: the next phone would sign out all others)"""
  try:
    with open(path or file_path()) as f:
      data = json.load(f)
  except FileNotFoundError:
    data = {}
  except ValueError: # (not JSON: nothing in it can be used)
    data = {}
  phones = data.get("phones") if isinstance(data, dict) else None
  phones = [{"via": [], "links": [], "by": "", **p} for p in phones if isinstance(p, dict) and isinstance(p.get("id"), int) and isinstance(p.get("key"), str)
            and isinstance(p.get("name"), str) and all(isinstance(p.get(k), (int, float)) for k in ("at", "seen"))] if isinstance(phones, list) else []
  after = data.get("next") if isinstance(data, dict) else None
  return {"next": max([after if isinstance(after, int) else 1, *(p["id"] + 1 for p in phones)]), "phones": phones} # (an id is not used again)

def shown(data):
  """What the dialog gets of the phones signed in: the last seen first, without their keys' hashes"""
  return [{k: p[k] for k in ("id", "name", "at", "seen", "via", "links", "by")} for p in sorted(data["phones"], key=lambda p: -p["seen"])]

def taken(path=None):
  """Why this slurp cannot have the phones ("": it can; asked before the web view starts for them)"""
  try:
    Phones(path).close()
  except OSError as e:
    return str(e)
  return ""


class Phones:
  """(on the holder's loop only) One slurp of a machine has them at a time (Taken: another does): the file is its alone
  until close(), or its end"""
  def __init__(self, path=None):
    import fcntl
    self.path = path
    self.lock = os.open((path or file_path(make=True)) + ".lock", os.O_RDWR | os.O_CREAT, 0o600) # (not inherited: PEP 446)
    try:
      try:
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
      except BlockingIOError:
        raise Taken("another slurp on this machine lets the phones in") from None
      except OSError: # (a home without locks: on without)
        pass
      self.data = load(path)
    except OSError:
      self.close()
      raise
    # in memory, the holder's end ends them: {hash of a code: {id, until, wait, by}}; {hash of its secret: a phone that waits}
    self.codes, self.waits = {}, {}

  def close(self):
    if self.lock is not None:
      os.close(self.lock)
      self.lock = None

  def keep(self, data):
    """The data are these from now on, in the file too. OSError: they could not be written, and are not"""
    path = self.path or file_path(make=True)
    part = f"{path}.{os.getpid()}.part"
    data = {**data, "phones": [p for p in data["phones"] if p["key"] not in removed]}
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
      json.dump(data, f)
    os.replace(part, path)
    self.data = data

  # ---- the codes
  def new_code(self, by=None):
    """A new code -> {code, ref (its name for code_state), for}; one made just before stays good for its time. by: the web
    link of the page that asks (phone-3: that phone): its codes end with it (no_codes_of)"""
    code, now = secrets.token_urlsafe(16), time.monotonic()
    x = {"id": secrets.token_hex(8), "until": now + CODE_FOR, "wait": None, "by": by}
    self.codes = {k: c for k, c in self.codes.items() if now < c["until"] + 2 * CODE_FOR} # (one over is known a while, to say so)
    self.codes[hashed(code)] = x
    return {"code": code, "ref": x["id"], "for": CODE_FOR} # (not "id": the app's channel to the holder has its own)

  def code_state(self, ref):
    """{state: waiting (scanned: the name of the phone that did), used (phone: its name), wrong (too many wrong numbers), gone}"""
    x = next((c for c in self.codes.values() if c["id"] == ref), None)
    w = x["wait"] if x else None
    if w is None:
      return {"state": "waiting" if x and time.monotonic() < x["until"] else "gone"}
    if w["key"]: # (let in; removed since: gone)
      phone = self.who(w["key"])
      return {"state": "used", "phone": phone["name"]} if phone else {"state": "gone"}
    state = self.state(w)
    return {"state": state, "scanned": w["name"]} if state == "waiting" else {"state": state}

  def no_codes_of(self, link):
    """The web link ended, or the phone was removed: a code it made that nobody scanned is good no more"""
    self.codes = {k: c for k, c in self.codes.items() if c["by"] != link or c["wait"]}

  # ---- the phones that wait, each showing its number
  @staticmethod
  def state(w):
    """waiting, in (its key is there to be fetched), wrong, gone"""
    return "wrong" if w["wrong"] >= WRONG_MOST else "gone" if time.monotonic() >= w["until"] else "in" if w["key"] else "waiting"

  def ask_in(self, code, agent, had=None, touch=False, icon=False, peer=""):
    """A phone asks to be let in, by a code (used up by it) or without one (None) -> {secret (what it asks with whether it
    is in), number (what it shows), for}. had: the key it has already (it keeps it); agent, touch, icon: device_name;
    peer: its address in the tailnet. Refused: the code is none; too many wait"""
    now, secret = time.monotonic(), secrets.token_urlsafe(16)
    x = self.codes.get(hashed(code)) if code is not None else None
    if code is not None and (not x or x["wait"] or now >= x["until"]):
      raise Refused("This code was used already, by this phone or another." if x and x["wait"] else "This code is too old.")
    self.waits = {k: w for k, w in self.waits.items() if now < w["until"] + CODE_FOR}
    if not x:
      bare = [(w["until"], k, w["peer"]) for k, w in self.waits.items() if not w["code"] and self.state(w) == "waiting"]
      own = sorted(b for b in bare if b[2] == peer)
      if len(own) >= PEER_MOST: # (never another device's: it would lose the number it shows)
        del self.waits[own[0][1]]
      elif len(bare) >= BARE_MOST:
        raise Refused("Too many devices wait to be let in. Try again in 2 minutes, or scan a QR code.")
    numbers = {w["number"] for w in self.waits.values()}
    number = next(n for n in iter(lambda: f"{secrets.randbelow(10000):04}", None) if n not in numbers)
    w = {"number": number, "name": device_name(agent, touch, icon), "had": had, "code": bool(x), "peer": peer, "until": now + CODE_FOR, "wrong": 0, "key": None}
    self.waits[hashed(secret)] = w
    if x:
      x["wait"] = w
    return {"secret": secret, "number": number, "for": CODE_FOR}

  def waiting(self):
    """The names of the phones that wait without a code (one with a code: code_state of who made that)"""
    return [w["name"] for w in self.waits.values() if not w["code"] and self.state(w) == "waiting"]

  def let_in(self, number, came=()):
    """The phone that shows this number is signed in from now on (it fetches its key by itself) -> its entry. came: how who
    typed it came in: (the web link of the page, the web link or the phone that one was made on, …; nothing: slurp's
    terminal). Refused: none shows it; after WRONG_MOST such none that waited can be let in any more. OSError: it cannot
    be written down (to be typed again)"""
    typed = "".join(str(int(c)) for c in str(number) if c.isdecimal()) # (a phone's keyboard may have the digits of another script)
    them = [w for w in self.waits.values() if self.state(w) == "waiting"]
    if not them:
      raise Refused("No phone waits any more.")
    w = next((w for w in them if w["number"] == typed), None)
    if w is None:
      for o in them:
        o["wrong"] += 1
      left = min((WRONG_MOST - o["wrong"] for o in them if o["wrong"] < WRONG_MOST), default=0) # (the fewest that one of them has: the page of one that has none says so)
      raise Refused(f"No phone that waits shows {typed or 'that'}: "
                    + (f"look again ({left} {'try' if left == 1 else 'tries'} left)." if left > 0 else "begin again on the phone."))
    phone = self.who(w["had"])
    if phone is None:
      key = secrets.token_urlsafe(32)
      phone = self.add(w["name"], key, came)
      w["key"] = key
    else: # (signed in already: it stays as it is, and must not depend on what it fetches)
      w["key"] = w["had"]
    w["until"] = time.monotonic() + 5 * CODE_FOR # (time to fetch its key: the phone's screen may be off just now)
    return phone

  def add(self, name, key, came):
    phones, now, n = self.data["phones"], time.time(), 1
    names, first = {p["name"] for p in phones}, name
    while name in names: # (two of a kind: to be told apart in the list)
      n += 1
      name = f"{first} {n}"
    through = [p for p in (self.phone(phone_id(link)) for link in came) if p]
    phone = {"id": self.data["next"], "key": hashed(key), "name": name, "at": now, "seen": now,
             "via": list(dict.fromkeys(i for p in through for i in (p["id"], *p["via"]))),
             "links": list(dict.fromkeys([*(link for link in came if phone_id(link) is None), *(link for p in through for link in p["links"])])),
             "by": "" if not came else f"web link {came[0]}" if phone_id(came[0]) is None else through[0]["name"] if through else ""}
    self.keep({"next": phone["id"] + 1, "phones": [*phones, phone]})
    return phone

  def fetch(self, secret):
    """Asked by a phone that waits -> (waiting | in | wrong | gone, its key once it is in; again too, if the answer was lost)"""
    w = self.waits.get(hashed(secret))
    state = self.state(w) if w is not None else "gone"
    if state == "in" and self.who(w["key"]) is None: # (removed meanwhile)
      return "gone", None
    return state, w["key"] if state == "in" else None

  # ---- the phones signed in
  def who(self, key):
    """The phone with this key, signed in still (None: none)"""
    if not key or not KEY.fullmatch(key):
      return None
    h = hashed(key)
    return next((p for p in self.data["phones"] if secrets.compare_digest(p["key"], h) and h not in removed), None)

  def phone(self, pid):
    return next((p for p in self.data["phones"] if p["id"] == pid), None)

  def there(self, pid):
    p = self.phone(pid)
    return p is not None and p["key"] not in removed

  def seen(self, phone):
    now = time.time()
    if now > phone["seen"] + SEEN_EVERY:
      phone["seen"] = now
      try:
        self.keep(self.data)
      except OSError: # (only a note: it is let in all the same)
        pass

  def listed(self):
    return shown(self.data)

  def remove(self, pid):
    """Signed out from now on -> its name (None: it is gone already). OSError: it is, but that could not be written down: it
    stays in the list, to be removed again"""
    phone = self.phone(pid)
    if phone is None:
      return None
    removed.add(phone["key"])
    self.no_codes_of(f"{PHONE}{pid}")
    try:
      self.keep(self.data)
    except OSError as e:
      raise OSError(f"{phone['name']} is signed out now, but that cannot be written down ({e.strerror}): it is back when slurp starts again. "
                    "Remove it again.") from None
    return phone["name"]
