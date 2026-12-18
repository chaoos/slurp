"""Helpers of the endpoints' web tests (test_endpoints.py, test_endpoint_forms.py, test_globus_login.py,
test_dialogs_endpoints.py): the page's Endpoints subtab, its dialogs and their fields, rclone and Globus stood in for."""
import threading

from nicekit import emit
from transferkit import to_transfers, until

SRC = "11111111-1111-1111-1111-111111111111"
UUID = "01234567-89ab-cdef-0123-456789abcdef"


def click(button):
  emit(button, "click", {})

def type_in(field, text):
  """The browser's user types into a field (its value comes as the browser sends it: nothing is sent back)"""
  emit(field, f"update:{field.VALUE_PROP}", text)

def dialogs(user):
  """The dialogs that are open, in the order they were made (the last: on top)"""
  from nicegui import ui
  return sorted((e for e in user.client.elements.values() if isinstance(e, ui.dialog) and e.value), key=lambda e: e.id)

def top(user):
  found = dialogs(user)
  return found[-1] if found else None

def button(box, text):
  from nicegui import ui
  return next((b for b in box.descendants() if isinstance(b, ui.button) and b.text == text and seen(b, box)), None)

def field(box, label):
  """The field of a dialog with that label (or placeholder)"""
  from nicegui import ui
  return next((f for f in box.descendants() if isinstance(f, (ui.input, ui.select)) and label in (f.props.get("label"), f.props.get("placeholder"))), None)

def text_of(box):
  """All the text in an element, in its order"""
  out = []
  for e in box.descendants():
    text = getattr(e, "text", None)
    if isinstance(text, str) and seen(e, box):
      out.append(text)
  return "".join(out)

def seen(e, box=None):
  """Shown: it and every element it is in (up to box)"""
  while e is not None and e is not box:
    if not e.visible:
      return False
    e = e.parent_slot.parent if e.parent_slot is not None else None
  return True

def by_testid(box, name):
  return next((e for e in box.descendants() if e.props.get("data-testid") == name), None)

async def opened(user, core, n=1, t=3):
  """Wait until n dialogs are open -> the one on top"""
  await until(core, lambda: len(dialogs(user)) >= n, t)
  return top(user)

async def closed(user, core, n=0, t=3):
  return await until(core, lambda: len(dialogs(user)) <= n, t)

async def to_endpoints(user, core):
  """The browser shows the Endpoints subtab -> (its panel, its view), once the snapshot has the endpoints"""
  panel = await to_transfers(user, core)
  panel.show("endpoints")
  await until(core, lambda: panel.endpoints is not None and panel.endpoints.table.rows, 3)
  return panel, panel.endpoints

def rows_of(view):
  return {r["title"]: r for r in view.table.rows}

def choose(view, name):
  emit(view.table, "rowClick", [{}, rows_of(view)[name], 0])

def rclone_here(monkeypatch, answers, seen):
  """rclone on this machine, stood in for: its tests answer from answers (words, or an error), each records its
  environment and whether it ran on the main thread"""
  from slurp.transfer import rclone as RC
  monkeypatch.setattr(RC, "installed", lambda: True)
  monkeypatch.setattr(RC, "obscure", lambda value: "obscured")
  def test(env, p, write=False):
    seen.append({"main": threading.current_thread() is threading.main_thread(), "env": dict(env), "path": p, "write": write})
    answer = answers.pop(0) if answers else "lists 0 entries"
    if isinstance(answer, Exception):
      raise answer
    return answer + (", can be written" if write else "")
  monkeypatch.setattr(RC, "test", test)


class FakeGlobus:
  """Globus, as the transfer client answers"""
  def get_endpoint(self, cid):
    return {"display_name": "CSCS scratch", "entity_type": "GCSv5_mapped_collection", "owner_string": "site"}

  def endpoint_search(self, text, limit=20):
    found = [(SRC, "CSCS scratch"), ("22222222-2222-2222-2222-222222222222", "CSCS store")]
    return [{"id": cid, "display_name": name, "entity_type": "GCSv5_mapped_collection", "owner_string": "site"} for cid, name in found if text.lower() in name.lower()]

  def operation_ls(self, cid, path="/"):
    from slurp.transfer import globus as G
    if path.startswith("/nope"):
      raise G.GlobusError("failed", f"NotFound: {path}")
    return [{"name": "data", "type": "dir", "size": 1, "last_modified": "2026-11-18 10:00:00+00:00"}]


def globus_here(monkeypatch, code="the-code", token="the-refresh-token", client=True):
  """Globus stood in for: its client (once logged in), a login that takes that code and keeps that token"""
  from slurp.transfer import globus as G, secrets as S
  fake = FakeGlobus()
  if client:
    monkeypatch.setenv("SLURP_GLOBUS_CLIENT_ID", UUID)
  else:
    monkeypatch.delenv("SLURP_GLOBUS_CLIENT_ID", raising=False)
  def get():
    if not S.get(G.TOKEN):
      raise G.GlobusError("not set up", "log in to Globus")
    return fake
  def finish(self, pasted):
    if pasted != code:
      raise G.GlobusError("failed", "Globus did not take the code: invalid_grant")
    S.put(G.TOKEN, token)
  monkeypatch.setattr(G, "client", get)
  monkeypatch.setattr(G.Login, "finish", finish)
  return fake
