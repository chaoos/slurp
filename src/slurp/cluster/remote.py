"""Running commands and reading files: locally or on the cluster of a tab, over its SSH session, in workers"""

import collections
import contextlib
import errno
import functools
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime



from ..state import collector, log
from .workers import Scheduler

ssh_connection = None # RemoteSSH of the active tab, None: the local machine

# ---------------------------------------------------------------------------
# running commands, locally or on the cluster of a tab

SLURM_ENV = {"SLURM_TIME_FORMAT": "standard"}
QUERY_ENV = SLURM_ENV | {"SLURM_BITSTR_LEN": "0"} # (squeue, sacct: the tasks of an array in full, 123_[1,3,5,…], not cut after 64
                                                  # characters; not for sbatch: the job would inherit it)

AT_ONCE = 20 # commands of one request that run at the same time: each is a process on the login node and waits for its
             # turn to write its result (200 at once took 6 s, 800 had not ended after 80 s)

class Cancelled(BaseException):
  """The user aborted the work of a worker (a BaseException, so that `except Exception` on the way lets it pass)"""

_thread = threading.local() # per worker thread: the connection it works with (conn) and its abort event (cancel)

def conn():
  """Connection of the cluster the running code works for: the one its worker was started with, else the active tab's"""
  return _thread.conn if hasattr(_thread, "conn") else ssh_connection

def tab_name():
  """Name of the tab the running code works for (shown as the title of its notifications)"""
  c = conn()
  return c.destination if c is not None else "Local"

def warning_tab():
  """The tab a warning logged now is about: the work's; None on the web UI's loop outside a worker (its pages show
  any tab: not the one the TUI shows)"""
  if not hasattr(_thread, "conn") and threading.get_ident() in ui_threads:
    return None
  return tab_name()

collector.tab_of = warning_tab # (the warnings collected for the UI are titled with their tab)

def check_cancelled():
  event = getattr(_thread, "cancel", None)
  if event is not None and event.is_set():
    raise Cancelled()

CURRENT = object() # start_worker(connection=CURRENT): the connection of the receiver's tab, or of the active one (Scheduler.connection)

# The receiver of a worker is a Scheduler (cluster/workers.py), or a frontend's object that an adapter makes one of:
# register_scheduler(type, make) (ui/workers.py: a Textual widget or app). This module knows no frontend.
_adapters = []

def register_scheduler(kind, make):
  """Receivers of this type (isinstance) get the scheduler make(receiver)"""
  _adapters.append((kind, make))

def scheduler_of(target):
  if isinstance(target, Scheduler):
    return target
  for kind, make in _adapters:
    if isinstance(target, kind):
      return make(target)
  raise TypeError(f"no scheduler for {type(target).__name__} (register_scheduler)")

def start_worker(target, fn, group, exclusive=True, connection=CURRENT, name=""):
  """Run fn() in a thread worker of target (a Scheduler, or a receiver with an adapter, e.g. a Textual widget). The
  worker keeps the connection of the target's tab (or the given one), so switching tabs does not redirect its
  commands, nor those of the worker that comes after it; worker.abort stops the command it is waiting for; an error
  is logged and shown instead of ending the app."""
  sched = scheduler_of(target)
  bound = sched.connection(ssh_connection) if connection is CURRENT else connection
  abort = threading.Event()
  if exclusive:
    sched.cancel_group(group)
  def body():
    _thread.conn, _thread.cancel = bound, abort
    try:
      return fn()
    except Cancelled:
      return None
    except Exception as e:
      log.exception(f"{name or group} failed")
      if not abort.is_set():
        tab, message = tab_name(), f"{name or group} failed: {e}"
        sched.call_soon(lambda: sched.notify_error(tab, message))
      return None
    finally:
      del _thread.conn, _thread.cancel
  worker = sched.submit(body, group, exclusive, name or group)
  if worker is not None: # (None: the receiver's app has ended, nothing started)
    worker.abort = abort
  return worker

def run_with(connection, fn, abort=None):
  """fn() on this thread with a tab's connection, as a worker started with it runs it: for a thread that is no
  worker's (asyncio.to_thread's: a download's parts); abort: an event that stops the command it waits for (Cancelled)"""
  _thread.conn, _thread.cancel = connection, abort or threading.Event()
  try:
    return fn()
  finally:
    del _thread.conn, _thread.cancel

def in_background(target, work, done, group="io", name="", connection=CURRENT):
  """Run work() in a worker (remote file access and commands never run on the UI thread), then done(result) on the
  UI thread, if target is still there; result is None if work() failed (the error is shown)"""
  sched = scheduler_of(target)
  def body():
    try:
      result = work()
    except Exception as e:
      log.exception(f"{name or group} failed")
      tab, message = tab_name(), f"{name or group} failed: {e}"
      sched.call_soon(lambda: sched.notify_error(tab, message))
      result = None
    tab = tab_name()
    def show():
      try:
        done(result)
      except Exception as e: # showing a result must not end the app
        log.exception(f"showing the result of {name or group} failed")
        sched.notify_error(tab, f"showing {name or group} failed: {e}")
    sched.deliver(show)
  return start_worker(sched, body, group, exclusive=False, connection=connection, name=name)

def cluster_work(group, exclusive=True):
  """Decorator for methods that run as start_worker() workers, like @work(thread=True)"""
  def deco(method):
    @functools.wraps(method)
    def start(self, *args, **kwargs):
      return start_worker(self, lambda: method(self, *args, **kwargs), group, exclusive, name=method.__name__)
    return start
  return deco

def run_local(cmd, timeout=60, env=None, cwd=None, text=True):
  """subprocess.run with capture_output that the abort of the worker stops"""
  proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=text,
                          errors="replace" if text else None, env=env, cwd=cwd or None)
  deadline = time.monotonic() + timeout
  while True:
    try:
      out, err = proc.communicate(timeout=0.2)
      return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
    except subprocess.TimeoutExpired:
      expired = time.monotonic() > deadline
      try:
        check_cancelled()
      except Cancelled:
        stop_local(proc)
        raise
      if expired:
        stop_local(proc)
        raise subprocess.TimeoutExpired(cmd, timeout)

def stop_local(proc):
  """End a command run_local started: TERM first (a script ends what it started: cluster/storage.py's STOP_CHILDREN),
  then KILL"""
  proc.terminate()
  try:
    proc.communicate(timeout=2)
  except subprocess.TimeoutExpired:
    proc.kill()
    proc.communicate()

