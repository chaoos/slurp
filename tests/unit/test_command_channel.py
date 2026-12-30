"""The command channel of a connection (cluster/remote.py's RemoteSSH) against a local sh in place of ssh: big results are
read in one go, a text of any length is written, whole or not at all"""
import contextlib
import glob
import os
import pty
import resource
import shutil
import signal
import sys
import threading
import time
import types

import pytest

from slurp.cluster import remote


FAKE_SSH = """import os, queue, subprocess, sys, threading, time
line = {line}
shell = subprocess.Popen(["/bin/sh", "-c", sys.argv[-1]], stdin=subprocess.PIPE if line else None, stdout=subprocess.PIPE if "down" in line else None, start_new_session=True)
if "down" in line:
  def give():
    gone = 0
    while data := os.read(shell.stdout.fileno(), 8192):
      time.sleep(len(data) / line["down"])
      gone += len(data)
      while gone > line.get("stops", gone):
        time.sleep(1)
      os.write(1, data)
  threading.Thread(target=give).start()
if line:
  taken, came = queue.Queue(line.get("takes", 2 << 20) // 8192 + 1), 0
  def take():
    while data := os.read(0, 8192):
      taken.put(data)
    taken.put(b"")
  threading.Thread(target=take, daemon=True).start()
  while data := taken.get():
    came += len(data)
    if came > line.get("ends", came):
      break
    while came > line.get("dies", came):
      time.sleep(1)
    time.sleep(len(data) / line.get("rate", 1e12))
    shell.stdin.write(data)
    shell.stdin.flush()
  shell.stdin.close()
sys.exit(shell.wait())
"""


@pytest.fixture
def channel(tmp_path, monkeypatch, request):
  """A connection whose ssh is a script that runs its last argument here (no sshd, no network), without a terminal as on a login
  node. Its parameter is the line to it: after how many bytes that "ends" or "dies" (nothing comes through any more), its "rate" a second,
  that of what comes "down", after how many bytes that "stops", how much ssh "takes" in before it has sent it (as the real one: 2 MB)"""
  fake = tmp_path / "bin"
  fake.mkdir()
  (fake / "ssh.py").write_text(FAKE_SSH.format(line=getattr(request, "param", {})))
  (fake / "ssh").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}/ssh.py" "$@"\n')
  (fake / "ssh").chmod(0o755)
  monkeypatch.setenv("PATH", f"{fake}:{os.environ['PATH']}")
  monkeypatch.setattr(remote, "ui_thread_remote_calls", []) # (the commands of the test run on the main thread)
  master, tty = pty.openpty()
  c = remote.RemoteSSH("nowhere.invalid")
  c.spawn(tty)
  end = time.monotonic() + 20
  while not c.ready and time.monotonic() < end:
    time.sleep(0.02)
  assert c.ready, (c.state, c.error) # (else every command would wait minutes for the login)
  yield c
  if hasattr(request, "param"):
    c.kill_session() # (a line that is dead: a test that fails does not wait for it)
  c.close()
  os.close(master)
  os.close(tty)


def test_a_big_result(check, channel):
  size = 40 << 20
  t = time.process_time()
  res = channel.run(["sh", "-c", f"head -c {size} /dev/zero | tr '\\0' x; echo done >&2; exit 3"], quiet=True)
  spent = time.process_time() - t
  check("40 MB: all of it, its errors and its exit code", len(res.stdout) == size and res.stdout.strip("x") == "" and
        res.stderr == "done\n" and res.returncode == 3, (len(res.stdout), res.stderr, res.returncode))
  check("the result after it is its own", channel.run(["echo", "next"]).stdout == "next\n")
  check("read without copying what came before with every chunk (CPU; it was 4 to 7 s)", spent < 2.5, spent)


def test_many_commands(check, channel, tmp_path):
  """Many commands of one request: only some at a time, each with its own result, in the order asked"""
  running = tmp_path / "running"
  running.mkdir()
  one = f'touch {running}/$1; ls {running} | wc -l; sleep 0.02; rm {running}/$1; echo "n$1"; exit $(($1 % 3))'
  t = time.monotonic()
  res = channel.run_many([(["sh", "-c", one, "sh", str(i)], None, None) for i in range(300)], timeout=60, quiet=True)
  took = time.monotonic() - t
  check("300 commands: each its own answer", [r.stdout.split()[1] for r in res] == [f"n{i}" for i in range(300)]
        and [r.returncode for r in res] == [i % 3 for i in range(300)])
  most = max(int(r.stdout.split()[0]) for r in res)
  check("never more than AT_ONCE at the same time", 1 < most <= remote.AT_ONCE, most)
  check("done soon (all at once they wait for each other: minutes)", took < 30, took)


