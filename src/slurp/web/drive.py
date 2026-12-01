"""A tab's drive on the machine slurp runs on, in a browser (the TUI's DriveScreen and the drive section of its
connection window; slurp/linkview.py says what they show): Map a directory… (the directory of the cluster from the
tab's places or typed in, where it is mounted, read only; Mount here, Unmount; Make a link…: web/linksetup.py), and
the section of the links' dialog (its state, Mount…, Unmount, Remount, Force unmount).

A STUB of the foundation: part D of M4 fills it (the signatures stay)."""


async def open_drive(view, uid):
  """Map a directory… of the tab uid, in a dialog, until it is closed"""
  from .job_actions import tell
  tell("Map a directory… is not there yet: use it in slurp's terminal", "warning")

def drive_section(view, uid, box):
  """The drive of the tab uid in box (the links' dialog): its state and its buttons -> a function that draws it
  again (at each new snapshot, each second while it is shown)"""
  return lambda: None
