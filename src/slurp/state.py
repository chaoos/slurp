"""Logging, settings shared by the modules, and the data of the tabs and subtabs"""

import itertools
import logging
import re
import sys
from dataclasses import dataclass, field

from .private import private_file


log = logging.getLogger("slurp")

TAIL_BYTES = 1024*1024 # files larger than this are shown from their end (more on request, in parts this size)
PROGRESS_TAIL_BYTES = 64*1024 # of a file, its end read for the progress (Options: progress_tail_kib) …
PROGRESS_TAIL_LINES = 30      # … of these, the last PROGRESS_TAIL_LINES * 20 lines (Options: progress_tail_lines)
PROGRESS_PACE_POINTS = 6      # the current pace: over the last so many progress values (Options: progress_pace_points)
# (what can be set: (key, default, smallest, largest, above this it gets slow))
PROGRESS_SETTINGS = {
  "progress_tail_kib": (PROGRESS_TAIL_BYTES // 1024, 4, 65536, 1024),
  "progress_tail_lines": (PROGRESS_TAIL_LINES * 20, 20, 200000, 5000),
  "progress_pace_points": (PROGRESS_PACE_POINTS, 2, 200, 50),
}
PROGRESS_PATTERN = re.compile(r"(?<!\d)(\d+)\s*/\s*(\d+)(?!\d)")
PROGRESS_PERCENT = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s?%") # M% (0 to 100, integer or not), where no n/N is
STEP_NAME = "slurp"  # job name of the steps that run commands on the nodes
OLD_STEP_NAMES = (STEP_NAME, "slurm_tui") # also of earlier versions
PRESETS = {
  "nvidia-smi": "nvidia-smi",
  "GPU csv":    "nvidia-smi --query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw --format=csv",
  "free":       "free -h",
  "top":        "top -bn1 | head -30",
  "uptime":     "uptime",
  "ps":         "ps -u $USER -o pid,pcpu,rss,etime,cmd",
}

# ---------------------------------------------------------------------------
# logging: never write to the terminal, collect warnings to show them in the UI

class Collector(logging.Handler):
  """The warnings, with the tab of the thread that logs each; tab_of() names that tab (cluster/remote.py sets it: it knows the
  connections, this module is below it). A warning about a tab logged outside its work (the heartbeat's thread, the
  TUI's loop) names it: log.warning(…, extra={"tab": destination})"""
  def __init__(self):
    super().__init__(logging.WARNING)
    self.messages = []
    self.tab_of = lambda: "Local"
  def emit(self, record):
    self.messages.append((getattr(record, "tab", None) or self.tab_of(), record.getMessage()))
  def drain(self):
    msgs, self.messages = self.messages, []
    return msgs

collector = Collector()

TAB_IDS = itertools.count(1)

@dataclass
class ClusterState:
  """A tab, as any frontend needs it: the local machine or an SSH destination, with its own connection, shell and job
  list. No view state: that is the frontend's (ViewState for the Textual app)."""
  name: str
  destination: str | None = None
  ssh: dict | None = None              # full SSH settings (sshsetup: user, host, port, jump, identities, options, name)
  pre_login: str = ""                  # a command run before every login, in the login's terminal (e.g. signing a key)
  pre_login_fallback: bool = False     # …only when a login without it fails (a key still valid is not signed anew)
  connection: object | None = None
  terminal: object | None = None       # the shell session of this tab (shown in the pane on the right while it is active)
  login_terminal: object | None = None # the ssh login (control master) of the connection
  jobs: dict = field(default_factory=dict)
  since: object | None = None          # finished-since time of the loaded list
  summary: str = ""                    # status line of the loaded list
  loaded: bool = False
  listed: bool = False                 # the list of the current load is shown, the files of its jobs are being read
  drive: object | None = None          # mounts.LocalDrive: the login directory as a drive on this machine
  places: list | None = None           # [(label, path)]: home, $SCRATCH, $PROJECT, … on the cluster (None: not looked up)
  loader: object | None = None         # worker loading the job list
  accounts: list | None = None         # Slurm accounts of the user (sacctmgr), None: not asked yet
  since_value: str = "1d"              # finished jobs listed: within this time (e.g. 1d, 3d12h, 2w, 1mo), "off": none
  scope: str = "me"                    # whose jobs are listed: "me", "all" (all accounts) or an account
  overview: dict = field(default_factory=dict) # what the overview loaded of its cluster (screens/overview.py)
  load_started: float = 0.0
  updated: object | None = None        # when the list was loaded
  attempts: int = 0                    # logins since the session was last ready
  ready_generation: int | None = None  # session generation the app has seen ready
  broken_at: float | None = None       # when the session broke (or the last reconnect started)
  categories: object | None = None     # categories.Store of its Slurm cluster (None: not read yet)
  slurm_cluster: str | None = None     # Slurm's name of the cluster (ClusterName; the categories are kept by it)
  from_cache: bool = False             # the job list is the one kept from an earlier load (jobcache.py), not loaded now
  scriptless: dict = field(default_factory=dict) # the user's queued jobs whose batch script is not here yet (jobs.scriptless)
  script_worker: object | None = None  # fetches those a view shows (one at a time)
  scripts_came: set = field(default_factory=set) # the jobs and arrays whose scripts came, not shown yet
  scripts_shown: float = 0.0           # when those that came were shown last (time.monotonic())
  slurm_found: bool = False            # squeue was found on the machine of the tab (it is not looked for again)
  no_slurm: bool = False               # the last load found no Slurm there: the job list says so
  pending_categories: list = field(default_factory=list) # changes to the categories made while the cluster could not
                                                         # be reached: [op, args...], written to it with the next load
  uid: int = field(default_factory=lambda: next(TAB_IDS), compare=False, repr=False) # names the tab for a frontend
                                                         # (its place in the list changes when another one closes)

@dataclass
class ViewState:
  """How the Textual app shows a tab: its subtabs, the job list's rows (marked, arrays collapsed or open), the login in
  the pane. Another frontend keeps its own; headless code never reads it."""
  views: list = field(default_factory=list) # the subtabs besides the job list
  current_view: str = "_default"       # mode shown ("_default": the job list, "overview": no subtab open, a view's mode)
  view_history: list = field(default_factory=list) # the modes shown, the last one most recently (closing goes back)
  opened: bool = False                 # shown once (the first time: the overview, or the job list with start_page jobs)
  jobs_open: bool = False              # the job list is open as a subtab (closed: the overview, when nothing else is open)
  pending_views: dict | None = None    # the subtabs of the last run, to open again when connected (ui/restore.py)
  restoring: bool = False              # (they are being opened)
  restore_target: dict | None = None   # (a placeholder clicked meanwhile: shown when it is open)
  marked: set = field(default_factory=set) # rows of the job list marked (m): job ids, "group|<array>" for an array
  expanded: set = field(default_factory=set) # collapsed array rows that are open ("array id|state")
  collapse_arrays: bool = True         # big arrays as one row in the job list (else every task)
  show_login: bool = False             # the login is shown in the pane (until it is done)

@dataclass
class ClusterSession(ClusterState):
  """A tab of the Textual app: its ClusterState and its ViewState (.view)"""
  view: ViewState = field(default_factory=ViewState)

@dataclass
class View:
  """A subtab of a tab: a job window, a file or directory, a shell. It is a Textual mode, with its own window stack."""
  id: int
  title: str
  kind: str                   # "job", "window" or "shell"
  key: str = ""               # identifies what it shows (e.g. the job), to show it again instead of opening it twice
  session: object | None = None # TerminalSession of a shell
  icon: str = ""              # the concept of its icon (resources/icons.py): shell, folder, file, script, …
  kept: dict | None = None    # what it shows, as kept for the next start (ui/restore.py)
  pending: bool = False       # a placeholder: kept from the last run, opened when its tab is connected

  @property
  def mode(self):
    return f"view-{self.id}"

def is_local_destination(destination):
  return destination.lower() in {"localhost", "127.0.0.1", "::1"}

_not_private = set() # the log files said to be readable by others (once each)

def setup_logging(logfile):
  why = None
  if logfile: # (only for the user: it has hostnames, commands, paths, job ids; also a file of an earlier run)
    try:
      why = private_file(logfile)
    except OSError: # (one that cannot be opened: FileHandler says so)
      pass
  for name in ("slurp", "asyncssh"): # asyncssh: the logger of links
    lg = logging.getLogger(name)
    lg.handlers.clear()
    lg.propagate = False
    lg.setLevel((logging.INFO if name == "asyncssh" else logging.DEBUG) if logfile else logging.WARNING)
    lg.addHandler(collector)
    if logfile:
      fh = logging.FileHandler(logfile)
      fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(funcName)s] %(message)s"))
      lg.addHandler(fh)
  if why and logfile not in _not_private: # (in the log, the app shows it; on stderr, before the app)
    _not_private.add(logfile)
    message = f"the log file {logfile} is not only for you ({why}): others may read the hostnames, commands, paths and job ids in it"
    print(f"slurp: {message}", file=sys.stderr)
    log.warning(message)