def run_cmd(cmd, timeout=60, env=None, cwd=None, text=True, retry=True):
  """Run a command on the cluster of the current tab (worker) and return the CompletedProcess. retry=False for
  commands that must not run twice (sbatch, scancel): they are not sent again after a reconnect."""
  c = conn()
  if c is not None:
    return c.run(cmd, timeout=timeout, quiet=True, env=env, cwd=cwd, text=text, retry=retry)
  try:
    return run_local(cmd, timeout, os.environ | (env or {}), cwd, text)
  except (OSError, subprocess.TimeoutExpired) as e:
    return subprocess.CompletedProcess(cmd, 255, "" if text else b"", str(e) if text else str(e).encode())

def brief(cmd):
  """A command for a message: its first words (an argument may list thousands of ids)"""
  text = shlex.join(map(str, cmd[:3]))
  return text if len(text) <= 200 else text[:200] + "…"

def run(cmd, timeout=60, quiet=False):
  """Run a command, return its stdout ('' on failure, with a warning unless quiet)"""
  log.debug(f"running command: {shlex.join(cmd)}")
  res = run_cmd(cmd, timeout, QUERY_ENV)
  if res.returncode != 0 and not quiet:
    log.warning(f"{brief(cmd)} ... failed: {(res.stderr or '').strip()[:300]}")
  return res.stdout or ""

def run_many(cmds, timeout=60, text=True):
  """Run several commands; on a remote cluster all of them in a single round trip. CompletedProcess list."""
  for cmd in cmds:
    log.debug(f"running command: {shlex.join(cmd)}")
  c = conn()
  if c is not None:
    return c.run_many([(cmd, QUERY_ENV, None) for cmd in cmds], timeout=timeout, quiet=True, text=text)
  return [run_cmd(cmd, timeout, QUERY_ENV, text=text) for cmd in cmds]

class RemoteDirEntry:
  """Small os.DirEntry-compatible record returned by remote scandir."""
  def __init__(self, directory, info):
    self.name = info["name"]
    self.path = os.path.join(directory, self.name)
    self.info = info
  def is_file(self, follow_symlinks=True):
    return self.info["isfile"]
  def is_dir(self, follow_symlinks=True):
    return self.info["isdir"]
  def is_symlink(self):
    return self.info.get("link", False)
  def stat(self, follow_symlinks=True):
    return type("Stat", (), {"st_size": self.info["size"], "st_mtime": self.info["mtime"]})()

class RemoteScandir(list):
  def __enter__(self): return self
  def __exit__(self, *exc): return False

ui_thread_remote_calls = [] # remote commands run on the UI thread (they block it): must stay empty
ui_threads = set() # threads of other UI loops (the web UI's, NiceGUI: a command there would hold every browser)

# stderr of the ssh process is the terminal of the login pane, which becomes its controlling terminal (/dev/tty, where
# ssh asks for passwords); stdin and stdout are the command channel of the app
CTTY_STDERR = "import fcntl, os, sys, termios; fcntl.ioctl(2, termios.TIOCSCTTY, 0); os.execvp(sys.argv[1], sys.argv[1:])"
# A command before the login (e.g. one that signs a key): it runs in the login's terminal, with it as its input and
# output (the user can answer it: a password, a one-time code), Ctrl-C is its own; when it ends, the login as above
# (the command before the login, in the login's terminal; what it exports (eval $(ssh-agent): SSH_AUTH_SOCK, …) is in
# the environment of the login: its shell writes its environment to a private file when it ends, not to a pipe, which
# an agent it starts would keep open)
PRE_LOGIN = (
  "import fcntl, os, signal, subprocess, sys, tempfile, termios\n"
  "fcntl.ioctl(2, termios.TIOCSCTTY, 0)\n"
  "say = lambda text: os.write(2, text.replace('\\n', '\\r\\n').encode())\n"
  "say('\\n$ ' + sys.argv[1] + '    (run before the login)\\n')\n"
  "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
  "fd, path = tempfile.mkstemp(prefix='slurp-env-')\n"
  "os.close(fd)\n"
  "script = 'trap \\'env -0 > \"$SLURP_PRE_LOGIN_ENV\"\\' EXIT\\n' + sys.argv[1]\n"
  "try:\n"
  "  code = subprocess.run(['/bin/sh', '-c', script], stdin=2, stdout=2, stderr=2, env=dict(os.environ, SLURP_PRE_LOGIN_ENV=path),\n"
  "                        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL)).returncode\n"
  "except OSError as e:\n"
  "  code = str(e)\n"
  "try:\n"
  "  with open(path, 'rb') as f:\n"
  "    data = f.read()\n"
  "finally:\n"
  "  os.unlink(path)\n"
  "env = dict(os.environ)\n"
  "for item in data.split(b'\\0'):\n"
  "  key, eq, value = item.partition(b'=')\n"
  "  key = key.decode(errors='replace')\n"
  "  if eq and key not in ('_', 'SHLVL', 'PWD', 'OLDPWD', 'SLURP_PRE_LOGIN_ENV'):\n"
  "    env[key] = os.fsdecode(value)\n"
  "changed = sorted(k for k in env if os.environ.get(k) != env[k])\n"
  "said = ('; it set ' + ', '.join(changed) + ' for the login') if changed else ''\n"
  "say(f'\\n[the command before the login ended' + ('' if code == 0 else f' with {code}') + said + '; the SSH login follows]\\n\\n')\n"
  "signal.signal(signal.SIGINT, signal.SIG_DFL)\n"
  "os.execvpe(sys.argv[2], sys.argv[2:], env)\n")
PING_INTERVAL = 15 # seconds without an answer from the cluster before a heartbeat is sent
PING_SLOW = 5      # seconds without an answer to the heartbeat: shown as not responding
PING_DEAD = 60     # seconds without an answer to the heartbeat, nor any other: the session is given up and reconnected

NO_ROOM = "no room left in /tmp (or TMPDIR) on the login node"
NO_PROCESS = "the login node could start no more processes"
NOT_THERE = { # why a path cannot be looked at: nothing is there. (One may not enter its folder, or its disk gives no answer: it may well be there)
  errno.ENOENT: "No such file or directory", errno.ENOTDIR: "Not a directory", errno.ELOOP: "Too many levels of symbolic links",
  errno.ENAMETOOLONG: "File name too long"}
OS_ERROR = re.compile(r" \(os error \d+\)$", re.M) # what stat of Ubuntu 26.04 (uutils 0.8.0, in Rust) says after such words; its update, 0.10.0, does not