def test_a_slow_command_does_not_cost_the_others(check, channel):
  """No answer in time: only the commands without one failed, and they are stopped"""
  res = channel.run_many([(["echo", "a"], None, None), (["sleep", "31.4159"], None, None), (["echo", "c"], None, None)], timeout=1.5, quiet=True)
  check("the others keep their results", [(r.returncode, r.stdout) for r in res] == [(0, "a\n"), (255, ""), (0, "c\n")], res)
  check("the slow one: says why", "no answer from nowhere.invalid within 1.5 s" in res[1].stderr, res[1].stderr)
  check("the channel goes on", channel.run(["echo", "next"]).stdout == "next\n")
  end = time.monotonic() + 5
  while (left := os.popen("pgrep -f '^sleep 31.4159'").read()) and time.monotonic() < end:
    time.sleep(0.1)
  check("it was stopped", not left, left)


def test_a_command_in_a_message(check):
  check("short: as it is", remote.brief(["sacct", "-j", "12", "-P"]) == "sacct -j 12")
  check("with thousands of ids: cut (the warning becomes a notification)", len(remote.brief(["sacct", "-j", ",".join(map(str, range(9999)))])) == 201)


def test_a_session_that_ends_while_a_command_runs(check, channel):
  """The shell on the login node removes its folder as it ends. What waits there for a command ends with that command: it tried to
  write the result into that folder, 100 times a second, for good (and held the session's output open: its end was not seen)"""
  runs = os.path.join(channel.socket_dir, "runs")
  threading.Thread(target=lambda: channel.run(["sh", "-c", 'echo $$ > "$0"; sleep 1.5', runs], quiet=True, retry=False), daemon=True).start()
  end = time.monotonic() + 20
  while not (os.path.exists(runs) and open(runs).read().strip()) and time.monotonic() < end:
    time.sleep(0.02)
  channel.proc.stdin.close() # (the connection is gone)
  time.sleep(0.5)
  check("the command goes on", channel.ready)
  end = time.monotonic() + 20
  while channel.ready and time.monotonic() < end:
    time.sleep(0.05)
  check("it is done: nothing is left there", not channel.ready, channel.state)


def test_a_session_that_is_killed(check, channel, tmp_path):
  """…and one that cannot remove its folder (killed, or no process can be started any more): what waits for its turn there ends too"""
  shell, runs = tmp_path / "shell", tmp_path / "runs"
  channel.send(f'echo $$ >"{shell}"; echo "$d" >>"{shell}"\n')
  threading.Thread(target=lambda: channel.run(["sh", "-c", 'echo $$ > "$0"; sleep 1.5', str(runs)], quiet=True, retry=False), daemon=True).start()
  end = time.monotonic() + 20
  while not (runs.exists() and runs.read_text().strip()) and time.monotonic() < end:
    time.sleep(0.02)
  pid, folder = shell.read_text().split()
  os.rename(f"{folder}/turn", f"{folder}/0.l") # (it is the turn of one that has ended as well)
  os.kill(int(pid), signal.SIGKILL)
  while channel.ready and time.monotonic() < end:
    time.sleep(0.05)
  check("nothing goes on there", not channel.ready and os.path.isdir(folder), channel.state)
  shutil.rmtree(folder)


def test_the_folder_goes_with_the_session(check, channel, tmp_path):
  """What waits for its turn there writes a file into the folder just as rm is at it: the folder stayed in the login node's /tmp then, mostly
  empty (with 60 commands under way 28 of 80 times)"""
  session, rm = tmp_path / "session", tmp_path / "bin" / "rm"
  channel.send(f'echo "$d" >"{session}"\n')
  channel.run(["true"])
  folder = session.read_text().strip()
  rm.write_text(f"""#!/bin/sh
[ "$1" = -rf ] || exec {shutil.which("rm")} "$@"
shift
for f; do
  {shutil.which("rm")} -rf "$f"/*
  printf '' >"{folder}/turn"
  rmdir "$f"
done 2>/dev/null
""")
  rm.chmod(0o755)
  there = os.path.isdir(folder)
  channel.proc.stdin.close() # (the connection is gone)
  end = time.monotonic() + 20
  while (channel.ready or glob.glob(f"{folder}*")) and time.monotonic() < end:
    time.sleep(0.05)
  left = glob.glob(f"{folder}*")
  check("nothing of it is left", there and not left, (there, left))
  for f in left:
    shutil.rmtree(f)


