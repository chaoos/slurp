"""Picking paths on an endpoint in a browser (the TUI's PickPathsScreen): a directory listing, marks, a pattern, New
folder….

NOT THERE YET (a stub with the signature the wizard calls)."""

NOT_YET = "picking paths is not there yet in the web UI: type the path"


async def pick_paths(view, endpoint, start, multi):
  """Paths of an endpoint (its data as the snapshot has it: endpoint_data), picked in a dialog that starts in the
  folder start; multi: several (the sources) -> [paths], None: cancelled. view: the BrowserView"""
  from .job_actions import tell
  tell(NOT_YET, "warning")
  return None
