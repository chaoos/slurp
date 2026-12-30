"""What the app publishes reaches the pages that subscribed to it (web/hub.py): by tab and topic, or a topic of every
tab; in the page's client context; never a page that is gone; a failing page does not stop the others."""
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("nicegui")

from slurp.web import away  # noqa: E402
from slurp.web.hub import ANY, Hub  # noqa: E402


class Client:
  """A page's client, as the hub uses it"""
  def __init__(self):
    self.is_deleted = False
    self.has_socket_connection = True
    self.ends, self.connect, self.disconnect = [], [], []
    self.outbox = NS(messages=[])
    self.inside = 0
  def on_delete(self, fn):
    self.ends.append(fn)
  def on_connect(self, fn):
    self.connect.append(fn)
  def on_disconnect(self, fn):
    self.disconnect.append(fn)
  def there(self, there):
    """Its connection comes, or goes"""
    self.has_socket_connection = there
    for fn in self.connect if there else self.disconnect:
      fn()
  def delete(self):
    self.is_deleted = True
    for fn in self.ends:
      fn()
  def __enter__(self):
    self.inside += 1
  def __exit__(self, *exc):
    self.inside -= 1


def test_by_tab_and_topic(check):
  hub, a, b = Hub(), Client(), Client()
  got = []
  hub.subscribe(a, 7, "jobs", lambda data: got.append(("a7", data, a.inside)))
  hub.subscribe(b, 8, "jobs", lambda data: got.append(("b8", data)))
  hub.subscribe(b, ANY, "jobs", lambda uid, data: got.append(("b*", uid, data)), every_tab=True)
  hub.subscribe(a, ANY, "tabs", lambda data: got.append(("a-tabs", data)))
  hub.dispatch(7, "jobs", "x")
  check("a tab's topic: its subscribers (in their client's context), and those of every tab (with the tab)",
        got == [("a7", "x", 1), ("b*", 7, "x")], got)
  got.clear()
  hub.dispatch(ANY, "tabs", ["t"])
  check("a topic of every tab (the tabs): once to each of its subscribers", got == [("a-tabs", ["t"])], got)
  got.clear()
  hub.dispatch(9, "login", b"?")
  check("a topic nobody subscribed to: nothing", got == [], got)


def test_pages_that_are_gone(check):
  hub, a, b = Hub(), Client(), Client()
  got = []
  def broken(data):
    raise ValueError("a page's bug")
  hub.subscribe(a, 1, "jobs", broken)
  hub.subscribe(b, 1, "jobs", lambda data: got.append(("b", data)))
  hub.dispatch(1, "jobs", 1)
  check("a page whose subscriber fails does not stop the others", got == [("b", 1)], got)
  b.delete()
  hub.dispatch(1, "jobs", 2)
  check("a page that is gone: its subscriptions end with it", got == [("b", 1)] and hub.subscribers[(1, "jobs")] == [(a, broken)],
        (got, hub.subscribers))
  end = hub.subscribe(a, 1, "jobs", lambda data: got.append(("a", data)))
  end()
  hub.dispatch(1, "jobs", 3)
  check("…or when the page ends one", got == [("b", 1)], got)


def test_a_page_that_is_away(check):
  """…hears of the tab's jobs once, when it is back, all else at once"""
  hub, page, got = Hub(), Client(), []
  away.watch(page)
  hub.subscribe(page, 1, "jobs", lambda data: got.append(("list", data, page.inside > 0)))
  end = hub.subscribe(page, 1, "jobs", lambda data: got.append(("a view", data)))
  hub.subscribe(page, 1, "login", lambda data: got.append(("login", data)))
  page.there(False)
  hub.dispatch(1, "jobs", 1)
  hub.dispatch(1, "login", b"x")
  hub.dispatch(1, "jobs", 2)
  end()
  check("away: nothing of the jobs", got == [("login", b"x")], got)
  page.there(True)
  check("back: once, what came last, in its context; a view that was closed meanwhile not at all", got[1:] == [("list", 2, True)], got)
  hub.dispatch(1, "jobs", 3)
  check("…and then as they change", got[2:] == [("list", 3, True)], got)
  got.clear()
  hub.subscribe(page, None, "jobs", lambda uid, data: got.append((uid, data)), every_tab=True)
  page.there(False)
  for uid, data in ((1, 4), (2, 5), (1, 6)):
    hub.dispatch(uid, "jobs", data)
  page.there(True)
  check("one who hears of every tab: once of each", sorted(g for g in got if g[0] != "list") == [(1, 6), (2, 5)], got)