@pytest.mark.parametrize("when", ["before its input ends", "while the folder is renamed"])
def test_a_session_that_is_told_to_end(check, channel, tmp_path, when):
  """A signal to the shell there (an administrator's, or systemd's at the end of a login): its folder stayed. dash and bash take the exit of the
  signal's trap before the first command of the one at the end; the other came between the renaming and rm"""
  shell, mv = tmp_path / "shell", tmp_path / "bin" / "mv"
  channel.send(f'echo $$ >"{shell}"; echo "$d" >>"{shell}"\n')
  channel.run(["true"])
  pid, folder = shell.read_text().split()
  if when == "before its input ends":
    os.kill(int(pid), signal.SIGTERM)
  else:
    mv.write_text(f"""#!/bin/sh
kill -TERM {pid}
exec {shutil.which("mv")} "$@"
""")
    mv.chmod(0o755)
  channel.proc.stdin.close() # (the connection is gone)
  end = time.monotonic() + 20
  while (channel.ready or glob.glob(f"{folder}*")) and time.monotonic() < end:
    time.sleep(0.05)
  left = glob.glob(f"{folder}*")
  check("nothing of it is left", not channel.ready and not left, (channel.state, left))
  for f in left:
    shutil.rmtree(f)


def test_what_has_ended_there(check, channel, tmp_path):
  """Where sh is dash (Debian, Ubuntu) each command stayed there as an ended process until the session ended: 5,500 a day in a tab that does
  nothing, and they count against the number of processes a user may have (at that the session ended, with every shell of the tab)"""
  shell = tmp_path / "shell"
  channel.send(f'echo $$ >"{shell}"\n') # (first: a command of its own lets it look for what has ended)
  for n in range(40):
    channel.run(["true"])
  there = channel.run(["ps", "-o", "stat=", "--ppid", shell.read_text().strip()]).stdout.split()
  check("nothing is left of it", len(there) < 6, there)


def test_an_answer_that_is_not_all_utf8(check, channel):
  """One job in a folder of an old name, and the tab Local had no job list (over SSH it had)"""
  for where, connection in (("over SSH", channel), ("here", None)):
    said = remote.run_with(connection, lambda: remote.run_cmd(["sh", "-c", "printf '/home/M\\374ller\\n'; printf 'M\\374ller' >&2"]))
    check(where, (said.stdout, said.stderr) == ("/home/M\N{REPLACEMENT CHARACTER}ller\n", "M\N{REPLACEMENT CHARACTER}ller"), said)


def write(channel, path, text, **how):
  """The text into the file, over the connection (None: here) -> why not"""
  try:
    remote.run_with(channel, lambda: remote.fs_write(str(path), text, **how))
  except OSError as e:
    return str(e) or type(e).__name__


