"""Files and directories as both frontends show them (the TUI's ui/screens/files.py, the web UI's web/files.py): which
view a path opens in, reading a large file in parts as a pager does (like less), the places of a tab, a path typed in,
a directory's columns, a shell started in a directory"""

import os

from .state import TAIL_BYTES
from .cluster.remote import fs_isdir, fs_isfile, fs_read, run_cmd
from .cluster.paths import is_binary, is_core_dump, is_hdf5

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

def lines_before(path, offset):
  """How many lines the file has before a byte offset (worker; on the cluster, without reading it here)"""
  if offset <= 0:
    return 0
  res = run_cmd(["sh", "-c", 'head -c "$2" -- "$1" | wc -l', "sh", path, str(offset)], timeout=300)
  return int(res.stdout.strip()) if res.returncode == 0 and res.stdout.strip().isdigit() else None

def offset_of_line(path, line):
  """The byte offset where a line (1: the first) starts (worker)"""
  res = run_cmd(["sh", "-c", 'head -n "$2" -- "$1" | wc -c', "sh", path, str(max(0, line - 1))], timeout=300)
  return int(res.stdout.strip()) if res.returncode == 0 and res.stdout.strip().isdigit() else None

def grep_offset(path, term, offset, forward):
  """The byte offset of the line start of the next match of term (case-insensitive) after offset (forward), or of the
  last one before it; None: none (worker)"""
  script = ('tail -c +"$(($2 + 1))" -- "$1" | grep -b -m1 -i -F -e "$3"' if forward else
            'head -c "$2" -- "$1" | grep -b -i -F -e "$3" | tail -n 1')
  res = run_cmd(["sh", "-c", script, "sh", path, str(offset), term], timeout=600)
  first = res.stdout.split(":", 1)[0].strip() if res.returncode == 0 else ""
  if not first.isdigit():
    return None
  return offset + int(first) if forward else int(first)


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

def path_kind(path):
  """(a worker, with the tab's connection) Which view the path opens in: one of KINDS ("missing": it does not exist
  (yet), or is neither a directory nor a file)"""
  if fs_isdir(path):
    return "dir"
  if not fs_isfile(path):
    return "missing"
  if is_markdown(path):
    return "markdown"
  for kind, matches in (("hdf5", is_hdf5), ("core", is_core_dump), ("script", is_job_script)):
    if matches(path):
      return kind
  return "binary" if is_binary(path) else "text"
