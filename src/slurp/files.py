"""Files and directories as both frontends show them (the TUI's ui/screens/files.py, the web UI's web/files.py): which
view a path opens in, reading a large file in parts as a pager does (like less), the places of a tab, a path typed in,
a directory's columns, sorting, status line and access marks, the file picker's list and preview, a shell started in a
directory"""

import codecs
import os
import re
import string
from datetime import datetime

import humanize

from .jobnodes import SEQUENCES, clean
from .state import TAIL_BYTES
from .cluster.remote import conn, fs_getsize, fs_kind, fs_read, run_cmd
from .cluster.paths import is_binary, is_core_dump, is_hdf5
from .cluster.listing import can_read, can_write, matches_name, mode_text, short_acl

def is_markdown(path):
  return os.path.splitext(path)[1].lower() in {".md", ".markdown", ".mdown", ".mdx"}


PLACE_LABELS = {"HOME": "Home", "SCRATCH": "Scratch", "PROJECT": "Project", "STORE": "Store", "WORK": "Work"}

def home_of(cluster):
  """The login directory of a tab ("" while its session is not ready)"""
  if cluster.destination:
    return cluster.connection.home if cluster.connection and cluster.connection.ready else ""
  return os.path.expanduser("~")


def expand_path(text, home):
  """A path typed in: ~ and ~/… are in home, a relative path is relative to home"""
  text = text.strip()
  if text == "~" or text.startswith("~/"):
    text = home + text[1:]
  elif not text.startswith("/"):
    text = os.path.join(home, text)
  return os.path.normpath(text)


DIR_COLUMNS = [("name", "Name"), ("size", "Size"), ("mtime", "Modified"), ("mode", "Permissions"), ("owner", "Owner"),
               ("you", "You"), ("acl", "ACL")]


DIR_LIMIT = 20000 # entries listed at most
SEARCH_LIMIT = 5000 # matches of a search in the subdirectories at most

SORT_KEYS = {"name": lambda e: e["name"].lower(), "size": lambda e: e["size"] or 0, "mtime": lambda e: e["mtime"],
             "mode": mode_text, "owner": lambda e: (e["owner"], e["group"]),
             "you": lambda e: (can_read(e), can_write(e)), "acl": lambda e: short_acl(e["acl"])}

def sorted_entries(entries, column, reverse):
  """Entries sorted by a column (reverse: descending), directories first"""
  shown = sorted(entries, key=SORT_KEYS[column], reverse=reverse)
  shown.sort(key=lambda e: not e["dir"])
  return shown

def next_sort(column, sort_column, sort_reverse):
  """A click on a column's header: the other direction, or that column (names ascending first, the rest descending)"""
  if column == sort_column:
    return column, not sort_reverse
  return column, column != "name"

def is_hidden(name):
  return os.path.basename(name).startswith(".")

def shown_entries(entries, show_hidden, text=""):
  """The entries of a listing shown: hidden ones only with show_hidden, those whose name matches the search text"""
  return [e for e in entries if (show_hidden or not e["name"].startswith(".")) and (not text.strip() or matches_name(e["name"], text))]

def shown_results(results, show_hidden):
  """The matches of a search in the subdirectories shown (their names relative to where it searched)"""
  return [e for e in results if show_hidden or not is_hidden(e["name"])]

def access_marks(entry):
  """What the user cannot do with an entry: [(text, style)] of "no read" (bold red), "no write" (yellow); [] if both"""
  marks = []
  if not can_read(entry):
    marks.append(("no read", "bold red"))
  if not can_write(entry):
    marks.append(("no write", "yellow"))
  return marks

def entry_name(entry):
  """Its name in the listing: a directory's with /, a symbolic link's with @"""
  return entry["name"] + ("/" if entry["dir"] else "") + (" @" if entry["link"] else "")

def entry_style(entry):
  """The style of its name: a directory bold blue, a hidden one or one the user cannot read dim"""
  style = "bold blue" if entry["dir"] else ""
  if is_hidden(entry["name"]) or not can_read(entry):
    style += " dim"
  return style.strip()

def size_text(entry):
  import humanize
  return humanize.naturalsize(entry["size"]) if entry["size"] is not None else ""

def mtime_text(entry):
  return datetime.fromtimestamp(entry["mtime"]).strftime("%Y-%m-%d %H:%M:%S") if entry["mtime"] else ""