# In the session's shell: one result at a time to slurp. $1: the command, $2: its exit code, $3: said if there was no room for what
# it printed: many a program (squeue) ends as if it were all there. From where the command wrote it: a copy was cut short where that
# disk was almost full, and the results after it were read as its rest. No more of it than counted: what the command left running may
# write there still. Nothing of one that nobody waits for any more (abandon). Whoever gets the file "turn" is the one: a file that is
# renamed needs no room and no inode, which a full disk has not. It is a new one each time if it can be (what cleans /tmp takes old ones).
# None comes any more once the session's shell has ended, also if it could not remove the folder
OUT = f"""out() {{
n=$(wc -c 2>/dev/null <"$d/$1.o") m=$(wc -c 2>/dev/null <"$d/$1.e") r=$2 s=$3
[ "$n" ] && [ "$m" ] || [ "$s" ] || r=255 s='{NO_PROCESS}'
""" + """until mv "$d/turn" "$d/$1.l" 2>/dev/null; do [ -d "$d" ] && kill -0 $$ 2>/dev/null || exit 1; sleep 0.01; done
if [ -e "$d/$1.no" ]; then n=0 m=0 s=; elif [ "$s" ]; then n=0 m=${#s}; fi
printf '%s %s %s %s %s\\n%s' TOKEN "$1" $r $n $m "$s"
[ $n = 0 ] || head -c $n "$d/$1.o"
[ "$s" ] || [ $m = 0 ] || head -c $m "$d/$1.e"
{ printf '' >"$d/turn"; } 2>/dev/null || mv "$d/$1.l" "$d/turn"
rm -f "$d/$1.o" "$d/$1.e" "$d/$1.no" "$d/$1.l"
}
"""

