"""The SSH form in a browser (the TUI's AddClusterScreen, SiteClusterScreen and SshCheckScreen; slurp/sshform.py says
what they show): a new tab (Add) or a tab's SSH settings (Save), with From a site (the chooser of the site packs'
clusters), the full settings, Browse… for an identity file on the machine slurp runs on, Run before login, what
applies (~/.ssh/config, ssh -G), and Test: the check of the connection in a terminal of this page.

A STUB of the foundation: part A of M5's stage 1 fills it (the signatures stay)."""


async def new_tab(view):
  """The form of a new tab, in a dialog, until it is closed -> the new tab's uid (Add: core.tab_add), None: cancelled"""
  from .tabs import not_there
  not_there("the form of a new SSH connection")
  return None

async def edit_settings(view, uid):
  """The SSH settings of the tab with that uid, in the form, until it is closed -> whether they were saved (Save:
  core.tab_save with the mark the form opened with)"""
  from .tabs import GONE, not_there, tell
  row = view.rows.get(uid)
  if row is None:
    tell(GONE, "warning")
    return False
  not_there(f"{row['name']}: the SSH settings of a tab")
  return False

async def choose_site(view, clusters, chosen=None):
  """The chooser of a site's cluster (clusters: core.ssh_form's "sites"; chosen: the id of the one chosen before), in
  a dialog -> its id, None: cancelled"""
  from .tabs import not_there
  not_there("the chooser of a site's cluster")
  return None

async def browse(view, field):
  """Browse…: an identity file of the machine slurp runs on to choose (names only: core.ssh_browse), for the identity
  files' field as typed -> the field's new text (core.ssh_browse_chosen), None: cancelled"""
  from .tabs import not_there
  not_there("Browse…")
  return None

async def open_check(view, check):
  """The check of a connection (check: core.ssh_check's or core.tab_check's {"what", "title", "argv"}) in a terminal
  of this page, in a dialog that only its buttons close (Again, Close), until it is closed"""
  from .tabs import not_there
  not_there(check["title"])
