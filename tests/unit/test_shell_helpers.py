"""Shells for both frontends (slurp/shells.py): what the tab's shell and a node shell run and are called, their numbers,
the kinds of terminals, the scrollback and how long a browser's shell outlives its page (the settings), and Pty: a
command in a pseudo terminal of its own on an asyncio loop (its size from a browser, bounded; its input in order; its end
and exit code without waiting on the loop; one that ignores its hangup killed); a backspace over a letter of several bytes,
in every terminal that is typed in, and over a wide one on the screen of slurp's own; what pyte's screen does not know"""
import asyncio
import os
import time
import types

from slurp import emulator
from slurp.config import update_config, web_shell_seconds
from slurp.links import holder, share
from slurp.shells import Pty, node_shell, numbered, scrollback_lines, shell_argv, shell_kind, shell_place, tab_shell
from slurp.state import ClusterState
from slurp.ui.screens.shell import screen_text
from slurp.ui.terminal import TerminalSession, make_vt_screen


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


def screens():
  """slurp's own terminal, and the copy that the session holder keeps of the user's: 12 columns, 3 rows -> (name, screen, stream, its answers)"""
  told = []
  return (("slurp's terminal", *make_vt_screen(12, 3, told.append), told), ("the holder's copy", *holder.make_shadow(12, 3), []))


def test_a_wide_letter_on_the_screen(check, monkeypatch):
  """A backspace that the terminal itself echoes is a blank over the second half of a wide letter: the letter stayed there, and
  "Copy the screen" ended slurp once another one stood on that half"""
  for name, vt, stream, _ in screens():
    for what, typed, want in (
      ("a backspace takes it", "ab\ud55c\b \b", ("ab", 3)),
      ("…and what is typed then stands beside it", "ab\ud55c\b \b\uae00", ("ab \uae00", 5)),
      ("a letter over its first half", "\ud55c\uae00\rx", ("x \uae00", 1)),
      ("a wide one over the halves of two", "\ud55c\uae00c\r\x1b[C\u65e5", (" \u65e5 c", 3)),
      ("a line of them, not touched", "\ud55c\uae00\U0001f600 e\u0301", ("\ud55c\uae00\U0001f600 \u00e9", 8)),
      ("one that is cut in two by a program", "\ud55ca\r\x1b[P", ("a", 0)),
      ("…the letter before it stays", "a\ud55c\uae00b\r\x1b[C\x1b[Pz", ("az\uae00b", 2)),
      ("at the end of a line: the next one goes on in the next line", "0123456789\ud55c\uae00", ("0123456789\ud55c\n\uae00", 2)),
      ("…also with one column left, where another letter stood", "\x1b[12Gz\r0123456789a\ud55cb", ("0123456789a\n\ud55cb", 3)),
    ):
      stream.feed(b"\x1b[H\x1b[J" + typed.encode())
      got = screen_text(types.SimpleNamespace(vt=vt)), vt.cursor.x
      check(f"{name}: {what}", got == want, got)
    with monkeypatch.context() as m:
      m.setattr(emulator, "wcwidth", lambda c, width=emulator.wcwidth: width(c) if c else 1/0)
      stream.feed("\x1b[H\x1b[J\ud55c\uae00\r\x1b[2C\x1b[Px".encode())
    check(f"{name}: a program that deletes one half of it: no width is asked of no letter (an older wcwidth raises)", vt.display[0].rstrip() == "\ud55cx", vt.display[0])