class RemoteSSH:
  """The SSH session of a tab. One ssh process is the login (its prompts appear in the terminal pane) and then the
  command channel of the app: it runs /bin/sh on the cluster, which runs every command of the app in the
  background (any number at a time) and writes the results back framed by a random token. A command costs a round
  trip in the open session; no ssh process is started for it. The process is also the OpenSSH control master, so
  interactive shells (Shell, node shells, GDB) open as channels of the same connection, without a new login.
  A heartbeat notices a session that stops answering; the app then reconnects it."""
  def __init__(self, destination, ssh_options=(), pre_login="", pre_login_fallback=False):
    self.destination = destination
    self.ssh_options = list(ssh_options) # (a tab's full SSH settings: -l, -p, -J, -i, -o … before the destination)
    self.pre_login = pre_login           # a command run before every login, in the login's terminal (e.g. signing a key)
    self.pre_login_fallback = pre_login_fallback # (only when a login without it fails: a key still valid is not signed anew)
    self.pre_login_due = False           # (fallback: the login without it failed: the next one runs it)
    self.retry_now = False               # (that failed: the app logs in again at once, with the command)
    self.plain_attempt = False           # (the current login is the one without the command)
    self.socket_dir = tempfile.mkdtemp(prefix=f"slurp-{os.getuid()}-")
    os.chmod(self.socket_dir, 0o700)
    self.control_path = os.path.join(self.socket_dir, "control")
    self.proc = None             # the ssh process of the current session
    self.state = "new"           # new, connecting, ready, broken, closed
    self.generation = 0          # sessions started so far
    self.user, self.groups, self.home = "", [], ""
    self.error = ""              # why the last session ended
    self.connecting_since = 0.0
    self.last_answer = 0.0       # time.monotonic() when something came from the cluster (a long result: some of it)
    self.carried = 0.0           # seconds in which results were on their way, of all that are there (carried_so_far)
    self.carries = None          # since when one is
    self.ping_sent = None        # time.monotonic() of the heartbeat waiting for its answer
    self.latency = None          # seconds of the last heartbeat
    self.wanted = True           # reconnect when the session breaks (False after the user closed the login)
    self.lock = threading.Lock()       # state and pending results
    self.write_lock = threading.Lock() # the input of the session
    self.pending = {}            # command id -> {"event", "result" or "error"}
    self.next_id = 0
    self.token = ""
    # diagnostics (the connection window)
    self.events = collections.deque(maxlen=200) # (datetime, text)
    self.hostname = ""           # of the login node
    self.bytes_sent = self.bytes_received = 0 # in the command channel, all sessions
    self.commands = 0            # sent, all sessions
    self.started_at = self.ready_at = None # datetime of the start / the login of the current session
    self.exit_code = None        # of the ssh process of the last session that ended
    self.latencies = collections.deque(maxlen=50) # heartbeat round trips, seconds
    self.argv = []
    self.heartbeat_thread = None

  def event(self, text):
    self.events.append((datetime.now(), text))
    log.debug(f"{self.destination}: {text}")

  @property
  def ready(self):
    return self.state == "ready"

  @property
  def master(self):
    return self.proc

  @property
  def identity(self):
    return f"{self.user}@{self.destination}" if self.user else self.destination

  @property
  def connected(self):
    return self.ready

  def responding(self):
    """Seconds the heartbeat waits for its answer, or for any after it (what was sent before it may be long); None: it is not waiting"""
    sent = self.ping_sent
    return None if sent is None else time.monotonic() - max(sent, self.last_answer)

  # ---- the session
  def spawn(self, tty):
    """Start the ssh process (called by the TerminalSession of the login with its terminal)"""
    with self.lock:
      self.generation += 1
      generation, self.token = self.generation, os.urandom(8).hex()
      self.state, self.error, self.connecting_since = "connecting", "", time.monotonic()
      self.ping_sent, self.started_at, self.ready_at, self.exit_code = None, datetime.now(), None, None
      replaced, self.pending = self.pending, {}
    for entry in replaced.values(): # waiting for a session that was replaced: sent again in the new one
      entry["error"] = "the session was replaced"
      entry["event"].set()
    if not os.path.isdir(self.socket_dir): # closed before
      self.socket_dir = tempfile.mkdtemp(prefix=f"slurp-{os.getuid()}-")
      self.control_path = os.path.join(self.socket_dir, "control")
    try:
      os.unlink(self.control_path) # left by a broken session: ssh -M would not listen on it
    except OSError:
      pass
    if self.heartbeat_thread is None or not self.heartbeat_thread.is_alive():
      self.heartbeat_thread = threading.Thread(target=self.heartbeat, daemon=True, name=f"heartbeat {self.destination}")
      self.heartbeat_thread.start()
    # (the command before the login: before every login, or only after a login without it failed; that one asks
    # nothing (BatchMode): it fails at once where it would need the command)
    run_before = bool(self.pre_login) and (not self.pre_login_fallback or self.pre_login_due)
    self.plain_attempt = bool(self.pre_login) and not run_before
    self.retry_now = False
    batch = ["-o", "BatchMode=yes"] if self.plain_attempt else []
    argv = self.argv = ["ssh", "-M", "-S", self.control_path, "-o", "ControlMaster=yes", "-o", "ControlPersist=no",
                        "-T", "-x", "-a", *batch, *self.ssh_options, self.destination, "exec /bin/sh"]
    self.event(f"session {generation}: connecting" + (f" (first: {self.pre_login})" if run_before else
                                                      " (without the command before the login first)" if self.plain_attempt else ""))
    launcher = [sys.executable, "-c", PRE_LOGIN, self.pre_login] if run_before else [sys.executable, "-c", CTTY_STDERR]
    proc = subprocess.Popen([*launcher, *argv], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=tty, start_new_session=True, env=os.environ | {"TERM": "xterm-256color"})
    self.proc = proc
    # the shell keeps the results in a temporary directory; without it the shell has ended: so does what still waited for a command (it is
    # renamed first, to what nobody can guess: rm leaves a directory in which such a one has just written something). A signal ended the
    # shell before the first command of its EXIT trap (dash, bash), or in the middle of it: the directory goes first now, whatever comes
    setup = ('d=$(mktemp -d "${TMPDIR:-/tmp}/slurp.XXXXXX") || exit 1\n'
             f"gone() {{ trap '' HUP INT TERM PIPE; mv \"$d\" \"$d.{self.token}\" 2>/dev/null; rm -rf \"$d\" \"$d.{self.token}\"; }}\n"
             "trap gone EXIT\n"
             "trap 'gone; exit 1' HUP INT TERM PIPE\n"
             "printf '' >\"$d/turn\" || exit 1\n"
             + OUT.replace("TOKEN", self.token) +
             f"printf '\\n%s ready\\n%s\\n%s\\n%s\\n%s\\n' {self.token} \"$(id -un)\" \"$(id -Gn)\" \"$HOME\" \"$(hostname)\"\n")
    try:
      proc.stdin.write(setup.encode())
      proc.stdin.flush()
    except OSError:
      pass
    threading.Thread(target=self.reader, args=(proc, generation, self.token), daemon=True,
                     name=f"session {self.destination}").start()
    return proc

  def reader(self, proc, generation, token):
    """Thread: wait for the shell (what the login scripts print before is dropped), then hand out the results"""
    fd, buf, tok = proc.stdout.fileno(), bytearray(), token.encode() # (it grows in place: bytes would be copied whole with every chunk of a big result)
    def more():
      chunk = os.read(fd, 1 << 16)
      if not chunk:
        raise EOFError("the session ended")
      self.bytes_received += len(chunk)
      self.last_answer = time.monotonic()
      buf.extend(chunk)
    def take(n):
      data = bytes(buf[:n])
      del buf[:n]
      return data
    def line():
      while b"\n" not in buf:
        more()
      head = take(buf.index(b"\n") + 1)
      return head[:-1]
    def exact(n):
      """A result; one within which the next one begins was cut short there (a process that could not be started, say)"""
      looked = 0
      while True:
        if 0 <= buf.find(tok, looked) < n:
          raise ValueError("unexpected output in the session: a result was cut short on the way")
        if len(buf) >= n:
          return take(n)
        looked = max(0, len(buf) - len(tok))
        more()
    error = "the session ended"
    try:
      marker = f"\n{token} ready\n".encode()
      while marker not in buf:
        if len(buf) > 1 << 20:
          del buf[:-len(marker)]
        more()
      del buf[:buf.index(marker) + len(marker)]
      user, groups, home, hostname = (line().decode(errors="replace").strip() for _ in range(4))
      with self.lock:
        if generation != self.generation or self.state == "closed":
          return
        self.user, self.groups, self.home, self.hostname = user, groups.split(), home, hostname
        self.state, self.last_answer, self.ready_at = "ready", time.monotonic(), datetime.now()
        self.pre_login_due = False # (logged in: the next login tries without the command first again)
      self.event(f"session {generation}: connected as {user} on {hostname} "
                 f"after {time.monotonic() - self.connecting_since:.1f} s")
      while True:
        head = line().split()
        if len(head) != 5 or head[0] != tok:
          raise ValueError(f"unexpected output in the session: {b' '.join(head)[:100]!r}")
        cid, code, nout, nerr = map(int, head[1:])
        self.carries = time.monotonic()
        try:
          out, err = exact(nout), exact(nerr)
        finally:
          self.carried, self.carries = self.carried_so_far(), None
        with self.lock:
          entry = self.pending.pop(cid, None)
        if entry is not None:
          entry["result"] = (code, out, err)
          entry["event"].set()
    except (EOFError, OSError, ValueError) as e:
      error = str(e)
    finally:
      with self.lock:
        current = generation == self.generation
        if current:
          if self.state != "closed":
            self.state = "broken"
          self.error = (self.error or error or "the session ended") if self.state == "broken" else ""
          failed, self.pending = self.pending, {}
          if self.state == "broken" and self.ready_at is None and self.plain_attempt: # (it needs the command)
            self.pre_login_due = self.retry_now = True
        else:
          failed = {}
      for entry in failed.values():
        entry["error"] = f"connection to {self.destination} lost: {error}"
        entry["event"].set()
      if current:
        if isinstance(error, str) and error.startswith("unexpected output"):
          try:
            proc.kill()
          except OSError:
            pass
        try:
          self.exit_code = proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
          proc.kill()
          self.exit_code = proc.wait()
        if self.state != "closed":
          self.event(f"session {generation} ended: {self.error} (ssh exit code {self.exit_code})")
      else:
        try:
          code = proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
          proc.kill()
          code = proc.wait()
        self.event(f"session {generation} ended: replaced by session {self.generation} (ssh exit code {code})")

  def send(self, text):
    data = text.encode()
    if not self.write_lock.acquire(timeout=PING_DEAD): # (what is written before it waits for a line that is dead)
      raise TimeoutError(f"nothing can be sent to {self.destination}")
    try:
      self.proc.stdin.write(data)
      self.proc.stdin.flush()
      self.bytes_sent += len(data)
    finally:
      self.write_lock.release()

  def wrap(self, cid, argv, env=None, cwd=None, stdin=None):
    """Shell code that runs a command in the background and writes its result as one frame. stdin: its input, a text (it has
    none else), as a here-document: when the connection ends in the middle of it the command gets what has arrived, so it
    has to see that it is not all; such a command knows the session's folder ($d), for one that is longer (write_text)"""
    f, end = f'"$d/{cid}', f"{self.token}.{cid}"
    parts = [f"cd {shlex.quote(cwd)} || exit 125"] if cwd else []
    parts += ["export d"] if stdin is not None else []
    parts += [f"export {k}={shlex.quote(str(v))}" for k, v in (env or {}).items()]
    parts.append(f"exec sh -c 'echo $$ >\"$0\"; exec \"$@\"' {f}.pid\" " + shlex.join(map(str, argv)))
    given = "/dev/null" if stdin is None else f"<'{end}'"
    done = "" if stdin is None else "[ $r = 0 ] || " # (such a one prints nothing: it has done what it should, room or not)
    return (f"{{ ( {'; '.join(parts)} ) >{f}.o\" 2>{f}.e\" <{given}; r=$?; s=; {done}{{ echo >{f}.t\"; }} 2>/dev/null || r=255 s='{NO_ROOM}'; "
            f"rm -f {f}.pid\" {f}.t\"; out {cid} $r \"$s\"; }} &\n"
            + ("" if stdin is None else f"{stdin}\n{end}\n"))

  def carried_so_far(self):
    """Seconds in which results were on their way: no command's time limit counts them, whether it is its own that comes or one before it (they
    share one line). Of one that comes now, until the last of it that is there: a line that dies in the middle of it is given up as any other"""
    since = self.carries
    return self.carried + (0 if since is None else max(self.last_answer - since, 0))

  def request(self, requests, timeout=60, retry=True, partial=False):
    """[(argv, env, cwd)], or with its input as the fourth (wrap) -> [(exit code, stdout bytes, stderr bytes)], sent in one
    go; of many, at most AT_ONCE run at a time (the next ones are sent as those end). Waits for the session while it
    (re)connects; with retry, commands lost with a broken session are sent again after the reconnect (only for commands
    that may run twice). Raises TimeoutError (partial: None instead for each command that did not answer in time),
    EOFError (session lost) or Cancelled (worker aborted)."""
    if threading.current_thread() is threading.main_thread() or threading.get_ident() in ui_threads:
      ui_thread_remote_calls.append(requests[0][0])
      log.warning(f"remote command on the UI thread (blocks it): {shlex.join(map(str, requests[0][0][:4]))}")
    wait_until = time.monotonic() + max(timeout, 300) # for a reconnect (it may need a password)
    while not self.ready:
      check_cancelled()
      if self.state == "closed":
        raise EOFError(f"the connection to {self.destination} is closed")
      if time.monotonic() > wait_until:
        raise TimeoutError(f"not connected to {self.destination}")
      time.sleep(0.1)
    end, carried = time.monotonic() + timeout, self.carried_so_far()
    def left():
      return end + self.carried_so_far() - carried - time.monotonic()
    entries = []
    with self.lock:
      for _ in requests:
        cid, self.next_id = self.next_id, self.next_id + 1
        entries.append((cid, {"event": threading.Event()}))
        self.pending[cid] = entries[-1][1]
      self.commands += len(requests)
    log.debug(f"round trip with {len(requests)} command(s): {shlex.join(map(str, requests[0][0][:4]))} ...")
    sent = 0
    try:
      while True:
        running = [entry for _, entry in entries[:sent] if not entry["event"].is_set()]
        if any("error" in entry for _, entry in entries): # (the session ended: below)
          break
        if sent < len(entries) and len(running) <= AT_ONCE // 2:
          n = AT_ONCE - len(running)
          script = "jobs >/dev/null 2>&1\n" # (dash, the sh of Debian and Ubuntu, keeps each command that has ended as a process until it is asked)
          script += "".join(self.wrap(cid, *r) for (cid, _), r in zip(entries[sent:sent + n], requests[sent:sent + n]))
          try:
            self.send(script)
          except TimeoutError: # (an OSError too)
            raise
          except (OSError, ValueError): # the session broke before: nothing of these ran, wait for the reconnect and send again
            if not retry and (sent or any(r[3:] for r in requests)): # (or it broke while an input was sent: some of it may have been)
              raise EOFError(f"connection to {self.destination} lost")
            self.abandon([cid for cid, _ in entries])
            time.sleep(0.1)
            return self.request(requests, max(1, left()), retry, partial)
          sent += n
          continue
        if not running:
          break
        if not running[0]["event"].wait(0.1):
          check_cancelled()
          if left() < 0:
            if not partial:
              raise TimeoutError(f"no answer from {self.destination} within {timeout} s")
            self.abandon([cid for cid, _ in entries])
            break
    except BaseException:
      self.abandon([cid for cid, _ in entries])
      raise
    results = []
    for cid, entry in entries:
      if "error" in entry:
        if retry and self.state != "closed" and (rest := left()) > 0:
          log.debug(f"{self.destination}: {entry['error']}, sending again after the reconnect")
          return self.request(requests, rest, retry, partial)
        raise EOFError(entry["error"])
      results.append(entry.get("result")) # (None: partial, no answer in time)
    return results

  def abandon(self, cids):
    """Forget commands nobody waits for any more and stop them on the cluster (without blocking the caller). What they have printed is
    not sent, unless some of it is on its way: the answers of all others would wait for it"""
    with self.lock:
      open_ids = [cid for cid in cids if self.pending.pop(cid, None) is not None]
    if open_ids and self.ready:
      script = "".join(f'[ ! -e "$d/{cid}.o" ] || {{ printf "" >"$d/{cid}.no"; }} 2>/dev/null; kill $(cat "$d/{cid}.pid" 2>/dev/null) 2>/dev/null\n'
                       for cid in open_ids)
      threading.Thread(target=lambda: self.send_quietly(script), daemon=True).start()

  def send_quietly(self, text):
    try:
      self.send(text)
    except (OSError, ValueError, AttributeError):
      pass

  def heartbeat(self):
    """Thread: a command when the session has been quiet for a while, to notice when it stops answering"""
    while self.state != "closed":
      time.sleep(1)
      if not self.ready or time.monotonic() - self.last_answer < PING_INTERVAL:
        continue
      self.ping_sent = sent = time.monotonic()
      generation = self.generation
      try:
        self.request([(["true"], None, None)], timeout=PING_DEAD)
        self.latency = time.monotonic() - sent
        self.latencies.append(self.latency)
      except TimeoutError:
        if generation == self.generation and self.ready and time.monotonic() - self.last_answer >= PING_DEAD: # (else it answers)
          log.warning(f"session {self.destination}: no answer for {PING_DEAD} s, reconnecting", extra={"tab": self.destination})
          self.event(f"session {generation}: no answer to the heartbeat for {PING_DEAD} s, giving it up")
          self.error = f"no answer for {PING_DEAD} s"
          self.kill_session()
      except (EOFError, OSError):
        pass
      finally:
        self.ping_sent = None

  def kill_session(self):
    proc = self.proc
    if proc is not None and proc.poll() is None:
      try:
        proc.kill()
      except OSError:
        pass

  # ---- commands
  def run_many(self, requests, timeout=60, quiet=False, text=True, retry=True):
    """[(argv, env, cwd)] in one round trip -> [CompletedProcess]; one that did not run or did not answer in time: code
    255, why in its stderr (the others keep their results)"""
    try:
      results = self.request(requests, timeout, retry, partial=True)
    except (OSError, EOFError, TimeoutError, ValueError) as e:
      msg = f"{brief(requests[0][0])} ... failed: {e}"
      if not quiet:
        log.warning(f"SSH {self.destination}: {msg}")
      return [subprocess.CompletedProcess(argv, 255, "" if text else b"", msg if text else msg.encode())
              for argv, _, _ in requests]
    out = []
    for (argv, _, _), result in zip(requests, results):
      code, stdout, stderr = result or (255, b"", f"no answer from {self.destination} within {timeout} s".encode())
      if text:
        stdout, stderr = stdout.decode(errors="replace"), stderr.decode(errors="replace")
      if code and not quiet:
        log.warning(f"{brief(argv)} ... failed: {(stderr if text else stderr.decode(errors='replace')).strip()[:300]}")
      out.append(subprocess.CompletedProcess(argv, code, stdout, stderr))
    return out

  def run(self, command, timeout=60, quiet=False, env=None, cwd=None, text=True, retry=True):
    return self.run_many([(list(command), env, cwd)], timeout, quiet, text, retry)[0]

  def command_argv(self, command, interactive=False, cwd=None):
    """ssh command line for a new channel of the connection that runs command (none: the login shell)"""
    remote = [f"cd {shlex.quote(cwd)} || exit"] if cwd else []
    if command:
      remote.append("exec " + shlex.join(list(map(str, command))))
    return ["ssh", "-S", self.control_path, "-tt" if interactive else "-T", self.destination,
            *(["; ".join(remote)] if remote else [])]

  def subsystem_argv(self, name):
    """ssh command line for a new channel of the connection that runs a subsystem of the cluster's sshd (sftp)"""
    return ["ssh", "-S", self.control_path, "-T", "-s", self.destination, name]

  def path_info(self, path, why=False):
    """What is there: exists, isfile, isdir, size, mtime, realpath; {}: it could not be asked. why: one that is not seen is looked at once more
    (a process on the login node), as it may be there all the same, in a folder one may not enter or on a disk that gives no answer: then no
    exists, but why. nowhere: it is a link that leads to where nothing can be made either, as its folder is gone"""
    not_there = "|".join(f"*'{words}'" for words in NOT_THERE.values())
    seen = "[ -e \"$p\" ] || exit 0; " if not why else (
      "if [ -e \"$p\" ]; then :; elif [ -L \"$p\" ]; then ! readlink -f -- \"$p\" >/dev/null 2>&1 || exit 0; " # (what a link leads to, in a folder
      # that is there, is not there either: it is made when that is written to)
      "elif w=$(LC_ALL=C stat -- \"$p\" 2>&1); then :; "
      f"else case ${{w%' (os error '*')'}} in {not_there}) exit 0;; esac; printf '%s\\n' \"$w\" >&2; exit 1; fi; ") # (as OS_ERROR)
    source = ("p=$1; " + seen + "f=0; d=0; [ ! -f \"$p\" ] || f=1; [ ! -d \"$p\" ] || d=1; "
              "LC_ALL=C stat -L -c \"$f $d %s %Y\" -- \"$p\"; readlink -f -- \"$p\"")
    result = self.run(["sh", "-c", source, "sh", path], quiet=True)
    lines = (result.stdout or "").splitlines()
    if not result.returncode and not lines:
      return {"exists": False} # (why: for certain; the others: it could not be asked)
    if result.returncode or len(lines) < 2:
      said = OS_ERROR.sub("", (result.stderr or "").strip().rpartition(" ... failed: ")[2]) # (without the command, where there was no answer)
      return {"nowhere": any(line.startswith("stat: ") and line.endswith(tuple(NOT_THERE.values())) for line in said.splitlines()), "why": said}
    try:
      isfile, isdir, size, mtime = lines[0].split()
      return {"exists": True, "isfile": isfile == "1", "isdir": isdir == "1",
              "size": int(size), "mtime": float(mtime), "realpath": lines[1]}
    except (ValueError, TypeError):
      return {}

  def exists(self, path): return bool(self.path_info(path).get("exists"))
  def isfile(self, path): return bool(self.path_info(path).get("isfile"))
  def isdir(self, path): return bool(self.path_info(path).get("isdir"))
  def getsize(self, path): return self.stat(path).st_size
  def asked(self, path, nowhere=False):
    """path_info of a path that could be asked for (where it could not, exists, isfile and isdir say False: OSError here).
    nowhere: what a link leads to in vain is an answer too"""
    info = self.path_info(path, why=True)
    if "exists" not in info and not (nowhere and info.get("nowhere")):
      raise OSError(f"cannot look at {path} on {self.destination}: {info.get('why') or 'no answer'}")
    return info
  def kind(self, path):
    info = self.asked(path, nowhere=True)
    return "dir" if info.get("isdir") else "file" if info.get("isfile") else ""
  def stat(self, path):
    info = self.asked(path)
    if not info["exists"]:
      raise FileNotFoundError(f"remote path does not exist: {path}")
    return type("Stat", (), {"st_size": info["size"], "st_mtime": info["mtime"]})()
  def realpath(self, path): return self.path_info(path).get("realpath", path)

  def expanduser(self, path):
    if self.home and (path == "~" or path.startswith("~/")):
      return self.home + path[1:]
    return path

  def which(self, name):
    source = "command -v \"$1\" 2>/dev/null || true"
    return self.run(["sh", "-c", source, "sh", name], quiet=True).stdout.strip()

  def is_hdf5(self, path):
    source = ("p=$1; for offset in 0 512 1024 2048 4096 8192 16384 32768 65536 "
              "131072 262144 524288 1048576; do "
              "sig=$(od -An -tx1 -j \"$offset\" -N 8 -- \"$p\" 2>/dev/null | tr -d ' \\n'); "
              "[ \"$sig\" = 894844460d0a1a0a ] && exit 0; done; exit 1")
    return self.run(["sh", "-c", source, "sh", path], quiet=True).returncode == 0

  def scandir(self, path):
    result = self.run(["find", "--", path, "-mindepth", "1", "-maxdepth", "1", "-printf", "%f\\t%Y\\t%s\\t%T@\\t%y\\n"], quiet=True)
    if result.returncode and not result.stdout:
      raise OSError((result.stderr or "remote directory listing failed").strip())
    items = []
    for line in (result.stdout or "").splitlines():
      fields = line.split("\t")
      if len(fields) != 5:
        continue
      name, kind, size, mtime, own = fields
      items.append({"name": name, "isfile": kind == "f", "isdir": kind == "d", "link": own == "l",
                    "size": int(size), "mtime": float(mtime)})
    return RemoteScandir(RemoteDirEntry(path, item) for item in items)

  def read(self, path, offset=0, size=None):
    if size is None:
      args = ["cat", "--", path]
    else:
      args = ["dd", f"if={path}", "iflag=skip_bytes,count_bytes", f"skip={int(offset)}", f"count={int(size)}", "status=none"]
    result = self.run(args, timeout=120, quiet=True, text=False)
    if result.returncode:
      error = result.stderr.decode(errors="replace") if result.stderr else "remote file read failed"
      raise OSError(error.strip())
    return result.stdout

  def close(self):
    """End the session: the remote shell exits on the end of its input and removes its temporary directory"""
    if self.state != "closed":
      self.event("closed")
    with self.lock:
      self.state = "closed"
      failed, self.pending = self.pending, {}
    for entry in failed.values():
      entry["error"] = f"the connection to {self.destination} is closed"
      entry["event"].set()
    proc = self.proc
    if proc is not None and proc.poll() is None:
      if self.write_lock.acquire(timeout=1): # (else something waits there for a line that is dead, and closing would wait for it)
        try:
          proc.stdin.close()
          proc.wait(timeout=1)
        except (OSError, ValueError, subprocess.TimeoutExpired):
          pass
        finally:
          self.write_lock.release()
      if proc.poll() is None:
        proc.terminate()
    shutil.rmtree(self.socket_dir, ignore_errors=True)