def test_a_long_text_written(check, channel, tmp_path):
  """A text longer than one argument of a command may be (128 KiB, as base64: from 96 KB on Save failed, "Argument list
  too long"): written whole, into the file that is there; what fails leaves the file as it was, and nothing behind"""
  temp = tmp_path / "tmp"
  temp.mkdir()
  path, link, new = tmp_path / "job.sh", tmp_path / "link.sh", tmp_path / "new.sh"
  channel.send(f"export TMPDIR={temp} text=1 old=1\n") # (a login may export any name: the text was handed to each command as that one)
  path.write_text("old\n")
  path.chmod(0o750)
  link.symlink_to(path)
  for size in (0, 1, 70_000, 98304, 3 << 20, 5):
    text = ("srun ./app é → \\ ' \" $HOME `x` %s\n" * (size // 30 + 1)).encode()[:size].decode(errors="ignore")
    said = write(channel, link, text)
    check(f"{size} bytes: as they are", said is None and path.read_bytes() == text.encode(), (said, path.stat().st_size, len(text.encode())))
  check("…through the link, with the rights it had, nothing left behind", link.is_symlink() and path.stat().st_mode & 0o777 == 0o750
        and not list(temp.iterdir()), list(temp.iterdir()))
  long = "x" * 200_000
  check("a new file (exclusive)", write(channel, new, long, exclusive=True) is None and new.read_text() == long)
  for text in ("y" * 200_000, "y"):
    said = write(channel, new, text, exclusive=True)
    check("…that exists: it fails, the file as it was", said and new.read_text() == long, said)
  channel.send(f'ls "$d" > "{temp}/session"\n')
  channel.run(["true"])
  left = [name for name in (temp / "session").read_text().split() if name.startswith("text.") or name.endswith(".when")]
  check("…nor in the session's folder (parts of the texts, the file's time)", not left, left)
  check("no directory for it: why", "none" in (write(channel, tmp_path / "none" / "a.sh", "x") or ""))
  check("a text that cannot be encoded: the file is not touched", isinstance(_raises(lambda: write(channel, new, "\ud83d")), UnicodeEncodeError)
        and new.read_text() == long)


@pytest.mark.parametrize("channel, size", [({"ends": 30_000}, 45_000), ({"ends": 80_000}, 900_000), ({"ends": 800_000}, 900_000)], indirect=["channel"])
def test_a_connection_that_ends_in_the_middle_of_a_text(check, channel, size, tmp_path):
  """The shell gets the text's beginning, then the end of its input: nothing of it is written, and it is said at once (it
  was written after the reconnect, minutes later, over what the file had become meanwhile)"""
  path = tmp_path / "job.sh"
  path.write_text("old\n")
  said = []
  saving = threading.Thread(target=lambda: said.append(write(channel, path, "x" * size)), daemon=True)
  saving.start()
  saving.join(20)
  check("said at once", said and "lost" in said[0], said)
  end = time.monotonic() + 5
  while channel.ready and time.monotonic() < end:
    time.sleep(0.05)
  time.sleep(0.3)
  check("the file as it was", not channel.ready and path.read_text() == "old\n", (channel.state, path.stat().st_size))


@pytest.mark.parametrize("channel", [{"rate": 400_000}], indirect=True)
def test_a_long_text_over_a_slow_line(check, channel, monkeypatch, tmp_path):
  """The heartbeat's answer comes after all that was sent before it: a line that takes long for a text is not dead (it was given up in
  the middle of it, each time, and with it every shell of the tab)"""
  monkeypatch.setattr(remote, "PING_INTERVAL", 0.01)
  monkeypatch.setattr(remote, "PING_DEAD", 1.5) # (what is under way before the heartbeat's own takes 2 to 3 s)
  path, waited = tmp_path / "job.sh", []
  saving = threading.Thread(target=lambda: waited.append(write(channel, path, "x" * (3 << 19))), daemon=True)
  t = time.monotonic()
  saving.start()
  while saving.is_alive() and time.monotonic() - t < 40:
    waited.append(channel.responding() or 0)
    time.sleep(0.02)
  took = time.monotonic() - t
  check("written", waited[-1] is None and path.stat().st_size == 3 << 19, (waited[-1], channel.error))
  check("…over the connection there was; it is not said to be without an answer", took > 3 and channel.ready and channel.generation == 1
        and max(waited[:-1]) < 1, (took, channel.state, channel.generation, max(waited[:-1])))


@pytest.mark.parametrize("channel", [{"down": 400_000}], indirect=True)
def test_a_long_answer_over_a_slow_line(check, channel, monkeypatch):
  """What comes of it is a sign of life, before all of it is there: the line was given up in the middle of it, and with it every shell"""
  monkeypatch.setattr(remote, "PING_INTERVAL", 0.01)
  monkeypatch.setattr(remote, "PING_DEAD", 1.5)
  got, waited = [], []
  reading = threading.Thread(target=lambda: got.append(channel.run(["head", "-c", str(3 << 19), "/dev/zero"], retry=False)), daemon=True)
  t = time.monotonic()
  reading.start()
  while reading.is_alive() and time.monotonic() - t < 40:
    waited.append(channel.responding() or 0)
    time.sleep(0.02)
  took = time.monotonic() - t
  check("all of it, over the connection there was", got and len(got[0].stdout) == 3 << 19 and channel.ready and channel.generation == 1, (channel.state, channel.error, got and len(got[0].stdout)))
  check("…which is not said to be without an answer", took > 3 and max(waited) < 1, (took, max(waited)))


def ask(channel, argv, timeout):
  """-> (how long its output is, or why there is none; after how many seconds)"""
  t = time.monotonic()
  try:
    said = len(channel.request([(argv, None, None)], timeout=timeout, retry=False)[0][1])
  except (OSError, EOFError) as e:
    said = str(e)
  return said, time.monotonic() - t


@pytest.mark.parametrize("channel", [{"down": 100_000}], indirect=True)
def test_a_time_limit_and_the_way_of_an_answer(check, channel):
  """A part of a download is 4 MB, for which it had 2 minutes: below 35 KB a second none came. The limit is the command's: the time in which
  a result comes does not count, also not for the one that waits behind it"""
  got = {}
  long = threading.Thread(target=lambda: got.update(long=ask(channel, ["head", "-c", "500000", "/dev/zero"], 2)), daemon=True)
  long.start()
  time.sleep(1)
  got["behind it"] = ask(channel, ["echo", "yes"], 2)
  long.join(20)
  check("all of it, and what waited behind it", got["long"][0] == 500_000 and got["long"][1] > 4 and got["behind it"][0] == 4, got)
  said, took = ask(channel, ["sleep", "20"], 2)
  check("a command that takes longer is given up as ever", "within 2 s" in str(said) and took < 4 and channel.ready, (said, took))


@pytest.mark.parametrize("channel", [{"down": 1_000_000, "stops": 300_000}], indirect=True)
def test_a_line_that_dies_in_the_middle_of_an_answer(check, channel):
  """…nor is it waited for when nothing more of it comes"""
  got = []
  asking = threading.Thread(target=lambda: got.append(ask(channel, ["head", "-c", "500000", "/dev/zero"], 2)), daemon=True)
  asking.start()
  asking.join(10)
  check("given up", got and "within 2 s" in str(got[0][0]), got)


@pytest.mark.parametrize("channel", [{"dies": 300_000}, {"dies": 300_000, "takes": 0}], indirect=True)
def test_a_line_that_dies_in_the_middle_of_a_text(check, channel, monkeypatch, tmp_path):
  """Nothing comes through any more, and nobody says so: it is given up as when nothing is sent (the heartbeat waited for good until the
  text was sent), whether ssh still takes in what is sent or not"""
  monkeypatch.setattr(remote, "PING_INTERVAL", 0.5)
  monkeypatch.setattr(remote, "PING_DEAD", 1)
  path, said = tmp_path / "job.sh", []
  path.write_text("old\n")
  saving = threading.Thread(target=lambda: said.append(write(channel, path, "x" * (3 << 20))), daemon=True)
  t = time.monotonic()
  saving.start()
  saving.join(20)
  check("said, soon, the file as it was", said and "lost" in said[0] and time.monotonic() - t < 10 and path.read_text() == "old\n", (said, time.monotonic() - t))


@pytest.mark.parametrize("channel", [{"dies": 300_000, "takes": 0}], indirect=True)
def test_disconnect_on_a_line_that_died(check, channel, tmp_path):
  """…while a text is being sent: it ends (it waited until that was sent: slurp hung)"""
  said = []
  saving = threading.Thread(target=lambda: said.append(write(channel, tmp_path / "job.sh", "x" * (3 << 20))), daemon=True)
  saving.start()
  end = time.monotonic() + 20
  while not channel.write_lock.locked() and time.monotonic() < end:
    time.sleep(0.01)
  time.sleep(0.5)
  closing = threading.Thread(target=channel.close, daemon=True)
  closing.start()
  closing.join(10)
  saving.join(10)
  check("closed; the text was not sent", not closing.is_alive() and said and said[0], (closing.is_alive(), said))


def test_a_save_that_nobody_waits_for_any_more(check, channel, tmp_path):
  """The script view was closed while Save was on its way: the file has the new text, or the old one (it had the new one with the rest
  of the old one behind it: the shell was stopped between the two)"""
  path, writes = tmp_path / "job.sh", tmp_path / "writes"
  old = "#!/bin/bash\nsrun ./prepare\n" * 40 + "rm -rf ./old_results\n"
  path.write_text(old)
  slow = tmp_path / "bin" / "dd"
  slow.write_text(f'#!/bin/sh\ncase "$*" in *bs=64k*) : > "{writes}"; sleep 1;; esac\nexec {shutil.which("dd")} "$@"\n')
  slow.chmod(0o755)
  abort = threading.Event()
  def save():
    with contextlib.suppress(remote.Cancelled):
      remote.run_with(channel, lambda: remote.fs_write(str(path), "#!/bin/bash\nsrun ./main\n"), abort)
  saving = threading.Thread(target=save, daemon=True)
  saving.start()
  end = time.monotonic() + 20
  while not writes.exists() and time.monotonic() < end:
    time.sleep(0.02)
  abort.set()
  saving.join(10)
  stopped = path.read_text() == old
  while path.read_text() == old and time.monotonic() < end:
    time.sleep(0.05)
  time.sleep(0.5)
  check("stopped while it was written: all of it, and no more", stopped and path.read_text() == "#!/bin/bash\nsrun ./main\n", (stopped, path.read_text()))


@contextlib.contextmanager
def no_room(channel, n):
  """Files get no longer than n bytes, as where a disk is full or a quota reached"""
  soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
  if channel is not None:
    channel.send(f"trap '' XFSZ; ulimit -S -f {n // 1024}\n") # (512 or 1024 bytes each, by the shell)
  else:
    resource.setrlimit(resource.RLIMIT_FSIZE, (n, hard))
  try:
    yield
  finally:
    if channel is not None:
      channel.send("ulimit -S -f unlimited\n")
    else:
      resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))


