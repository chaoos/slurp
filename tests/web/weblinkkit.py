"""Helpers of the links' web tests (test_links_header.py, and those of the setup, a link's window, the list and the
drive): the fake core's tabs, the page's view and its header control, the page as one that came through a web link,
waiting while the fake app goes on (core.pump(): fake_links.py)."""
from transferkit import until, view_of, with_tabs  # noqa: F401 (the same tabs: Local 10, daint 11 connected, jureca 12 not)


def control_of(user):
  """The header's control for links of the user's page (web/links.py: LinksControl)"""
  return view_of(user).links

def came_through(user, server, link):
  """The user's page as one that came through the web link (the holder's X-Slurp-Link)"""
  server.pages[user.client.id] = link.id if hasattr(link, "id") else link

async def opened(user, server, core):
  """The page open, the app's publishes reaching it -> its view"""
  core.server = server
  await user.open("/")
  return view_of(user)

def notes(user):
  """The notifications of the user's page (their messages)"""
  return list(user.notify.messages)