HEALTH_STYLES = {"good": "bold green", "warn": "bold yellow", "bad": "bold red"}
SLOW_ROUND_TRIP = 1.0 # seconds: a heartbeat round trip longer than this is slow

RECONNECT_DELAYS = (0, 5, 15, 30, 60) # seconds before the 1st, 2nd, ... attempt to reconnect a broken session

def connection_status(cluster, shows_login=False, spinner="", login_where="on the right"):
  """The state of a tab's SSH session, as the footer says it -> (text, style); shows_login: this view shows the tab's
  login (it says to log in there, login_where); spinner: a frame of the view's own (a turning one while it waits)"""
  import time
  sp = spinner + " " if spinner else ""
  if not cluster.destination:
    return "local", "dim"
  c = cluster.connection
  if c is None or c.state == "new":
    return f"SSH {cluster.destination}: not connected", "dim"
  if c.state == "closed":
    return f"SSH {cluster.destination}: closed · Connect in the job list", "yellow"
  if c.ready:
    waiting = c.responding()
    if waiting is not None and waiting > PING_SLOW:
      return f"{sp}SSH {c.identity}: no answer for {waiting:.0f} s", "bold red"
    latency = f" · {c.latency * 1000:.0f} ms" if c.latency is not None else ""
    level, words = connection_health(c)
    return f"● SSH {c.identity}{latency}" + ("" if level == "good" else f" · {words}"), HEALTH_STYLES[level]
  if c.state == "connecting":
    what = f"log in {login_where}" if shows_login else "connecting"
    attempt = f" (attempt {cluster.attempts})" if cluster.attempts > 1 else ""
    return f"{sp}SSH {cluster.destination}: {what}{attempt}", "yellow"
  # broken
  reason = f" ({c.error[:60] + '…' if len(c.error) > 60 else c.error})" if c.error else "" # (short: the status page follows)
  if not c.wanted:
    return f"SSH {cluster.destination}: disconnected{reason} · Connect in the job list", "red"
  delay = RECONNECT_DELAYS[min(cluster.attempts, len(RECONNECT_DELAYS) - 1)]
  left = max(0, delay - (time.monotonic() - (cluster.broken_at or time.monotonic())))
  return f"{sp}SSH {cluster.destination}: connection lost{reason}, reconnecting" + (f" in {left:.0f} s" if left >= 1 else ""), "bold red"