@pytest.mark.parametrize("channel", [{"down": 100_000}], indirect=True)
def test_an_answer_nobody_waits_for(check, channel):
  """A command that prints for good, stopped at its time limit: what it had printed until then is not sent. Every other command of the tab
  waited for it (100 MB: some minutes)"""
  said, _ = ask(channel, ["sh", "-c", "head -c 3000000 /dev/zero; exec sleep 100"], 1.5)
  check("no answer in time", "no answer" in str(said), said)
  said, took = ask(channel, ["echo", "next"], 20)
  check("the next one is answered at once (it was 30 s)", said == 5 and took < 5, (said, took))


def test_no_room_for_an_answer(check, channel):
  """The disk of the login node's /tmp is almost full: an answer was cut short there, and those that came next were taken for its rest: a
  file one downloaded had them in it, and nobody said so"""
  zeros = lambda n: ["head", "-c", str(n), "/dev/zero"]
  with no_room(channel, 30_720):
    ((code, some, _),) = channel.request([(zeros(100_000), None, None)], timeout=10, retry=False)
    check("one there is no room for: what there is of it, and that it failed", code and 10_000 < len(some) < 100_000 and not some.strip(b"\0"), (code, len(some)))
    whole, after = channel.request([(zeros(len(some)), None, None), (["echo", "yes"], None, None)], timeout=10, retry=False)
    check("one that just fits: all of it, and the next one", whole[:2] == (0, some) and after[:2] == (0, b"yes\n"), (whole[0], len(whole[1]), after))