def test_a_window_of_another_size(check):
  """In a lower one the lines at its top were gone, also with blank ones below the prompt, and the cursor stood below the screen: what one
  typed was not seen before an Enter. In a higher one they come back"""
  for name, vt, stream, _ in screens():
    history = getattr(vt, "history", None)
    def now():
      return [r.rstrip() for r in vt.display], vt.cursor.y, None if history is None else ["".join(c.data for c in line).rstrip() for line in history]
    def want(rows, y, above):
      return rows, y, None if history is None else above
    vt.resize(8, 12)
    stream.feed(b"1\r\n2\r\n3\r\n$ ")
    vt.resize(5, 12)
    check(f"{name}: the blank lines below the prompt go first", now() == want(["1", "2", "3", "$", ""], 3, []), now())
    vt.resize(2, 12)
    stream.feed(b"x")
    check("…then those at the top, into the history; what is typed is in sight", now() == want(["3", "$ x"], 1, ["1", "2"]), now())
    vt.resize(6, 12)
    back = [] if history is None else ["1", "2"]
    check("higher again: they come back", now() == want([*back, "3", "$ x", "", "", "", ""][:6], len(back) + 1, []), now())
    stream.feed(b"\r\n4\r\n5\r\n$ \x1b[?1049h\x1b[Hpage\r\n(END)")
    vt.resize(3, 12)
    check("…in a full-screen program: nothing of it is in the history", now() == want(["page", "(END)", ""], 1, ["1"]), now())
    stream.feed(b"\x1b[?1049lls")
    check("…and once it has ended, what was there before it", now() == want(["4", "5", "$ ls"], 2, ["1", "2", "3", "$ x"]), now())
    vt.resize(3, 5)
    stream.feed(b"\r\n12345")
    vt.resize(3, 3)
    stream.feed(b"Z")
    check("a narrower one: the cursor is in it, what is typed in sight", now()[0][2] == "12Z", now())
    vt.resize(3, 12)
    stream.feed(b"\x1b[2J\x1b[H1\r\n2\x1b[3;1Hbelow\x1b[1;2r\x1b[2;2H")
    vt.resize(3, 12)
    check("the size that it has: nothing changes, nor the region that a program scrolls in", vt.margins == (0, 1), vt.margins)
    vt.resize(2, 12)
    vt.resize(3, 12)
    stream.feed(b"\r\n3\r\n4")
    check("what was below is gone for good, also the region that a program scrolled in", now()[0] == ["2", "3", "4"], now())


def test_a_window_that_was_narrower(check):
  """A line has its end again once the window is as wide as it was: it was cut at the narrowest width that there had been. Not so what a
  program wrote anew meanwhile: no old end is behind it"""
  for name, vt, stream, _ in screens():
    text = lambda: [r.rstrip() for r in vt.display]
    whole = [f"abcdefghij {n}" for n in range(1, 4)]
    shell = "\r\n".join([*whole, "$ "]).encode()
    vt.resize(6, 12)
    stream.feed(shell)
    vt.resize(6, 5)
    check(f"{name}: narrower", text() == ["abcde"] * 3 + ["$", "", ""], text())
    vt.resize(6, 12)
    check("…wide again", text() == [*whole, "$", "", ""], text())
    if getattr(vt, "history", None) is not None:
      for size in ((5, 10), (3, 7), (4, 8), (2, 5), (3, 6), (2, 4), (5, 9), (6, 12)):
        vt.resize(*size)
      check("…and lower, up and down, a step at a time: those that were in the history too", text() == [*whole, "$", "", ""], text())
    stream.feed(b"\x1b[?1049h")
    for width in (5, 8): # (nano ends and starts again each time)
      stream.feed(b"\x1b[Hnano says")
      vt.resize(6, width)
      stream.feed(b"\x1b[?1049l\x1b[?1049h")
    stream.feed(b"\x1b[Hnano says")
    vt.resize(6, 6)
    vt.resize(6, 12)
    check("…a full-screen program: what comes at the edge is blank", text()[0] == "nano s", text())
    stream.feed(b"\x1b[?1049l")
    check("…what was there before it is whole", text() == [*whole, "$", "", ""], text())
    for what, data, want in (("the rest of the line erased", b"\x1b[1;1Hx\x1b[K", "x"), ("the line erased", b"\x1b[1;1H\x1b[2Kx", "x"), ("all below", b"\x1b[1;1Hx\x1b[J", "x"),
                             ("letters taken out", b"\x1b[1;1H\x1b[2P", "cde"), ("letters put in", b"\x1b[1;1H\x1b[2@", "  abc"), ("written up to the edge and over it", b"\x1b[1;1H1234567", "12345"),
                             ("its beginning erased: the end stays", b"\x1b[1;2H\x1b[1K", "  cdefghij 1")):
      stream.feed(b"\x1b[2J\x1b[H" + shell)
      vt.resize(6, 5)
      stream.feed(data)
      vt.resize(6, 12)
      check(f"{name}: narrower, {what}, wide again", text()[0] == want, text())
    stream.feed(b"\x1b[2J\x1b[Hloading 10 %")
    vt.resize(6, 8)
    stream.feed(b"!")
    vt.resize(6, 12)
    check(f"{name}: a cursor that was beyond the edge: nothing is behind what is written there", text()[0] == "loading!", text())
    stream.feed("\x1b[2J\x1b[Habcdefgh\ud55cjk\r\n".encode())
    vt.resize(6, 9)
    stream.feed(b"\x1b[1;9HX\x1b[3;1H")
    vt.resize(6, 12)
    check("…over a wide letter at the edge: a blank for its other half", text()[0] == "abcdefghX jk", text())


