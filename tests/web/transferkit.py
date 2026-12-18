"""Helpers of the transfers' web tests (test_transfers_tab.py, test_transfers_list.py, and those of a transfer's view,
the wizard and the endpoints): the fake core's tabs as ClusterState objects, the page's view and its Transfers panel,
waiting while the fake app goes on (core.pump(): fake_transfers.py)."""
import asyncio
import gc
import types


def connected():
  """A connection that is ready and answers (the dot of its tab: ●), with a home as a connection has one, and no error of
  its last login (the overview reads it)"""
  return types.SimpleNamespace(ready=True, state="ready", wanted=True, latency=0.012, identity="user@daint", responding=lambda: None, home="/users/me",
                               error="")

def with_tabs(core):
  """The fake core's three tabs as the app has them: Local (10), daint (11: connected), jureca (12: not connected)
  -> (local, daint, jureca)"""
  from slurp.state import ClusterState
  local, daint, jureca = ClusterState("Local"), ClusterState("daint", "daint"), ClusterState("jureca", "jureca")
  daint.connection = connected()
  return core.add_tab(10, local), core.add_tab(11, daint), core.add_tab(12, jureca)

async def until(core, cond, t=5):
  """Wait until cond(); each round a second of the fake app (what its manager's threads handed over, its tick, the
  snapshot)"""
  for _ in range(int(t / 0.05)):
    core.pump()
    if cond():
      return True
    await asyncio.sleep(0.05)
  core.pump()
  return cond()

def view_of(user):
  """The BrowserView of the user's page"""
  from slurp.web.view import BrowserView
  return next(o for o in gc.get_objects() if isinstance(o, BrowserView) and o.client is user.client)

async def to_transfers(user, core, sub=None):
  """The browser clicks the Transfers tab (sub: then that subtab: "list", "endpoints", a transfer's id) -> its panel"""
  view = view_of(user)
  view.tabs.set_value("transfers")
  if sub is not None:
    view.show_transfers(sub)
  await until(core, lambda: view.transfers_panel is not None and view.in_transfers, 2)
  return view.transfers_panel

def shown(element):
  """Shown: it and every element it is in"""
  while element is not None:
    if not element.visible:
      return False
    element = element.parent_slot.parent if element.parent_slot is not None else None
  return True

def texts(cell):
  return "".join(p["t"] for p in cell)

def labels(tabs):
  """The labels of a ui.tabs, in their order"""
  return [t.label for t in tabs.default_slot.children if hasattr(t, "label")]

def text_of(box):
  """The text of a row of labels (a note, a status line)"""
  return "".join(getattr(e, "text", "") or "" for e in box.default_slot.children)
