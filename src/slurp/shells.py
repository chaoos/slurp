"""Shells, for both frontends: what the shell of a tab and the shell on a node of a job run and are called, how many
lines a terminal keeps above its screen, and Pty: a command in a pseudo terminal of its own, read on an asyncio loop
(a browser's shells in the web UI, whose terminal xterm.js emulates in the page; the TUI's TerminalSession emulates
its own with pyte, ui/terminal.py)."""

import asyncio
import fcntl
import os
import shlex
import signal
import struct
import subprocess
import sys
import termios
import time

from .cluster.ctty import CTTY, openpty
from .state import STEP_NAME, log

SCROLLBACK = 10000 # lines kept above the screen ("terminal_scrollback" in the config)

def scrollback_lines():
  from .config import load_config
  try:
    return max(int(load_config().get("terminal_scrollback", SCROLLBACK)), 0)
  except (TypeError, ValueError):
    return SCROLLBACK

def shell_kind(args, via, login=False):
  """What a terminal runs: login (the SSH login of a tab), node (a step in a job), gdb, cluster or local"""
  args = list(args or [])
  if login:
    return "login"
  if args[:1] == ["srun"] and any(a.startswith("--jobid=") for a in args):
    return "node"
  if args[:1] == ["gdb"]:
    return "gdb"
  return "cluster" if via is not None else "local"

# what each kind of terminal is (the help of a terminal: the TUI's, a browser's)
TERMINAL_HELP_KIND = {
  "login": """
## This terminal: the login of the tab

The SSH login of this tab runs here: password, passphrase or one-time code prompts appear and are typed here. Once
logged in, slurp sends all its commands, shells and drives through this one connection.

**Closing it** (`✕` or `Ctrl+X`) **gives up the connection**: the job list of the tab stops updating, its shells and
drives end, and the connection window offers to log in again.
""",
  "cluster": """
## This terminal: a shell on the login node

A login shell on the cluster of the tab, as a new channel of the tab's SSH connection (no new login).
Login nodes are shared by everyone: edit, compile and submit here, but run heavy computations in jobs
(Interactive job, or a shell on the node of a running job).
""",
  "node": """
## This terminal: a shell on the node of a job

The shell runs as an extra step of the job (`srun --overlap`), with the job's resources. It ends at the job's
time limit or when the job ends. Closing it ends only this step, never the job.
""",
  "gdb": """
## This terminal: GDB

GDB runs on the cluster of the tab. `quit` (or `Ctrl+D`) ends it; `Ctrl+C` interrupts the program being debugged.
""",
  "local": """
## This terminal: a shell on the machine slurp runs on

A login shell on the machine slurp runs on, as the user running slurp.
""",
}

def shell_place(cluster):
  """Where the shell of a tab runs, in words: user@destination once logged in (the destination before), this machine"""
  return cluster.connection.identity if cluster.destination and cluster.connection else cluster.destination or "the machine slurp runs on"

def tab_shell(cluster):
  """Shell on the cluster -> (its args, its title): the login shell over the tab's connection (no args), or a login
  shell on this machine"""
  if cluster.destination:
    return [], f"shell on {shell_place(cluster)}"
  return [os.environ.get("SHELL") or "bash", "-l"], "local shell"

def node_shell(job, node):
  """A shell on a node of a running job, as an extra step of it (with the job's resources) -> (its args, its title)"""
  return (["srun", f"--jobid={job.rec['JobIDRaw']}", "--overlap", "--pty", "--nodes=1", "--ntasks=1", "-w", node,
           f"--job-name={STEP_NAME}", "bash", "-l"], f"shell on {node} · job {job.jid}")

def numbered(title, titles):
  """The title of a new shell among those of the shells open beside it: a second one of a title gets " (2)", …"""
  same = sum(t.split(" (")[0] == title for t in titles)
  return f"{title} ({same + 1})" if same else title

FAILED_START = 3 # seconds: a shell that ends with an error sooner did not get going (its subtab stays to read why)

def closes_when_ended(code, seconds):
  """Whether a shell's subtab goes by itself when its command ends (exit, Ctrl-D): yes, unless ssh lost the
  connection (255) or it failed at once (an error within FAILED_START seconds): then it stays, its last words to read,
  with Start again"""
  if code == 255:
    return False
  return not (code and seconds is not None and seconds < FAILED_START)

def shell_argv(connection, args):
  """The command of a shell: args on the cluster, as a new channel of the tab's connection (no args: the login shell
  there), or as they are on this machine (no connection)"""
  return connection.command_argv(list(args), interactive=True) if connection is not None else list(args)