def test_tabs_in_a_window_of_another_size(check):
  """pyte has the tab stops of the width it began with: ls in a wider window broke its lines, a narrower one hid a letter behind each tab"""
  for name, vt, stream, _ in screens():
    vt.resize(2, 30)
    stream.feed(b"a\tb\tc\td")
    check(f"{name}: wider", vt.display[0].rstrip() == "a       b       c       d", vt.display)
    vt.resize(2, 14)
    stream.feed(b"\r\x1b[Ja\tb\tc")
    check("…narrower", vt.display[0].rstrip() == "a       b    c", vt.display)


def test_a_cursor_that_is_saved(check):
  """What a program saved (tput sc) stayed in its row as the lines went up in a lower window: what it draws anew from there came twice.
  And apt's bar: it saves the cursor, sets the region above the bar and goes back: into that region, over the line before. And a line
  that is drawn anew again and again from where it was saved once: at the top, from the second time on"""
  for name, vt, stream, _ in screens():
    vt.resize(7, 12)
    stream.feed(b"a\r\nb\r\n$ run\r\n\x1b7step 1\r\n10 %\r\n")
    vt.resize(4, 12)
    stream.feed(b"\x1b8\x1b[Jstep 2\r\n20 %\r\n")
    check(f"{name}: a block that is drawn anew", [r.rstrip() for r in vt.display] == ["$ run", "step 2", "20 %", ""], vt.display)
    if getattr(vt, "history", None) is not None:
      vt.resize(2, 12)
      vt.resize(4, 12)
      stream.feed(b"\x1b8\x1b[Jstep 3\r\n30 %\r\n")
      check("…its first line was above the window meanwhile", [r.rstrip() for r in vt.display] == ["$ run", "step 3", "30 %", ""], vt.display)
    stream.feed(b"\x1b[2J\x1b[H1\r\n2\r\n3\r\nlast\x1b7\x1b[1;3r\x1b8!")
    check("…a bar below the region that scrolls", [r.rstrip() for r in vt.display] == ["1", "2", "3", "last!"], vt.display)
    stream.feed(b"\x1b[r\x1b[2J\x1b[H$ run\r\n\x1b7" + b"".join(b"\x1b8\x1b[Jstep %d\r\n%d0 %%" % (n, n) for n in range(1, 5)))
    check("…saved once, gone back to four times", [r.rstrip() for r in vt.display] == ["$ run", "step 4", "40 %", ""], vt.display)
    stream.feed(b"\x1b[r\x1b[2J\x1b[H\x1b[?25l\x1b7a\x1b8b\x1b[?25h\x1b8c")
    check("…whether it is seen is not saved with it (a script that had it hidden: the shell's was gone)", not vt.cursor.hidden and vt.display[0].rstrip() == "c", vt.cursor.hidden)
    stream.feed(b"\r\n$ \x1b[s\x1b[1;8H12:3\x1b[u" + b"ls\x1b[1;5s\x1b[>1u\x1b[?1u!")
    check("…also with ESC[s and ESC[u (a clock at the top of the window, in bash's prompt)", [r.rstrip() for r in vt.display] == ["c      12:3", "$ ls!", "", ""], vt.display)
    stream.feed(b"\x1b[r\x1b[2J\x1b[H$ run\r\n\x1b7step 4")
    stream.feed(b"\x1b[?1049h\x1b8top\x1b[4;5H\x1b7\x1b[1;1H\x1b8low")
    check("…a full-screen program has a place of its own", [r.rstrip() for r in vt.display] == ["top", "", "", "    low"], vt.display)
    stream.feed(b"\x1b[?1049l\x1b8\x1b[Jdone")
    check("…and the shell's is as it was", [r.rstrip() for r in vt.display] == ["$ run", "done", "", ""], vt.display)