def connection_health(connection):
  """("good" | "warn" | "bad", in words) of an SSH connection (None: the local machine)"""
  c = connection
  if c is None:
    return "good", "local"
  if c.ready:
    waiting = c.responding()
    if waiting is not None and waiting > PING_SLOW:
      return "bad", f"no answer for {waiting:.0f} s"
    if waiting is not None and waiting > SLOW_ROUND_TRIP or c.latency is not None and c.latency > SLOW_ROUND_TRIP:
      return "warn", "slow"
    return "good", "healthy"
  if c.state in ("connecting", "new"):
    return "warn", "connecting" if c.state == "connecting" else "not connected"
  return "bad", "disconnected" if c.state == "closed" or not c.wanted else "connection lost"

class RemoteFile:
  """A read-only file on the cluster as a Python file object (for h5py): reads fetch only the byte ranges asked for,
  over the session of the connection, in blocks of RemoteFile.BLOCK with a cache of the last ones. No local copy.
  Use it in workers only: a read is a round trip."""
  BLOCK = 1 << 20
  CACHED = 64 # blocks kept

  def __init__(self, connection, path, size=None):
    self.connection, self.path, self.pos = connection, path, 0
    self.size = size if size is not None else connection.getsize(path)
    self.blocks = collections.OrderedDict()
    self.lock = threading.Lock()
    self.round_trips = self.bytes_read = 0

  def fetch(self, first, last):
    """Blocks first..last (inclusive) into the cache, those not there in one read"""
    missing = [b for b in range(first, last + 1) if b not in self.blocks]
    if not missing:
      return
    lo, hi = missing[0], missing[-1]
    data = self.connection.read(self.path, lo * self.BLOCK, (hi - lo + 1) * self.BLOCK)
    self.round_trips += 1
    self.bytes_read += len(data)
    for b in range(lo, hi + 1):
      self.blocks[b] = data[(b - lo) * self.BLOCK:(b - lo + 1) * self.BLOCK]
      self.blocks.move_to_end(b)
    while len(self.blocks) > self.CACHED:
      self.blocks.popitem(last=False)

  def read(self, n=-1):
    with self.lock:
      if n is None or n < 0:
        n = self.size - self.pos
      n = max(0, min(n, self.size - self.pos))
      if n == 0:
        return b""
      first, last = self.pos // self.BLOCK, (self.pos + n - 1) // self.BLOCK
      self.fetch(first, last)
      out = b"".join(self.blocks.get(b, b"") for b in range(first, last + 1))
      start = self.pos - first * self.BLOCK
      data = out[start:start + n]
      self.pos += len(data)
      return data

  def readinto(self, buffer):
    data = self.read(len(buffer))
    buffer[:len(data)] = data
    return len(data)

  def seek(self, offset, whence=0):
    self.pos = offset if whence == 0 else self.pos + offset if whence == 1 else self.size + offset
    return self.pos

  def tell(self):
    return self.pos

  def seekable(self):
    return True

  def readable(self):
    return True

  def writable(self):
    return False

  def flush(self):
    pass

  def close(self):
    self.blocks.clear()

