"""Shells for both frontends (slurp/shells.py): what the tab's shell and a node shell run and are called, their numbers,
the kinds of terminals, the scrollback and how long a browser's shell outlives its page (the settings), and Pty: a
command in a pseudo terminal of its own on an asyncio loop (its size from a browser, bounded; its input in order; its end
and exit code without waiting on the loop; one that ignores its hangup killed); a backspace over a letter of several bytes,
in every terminal that is typed in"""
import asyncio
import os
import time
import types

from slurp.config import update_config, web_shell_seconds
from slurp.links import holder, share
from slurp.shells import Pty, node_shell, numbered, scrollback_lines, shell_argv, shell_kind, shell_place, tab_shell
from slurp.state import ClusterState
from slurp.ui.terminal import TerminalSession


class Connection:
  ready, identity, destination = True, "me@daint", "daint"

  def command_argv(self, command, interactive=False):
    return ["ssh", "-S", "/tmp/ctl", "-tt" if interactive else "-T", "daint", *(["exec " + " ".join(command)] if command else [])]


def test_what_they_run(check, monkeypatch):
  remote = ClusterState("daint", "daint")
  check("a remote tab not logged in yet: its destination", shell_place(remote) == "daint" and tab_shell(remote) == ([], "shell on daint"))
  remote.connection = Connection()
  check("…logged in: user@destination; the login shell over the tab's connection (no args)",
        shell_place(remote) == "me@daint" and tab_shell(remote) == ([], "shell on me@daint"))
  monkeypatch.setenv("SHELL", "/bin/zsh")
  check("a local tab: the user's login shell on this machine", tab_shell(ClusterState("Local")) == (["/bin/zsh", "-l"], "local shell")
        and shell_place(ClusterState("Local")) == "the machine slurp runs on")
  monkeypatch.delenv("SHELL")
  check("…bash without $SHELL", tab_shell(ClusterState("Local"))[0] == ["bash", "-l"])
  job = types.SimpleNamespace(jid="5439288_2", rec={"JobIDRaw": "5439300"})
  args, title = node_shell(job, "nid007")
  check("a node shell: an extra step of the job (its raw id), on that node; titled with the job as shown",
        args == ["srun", "--jobid=5439300", "--overlap", "--pty", "--nodes=1", "--ntasks=1", "-w", "nid007", "--job-name=slurp", "bash", "-l"]
        and title == "shell on nid007 · job 5439288_2", (args, title))
  check("the command: over a new channel of the connection, interactive; on this machine as it is",
        shell_argv(Connection(), args)[:5] == ["ssh", "-S", "/tmp/ctl", "-tt", "daint"] and shell_argv(None, ["bash", "-l"]) == ["bash", "-l"])
  check("what a terminal runs", [shell_kind(args, None), shell_kind([], Connection()), shell_kind(["bash"], None), shell_kind(["gdb", "x"], None),
                                 shell_kind([], None, login=True)] == ["node", "cluster", "local", "gdb", "login"])
  check("numbers: the second of a title (2), the third (3)", [numbered("shell on x", []), numbered("shell on x", ["shell on x"]),
        numbered("shell on x", ["shell on x", "shell on x (2)", "local shell"])] == ["shell on x", "shell on x (2)", "shell on x (3)"])


def test_the_settings(check, monkeypatch):
  check("the scrollback: 10000 lines by default", scrollback_lines() == 10000)
  update_config(terminal_scrollback=50)
  check("…as set", scrollback_lines() == 50)
  update_config(terminal_scrollback="junk")
  check("…junk: the default", scrollback_lines() == 10000)
  check("a browser's shell after its page went: 5 minutes by default", web_shell_seconds() == 300)
  for value, seconds in ((0, 0), (12, 720), (None, 300), ("x", 300), (-3, 0), (99999, 1440 * 60)):
    update_config(web_shell_minutes=value)
    check(f"…set to {value!r}: {seconds} s", web_shell_seconds() == seconds, web_shell_seconds())
  monkeypatch.setenv("SLURP_WEB_SHELL_SECONDS", "1.5")
  check("…the tests' SLURP_WEB_SHELL_SECONDS: seconds", web_shell_seconds() == 1.5)