def dir_status(count, entries, this, text, following, follow_hint=" (f)"):
  """The status line of a directory's listing as [(text, style)]: how many entries are shown, the directory's
  permissions, owner and ACL, what the user cannot do there, a listing cut at DIR_LIMIT, the search, following"""
  parts = [(f"{count} of {len(entries)} entries", "")]
  if this is not None:
    parts.append((f" · {mode_text(this)} {this['owner']}:{this['group']}", ""))
    if this["acl"]:
      parts.append((f" · ACL {short_acl(this['acl'])}", "cyan"))
    if not can_read(this):
      parts.append((" · you cannot list this directory", "bold red"))
    elif not can_write(this):
      parts.append((" · read-only for you", "yellow"))
  if len(entries) >= DIR_LIMIT:
    parts.append((f" (only the first {DIR_LIMIT} are listed)", ""))
  if text:
    parts.append((f" · search '{text}'", ""))
  if following:
    parts.append((" · following" + follow_hint, ""))
  return parts

def search_status(count, text, searching, results, stop_hint=" (Esc stops)"):
  """The status line of a search in the subdirectories as [(text, style)]: how many found; while it runs how far it is
  (searching: (directories looked at, still to look at)), else whether it stopped at SEARCH_LIMIT"""
  parts = [(f"{count} found for '{text}' here and in the subdirectories", "")]
  if searching is not None:
    done, left = searching
    parts.append((f" · searching: {done} directories looked at, {left} to go{stop_hint}", "bold yellow"))
  elif len(results) >= SEARCH_LIMIT:
    parts.append((f" · stopped at {SEARCH_LIMIT}: say more precisely what you look for", "yellow"))
  return parts


# the file picker (the TUI's FilePickScreen, the web's pick_file)
PREVIEW_BYTES = 4096 # (of the end of the file under the cursor: read for its preview)

def pick_shown(entries, text):
  """The entries the picker shows: the directories (to go on), the files whose name matches the filter (a part of the
  name, or a pattern: run_12*.log, step_??.out); directories first, by name"""
  shown = [e for e in entries if not text or e["dir"] or matches_name(e["name"], text)]
  shown.sort(key=lambda e: (not e["dir"], e["name"].lower()))
  return shown

def pick_status(path, shown, entries, text, hint=" · Enter or a click: into a directory, or choose the file"):
  files = sum(not e["dir"] for e in shown)
  all_files = sum(not e["dir"] for e in entries)
  return f"{path}: {files} of {all_files} files" + (f" match {text}" if text else "") + hint

def pick_mtime(entry):
  return datetime.fromtimestamp(entry["mtime"]).strftime("%Y-%m-%d %H:%M")

def preview_lines(tail):
  """The last lines of a file's end that are not blank, as the picker shows them (escape sequences removed, 200
  characters each at most)"""
  return [line[:200] for line in [line for line in clean(tail).splitlines() if line.strip()][-6:]]


def readable_size(path):
  """(a worker, with the tab's connection) The size of a file the user can read; else OSError, why not (it does not
  exist, is not a file, cannot be read). One round trip on a cluster."""
  c = conn()
  if c is None:
    if not os.path.isfile(path):
      raise OSError("no such file" if not os.path.lexists(path) else "not a file")
    if not os.access(path, os.R_OK):
      raise OSError("you cannot read it")
    return os.path.getsize(path)
  script = ('[ -e "$1" ] || { echo "no such file"; exit 1; }; [ -f "$1" ] || { echo "not a file"; exit 1; }; '
            '[ -r "$1" ] || { echo "you cannot read it"; exit 1; }; stat -L -c %s -- "$1"')
  res = c.run(["sh", "-c", script, "sh", path], quiet=True)
  out = (res.stdout or "").strip()
  if res.returncode or not out.isdigit():
    raise OSError(out or (res.stderr or "").strip() or f"cannot read {path}")
  return int(out)

def shell_in(path):
  """The command of a shell that starts in a directory: there, then the user's login shell (its $SHELL)"""
  return ["sh", "-c", 'cd -- "$1" || exit 1; exec "${SHELL:-/bin/sh}" -l', "sh", path]


CHUNK = TAIL_BYTES       # a large file is read in parts of this size …
WINDOW = 4 * TAIL_BYTES  # … and this much of it is shown at most (scrolling past its ends reads on, like less)

def read_part(path, start, end, size, align=True):
  """The bytes [start, end) of a file as whole lines (worker): from the first line start at or after start (align;
  0: the file's start), to the last line end before end (the file's end: up to it); (start, end, data). A line longer
  than the part is kept as it is."""
  if start > 0 and align: # (one byte before: is start a line start already?)
    data = fs_read(path, start - 1, end - start + 1)
    i = data.find(b"\n")
    if 0 <= i < len(data) - 1:
      data, start = data[i + 1:], start + i
    else:
      data = data[1:]
  else:
    data = fs_read(path, start, end - start)
  end = start + len(data)
  if end < size:
    i = data.rfind(b"\n")
    if i >= 0:
      data = data[:i + 1]
      end = start + len(data)
  return start, end, data

def too_long(chunks, lines):
  """More of a file is shown than WINDOW, and as much text (megabytes of a progress bar are one line of it)"""
  return len(chunks) > 1 and chunks[-1][1] - chunks[0][0] > WINDOW and sum(map(len, lines)) + len(lines) > WINDOW