class Pty:
  """A command in a pseudo terminal of its own, read on the asyncio loop that starts it: its output goes to
  on_output(bytes) as it comes, its end to on_end(exit code). It emulates no screen (the terminal that shows it does),
  and never waits on the loop: the end of the command is polled, and one that outlives its hangup is killed."""
  MIN, MAX = (2, 2), (1000, 500) # columns and rows (the TUI's smallest terminal, the session holder's largest view)
  END_WAIT = 3.0       # seconds a command has to end after its terminal closed, or after its hangup, before it is killed
  INPUT_MAX = 1 << 20  # bytes of input that wait for the command to read them (more is dropped, as keys are by a full terminal)

  def __init__(self, argv, on_output, on_end):
    self.argv, self.on_output, self.on_end = list(argv), on_output, on_end
    self.proc = self.fd = self.loop = None
    self.size = (80, 24)
    self.done, self.code = False, None
    self.started = None # (time.monotonic() at its start)
    self.paused = False
    self.pending = bytearray() # input not written yet (the command does not read it as fast)

  @classmethod
  def bounded(cls, cols, rows):
    """A size as a browser sends it (anything): whole numbers only, within MIN and MAX -> (cols, rows); None if they
    are not numbers"""
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in (cols, rows)):
      return None
    return min(max(cols, cls.MIN[0]), cls.MAX[0]), min(max(rows, cls.MIN[1]), cls.MAX[1])

  @property
  def running(self):
    return self.fd is not None and not self.done

  def start(self, cols, rows):
    """Start the command at that size, read on the running loop. The pseudo terminal becomes its controlling terminal
    (CTTY, a new session): Ctrl-C, job control and the hangup at its end work as in a terminal."""
    self.loop = asyncio.get_running_loop()
    self.started = time.monotonic()
    self.size = self.bounded(cols, rows) or self.size
    log.debug(f"running command: {shlex.join(self.argv)}")
    slave = None
    try:
      master, slave = openpty()
      self.fd = master
      self.set_size()
      self.proc = subprocess.Popen([sys.executable, "-c", CTTY, *self.argv], stdin=slave, stdout=slave, stderr=slave,
                                   start_new_session=True, env=os.environ | {"TERM": "xterm-256color"}, close_fds=True)
    except OSError as e: # (no pseudo terminal left, no process: said in the terminal, as the TUI's)
      if slave is not None:
        os.close(slave)
      self.close_fd()
      self.on_output(f"cannot start {self.argv[0] if self.argv else sys.executable}: {e}\r\n".encode())
      self.finish(-1)
      return
    os.close(slave)
    os.set_blocking(master, False)
    self.loop.add_reader(master, self.readable)

  def readable(self):
    try:
      data = os.read(self.fd, 65536)
    except BlockingIOError:
      return
    except OSError: # EIO: the command closed its terminal (it ended)
      data = b""
    if not data:
      self.close_fd()
      self.wait_end(self.loop.time() + self.END_WAIT)
      return
    self.on_output(data)

  def wait_end(self, deadline, killed=False):
    """Its exit code, once the command ended (asked every 50 ms: nothing waits on the loop); killed at the deadline"""
    code = self.proc.poll() if self.proc is not None else -1
    if code is not None:
      self.finish(code)
      return
    if not killed and self.loop.time() >= deadline:
      self.kill()
      killed = True
    try:
      self.loop.call_later(0.5 if killed else 0.05, self.wait_end, deadline, killed)
    except RuntimeError: # (the loop ended: reap() is next)
      pass

  def finish(self, code):
    if self.done:
      return
    self.done, self.code = True, code # (the code as the TUI shows it: the command's own, negative for a signal)
    self.on_end(code)

  def kill(self):
    """The command and what it started in its session: killed"""
    proc = self.proc
    if proc is not None and proc.poll() is None: # (not after it was reaped: its id may belong to another one by then)
      try:
        os.killpg(proc.pid, signal.SIGKILL)
      except ProcessLookupError:
        pass
      except OSError:
        proc.kill()

  def terminate(self):
    """End it (its subtab closed, its page gone for good): its terminal closes, which hangs up the command and its
    session; one that outlives the hangup is killed a moment later"""
    if self.done:
      return
    self.close_fd()
    proc = self.proc
    if proc is not None and proc.poll() is None:
      try:
        os.killpg(proc.pid, signal.SIGHUP)
      except OSError:
        pass
    if self.loop is not None and not self.loop.is_closed():
      self.wait_end(self.loop.time() + self.END_WAIT)

  def reap(self):
    """(any thread, once its loop ended) The command killed if it still runs, and waited for"""
    self.close_fd(on_loop=False)
    self.kill()
    if self.proc is not None:
      try:
        self.proc.wait(timeout=1)
      except subprocess.TimeoutExpired:
        pass

  def close_fd(self, on_loop=True):
    fd, self.fd = self.fd, None
    if fd is None:
      return
    if on_loop and self.loop is not None and not self.loop.is_closed():
      self.loop.remove_reader(fd)
      self.loop.remove_writer(fd)
    try:
      os.close(fd)
    except OSError:
      pass

  def write(self, data):
    """Input for the command (keys, a paste, the terminal's answers), written in order as its terminal takes it"""
    if not self.running or not data or len(self.pending) + len(data) > self.INPUT_MAX:
      return
    waiting = bool(self.pending)
    self.pending += data
    if not waiting: # (else the loop writes them when the terminal takes more)
      self.write_pending()

  def write_pending(self):
    while self.pending and self.fd is not None:
      try:
        n = os.write(self.fd, self.pending)
      except BlockingIOError:
        self.loop.add_writer(self.fd, self.write_pending)
        return
      except OSError:
        self.pending.clear()
        break
      del self.pending[:n]
    if self.fd is not None:
      self.loop.remove_writer(self.fd)

  def resize(self, cols, rows):
    """The size of the terminal that shows it changed (the command gets SIGWINCH; over ssh, the remote terminal too)"""
    size = self.bounded(cols, rows)
    if size is not None and size != self.size:
      self.size = size
      self.set_size()

  def set_size(self):
    if self.fd is not None:
      cols, rows = self.size
      try:
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
      except OSError:
        pass

  def pause(self):
    """Not read for now (its terminal in the browser is behind): the command waits once its terminal is full"""
    if not self.paused and self.running:
      self.paused = True
      self.loop.remove_reader(self.fd)

  def resume(self):
    if self.paused:
      self.paused = False
      if self.running:
        self.loop.add_reader(self.fd, self.readable)
