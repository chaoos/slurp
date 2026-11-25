"""Your login of a direct route, in a browser (the TUI's TransferLoginScreen and open_login): a terminal on the cluster
that runs rsync, which logs in to the other one (a password, a code); the connection stays open there.

NOT THERE YET (a stub with the signature the list, a transfer's view and the wizard call)."""

NOT_YET = "your login of a direct route is not there yet in the web UI: Establish connection in slurp's terminal"


async def log_in(view, transfer):
  """Your login of the transfer (its id, or the wizard's draft: a Transfer of the page's), in a terminal in a dialog
  -> whether it logged in. view: the BrowserView"""
  from .job_actions import tell
  tell(NOT_YET, "warning")
  return False