def fs_exists(path): return conn().exists(path) if conn() else os.path.exists(path)
def fs_isfile(path): return conn().isfile(path) if conn() else os.path.isfile(path)
def fs_isdir(path): return conn().isdir(path) if conn() else os.path.isdir(path)
def local_kind(path):
  """"dir", "file", or "": nothing is there (yet), or something else; OSError: it cannot be looked at (for fs_isdir and fs_isfile that is False)"""
  try:
    mode = os.stat(path).st_mode
  except ValueError: # (a zero byte in it)
    return ""
  except OSError as e:
    if e.errno in NOT_THERE:
      return ""
    raise
  return "dir" if stat.S_ISDIR(mode) else "file" if stat.S_ISREG(mode) else ""
def fs_kind(path):
  """The same of a path of the tab: one question to a cluster, which may give no answer (OSError)"""
  return conn().kind(path) if conn() else local_kind(path)
def fs_getsize(path): return conn().getsize(path) if conn() else os.path.getsize(path)
def fs_stat(path): return conn().stat(path) if conn() else os.stat(path)
def fs_scandir(path): return conn().scandir(path) if conn() else os.scandir(path)
def fs_read(path, offset=0, size=None):
  if conn():
    return conn().read(path, offset, size)
  with open(path, "rb") as f:
    f.seek(offset)
    return f.read() if size is None else f.read(size)

