"""The setup of a link in a browser (the TUI's LinkSetupScreen; slurp/linkview.py says what it shows): a shell or a
drive for the user's own terminal, or a web link (this slurp in a browser), with its relay and what that means, logins,
expiry, a password or a key, a drive read only; Create link makes it in the app (core.link_setup, core.link_create:
ui/webcore_links.py) and opens its window (web/linkwindow.py).

A STUB of the foundation: part B of M4 fills it (open_setup's signature stays)."""


async def open_setup(view, kind, uid=None, job=None, node=None):
  """The setup of a link, asked in a dialog: kind "shell" (of the tab uid; job, node: on that node of the running
  job), "drive" (of the tab uid) or "web" (this slurp; uid: the tab the page shows, None: none) -> the id of the link
  made (its window is open then), None: none made"""
  from .job_actions import tell
  tell({"shell": "a shell from your own terminal", "drive": "a drive for your own machine",
        "web": "a web link from the browser"}.get(kind, "that link") + " is not there yet: make it in slurp's terminal", "warning")
  return None