def test_a_full_screen_program_that_did_not_end(check):
  """An ssh that broke off under vim, then less, which takes the screen for empty: once that one ends the lines before are back (slurp's
  terminal had vim's text there). And reset, which one types then: it leaves vim's screen"""
  for name, vt, stream, _ in screens():
    text = lambda: [r.rstrip() for r in vt.display]
    stream.feed(b"1\r\n$ ssh\r\n\x1b[?1049h\x1b[Hvim: a line\r\n~\r\n~\x1b[?1049h\x1b[Hless")
    check(f"{name}: nothing of vim is behind the text of less", text() == ["less", "", ""], text())
    stream.feed(b"\x1b[?1049l$")
    check("…it has ended", text() == ["1", "$ ssh", "$"], text())
    stream.feed(b"\x1b[?1049h\x1b[Hvim\x1bc$ make\r\n$ \x1b[?1049h\x1b[Hless\x1b[?1049l")
    check("…after a reset: what was done since then", text() == ["$ make", "$", ""] and vt.saved is None, text())


def test_what_the_screen_does_not_know(check):
  """What was read with a sequence that pyte raises at was lost: vim 9.1 asks ESC[?4m as it starts, and the end of its first screen
  was neither on slurp's terminal nor, with the session holder, on the user's own"""
  for name, vt, stream, told in screens():
    for data in (b"\x1b[1m\x1b[?4ma\x1b[?996nb\x1b[1;2;3A\xed\x95", b"\x9cc\x1b[?1001r\x1b[3", b"1md\x1b[6n"): # (a letter, then a color cut in two)
      stream.feed(data)
    a, d = vt.buffer[0][0], vt.buffer[0][5]
    check(f"{name}: it is passed over, what follows is there", (vt.display[0].rstrip(), a.bold, a.underscore, d.fg) == ("ab\ud55ccd", True, False, "red"), (vt.display[0], a, d))
    check("…and what it can answer it answers", told == ([b"\x1b[1;7R"] if "terminal" in name else []), told)
    for data in (b"\r\x1b[J\x1bP+q436f\x1b\\a\x1b", b"P+q6b75", b"\x1b", b"\\b"):
      stream.feed(data)
    check(f"{name}: what vim asks about the keys is not drawn, also when it is read in parts", vt.display[0].rstrip() == "ab", vt.display[0])
    stream.feed(b"\r\x1b[J\x1bPnever ended\x1b[31mc\x1b_nor this\x07d")
    check("…one that does not end takes no more than up to the next sequence", (vt.display[0].rstrip(), vt.buffer[0][0].fg) == ("cd", "red"), vt.display[0])
    for data in (b"\r\x1b[Ja\x1b[0%m\x1b[", b"!", b"pb\x1b[1\"qc\x1b[<ud\x1b[=5", b"\bue\x1b[3\x1b[1mf"):
      stream.feed(data)
    check("a sequence with a mark in it, and one that another cuts off: nothing of them is drawn", (vt.display[0].rstrip(), vt.buffer[0][4].bold) == ("abcef", True), vt.display[0])
    stream.feed(b"\x1b[m\r\x1b[J\x1b[4:3ma\x1b[4:0mb\x1b[38:2::255:0:0mc\x1b[>4;2md\x1b[>ue")
    check("…a wavy line under a text, a color with colons, what a program says of its keys (>): no letter, line or place of the cursor comes of it",
          vt.display[0].rstrip() == "abcde" and not vt.buffer[0][3].underscore, (vt.display[0], vt.buffer[0][3]))