def fs_realpath(path): return conn().realpath(path) if conn() else os.path.realpath(path)

def fs_write(path, text, exclusive=False):
  """Write a text file (what fs_read gave, decoded with surrogateescape, byte by byte); exclusive: fail if it exists. All
  of the text or, when it does not arrive or there is no room for it, the file as it was. Raises OSError"""
  write_text(conn(), path, text, exclusive)

PART = 64 << 10 # characters of a long text that are sent as one command: each is answered, so a line that is slow is seen to live (the
                # heartbeat's own answer comes after what was sent before it); and what is under way (AT_ONCE of them) is less than ssh
                # takes in even if the line is dead: nothing waits to be sent, and the heartbeat sees that it is

def write_text(connection, path, text, exclusive=False, mode=None):
  """fs_write over a connection (None: here); mode: the file's, before the text is in it. The text is no argument of a command: it
  may be longer than Linux takes there, or a secret, which the list of processes would show"""
  data = text.encode(errors="surrogateescape") # (before the file is opened: one that cannot be encoded does not touch it)
  if connection is None:
    write_over(path, data, exclusive, mode)
    return
  import base64
  encoded = base64.b64encode(data).decode()
  def answer(*requests):
    """The first that says why not, else the last"""
    answers = connection.request(requests, timeout=300 + len(encoded) // 10_000, retry=False)
    return next((a for a in answers if a[0]), answers[-1])
  argv = ["sh", "-c", WRITE_OVER, "sh", path, str(len(data)), "new" if exclusive else "", "" if mode is None else f"{mode:o}"]
  try:
    if len(encoded) <= PART:
      code, _, error = answer((argv, None, None, encoded))
    else: # (its parts into the session's folder; from there they are taken, and removed, also when one of them failed)
      name = f"text.{os.urandom(8).hex()}"
      parts = [encoded[i:i + PART] for i in range(0, len(encoded), PART)]
      failed, _, why = answer(*((["sh", "-c", 'cat > "$d/$1"', "sh", f"{name}.{n:06d}"], None, None, part) for n, part in enumerate(parts)))
      code, _, error = answer(([*argv, name], None, None, ""))
      error = why if failed else error # (a shell may say something about the login's language each time it starts)
  except EOFError as e: # (the connection is lost: a reason as any other)
    raise OSError(f"{path}: {e}") from e
  if code:
    raise OSError(error.decode(errors="replace").strip() or f"cannot write {path}")

def write_over(path, data, exclusive=False, mode=None):
  """The bytes over what is in the file, which gives none of its room back before they are in it: where there is none for
  what is longer (a full disk, a quota) the old ones are put back, and need none (but on a file system that writes nothing in
  its old place, as ZFS and btrfs: it is said if they are not there)"""
  there = os.path.exists(path)
  with open(os.open(path, os.O_RDWR | os.O_CREAT | (os.O_EXCL if exclusive else 0), 0o666 if mode is None else mode), "r+b", buffering=0) as f:
    was = os.fstat(f.fileno())
    if mode is not None:
      os.fchmod(f.fileno(), mode)
    old = f.read()
    def put(data):
      f.seek(0)
      rest = memoryview(data)
      while rest:
        rest = rest[f.write(rest):]
      f.truncate()
      os.fsync(f.fileno()) # (a network's file system says only now that a quota is reached)
    try:
      put(data)
    except OSError as e:
      if not there:
        os.unlink(path)
        raise
      with contextlib.suppress(OSError):
        put(old)
      f.seek(0)
      if f.read() != old:
        raise OSError(f"{e}\n{path}: {MIXED}") from e
      with contextlib.suppress(OSError): # (with its time: nobody changed it; the file of another user keeps the new one)
        os.utime(path, ns=(was.st_atime_ns, was.st_mtime_ns))
      raise

MIXED = "what was in it could not be put back, it has parts of both texts now"

# The same on the cluster (write_over): $1: the file, $2: its new size, $3: it has to be a new one, $4: its mode, $5: the name of the
# parts of a long text in the session's folder. The text is the command's input, else those, as base64: a connection that ends in the
# middle ends the input too, so first all of it. From there on nothing stops it half way (abandon: the script view was closed).
# (unset: a variable that the login exports stays exported, and a long text in one is too much for every command)
WRITE_OVER = f"""unset text old
mixed={shlex.quote(MIXED)}
""" + """\
f=$1 there= was= when=$d/$$.when
if [ "$5" ]; then text=$(cat "$d/$5".* 2>/dev/null); rm -f "$d/$5".*; else text=$(cat); fi
[ "$(printf %s "$text" | base64 -d | wc -c)" -eq "$2" ] || { echo "not all of the text arrived" >&2; exit 1; }
trap '' HUP INT TERM
put() { printf %s "$1" | base64 -d | dd of="$f" bs=64k conv=notrunc status=none && dd of="$f" bs=1 count=0 seek=$2 status=none; }
[ -e "$f" ] && there=1
[ "$4" ] && umask 077
if [ "$3" ]; then set -C; : > "$f"; else : >> "$f"; fi || exit 1
[ ! "$4" ] || chmod "$4" "$f" || exit 1
[ "$there" ] && touch -r "$f" "$when" 2>/dev/null
[ "$there" ] && old=$(base64 < "$f") && was=$(wc -c < "$f")
put "$text" "$2" && { rm -f "$when"; exit 0; }
if [ "$was" ]; then
  put "$old" $was
  if [ "$(base64 < "$f")" = "$old" ]; then touch -r "$when" "$f" 2>/dev/null; else echo "$f: $mixed" >&2; fi
elif [ ! "$there" ]; then rm -f -- "$f"; fi
rm -f "$when"
exit 1"""

def fs_expanduser(path):
  if conn() and str(path).startswith("~"):
    return conn().expanduser(path)
  return os.path.expanduser(path)

def command_exists(name):
  return bool(conn().which(name)) if conn() else shutil.which(name) is not None