def test_an_answer_there_was_no_room_for(check, channel, tmp_path):
  """Many a program does not see that (squeue ends as if all of its list were written): what there is of it is not taken for all"""
  folder = channel.request([(["sh", "-c", 'printf %s "$d"'], None, None, "")])[0][1].decode()
  os.mkdir(f"{folder}/{channel.next_id}.t") # (nothing can be written there after the next one: as on a disk without room)
  (code, said, why), after = channel.request([(["echo", "some of it"], None, None), (["echo", "yes"], None, None)], timeout=10, retry=False)
  check("it has failed: why", (code, said, why.decode()) == (255, b"", remote.NO_ROOM), (code, said, why))
  check("the next one is answered", after == (0, b"yes\n", b""), after)
  os.rmdir(f"{folder}/{channel.next_id - 2}.t")
  end = time.monotonic() + 5
  while len(os.listdir(folder)) > 1 and time.monotonic() < end:
    time.sleep(0.02)
  check("nothing is left of them there", os.listdir(folder) == ["turn"], os.listdir(folder))
  for text, name, why in ("new", "job.sh", None), ("newer", "gone/job.sh", remote.NO_ROOM): # (a file one writes prints nothing: over what is in it there may be room)
    os.mkdir(f"{folder}/{channel.next_id}.t")
    said = write(channel, tmp_path / name, text)
    check(f"{name}: written, or why not", said == why and (why or (tmp_path / name).read_text() == text), said)


def test_no_new_file_can_be_made(check, channel, tmp_path):
  """A disk without a free inode (XFS: without a block) takes no new file, link or folder. The answers waited for each other for good there,
  the connection was given up after a minute, and every shell with it: now they come (that there is no room left)"""
  for name in ("ln", "mkdir"):
    tool = tmp_path / "bin" / name
    tool.write_text('#!/bin/sh\necho "No space left on device" >&2\nexit 1\n')
    tool.chmod(0o755)
  channel.send('printf() { [ "$1" ] || { rm -f "$d/turn"; return 1; }; command printf "$@"; }\n') # (the session's own shell: neither)
  for text in ("one", "two", "three"):
    said, took = ask(channel, ["echo", text], 10)
    check(f"{text}: its answer", said == len(text) + 1, (said, took))


def test_an_answer_that_is_cut_short(check, channel, tmp_path):
  """…or by a login node that can start no more processes: the session is given up, nobody gets what is another one's"""
  head, cut = tmp_path / "bin" / "head", tmp_path / "cut"
  head.write_text(f'#!/bin/sh\n[ ! -e "{cut}" ] || {{ rm "{cut}"; exit 1; }}\nexec {shutil.which("head")} "$@"\n')
  head.chmod(0o755)
  got = {}
  def one(name, argv):
    got[name] = ask(channel, argv, 10)[0]
  one("before", ["echo", "yes"])
  cut.write_text("")
  asking = threading.Thread(target=one, args=("cut", ["echo", "one"]), daemon=True)
  asking.start()
  end = time.monotonic() + 10
  while cut.exists() and time.monotonic() < end:
    time.sleep(0.02)
  time.sleep(0.2)
  one("next", ["echo", "two"])
  asking.join(10)
  check("both are told that the connection is lost", got["before"] == 4 and all("cut short" in str(got.get(name)) for name in ("cut", "next")) and not channel.ready, (got, channel.state))