def test_several_lines_moved_at_once(check):
  """tmux and htop showed wrong rows (ESC[nS and ESC[nT were passed over), and lines that were deleted twice in one place left the old
  one there: nano showed a pasted script with other lines than it saved, clear cleared nothing in tmux"""
  for name, vt, stream, _ in screens():
    vt.resize(6, 12)
    rows = lambda: [r.rstrip() for r in vt.display]
    stream.feed(b"1\r\n2\r\n3\r\n4\r\n5\r\n6\x1b[2;5r\x1b[3;2H\x1b[2S")
    check(f"{name}: lines go up in a region, the cursor stays", (rows(), vt.cursor.y, vt.cursor.x) == (["1", "4", "5", "", "", "6"], 2, 1), (rows(), vt.cursor.y, vt.cursor.x))
    stream.feed(b"\x1b[T\x1b[?1;1;0S\x1b[1;1;1;1;1T")
    check("…down; what is about pictures and the mouse moves none", (rows(), vt.cursor.y, vt.cursor.x) == (["1", "", "4", "5", "", "6"], 2, 1), (rows(), vt.cursor.y, vt.cursor.x))
    at = []
    for data in (b"\x1b[3;4r\x1b[2;1H\x1bM", b"\x1b[A", b"\x1b[5;1H\n", b"\x1b[3B", b"\x1b[3A", b"\x1b[r"):
      stream.feed(data)
      at.append(vt.cursor.y)
    check("the cursor above and below the region is not drawn into it; the region goes: it is at the top", at == [0, 0, 5, 5, 2, 0], at)
    regions = []
    for data in (b"\x1b[;r", b"\x1b[1;r", b"\x1b[0;0r", b"\x1b[r", b"\x1b[3r", b"\x1b[;3r", b"\x1b[4;4r", b"\x1b[5;2r", b"\x1b[7;9r"):
      for before in (b"\x1b[2;4r", b"\x1b[r"):
        stream.feed(before + b"\x1b[3;3H" + data)
        top, bottom = vt.margins or (0, 5)
        regions.append((top + 1, bottom + 1, vt.cursor.y + 1, vt.cursor.x + 1))
    check("a region that is taken back, or given in part; what is none changes nothing",
          regions == [(1, 6, 1, 1)] * 8 + [(3, 6, 1, 1)] * 2 + [(1, 3, 1, 1)] * 2 + [(2, 4, 3, 3), (1, 6, 3, 3)] * 3, regions)
    stream.feed(b"\x1b[r\x1b[S")
    check("lines go up on the whole screen, none into the history", rows() == ["", "4", "5", "", "6", ""] and not getattr(vt, "history", None), rows())
    stream.feed(b"\x1b[H\x1b[J1\r\n2\r\n3\r\n4\r\n5\r\n6\x1b[2H\x1b[M\x1b[3M")
    check("lines are deleted twice: blank ones come up", rows() == ["1", "6", "", "", "", ""], rows())
    stream.feed(b"\x1b[99999S")
    check("more of them than there are: the screen is empty", rows() == [""] * 6, rows())


def test_a_letter_so_many_times_and_lines_as_letters(check):
  """In a shell that is not set to UTF-8 watch said 20 for 20000000, and a box was made of the letters l, q and x"""
  for name, vt, stream, _ in screens():
    vt.resize(6, 12)
    rows = lambda: [r.rstrip() for r in vt.display]
    stream.feed(b"2\x1b[1m0\x1b[6b\x1b[m of\r\n\xed\x95\x9c\x1b[2b|\r\n\x1b(0lq\x1b[2bk\x1b(B qx\r\n\x1b(")
    stream.feed(b"0x\x1b(Bx\x1b[4b\x1b[2b")
    check(f"{name}: a letter so many times, a wide one too; lines as letters, also when that is cut in two",
          rows() == ["20000000 of", "\ud55c\ud55c\ud55c|", "\u250c\u2500\u2500\u2500\u2510 qx", "\u2502xxxxxxx", "", ""] and vt.buffer[0][7].bold, rows())
    stream.feed(b"\x1b[H\x1b[J\x1b[5bab\x1b[999999999b")
    check("…a number that no program means: the screen is full, no more", rows()[1:5] == ["b" * 12] * 4, rows())


