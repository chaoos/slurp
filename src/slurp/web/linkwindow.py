"""A link's window in a browser (the TUI's LinkScreen, ExtendScreen, WebEndingScreen and HelperSetupScreen;
slurp/linkview.py says what they show): its state, the commands for the user's own machine with Copy, the slurp
helper (Open on my computer, Copy helper link, Set up the helper…), New password, Extend lifetime…, Revoke; the
warning before a web link ends. Its password and the token of its URL are dots: Copy (web/links.py: copy) hands
them to the clipboard.

A STUB of the foundation: part C of M4 fills it (the signatures stay)."""


async def open_link(view, link_id):
  """The window of the link with that id, in a dialog, until it is closed (one that is gone: said)"""
  from .job_actions import tell
  from .links import GONE, find
  link = find(view, link_id)
  tell(GONE if link is None else f"the window of link {link.id} ({link.kind} · {link.title}) is not there yet: see it in slurp's terminal",
       "warning")

async def extend(view, link_id):
  """Extend lifetime…: how much longer, asked in a dialog, then the link is extended -> whether it was"""
  from .job_actions import tell
  tell("Extend lifetime… is not there yet: extend the link in slurp's terminal", "warning")
  return False

async def warn_ending(view, link_id, what, left):
  """The web link the page came through ends in a few minutes (what "expiry": it can be extended; "relay": its relay
  ends its tunnel, nothing to extend): the warning's dialog (web/links.py calls it once per end)"""
  from .cancel import notify
  from .. import linkview as LV
  from .links import find
  link = find(view, link_id)
  if link is not None:
    texts = LV.ending_texts(link, what, left)
    notify(texts["text"], "warning", texts["title"], 30)

async def helper_setup(view):
  """Set up the helper…: how, for Windows and Linux, the setup command to copy, the setup file to download"""
  from .job_actions import tell
  tell("the helper's setup is not there yet: see it in slurp's terminal", "warning")