def test_no_process_for_an_answer(check, channel, tmp_path):
  """A login node that can start no more processes: how long an answer is cannot be counted. It has failed (it was one that printed nothing: an
  empty job list)"""
  count, fails = tmp_path / "bin" / "wc", tmp_path / "fails"
  count.write_text(f'#!/bin/sh\n[ ! -e "{fails}" ] || {{ rm "{fails}"; exit 126; }}\nexec {shutil.which("wc")} "$@"\n')
  count.chmod(0o755)
  one = lambda: channel.request([(["echo", "a job"], None, None)], timeout=10, retry=False)[0]
  check("before", one() == (0, b"a job\n", b""))
  fails.write_text("")
  code, said, why = one()
  check("it has failed: why", (code, said, why.decode()) == (255, b"", remote.NO_PROCESS), (code, said, why))
  check("the next one", one() == (0, b"a job\n", b""))


def test_a_command_that_leaves_something_behind(check, channel, tmp_path):
  """What it left running writes into its output still, while that is on its way: what it had written as it ended is the answer"""
  for name in ("head", "cat"):
    tool = tmp_path / "bin" / name
    tool.write_text(f'#!/bin/sh\nfor f; do [ ! -e "$f" ] || echo late >>"$f"; done\nexec {shutil.which(name)} "$@"\n')
    tool.chmod(0o755)
  one, two, three = channel.request([(["sh", "-c", "echo out; echo err >&2"], None, None), (["true"], None, None), (["echo", "yes"], None, None)], timeout=10, retry=False)
  check("each has its own", (one, two[:2], three[:2]) == ((0, b"out\n", b"err\n"), (0, b""), (0, b"yes\n")), (one, two, three))