def test_which_terminal_it_is(check):
  """Emacs asks that as it starts, and waited 2 s for the answer; tmux asks it too, and typed 6c, the end of the answer to another
  question, at its prompt"""
  for name, vt, stream, told in screens():
    for data in (b"\x1b[>c", b"\x1b[>0c", b"\x1b[>", b"0c", b"\x1b[>1c\x1b[=c\x1b[>0q"):
      stream.feed(data)
    answers = [b"\x1b[>0;100;0c"] * 3 if "terminal" in name else []
    check(name + (" answers" if answers else " says nothing"), told == answers, told)


def test_a_picture_with_a_wide_letter_at_the_edge(check):
  """The holder draws what a view shows that is narrower than the app: half a letter, which the terminal takes to the next line, and in the
  last row the whole picture went up by one"""
  vt, stream = holder.make_shadow(12, 3)
  stream.feed("first\r\nab\r\n0123456789\ud55c".encode())
  view, seen = make_vt_screen(11, 3, None)
  seen.feed(holder.render(vt, 11, 3).encode())
  check("a blank stands there", [r.rstrip() for r in view.display] == ["first", "ab", "0123456789"], view.display)
  view, seen = make_vt_screen(12, 3, None)
  seen.feed(holder.render(vt, 12, 3).encode())
  check("…as wide as the app: the letter", view.display[2].rstrip() == "0123456789\ud55c", view.display)
  vt.resize(3, 11)
  stream.feed(b"\x1b[3;11Hx\x1b[H")
  vt.resize(3, 14)
  stream.feed(b"\x1b[3;13Hz")
  check("a letter over its first half, while the second one is beyond the edge: nothing is left of it", [vt.buffer[2][x].data for x in (10, 11, 12)] == ["x", " ", "z"], vt.display[2])


def test_a_full_screen_program_leaves_its_colours(check):
  """vim with a colour scheme ends without taking its colours back, and the shell went on in them"""
  for name, vt, stream, _ in screens():
    stream.feed(b"\x1b[1;32m$ \x1b[mvim\r\n\x1b[?1049h\x1b[H\x1b[2J\x1b[38;5;231m\x1b[48;5;236mtext\x1b[>4;m\x1b[?1049l$ ")
    after = vt.buffer[1][0]
    check(f"{name}: the prompt after vim", (after.data, after.fg, after.bg, after.bold) == ("$", "default", "default", False), after)


def test_gnu_screen(check):
  """GNU screen (and tput init) says "no 132 columns" as it starts and as it ends: the lines of the shell were gone, for good"""
  for name, vt, stream, _ in screens():
    init = b"\x1b[!p\x1b[?3;4l\x1b[4l\x1b>"
    stream.feed(b"\x1b[?3h1\r\n$ screen\r\n" + init + b"\x1b[?1049h\x1b[H$ exit\x1b[?1049l" + init + b"$ \x1b[?3h")
    check(name, [r.rstrip() for r in vt.display] == ["1", "$ screen", "$"] and vt.columns == 12, vt.display)


def test_a_letter_without_a_width_on_the_screen(check):
  """All that stood behind it was not drawn, up to the next color or the end of the line"""
  for name, vt, stream, _ in screens():
    for what, typed, want in (
      ("a sign that is asked for as a picture", "\u26a0\ufe0f low", "\u26a0 low"),
      ("smileys with joiners", "\U0001f468\u200d\U0001f469\u200d\U0001f467 a", "\U0001f468\U0001f469\U0001f467 a"),
      ("a control character", "a\x01b", "ab"),
      ("a mark goes on its letter", "e\u0301a", "\u00e9a"),
      ("…also on a wide one, which goes with a backspace", "\u304b\u3099\u304b\u3099\b \ba", "\u304c a"),
      ("…and at the end of a line", "0123456789ae\u0301", "0123456789a\u00e9"),
      ("vowel signs", "\u0e17\u0e35\u0e48 \u0915\u093f a", "\u0e17\u0e35\u0e48 \u0915\u093f a"),
      ("syllables in parts, as a Mac names its files", "\u1112\u1161\u11ab\u1100\u1173\u11af.txt", "\ud55c\uae00.txt"),
    ):
      stream.feed(b"\r\x1b[J" + typed.encode())
      check(f"{name}: {what}", vt.display[0].rstrip() == want, vt.display[0])