# (the end of a text that belongs to what follows it: \r, as a line ends with \r\n, in a terminal's log also with \r\r\n; the
# beginning of a sequence that jobnodes.clean takes away, a colour; one after a \r)
UNFINISHED = re.compile(r"(?:\r|\x1b(?:\[[0-9;?]*[A-Za-z]?|\][^\x07\x1b\n]*\x07?)?)+\Z")

class Decoder:
  """Decodes what a file has, read bit by bit: a character, the end of a line and a colour may be split between two reads,
  and come whole with the second one"""

  def __init__(self):
    self.utf8, self.rest = codecs.getincrementaldecoder("utf-8")(errors="replace"), ""
    self.whole = True # (it ends with a whole line: the text looks so too when a line has begun with half a colour, or a character)

  def decode(self, data):
    self.whole = data.endswith(b"\n") if data else self.whole
    text = self.rest + self.utf8.decode(data)
    found = UNFINISHED.search(text, max(0, len(text) - 500)) # (no such sequence is longer)
    whole = text[:found.start()] if found else text
    self.rest = text[len(whole):]
    return whole

def rewrites(text):
  """What follows the text shown writes its last line anew (a \\r in it: a progress bar; not one at the line's end)"""
  line, end, _ = text.partition("\n")
  if "\r" not in line:
    return False
  line = SEQUENCES.sub("", line)
  return "\r" in (line.rstrip("\r") if end else line)

def part_before(data, anew):
  """What the part of a file before the one shown adds to the text: (it, whether its first line is written anew in what is shown
  then). anew: the first line shown until now is, so what this part has of it is not seen (a progress bar)"""
  text = data.decode("utf-8", errors="replace")
  before, end, last = clean(text).rpartition("\n")
  return before + end + ("" if anew else last), rewrites(text) or (anew and not end)

def lines_before(path, offset, since=0):
  """How many lines the file has before a byte offset (since: only those after that one) (worker; on the cluster, without
  reading it here)"""
  if offset <= since:
    return 0
  script = 'tail -c +"$(($3 + 1))" -- "$1" | head -c "$2" | wc -l' if since else 'head -c "$2" -- "$1" | wc -l'
  res = run_cmd(["sh", "-c", script, "sh", path, str(offset - since), str(since)], timeout=300)
  return int(res.stdout.strip()) if res.returncode == 0 and res.stdout.strip().isdigit() else None

def offset_of_line(path, line):
  """The byte offset where a line (1: the first) starts (worker)"""
  res = run_cmd(["sh", "-c", 'head -n "$2" -- "$1" | wc -c', "sh", path, str(max(0, line - 1))], timeout=300)
  return int(res.stdout.strip()) if res.returncode == 0 and res.stdout.strip().isdigit() else None

def grep_offset(path, term, offset, forward):
  """The byte offset of the line start of the next match of term (case-insensitive) after offset (forward), or of the
  last one before it; None: none (worker; raises OSError: it could not be searched)"""
  # (-a: one byte that is not UTF-8 in the line, or a zero byte before it, and grep names no place: "binary file matches".
  # tr: a hole of zero bytes, as of a log emptied while its job writes on, is no line of its size, which grep keeps in memory)
  script = '[ -r "$1" ] || { echo "cannot read $1" >&2; exit 2; }; ' + (
    'tail -c +"$(($2 + 1))" -- "$1" | LC_ALL=C tr "\\000" "\\n" | grep -a -b -m1 -i -E -e "$3"' if forward else
    'head -c "$2" -- "$1" | LC_ALL=C tr "\\000" "\\n" | grep -a -b -i -E -e "$3" | tail -n 1')
  # (in the text shown a word is in one piece also where the file has a colour's code within it, as in a compiler's "error: …".
  # The letters that end a code one by one, capitals too with -i: a range of them, and grep takes ten times as long in a session with UTF-8)
  code = f"(\x1b\\[[0-9;?]*[{string.ascii_lowercase}])*"
  word = code.join("\\" + c if c in "\\^$.[]|()*+?{}" else c for c in term)
  res = run_cmd(["sh", "-c", script, "sh", path, str(offset), word], timeout=600)
  if res.returncode not in (0, 1): # (1: grep has found none; 255: no answer, or not in time)
    raise OSError((res.stderr or "").strip().rpartition(" ... failed: ")[2] or "no answer") # (without the command)
  first = res.stdout.split(":", 1)[0].strip() if res.returncode == 0 else ""
  if not first.isdigit():
    return None
  return offset + int(first) if forward else int(first)