@pytest.mark.parametrize("where", ["over SSH", "here"])
def test_no_room_for_a_text(check, channel, tmp_path, where):
  """A full disk or a quota that is reached: the file has its old text (it had the beginning of the new one, or nothing)"""
  path, new = tmp_path / "job.sh", tmp_path / "new.sh"
  over = channel if where == "over SSH" else None
  old = "#!/bin/bash\n" + "srun ./a é\n" * 900 + "echo the end\n"
  path.write_text(old)
  os.utime(path, ns=(1_700_000_000_123_456_789,) * 2)
  with no_room(over, 30_720):
    for size in (32_000, 60_000): # (the longer one goes in parts: there is no room for those either)
      said = write(over, path, "new " * (size // 4))
      check(f"{size} bytes: said why, the file as it was", said and "too large" in said and path.read_text() == old, (said, path.stat().st_size))
      check("…with its time: slurp says of one with a new time that something else changed it", path.stat().st_mtime_ns == 1_700_000_000_123_456_789, path.stat().st_mtime_ns)
    said = write(over, new, "new " * 8_000, exclusive=True)
    check("a new file: nothing is left of it", said and not new.exists(), said)
    check("a text there is room for", write(over, path, old + "# more\n") is None and path.read_text() == old + "# more\n")
  if os.geteuid():
    path.chmod(0o500)
    said = write(over, path, "new")
    check("a file one may not write to: why, once", said and said.count("denied") == 1 and path.read_text() == old + "# more\n", said)


@pytest.mark.parametrize("where", ["over SSH", "here"])
def test_the_old_text_cannot_be_put_back(check, channel, tmp_path, monkeypatch, where):
  """…on a file system that needs room for each write, also over what is there: it is said"""
  path = tmp_path / "job.sh"
  path.write_text("#!/bin/bash\necho old\n")
  if where == "here":
    def no_room_at_all(fd, write=os.pwrite):
      write(fd, b"?", 0)
      raise OSError(28, "No space left on device")
    monkeypatch.setattr(remote.os, "fsync", no_room_at_all)
    said = write(None, path, "#!/bin/bash\necho new\n")
  else:
    dd = tmp_path / "bin" / "dd"
    dd.write_text(f'#!/bin/sh\nprintf ? | {shutil.which("dd")} "$1" conv=notrunc status=none\necho "dd: No space left on device" >&2\nexit 1\n')
    dd.chmod(0o755)
    said = write(channel, path, "#!/bin/bash\necho new\n")
  check("why, and what became of the file", said and "No space left on device" in said and f"{path}: {remote.MIXED}" in said and path.read_text().startswith("?"), (said, path.read_text()))


def test_why_a_text_is_not_written(check, channel, tmp_path):
  """The login brings a language that the node has not: every shell says so as it starts, and of a long text one was told nothing else"""
  shell = tmp_path / "bin" / "sh"
  shell.write_text('#!/bin/sh\necho "sh: warning: setlocale: LC_ALL: cannot change locale" >&2\nexec /bin/sh "$@"\n')
  shell.chmod(0o755)
  for size in (20, 100_000):
    said = write(channel, tmp_path / "gone" / "job.sh", "x" * size)
    check(f"{size} bytes: why", said and "No such file" in said or "nonexistent" in str(said), said)


def test_the_time_of_a_file(check, channel, tmp_path):
  """One that is not there, or that a link leads to in vain, is told from one that cannot be asked about: Save writes the first anew, and the
  second not at all"""
  path = tmp_path / "job.sh"
  path.write_text("x")
  check("it is there", channel.stat(str(path)).st_size == 1)
  why = _raises(lambda: channel.stat(str(tmp_path / "gone")))
  check("not there", isinstance(why, FileNotFoundError), why)
  link = tmp_path / "link.sh"
  link.symlink_to("gone")
  why = _raises(lambda: channel.stat(str(link)))
  said = write(channel, link, "x")
  check("nor is what a link leads to: it is made", isinstance(why, FileNotFoundError) and said is None and (tmp_path / "gone").read_text() == "x"
        and link.is_symlink(), (why, said))
  link = tmp_path / "far.sh"
  link.symlink_to("moved/away")
  why = _raises(lambda: channel.stat(str(link)))
  check("…its folder neither: it cannot be asked", isinstance(why, OSError) and not isinstance(why, FileNotFoundError), why)
  stat = tmp_path / "bin" / "stat"
  stat.write_text('#!/bin/sh\necho "fork: Resource temporarily unavailable" >&2\nexit 1\n')
  stat.chmod(0o755)
  why = _raises(lambda: channel.stat(str(path)))
  check("it cannot be asked: why", isinstance(why, OSError) and not isinstance(why, FileNotFoundError) and "Resource temporarily unavailable" in str(why)
        and not channel.exists(str(path)), why)
  why = str(_raises(lambda: channel.getsize(str(path))))
  check("…nor its size: the same, not that it does not exist", "Resource temporarily unavailable" in why and "does not exist" not in why, why)
  channel.close()
  why = str(_raises(lambda: channel.stat(str(path))))
  check("nor over a connection that is closed: that, without the command", why.startswith(f"cannot look at {path} on {channel.destination}: ")
        and "connection" in why and "sh -c" not in why, why)


def _raises(fn):
  try:
    fn()
  except Exception as e:
    return e


def test_a_text_written_here(check, tmp_path):
  """On this machine: all or nothing of a text that cannot be encoded, in UTF-8 whatever the locale is"""
  path = tmp_path / "job.sh"
  remote.run_with(None, lambda: remote.fs_write(str(path), "srun ./a → é\n"))
  check("UTF-8", path.read_bytes() == "srun ./a → é\n".encode())
  check("…not one of its surrogates: refused, the file stays", isinstance(_raises(
    lambda: remote.run_with(None, lambda: remote.fs_write(str(path), "\ud83d"))), UnicodeEncodeError) and path.read_bytes() == "srun ./a → é\n".encode())
  check("exclusive: not over a file", isinstance(_raises(
    lambda: remote.run_with(None, lambda: remote.fs_write(str(path), "x", exclusive=True))), FileExistsError))


def test_the_files_of_a_transfers_run(check, channel, tmp_path, monkeypatch):
  """…in its folder on the cluster (transfer/host.py): the keys of an endpoint were in the arguments of the command that wrote them, so
  in the login node's list of processes, and a command that names thousands of files was too long for one"""
  import base64
  from slurp.transfer.host import Host, NotConnected
  asked, request = [], channel.request
  monkeypatch.setattr(channel, "request", lambda requests, *how, **more: asked.extend(requests) or request(requests, *how, **more))
  monkeypatch.setattr(remote, "run_local", lambda *how: pytest.fail(f"a command here: {how}"))
  keys, command = "KEY='se/cret+1234567890=='\n", "rsync " + " ".join(f"'/scratch/run {i}'" for i in range(20_000)) + "\n"
  for name, connection in (("far", channel), ("here", None)):
    host = Host(types.SimpleNamespace(name=name, destination=name if connection else None, connection=connection))
    path = tmp_path / name
    path.write_text("those of the run before, which were longer than these\n")
    path.chmod(0o644)
    host.write(str(path), keys)
    check(f"{name}: the keys, for nobody else", path.read_text() == keys and path.stat().st_mode & 0o777 == 0o600, (path.read_text(), oct(path.stat().st_mode)))
    host.write(f"{path}.command", command, 0o700)
    new = tmp_path / f"{name}.command"
    check("…a command of any length, to be run", new.read_text() == command and new.stat().st_mode & 0o777 == 0o700, (new.stat().st_size, oct(new.stat().st_mode)))
    with pytest.raises(OSError):
      host.write(str(tmp_path / "none" / "keys"), keys)
  words = " ".join(str(a) for argv, *_ in asked for a in argv)
  check("…in no argument of a command", len(asked) > 3 and "cret" not in words and base64.b64encode(keys.encode()).decode() not in words, words[:600])
  with pytest.raises(NotConnected):
    Host(types.SimpleNamespace(name="far", destination="far", connection=None)).write("/x", keys)
