"""The transfer wizard in a browser (the TUI's TransferWizard): New transfer, and Edit… of one: source, destination,
options, the check and the route, the summary.

NOT THERE YET (a stub with the signature the list and a transfer's view call)."""

NOT_YET = "the transfer wizard is not there yet in the web UI: New transfer and Edit… are in slurp's terminal"


async def open_wizard(view, source_uid=None, editing=None):
  """The wizard, as a dialog of the page: a new transfer (source_uid: the tab its source starts on), or Edit… of the
  transfer with the id editing -> the id of the transfer added or saved (the caller opens its subtab), None: cancelled.
  view: the BrowserView"""
  from .job_actions import tell
  tell(NOT_YET, "warning")
  return None
