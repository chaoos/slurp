"""The endpoints' dialogs in a browser (the TUI's connect_endpoint, edit_endpoint and its forms, GlobusLoginScreen):
Connect of an endpoint that is no tab, New and Edit… of an S3, SMB, WebDAV or Globus endpoint, a tab's Globus link,
the Globus login.

NOT THERE YET (stubs with the signatures a transfer's view, the wizard and the Endpoints subtab call)."""

NOT_YET = "the endpoints' windows are not there yet in the web UI: they are in slurp's terminal (Transfers → Endpoints)"


def not_yet():
  from .job_actions import tell
  tell(NOT_YET, "warning")

async def connect_endpoint(view, eid, quiet=True):
  """Connect (Log in) of the endpoint with that id (no tab): its form while it is not set up, the Globus login while
  there is none, else a test; quiet: its result is said only when it is not connected. view: the BrowserView"""
  not_yet()

async def edit_endpoint(view, eid, kind):
  """New (eid None) or Edit… of an endpoint of that kind ("s3", "smb", "webdav", "globus"; "tab": a tab's Globus
  link), in its form"""
  not_yet()

async def globus_login(view, collections, why):
  """The Globus login, in a dialog: with the consent to these collections, why: said in it -> whether it logged in"""
  not_yet()
  return False