def part_at(path, where, value=None):
  """The part of a file a pager shows at: "top", "end", "offset" (a byte), "line" (a number), "percent" (worker; raises
  OSError) -> (size, start, end, data, at: the byte offset jumped to, None for top and end)"""
  size = fs_getsize(path)
  at = None
  if where == "line":
    at = offset_of_line(path, value)
    if at is None:
      raise OSError(f"cannot find line {value}")
    at = min(at, size)
  elif where == "percent":
    at = int(size * min(max(value, 0), 100) / 100)
  elif where == "offset":
    at = min(value, size)
  if where == "top":
    start, end = 0, min(size, CHUNK)
  elif where == "end" or (at is not None and at >= size - CHUNK // 2):
    start, end = max(0, size - CHUNK), size
  else:
    start = max(0, at - CHUNK // 2)
    end = min(size, start + CHUNK)
  start, end, data = read_part(path, start, end, size)
  return size, start, end, data, at

def find_in(get_line, n, row, col, term, forward, around):
  """The next (forward) or previous match of term (lower case) in a text of n lines (get_line(i)), from (row, col);
  around: past its end from its start (the whole file shown) -> (row, col), or None"""
  for i in range(n + 1):
    r = (row + i) % n if forward else (row - i) % n
    if not around and i and (r < row if forward else r > row): # (past the end of what is shown)
      break
    line = get_line(r).lower()
    if forward:
      c = line.find(term, col if i == 0 else 0)
    else:
      c = line.rfind(term, 0, col if i == 0 else len(line))
      c = -1 if (i == 0 and c >= col) else c
    if c >= 0:
      return r, c
  return None

# what a pager's status says of its controls (the TUI's keys; the web UI names its buttons; "": nothing)
PAGER_HINTS = {"window": "scrolling reads on; g / G: start / end, :: a line or %", "not following": "not following (f)",
               "rerun": "w: watch, r: run again"}

def pager_status(path, size, unreadable, first_line, rows, start, end, whole, reading, following, rerun, watching,
                 hints=PAGER_HINTS):
  """What a pager's status says: (its head: the file's path and size, "" for a text; [what is shown of it, whether it
  is read or followed]). size: as last read (None: not yet, or unreadable); rows: the lines shown (the last one empty
  after a newline); start, end: the bytes of the file shown (whole: all of it)"""
  parts, head = [], ""
  if path:
    head = (f"{path}  (not readable)" if unreadable else f"{path} · loading …") if size is None else f"{path}  {humanize.naturalsize(size)}"
    if size and not whole:
      share = lambda pos: f"{100 * pos / size:.0f}%"
      where = f"lines {first_line:,}–{first_line + max(0, rows - 2):,}, " if first_line is not None else ""
      parts.append(f"showing {where}{share(start)}–{share(end)} of it" + (f" ({hints['window']})" if hints["window"] else ""))
    if reading:
      parts.append("reading …")
    parts.append("following" if following else hints["not following"])
  if rerun:
    parts.append("watching every 5 s" if watching else hints["rerun"])
  return head, [p for p in parts if p]


def find_places(home):
  """(a worker, with the tab's connection) The places of a tab: [(label, path)] of its home, $SCRATCH, $PROJECT, $STORE
  and $WORK (those set on the cluster); [] when none could be found"""
  from .cluster.storage import drive_dirs
  return [(PLACE_LABELS.get(var, var.title()), path) for var, path in drive_dirs(home) or ()]

def is_job_script(path):
  """(runs in a worker) a text file with #SBATCH lines, or #! and srun"""
  from .checks import engine as checks
  if os.path.splitext(path)[1].lower() not in ("", ".sh", ".sbatch", ".slurm", ".job", ".bash", ".run", ".batch"):
    return False
  try:
    head = fs_read(path, size=16384).decode("utf-8", errors="replace")
  except OSError:
    return False
  return "\0" not in head and checks.looks_like_job_script(head)

# what a path opens in, in this order (the TUI's FILE_VIEWS: a special view, before the text): a directory, Markdown,
# HDF5, an ELF core dump, a job script; else text (a binary file: none, said so)
KINDS = ("missing", "dir", "markdown", "hdf5", "core", "script", "binary", "text")

def must_answer(path):
  """(a worker) A path that was not found is not there: raises OSError if that cannot be said, as the cluster gives no answer
  (fs_isfile, fs_isdir and fs_exists are False then too)"""
  try:
    fs_getsize(path)
  except (FileNotFoundError, NotADirectoryError):
    pass

def path_kind(path):
  """(a worker, with the tab's connection) Which view the path opens in: one of KINDS ("missing": it does not exist
  (yet), or is neither a directory nor a file; raises OSError when the cluster gives no answer)"""
  kind = fs_kind(path)
  if kind != "file":
    return kind or "missing"
  if is_markdown(path):
    return "markdown"
  for kind, matches in (("hdf5", is_hdf5), ("core", is_core_dump), ("script", is_job_script)):
    if matches(path):
      return kind
  return "binary" if is_binary(path) else "text"
