"""The connection window of a tab in a browser (the TUI's ConnectionScreen without its links and drive, which are the
Links list: web/linklist.py; slurp/connview.py says what it shows): the state of the tab's SSH session and the course
of a (re)connect, who is logged in, what ssh makes of the destination, traffic, heartbeat, the ssh process and its TCP
connection, the login's last output, the events; SSH settings… (web/sshform.py), Links… (web/linklist.py), Check…,
Reconnect, Disconnect (web/tabs.py). Opened by a click on the header's words of the connection, and by the name of a
tab's row in the Endpoints.

A STUB of the foundation: part C of M5's stage 1 fills it (open_connection's signature stays)."""


async def open_connection(view, uid):
  """The connection window of the tab with that uid, in a dialog, until it is closed (a tab that is closed: said)"""
  from .tabs import GONE, not_there, tell
  row = view.rows.get(uid)
  if row is None:
    tell(GONE, "warning")
    return
  not_there(f"{row['name']}: the connection window of a tab")
