"""Open on a phone in words, for slurp's terminal and the web UI (ui/screens/phones.py, web/phones.py; docs/remote/phone.md).
data: what the app says of it (ui/webcore_phones.py: phones()): {"address": the phones' address ("": none yet), "why": why there
is none ("": it is being made), "another": its port is another's, slurp may take another one, "phones": the phones signed in, the
last seen first [{id, name, at, seen, via, links, by}] (links/phones.py: load), "waiting": the names of those that wait without a
code, "open": {phone-<id>: its pages open now}, "links": [(id, title, kind, how who made it came in)] of the links open now,
"code": {state, …} of the code shown (links/phones.py: code_state)}"""

import re
import time
from datetime import datetime

from .links.phones import PHONE, phone_id

TITLE = "Open on a phone"
LABEL = "Open on a phone…"
HOW = ("1. The phone needs Tailscale, switched on, in your tailnet.",
       "2. Scan this with its camera and open the link.",
       "3. Type here the number the phone shows.")
TOO_SMALL = "This terminal is too small for the QR code: it needs {columns} columns and {lines} lines."
WITHOUT = "Without the camera: open {address} on the phone; it shows a number too."
NUMBER = "Number on the phone"
STARTING = "Getting an address in your tailnet…"
NEW_CODE = "New code"
COPY_LINK = "Copy link"
COPY_LINK_TIP = "the link of the QR code, to send it to the phone"
COPIED = "the link for the phone"
COPY_COMMAND = "copy the command, to run it on the machine slurp runs on"
COPIED_COMMAND = "the command: run it on the machine slurp runs on"
ANOTHER = "Another port"
ANOTHER_SAID = ("The phones must open the new address; they stay signed in. An icon on the home screen must be made again; on an iPhone "
                "it then asks for a number once more.")
REMOVE = "Remove"
SIGNED_IN = "Phones signed in"
NONE_YET = "No phone is signed in."
STAY = "A phone stays signed in until you remove it here. While one is, slurp opens its way in by itself when it starts."
FROM = "from a phone" # (who did something: linkview.by_text, sshform.by_text, optionsview.where_text)
GONE = "it is signed out already"


def ago(at, now=None):
  s = max(0, (now or time.time()) - at)
  return "just now" if s < 90 else f"{s / 60:.0f} min ago" if s < 5400 else f"{s / 3600:.0f} h ago" if s < 129600 else f"{s / 86400:.0f} days ago"

def phone_text(phone, open_pages=0, mine=False, now=None):
  """A phone signed in -> ("iPhone, Safari", "since 3 Jan 2027, open now"); mine: this page is on it (said behind its name: behind
  "let in by …" it would be the other one's)"""
  at = datetime.fromtimestamp(phone["at"])
  return phone["name"] + (" (this one)" if mine else ""), (
    f"since {at.day} {at:%b %Y}, " + ("open now" if open_pages or mine else f"last seen {ago(phone['seen'], now)}")
    + (f", let in by {phone['by']}" if phone.get("by") else ""))

def rows(data, by=None, drawn=None):
  """The list of the phones signed in: [(id, name, what is said of it)]; by: the web link of the page that shows it; drawn: the list
  as it stands there: each stays in its place (they come the last seen first: one that opens slurp just now would change places with
  another one under a click), a new one comes first"""
  place = {row[0]: i for i, row in enumerate(drawn or [])}
  return [(p["id"], *phone_text(p, data["open"].get(f"{PHONE}{p['id']}", 0), by == f"{PHONE}{p['id']}"))
          for p in sorted(data["phones"], key=lambda p: place.get(p["id"], -1))]

def command(why):
  """The command that a reason why there is no address names, to copy it ("": none). Not where Tailscale is yet to be installed"""
  m = re.search(r"\((sudo (?:tailscale|systemctl) [^)]+)\)", why)
  return m[1] if m and "is not installed" not in why else ""

def state_text(data):
  """(what to do or what happened, whether it is bad), over the field for the number"""
  if not data["address"]:
    return (data["why"], True) if data["why"] else (STARTING, False)
  code, others = data.get("code") or {}, data["waiting"]
  text, bad = {"used": (f"{code.get('phone')} is signed in.", False), "wrong": ("Three wrong numbers: begin again on the phone.", True),
               "gone": ("This code is too old: take a new one.", True)}.get(code.get("state"), ("", False))
  if code.get("scanned"):
    text = f"{code['scanned']} scanned it: type its number."
  if others: # (without a code: an icon on an iPhone's home screen, or someone else in the tailnet)
    text += (" " if text else "") + (f"{others[0]} waits without a code: type its number if it is yours." if len(others) == 1
                                    else f"{len(others)} devices wait without a code: type the number of yours.")
  return text, bad


# ---- Remove, Revoke
def names(them):
  return " and ".join([", ".join(f"{x}" for x in them[:-1]), them[-1]] if len(them) > 1 else them)

def alike(phone, phones):
  """The other entries of the same kind of device: an icon on an iPhone's home screen signs in for itself"""
  kind = lambda p: p["name"].split(",")[0]
  return [p["name"] for p in phones if p["id"] != phone["id"] and kind(p) == kind(phone)]

def remove_question(phone, data, mine=False):
  """Remove asks -> (title, the message as parts, the button's label): what else came in through this phone, and what may be
  the same phone. mine: this page is on it"""
  phones, me = data["phones"], phone["id"]
  let_in = [p for p in phones if me in p["via"]]
  ids = {me, *(p["id"] for p in let_in)}
  made = [(link, title, kind) for link, title, kind, came in data["links"] if ids & {phone_id(x) for x in came}]
  text = ["It is signed out at once, and its shells end." + (" This page is open on it: it ends too." if mine else "")]
  if let_in:
    text.append(f"It let in {names([p['name'] for p in let_in])}: remove {'them' if len(let_in) > 1 else 'that'} too if you lost this phone.")
  if made:
    text.append(f"Links made from {'these phones' if let_in else 'it'} stay open: "
                + ", ".join(f"{'web link' if kind == 'web' else 'link'} {link} ({title})" for link, title, kind in made)
                + f". Revoke {'them' if len(made) > 1 else 'that'} too if you lost this phone.")
  if same := [name for name in alike(phone, phones) if name not in {p["name"] for p in let_in}]:
    text.append(f"{names(same)} may be the same phone: its browser and an icon on its home screen can each be in this list.")
  return f"Remove {phone['name']}", [("\n\n".join(text), "")], REMOVE

def revoke_parts(link_id, phones):
  """What Revoke of a web link says of the phones let in through it: parts for its question (linkview.revoke_question)"""
  them = [p["name"] for p in phones if link_id in p["links"]]
  if not them:
    return []
  many = len(them) > 1
  return [(f"\n\n{names(them)} {'were' if many else 'was'} let in through it and {'stay' if many else 'stays'} signed in: remove "
           f"{'them' if many else 'it'} in {LABEL} if {'they are' if many else 'it is'} not yours.", "")]