def test_a_pty(check, tmp_path):
  async def main():
    out, ended = bytearray(), asyncio.Event()
    codes = []
    pty = Pty(["bash", "--norc", "--noprofile", "-i"], out.extend, lambda code: (codes.append(code), ended.set()))
    pty.start(100, 30)
    pty.write(b"echo size=$(tput cols)x$(tput lines)\r")
    for _ in range(200):
      if b"size=1" in out:
        break
      await asyncio.sleep(0.05)
    for size in (("x", 5), (True, 5), (80.0, 24)):
      pty.resize(*size)
    check("sizes that are not whole numbers: refused", pty.size == (100, 30), pty.size)
    pty.resize(10 ** 9, 1)
    check("…too large or too small: bounded", pty.size == (1000, 2), pty.size)
    pty.resize(120, 40)
    pty.write(b"echo then=$(tput cols)x$(tput lines)\r")
    pty.write(b"exit 3\r")
    await asyncio.wait_for(ended.wait(), 10)
    text = out.decode(errors="replace")
    check("the command runs at the size it started with, then the one it got", "size=100x30" in text and "then=120x40" in text, text[-300:])
    check("its end: its exit code, as the TUI shows it", codes == [3] and pty.done and pty.fd is None, codes)
    out2, ended2 = bytearray(), asyncio.Event()
    stubborn = Pty(["sh", "-c", "trap '' HUP; echo ready; exec sleep 60"], out2.extend, lambda code: ended2.set())
    stubborn.END_WAIT = 0.5
    stubborn.start(80, 24)
    while b"ready" not in out2:
      await asyncio.sleep(0.05)
    ticks = []
    async def loop_runs():
      while not ended2.is_set():
        ticks.append(time.monotonic())
        await asyncio.sleep(0.05)
    t0 = time.monotonic()
    stubborn.terminate()
    await asyncio.gather(asyncio.wait_for(ended2.wait(), 10), loop_runs())
    check("terminate: a command that ignores the hangup is killed a moment later", stubborn.code == -9 and time.monotonic() - t0 < 5,
          stubborn.code)
    check("…without the loop waiting meanwhile", len(ticks) > 5 and max(b - a for a, b in zip(ticks, ticks[1:])) < 0.3)
    failed = []
    gone = Pty(["/nonexistent/shell"], failed.append, lambda code: failed.append(code))
    gone.start(80, 24)
    while gone.proc.poll() is None:
      await asyncio.sleep(0.05)
    await asyncio.sleep(0.3)
    check("a command that is not there: said in the terminal, and its end", gone.done and gone.code not in (None, 0), failed)
  asyncio.run(main())


def test_a_backspace_takes_a_letter(check, monkeypatch):
  """A program that reads a line leaves its editing to the terminal, which took the last byte of ü alone"""
  asks = ["sh", "-c", "printf 'ready '; read a b; printf \"got <$a> <$b>\""]
  keys = "f\u00fc\x7fa \u314e\x7f\ud558\x7f\ud55c\r".encode() # (fü, corrected to fa; a syllable that is composed, as a phone's keyboard does it)
  nothing = lambda *a: None
  app = types.SimpleNamespace(shell=None, shell_changed=nothing, shell_ended=nothing, refresh_terminal=nothing, close_shell=nothing)
  async def main():
    async def answer(out, write):
      sent = False
      for _ in range(200):
        text = out.decode(errors="replace")
        if "got" in text and text.endswith(">"):
          return text[text.index("got"):]
        if "ready" in text and not sent:
          write(keys)
          sent = True
        await asyncio.sleep(0.05)
      return text
    out = bytearray()
    pty = Pty(asks, out.extend, nothing)
    pty.start(80, 24)
    got = await answer(out, pty.write)
    check("a browser's shell", got == "got <fa> <\ud55c>", got)
    out = bytearray()
    session = TerminalSession(app, asks, "test")
    session.taps.append(lambda kind, data: out.extend(data) if kind == "data" else None)
    session.ensure(80, 24)
    got = await answer(out, session.write)
    check("the terminal UI's", got == "got <fa> <\ud55c>", got)
    out = bytearray()
    channel = share._Channel(types.SimpleNamespace(_started=nothing, _ended=nothing), None, None)
    channel.session, channel.mode, channel.term = types.SimpleNamespace(bytes_in=0, bytes_out=0), "shell", "xterm"
    channel.chan = types.SimpleNamespace(write=out.extend, exit=nothing, close=nothing)
    channel.start_shell(asks)
    got = await answer(out, lambda data: channel.data_received(data, None))
    check("a shared one", got == "got <fa> <\ud55c>", got)
    out = bytearray()
    monkeypatch.setattr(holder, "slurp_command", lambda *args: asks)
    held = holder.Holder("/nonexistent", [], 80, 24)
    held.active = types.SimpleNamespace(send=out.extend)
    held.start_app()
    got = await answer(out, held.to_app)
    check("slurp's own under the session holder (your editor runs in it)", got == "got <fa> <\ud55c>", got)
    held.proc.wait()
    await asyncio.sleep(0.1)
    os.close(held.master)
  asyncio.run(main())
